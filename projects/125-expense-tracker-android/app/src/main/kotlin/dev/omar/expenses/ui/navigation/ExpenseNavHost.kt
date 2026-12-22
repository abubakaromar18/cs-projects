package dev.omar.expenses.ui.navigation

import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.List
import androidx.compose.material.icons.filled.Category
import androidx.compose.material.icons.filled.PieChart
import androidx.compose.material3.Icon
import androidx.compose.material3.NavigationBar
import androidx.compose.material3.NavigationBarItem
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.navigation.NavGraph.Companion.findStartDestination
import androidx.navigation.NavType
import androidx.navigation.compose.NavHost
import androidx.navigation.compose.composable
import androidx.navigation.compose.currentBackStackEntryAsState
import androidx.navigation.compose.rememberNavController
import androidx.navigation.navArgument
import dev.omar.expenses.ui.add.AddExpenseScreen
import dev.omar.expenses.ui.add.AddExpenseViewModel
import dev.omar.expenses.ui.budgets.CategoriesScreen
import dev.omar.expenses.ui.charts.ChartsScreen
import dev.omar.expenses.ui.expenses.ExpenseListScreen

/** Route strings in one place so typos can't drift between call sites. */
object Routes {
    const val EXPENSES = "expenses"
    const val CHARTS = "charts"
    const val CATEGORIES = "categories"
    const val EDIT = "edit?${AddExpenseViewModel.ARG_ID}={${AddExpenseViewModel.ARG_ID}}"
    fun edit(id: Long = 0) = "edit?${AddExpenseViewModel.ARG_ID}=$id"
}

private data class TopLevel(val route: String, val label: String, val icon: ImageVector)

private val topLevel = listOf(
    TopLevel(Routes.EXPENSES, "Expenses", Icons.AutoMirrored.Filled.List),
    TopLevel(Routes.CHARTS, "Insights", Icons.Filled.PieChart),
    TopLevel(Routes.CATEGORIES, "Categories", Icons.Filled.Category),
)

@Composable
fun ExpenseNavHost() {
    val nav = rememberNavController()
    val backStack by nav.currentBackStackEntryAsState()
    val current = backStack?.destination?.route

    Scaffold(
        bottomBar = {
            // Hide the bottom bar on the full-screen add/edit form.
            if (current != Routes.EDIT) {
                NavigationBar {
                    topLevel.forEach { dest ->
                        NavigationBarItem(
                            selected = current == dest.route,
                            onClick = {
                                nav.navigate(dest.route) {
                                    // Standard bottom-nav behaviour: one copy of each tab,
                                    // state saved/restored when switching between them.
                                    popUpTo(nav.graph.findStartDestination().id) { saveState = true }
                                    launchSingleTop = true
                                    restoreState = true
                                }
                            },
                            icon = { Icon(dest.icon, contentDescription = null) },
                            label = { Text(dest.label) },
                        )
                    }
                }
            }
        },
    ) { padding ->
        NavHost(navController = nav, startDestination = Routes.EXPENSES) {
            composable(Routes.EXPENSES) {
                ExpenseListScreen(
                    onAdd = { nav.navigate(Routes.edit()) },
                    onEdit = { id -> nav.navigate(Routes.edit(id)) },
                    contentPadding = padding,
                )
            }
            composable(Routes.CHARTS) { ChartsScreen(contentPadding = padding) }
            composable(Routes.CATEGORIES) { CategoriesScreen(contentPadding = padding) }
            composable(
                Routes.EDIT,
                arguments = listOf(navArgument(AddExpenseViewModel.ARG_ID) { type = NavType.LongType; defaultValue = 0L }),
            ) {
                AddExpenseScreen(onDone = { nav.popBackStack() })
            }
        }
    }
}
