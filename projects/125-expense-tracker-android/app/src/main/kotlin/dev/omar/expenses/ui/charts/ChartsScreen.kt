package dev.omar.expenses.ui.charts

import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.KeyboardArrowLeft
import androidx.compose.material.icons.automirrored.filled.KeyboardArrowRight
import androidx.compose.material3.Card
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Text
import androidx.compose.material3.TopAppBar
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import androidx.lifecycle.viewmodel.compose.viewModel
import dev.omar.expenses.core.analytics.BudgetLevel
import dev.omar.expenses.core.analytics.BudgetStatus
import dev.omar.expenses.core.analytics.CategorySlice
import dev.omar.expenses.ui.theme.BudgetColors
import dev.omar.expenses.ui.theme.toColor
import java.time.format.DateTimeFormatter
import kotlin.math.abs

private val monthFormat = DateTimeFormatter.ofPattern("MMMM yyyy")

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun ChartsScreen(
    contentPadding: PaddingValues,
    viewModel: ChartsViewModel = viewModel(factory = ChartsViewModel.Factory),
) {
    val state by viewModel.state.collectAsStateWithLifecycle()
    val summary = state.summary

    Scaffold(modifier = Modifier.padding(contentPadding), topBar = { TopAppBar(title = { Text("Insights") }) }) { inner ->
        LazyColumn(
            contentPadding = PaddingValues(16.dp),
            verticalArrangement = Arrangement.spacedBy(16.dp),
            modifier = Modifier.padding(inner),
        ) {
            item {
                Row(verticalAlignment = Alignment.CenterVertically, modifier = Modifier.fillMaxWidth()) {
                    IconButton(onClick = viewModel::previousMonth) {
                        Icon(Icons.AutoMirrored.Filled.KeyboardArrowLeft, contentDescription = "Previous month")
                    }
                    Text(
                        state.month.format(monthFormat),
                        style = MaterialTheme.typography.titleLarge,
                        modifier = Modifier.weight(1f),
                    )
                    IconButton(onClick = viewModel::nextMonth, enabled = state.canGoForward) {
                        Icon(Icons.AutoMirrored.Filled.KeyboardArrowRight, contentDescription = "Next month")
                    }
                }
            }

            if (summary == null) return@LazyColumn

            item {
                Card {
                    Column(Modifier.padding(16.dp)) {
                        StatRow(
                            "Expenses" to summary.expenseCount.toString(),
                            "Per day" to summary.averagePerDay.format(),
                            "vs last month" to (summary.changeVsPreviousMonth?.let { formatChange(it) } ?: "—"),
                        )
                    }
                }
            }

            item {
                Card {
                    Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
                        Text("By category", style = MaterialTheme.typography.titleMedium)
                        if (summary.slices.isEmpty()) {
                            Text("Nothing spent this month.")
                        } else {
                            DonutChart(summary.slices, summary.total, Modifier.fillMaxWidth(0.7f).align(Alignment.CenterHorizontally))
                            summary.slices.forEach { LegendRow(it) }
                        }
                    }
                }
            }

            item {
                Card {
                    Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
                        Text("Last 6 months", style = MaterialTheme.typography.titleMedium)
                        MonthlyBarChart(state.trend, selected = state.month)
                    }
                }
            }

            if (summary.budgets.isNotEmpty()) {
                item { Text("Budgets", style = MaterialTheme.typography.titleMedium) }
                items(summary.budgets, key = { it.category.id }) { BudgetRow(it) }
            }
        }
    }
}

private fun formatChange(pct: Double): String =
    (if (pct >= 0) "▲ " else "▼ ") + "%.0f%%".format(abs(pct))

@Composable
private fun StatRow(vararg stats: Pair<String, String>) {
    Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween) {
        stats.forEach { (label, value) ->
            Column {
                Text(label, style = MaterialTheme.typography.labelMedium)
                Text(value, style = MaterialTheme.typography.titleMedium)
            }
        }
    }
}

@Composable
private fun LegendRow(slice: CategorySlice) {
    Row(verticalAlignment = Alignment.CenterVertically) {
        Box(Modifier.size(12.dp).background(slice.category?.colorArgb?.toColor() ?: MaterialTheme.colorScheme.outline, CircleShape))
        Spacer(Modifier.width(8.dp))
        Text("${slice.category?.icon ?: ""} ${slice.category?.name ?: "Other"}", modifier = Modifier.weight(1f))
        Text("${slice.percent}%", style = MaterialTheme.typography.labelLarge)
        Spacer(Modifier.width(12.dp))
        Text(slice.total.format(), style = MaterialTheme.typography.bodyMedium)
    }
}

@Composable
fun BudgetRow(status: BudgetStatus) {
    val color = when (status.level) {
        BudgetLevel.ON_TRACK -> BudgetColors.onTrack
        BudgetLevel.WARNING -> BudgetColors.warning
        BudgetLevel.OVER -> BudgetColors.over
    }
    Card {
        Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
            Row {
                Text("${status.category.icon} ${status.category.name}", modifier = Modifier.weight(1f))
                Text("${status.spent.format()} / ${status.limit.format()}")
            }
            LinearProgressIndicator(
                progress = { status.ratio.toFloat().coerceIn(0f, 1f) },
                color = color,
                modifier = Modifier.fillMaxWidth(),
            )
            Text(
                if (status.level == BudgetLevel.OVER) "Over by ${(-status.remaining).format()}"
                else "${status.remaining.format()} left",
                style = MaterialTheme.typography.bodySmall,
                color = color,
            )
        }
    }
}
