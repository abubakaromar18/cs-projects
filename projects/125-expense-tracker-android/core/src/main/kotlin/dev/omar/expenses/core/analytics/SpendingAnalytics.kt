package dev.omar.expenses.core.analytics

import dev.omar.expenses.core.model.Category
import dev.omar.expenses.core.model.Expense
import dev.omar.expenses.core.model.Money
import dev.omar.expenses.core.model.sumOfMoney
import java.time.LocalDate
import java.time.YearMonth

/** One wedge of the pie chart. [sweepDegrees] across all slices sums to 360. */
data class CategorySlice(
    val category: Category?,
    val total: Money,
    val fraction: Double,
    /** Whole-number percentage; across all slices these sum to exactly 100. */
    val percent: Int,
    val sweepDegrees: Float,
)

/** One bar of the monthly trend chart. */
data class MonthTotal(val month: YearMonth, val total: Money)

/** One point of the cumulative "spending so far this month" line. */
data class DailyPoint(val date: LocalDate, val dayTotal: Money, val cumulative: Money)

enum class BudgetLevel { ON_TRACK, WARNING, OVER }

data class BudgetStatus(
    val category: Category,
    val spent: Money,
    val limit: Money,
) {
    /** spent / limit, can exceed 1.0 when over budget. */
    val ratio: Double get() = if (limit.isZero) 0.0 else spent.cents.toDouble() / limit.cents
    val remaining: Money get() = limit - spent
    val level: BudgetLevel
        get() = when {
            spent > limit -> BudgetLevel.OVER
            ratio >= WARNING_THRESHOLD -> BudgetLevel.WARNING
            else -> BudgetLevel.ON_TRACK
        }

    companion object {
        const val WARNING_THRESHOLD = 0.8
    }
}

/** Everything the Charts screen needs for one month, computed in one pass. */
data class MonthSummary(
    val month: YearMonth,
    val total: Money,
    val expenseCount: Int,
    val slices: List<CategorySlice>,
    val budgets: List<BudgetStatus>,
    val daily: List<DailyPoint>,
    val averagePerDay: Money,
    /** Percent change versus the previous month, or null if last month was zero. */
    val changeVsPreviousMonth: Double?,
)

/**
 * Pure aggregation functions behind the charts. Nothing here touches Android,
 * a database or a clock, so every function is deterministic and unit-testable.
 *
 * Complexity: each function is a single O(n) grouping pass over the expenses
 * plus an O(k log k) sort over the k categories.
 */
object SpendingAnalytics {

    fun totalsByCategory(expenses: List<Expense>): Map<Long, Money> =
        expenses.groupingBy { it.categoryId }
            .fold(Money.ZERO) { acc, e -> acc + e.amount }

    /**
     * Builds pie-chart slices sorted largest first.
     *
     * Integer percentages are assigned with the *largest remainder method*
     * (Hamilton's method, used for apportioning parliamentary seats): floor every
     * exact percentage, then hand the leftover points to the slices with the
     * largest fractional parts. Naive rounding can give 33+33+33 = 99 or
     * 50+25+26 = 101; this always sums to exactly 100.
     */
    fun slices(expenses: List<Expense>, categories: List<Category>): List<CategorySlice> {
        val byId = categories.associateBy { it.id }
        val totals = totalsByCategory(expenses).filterValues { it.isPositive }
        val grand = totals.values.sumOfMoney { it }
        if (!grand.isPositive) return emptyList()

        val ordered = totals.entries.sortedWith(
            compareByDescending<Map.Entry<Long, Money>> { it.value }.thenBy { it.key },
        )
        val exact = ordered.map { it.value.cents * 100.0 / grand.cents }
        val percents = largestRemainder(exact, target = 100)

        return ordered.mapIndexed { i, (categoryId, total) ->
            val fraction = total.cents.toDouble() / grand.cents
            CategorySlice(
                category = byId[categoryId],
                total = total,
                fraction = fraction,
                percent = percents[i],
                sweepDegrees = (fraction * 360.0).toFloat(),
            )
        }
    }

