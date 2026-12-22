package dev.omar.expenses.core.repository

import dev.omar.expenses.core.model.Category
import dev.omar.expenses.core.model.Expense
import dev.omar.expenses.core.model.Money
import kotlinx.coroutines.flow.Flow
import java.time.LocalDate

/**
 * Persistence boundary for expenses (the "Repository" pattern).
 *
 * Reads return cold [Flow]s that re-emit whenever the underlying data changes,
 * which is exactly how Room DAOs behave. The UI collects these flows, so adding
 * an expense on one screen automatically refreshes the list and charts —
 * a unidirectional data flow with the database as the single source of truth.
 *
 * The Android app implements this with Room; tests use [InMemoryExpenseRepository].
 */
interface ExpenseRepository {
    fun observeAll(): Flow<List<Expense>>

    /** Expenses with `start <= date <= endInclusive`, newest first. */
    fun observeBetween(start: LocalDate, endInclusive: LocalDate): Flow<List<Expense>>

    suspend fun getById(id: Long): Expense?

    /** Inserts when `expense.id == 0`, otherwise updates. Returns the row id. */
    suspend fun upsert(expense: Expense): Long

    suspend fun insertAll(expenses: List<Expense>)

    suspend fun delete(id: Long)

    /** Moves every expense from one category to another (used before deleting a category). */
    suspend fun reassignCategory(fromCategoryId: Long, toCategoryId: Long)
}

interface CategoryRepository {
    fun observeAll(): Flow<List<Category>>
    suspend fun getAll(): List<Category>
    suspend fun upsert(category: Category): Long
    suspend fun setBudget(categoryId: Long, budget: Money?)
    suspend fun delete(id: Long)
}
