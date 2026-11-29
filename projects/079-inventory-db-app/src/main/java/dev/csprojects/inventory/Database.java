package dev.csprojects.inventory;

import java.sql.Connection;
import java.sql.DriverManager;
import java.sql.SQLException;
import java.sql.Statement;

/**
 * Opens JDBC connections and owns the schema.
 *
 * <p>The app uses H2, an embedded SQL database, so there is no server to run.
 * Any JDBC URL works, e.g. {@code jdbc:h2:./inventory} (a file) or
 * {@code jdbc:h2:mem:test;DB_CLOSE_DELAY=-1} (in-memory, used by the tests).
 */
public final class Database {

    private final String url;

    public Database(String url) {
        this.url = url;
    }

    /** Returns a fresh connection. Callers close it with try-with-resources. */
    public Connection connect() throws SQLException {
        return DriverManager.getConnection(url, "sa", "");
    }

    /**
     * Creates tables if they do not exist. Constraints live in the database, not
     * only in Java code, so the data stays valid even if another client writes to it:
     * a SKU is unique, quantities never go negative, and every movement points at a
     * real product.
     */
    public void migrate() throws SQLException {
        try (Connection c = connect(); Statement s = c.createStatement()) {
            s.execute("""
                CREATE TABLE IF NOT EXISTS products (
                    id               BIGINT AUTO_INCREMENT PRIMARY KEY,
                    sku              VARCHAR(32)  NOT NULL UNIQUE,
                    name             VARCHAR(200) NOT NULL,
                    unit_price_cents BIGINT       NOT NULL CHECK (unit_price_cents >= 0),
                    quantity         INT          NOT NULL DEFAULT 0 CHECK (quantity >= 0),
                    reorder_level    INT          NOT NULL DEFAULT 0 CHECK (reorder_level >= 0)
                )""");
            s.execute("""
                CREATE TABLE IF NOT EXISTS stock_movements (
                    id         BIGINT AUTO_INCREMENT PRIMARY KEY,
                    product_id BIGINT       NOT NULL REFERENCES products(id),
                    delta      INT          NOT NULL CHECK (delta <> 0),
                    reason     VARCHAR(16)  NOT NULL,
                    reference  VARCHAR(100),
                    created_at TIMESTAMP    NOT NULL DEFAULT CURRENT_TIMESTAMP
                )""");
            // Speeds up the per-product history query.
            s.execute("CREATE INDEX IF NOT EXISTS idx_movements_product ON stock_movements(product_id)");
        }
    }
}
