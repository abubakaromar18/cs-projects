package dev.omar.expenses.data

import androidx.room.withTransaction
import dev.omar.expenses.core.model.Category
import dev.omar.expenses.core.model.Expense
import dev.omar.expenses.core.model.Money
import dev.omar.expenses.core.repository.CategoryRepository
import dev.omar.expenses.core.repository.ExpenseRepository
import dev.omar.expenses.data.local.AppDatabase
import dev.omar.expenses.data.local.toDomain
import dev.omar.expenses.data.local.toEntity
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.map
import java.time.LocalDate

/** Adapts Room DAOs to the core [ExpenseRepository] interface (Adapter pattern). */
class RoomExpenseRepository(private val db: AppDatabase) : ExpenseRepository {
    private val dao = db.expenseDao()

    override fun observeAll(): Flow<List<Expense>> =
        dao.observeAll().map { rows -> rows.map { it.toDomain() } }

    override fun observeBetween(start: LocalDate, endInclusive: LocalDate): Flow<List<Expense>> =
        dao.observeBetween(start, endInclusive).map { rows -> rows.map { it.toDomain() } }

    override suspend fun getById(id: Long): Expense? = dao.getById(id)?.toDomain()

    override suspend fun upsert(expense: Expense): Long {
        val rowId = dao.upsert(expense.toEntity())
        // @Upsert returns -1 when it performed an UPDATE; the id is then unchanged.
        return if (rowId == -1L) expense.id else rowId
    }

    override suspend fun insertAll(expenses: List<Expense>) =
        db.withTransaction { dao.insertAll(expenses.map { it.copy(id = 0).toEntity() }) }

    override suspend fun delete(id: Long) = dao.delete(id)

    override suspend fun reassignCategory(fromCategoryId: Long, toCategoryId: Long) =
        dao.reassignCategory(fromCategoryId, toCategoryId)
}

class RoomCategoryRepository(private val db: AppDatabase) : CategoryRepository {
    private val dao = db.categoryDao()

    override fun observeAll(): Flow<List<Category>> = dao.observeAll().map { rows -> rows.map { it.toDomain() } }

    override suspend fun getAll(): List<Category> = dao.getAll().map { it.toDomain() }

    override suspend fun upsert(category: Category): Long {
        val rowId = dao.upsert(category.toEntity())
        return if (rowId == -1L) category.id else rowId
    }

    override suspend fun setBudget(categoryId: Long, budget: Money?) = dao.setBudget(categoryId, budget?.cents)

    override suspend fun delete(id: Long) = dao.delete(id)
}
