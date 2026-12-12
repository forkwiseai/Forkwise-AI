package com.forkwiseai.app.ui.voice

import android.Manifest
import android.content.pm.PackageManager
import androidx.activity.compose.BackHandler
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.animation.AnimatedContent
import androidx.compose.animation.core.LinearEasing
import androidx.compose.animation.core.animateFloatAsState
import androidx.compose.animation.core.infiniteRepeatable
import androidx.compose.animation.core.rememberInfiniteTransition
import androidx.compose.animation.core.spring
import androidx.compose.animation.core.tween
import androidx.compose.animation.core.animateFloat
import androidx.compose.animation.fadeIn
import androidx.compose.animation.fadeOut
import androidx.compose.animation.togetherWith
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.interaction.MutableInteractionSource
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.safeDrawingPadding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.rounded.Close
import androidx.compose.material.icons.rounded.ClosedCaption
import androidx.compose.material.icons.rounded.ClosedCaptionDisabled
import androidx.compose.material.icons.rounded.Mic
import androidx.compose.material.icons.rounded.MicOff
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.Path
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextDirection
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.core.content.ContextCompat
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import androidx.lifecycle.viewmodel.compose.viewModel
import com.forkwiseai.app.R
import com.forkwiseai.app.ui.components.PrimaryButton
import com.forkwiseai.app.ui.components.haptic
import com.forkwiseai.app.ui.theme.extra
import com.forkwiseai.app.voice.Phase
import com.forkwiseai.app.voice.VoiceSession
import kotlin.math.PI
import kotlin.math.cos
import kotlin.math.sin

@Composable
fun VoiceScreen(chatId: String, onClose: () -> Unit, openChat: (String) -> Unit) {
    val context = LocalContext.current
    var allowed by remember { mutableStateOf(ContextCompat.checkSelfPermission(context, Manifest.permission.RECORD_AUDIO) == PackageManager.PERMISSION_GRANTED) }
    val ask = rememberLauncherForActivityResult(ActivityResultContracts.RequestPermission()) { allowed = it }
    LaunchedEffect(Unit) { if (!allowed) ask.launch(Manifest.permission.RECORD_AUDIO) }
    Box(Modifier.fillMaxSize().background(MaterialTheme.colorScheme.background).safeDrawingPadding()) {
        if (!allowed) {
            Column(Modifier.align(Alignment.Center).widthIn(max = 420.dp).padding(32.dp), horizontalAlignment = Alignment.CenterHorizontally) {
                Icon(Icons.Rounded.Mic, null, Modifier.size(40.dp), tint = extra.subtle)
                Spacer(Modifier.height(16.dp))
                Text(stringResource(R.string.voice_permission), textAlign = TextAlign.Center, style = MaterialTheme.typography.bodyLarge, color = extra.subtle)
                Spacer(Modifier.height(24.dp))
                PrimaryButton(stringResource(R.string.voice_allow_mic), Modifier.fillMaxWidth()) { ask.launch(Manifest.permission.RECORD_AUDIO) }
            }
            Control(Icons.Rounded.Close, stringResource(R.string.close), Modifier.align(Alignment.TopStart).padding(12.dp)) { onClose() }
        } else {
            Conversation(chatId, onClose, openChat)
        }
    }
}

@Composable
private fun Conversation(chatId: String, onClose: () -> Unit, openChat: (String) -> Unit) {
    val session: VoiceSession = viewModel()
    val state by session.state.collectAsStateWithLifecycle()
    var captions by rememberSaveable { mutableStateOf(true) }
    val tap = haptic()
    LaunchedEffect(Unit) { session.begin(chatId) }
    DisposableEffect(Unit) { onDispose { session.end() } }
    val finish = {
        session.end()
        if (state.chatId.isNotBlank()) openChat(state.chatId) else onClose()
    }
    BackHandler { finish() }

    Column(Modifier.fillMaxSize(), horizontalAlignment = Alignment.CenterHorizontally) {
        Spacer(Modifier.height(24.dp))
        AnimatedContent(state.phase, transitionSpec = { fadeIn(tween(200)) togetherWith fadeOut(tween(150)) }, label = "phase") { phase ->
            Text(
                stringResource(
                    when (phase) {
                        Phase.Listening, Phase.Starting, Phase.Hearing -> R.string.voice_listening
                        Phase.Thinking -> R.string.voice_thinking
                        Phase.Speaking -> R.string.voice_speaking
                        Phase.Muted -> R.string.voice_paused
                        Phase.Failed -> R.string.voice_unavailable
                    },
                ),
                style = MaterialTheme.typography.titleMedium,
                color = extra.subtle,
            )
        }
        if (state.phase == Phase.Speaking) {
            Text(stringResource(R.string.voice_interrupt_hint), style = MaterialTheme.typography.bodySmall, color = extra.faint, modifier = Modifier.padding(top = 6.dp))
        }
        Box(Modifier.weight(1f).fillMaxWidth(), contentAlignment = Alignment.Center) {
            Orb(
                phase = state.phase,
                level = state.level,
                modifier = Modifier.size(260.dp).clickable(remember { MutableInteractionSource() }, null) { tap(); session.tapOrb() },
            )
        }
        if (captions) {
            Column(Modifier.widthIn(max = 560.dp).fillMaxWidth().padding(horizontal = 28.dp).height(132.dp), verticalArrangement = Arrangement.Bottom) {
                if (state.heard.isNotBlank()) {
                    Text(
                        state.heard, style = MaterialTheme.typography.bodyMedium.copy(textDirection = TextDirection.Content), color = extra.subtle,
                        maxLines = 2, overflow = TextOverflow.Ellipsis, modifier = Modifier.fillMaxWidth(),
                    )
                    Spacer(Modifier.height(8.dp))
                }
                if (state.reply.isNotBlank()) {
                    Text(
                        state.reply.takeLast(220), style = MaterialTheme.typography.bodyLarge.copy(fontSize = 18.sp, lineHeight = 26.sp, textDirection = TextDirection.Content),
                        maxLines = 3, overflow = TextOverflow.Ellipsis, modifier = Modifier.fillMaxWidth(),
                    )
                }
                if (state.error.isNotBlank()) Text(state.error, style = MaterialTheme.typography.bodySmall, color = extra.danger, maxLines = 2)
            }
        } else {
            Spacer(Modifier.height(132.dp))
        }
        Row(Modifier.padding(vertical = 28.dp), horizontalArrangement = Arrangement.spacedBy(28.dp), verticalAlignment = Alignment.CenterVertically) {
            Control(if (captions) Icons.Rounded.ClosedCaption else Icons.Rounded.ClosedCaptionDisabled, stringResource(R.string.voice_captions)) { tap(); captions = !captions }
            Control(
                if (state.phase == Phase.Muted) Icons.Rounded.MicOff else Icons.Rounded.Mic,
                stringResource(if (state.phase == Phase.Muted) R.string.voice_unmute else R.string.voice_mute),
                active = state.phase == Phase.Muted,
            ) { tap(); session.toggleMute() }
            Control(Icons.Rounded.Close, stringResource(R.string.voice_end), danger = true) { tap(); finish() }
        }
    }
}

