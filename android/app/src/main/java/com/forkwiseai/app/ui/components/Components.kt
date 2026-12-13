package com.forkwiseai.app.ui.components

import androidx.compose.animation.core.RepeatMode
import androidx.compose.animation.core.animateFloat
import androidx.compose.animation.core.infiniteRepeatable
import androidx.compose.animation.core.rememberInfiniteTransition
import androidx.compose.animation.core.tween
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ColumnScope
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.RowScope
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.CenterAlignedTopAppBar
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Switch
import androidx.compose.material3.SwitchDefaults
import androidx.compose.material3.Text
import androidx.compose.material3.TopAppBarDefaults
import androidx.compose.material3.rememberTopAppBarState
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.runtime.setValue
import kotlinx.coroutines.launch
import androidx.compose.foundation.interaction.collectIsPressedAsState
import androidx.compose.ui.graphics.graphicsLayer
import androidx.compose.ui.composed
import androidx.compose.ui.draw.alpha
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.hapticfeedback.HapticFeedbackType
import androidx.compose.ui.input.nestedscroll.nestedScroll
import androidx.compose.ui.platform.LocalHapticFeedback
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp
import coil.compose.AsyncImage
import com.forkwiseai.app.R
import com.forkwiseai.app.data.Prefs
import com.forkwiseai.app.ui.theme.extra

/** Content wider than this reads badly on tablets and foldables: it is centred at this width. */
val ReadableWidth = 720.dp

@Composable
fun haptic(): () -> Unit {
    val feedback = LocalHapticFeedback.current
    return { if (Prefs.haptics) feedback.performHapticFeedback(HapticFeedbackType.TextHandleMove) }
}

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun Page(
    title: String,
    onBack: (() -> Unit)?,
    actions: @Composable RowScope.() -> Unit = {},
    floating: @Composable () -> Unit = {},
    content: @Composable (PaddingValues) -> Unit,
) {
    val behavior = TopAppBarDefaults.pinnedScrollBehavior(rememberTopAppBarState())
    Scaffold(
        modifier = Modifier.nestedScroll(behavior.nestedScrollConnection),
        containerColor = MaterialTheme.colorScheme.background,
        floatingActionButton = floating,
        topBar = {
            CenterAlignedTopAppBar(
                title = { Text(title, style = MaterialTheme.typography.titleMedium, maxLines = 1, overflow = TextOverflow.Ellipsis) },
                navigationIcon = {
                    if (onBack != null) {
                        IconButton(onClick = onBack) { Icon(Lc.ArrowBack, stringResource(R.string.back)) }
                    }
                },
                actions = actions,
                scrollBehavior = behavior,
                colors = TopAppBarDefaults.centerAlignedTopAppBarColors(
                    containerColor = MaterialTheme.colorScheme.background,
                    scrolledContainerColor = MaterialTheme.colorScheme.surfaceContainerLow,
                ),
            )
        },
        content = content,
    )
}

@Composable
fun Centered(modifier: Modifier = Modifier, maxWidth: Dp = ReadableWidth, content: @Composable ColumnScope.() -> Unit) {
    Box(modifier.fillMaxWidth(), contentAlignment = Alignment.TopCenter) {
        Column(Modifier.widthIn(max = maxWidth).fillMaxWidth(), content = content)
    }
}

@Composable
fun SectionTitle(text: String) {
    Text(
        text,
        style = MaterialTheme.typography.labelLarge,
        color = extra.subtle,
        modifier = Modifier.padding(start = 20.dp, end = 20.dp, top = 22.dp, bottom = 8.dp),
    )
}

@Composable
fun Group(content: @Composable ColumnScope.() -> Unit) {
    Column(
        Modifier
            .padding(horizontal = 16.dp)
            .fillMaxWidth()
            .clip(MaterialTheme.shapes.large)
            .background(MaterialTheme.colorScheme.surfaceContainerLow),
        content = content,
    )
}

@Composable
fun GroupDivider() {
    HorizontalDivider(Modifier.padding(start = 53.dp), thickness = 0.6.dp, color = MaterialTheme.colorScheme.outlineVariant)
}

/** The app's own colour set for icon tiles: each section has its colour, so lists are easy to scan. */
enum class Hue(val light: Long, val dark: Long) {
    Blue(0xFF2F6FD6, 0xFF7AA8F2),
    Violet(0xFF6A4FD0, 0xFFA592F2),
    Green(0xFF1F8A57, 0xFF5CC58F),
    Orange(0xFFC8641E, 0xFFF0A066),
    Pink(0xFFC23E78, 0xFFF08CB8),
    Teal(0xFF14817F, 0xFF55C6C2),
    Amber(0xFFA87508, 0xFFE8BC55),
    Red(0xFFC43D3D, 0xFFF08A84),
    Slate(0xFF55606E, 0xFFA3ADBA);

