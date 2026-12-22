package dev.omar.expenses.ui.expenses

import androidx.lifecycle.ViewModel
import androidx.lifecycle.ViewModelProvider.AndroidViewModelFactory.Companion.APPLICATION_KEY
import androidx.lifecycle.viewModelScope
import androidx.lifecycle.viewmodel.initializer
import androidx.lifecycle.viewmodel.viewModelFactory
import dev.omar.expenses.ExpenseApp
import dev.omar.expenses.core.ExpenseTracker
import dev.omar.expenses.core.model.Category
import dev.omar.expenses.core.model.Expense
import dev.omar.expenses.core.model.ExpenseFilter
import dev.omar.expenses.core.model.ExpenseWithCategory
import dev.omar.expenses.core.model.Money
import dev.omar.expenses.core.model.sumOfMoney
import kotlinx.coroutines.ExperimentalCoroutinesApi
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.SharingStarted
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.combine
import kotlinx.coroutines.flow.flatMapLatest
import kotlinx.coroutines.flow.stateIn
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch
import java.time.LocalDate

/** Everything the list screen renders. Immutable: a new instance per change. */
data class ExpenseListUiState(
    val groups: List<DayGroup> = emptyList(),
    val categories: List<Category> = emptyList(),
    val filter: ExpenseFilter = ExpenseFilter(),
    val total: Money = Money.ZERO,
    val loading: Boolean = true,
)

/** Expenses grouped under a sticky date header. */
data class DayGroup(val date: LocalDate, val total: Money, val items: List<ExpenseWithCategory>)

/**
 * MVVM: the ViewModel turns repository flows into a single [StateFlow] of UI
 * state and exposes intent-like functions (`onQueryChange`, `delete`, …).
 * The screen never talks to the database directly.
 */
@OptIn(ExperimentalCoroutinesApi::class)
class ExpenseListViewModel(private val tracker: ExpenseTracker) : ViewModel() {

    private val filter = MutableStateFlow(ExpenseFilter())

    /** The most recently deleted expense, kept so the snackbar can undo it. */
    private var lastDeleted: Expense? = null

    val state: StateFlow<ExpenseListUiState> =
        combine(
            // flatMapLatest cancels the previous query as soon as the filter changes.
            filter.flatMapLatest { tracker.observeExpenses(it) },
            tracker.observeCategories(),
            filter,
        ) { items, categories, f ->
            ExpenseListUiState(
                groups = groupByDay(items),
                categories = categories,
                filter = f,
                total = items.sumOfMoney { it.expense.amount },
                loading = false,
            )
        }.stateIn(
            scope = viewModelScope,
            // Keep the upstream alive 5s after the UI stops collecting, so a
            // configuration change (rotation) doesn't re-run the query.
            started = SharingStarted.WhileSubscribed(5_000),
            initialValue = ExpenseListUiState(),
        )

    fun onQueryChange(query: String) = filter.update { it.copy(query = query) }

    fun toggleCategory(id: Long) = filter.update {
        it.copy(categoryIds = if (id in it.categoryIds) it.categoryIds - id else it.categoryIds + id)
    }

    fun clearFilters() {
        filter.value = ExpenseFilter()
    }

    fun delete(expense: Expense) = viewModelScope.launch {
        lastDeleted = expense
        tracker.delete(expense.id)
    }

    fun undoDelete() = viewModelScope.launch {
        lastDeleted?.let { tracker.restore(it) }
        lastDeleted = null
    }

    companion object {
        fun groupByDay(items: List<ExpenseWithCategory>): List<DayGroup> =
            items.groupBy { it.expense.date }
                .map { (date, list) -> DayGroup(date, list.sumOfMoney { it.expense.amount }, list) }
                .sortedByDescending { it.date }

        val Factory = viewModelFactory {
            initializer {
                val app = this[APPLICATION_KEY] as ExpenseApp
                ExpenseListViewModel(app.container.tracker)
            }
        }
    }
}
