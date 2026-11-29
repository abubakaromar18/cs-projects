package dev.csprojects.inventory;

import static org.junit.jupiter.api.Assertions.*;

import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.UUID;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.Future;
import java.util.concurrent.TimeUnit;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;

class InventoryServiceTest {

    private InventoryService service;

    @BeforeEach
    void setUp() throws Exception {
        // A fresh named in-memory database per test; DB_CLOSE_DELAY keeps it alive
        // between connections. LOCK_TIMEOUT lets the concurrency test wait on row locks.
        Database db = new Database("jdbc:h2:mem:" + UUID.randomUUID() + ";DB_CLOSE_DELAY=-1;LOCK_TIMEOUT=10000");
        db.migrate();
        service = new InventoryService(db);
        service.addProduct("A", "Apple", 100, 5);
        service.addProduct("B", "Banana", 250, 2);
    }

    @Test
    void newProductStartsEmpty() {
        Product a = service.get("A");
        assertEquals(0, a.quantity());
        assertTrue(a.needsReorder());
    }

    @Test
    void duplicateSkuIsRejectedByUniqueConstraint() {
        var e = assertThrows(InventoryException.class, () -> service.addProduct("A", "Other", 1, 0));
        assertTrue(e.getMessage().contains("already exists"));
    }

    @Test
    void invalidInputIsRejected() {
        assertThrows(InventoryException.class, () -> service.addProduct("bad sku!", "x", 1, 0));
        assertThrows(InventoryException.class, () -> service.addProduct("C", " ", 1, 0));
        assertThrows(InventoryException.class, () -> service.addProduct("C", "x", -1, 0));
        assertThrows(InventoryException.class, () -> service.receive("A", 0, null));
        assertThrows(InventoryException.class, () -> service.adjust("A", 0, null));
        assertThrows(InventoryException.class, () -> service.receive("NOPE", 1, null));
    }

    @Test
    void receiveAndShipUpdateQuantityAndLedger() {
        service.receive("A", 10, "PO-1");
        Product after = service.ship("A", 3, "SO-1");
        assertEquals(7, after.quantity());

        List<StockMovement> h = service.history("A");
        assertEquals(2, h.size());
        assertEquals(StockMovement.Reason.RECEIVE, h.get(0).reason());
        assertEquals(10, h.get(0).delta());
        assertEquals(-3, h.get(1).delta());
        assertEquals("SO-1", h.get(1).reference());
        assertEquals(List.of(), service.audit());
    }

    @Test
    void shippingMoreThanOnHandFailsAndChangesNothing() {
        service.receive("A", 2, null);
        assertThrows(InventoryException.InsufficientStock.class, () -> service.ship("A", 3, null));
        assertEquals(2, service.get("A").quantity());
        assertEquals(1, service.history("A").size(), "failed ship must not leave a ledger row");
    }

    @Test
    void negativeAdjustmentCannotGoBelowZero() {
        service.receive("B", 4, null);
        assertEquals(1, service.adjust("B", -3, "damaged").quantity());
        assertThrows(InventoryException.InsufficientStock.class, () -> service.adjust("B", -2, null));
        assertEquals(1, service.get("B").quantity());
    }

    @Test
    void orderShipsAllLinesTogether() {
        service.receive("A", 10, null);
        service.receive("B", 10, null);
        service.shipOrder(Map.of("A", 4, "B", 6), "SO-9");
        assertEquals(6, service.get("A").quantity());
        assertEquals(4, service.get("B").quantity());
    }

    @Test
    void orderWithOneShortLineRollsBackEveryLine() {
        service.receive("A", 10, null);
        service.receive("B", 1, null);
        Map<String, Integer> order = new LinkedHashMap<>();
        order.put("A", 5);  // succeeds first, inside the transaction...
        order.put("B", 2);  // ...then this fails, so A must be restored too
        assertThrows(InventoryException.InsufficientStock.class, () -> service.shipOrder(order, "SO-X"));

        assertEquals(10, service.get("A").quantity());
        assertEquals(1, service.get("B").quantity());
        assertEquals(1, service.history("A").size());
        assertEquals(List.of(), service.audit());
    }

    @Test
    void orderWithUnknownSkuRollsBack() {
        service.receive("A", 10, null);
        Map<String, Integer> order = new LinkedHashMap<>();
        order.put("A", 1);
        order.put("ZZZ", 1);
        assertThrows(InventoryException.class, () -> service.shipOrder(order, "SO-Y"));
        assertEquals(10, service.get("A").quantity());
    }

    @Test
    void lowStockAndValuation() {
        service.receive("A", 20, null);   // 20 > reorder 5
        service.receive("B", 2, null);    // 2 <= reorder 2
        assertEquals(List.of("B"), service.lowStock().stream().map(Product::sku).toList());
        assertEquals(20 * 100 + 2 * 250, service.totalValueCents());
    }

    @Test
    void concurrentShipmentsNeverOversell() throws Exception {
        service.receive("A", 50, null);
        int threads = 8, attemptsEach = 20;  // 160 single-unit attempts for 50 units
        ExecutorService pool = Executors.newFixedThreadPool(threads);
        CountDownLatch start = new CountDownLatch(1);
        List<Future<Integer>> results = new ArrayList<>();
        for (int t = 0; t < threads; t++) {
            results.add(pool.submit(() -> {
                start.await();
                int ok = 0;
                for (int i = 0; i < attemptsEach; i++) {
                    try {
                        service.ship("A", 1, null);
                        ok++;
                    } catch (InventoryException.InsufficientStock expected) {
                        // out of stock: correct outcome for late requests
                    }
                }
                return ok;
            }));
        }
        start.countDown();
        int shipped = 0;
        for (Future<Integer> f : results) shipped += f.get(30, TimeUnit.SECONDS);
        pool.shutdown();

        assertEquals(50, shipped, "exactly the stock on hand should ship");
        assertEquals(0, service.get("A").quantity());
        assertEquals(List.of(), service.audit());
    }

    @Test
    void parseOrderLinesMergesRepeatsAndRejectsGarbage() {
        assertEquals(Map.of("A", 3, "B", 1), InventoryService.parseOrderLines("A=1, B=1, A=2"));
        assertThrows(InventoryException.class, () -> InventoryService.parseOrderLines("A"));
        assertThrows(InventoryException.class, () -> InventoryService.parseOrderLines("A=x"));
    }
}