    companion object {
        /** A steady colour for something that has only a name (a skill, a project). */
        fun of(name: String): Hue = entries[(name.hashCode() and 0x7fffffff) % (entries.size - 1)]
    }
}

/**
 * Icons are drawn in one ink, like the rest of the interface: colour is kept for meaning
 * (success, warning, danger), not decoration. The hue only survives in the theme previews.
 */
@Composable
fun Hue.color(): Color = MaterialTheme.colorScheme.onSurface.copy(alpha = 0.82f)

/** The real colour of a hue, for the rare places that need it. */
@Composable
fun Hue.vivid(): Color = Color(if (extra.dark) dark else light)

/** An icon on a soft tinted square, like the tiles in system settings. */
@Composable
fun IconTile(icon: ImageVector, hue: Hue, size: Dp = 34.dp) {
    val color = hue.color()
    Box(
        Modifier.size(size).clip(RoundedCornerShape(size * 0.3f)).background(MaterialTheme.colorScheme.surfaceContainerHigh),
        contentAlignment = Alignment.Center,
    ) {
        Icon(icon, null, tint = color, modifier = Modifier.size(size * 0.56f))
    }
}

@Composable
fun ListRow(
    icon: ImageVector?,
    title: String,
    subtitle: String? = null,
    value: String? = null,
    tint: Color = MaterialTheme.colorScheme.onSurface,
    onClick: (() -> Unit)? = null,
    hue: Hue? = null,
    trailing: @Composable (() -> Unit)? = null,
) {
    val tap = haptic()
    Row(
        Modifier
            .fillMaxWidth()
            .then(if (onClick != null) Modifier.clickable { tap(); onClick() } else Modifier)
            .padding(horizontal = 16.dp, vertical = 14.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        if (icon != null) {
            Icon(icon, null, tint = if (tint == MaterialTheme.colorScheme.onSurface) MaterialTheme.colorScheme.onSurface.copy(alpha = 0.78f) else tint, modifier = Modifier.size(21.dp))
            Spacer(Modifier.width(16.dp))
        }
        Column(Modifier.weight(1f)) {
            Text(title, style = MaterialTheme.typography.bodyLarge, color = tint, maxLines = 2, overflow = TextOverflow.Ellipsis)
            if (!subtitle.isNullOrBlank()) {
                Text(subtitle, style = MaterialTheme.typography.bodySmall, color = extra.subtle, modifier = Modifier.padding(top = 2.dp))
            }
        }
        if (value != null) {
            Text(value, style = MaterialTheme.typography.bodyMedium, color = extra.subtle, maxLines = 1, modifier = Modifier.padding(start = 12.dp))
        }
        if (trailing != null) {
            Spacer(Modifier.width(8.dp))
            trailing()
        } else if (onClick != null) {
            Icon(Lc.KeyboardArrowRight, null, tint = extra.faint, modifier = Modifier.padding(start = 6.dp).size(20.dp))
        }
    }
}

@Composable
fun ToggleRow(icon: ImageVector?, title: String, subtitle: String? = null, checked: Boolean, hue: Hue? = null, onChange: (Boolean) -> Unit) {
    ListRow(icon, title, subtitle, onClick = { onChange(!checked) }, hue = hue) {
        Switch(
            checked = checked,
            onCheckedChange = onChange,
            colors = SwitchDefaults.colors(checkedTrackColor = MaterialTheme.colorScheme.primary, checkedThumbColor = MaterialTheme.colorScheme.onPrimary, checkedBorderColor = MaterialTheme.colorScheme.primary, uncheckedBorderColor = MaterialTheme.colorScheme.outline, uncheckedTrackColor = MaterialTheme.colorScheme.surfaceContainerHighest, uncheckedThumbColor = extra.subtle),
        )
    }
}

@Composable
fun Avatar(name: String, url: String, size: Dp = 32.dp) {
    Box(
        Modifier.size(size).clip(CircleShape).background(MaterialTheme.colorScheme.surfaceContainerHighest),
        contentAlignment = Alignment.Center,
    ) {
        Text((name.trim().firstOrNull() ?: '•').uppercase(), style = MaterialTheme.typography.labelLarge, color = MaterialTheme.colorScheme.onSurface)
        if (url.isNotBlank()) {
            AsyncImage(model = url, contentDescription = null, modifier = Modifier.size(size).clip(CircleShape))
        }
    }
}

@Composable
fun Empty(icon: ImageVector, text: String, action: String? = null, onAction: (() -> Unit)? = null) {
    Column(
        Modifier.fillMaxWidth().padding(horizontal = 32.dp, vertical = 64.dp),
        horizontalAlignment = Alignment.CenterHorizontally,
    ) {
        Box(Modifier.size(56.dp).clip(CircleShape).background(MaterialTheme.colorScheme.surfaceContainerHigh), contentAlignment = Alignment.Center) {
            Icon(icon, null, tint = extra.subtle, modifier = Modifier.size(26.dp))
        }
        Spacer(Modifier.height(16.dp))
        Text(text, style = MaterialTheme.typography.bodyMedium, color = extra.subtle, textAlign = TextAlign.Center)
        if (action != null && onAction != null) {
            Spacer(Modifier.height(16.dp))
            Pill(action, onClick = onAction)
        }
    }
}

@Composable
fun Pill(text: String, icon: ImageVector? = null, selected: Boolean = false, onClick: () -> Unit) {
    val tap = haptic()
    val source = androidx.compose.runtime.remember { androidx.compose.foundation.interaction.MutableInteractionSource() }
    val background by androidx.compose.animation.animateColorAsState(if (selected) MaterialTheme.colorScheme.primary else MaterialTheme.colorScheme.surfaceContainerHigh, label = "pill")
    Row(
        Modifier
            .pressScale(source)
            .clip(RoundedCornerShape(50))
            .background(background)
            .clickable(interactionSource = source, indication = androidx.compose.material3.ripple()) { tap(); onClick() }
            .padding(horizontal = 14.dp, vertical = 9.dp),
        verticalAlignment = Alignment.CenterVertically,
        horizontalArrangement = Arrangement.spacedBy(6.dp),
    ) {
        val color = if (selected) MaterialTheme.colorScheme.onPrimary else MaterialTheme.colorScheme.onSurface
        if (icon != null) Icon(icon, null, tint = color, modifier = Modifier.size(17.dp))
        Text(text, style = MaterialTheme.typography.labelLarge, color = color, maxLines = 1)
    }
}

@Composable
fun PrimaryButton(text: String, modifier: Modifier = Modifier, enabled: Boolean = true, busy: Boolean = false, icon: ImageVector? = null, leading: (@Composable (Color) -> Unit)? = null, onClick: () -> Unit) {
    val tap = haptic()
    val background by androidx.compose.animation.animateColorAsState(if (enabled) MaterialTheme.colorScheme.primary else MaterialTheme.colorScheme.surfaceContainerHighest, label = "bg")
    val content = if (enabled) MaterialTheme.colorScheme.onPrimary else extra.subtle
    val source = androidx.compose.runtime.remember { androidx.compose.foundation.interaction.MutableInteractionSource() }
    Box(
        modifier
            .pressScale(source)
            .height(52.dp)
            .clip(RoundedCornerShape(16.dp))
            .background(background)
            .clickable(interactionSource = source, indication = androidx.compose.material3.ripple(), enabled = enabled && !busy) { tap(); onClick() },
        contentAlignment = Alignment.Center,
    ) {
        if (busy) {
            CircularProgressIndicator(Modifier.size(20.dp), color = content, strokeWidth = 2.dp)
        } else {
            Row(verticalAlignment = Alignment.CenterVertically) {
                if (leading != null) {
                    leading(content)
                    Spacer(Modifier.width(10.dp))
                } else if (icon != null) {
                    Icon(icon, null, tint = content, modifier = Modifier.size(20.dp))
                    Spacer(Modifier.width(10.dp))
                }
                Text(text, style = MaterialTheme.typography.labelLarge, color = content)
            }
        }
    }
}

@Composable
fun SecondaryButton(text: String, modifier: Modifier = Modifier, icon: ImageVector? = null, painter: (@Composable () -> Unit)? = null, onClick: () -> Unit) {
    val tap = haptic()
    val source = androidx.compose.runtime.remember { androidx.compose.foundation.interaction.MutableInteractionSource() }
    Box(
        modifier
            .pressScale(source)
            .height(52.dp)
            .clip(RoundedCornerShape(16.dp))
            .border(1.dp, MaterialTheme.colorScheme.outline, RoundedCornerShape(16.dp))
            .clickable(interactionSource = source, indication = androidx.compose.material3.ripple()) { tap(); onClick() },
        contentAlignment = Alignment.Center,
    ) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            if (painter != null) {
                painter()
                Spacer(Modifier.width(10.dp))
            } else if (icon != null) {
                Icon(icon, null, modifier = Modifier.size(20.dp))
                Spacer(Modifier.width(10.dp))
            }
            Text(text, style = MaterialTheme.typography.labelLarge, color = MaterialTheme.colorScheme.onSurface)
        }
    }
}

