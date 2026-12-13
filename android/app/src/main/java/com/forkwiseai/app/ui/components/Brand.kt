package com.forkwiseai.app.ui.components

import androidx.compose.animation.core.Animatable
import androidx.compose.animation.core.FastOutSlowInEasing
import androidx.compose.animation.core.LinearEasing
import androidx.compose.animation.core.RepeatMode
import androidx.compose.animation.core.animateFloat
import androidx.compose.animation.core.infiniteRepeatable
import androidx.compose.animation.core.rememberInfiniteTransition
import androidx.compose.animation.core.tween
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.Image
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.size
import androidx.compose.material3.MaterialTheme
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.remember
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.StrokeCap
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.graphics.graphicsLayer
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.unit.dp
import com.forkwiseai.app.R
import com.forkwiseai.app.ui.theme.extra
import kotlin.math.PI
import kotlin.math.cos
import kotlin.math.sin

/** The app's mark with a slowly turning ring of colour around it: small, alive, never busy. */
@Composable
fun BrandOrb(modifier: Modifier = Modifier) {
    val time = rememberInfiniteTransition(label = "orb")
    val turn by time.animateFloat(0f, 360f, infiniteRepeatable(tween(7000, easing = LinearEasing)), label = "turn")
    val breath by time.animateFloat(0.94f, 1.04f, infiniteRepeatable(tween(2200, easing = FastOutSlowInEasing), RepeatMode.Reverse), label = "breath")
    // One ink, fading round the ring like light catching an edge.
    val ink = MaterialTheme.colorScheme.onSurface
    val colors = listOf(ink.copy(alpha = 0.04f), ink.copy(alpha = 0.18f), ink.copy(alpha = 0.7f), ink.copy(alpha = 0.18f), ink.copy(alpha = 0.04f))
    Box(modifier, contentAlignment = Alignment.Center) {
        Canvas(Modifier.fillMaxSize().graphicsLayer { rotationZ = turn; scaleX = breath; scaleY = breath }) {
            drawCircle(Brush.sweepGradient(colors), radius = size.minDimension / 2 - 2.dp.toPx(), style = Stroke(1.8.dp.toPx()))
            drawCircle(Brush.radialGradient(listOf(ink.copy(alpha = 0.06f), Color.Transparent)), radius = size.minDimension / 2)
        }
        Image(painterResource(R.drawable.splash_mark), null, Modifier.fillMaxSize(0.62f))
    }
}

private data class Node(val x: Float, val y: Float, val parent: Int, val hue: Hue)

/**
 * The welcome picture: one idea forking into many pieces of work. Branches grow out from the centre,
 * then small lights keep travelling along them, like work moving through a project.
 */
@Composable
fun BrandHero(modifier: Modifier = Modifier) {
    val nodes = remember {
        val list = mutableListOf(Node(0.5f, 0.5f, -1, Hue.Blue))
        val first = listOf(Hue.Teal, Hue.Violet, Hue.Green, Hue.Orange, Hue.Pink)
        first.forEachIndexed { index, hue ->
            val angle = -PI / 2 + index * 2 * PI / first.size
            list.add(Node(0.5f + 0.24f * cos(angle).toFloat(), 0.5f + 0.24f * sin(angle).toFloat(), 0, hue))
        }
        for (index in 1..5) {
            val base = -PI / 2 + (index - 1) * 2 * PI / 5
            for (side in listOf(-0.32, 0.32)) {
                val angle = base + side
                list.add(Node(0.5f + 0.42f * cos(angle).toFloat(), 0.5f + 0.42f * sin(angle).toFloat(), index, list[index].hue))
            }
        }
        list
    }
    val grow = remember { Animatable(0f) }
    LaunchedEffect(Unit) { grow.animateTo(1f, tween(1600, easing = FastOutSlowInEasing)) }
    val time = rememberInfiniteTransition(label = "hero")
    val flow by time.animateFloat(0f, 1f, infiniteRepeatable(tween(2600, easing = LinearEasing)), label = "flow")
    val pulse by time.animateFloat(0f, 1f, infiniteRepeatable(tween(1800, easing = FastOutSlowInEasing), RepeatMode.Reverse), label = "pulse")
    val dark = extra.dark
    val line = MaterialTheme.colorScheme.outline
    val hues = Hue.entries.associateWith { it.color() }
    Box(modifier, contentAlignment = Alignment.Center) {
        Canvas(Modifier.fillMaxSize()) {
            val side = size.minDimension
            val origin = Offset((size.width - side) / 2, (size.height - side) / 2)
            fun at(node: Node) = origin + Offset(node.x * side, node.y * side)
            val g = grow.value
            nodes.forEachIndexed { index, node ->
                if (node.parent < 0) return@forEachIndexed
                val depth = if (node.parent == 0) 0f else 0.45f
                val local = ((g - depth) / 0.55f).coerceIn(0f, 1f)
                if (local <= 0f) return@forEachIndexed
                val from = at(nodes[node.parent])
                val to = from + (at(node) - from) * local
                drawLine(line, from, to, strokeWidth = 1.5.dp.toPx(), cap = StrokeCap.Round)
                if (local >= 1f) {
                    val phase = (flow + index * 0.17f) % 1f
                    val light = from + (at(node) - from) * phase
                    drawCircle(hues.getValue(node.hue).copy(alpha = 0.9f), 2.6.dp.toPx(), light)
                }
            }
            nodes.forEachIndexed { index, node ->
                if (index == 0) return@forEachIndexed
                val depth = if (node.parent == 0) 0.4f else 0.8f
                val local = ((g - depth) / 0.2f).coerceIn(0f, 1f)
                if (local <= 0f) return@forEachIndexed
                val color = hues.getValue(node.hue)
                val radius = (if (node.parent == 0) 9f else 5.5f) * local
                val glow = if (node.parent == 0) 1f + 0.25f * pulse else 1f
                drawCircle(color.copy(alpha = if (dark) 0.22f else 0.15f), (radius * 2.2f * glow).dp.toPx(), at(node))
                drawCircle(color, radius.dp.toPx(), at(node))
            }
        }
        BrandOrb(Modifier.size(84.dp).graphicsLayer { alpha = grow.value; scaleX = 0.6f + 0.4f * grow.value; scaleY = 0.6f + 0.4f * grow.value })
    }
}
