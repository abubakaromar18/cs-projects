package dev.omar.expenses.core

import dev.omar.expenses.core.model.Category
import dev.omar.expenses.core.model.DefaultCategories
import dev.omar.expenses.core.model.ExpenseFilter
import dev.omar.expenses.core.model.Money
import dev.omar.expenses.core.repository.InMemoryCategoryRepository
import dev.omar.expenses.core.repository.InMemoryExpenseRepository
import dev.omar.expenses.core.validation.ExpenseDraft
import dev.omar.expenses.core.validation.Field
import dev.omar.expenses.core.validation.ValidationResult
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.runBlocking
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test
import java.time.LocalDate
import java.time.YearMonth

class ExpenseTrackerTest {
    private val today = LocalDate.parse("2026-05-15")
    private val expenses = InMemoryExpenseRepository()
    private val categories = InMemoryCategoryRepository(DefaultCategories.all)
    private val tracker = ExpenseTracker(expenses, categories) { today }

    private suspend fun idOf(name: String) = categories.getAll().first { it.name == name }.id

    private suspend fun add(amount: String, cat: String, date: String = "2026-05-10", note: String = ""): Long {
        val r = tracker.save(ExpenseDraft(amount, idOf(cat), LocalDate.parse(date), note))
        return (r as ValidationResult.Valid).expense.id
    }

    @Test
    fun saveValidatesEveryField() = runBlocking {
        val r = tracker.save(ExpenseDraft("0", null, today.plusDays(1), "x".repeat(201)))
        r as ValidationResult.Invalid
        assertEquals(setOf(Field.AMOUNT, Field.CATEGORY, Field.DATE, Field.NOTE), r.errors.keys)

        val unknownCat = tracker.save(ExpenseDraft("5", 999, today)) as ValidationResult.Invalid
        assertEquals("Unknown category", unknownCat.errors[Field.CATEGORY])

        assertTrue(expenses.observeAll().first().isEmpty())
    }

    @Test
    fun saveInsertsThenUpdates() = runBlocking {
        val id = add("12.50", "Food", note = "  pizza  ")
        val saved = tracker.get(id)!!
        assertEquals(Money(1250), saved.amount)
        assertEquals("pizza", saved.note) // trimmed

        tracker.save(ExpenseDraft("20", idOf("Food"), saved.date, "pizza + drinks", id = id))
        assertEquals(1, expenses.observeAll().first().size)
        assertEquals(Money(2000), tracker.get(id)!!.amount)
    }

    @Test
    fun deleteAndUndoRestoresSameRow() = runBlocking {
        val id = add("3", "Transport")
        val before = tracker.get(id)!!
        tracker.delete(id)
        assertNull(tracker.get(id))
        tracker.restore(before)
        assertEquals(before, tracker.get(id))
    }

    @Test
    fun observeExpensesJoinsAndFilters() = runBlocking {
        add("10", "Food", "2026-05-01", "Groceries")
        add("25", "Transport", "2026-05-02", "Train pass")
        add("4", "Food", "2026-04-20", "Coffee")

        val all = tracker.observeExpenses().first()
        assertEquals(3, all.size)
        assertEquals("2026-05-02", all.first().expense.date.toString()) // newest first
        assertEquals("Transport", all.first().category?.name)

        val foodOnly = tracker.observeExpenses(ExpenseFilter(categoryIds = setOf(idOf("Food")))).first()
        assertEquals(2, foodOnly.size)

        val search = tracker.observeExpenses(ExpenseFilter(query = "train")).first()
        assertEquals(listOf("Train pass"), search.map { it.expense.note })

        val byCategoryName = tracker.observeExpenses(ExpenseFilter(query = "food")).first()
        assertEquals(2, byCategoryName.size)

        val may = tracker.observeExpenses(
            ExpenseFilter(from = LocalDate.parse("2026-05-01"), to = LocalDate.parse("2026-05-31"), minAmount = Money.ofMajor(11)),
        ).first()
        assertEquals(listOf("Train pass"), may.map { it.expense.note })
    }

    @Test
    fun monthSummaryIsLiveAndUsesBudgets() = runBlocking {
        tracker.setBudget(idOf("Food"), Money.ofMajor(50))
        add("40", "Food", "2026-04-03")
        add("30", "Food", "2026-05-03")
        add("30", "Bills", "2026-05-04")

        val summary = tracker.observeMonthSummary(YearMonth.of(2026, 5)).first()
        assertEquals(Money.ofMajor(60), summary.total)
        assertEquals(50.0, summary.changeVsPreviousMonth!!, 1e-9)
        assertEquals(listOf(50, 50), summary.slices.map { it.percent })
        assertEquals(Money.ofMajor(20), summary.budgets.single().remaining)

        // The flow re-emits after a write: add more food and the budget goes over.
        add("25", "Food", "2026-05-12")
        val updated = tracker.observeMonthSummary(YearMonth.of(2026, 5)).first()
        assertEquals(Money.ofMajor(-5), updated.budgets.single().remaining)
    }

    @Test
    fun trendCoversRequestedMonths() = runBlocking {
        add("10", "Food", "2026-01-10")
        add("20", "Food", "2026-05-10")
        val trend = tracker.observeMonthlyTrend(YearMonth.of(2026, 5), count = 6).first()
        assertEquals(6, trend.size)
        assertEquals(YearMonth.of(2025, 12), trend.first().month)
        assertEquals(listOf(0L, 1000L, 0L, 0L, 0L, 2000L), trend.map { it.total.cents })
    }

    @Test
    fun deletingCategoryReassignsItsExpenses() = runBlocking {
        val custom = tracker.addCategory(Category(name = "  Gym ", colorArgb = 0xFF000000, icon = "🏋️"))
        assertEquals("Gym", categories.getAll().first { it.id == custom }.name)
        val id = add("45", "Gym")
        tracker.deleteCategory(custom, reassignTo = idOf("Health"))
        assertEquals(idOf("Health"), tracker.get(id)!!.categoryId)
        assertTrue(categories.getAll().none { it.id == custom })
    }

    @Test(expected = IllegalArgumentException::class)
    fun duplicateCategoryNamesAreRejected() = runBlocking<Unit> {
        tracker.addCategory(Category(name = "food", colorArgb = 0, icon = "?"))
    }

    @Test
    fun csvBackupRoundTripsThroughTracker() = runBlocking {
        add("12.34", "Food", "2026-05-01", "Tacos, al pastor")
        add("9", "Shopping", "2026-05-02")
        val csv = tracker.exportCsv()

        val fresh = ExpenseTracker(InMemoryExpenseRepository(), InMemoryCategoryRepository(DefaultCategories.all)) { today }
        val report = fresh.importCsv(csv + "2026-05-03,1.00,Mystery,\n")
        assertTrue(report.errors.isEmpty())
        val restored = fresh.observeExpenses().first()
        assertEquals(3, restored.size)
        assertEquals("Other", restored.first().category?.name) // unknown category -> Other
        assertEquals("Tacos, al pastor", restored.last().expense.note)
    }
}
