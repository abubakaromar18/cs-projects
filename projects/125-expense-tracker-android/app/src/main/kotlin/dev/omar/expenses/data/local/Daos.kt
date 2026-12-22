package dev.omar.expenses.data.local

import androidx.room.Dao
import androidx.room.Insert
import androidx.room.Query
import androidx.room.Upsert
import kotlinx.coroutines.flow.Flow
import java.time.LocalDate

/**
 * Data-access objects. Room generates the implementations at compile time (via
 * KSP) and verifies every SQL string against the schema, so a typo in a column
 * name is a build error rather than a crash. Functions returning [Flow] are
 * observable queries: Room re-runs them whenever a table they read changes.
 */
@Dao
interface ExpenseDao {
    @Query("SELECT * FROM expenses ORDER BY date DESC, id DESC")
    fun observeAll(): Flow<List<ExpenseEntity>>

    @Query("SELECT * FROM expenses WHERE date BETWEEN :start AND :end ORDER BY date DESC, id DESC")
    fun observeBetween(start: LocalDate, end: LocalDate): Flow<List<ExpenseEntity>>

    @Query("SELECT * FROM expenses WHERE id = :id")
    suspend fun getById(id: Long): ExpenseEntity?

    /** Insert-or-update. Returns the new row id, or -1 when an existing row was updated. */
    @Upsert
    suspend fun upsert(expense: ExpenseEntity): Long

    @Insert
    suspend fun insertAll(expenses: List<ExpenseEntity>)

    @Query("DELETE FROM expenses WHERE id = :id")
    suspend fun delete(id: Long)

    @Query("UPDATE expenses SET category_id = :to WHERE category_id = :from")
    suspend fun reassignCategory(from: Long, to: Long)

    /** SQL-side aggregation: an alternative to aggregating in Kotlin for very large tables. */
    @Query(
        """
        SELECT category_id AS categoryId, SUM(amount_cents) AS totalCents
        FROM expenses WHERE date BETWEEN :start AND :end
        GROUP BY category_id ORDER BY totalCents DESC
        """,
    )
    fun observeTotalsByCategory(start: LocalDate, end: LocalDate): Flow<List<CategoryTotalRow>>
}

data class CategoryTotalRow(val categoryId: Long, val totalCents: Long)

@Dao
interface CategoryDao {
    @Query("SELECT * FROM categories ORDER BY name COLLATE NOCASE")
    fun observeAll(): Flow<List<CategoryEntity>>

    @Query("SELECT * FROM categories ORDER BY name COLLATE NOCASE")
    suspend fun getAll(): List<CategoryEntity>

    @Upsert
    suspend fun upsert(category: CategoryEntity): Long

    @Insert
    suspend fun insertAll(categories: List<CategoryEntity>)

    @Query("UPDATE categories SET monthly_budget_cents = :cents WHERE id = :id")
    suspend fun setBudget(id: Long, cents: Long?)

    @Query("DELETE FROM categories WHERE id = :id")
    suspend fun delete(id: Long)

    @Query("SELECT COUNT(*) FROM categories")
    suspend fun count(): Int
}
