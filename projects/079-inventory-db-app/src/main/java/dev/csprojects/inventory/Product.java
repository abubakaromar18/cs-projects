package dev.csprojects.inventory;

/** A row of the {@code products} table. Prices are integer cents to avoid floating-point money. */
public record Product(long id, String sku, String name, long unitPriceCents, int quantity, int reorderLevel) {

    public boolean needsReorder() {
        return quantity <= reorderLevel;
    }

    public long stockValueCents() {
        return unitPriceCents * quantity;
    }
}
