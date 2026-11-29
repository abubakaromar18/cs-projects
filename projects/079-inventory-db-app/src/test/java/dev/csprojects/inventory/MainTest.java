package dev.csprojects.inventory;

import static org.junit.jupiter.api.Assertions.*;

import java.io.ByteArrayOutputStream;
import java.io.PrintStream;
import java.nio.charset.StandardCharsets;
import java.util.List;
import java.util.UUID;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;

class MainTest {

    private ByteArrayOutputStream buf;
    private Main cli;

    @BeforeEach
    void setUp() throws Exception {
        Database db = new Database("jdbc:h2:mem:" + UUID.randomUUID() + ";DB_CLOSE_DELAY=-1");
        db.migrate();
        buf = new ByteArrayOutputStream();
        cli = new Main(new InventoryService(db), new PrintStream(buf, true, StandardCharsets.UTF_8));
    }

    private int run(String... args) {
        buf.reset();
        return cli.run(List.of(args));
    }

    private String output() {
        return buf.toString(StandardCharsets.UTF_8);
    }

    @Test
    void fullWorkflow() {
        assertEquals(0, run("add", "W1", "Widget", "4.99", "3"));
        assertEquals(0, run("receive", "W1", "10", "PO-1"));
        assertEquals(0, run("ship", "W1", "8", "SO-1"));
        assertTrue(output().contains("qty=2"));

        assertEquals(0, run("low"));
        assertTrue(output().contains("W1"));

        assertEquals(0, run("report"));
        assertTrue(output().contains("9.98"));

        assertEquals(0, run("history", "W1"));
        assertTrue(output().contains("RECEIVE"));
        assertTrue(output().contains("SO-1"));

        assertEquals(0, run("audit"));
        assertTrue(output().contains("consistent"));
    }

    @Test
    void ruleFailuresExitWithOne() {
        run("add", "W1", "Widget", "1", "0");
        assertEquals(1, run("ship", "W1", "1"));
        assertTrue(output().contains("insufficient stock"));
        assertEquals(1, run("order", "SO-2", "W1=1"));
    }

    @Test
    void usageErrorsExitWithTwo() {
        assertEquals(2, run());
        assertEquals(2, run("bogus"));
        assertEquals(2, run("receive", "W1"));
        assertEquals(2, run("add", "W1", "Widget", "1.234"));
        assertEquals(2, run("receive", "W1", "lots"));
    }

    @Test
    void demoLoadsData() {
        assertEquals(0, run("demo"));
        assertEquals(0, run("list"));
        assertTrue(output().contains("BOLT-M6"));
        assertTrue(output().contains("Gadget pro"));
    }

    @Test
    void priceParsingIsExact() {
        assertEquals(1250, Main.parsePrice("12.5"));
        assertEquals(1999, Main.parsePrice("19.99"));
        assertEquals(700, Main.parsePrice("7"));
        assertEquals("0.07", Main.money(7));
    }
}
