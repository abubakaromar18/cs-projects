package dev.csprojects.inventory;

import java.sql.Connection;
import java.sql.PreparedStatement;
import java.sql.ResultSet;
import java.sql.SQLException;
import java.sql.Statement;
import java.util.ArrayList;
import java.util.List;
import java.util.Optional;

/**
 * Data-access layer: plain SQL over a caller-supplied {@link Connection}.
 *
 * <p>Taking the connection as a parameter (instead of opening one per call) is what
 * lets {@link InventoryService} run several repository calls inside one transaction.
 * Every query uses a {@link PreparedStatement}, so user input is bound as data and can
 * never be interpreted as SQL (no SQL injection).
 */
final class ProductRepository {

    private static final String COLUMNS = "id, sku, name, unit_price_cents, quantity, reorder_level";

    long insert(Connection c, String sku, String name, long priceCents, int reorderLevel) throws SQLException {
        String sql = "INSERT INTO products (sku, name, unit_price_cents, reorder_level) VALUES (?, ?, ?, ?)";
        try (PreparedStatement ps = c.prepareStatement(sql, Statement.RETURN_GENERATED_KEYS)) {
            ps.setString(1, sku);
            ps.setString(2, name);
            ps.setLong(3, priceCents);
            ps.setInt(4, reorderLevel);
            ps.executeUpdate();
            try (ResultSet keys = ps.getGeneratedKeys()) {
                keys.next();
                return keys.getLong(1);
            }
        }
    }

    Optional<Product> findBySku(Connection c, String sku) throws SQLException {
        try (PreparedStatement ps = c.prepareStatement("SELECT " + COLUMNS + " FROM products WHERE sku = ?")) {
            ps.setString(1, sku);
            try (ResultSet rs = ps.executeQuery()) {
                return rs.next() ? Optional.of(map(rs)) : Optional.empty();
            }
        }
    }

    List<Product> findAll(Connection c) throws SQLException {
        return query(c, "SELECT " + COLUMNS + " FROM products ORDER BY sku");
    }

    List<Product> findLowStock(Connection c) throws SQLException {
        return query(c, "SELECT " + COLUMNS + " FROM products WHERE quantity <= reorder_level ORDER BY sku");
    }

    /**
     * Adds {@code delta} to a product's quantity.
     *
     * <p>For a decrease the {@code quantity + ? >= 0} guard makes the check and the
     * write a single atomic statement. A separate "SELECT then UPDATE" would let two
     * concurrent shipments both see enough stock and oversell (a race condition).
     *
     * @return true if a row was updated, false if the guard failed
     */
    boolean applyDelta(Connection c, long productId, int delta) throws SQLException {
        String sql = "UPDATE products SET quantity = quantity + ? WHERE id = ? AND quantity + ? >= 0";
        try (PreparedStatement ps = c.prepareStatement(sql)) {
            ps.setInt(1, delta);
            ps.setLong(2, productId);
            ps.setInt(3, delta);
            return ps.executeUpdate() == 1;
        }
    }

    void insertMovement(Connection c, long productId, int delta, StockMovement.Reason reason, String reference)
            throws SQLException {
        String sql = "INSERT INTO stock_movements (product_id, delta, reason, reference) VALUES (?, ?, ?, ?)";
        try (PreparedStatement ps = c.prepareStatement(sql)) {
            ps.setLong(1, productId);
            ps.setInt(2, delta);
            ps.setString(3, reason.name());
            ps.setString(4, reference);
            ps.executeUpdate();
        }
    }

    List<StockMovement> movementsFor(Connection c, long productId) throws SQLException {
        String sql = "SELECT id, product_id, delta, reason, reference, created_at FROM stock_movements "
                + "WHERE product_id = ? ORDER BY id";
        List<StockMovement> out = new ArrayList<>();
        try (PreparedStatement ps = c.prepareStatement(sql)) {
            ps.setLong(1, productId);
            try (ResultSet rs = ps.executeQuery()) {
                while (rs.next()) {
                    out.add(new StockMovement(rs.getLong(1), rs.getLong(2), rs.getInt(3),
                            StockMovement.Reason.valueOf(rs.getString(4)), rs.getString(5),
                            rs.getTimestamp(6).toLocalDateTime()));
                }
            }
        }
        return out;
    }

    /** Products whose cached quantity differs from the sum of their ledger entries. */
    List<String> findLedgerMismatches(Connection c) throws SQLException {
        String sql = """
            SELECT p.sku FROM products p
            LEFT JOIN stock_movements m ON m.product_id = p.id
            GROUP BY p.id, p.sku, p.quantity
            HAVING p.quantity <> COALESCE(SUM(m.delta), 0)
            ORDER BY p.sku""";
        List<String> out = new ArrayList<>();
        try (Statement s = c.createStatement(); ResultSet rs = s.executeQuery(sql)) {
            while (rs.next()) out.add(rs.getString(1));
        }
        return out;
    }

    long totalValueCents(Connection c) throws SQLException {
        try (Statement s = c.createStatement();
             ResultSet rs = s.executeQuery("SELECT COALESCE(SUM(quantity * unit_price_cents), 0) FROM products")) {
            rs.next();
            return rs.getLong(1);
        }
    }

    private List<Product> query(Connection c, String sql) throws SQLException {
        List<Product> out = new ArrayList<>();
        try (Statement s = c.createStatement(); ResultSet rs = s.executeQuery(sql)) {
            while (rs.next()) out.add(map(rs));
        }
        return out;
    }

    private static Product map(ResultSet rs) throws SQLException {
        return new Product(rs.getLong("id"), rs.getString("sku"), rs.getString("name"),
                rs.getLong("unit_price_cents"), rs.getInt("quantity"), rs.getInt("reorder_level"));
    }
}
