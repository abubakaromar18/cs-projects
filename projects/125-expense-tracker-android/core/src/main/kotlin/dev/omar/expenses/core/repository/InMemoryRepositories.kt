package dev.omar.expenses.core.repository

import dev.omar.expenses.core.model.Category
import dev.omar.expenses.core.model.Expense
import dev.omar.expenses.core.model.Money
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.map
import kotlinx.coroutines.flow.update
import java.time.LocalDate
import java.util.concurrent.atomic.AtomicLong

/** Newest first, ties broken by id descending — the same ORDER BY the Room DAO uses. */
internal val NEWEST_FIRST: Comparator<Expense> =
    compareByDescending<Expense> { it.date }.thenByDescending { it.id }

/**
 * Thread-safe in-memory repository backed by a [MutableStateFlow]. Every write
 * produces a new immutable map, and `update {}` applies it with compare-and-set,
 * so concurrent writers never lose updates and collectors always see a
 * consistent snapshot. Used by unit tests and Compose previews.
 */
class InMemoryExpenseRepository(initial: List<Expense> = emptyList()) : ExpenseRepository {
    private val nextId = AtomicLong(1)
    private val state = MutableStateFlow<Map<Long, Expense>>(emptyMap())

    init {
        initial.forEach { assignAndStore(it) }
    }

    private fun assignAndStore(expense: Expense): Long {
        val id = if (expense.id == 0L) nextId.getAndIncrement() else expense.id.also { bumpPast(it) }
        state.update { it + (id to expense.copy(id = id)) }
        return id
    }

    private fun bumpPast(id: Long) {
        nextId.updateAndGet { current -> maxOf(current, id + 1) }
    }

    override fun observeAll(): Flow<List<Expense>> =
        state.map { it.values.sortedWith(NEWEST_FIRST) }

    override fun observeBetween(start: LocalDate, endInclusive: LocalDate): Flow<List<Expense>> =
        state.map { map ->
            map.values.filter { !it.date.isBefore(start) && !it.date.isAfter(endInclusive) }
                .sortedWith(NEWEST_FIRST)
        }

    override suspend fun getById(id: Long): Expense? = state.value[id]

    override suspend fun upsert(expense: Expense): Long = assignAndStore(expense)

    override suspend fun insertAll(expenses: List<Expense>) {
        expenses.forEach { assignAndStore(it.copy(id = 0)) }
    }

    override suspend fun delete(id: Long) = state.update { it - id }

    override suspend fun reassignCategory(fromCategoryId: Long, toCategoryId: Long) = state.update { map ->
        map.mapValues { (_, e) -> if (e.categoryId == fromCategoryId) e.copy(categoryId = toCategoryId) else e }
    }
}

class InMemoryCategoryRepository(initial: List<Category> = emptyList()) : CategoryRepository {
    private val nextId = AtomicLong(1)
    private val state = MutableStateFlow<Map<Long, Category>>(emptyMap())

    init {
        initial.forEach { store(it) }
    }

    private fun store(category: Category): Long {
        val clash = state.value.values.any { it.name.equals(category.name, ignoreCase = true) && it.id != category.id }
        require(!clash) { "A category named '${category.name}' already exists" }
        val id = if (category.id == 0L) nextId.getAndIncrement() else category.id
        nextId.updateAndGet { maxOf(it, id + 1) }
        state.update { it + (id to category.copy(id = id)) }
        return id
    }

    override fun observeAll(): Flow<List<Category>> = state.map { it.values.sortedBy { c -> c.name.lowercase() } }

    override suspend fun getAll(): List<Category> = state.value.values.sortedBy { it.name.lowercase() }

    override suspend fun upsert(category: Category): Long = store(category)

    override suspend fun setBudget(categoryId: Long, budget: Money?) = state.update { map ->
        val existing = map[categoryId] ?: return@update map
        map + (categoryId to existing.copy(monthlyBudget = budget))
    }

    override suspend fun delete(id: Long) = state.update { it - id }
}
