package dev.csprojects.inventory;

/** A business-rule failure (unknown SKU, not enough stock, bad input). */
public class InventoryException extends RuntimeException {
    private static final long serialVersionUID = 1L;

    public InventoryException(String message) {
        super(message);
    }

    /** Thrown when a shipment asks for more units than are on hand. */
    public static final class InsufficientStock extends InventoryException {
        private static final long serialVersionUID = 1L;

        public InsufficientStock(String sku, int requested) {
            super("insufficient stock for " + sku + " (requested " + requested + ")");
        }
    }
}
