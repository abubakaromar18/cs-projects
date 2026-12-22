package dev.omar.expenses.core

import dev.omar.expenses.core.export.CsvCodec
import dev.omar.expenses.core.model.Category
import dev.omar.expenses.core.model.Expense
import dev.omar.expenses.core.model.Money
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test
import java.time.LocalDate

class CsvCodecTest {
    private val cats = listOf(
        Category(1, "Food", 0, "🍔"),
        Category(2, "Other", 0, "📦"),
    )

    @Test
    fun escapingFollowsRfc4180() {
        assertEquals("plain", CsvCodec.escape("plain"))
        assertEquals("\"a,b\"", CsvCodec.escape("a,b"))
        assertEquals("\"say \"\"hi\"\"\"", CsvCodec.escape("say \"hi\""))
        assertEquals("\"two\nlines\"", CsvCodec.escape("two\nlines"))
    }

    @Test
    fun parserHandlesQuotesCommasAndNewlines() {
        val text = "a,b,c\r\n1,\"x, y\",\"he said \"\"no\"\"\"\n2,\"multi\nline\",z"
        val rows = CsvCodec.parse(text)
        assertEquals(3, rows.size)
        assertEquals(listOf("1", "x, y", "he said \"no\""), rows[1].second)
        assertEquals(listOf("2", "multi\nline", "z"), rows[2].second)
        assertEquals(3, rows[2].first) // starting line number
    }

    @Test
    fun parserKeepsEmptyTrailingField() {
        assertEquals(listOf("a", "b", ""), CsvCodec.parse("a,b,\n").single().second)
    }

    @Test
    fun exportThenImportRoundTrips() {
        val original = listOf(
            Expense(id = 1, amount = Money(1234), categoryId = 1, date = LocalDate.parse("2026-04-02"), note = "Lunch, with \"Sam\""),
            Expense(id = 2, amount = Money(50), categoryId = 2, date = LocalDate.parse("2026-04-01"), note = "line1\nline2"),
        )
        val csv = CsvCodec.export(original, cats)
        assertTrue(csv.startsWith("date,amount,category,note\r\n2026-04-01,0.50,Other,"))
        val imported = CsvCodec.import(csv, cats)
        assertTrue(imported.errors.isEmpty())
        assertEquals(
            original.sortedBy { it.date }.map { it.copy(id = 0) },
            imported.expenses,
        )
    }

    @Test
    fun badRowsAreReportedWithLineNumbersAndDontAbort() {
        val csv = """
            date,amount,category,note
            2026-01-01,10.00,food,ok
            not-a-date,5,Food,
            2026-01-02,-3,Food,
            2026-01-03,7.25,Groceries,falls back
        """.trimIndent()
        val strict = CsvCodec.import(csv, cats)
        assertEquals(1, strict.expenses.size)
        assertEquals(listOf(3, 4, 5), strict.errors.map { it.line })

        val lenient = CsvCodec.import(csv, cats, fallbackCategoryId = 2)
        assertEquals(2, lenient.expenses.size)
        assertEquals(2L, lenient.expenses.last().categoryId)
    }

    @Test
    fun wrongHeaderIsRejected() {
        val result = CsvCodec.import("foo,bar\n1,2\n", cats)
        assertTrue(result.expenses.isEmpty())
        assertEquals(1, result.errors.size)
    }
}