    /** Apportions [target] integer units proportionally to [exact] (which sums to target). */
    internal fun largestRemainder(exact: List<Double>, target: Int): List<Int> {
        val floors = exact.map { kotlin.math.floor(it).toInt() }.toMutableList()
        var leftover = target - floors.sum()
        exact.indices
            .sortedWith(compareByDescending<Int> { exact[it] - floors[it] }.thenBy { it })
            .forEach { i ->
                if (leftover <= 0) return@forEach
                floors[i]++
                leftover--
            }
        return floors
    }

    /**
     * Totals for every month in [from]..[to] inclusive. Months with no spending
     * are present with a zero total, so the bar chart has no gaps.
     */
    fun monthlyTotals(expenses: List<Expense>, from: YearMonth, to: YearMonth): List<MonthTotal> {
        require(!from.isAfter(to)) { "from ($from) must not be after to ($to)" }
        val byMonth = expenses.groupingBy { YearMonth.from(it.date) }
            .fold(Money.ZERO) { acc, e -> acc + e.amount }
        return generateSequence(from) { it.plusMonths(1) }
            .takeWhile { !it.isAfter(to) }
            .map { MonthTotal(it, byMonth[it] ?: Money.ZERO) }
            .toList()
    }

    /** Running total per day of [month], up to and including [upTo] (or month end). */
    fun dailyCumulative(expenses: List<Expense>, month: YearMonth, upTo: LocalDate? = null): List<DailyPoint> {
        val last = minOf(month.atEndOfMonth(), upTo ?: month.atEndOfMonth())
        if (last.isBefore(month.atDay(1))) return emptyList()
        val byDay = expenses.filter { YearMonth.from(it.date) == month }
            .groupingBy { it.date }
            .fold(Money.ZERO) { acc, e -> acc + e.amount }
        var running = Money.ZERO
        return (1..last.dayOfMonth).map { day ->
            val date = month.atDay(day)
            val dayTotal = byDay[date] ?: Money.ZERO
            running += dayTotal
            DailyPoint(date, dayTotal, running)
        }
    }

    /** Budget progress for every category that has a monthly budget, most-stressed first. */
    fun budgets(expenses: List<Expense>, categories: List<Category>): List<BudgetStatus> {
        val totals = totalsByCategory(expenses)
        return categories
            .mapNotNull { c ->
                val limit = c.monthlyBudget ?: return@mapNotNull null
                BudgetStatus(c, totals[c.id] ?: Money.ZERO, limit)
            }
            .sortedByDescending { it.ratio }
    }

    /**
     * Summarises [month]. [allExpenses] may contain other months too (the
     * previous month is needed for the comparison). [today] decides how many
     * days count toward the daily average for the current, unfinished month.
     */
    fun summarize(
        allExpenses: List<Expense>,
        categories: List<Category>,
        month: YearMonth,
        today: LocalDate,
    ): MonthSummary {
        val inMonth = allExpenses.filter { YearMonth.from(it.date) == month }
        val previous = month.minusMonths(1)
        val total = inMonth.sumOfMoney { it.amount }
        val previousTotal = allExpenses.filter { YearMonth.from(it.date) == previous }.sumOfMoney { it.amount }

        val currentMonth = YearMonth.from(today)
        val daysCounted = when {
            month == currentMonth -> today.dayOfMonth
            month.isAfter(currentMonth) -> 0
            else -> month.lengthOfMonth()
        }
        val average = if (daysCounted == 0) Money.ZERO else Money(total.cents / daysCounted)

        val change = if (previousTotal.isZero) null
        else (total.cents - previousTotal.cents) * 100.0 / previousTotal.cents

        return MonthSummary(
            month = month,
            total = total,
            expenseCount = inMonth.size,
            slices = slices(inMonth, categories),
            budgets = budgets(inMonth, categories),
            daily = dailyCumulative(inMonth, month, upTo = if (month == currentMonth) today else null),
            averagePerDay = average,
            changeVsPreviousMonth = change,
        )
    }
}
