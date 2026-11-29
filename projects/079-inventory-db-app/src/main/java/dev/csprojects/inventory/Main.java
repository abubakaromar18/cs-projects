package dev.csprojects.inventory;

import java.io.PrintStream;
import java.math.BigDecimal;
import java.util.Arrays;
import java.util.List;

/**
 * Command-line front end. Each invocation runs one command against a database file
 * (default {@code ./inventory.mv.db}, override with {@code --db <jdbc-url>}).
 */
public final class Main {

    private static final String USAGE = """
        usage: inventory [--db JDBC_URL] <command> [args]

          add SKU NAME PRICE [REORDER_LEVEL]   create a product (price like 12.50)
          receive SKU QTY [REF]                add stock from a supplier
          ship SKU QTY [REF]                   remove stock (fails if short)
          adjust SKU DELTA [REF]               stock-take correction (+/-)
          order REF SKU=QTY[,SKU=QTY...]       ship several lines atomically
          list                                 all products
          low                                  products at or below reorder level
          history SKU                          movement ledger for one product
          report                               total stock value
          audit                                check quantities against the ledger
          demo                                 load sample data""";

    private final InventoryService service;
    private final PrintStream out;

    Main(InventoryService service, PrintStream out) {
        this.service = service;
        this.out = out;
    }

    public static void main(String[] args) throws Exception {
        String url = "jdbc:h2:./inventory";
        List<String> rest = Arrays.asList(args);
        if (rest.size() >= 2 && rest.get(0).equals("--db")) {
            url = rest.get(1);
            rest = rest.subList(2, rest.size());
        }
        Database db = new Database(url);
        db.migrate();
        int code = new Main(new InventoryService(db), System.out).run(rest);
        System.exit(code);
    }

    /** Runs one command and returns a process exit code (0 ok, 1 rule failure, 2 usage). */
    int run(List<String> args) {
        if (args.isEmpty()) {
            out.println(USAGE);
            return 2;
        }
        String cmd = args.get(0);
        List<String> a = args.subList(1, args.size());
        try {
            switch (cmd) {
                case "add" -> {
                    need(a, 3);
                    Product p = service.addProduct(a.get(0), a.get(1), parsePrice(a.get(2)),
                            a.size() > 3 ? parseInt(a.get(3)) : 0);
                    out.println("added " + describe(p));
                }
                case "receive" -> {
                    need(a, 2);
                    out.println("received -> " + describe(service.receive(a.get(0), parseInt(a.get(1)), ref(a, 2))));
                }
                case "ship" -> {
                    need(a, 2);
                    out.println("shipped -> " + describe(service.ship(a.get(0), parseInt(a.get(1)), ref(a, 2))));
                }
                case "adjust" -> {
                    need(a, 2);
                    out.println("adjusted -> " + describe(service.adjust(a.get(0), parseInt(a.get(1)), ref(a, 2))));
                }
                case "order" -> {
                    need(a, 2);
                    var lines = InventoryService.parseOrderLines(a.get(1));
                    service.shipOrder(lines, a.get(0));
                    out.println("order " + a.get(0) + " shipped (" + lines.size() + " lines)");
                }
                case "list" -> printTable(service.listProducts());
                case "low" -> printTable(service.lowStock());
                case "history" -> {
                    need(a, 1);
                    for (StockMovement m : service.history(a.get(0))) {
                        out.printf("%-19s %-7s %+6d  %s%n", m.createdAt().withNano(0), m.reason(), m.delta(),
                                m.reference() == null ? "" : m.reference());
                    }
                }
                case "report" -> out.println("total stock value: " + money(service.totalValueCents()));
                case "audit" -> {
                    List<String> bad = service.audit();
                    out.println(bad.isEmpty() ? "ledger consistent" : "MISMATCH: " + String.join(", ", bad));
                    if (!bad.isEmpty()) return 1;
                }
                case "demo" -> loadDemo();
                default -> {
                    out.println("unknown command: " + cmd);
                    out.println(USAGE);
                    return 2;
                }
            }
            return 0;
        } catch (UsageError e) {
            out.println("error: " + e.getMessage());
            return 2;
        } catch (InventoryException e) {
            out.println("error: " + e.getMessage());
            return 1;
        }
    }

    private void loadDemo() {
        service.addProduct("WID-001", "Blue widget", 499, 10);
        service.addProduct("GAD-002", "Gadget pro", 2_950, 5);
        service.addProduct("BOLT-M6", "M6 bolt", 12, 200);
        service.receive("WID-001", 40, "PO-1001");
        service.receive("GAD-002", 8, "PO-1001");
        service.receive("BOLT-M6", 150, "PO-1002");
        service.ship("WID-001", 25, "SO-5001");
        out.println("loaded 3 demo products");
    }

    private void printTable(List<Product> products) {
        out.printf("%-10s %-20s %10s %6s %7s%n", "SKU", "NAME", "PRICE", "QTY", "REORDER");
        for (Product p : products) {
            out.printf("%-10s %-20s %10s %6d %7d%s%n", p.sku(), p.name(), money(p.unitPriceCents()),
                    p.quantity(), p.reorderLevel(), p.needsReorder() ? "  !" : "");
        }
    }

    private static String describe(Product p) {
        return p.sku() + " (" + p.name() + ") qty=" + p.quantity();
    }

    static String money(long cents) {
        return BigDecimal.valueOf(cents, 2).toPlainString();
    }

    /** "12.5" -> 1250. BigDecimal keeps the conversion exact. */
    static long parsePrice(String s) {
        try {
            BigDecimal d = new BigDecimal(s);
            if (d.scale() > 2) throw new UsageError("price has more than 2 decimal places: " + s);
            return d.movePointRight(2).longValueExact();
        } catch (NumberFormatException | ArithmeticException e) {
            throw new UsageError("bad price: " + s);
        }
    }

    private static int parseInt(String s) {
        try {
            return Integer.parseInt(s);
        } catch (NumberFormatException e) {
            throw new UsageError("not a number: " + s);
        }
    }

    private static String ref(List<String> a, int i) {
        return a.size() > i ? a.get(i) : null;
    }

    private static void need(List<String> a, int n) {
        if (a.size() < n) throw new UsageError("expected at least " + n + " argument(s)");
    }

    /** Bad command-line input, as opposed to a business-rule failure. */
    static final class UsageError extends RuntimeException {
        private static final long serialVersionUID = 1L;

        UsageError(String message) {
            super(message);
        }
    }
}
