package dev.omar.expenses.core.validation

import dev.omar.expenses.core.model.Expense
import dev.omar.expenses.core.model.Money
import java.time.LocalDate

/** Raw, unvalidated form input exactly as the user typed it. */
data class ExpenseDraft(
    val amountText: String,
    val categoryId: Long?,
    val date: LocalDate,
    val note: String = "",
    val id: Long = 0,
)

enum class Field { AMOUNT, CATEGORY, DATE, NOTE }

/**
 * Result of validating a draft. Modelled as a sealed type so callers are forced
 * by the compiler to handle both outcomes (`when` must be exhaustive).
 */
sealed interface ValidationResult {
    data class Valid(val expense: Expense) : ValidationResult
    data class Invalid(val errors: Map<Field, String>) : ValidationResult
}

/**
 * Turns an [ExpenseDraft] into an [Expense] or a map of per-field error
 * messages the form can show under each input.
 */
class ExpenseValidator(
    private val today: () -> LocalDate = LocalDate::now,
    private val maxAmount: Money = Money.ofMajor(1_000_000),
) {
    fun validate(draft: ExpenseDraft, knownCategoryIds: Set<Long>): ValidationResult {
        val errors = linkedMapOf<Field, String>()

        val amount = Money.parse(draft.amountText)
        when {
            draft.amountText.isBlank() -> errors[Field.AMOUNT] = "Enter an amount"
            amount == null -> errors[Field.AMOUNT] = "Use a number with up to 2 decimals"
            !amount.isPositive -> errors[Field.AMOUNT] = "Amount must be greater than zero"
            amount > maxAmount -> errors[Field.AMOUNT] = "Amount is unrealistically large"
        }

        when {
            draft.categoryId == null -> errors[Field.CATEGORY] = "Pick a category"
            draft.categoryId !in knownCategoryIds -> errors[Field.CATEGORY] = "Unknown category"
        }

        if (draft.date.isAfter(today())) errors[Field.DATE] = "Date can't be in the future"

        val note = draft.note.trim()
        if (note.length > MAX_NOTE_LENGTH) errors[Field.NOTE] = "Keep notes under $MAX_NOTE_LENGTH characters"

        if (errors.isNotEmpty()) return ValidationResult.Invalid(errors)
        return ValidationResult.Valid(
            Expense(
                id = draft.id,
                amount = amount!!,
                categoryId = draft.categoryId!!,
                date = draft.date,
                note = note,
            ),
        )
    }

    companion object {
        const val MAX_NOTE_LENGTH = 200
    }
}