/** Three dots that breathe while Forkwise works. */
@Composable
fun Breathing(modifier: Modifier = Modifier, color: Color = MaterialTheme.colorScheme.onSurface) {
    val transition = rememberInfiniteTransition(label = "dots")
    Row(modifier, horizontalArrangement = Arrangement.spacedBy(4.dp), verticalAlignment = Alignment.CenterVertically) {
        for (index in 0..2) {
            val alpha by transition.animateFloat(
                initialValue = 0.25f,
                targetValue = 1f,
                animationSpec = infiniteRepeatable(tween(560, delayMillis = index * 160), RepeatMode.Reverse),
                label = "dot$index",
            )
            Box(Modifier.size(6.dp).alpha(alpha).clip(CircleShape).background(color))
        }
    }
}

@Composable
fun Badge(text: String, color: Color) {
    Text(
        text,
        style = MaterialTheme.typography.labelSmall.copy(fontWeight = FontWeight.SemiBold),
        color = color,
        modifier = Modifier.clip(RoundedCornerShape(6.dp)).background(color.copy(alpha = 0.14f)).padding(horizontal = 7.dp, vertical = 2.dp),
    )
}

/** Shrinks a little while pressed, like a real button under a finger. */
fun Modifier.pressScale(source: androidx.compose.foundation.interaction.MutableInteractionSource): Modifier = composed {
    val pressed by source.collectIsPressedAsState()
    val scale by androidx.compose.animation.core.animateFloatAsState(if (pressed) 0.96f else 1f, androidx.compose.animation.core.spring(stiffness = 900f), label = "press")
    this.graphicsLayer { scaleX = scale; scaleY = scale }
}

