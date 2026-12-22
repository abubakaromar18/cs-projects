package dev.omar.expenses.core

import dev.omar.expenses.core.analytics.MonthSummary
import dev.omar.expenses.core.analytics.MonthTotal
import dev.omar.expenses.core.analytics.SpendingAnalytics
import dev.omar.expenses.core.export.CsvCodec
import dev.omar.expenses.core.export.CsvImport
import dev.omar.expenses.core.model.Category
import dev.omar.expenses.core.model.Expense
import dev.omar.expenses.core.model.ExpenseFilter
import dev.omar.expenses.core.model.ExpenseWithCategory
import dev.omar.expenses.core.model.Money
import dev.omar.expenses.core.model.applyFilter
import dev.omar.expenses.core.repository.CategoryRepository
import dev.omar.expenses.core.repository.ExpenseRepository
import dev.omar.expenses.core.validation.ExpenseDraft
import dev.omar.expenses.core.validation.ExpenseValidator
import dev.omar.expenses.core.validation.ValidationResult
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.combine
import kotlinx.coroutines.flow.first
import java.time.LocalDate
import java.time.YearMonth

/**
 * Application service ("use-case layer") that the ViewModels talk to.
 *
 * It owns the business rules — validation, how summaries are computed, what
 * happens to expenses when their category is deleted — while the repositories
 * only know how to store things. Keeping this in a plain Kotlin module means
 * the rules are tested on the JVM in milliseconds, without an emulator.
 */
class ExpenseTracker(
    private val expenses: ExpenseRepository,
    private val categories: CategoryRepository,
    private val today: () -> LocalDate = LocalDate::now,
) {
    private val validator = ExpenseValidator(today)

    /** Validates and saves. On success the returned expense carries its new id. */
    suspend fun save(draft: ExpenseDraft): ValidationResult {
        val known = categories.getAll().map { it.id }.toSet()
        return when (val result = validator.validate(draft, known)) {
            is ValidationResult.Invalid -> result
            is ValidationResult.Valid -> {
                val id = expenses.upsert(result.expense)
                ValidationResult.Valid(result.expense.copy(id = id))
            }
        }
    }

    suspend fun delete(id: Long) = expenses.delete(id)

    /** Re-inserts a deleted expense with its original id (snackbar "Undo"). */
    suspend fun restore(expense: Expense) {
        expenses.upsert(expense)
    }

    suspend fun get(id: Long): Expense? = expenses.getById(id)

    fun observeCategories(): Flow<List<Category>> = categories.observeAll()

    /** Expenses joined with their categories and narrowed by [filter]. */
    fun observeExpenses(filter: ExpenseFilter = ExpenseFilter()): Flow<List<ExpenseWithCategory>> =
        combine(expenses.observeAll(), categories.observeAll()) { list, cats ->
            val byId = cats.associateBy { it.id }
            list.map { ExpenseWithCategory(it, byId[it.categoryId]) }.applyFilter(filter)
        }

    /**
     * Live summary for [month]. We load the previous month too, so the
     * month-over-month comparison can be computed in the same pass.
     */
    fun observeMonthSummary(month: YearMonth): Flow<MonthSummary> =
        combine(
            expenses.observeBetween(month.minusMonths(1).atDay(1), month.atEndOfMonth()),
            categories.observeAll(),
        ) { list, cats -> SpendingAnalytics.summarize(list, cats, month, today()) }

    /** Totals for the [count] months ending at [endMonth] (inclusive), oldest first. */
    fun observeMonthlyTrend(endMonth: YearMonth, count: Int = 6): Flow<List<MonthTotal>> {
        require(count >= 1)
        val start = endMonth.minusMonths((count - 1).toLong())
        return combine(expenses.observeBetween(start.atDay(1), endMonth.atEndOfMonth()), categories.observeAll()) { list, _ ->
            SpendingAnalytics.monthlyTotals(list, start, endMonth)
        }
    }

    suspend fun setBudget(categoryId: Long, budget: Money?) {
        require(budget == null || budget.isPositive) { "Budget must be positive" }
        categories.setBudget(categoryId, budget)
    }

    suspend fun addCategory(category: Category): Long {
        require(category.name.isNotBlank()) { "Category name required" }
        return categories.upsert(category.copy(name = category.name.trim()))
    }

    /**
     * Deletes a category without orphaning expenses: they are first moved to
     * [reassignTo]. Deleting the last remaining category is refused.
     */
    suspend fun deleteCategory(id: Long, reassignTo: Long) {
        require(id != reassignTo) { "Cannot reassign a category to itself" }
        val all = categories.getAll()
        require(all.any { it.id == reassignTo }) { "Target category $reassignTo does not exist" }
        expenses.reassignCategory(id, reassignTo)
        categories.delete(id)
    }

    suspend fun exportCsv(): String =
        CsvCodec.export(expenses.observeAll().first(), categories.getAll())

    /** Imports rows; unknown category names land in "Other" when it exists. */
    suspend fun importCsv(text: String): CsvImport {
        val cats = categories.getAll()
        val fallback = cats.firstOrNull { it.name.equals("Other", ignoreCase = true) }?.id
        val result = CsvCodec.import(text, cats, fallback)
        if (result.expenses.isNotEmpty()) expenses.insertAll(result.expenses)
        return result
    }
}
