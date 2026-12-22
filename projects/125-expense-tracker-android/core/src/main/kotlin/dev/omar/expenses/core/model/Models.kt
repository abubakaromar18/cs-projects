package dev.omar.expenses.core.model

import java.time.LocalDate

/**
 * A spending category. [colorArgb] is a 0xAARRGGBB value so the UI layer can
 * build a Compose `Color` from it without the core module depending on Android.
 * [monthlyBudget] is optional — categories without one are simply not tracked
 * against a limit.
 */
data class Category(
    val id: Long = 0,
    val name: String,
    val colorArgb: Long,
    val icon: String,
    val monthlyBudget: Money? = null,
)

/** One recorded expense. `id == 0` means "not persisted yet". */
data class Expense(
    val id: Long = 0,
    val amount: Money,
    val categoryId: Long,
    val date: LocalDate,
    val note: String = "",
)

/** An expense joined with its category — what list rows actually display. */
data class ExpenseWithCategory(val expense: Expense, val category: Category?)

/** The categories a fresh database is seeded with. Icons are emoji to keep the
 *  core module free of any icon-pack dependency. */
object DefaultCategories {
    val all: List<Category> = listOf(
        Category(name = "Food", colorArgb = 0xFFE57373, icon = "🍔"),
        Category(name = "Transport", colorArgb = 0xFF64B5F6, icon = "🚌"),
        Category(name = "Housing", colorArgb = 0xFF81C784, icon = "🏠"),
        Category(name = "Entertainment", colorArgb = 0xFFBA68C8, icon = "🎬"),
        Category(name = "Health", colorArgb = 0xFF4DB6AC, icon = "💊"),
        Category(name = "Shopping", colorArgb = 0xFFFFB74D, icon = "🛍️"),
        Category(name = "Bills", colorArgb = 0xFF90A4AE, icon = "🧾"),
        Category(name = "Other", colorArgb = 0xFFA1887F, icon = "📦"),
    )
}