@Composable
private fun Control(icon: ImageVector, label: String, modifier: Modifier = Modifier, active: Boolean = false, danger: Boolean = false, onClick: () -> Unit) {
    val background = when {
        danger -> extra.danger
        active -> MaterialTheme.colorScheme.onSurface
        else -> MaterialTheme.colorScheme.surfaceContainerHigh
    }
    val tint = when {
        danger -> Color.White
        active -> MaterialTheme.colorScheme.surface
        else -> MaterialTheme.colorScheme.onSurface
    }
    Box(modifier.size(64.dp).clip(CircleShape).background(background).clickable(onClick = onClick), contentAlignment = Alignment.Center) {
        Icon(icon, label, tint = tint, modifier = Modifier.size(26.dp))
    }
}

/** A soft, living shape: it breathes while listening, swells with your voice and ripples while speaking. */
@Composable
private fun Orb(phase: Phase, level: Float, modifier: Modifier) {
    val time = rememberInfiniteTransition(label = "orb")
    val angle by time.animateFloat(0f, (2 * PI).toFloat(), infiniteRepeatable(tween(9000, easing = LinearEasing)), label = "angle")
    val pulse by time.animateFloat(0f, (2 * PI).toFloat(), infiniteRepeatable(tween(2400, easing = LinearEasing)), label = "pulse")
    val voice by animateFloatAsState(if (phase == Phase.Hearing || phase == Phase.Listening) level else 0f, spring(stiffness = 300f), label = "voice")
    val speaking by animateFloatAsState(if (phase == Phase.Speaking) 1f else 0f, tween(400), label = "speaking")
    val thinking by animateFloatAsState(if (phase == Phase.Thinking) 1f else 0f, tween(400), label = "thinking")
    val muted by animateFloatAsState(if (phase == Phase.Muted) 1f else 0f, tween(300), label = "muted")
    val accent = extra.accent
    val surface = MaterialTheme.colorScheme.onSurface
    Canvas(modifier) {
        val center = Offset(size.width / 2, size.height / 2)
        val base = size.minDimension * (0.30f + 0.06f * voice - 0.04f * muted + 0.015f * sin(pulse))
        val wobble = base * (0.035f + 0.10f * speaking * (0.5f + 0.5f * sin(pulse * 3)) + 0.05f * voice + 0.03f * thinking)
        val path = Path()
        val points = 96
        for (index in 0..points) {
            val t = index / points.toFloat() * 2 * PI.toFloat()
            val radius = base + wobble * (sin(3 * t + angle) * 0.6f + sin(5 * t - angle * 1.6f) * 0.4f)
            val x = center.x + radius * cos(t)
            val y = center.y + radius * sin(t)
            if (index == 0) path.moveTo(x, y) else path.lineTo(x, y)
        }
        path.close()
        drawCircle(Brush.radialGradient(listOf(accent.copy(alpha = 0.22f * (1 - muted)), Color.Transparent), center, base * 1.9f), base * 1.9f, center)
        drawPath(
            path,
            Brush.linearGradient(
                listOf(accent.copy(alpha = 0.95f - 0.5f * muted), surface.copy(alpha = 0.85f - 0.4f * muted)),
                Offset(center.x - base * cos(angle), center.y - base * sin(angle)),
                Offset(center.x + base * cos(angle), center.y + base * sin(angle)),
            ),
        )
    }
}
