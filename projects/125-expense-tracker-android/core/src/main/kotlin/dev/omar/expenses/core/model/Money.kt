package dev.omar.expenses.core.model

import java.math.BigDecimal
import java.math.RoundingMode
import java.text.NumberFormat
import java.util.Locale

/**
 * An amount of money stored as an integer number of minor units (cents).
 *
 * Floating point is never used for money: 0.1 + 0.2 != 0.3 in IEEE-754, and
 * those rounding errors accumulate when you sum thousands of expenses. A Long
 * of cents is exact, cheap to store in SQLite (INTEGER column) and fast to add.
 *
 * It is a `value class`, so at runtime it is just a `long` — no boxing overhead
 * in lists or Room entities — while the type system still stops you from
 * accidentally adding a cent count to, say, a category id.
 */
@JvmInline
value class Money(val cents: Long) : Comparable<Money> {

    operator fun plus(other: Money): Money = Money(Math.addExact(cents, other.cents))
    operator fun minus(other: Money): Money = Money(Math.subtractExact(cents, other.cents))
    operator fun times(factor: Int): Money = Money(Math.multiplyExact(cents, factor.toLong()))
    operator fun unaryMinus(): Money = Money(-cents)
    override fun compareTo(other: Money): Int = cents.compareTo(other.cents)

    val isZero: Boolean get() = cents == 0L
    val isPositive: Boolean get() = cents > 0L

    /** Exact decimal value, e.g. 1234 cents -> 12.34. */
    fun toBigDecimal(): BigDecimal = BigDecimal.valueOf(cents, 2)

    /** Plain machine-readable form used by CSV export: "12.34", "-0.50". */
    fun toPlainString(): String = toBigDecimal().toPlainString()

    /** Locale-aware display string, e.g. "$1,234.56". */
    fun format(locale: Locale = Locale.US, currencyCode: String = "USD"): String {
        val fmt = NumberFormat.getCurrencyInstance(locale)
        fmt.currency = java.util.Currency.getInstance(currencyCode)
        return fmt.format(toBigDecimal())
    }

    override fun toString(): String = toPlainString()

    companion object {
        val ZERO = Money(0)

        fun ofMajor(units: Long): Money = Money(Math.multiplyExact(units, 100L))

        /**
         * Parses user input such as "12", "12.5", "1,234.56" or "$9.99".
         * Returns null for anything that is not a non-ambiguous amount with at
         * most two decimal places (we refuse to silently round "1.999").
         */
        fun parse(text: String): Money? {
            val cleaned = text.trim().removePrefix("$").replace(",", "").trim()
            if (cleaned.isEmpty()) return null
            if (!AMOUNT_REGEX.matches(cleaned)) return null
            return try {
                val decimal = BigDecimal(cleaned)
                if (decimal.scale() > 2) return null
                Money(decimal.setScale(2, RoundingMode.UNNECESSARY).unscaledValue().longValueExact())
            } catch (e: ArithmeticException) {
                null // too large to fit in a Long
            } catch (e: NumberFormatException) {
                null
            }
        }

        private val AMOUNT_REGEX = Regex("""-?\d+(\.\d*)?|-?\.\d+""")
    }
}

/** Sum of a collection of money values (the stdlib `sum()` only knows numbers). */
fun Iterable<Money>.sum(): Money = fold(Money.ZERO) { acc, m -> acc + m }

inline fun <T> Iterable<T>.sumOfMoney(selector: (T) -> Money): Money =
    fold(Money.ZERO) { acc, item -> acc + selector(item) }
