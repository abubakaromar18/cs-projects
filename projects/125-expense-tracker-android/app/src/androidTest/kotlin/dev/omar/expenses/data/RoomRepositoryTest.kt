package dev.omar.expenses.data

import android.database.sqlite.SQLiteConstraintException
import androidx.test.core.app.ApplicationProvider
import androidx.test.ext.junit.runners.AndroidJUnit4
import dev.omar.expenses.core.ExpenseTracker
import dev.omar.expenses.core.model.DefaultCategories
import dev.omar.expenses.core.model.Money
import dev.omar.expenses.core.validation.ExpenseDraft
import dev.omar.expenses.core.validation.ValidationResult
import dev.omar.expenses.data.local.AppDatabase
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.test.runTest
import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Before
import org.junit.Test
import org.junit.runner.RunWith
import java.time.LocalDate
import java.time.YearMonth

/**
 * Instrumented tests against a real (in-memory) SQLite database through Room.
 * They verify the SQL, type converters, indices and foreign keys that the JVM
 * tests can't. Run on a device/emulator with `./gradlew :app:connectedAndroidTest`.
 */
@RunWith(AndroidJUnit4::class)
class RoomRepositoryTest {
    private lateinit var db: AppDatabase
    private lateinit var expenses: RoomExpenseRepository
    private lateinit var categories: RoomCategoryRepository
    private lateinit var tracker: ExpenseTracker

    @Before fun setUp() {
        db = AppDatabase.inMemory(ApplicationProvider.getApplicationContext())
        expenses = RoomExpenseRepository(db)
        categories = RoomCategoryRepository(db)
        tracker = ExpenseTracker(expenses, categories) { LocalDate.parse("2026-07-20") }
    }

    @After fun tearDown() = db.close()

    private suspend fun id(name: String) = categories.getAll().first { it.name == name }.id

    @Test fun seedsDefaultCategories() = runTest {
        assertEquals(DefaultCategories.all.map { it.name }.sorted(), categories.getAll().map { it.name }.sorted())
    }

    @Test fun upsertInsertsThenUpdatesAndDatesRoundTrip() = runTest {
        val r = tracker.save(ExpenseDraft("4.20", id("Food"), LocalDate.parse("2026-07-01"), "Coffee")) as ValidationResult.Valid
        val newId = r.expense.id
        tracker.save(ExpenseDraft("5.00", id("Food"), LocalDate.parse("2026-07-02"), "Coffee", id = newId))
        val stored = expenses.getById(newId)!!
        assertEquals(Money(500), stored.amount)
        assertEquals(LocalDate.parse("2026-07-02"), stored.date)
        assertEquals(1, expenses.observeAll().first().size)
    }

    @Test fun rangeQueryIsInclusive() = runTest {
        listOf("2026-06-30", "2026-07-01", "2026-07-31", "2026-08-01").forEach {
            tracker.save(ExpenseDraft("1", id("Bills"), LocalDate.parse(it)))
        }
        val july = expenses.observeBetween(LocalDate.parse("2026-07-01"), LocalDate.parse("2026-07-31")).first()
        assertEquals(listOf("2026-07-31", "2026-07-01"), july.map { it.date.toString() })
    }

    @Test fun summaryAndSqlAggregationAgree() = runTest {
        tracker.save(ExpenseDraft("30", id("Food"), LocalDate.parse("2026-07-03")))
        tracker.save(ExpenseDraft("10", id("Food"), LocalDate.parse("2026-07-04")))
        tracker.save(ExpenseDraft("60", id("Housing"), LocalDate.parse("2026-07-05")))
        val summary = tracker.observeMonthSummary(YearMonth.of(2026, 7)).first()
        val sql = db.expenseDao().observeTotalsByCategory(LocalDate.parse("2026-07-01"), LocalDate.parse("2026-07-31")).first()
        assertEquals(summary.slices.map { it.category!!.id to it.total.cents }, sql.map { it.categoryId to it.totalCents })
        assertEquals(listOf(60, 40), summary.slices.map { it.percent })
    }

    @Test(expected = SQLiteConstraintException::class)
    fun foreignKeyBlocksDeletingUsedCategory() = runTest {
        tracker.save(ExpenseDraft("1", id("Other"), LocalDate.parse("2026-07-01")))
        categories.delete(id("Other"))
    }

    @Test fun deleteCategoryReassignsFirst() = runTest {
        val r = tracker.save(ExpenseDraft("1", id("Shopping"), LocalDate.parse("2026-07-01"))) as ValidationResult.Valid
        tracker.deleteCategory(id("Shopping"), reassignTo = id("Other"))
        assertEquals(id("Other"), expenses.getById(r.expense.id)!!.categoryId)
        assertNull(categories.getAll().firstOrNull { it.name == "Shopping" })
    }
}
