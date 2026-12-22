package dev.omar.expenses.data.local

import android.content.ContentValues
import android.content.Context
import android.database.sqlite.SQLiteDatabase
import androidx.room.Database
import androidx.room.Room
import androidx.room.RoomDatabase
import androidx.room.TypeConverters
import androidx.sqlite.db.SupportSQLiteDatabase
import dev.omar.expenses.core.model.DefaultCategories

@Database(
    entities = [ExpenseEntity::class, CategoryEntity::class],
    version = 1,
    exportSchema = true,
)
@TypeConverters(Converters::class)
abstract class AppDatabase : RoomDatabase() {
    abstract fun expenseDao(): ExpenseDao
    abstract fun categoryDao(): CategoryDao

    companion object {
        private const val NAME = "expenses.db"

        /**
         * Seeds the default categories inside the same transaction that creates
         * the schema, so the very first query already sees them. Using the raw
         * connection here (not the DAOs) avoids re-entering Room while it is
         * still opening the database.
         */
        internal val SeedCallback = object : Callback() {
            override fun onCreate(db: SupportSQLiteDatabase) {
                DefaultCategories.all.forEach { c ->
                    val values = ContentValues().apply {
                        put("name", c.name)
                        put("color_argb", c.colorArgb)
                        put("icon", c.icon)
                        putNull("monthly_budget_cents")
                    }
                    db.insert("categories", SQLiteDatabase.CONFLICT_IGNORE, values)
                }
            }
        }

        fun build(context: Context): AppDatabase =
            Room.databaseBuilder(context.applicationContext, AppDatabase::class.java, NAME)
                .addCallback(SeedCallback)
                .build()

        /** Throw-away database for instrumented tests (seeded like the real one). */
        fun inMemory(context: Context): AppDatabase =
            Room.inMemoryDatabaseBuilder(context, AppDatabase::class.java)
                .addCallback(SeedCallback)
                .allowMainThreadQueries()
                .build()
    }
}
