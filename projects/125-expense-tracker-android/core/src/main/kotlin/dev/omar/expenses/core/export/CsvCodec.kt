package dev.omar.expenses.core.export

import dev.omar.expenses.core.model.Category
import dev.omar.expenses.core.model.Expense
import dev.omar.expenses.core.model.Money
import java.time.LocalDate
import java.time.format.DateTimeParseException

data class CsvRowError(val line: Int, val message: String)

data class CsvImport(val expenses: List<Expense>, val errors: List<CsvRowError>)

/**
 * RFC 4180 CSV export/import for backups and spreadsheets.
 *
 * Format: `date,amount,category,note` with ISO-8601 dates and plain decimal
 * amounts. Fields containing a comma, quote, CR or LF are quoted, and embedded
 * quotes are doubled (`"` -> `""`).
 *
 * The parser is a small state machine (a hand-written DFA with states
 * "outside quotes" / "inside quotes" / "just saw a quote inside quotes"), which
 * is what correctly handles commas and newlines inside quoted notes —
 * something `line.split(",")` gets wrong.
 */
object CsvCodec {
    val HEADER = listOf("date", "amount", "category", "note")

    fun export(expenses: List<Expense>, categories: List<Category>): String {
        val names = categories.associate { it.id to it.name }
        val sb = StringBuilder()
        sb.append(HEADER.joinToString(",")).append("\r\n")
        expenses.sortedWith(compareBy<Expense> { it.date }.thenBy { it.id }).forEach { e ->
            val row = listOf(e.date.toString(), e.amount.toPlainString(), names[e.categoryId] ?: "", e.note)
            sb.append(row.joinToString(",") { escape(it) }).append("\r\n")
        }
        return sb.toString()
    }

    fun escape(field: String): String =
        if (field.any { it == ',' || it == '"' || it == '\n' || it == '\r' }) {
            "\"" + field.replace("\"", "\"\"") + "\""
        } else {
            field
        }

    /**
     * Parses CSV text into expenses. Category names are matched case-insensitively
     * against [categories]; unknown names fall back to [fallbackCategoryId] when
     * given, otherwise the row is reported as an error. Bad rows never abort the
     * import — they are collected in [CsvImport.errors] with their line number.
     */
    fun import(text: String, categories: List<Category>, fallbackCategoryId: Long? = null): CsvImport {
        val byName = categories.associateBy { it.name.lowercase() }
        val rows = parse(text)
        if (rows.isEmpty()) return CsvImport(emptyList(), emptyList())

        val (firstLine, header) = rows.first()
        val headerNormalized = header.map { it.trim().lowercase() }
        if (headerNormalized.take(3) != HEADER.take(3)) {
            return CsvImport(emptyList(), listOf(CsvRowError(firstLine, "Expected header '${HEADER.joinToString(",")}'")))
        }

        val expenses = mutableListOf<Expense>()
        val errors = mutableListOf<CsvRowError>()
        for ((line, fields) in rows.drop(1)) {
            if (fields.all { it.isBlank() }) continue
            if (fields.size < 3) {
                errors += CsvRowError(line, "Expected at least 3 columns, got ${fields.size}")
                continue
            }
            val date = try {
                LocalDate.parse(fields[0].trim())
            } catch (e: DateTimeParseException) {
                errors += CsvRowError(line, "Invalid date '${fields[0]}'")
                continue
            }
            val amount = Money.parse(fields[1])
            if (amount == null || !amount.isPositive) {
                errors += CsvRowError(line, "Invalid amount '${fields[1]}'")
                continue
            }
            val categoryId = byName[fields[2].trim().lowercase()]?.id ?: fallbackCategoryId
            if (categoryId == null) {
                errors += CsvRowError(line, "Unknown category '${fields[2]}'")
                continue
            }
            expenses += Expense(amount = amount, categoryId = categoryId, date = date, note = fields.getOrElse(3) { "" })
        }
        return CsvImport(expenses, errors)
    }

    private enum class State { FIELD_START, UNQUOTED, QUOTED, QUOTE_IN_QUOTED }

    /** Returns (1-based starting line number, fields) for every record. */
    fun parse(text: String): List<Pair<Int, List<String>>> {
        val records = mutableListOf<Pair<Int, List<String>>>()
        var fields = mutableListOf<String>()
        val field = StringBuilder()
        var state = State.FIELD_START
        var line = 1
        var recordStartLine = 1
        var i = 0

        fun endField() {
            fields.add(field.toString()); field.clear()
        }
        fun endRecord() {
            endField()
            records.add(recordStartLine to fields)
            fields = mutableListOf()
            recordStartLine = line
        }

        while (i < text.length) {
            val c = text[i]
            when (state) {
                State.FIELD_START, State.UNQUOTED -> when (c) {
                    '"' -> if (state == State.FIELD_START) state = State.QUOTED else field.append(c)
                    ',' -> { endField(); state = State.FIELD_START }
                    '\r', '\n' -> {
                        if (c == '\r' && i + 1 < text.length && text[i + 1] == '\n') i++
                        line++
                        endRecord(); state = State.FIELD_START
                    }
                    else -> { field.append(c); state = State.UNQUOTED }
                }
                State.QUOTED -> when (c) {
                    '"' -> state = State.QUOTE_IN_QUOTED
                    else -> { if (c == '\n') line++; field.append(c) }
                }
                State.QUOTE_IN_QUOTED -> when (c) {
                    '"' -> { field.append('"'); state = State.QUOTED } // escaped quote
                    ',' -> { endField(); state = State.FIELD_START }
                    '\r', '\n' -> {
                        if (c == '\r' && i + 1 < text.length && text[i + 1] == '\n') i++
                        line++
                        endRecord(); state = State.FIELD_START
                    }
                    else -> { field.append(c); state = State.UNQUOTED } // lenient: stray char after closing quote
                }
            }
            i++
        }
        // Flush a final record that isn't newline-terminated.
        if (field.isNotEmpty() || fields.isNotEmpty() || state == State.QUOTE_IN_QUOTED) endRecord()
        return records
    }
}
