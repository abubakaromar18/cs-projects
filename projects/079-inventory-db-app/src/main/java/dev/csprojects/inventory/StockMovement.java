package dev.csprojects.inventory;

import java.time.LocalDateTime;

/**
 * One entry in the append-only ledger of stock changes. The current quantity on a
 * product is a cached sum of its movements; {@link InventoryService#audit()} checks that.
 */
public record StockMovement(long id, long productId, int delta, Reason reason, String reference,
                            LocalDateTime createdAt) {

    /** Why the stock changed. Stored as text so the table stays readable. */
    public enum Reason { RECEIVE, SHIP, ADJUST }
}
