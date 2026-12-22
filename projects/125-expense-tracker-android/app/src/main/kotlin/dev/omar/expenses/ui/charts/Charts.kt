package dev.omar.expenses.ui.charts

import androidx.compose.animation.core.Animatable
import androidx.compose.animation.core.tween
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.aspectRatio
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.remember
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.geometry.CornerRadius
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.TextMeasurer
import androidx.compose.ui.text.drawText
import androidx.compose.ui.text.rememberTextMeasurer
import androidx.compose.ui.unit.dp
import dev.omar.expenses.core.analytics.CategorySlice
import dev.omar.expenses.core.analytics.MonthTotal
import dev.omar.expenses.core.model.Money
import dev.omar.expenses.ui.theme.toColor
import java.time.YearMonth
import java.time.format.TextStyle
import java.util.Locale

/**
 * Donut chart drawn directly on a Canvas — no charting library. Each slice is
 * an arc whose sweep angle comes from [CategorySlice.sweepDegrees]; the whole
 * chart animates in by scaling every sweep by an animated progress value.
 */
@Composable
fun DonutChart(slices: List<CategorySlice>, total: Money, modifier: Modifier = Modifier) {
    val progress = remember(slices) { Animatable(0f) }
    LaunchedEffect(slices) { progress.animateTo(1f, tween(durationMillis = 700)) }
    val trackColor = MaterialTheme.colorScheme.surfaceVariant
    val description = slices.joinToString { "${it.category?.name ?: "Other"} ${it.percent}%" }

    Box(modifier.aspectRatio(1f).semantics { contentDescription = "Spending by category: $description" }, contentAlignment = Alignment.Center) {
        Canvas(Modifier.fillMaxWidth().aspectRatio(1f)) {
            val strokeWidth = size.minDimension * 0.16f
            val diameter = size.minDimension - strokeWidth
            val topLeft = Offset((size.width - diameter) / 2, (size.height - diameter) / 2)
            val arcSize = Size(diameter, diameter)

            drawArc(trackColor, 0f, 360f, useCenter = false, topLeft = topLeft, size = arcSize, style = Stroke(strokeWidth))

            var start = -90f // 12 o'clock
            val gap = if (slices.size > 1) 1.5f else 0f
            slices.forEach { slice ->
                val sweep = slice.sweepDegrees * progress.value
                drawArc(
                    color = slice.category?.colorArgb?.toColor() ?: Color.Gray,
                    startAngle = start + gap / 2,
                    sweepAngle = (sweep - gap).coerceAtLeast(0.5f),
                    useCenter = false,
                    topLeft = topLeft,
                    size = arcSize,
                    style = Stroke(strokeWidth),
                )
                start += sweep
            }
        }
        Column(horizontalAlignment = Alignment.CenterHorizontally) {
            Text("Total", style = MaterialTheme.typography.labelMedium)
            Text(total.format(), style = MaterialTheme.typography.headlineSmall)
        }
    }
}

/**
 * Vertical bar chart of monthly totals. Bars are scaled against the largest
 * month ("nice" rounding is skipped to keep the code focused); the selected
 * month is highlighted and each bar is labelled with its short month name.
 */
@Composable
fun MonthlyBarChart(
    data: List<MonthTotal>,
    selected: YearMonth,
    modifier: Modifier = Modifier,
) {
    val measurer = rememberTextMeasurer()
    val barColor = MaterialTheme.colorScheme.primary
    val dimColor = MaterialTheme.colorScheme.primary.copy(alpha = 0.35f)
    val labelStyle = MaterialTheme.typography.labelSmall.copy(color = MaterialTheme.colorScheme.onSurfaceVariant)
    val max = data.maxOfOrNull { it.total.cents }?.takeIf { it > 0 } ?: 1L

    Canvas(modifier.fillMaxWidth().height(180.dp)) {
        if (data.isEmpty()) return@Canvas
        val labelHeight = 18.dp.toPx()
        val chartHeight = size.height - labelHeight
        val slot = size.width / data.size
        val barWidth = slot * 0.6f

        data.forEachIndexed { i, m ->
            val h = chartHeight * (m.total.cents.toFloat() / max)
            val left = i * slot + (slot - barWidth) / 2
            drawRoundRect(
                color = if (m.month == selected) barColor else dimColor,
                topLeft = Offset(left, chartHeight - h),
                size = Size(barWidth, h.coerceAtLeast(2f)),
                cornerRadius = CornerRadius(6.dp.toPx()),
            )
            drawLabel(measurer, m.month.month.getDisplayName(TextStyle.SHORT, Locale.getDefault()), labelStyle, i * slot + slot / 2, chartHeight + 2.dp.toPx())
        }
    }
}

private fun androidx.compose.ui.graphics.drawscope.DrawScope.drawLabel(
    measurer: TextMeasurer,
    text: String,
    style: androidx.compose.ui.text.TextStyle,
    centerX: Float,
    top: Float,
) {
    val layout = measurer.measure(text, style)
    drawText(layout, topLeft = Offset(centerX - layout.size.width / 2f, top))
}
