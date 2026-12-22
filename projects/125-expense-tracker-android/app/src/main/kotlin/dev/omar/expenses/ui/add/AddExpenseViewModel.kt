package dev.omar.expenses.ui.add

import androidx.lifecycle.SavedStateHandle
import androidx.lifecycle.ViewModel
import androidx.lifecycle.ViewModelProvider.AndroidViewModelFactory.Companion.APPLICATION_KEY
import androidx.lifecycle.createSavedStateHandle
import androidx.lifecycle.viewModelScope
import androidx.lifecycle.viewmodel.initializer
import androidx.lifecycle.viewmodel.viewModelFactory
import dev.omar.expenses.ExpenseApp
import dev.omar.expenses.core.ExpenseTracker
import dev.omar.expenses.core.model.Category
import dev.omar.expenses.core.validation.ExpenseDraft
import dev.omar.expenses.core.validation.Field
import dev.omar.expenses.core.validation.ValidationResult
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch
import java.time.LocalDate

data class AddExpenseUiState(
    val editingId: Long = 0,
    val amount: String = "",
    val categoryId: Long? = null,
    val date: LocalDate = LocalDate.now(),
    val note: String = "",
    val categories: List<Category> = emptyList(),
    val errors: Map<Field, String> = emptyMap(),
    val saving: Boolean = false,
    /** Set once the expense is stored; the screen navigates back when it sees this. */
    val saved: Boolean = false,
) {
    val isEditing: Boolean get() = editingId != 0L
}

/**
 * Form state holder for both "add" and "edit". The expense id comes from the
 * navigation route via [SavedStateHandle], which also survives process death.
 */
class AddExpenseViewModel(
    private val tracker: ExpenseTracker,
    savedState: SavedStateHandle,
) : ViewModel() {

    private val _state = MutableStateFlow(AddExpenseUiState(editingId = savedState.get<Long>(ARG_ID) ?: 0L))
    val state: StateFlow<AddExpenseUiState> = _state.asStateFlow()

    init {
        viewModelScope.launch {
            tracker.observeCategories().collect { cats ->
                _state.update { s -> s.copy(categories = cats, categoryId = s.categoryId ?: cats.firstOrNull()?.id) }
            }
        }
        val id = _state.value.editingId
        if (id != 0L) viewModelScope.launch {
            tracker.get(id)?.let { e ->
                _state.update {
                    it.copy(amount = e.amount.toPlainString(), categoryId = e.categoryId, date = e.date, note = e.note)
                }
            }
        }
    }

    // Editing a field clears its error so feedback feels immediate.
    fun onAmountChange(v: String) = _state.update { it.copy(amount = v, errors = it.errors - Field.AMOUNT) }
    fun onCategoryChange(id: Long) = _state.update { it.copy(categoryId = id, errors = it.errors - Field.CATEGORY) }
    fun onDateChange(d: LocalDate) = _state.update { it.copy(date = d, errors = it.errors - Field.DATE) }
    fun onNoteChange(v: String) = _state.update { it.copy(note = v, errors = it.errors - Field.NOTE) }

    fun save() {
        val s = _state.value
        if (s.saving) return // ignore double taps
        _state.update { it.copy(saving = true) }
        viewModelScope.launch {
            val result = tracker.save(ExpenseDraft(s.amount, s.categoryId, s.date, s.note, id = s.editingId))
            _state.update {
                when (result) {
                    is ValidationResult.Valid -> it.copy(saving = false, saved = true, errors = emptyMap())
                    is ValidationResult.Invalid -> it.copy(saving = false, errors = result.errors)
                }
            }
        }
    }

    companion object {
        const val ARG_ID = "id"

        val Factory = viewModelFactory {
            initializer {
                val app = this[APPLICATION_KEY] as ExpenseApp
                AddExpenseViewModel(app.container.tracker, createSavedStateHandle())
            }
        }
    }
}
