package dev.omar.expenses.core

import dev.omar.expenses.core.model.Money
import dev.omar.expenses.core.model.sum
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

class MoneyTest {

    @Test
    fun parsesCommonInputs() {
        assertEquals(Money(1200), Money.parse("12"))
        assertEquals(Money(1250), Money.parse("12.5"))
        assertEquals(Money(1234), Money.parse(" 12.34 "))
        assertEquals(Money(123456), Money.parse("1,234.56"))
        assertEquals(Money(999), Money.parse("$9.99"))
        assertEquals(Money(50), Money.parse(".5"))
        assertEquals(Money(-50), Money.parse("-0.50"))
    }

    @Test
    fun rejectsInvalidOrOverPreciseInput() {
        assertNull(Money.parse(""))
        assertNull(Money.parse("abc"))
        assertNull(Money.parse("1.999"))
        assertNull(Money.parse("1.2.3"))
        assertNull(Money.parse("12e3"))
        assertNull(Money.parse("99999999999999999999999"))
    }

    @Test
    fun arithmeticIsExact() {
        // The classic floating point trap: 0.1 + 0.2.
        assertEquals(Money.parse("0.30"), Money.parse("0.10")!! + Money.parse("0.20")!!)
        assertEquals(Money(300), listOf(Money(100), Money(150), Money(50)).sum())
        assertEquals(Money(-25), Money(75) - Money(100))
        assertEquals(Money(900), Money(300) * 3)
        assertTrue(Money(1) > Money.ZERO)
    }

    @Test(expected = ArithmeticException::class)
    fun overflowIsDetectedNotWrapped() {
        Money(Long.MAX_VALUE) + Money(1)
    }

    @Test
    fun formatsForDisplayAndExport() {
        assertEquals("$1,234.56", Money(123456).format())
        assertEquals("12.30", Money(1230).toPlainString())
        assertEquals("0.05", Money(5).toPlainString())
    }
}
