package dev.omar.expenses.ui.charts

import androidx.lifecycle.ViewModel
import androidx.lifecycle.ViewModelProvider.AndroidViewModelFactory.Companion.APPLICATION_KEY
import androidx.lifecycle.viewModelScope
import androidx.lifecycle.viewmodel.initializer
import androidx.lifecycle.viewmodel.viewModelFactory
import dev.omar.expenses.ExpenseApp
import dev.omar.expenses.core.ExpenseTracker
import dev.omar.expenses.core.analytics.MonthSummary
import dev.omar.expenses.core.analytics.MonthTotal
import kotlinx.coroutines.ExperimentalCoroutinesApi
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.SharingStarted
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.combine
import kotlinx.coroutines.flow.flatMapLatest
import kotlinx.coroutines.flow.stateIn
import kotlinx.coroutines.flow.update
import java.time.YearMonth

data class ChartsUiState(
    val month: YearMonth = YearMonth.now(),
    val summary: MonthSummary? = null,
    val trend: List<MonthTotal> = emptyList(),
    val canGoForward: Boolean = false,
)

@OptIn(ExperimentalCoroutinesApi::class)
class ChartsViewModel(private val tracker: ExpenseTracker) : ViewModel() {
    private val month = MutableStateFlow(YearMonth.now())

    val state: StateFlow<ChartsUiState> = month.flatMapLatest { m ->
        combine(tracker.observeMonthSummary(m), tracker.observeMonthlyTrend(m, count = 6)) { summary, trend ->
            ChartsUiState(m, summary, trend, canGoForward = m.isBefore(YearMonth.now()))
        }
    }.stateIn(viewModelScope, SharingStarted.WhileSubscribed(5_000), ChartsUiState())

    fun previousMonth() = month.update { it.minusMonths(1) }
    fun nextMonth() = month.update { if (it.isBefore(YearMonth.now())) it.plusMonths(1) else it }
    fun selectMonth(m: YearMonth) { month.value = m }

    companion object {
        val Factory = viewModelFactory {
            initializer { ChartsViewModel((this[APPLICATION_KEY] as ExpenseApp).container.tracker) }
        }
    }
}
