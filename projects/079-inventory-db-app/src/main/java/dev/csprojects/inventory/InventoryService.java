package dev.csprojects.inventory;

import java.sql.Connection;
import java.sql.SQLException;
import java.sql.SQLIntegrityConstraintViolationException;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

/**
 * Business operations on the inventory. Every method that writes runs inside one
 * JDBC transaction: either all of its statements commit, or none do.
 */
public final class InventoryService {

    private final Database db;
    private final ProductRepository repo = new ProductRepository();

    public InventoryService(Database db) {
        this.db = db;
    }

    // ---------------------------------------------------------------- writes

    public Product addProduct(String sku, String name, long priceCents, int reorderLevel) {
        requireSku(sku);
        if (name == null || name.isBlank()) throw new InventoryException("name must not be blank");
        if (priceCents < 0) throw new InventoryException("price must not be negative");
        if (reorderLevel < 0) throw new InventoryException("reorder level must not be negative");
        return inTransaction(c -> {
            try {
                repo.insert(c, sku, name, priceCents, reorderLevel);
            } catch (SQLIntegrityConstraintViolationException e) {
                // The UNIQUE constraint on sku is the source of truth for duplicates.
                throw new InventoryException("SKU already exists: " + sku);
            }
            return repo.findBySku(c, sku).orElseThrow();
        });
    }

    /** Goods arrived from a supplier. */
    public Product receive(String sku, int qty, String reference) {
        requirePositive(qty);
        return inTransaction(c -> move(c, sku, qty, StockMovement.Reason.RECEIVE, reference));
    }

    /** Goods left the warehouse. Fails without changing anything if stock is short. */
    public Product ship(String sku, int qty, String reference) {
        requirePositive(qty);
        return inTransaction(c -> move(c, sku, -qty, StockMovement.Reason.SHIP, reference));
    }

    /** Stock-take correction, positive or negative (e.g. damaged or found items). */
    public Product adjust(String sku, int delta, String reference) {
        if (delta == 0) throw new InventoryException("adjustment must not be zero");
        return inTransaction(c -> move(c, sku, delta, StockMovement.Reason.ADJUST, reference));
    }

    /**
     * Ships a multi-line order atomically. If any line is short, the whole order is
     * rolled back, including lines that had already been decremented. This is the
     * "A" in ACID and the main thing this project demonstrates.
     */
    public void shipOrder(Map<String, Integer> lines, String orderRef) {
        if (lines.isEmpty()) throw new InventoryException("order has no lines");
        lines.values().forEach(InventoryService::requirePositive);
        inTransaction(c -> {
            for (Map.Entry<String, Integer> line : lines.entrySet()) {
                move(c, line.getKey(), -line.getValue(), StockMovement.Reason.SHIP, orderRef);
            }
            return null;
        });
    }

    // ---------------------------------------------------------------- reads

    public Product get(String sku) {
        return read(c -> requireProduct(c, sku));
    }

    public List<Product> listProducts() {
        return read(repo::findAll);
    }

    public List<Product> lowStock() {
        return read(repo::findLowStock);
    }

    public List<StockMovement> history(String sku) {
        return read(c -> repo.movementsFor(c, requireProduct(c, sku).id()));
    }

    public long totalValueCents() {
        return read(repo::totalValueCents);
    }

    /** SKUs whose quantity disagrees with their movement ledger; empty when consistent. */
    public List<String> audit() {
        return read(repo::findLedgerMismatches);
    }

    /** Parses "SKU=QTY,SKU=QTY" into an ordered map, summing repeated SKUs. */
    public static Map<String, Integer> parseOrderLines(String spec) {
        Map<String, Integer> lines = new LinkedHashMap<>();
        for (String part : spec.split(",")) {
            String[] kv = part.trim().split("=");
            if (kv.length != 2) throw new InventoryException("bad order line: '" + part.trim() + "'");
            int qty;
            try {
                qty = Integer.parseInt(kv[1].trim());
            } catch (NumberFormatException e) {
                throw new InventoryException("bad quantity in '" + part.trim() + "'");
            }
            lines.merge(kv[0].trim(), qty, Integer::sum);
        }
        return lines;
    }

    // ---------------------------------------------------------------- internals

    /** Applies a delta and records it in the ledger, using the caller's transaction. */
    private Product move(Connection c, String sku, int delta, StockMovement.Reason reason, String ref)
            throws SQLException {
        Product p = requireProduct(c, sku);
        if (!repo.applyDelta(c, p.id(), delta)) {
            throw new InventoryException.InsufficientStock(sku, -delta);
        }
        repo.insertMovement(c, p.id(), delta, reason, ref);
        return repo.findBySku(c, sku).orElseThrow();
    }

    private Product requireProduct(Connection c, String sku) throws SQLException {
        return repo.findBySku(c, sku).orElseThrow(() -> new InventoryException("unknown SKU: " + sku));
    }

    @FunctionalInterface
    private interface SqlWork<T> {
        T run(Connection c) throws SQLException;
    }

    /**
     * Runs work with auto-commit off, commits on success and rolls back on any
     * exception. This is the classic JDBC transaction template.
     */
    private <T> T inTransaction(SqlWork<T> work) {
        try (Connection c = db.connect()) {
            c.setAutoCommit(false);
            // READ COMMITTED is enough here because the guarded UPDATE in
            // ProductRepository.applyDelta takes a row lock before checking stock.
            c.setTransactionIsolation(Connection.TRANSACTION_READ_COMMITTED);
            try {
                T result = work.run(c);
                c.commit();
                return result;
            } catch (SQLException | RuntimeException e) {
                c.rollback();
                throw e;
            }
        } catch (SQLException e) {
            throw new IllegalStateException("database error: " + e.getMessage(), e);
        }
    }

    private <T> T read(SqlWork<T> work) {
        try (Connection c = db.connect()) {
            return work.run(c);
        } catch (SQLException e) {
            throw new IllegalStateException("database error: " + e.getMessage(), e);
        }
    }

    private static void requirePositive(int qty) {
        if (qty <= 0) throw new InventoryException("quantity must be positive");
    }

    private static void requireSku(String sku) {
        if (sku == null || !sku.matches("[A-Za-z0-9-]{1,32}")) {
            throw new InventoryException("SKU must be 1-32 letters, digits or dashes");
        }
    }
}
