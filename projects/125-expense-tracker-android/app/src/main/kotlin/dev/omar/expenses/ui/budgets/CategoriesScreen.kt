package dev.omar.expenses.ui.budgets

import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Add
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.FloatingActionButton
import androidx.compose.material3.Icon
import androidx.compose.material3.ListItem
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.TopAppBar
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.unit.dp
import androidx.lifecycle.ViewModel
import androidx.lifecycle.ViewModelProvider.AndroidViewModelFactory.Companion.APPLICATION_KEY
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import androidx.lifecycle.viewModelScope
import androidx.lifecycle.viewmodel.compose.viewModel
import androidx.lifecycle.viewmodel.initializer
import androidx.lifecycle.viewmodel.viewModelFactory
import dev.omar.expenses.ExpenseApp
import dev.omar.expenses.core.ExpenseTracker
import dev.omar.expenses.core.model.Category
import dev.omar.expenses.core.model.Money
import dev.omar.expenses.ui.theme.toColor
import kotlinx.coroutines.flow.SharingStarted
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.stateIn
import kotlinx.coroutines.launch

/** Manage categories and their monthly budgets. */
class CategoriesViewModel(private val tracker: ExpenseTracker) : ViewModel() {
    val categories: StateFlow<List<Category>> =
        tracker.observeCategories().stateIn(viewModelScope, SharingStarted.WhileSubscribed(5_000), emptyList())

    /** Returns an error message, or null on success. Blank input clears the budget. */
    fun setBudget(category: Category, text: String): String? {
        val budget = if (text.isBlank()) null else Money.parse(text) ?: return "Enter a valid amount"
        if (budget != null && !budget.isPositive) return "Budget must be positive"
        viewModelScope.launch { tracker.setBudget(category.id, budget) }
        return null
    }

    fun addCategory(name: String, icon: String): String? {
        if (name.isBlank()) return "Name required"
        if (categories.value.any { it.name.equals(name.trim(), ignoreCase = true) }) return "Already exists"
        val palette = listOf(0xFF7986CB, 0xFFF06292, 0xFFAED581, 0xFF4FC3F7, 0xFFFFD54F, 0xFFFF8A65)
        val color = palette[categories.value.size % palette.size]
        viewModelScope.launch { tracker.addCategory(Category(name = name, colorArgb = color, icon = icon.ifBlank { "🏷️" })) }
        return null
    }

    companion object {
        val Factory = viewModelFactory {
            initializer { CategoriesViewModel((this[APPLICATION_KEY] as ExpenseApp).container.tracker) }
        }
    }
}

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun CategoriesScreen(
    contentPadding: PaddingValues,
    viewModel: CategoriesViewModel = viewModel(factory = CategoriesViewModel.Factory),
) {
    val categories by viewModel.categories.collectAsStateWithLifecycle()
    var editing by remember { mutableStateOf<Category?>(null) }
    var adding by remember { mutableStateOf(false) }

    Scaffold(
        modifier = Modifier.padding(contentPadding),
        topBar = { TopAppBar(title = { Text("Categories & budgets") }) },
        floatingActionButton = {
            FloatingActionButton(onClick = { adding = true }) { Icon(Icons.Default.Add, contentDescription = "Add category") }
        },
    ) { inner ->
        LazyColumn(Modifier.padding(inner)) {
            items(categories, key = { it.id }) { c ->
                ListItem(
                    modifier = Modifier.clickable { editing = c },
                    leadingContent = {
                        Box(Modifier.size(36.dp).background(c.colorArgb.toColor(), CircleShape), contentAlignment = Alignment.Center) {
                            Text(c.icon)
                        }
                    },
                    headlineContent = { Text(c.name) },
                    supportingContent = { Text(c.monthlyBudget?.let { "Budget ${it.format()} / month" } ?: "No budget") },
                )
            }
        }
    }

    editing?.let { c ->
        TextInputDialog(
            title = "Monthly budget for ${c.name}",
            fields = listOf("Amount (blank = none)" to (c.monthlyBudget?.toPlainString() ?: "")),
            numeric = true,
            onDismiss = { editing = null },
            onConfirm = { values -> viewModel.setBudget(c, values[0]).also { if (it == null) editing = null } },
        )
    }
    if (adding) {
        TextInputDialog(
            title = "New category",
            fields = listOf("Name" to "", "Emoji icon" to ""),
            onDismiss = { adding = false },
            onConfirm = { values -> viewModel.addCategory(values[0], values[1]).also { if (it == null) adding = false } },
        )
    }
}

/** Small reusable dialog; [onConfirm] returns an error to display, or null to close. */
@Composable
private fun TextInputDialog(
    title: String,
    fields: List<Pair<String, String>>,
    onDismiss: () -> Unit,
    onConfirm: (List<String>) -> String?,
    numeric: Boolean = false,
) {
    var values by remember { mutableStateOf(fields.map { it.second }) }
    var error by remember { mutableStateOf<String?>(null) }
    AlertDialog(
        onDismissRequest = onDismiss,
        title = { Text(title) },
        text = {
            Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                fields.forEachIndexed { i, (label, _) ->
                    OutlinedTextField(
                        value = values[i],
                        onValueChange = { v -> values = values.toMutableList().also { it[i] = v }; error = null },
                        label = { Text(label) },
                        singleLine = true,
                        keyboardOptions = if (numeric) KeyboardOptions(keyboardType = KeyboardType.Decimal) else KeyboardOptions.Default,
                        modifier = Modifier.fillMaxWidth(),
                    )
                }
                error?.let { Text(it, color = MaterialTheme.colorScheme.error) }
            }
        },
        confirmButton = { TextButton(onClick = { error = onConfirm(values) }) { Text("Save") } },
        dismissButton = { TextButton(onClick = onDismiss) { Text("Cancel") } },
    )
}