/** Text with a light sweeping through it: shows that something is being worked on. */
@OptIn(androidx.compose.ui.text.ExperimentalTextApi::class)
@Composable
fun ShimmerText(text: String, style: androidx.compose.ui.text.TextStyle, modifier: Modifier = Modifier, color: Color = extra.subtle) {
    val transition = rememberInfiniteTransition(label = "shimmer")
    val shift by transition.animateFloat(-300f, 900f, infiniteRepeatable(tween(1600)), label = "shift")
    val brush = androidx.compose.ui.graphics.Brush.linearGradient(
        listOf(color, MaterialTheme.colorScheme.onSurface, color),
        start = androidx.compose.ui.geometry.Offset(shift, 0f),
        end = androidx.compose.ui.geometry.Offset(shift + 300f, 0f),
    )
    Text(text, style = style.copy(brush = brush), modifier = modifier, maxLines = 1, overflow = TextOverflow.Ellipsis)
}

/** A text button that shows a spinner while its work runs, so a slow request never looks frozen. */
@Composable
fun BusyTextButton(text: String, color: Color = MaterialTheme.colorScheme.primary, enabled: Boolean = true, onClick: suspend () -> Unit) {
    val scope = androidx.compose.runtime.rememberCoroutineScope()
    var busy by androidx.compose.runtime.remember { androidx.compose.runtime.mutableStateOf(false) }
    androidx.compose.material3.TextButton(
        enabled = enabled && !busy,
        onClick = { busy = true; scope.launch { try { onClick() } finally { busy = false } } },
    ) {
        if (busy) {
            CircularProgressIndicator(Modifier.size(16.dp), strokeWidth = 2.dp, color = color)
            Spacer(Modifier.width(8.dp))
        }
        Text(text, color = if (enabled) color else extra.faint)
    }
}

/** A site's icon, as browsers show it; the first letter of the site when there is none. */
@Composable
fun SiteIcon(host: String, size: Dp = 18.dp) {
    Box(Modifier.size(size).clip(RoundedCornerShape(size * 0.28f)).background(MaterialTheme.colorScheme.surfaceContainerHighest), contentAlignment = Alignment.Center) {
        Text(host.removePrefix("www.").take(1).uppercase(), style = MaterialTheme.typography.labelSmall, color = extra.subtle)
        AsyncImage(model = "https://www.google.com/s2/favicons?sz=64&domain=" + host, contentDescription = null, modifier = Modifier.size(size))
    }
}
