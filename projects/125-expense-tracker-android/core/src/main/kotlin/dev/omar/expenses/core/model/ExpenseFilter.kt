package dev.omar.expenses.core.model

import java.time.LocalDate

/**
 * Criteria for narrowing the expense list. Every field is optional; an empty
 * filter matches everything. Filtering is a pure function so it can be unit
 * tested and reused by both the in-memory and Room-backed repositories.
 */
data class ExpenseFilter(
    val from: LocalDate? = null,
    val to: LocalDate? = null,
    val categoryIds: Set<Long> = emptySet(),
    val query: String = "",
    val minAmount: Money? = null,
    val maxAmount: Money? = null,
) {
    val isEmpty: Boolean
        get() = from == null && to == null && categoryIds.isEmpty() &&
            query.isBlank() && minAmount == null && maxAmount == null

    fun matches(item: ExpenseWithCategory): Boolean {
        val e = item.expense
        if (from != null && e.date.isBefore(from)) return false
        if (to != null && e.date.isAfter(to)) return false
        if (categoryIds.isNotEmpty() && e.categoryId !in categoryIds) return false
        if (minAmount != null && e.amount < minAmount) return false
        if (maxAmount != null && e.amount > maxAmount) return false
        if (query.isNotBlank()) {
            val q = query.trim()
            val inNote = e.note.contains(q, ignoreCase = true)
            val inCategory = item.category?.name?.contains(q, ignoreCase = true) == true
            if (!inNote && !inCategory) return false
        }
        return true
    }
}

fun List<ExpenseWithCategory>.applyFilter(filter: ExpenseFilter): List<ExpenseWithCategory> =
    if (filter.isEmpty) this else filter { filter.matches(it) }
