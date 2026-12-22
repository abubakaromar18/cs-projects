package dev.omar.expenses

import android.app.Application
import dev.omar.expenses.core.ExpenseTracker
import dev.omar.expenses.data.RoomCategoryRepository
import dev.omar.expenses.data.RoomExpenseRepository
import dev.omar.expenses.data.local.AppDatabase

/**
 * Manual dependency injection: one container object built once per process.
 * For an app this size a DI framework (Hilt/Koin) would add more ceremony than
 * it removes; the container makes every dependency explicit and swappable.
 */
class AppContainer(app: Application) {
    private val database by lazy { AppDatabase.build(app) }
    val tracker: ExpenseTracker by lazy {
        ExpenseTracker(RoomExpenseRepository(database), RoomCategoryRepository(database))
    }
}

class ExpenseApp : Application() {
    lateinit var container: AppContainer
        private set

    override fun onCreate() {
        super.onCreate()
        container = AppContainer(this)
    }
}
