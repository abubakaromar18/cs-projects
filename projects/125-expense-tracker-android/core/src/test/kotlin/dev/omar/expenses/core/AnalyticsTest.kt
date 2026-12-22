package dev.omar.expenses.core

import dev.omar.expenses.core.analytics.BudgetLevel
import dev.omar.expenses.core.analytics.SpendingAnalytics
import dev.omar.expenses.core.model.Category
import dev.omar.expenses.core.model.Expense
import dev.omar.expenses.core.model.Money
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test
import java.time.LocalDate
import java.time.YearMonth

class AnalyticsTest {
    private val food = Category(1, "Food", 0xFFFF0000, "🍔", monthlyBudget = Money.ofMajor(100))
    private val bus = Category(2, "Transport", 0xFF00FF00, "🚌", monthlyBudget = Money.ofMajor(50))
    private val fun_ = Category(3, "Fun", 0xFF0000FF, "🎬")
    private val cats = listOf(food, bus, fun_)

    private fun e(cents: Long, cat: Long, date: String) =
        Expense(amount = Money(cents), categoryId = cat, date = LocalDate.parse(date))

    @Test
    fun slicesAreSortedAndPercentagesSumTo100() {
        // Three equal parts: naive rounding would give 33+33+33 = 99.
        val list = listOf(e(100, 1, "2026-03-01"), e(100, 2, "2026-03-02"), e(100, 3, "2026-03-03"))
        val slices = SpendingAnalytics.slices(list, cats)
        assertEquals(3, slices.size)
        assertEquals(100, slices.sumOf { it.percent })
        assertEquals(360f, slices.map { it.sweepDegrees }.sum(), 0.01f)
        // Deterministic tie-break by category id: the first slice gets the extra point.
        assertEquals(listOf(34, 33, 33), slices.map { it.percent })
    }

    @Test
    fun slicesOrderLargestFirstAndSkipEmpty() {
        val list = listOf(e(700, 2, "2026-03-01"), e(250, 1, "2026-03-02"), e(50, 1, "2026-03-03"))
        val slices = SpendingAnalytics.slices(list, cats)
        assertEquals(listOf("Transport", "Food"), slices.map { it.category?.name })
        assertEquals(listOf(70, 30), slices.map { it.percent })
        assertTrue(SpendingAnalytics.slices(emptyList(), cats).isEmpty())
    }

    @Test
    fun largestRemainderHandlesManySmallSlices() {
        val exact = List(7) { 100.0 / 7 } // 14.2857… each
        val result = SpendingAnalytics.largestRemainder(exact, 100)
        assertEquals(100, result.sum())
        assertTrue(result.all { it == 14 || it == 15 })
    }

    @Test
    fun monthlyTotalsFillGapsWithZero() {
        val list = listOf(e(1000, 1, "2026-01-15"), e(500, 1, "2026-01-20"), e(300, 2, "2026-03-02"))
        val totals = SpendingAnalytics.monthlyTotals(list, YearMonth.of(2025, 12), YearMonth.of(2026, 3))
        assertEquals(
            listOf(0L, 1500L, 0L, 300L),
            totals.map { it.total.cents },
        )
        assertEquals(YearMonth.of(2025, 12), totals.first().month)
    }

    @Test
    fun dailyCumulativeRunsUpToToday() {
        val month = YearMonth.of(2026, 2)
        val list = listOf(e(100, 1, "2026-02-01"), e(200, 1, "2026-02-03"), e(999, 1, "2026-02-20"))
        val points = SpendingAnalytics.dailyCumulative(list, month, upTo = LocalDate.parse("2026-02-05"))
        assertEquals(5, points.size)
        assertEquals(listOf(100L, 100L, 300L, 300L, 300L), points.map { it.cumulative.cents })
        assertEquals(28, SpendingAnalytics.dailyCumulative(list, month).size)
    }

    @Test
    fun budgetLevels() {
        val list = listOf(
            e(8_500, 1, "2026-03-01"), // food 85 of 100 -> warning
            e(6_000, 2, "2026-03-01"), // transport 60 of 50 -> over
        )
        val budgets = SpendingAnalytics.budgets(list, cats)
        assertEquals(2, budgets.size) // Fun has no budget
        assertEquals("Transport", budgets[0].category.name) // most stressed first
        assertEquals(BudgetLevel.OVER, budgets[0].level)
        assertEquals(Money(-1000), budgets[0].remaining)
        assertEquals(BudgetLevel.WARNING, budgets[1].level)
        assertEquals(
            BudgetLevel.ON_TRACK,
            SpendingAnalytics.budgets(listOf(e(100, 1, "2026-03-01")), cats).first { it.category.id == 1L }.level,
        )
    }

    @Test
    fun summaryComparesWithPreviousMonthAndAveragesElapsedDays() {
        val list = listOf(
            e(10_000, 1, "2026-02-10"),
            e(6_000, 1, "2026-03-02"),
            e(6_000, 2, "2026-03-09"),
        )
        val s = SpendingAnalytics.summarize(list, cats, YearMonth.of(2026, 3), today = LocalDate.parse("2026-03-10"))
        assertEquals(Money(12_000), s.total)
        assertEquals(2, s.expenseCount)
        assertEquals(20.0, s.changeVsPreviousMonth!!, 1e-9)
        assertEquals(Money(1_200), s.averagePerDay) // 120.00 over 10 elapsed days
        assertEquals(10, s.daily.size)

        val feb = SpendingAnalytics.summarize(list, cats, YearMonth.of(2026, 2), today = LocalDate.parse("2026-03-10"))
        assertNull(feb.changeVsPreviousMonth) // January had nothing
        assertEquals(Money(10_000 / 28), feb.averagePerDay) // past month: all 28 days
    }
}
