package dev.omar.expenses.data.local

import androidx.room.ColumnInfo
import androidx.room.Entity
import androidx.room.ForeignKey
import androidx.room.Index
import androidx.room.PrimaryKey
import androidx.room.TypeConverter
import dev.omar.expenses.core.model.Category
import dev.omar.expenses.core.model.Expense
import dev.omar.expenses.core.model.Money
import java.time.LocalDate

/**
 * Room table rows. They are deliberately separate from the core domain models:
 * the database schema can evolve (and needs Room annotations) while the domain
 * stays plain Kotlin. Mapping functions at the bottom convert between the two.
 */
@Entity(
    tableName = "categories",
    indices = [Index(value = ["name"], unique = true)],
)
data class CategoryEntity(
    @PrimaryKey(autoGenerate = true) val id: Long = 0,
    val name: String,
    @ColumnInfo(name = "color_argb") val colorArgb: Long,
    val icon: String,
    @ColumnInfo(name = "monthly_budget_cents") val monthlyBudgetCents: Long? = null,
)

@Entity(
    tableName = "expenses",
    foreignKeys = [
        ForeignKey(
            entity = CategoryEntity::class,
            parentColumns = ["id"],
            childColumns = ["category_id"],
            // Refuse to delete a category that still has expenses; the
            // ExpenseTracker reassigns them first, so this is a safety net.
            onDelete = ForeignKey.RESTRICT,
        ),
    ],
    // Index the columns used in WHERE / JOIN so month queries stay O(log n).
    indices = [Index("category_id"), Index("date")],
)
data class ExpenseEntity(
    @PrimaryKey(autoGenerate = true) val id: Long = 0,
    @ColumnInfo(name = "amount_cents") val amountCents: Long,
    @ColumnInfo(name = "category_id") val categoryId: Long,
    val date: LocalDate,
    val note: String,
)

/** Stores LocalDate as its epoch-day number: sortable, compact and range-queryable. */
class Converters {
    @TypeConverter fun fromEpochDay(value: Long?): LocalDate? = value?.let(LocalDate::ofEpochDay)
    @TypeConverter fun toEpochDay(date: LocalDate?): Long? = date?.toEpochDay()
}

fun ExpenseEntity.toDomain() = Expense(id, Money(amountCents), categoryId, date, note)
fun Expense.toEntity() = ExpenseEntity(id, amount.cents, categoryId, date, note)

fun CategoryEntity.toDomain() = Category(id, name, colorArgb, icon, monthlyBudgetCents?.let(::Money))
fun Category.toEntity() = CategoryEntity(id, name, colorArgb, icon, monthlyBudget?.cents)
