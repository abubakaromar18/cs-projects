package dev.omar.expenses.ui

import dev.omar.expenses.core.ExpenseTracker
import dev.omar.expenses.core.model.DefaultCategories
import dev.omar.expenses.core.repository.InMemoryCategoryRepository
import dev.omar.expenses.core.repository.InMemoryExpenseRepository
import dev.omar.expenses.core.validation.ExpenseDraft
import dev.omar.expenses.ui.expenses.ExpenseListViewModel
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.ExperimentalCoroutinesApi
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.launch
import kotlinx.coroutines.test.UnconfinedTestDispatcher
import kotlinx.coroutines.test.advanceUntilIdle
import kotlinx.coroutines.test.resetMain
import kotlinx.coroutines.test.runTest
import kotlinx.coroutines.test.setMain
import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Before
import org.junit.Test
import java.time.LocalDate

/**
 * JVM unit test for the list ViewModel. The in-memory repositories from :core
 * replace Room, and the Main dispatcher is swapped for a test dispatcher so
 * `viewModelScope` runs synchronously. Run with `./gradlew :app:testDebugUnitTest`.
 */
@OptIn(ExperimentalCoroutinesApi::class)
class ExpenseListViewModelTest {
    private val dispatcher = UnconfinedTestDispatcher()
    private val today = LocalDate.parse("2026-06-10")
    private lateinit var tracker: ExpenseTracker
    private lateinit var categories: InMemoryCategoryRepository

    @Before fun setUp() {
        Dispatchers.setMain(dispatcher)
        categories = InMemoryCategoryRepository(DefaultCategories.all)
        tracker = ExpenseTracker(InMemoryExpenseRepository(), categories) { today }
    }

    @After fun tearDown() = Dispatchers.resetMain()

    private suspend fun add(amount: String, cat: String, date: String, note: String = "") {
        tracker.save(ExpenseDraft(amount, categories.getAll().first { it.name == cat }.id, LocalDate.parse(date), note))
    }

    @Test fun groupsByDayNewestFirstWithTotals() = runTest(dispatcher) {
        add("10", "Food", "2026-06-01")
        add("5", "Food", "2026-06-01")
        add("20", "Transport", "2026-06-03")
        val vm = ExpenseListViewModel(tracker)
        val job = launch { vm.state.collect {} } // WhileSubscribed needs a collector
        advanceUntilIdle()

        val s = vm.state.value
        assertEquals(listOf("2026-06-03", "2026-06-01"), s.groups.map { it.date.toString() })
        assertEquals(1500L, s.groups[1].total.cents)
        assertEquals(3500L, s.total.cents)
        job.cancel()
    }

    @Test fun searchAndUndoDelete() = runTest(dispatcher) {
        add("10", "Food", "2026-06-01", "Bagels")
        add("20", "Transport", "2026-06-02", "Taxi")
        val vm = ExpenseListViewModel(tracker)
        val job = launch { vm.state.collect {} }

        vm.onQueryChange("bag")
        advanceUntilIdle()
        assertEquals(listOf("Bagels"), vm.state.value.groups.flatMap { it.items }.map { it.expense.note })

        val bagels = vm.state.value.groups.single().items.single().expense
        vm.delete(bagels)
        advanceUntilIdle()
        assertEquals(0, vm.state.value.groups.size)

        vm.undoDelete()
        advanceUntilIdle()
        assertEquals(1, vm.state.value.groups.size)
        assertEquals(2, tracker.observeExpenses().first().size)
        job.cancel()
    }
}
