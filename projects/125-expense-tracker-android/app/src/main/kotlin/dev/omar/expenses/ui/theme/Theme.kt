package dev.omar.expenses.ui.theme

import android.os.Build
import androidx.compose.foundation.isSystemInDarkTheme
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.darkColorScheme
import androidx.compose.material3.dynamicDarkColorScheme
import androidx.compose.material3.dynamicLightColorScheme
import androidx.compose.material3.lightColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalContext

private val LightColors = lightColorScheme(
    primary = Color(0xFF00696E),
    secondary = Color(0xFF4A6365),
    tertiary = Color(0xFF4E5F7D),
)
private val DarkColors = darkColorScheme(
    primary = Color(0xFF4CD9E0),
    secondary = Color(0xFFB1CBCD),
    tertiary = Color(0xFFB6C7EA),
)

/** Colors used for budget states, consistent across light and dark themes. */
object BudgetColors {
    val onTrack = Color(0xFF2E7D32)
    val warning = Color(0xFFF9A825)
    val over = Color(0xFFC62828)
}

/** Material You: use the wallpaper-derived palette on Android 12+, else our brand colors. */
@Composable
fun ExpenseTheme(dark: Boolean = isSystemInDarkTheme(), content: @Composable () -> Unit) {
    val context = LocalContext.current
    val colors = when {
        Build.VERSION.SDK_INT >= Build.VERSION_CODES.S ->
            if (dark) dynamicDarkColorScheme(context) else dynamicLightColorScheme(context)
        dark -> DarkColors
        else -> LightColors
    }
    MaterialTheme(colorScheme = colors, content = content)
}

/** 0xAARRGGBB stored in the core model -> Compose Color. */
fun Long.toColor(): Color = Color(this.toInt())
