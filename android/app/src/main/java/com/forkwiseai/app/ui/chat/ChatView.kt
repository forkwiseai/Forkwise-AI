package com.forkwiseai.app.ui.chat

import com.forkwiseai.app.ui.components.Lc
import androidx.compose.animation.AnimatedVisibility
import androidx.compose.animation.animateContentSize
import androidx.compose.animation.core.tween
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.animation.core.animateFloatAsState
import androidx.compose.animation.core.spring
import androidx.compose.animation.expandVertically
import androidx.compose.animation.fadeIn
import androidx.compose.animation.fadeOut
import androidx.compose.animation.shrinkVertically
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.verticalScroll
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.combinedClickable
import androidx.compose.foundation.ExperimentalFoundationApi
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.selection.SelectionContainer
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.OutlinedTextFieldDefaults
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.ui.graphics.graphicsLayer
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.draw.drawWithContent
import androidx.compose.ui.draw.rotate
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.platform.LocalClipboardManager
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.text.AnnotatedString
import androidx.compose.foundation.layout.IntrinsicSize
import androidx.compose.ui.text.withStyle
import androidx.compose.ui.text.buildAnnotatedString
import androidx.compose.ui.text.SpanStyle
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.style.TextDirection
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import coil.compose.AsyncImage
import com.forkwiseai.app.R
import com.forkwiseai.app.data.Api
import com.forkwiseai.app.data.LiveTool
import com.forkwiseai.app.data.Message
import com.forkwiseai.app.data.Prefs
import com.forkwiseai.app.data.Waiting
import com.forkwiseai.app.data.arr
import com.forkwiseai.app.data.bool
import com.forkwiseai.app.data.child
import com.forkwiseai.app.data.list
import com.forkwiseai.app.data.long
import com.forkwiseai.app.data.obj
import com.forkwiseai.app.data.str
import com.forkwiseai.app.ui.components.Breathing
import com.forkwiseai.app.ui.components.color
import com.forkwiseai.app.ui.components.haptic
import com.forkwiseai.app.ui.theme.extra
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive

/** One exchange: what the person asked, and everything Forkwise did and said back. */
data class Turn(val user: Message?, val parts: List<Part>)

sealed class Part {
    data class Text(val message: Message) : Part()
    data class Thought(val text: String) : Part()
    data class Steps(val calls: List<StepCall>) : Part()
}

const val THOUGHT = "__thought"

data class StepCall(val id: String, val name: String, val args: JsonObject, val output: String, val failed: Boolean, val running: Boolean, val meta: JsonObject = JsonObject(emptyMap()))

fun buildTurns(messages: List<Message>): List<Turn> {
    val outputs = messages.filter { it.role == "tool" }.associateBy { it.callId }
    val turns = mutableListOf<Turn>()
    var user: Message? = null
    var parts = mutableListOf<Part>()
    fun close() {
        if (user != null || parts.isNotEmpty()) turns.add(Turn(user, parts))
        user = null
        parts = mutableListOf()
    }
    for (message in messages) {
        when (message.role) {
            "user" -> { close(); user = message }
            "assistant" -> {
                val calls = message.calls.map { call ->
                    val out = outputs[call.id]
                    StepCall(call.id, call.name, call.args, out?.content.orEmpty(), out != null && (out.meta["ok"]?.let { !out.meta.bool("ok") } ?: false), out == null, out?.meta ?: JsonObject(emptyMap()))
                }
                val working = calls.isNotEmpty() && message.content.isBlank()
                // A step's short thought belongs with the step: keeping it in the same group stops a long
                // project from breaking into dozens of one-line groups.
                val thought = if (message.reasoning.isNotBlank()) listOf(StepCall("thought" + message.id, THOUGHT, JsonObject(emptyMap()), message.reasoning, false, false)) else emptyList()
                fun addSteps(items: List<StepCall>) {
                    if (items.isEmpty()) return
                    val last = parts.lastOrNull()
                    if (last is Part.Steps) parts[parts.size - 1] = Part.Steps(last.calls + items) else parts.add(Part.Steps(items))
                }
                if (working) {
                    addSteps(thought + calls)
                } else {
                    if (thought.isNotEmpty()) parts.add(Part.Thought(message.reasoning))
                    if (message.content.isNotBlank()) parts.add(Part.Text(message))
                    addSteps(calls)
                }
            }
        }
    }
    close()
    return turns
}

@OptIn(ExperimentalFoundationApi::class, ExperimentalLayoutApi::class)
@Composable
fun UserBubble(message: Message, workspace: String, onLongPress: () -> Unit) {
    val attachments = message.meta.list("attachments")
    val skills = message.meta["skills"].arr().mapNotNull { (it as? JsonPrimitive)?.content }
    val content = message.content.replace(Regex("\\n*\\[The user attached these skills[^\\]]*\\]"), "").trimEnd()
    Column(Modifier.fillMaxWidth().padding(start = 48.dp), horizontalAlignment = Alignment.End) {
        if (attachments.isNotEmpty()) {
            FlowRow(horizontalArrangement = Arrangement.spacedBy(6.dp, Alignment.End), verticalArrangement = Arrangement.spacedBy(6.dp), modifier = Modifier.padding(bottom = 6.dp)) {
                attachments.forEach { item ->
                    if (item.str("kind") == "image" && workspace.isNotBlank()) {
                        AsyncImage(
                            model = Api.rawUrl(workspace, item.str("path")),
                            contentDescription = item.str("name"),
                            contentScale = ContentScale.Crop,
                            modifier = Modifier.size(120.dp).clip(RoundedCornerShape(14.dp)).background(MaterialTheme.colorScheme.surfaceContainerHigh),
                        )
                    } else {
                        FileChip(item.str("name").ifBlank { item.str("path") })
                    }
                }
            }
        }
        if (skills.isNotEmpty()) {
            FlowRow(horizontalArrangement = Arrangement.spacedBy(6.dp, Alignment.End), modifier = Modifier.padding(bottom = 6.dp)) {
                skills.forEach { name ->
                    val look = com.forkwiseai.app.ui.components.lookFor(name)
                    com.forkwiseai.app.ui.components.Badge(name, look.hue.color())
                }
            }
        }
        if (content.isNotBlank()) {
            Box(
                Modifier
                    .clip(RoundedCornerShape(topStart = 20.dp, topEnd = 20.dp, bottomStart = 20.dp, bottomEnd = 6.dp))
                    .background(extra.userBubble)
                    .combinedClickable(onClick = {}, onLongClick = onLongPress)
                    .padding(horizontal = 16.dp, vertical = 11.dp),
            ) {
                Text(content, style = bodyStyle)
            }
        }
    }
}

@Composable
fun FileChip(name: String) {
    Row(
        Modifier.clip(RoundedCornerShape(12.dp)).background(MaterialTheme.colorScheme.surfaceContainerHigh).padding(horizontal = 10.dp, vertical = 8.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        Icon(Lc.Description, null, tint = extra.subtle, modifier = Modifier.size(16.dp))
        Spacer(Modifier.width(6.dp))
        Text(name, style = MaterialTheme.typography.bodySmall, maxLines = 1, overflow = TextOverflow.Ellipsis, modifier = Modifier.widthIn(max = 180.dp))
    }
}

@Composable
fun ThoughtView(text: String, live: Boolean) {
    var open by rememberSaveable { mutableStateOf(false) }
    if (!Prefs.showThinking && !live) return
    Column(Modifier.fillMaxWidth().animateContentSize(tween(220))) {
        ActivityLine(
            icon = Lc.Psychology,
            text = stringResource(if (live) R.string.thinking_now else R.string.thought_for),
            detail = "",
            running = live && !open,
            chevron = true,
            chevronUp = open,
            onClick = { open = !open },
        )
        if (open || (live && text.isNotBlank())) {
            Row(Modifier.padding(start = 9.dp, top = 2.dp, bottom = 6.dp).height(androidx.compose.foundation.layout.IntrinsicSize.Min)) {
                Box(Modifier.width(1.5.dp).fillMaxHeight().background(MaterialTheme.colorScheme.outlineVariant))
                Spacer(Modifier.width(17.dp))
                Text(
                    if (open) text else text.takeLast(280),
                    style = MaterialTheme.typography.bodyMedium.copy(lineHeight = 21.sp, textDirection = TextDirection.Content),
                    color = extra.subtle,
                    maxLines = if (open) Int.MAX_VALUE else 3,
                    overflow = TextOverflow.Ellipsis,
                )
            }
        }
    }
}

/** The sites a search step read, from its sources or its address. */
fun sitesOf(call: StepCall): List<Pair<String, String>> {
    val sources = call.meta.list("sources").mapNotNull { item ->
        val url = item.str("url")
        val host = runCatching { android.net.Uri.parse(url).host }.getOrNull()?.removePrefix("www.")
        if (host.isNullOrBlank() || local(host)) null else host to url
    }
    if (sources.isNotEmpty()) return sources
    val url = call.args.str("url")
    val host = runCatching { android.net.Uri.parse(url).host }.getOrNull()?.removePrefix("www.")
    return if (host.isNullOrBlank() || local(host)) emptyList() else listOf(host to url)
}

private fun local(host: String) = host == "localhost" || host.startsWith("127.") || host.startsWith("10.") || host.startsWith("192.168.") || host.startsWith("preview")

/**
 * What Forkwise did, the way agent apps show it: one quiet line per step (icon, what, on what).
 * A finished turn with many steps folds into a single "N steps" line; while working, only the
 * latest few steps stay in view and the current one shimmers.
 */
@Composable
fun StepsView(calls: List<StepCall>, live: Boolean) {
    var open by rememberSaveable { mutableStateOf(false) }
    val shown = if (Prefs.showThinking) calls else calls.filter { it.name != THOUGHT }
    val sites = shown.flatMap { sitesOf(it) }.distinctBy { it.first }
    val windowed = !open && shown.size > 4
    Column(Modifier.fillMaxWidth().animateContentSize(spring(stiffness = 600f))) {
        if (shown.size > 4) {
            ActivityLine(
                icon = Lc.ListTree,
                text = stringResource(R.string.steps, shown.count { it.name != THOUGHT }),
                detail = "",
                trailing = { if (sites.isNotEmpty()) SiteStack(sites.map { it.first }) },
                chevron = true,
                chevronUp = open,
                onClick = { open = !open },
            )
        }
        if (windowed) {
            // Every step stays, unchanged, in a window about four lines tall. It follows the newest
            // step by itself; swipe inside it to look back, or open the full list from the line above.
            val scroll = rememberScrollState()
            LaunchedEffect(shown.size, shown.lastOrNull()?.running) { scroll.animateScrollTo(scroll.maxValue) }
            LaunchedEffect(scroll.maxValue) { if (!scroll.isScrollInProgress) scroll.scrollTo(scroll.maxValue) }
            Column(
                Modifier
                    .fillMaxWidth()
                    .heightIn(max = 150.dp)
                    .graphicsLayer { compositingStrategy = androidx.compose.ui.graphics.CompositingStrategy.Offscreen }
                    .drawWithContent {
                        drawContent()
                        if (scroll.value > 0) {
                            drawRect(
                                Brush.verticalGradient(0f to androidx.compose.ui.graphics.Color.Transparent, 0.22f to androidx.compose.ui.graphics.Color.Black),
                                blendMode = androidx.compose.ui.graphics.BlendMode.DstIn,
                            )
                        }
                    }
                    .verticalScroll(scroll),
            ) {
                shown.forEach { StepRow(it, live) }
            }
        } else {
            shown.forEach { StepRow(it, live) }
        }
    }
}

/** One line of activity: a small icon, what happened in normal ink, on what in a quieter one. */
@Composable
fun ActivityLine(
    icon: androidx.compose.ui.graphics.vector.ImageVector?,
    text: String,
    detail: String,
    running: Boolean = false,
    failed: Boolean = false,
    chevron: Boolean = false,
    chevronUp: Boolean = false,
    trailing: @Composable () -> Unit = {},
    onClick: (() -> Unit)? = null,
) {
    val turn by animateFloatAsState(if (chevronUp) 180f else 0f, label = "chevron")
    Row(
        Modifier
            .fillMaxWidth()
            .clip(RoundedCornerShape(10.dp))
            .then(if (onClick != null) Modifier.clickable(onClick = onClick) else Modifier)
            .padding(vertical = 7.dp, horizontal = 2.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        Box(Modifier.size(18.dp), contentAlignment = Alignment.Center) {
            when {
                running -> CircularProgressIndicator(Modifier.size(13.dp), strokeWidth = 1.5.dp, color = extra.subtle)
                failed -> Icon(Lc.ErrorOutline, null, tint = extra.danger, modifier = Modifier.size(16.dp))
                icon != null -> Icon(icon, null, tint = extra.subtle, modifier = Modifier.size(16.dp))
            }
        }
        Spacer(Modifier.width(10.dp))
        if (running) {
            com.forkwiseai.app.ui.components.ShimmerText(
                (text + if (detail.isNotBlank()) "  " + detail else "").trim(),
                MaterialTheme.typography.bodyMedium,
                Modifier.weight(1f),
            )
        } else {
            Text(
                buildAnnotatedString {
                    withStyle(SpanStyle(color = if (failed) extra.danger else MaterialTheme.colorScheme.onSurface.copy(alpha = 0.86f))) { append(text) }
                    if (detail.isNotBlank()) {
                        append("  ")
                        withStyle(SpanStyle(color = extra.subtle)) { append(detail) }
                    }
                },
                style = MaterialTheme.typography.bodyMedium.copy(textDirection = TextDirection.Content),
                maxLines = 1,
                overflow = TextOverflow.Ellipsis,
                modifier = Modifier.weight(1f),
            )
        }
        trailing()
        if (chevron) {
            Spacer(Modifier.width(6.dp))
            Icon(Lc.ExpandMore, null, tint = extra.faint, modifier = Modifier.size(16.dp).rotate(turn))
        }
    }
}

/** Up to four site icons, overlapping like avatars. */
@Composable
fun SiteStack(hosts: List<String>) {
    Box {
        hosts.take(4).forEachIndexed { index, host ->
            Box(
                Modifier.padding(start = (index * 12).dp).size(20.dp).clip(CircleShape)
                    .background(MaterialTheme.colorScheme.surfaceContainerLow).padding(1.5.dp),
            ) { com.forkwiseai.app.ui.components.SiteIcon(host, 17.dp) }
        }
    }
}

/** The pages Forkwise read for this answer, as tappable chips with each site's icon. */
@Composable
fun SourcesRow(sites: List<Pair<String, String>>) {
    if (sites.isEmpty()) return
    val context = androidx.compose.ui.platform.LocalContext.current
    Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
        Text(stringResource(R.string.sources), style = MaterialTheme.typography.labelLarge, color = extra.subtle)
        androidx.compose.foundation.lazy.LazyRow(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            items(sites.size) { index ->
                val (host, url) = sites[index]
                Row(
                    Modifier
                        .clip(RoundedCornerShape(12.dp))
                        .background(MaterialTheme.colorScheme.surfaceContainerLow)
                        .clickable { runCatching { androidx.browser.customtabs.CustomTabsIntent.Builder().build().launchUrl(context, android.net.Uri.parse(url)) } }
                        .padding(horizontal = 10.dp, vertical = 8.dp),
                    verticalAlignment = Alignment.CenterVertically,
                ) {
                    com.forkwiseai.app.ui.components.SiteIcon(host, 18.dp)
                    Spacer(Modifier.width(8.dp))
                    Text(host, style = MaterialTheme.typography.labelMedium, maxLines = 1)
                }
            }
        }
    }
}

/** Pictures made in this turn (images, screenshots), large enough to see; a tap opens them full screen. */
@Composable
fun MediaStrip(paths: List<String>, workspace: String) {
    if (paths.isEmpty() || workspace.isBlank()) return
    var shown by remember { mutableStateOf<String?>(null) }
    androidx.compose.foundation.lazy.LazyRow(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
        items(paths.size) { index ->
            AsyncImage(
                model = Api.rawUrl(workspace, paths[index]),
                contentDescription = null,
                contentScale = ContentScale.Crop,
                modifier = Modifier.size(width = 220.dp, height = 150.dp).clip(RoundedCornerShape(16.dp))
                    .background(MaterialTheme.colorScheme.surfaceContainerHigh).clickable { shown = paths[index] },
            )
        }
    }
    shown?.let { path ->
        androidx.compose.ui.window.Dialog(onDismissRequest = { shown = null }, properties = androidx.compose.ui.window.DialogProperties(usePlatformDefaultWidth = false)) {
            Box(Modifier.fillMaxSize().background(androidx.compose.ui.graphics.Color.Black).clickable { shown = null }, contentAlignment = Alignment.Center) {
                AsyncImage(model = Api.rawUrl(workspace, path), contentDescription = null, contentScale = ContentScale.Fit, modifier = Modifier.fillMaxWidth())
            }
        }
    }
}

/** The live preview of what Forkwise built, as a card instead of a bare link. */
@Composable
fun PreviewCard(url: String) {
    val context = androidx.compose.ui.platform.LocalContext.current
    val host = runCatching { android.net.Uri.parse(url).host }.getOrNull().orEmpty()
    Row(
        Modifier
            .fillMaxWidth()
            .clip(RoundedCornerShape(16.dp))
            .border(1.dp, MaterialTheme.colorScheme.outlineVariant, RoundedCornerShape(16.dp))
            .clickable { runCatching { androidx.browser.customtabs.CustomTabsIntent.Builder().build().launchUrl(context, android.net.Uri.parse(url)) } }
            .padding(12.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        com.forkwiseai.app.ui.components.IconTile(Lc.Language, com.forkwiseai.app.ui.components.Hue.Teal, 40.dp)
        Spacer(Modifier.width(12.dp))
        Column(Modifier.weight(1f)) {
            Text(stringResource(R.string.live_preview), style = MaterialTheme.typography.titleSmall)
            Text(host, style = MaterialTheme.typography.bodySmall, color = extra.subtle, maxLines = 1, overflow = TextOverflow.Ellipsis)
        }
        Icon(Lc.ExpandMore, null, tint = extra.subtle, modifier = Modifier.rotate(-90f))
    }
}

@Composable
private fun StepRow(call: StepCall, live: Boolean) {
    var open by remember { mutableStateOf(false) }
    if (call.name == THOUGHT) {
        Column(Modifier.fillMaxWidth()) {
            ActivityLine(Lc.Psychology, stringResource(R.string.thought_for), "", chevron = true, chevronUp = open, onClick = { open = !open })
            if (open) {
                Text(
                    call.output,
                    style = MaterialTheme.typography.bodyMedium.copy(lineHeight = 21.sp, textDirection = TextDirection.Content),
                    color = extra.subtle,
                    modifier = Modifier.padding(start = 28.dp, bottom = 6.dp),
                )
            }
        }
        return
    }
    val info = describe(call.name, call.args)
    val context = androidx.compose.ui.platform.LocalContext.current
    val results = call.meta.list("sources")
    val sites = sitesOf(call)
    val added = call.meta.long("added", -1)
    val removed = call.meta.long("removed", -1)
    val canOpen = results.isNotEmpty() || call.output.isNotBlank()
    Column(Modifier.fillMaxWidth()) {
        ActivityLine(
            icon = info.icon,
            text = info.verb,
            detail = info.target.replace('\n', ' ').let { if (call.name == "web_search" && it.isNotBlank()) "\u201C" + it + "\u201D" else it },
            running = call.running && live,
            failed = call.failed,
            chevron = canOpen,
            chevronUp = open,
            trailing = {
                if (added >= 0 || removed >= 0) {
                    Text("+" + maxOf(added, 0), style = MaterialTheme.typography.labelSmall, color = extra.success)
                    Spacer(Modifier.width(4.dp))
                    Text("\u2212" + maxOf(removed, 0), style = MaterialTheme.typography.labelSmall, color = extra.danger)
                }
                if (sites.isNotEmpty()) {
                    Spacer(Modifier.width(6.dp))
                    SiteStack(sites.map { it.first })
                    if (results.size > 1) {
                        Spacer(Modifier.width(6.dp))
                        Text(results.size.toString(), style = MaterialTheme.typography.labelSmall, color = extra.subtle)
                    }
                }
            },
            onClick = if (canOpen) ({ open = !open }) else null,
        )
        AnimatedVisibility(open, enter = expandVertically() + fadeIn(), exit = shrinkVertically() + fadeOut()) {
            Box(Modifier.padding(start = 28.dp, bottom = 6.dp)) {
                if (results.isNotEmpty()) {
                    // Search results, the way agents list them: the site's icon, the page title, the site.
                    Column(
                        Modifier.fillMaxWidth().clip(RoundedCornerShape(12.dp)).border(0.8.dp, MaterialTheme.colorScheme.outlineVariant, RoundedCornerShape(12.dp)),
                    ) {
                        results.take(10).forEachIndexed { index, item ->
                            val url = item.str("url")
                            val host = runCatching { android.net.Uri.parse(url).host }.getOrNull()?.removePrefix("www.").orEmpty()
                            if (index > 0) androidx.compose.material3.HorizontalDivider(thickness = 0.6.dp, color = MaterialTheme.colorScheme.outlineVariant)
                            Row(
                                Modifier.fillMaxWidth()
                                    .clickable { runCatching { androidx.browser.customtabs.CustomTabsIntent.Builder().build().launchUrl(context, android.net.Uri.parse(url)) } }
                                    .padding(horizontal = 12.dp, vertical = 9.dp),
                                verticalAlignment = Alignment.CenterVertically,
                            ) {
                                com.forkwiseai.app.ui.components.SiteIcon(host, 16.dp)
                                Spacer(Modifier.width(10.dp))
                                Text(
                                    item.str("title").ifBlank { host },
                                    style = MaterialTheme.typography.bodySmall.copy(textDirection = TextDirection.Content),
                                    maxLines = 1,
                                    overflow = TextOverflow.Ellipsis,
                                    modifier = Modifier.weight(1f),
                                )
                                Spacer(Modifier.width(8.dp))
                                Text(host, style = MaterialTheme.typography.labelSmall, color = extra.faint, maxLines = 1)
                            }
                        }
                    }
                } else {
                    SelectionContainer {
                        Text(
                            (if (call.name == "bash") "$ " + call.args.str("command") + "\n" else "") + call.output.take(4000),
                            style = MaterialTheme.typography.bodySmall.copy(fontFamily = FontFamily.Monospace, fontSize = 12.sp, lineHeight = 18.sp, textDirection = TextDirection.Ltr),
                            color = extra.subtle,
                            modifier = Modifier.fillMaxWidth().heightIn(max = 280.dp).clip(RoundedCornerShape(12.dp)).background(extra.codeBackground)
                                .verticalScroll(rememberScrollState()).padding(12.dp),
                        )
                    }
                }
            }
        }
    }
}

@Composable
fun AnswerActions(message: Message, onSpeak: (String) -> Unit, onRetry: () -> Unit, onBranch: () -> Unit) {
    val clipboard = LocalClipboardManager.current
    val tap = haptic()
    val proof = message.meta.child("proof")
    Row(verticalAlignment = Alignment.CenterVertically, modifier = Modifier.padding(top = 2.dp)) {
        IconButton(onClick = { tap(); clipboard.setText(AnnotatedString(message.content)) }) { Icon(Lc.ContentCopy, stringResource(R.string.copy), tint = extra.subtle, modifier = Modifier.size(18.dp)) }
        IconButton(onClick = { onSpeak(message.content) }) { Icon(Lc.VolumeUp, stringResource(R.string.read_aloud), tint = extra.subtle, modifier = Modifier.size(19.dp)) }
        IconButton(onClick = onRetry) { Icon(Lc.Refresh, stringResource(R.string.regenerate), tint = extra.subtle, modifier = Modifier.size(19.dp)) }
        IconButton(onClick = onBranch) { Icon(Lc.AltRoute, stringResource(R.string.branch), tint = extra.subtle, modifier = Modifier.size(19.dp)) }
        if (proof.isNotEmpty()) {
            val passed = proof.list("checks").count { it.bool("ok") }.takeIf { it > 0 } ?: proof.long("passed").toInt()
            Row(
                Modifier.padding(start = 6.dp).clip(RoundedCornerShape(50)).background(extra.success.copy(alpha = 0.12f)).padding(horizontal = 10.dp, vertical = 5.dp),
                verticalAlignment = Alignment.CenterVertically,
            ) {
                Icon(Lc.VerifiedUser, null, tint = extra.success, modifier = Modifier.size(14.dp))
                Spacer(Modifier.width(5.dp))
                Text(if (passed > 0) stringResource(R.string.proof_checks, passed) else stringResource(R.string.proof_title), style = MaterialTheme.typography.labelMedium, color = extra.success, maxLines = 1, softWrap = false)
            }
        }
    }
}

@Composable
fun TodosCard(todos: List<JsonObject>) {
    if (todos.isEmpty()) return
    Column(
        Modifier.fillMaxWidth().clip(RoundedCornerShape(14.dp)).background(MaterialTheme.colorScheme.surfaceContainerLow).padding(14.dp),
        verticalArrangement = Arrangement.spacedBy(8.dp),
    ) {
        Text(stringResource(R.string.todo_title), style = MaterialTheme.typography.labelLarge, color = extra.subtle)
        todos.take(12).forEach { todo ->
            val status = todo.str("status")
            Row(verticalAlignment = Alignment.CenterVertically) {
                when (status) {
                    "completed", "done" -> Icon(Lc.CheckCircle, null, tint = extra.success, modifier = Modifier.size(17.dp))
                    "in_progress" -> CircularProgressIndicator(Modifier.size(15.dp), strokeWidth = 1.6.dp, color = extra.accent)
                    else -> Icon(Lc.RadioButtonUnchecked, null, tint = extra.faint, modifier = Modifier.size(17.dp))
                }
                Spacer(Modifier.width(10.dp))
                Text(
                    todo.str("content").ifBlank { todo.str("title") },
                    style = MaterialTheme.typography.bodyMedium.copy(textDirection = TextDirection.Content),
                    color = if (status == "completed" || status == "done") extra.subtle else MaterialTheme.colorScheme.onSurface,
                )
            }
        }
    }
}

@OptIn(ExperimentalLayoutApi::class)
@Composable
fun WaitingCard(waiting: Waiting, respond: (String, Any?) -> Unit) {
    var note by remember { mutableStateOf("") }
    var busy by remember { mutableStateOf(false) }
    val tap = haptic()
    val answer: (Any?) -> Unit = { value -> if (!busy) { busy = true; tap(); respond(waiting.id, value) } }
    val data = waiting.data
    val question = waiting.kind == "question"
    Column(
        Modifier
            .fillMaxWidth()
            .clip(RoundedCornerShape(18.dp))
            .background(MaterialTheme.colorScheme.surfaceContainerLow)
            .border(1.dp, if (question) MaterialTheme.colorScheme.outline else extra.warning.copy(alpha = 0.6f), RoundedCornerShape(18.dp))
            .padding(16.dp),
        verticalArrangement = Arrangement.spacedBy(12.dp),
    ) {
        if (question) {
            Text(stringResource(R.string.question_title), style = MaterialTheme.typography.labelMedium, color = extra.subtle)
            Text(data.str("question"), style = bodyStyle)
            val options = data["options"].arr().mapNotNull { (it as? JsonPrimitive)?.content ?: it.obj().str("label").ifBlank { null } }
            options.forEach { option ->
                Text(
                    option,
                    style = MaterialTheme.typography.bodyLarge.copy(textDirection = TextDirection.Content),
                    modifier = Modifier
                        .fillMaxWidth()
                        .clip(RoundedCornerShape(14.dp))
                        .border(1.dp, MaterialTheme.colorScheme.outline, RoundedCornerShape(14.dp))
                        .clickable(enabled = !busy) { answer(option) }
                        .padding(horizontal = 14.dp, vertical = 12.dp),
                )
            }
        } else {
            val args = data["args"].let { raw -> (raw as? JsonPrimitive)?.content?.let { runCatching { com.forkwiseai.app.data.JsonFormat.parseToJsonElement(it).obj() }.getOrNull() } ?: raw.obj() }
            val info = describe(data.str("name"), args)
            Row(verticalAlignment = Alignment.CenterVertically) {
                Icon(Lc.WarningAmber, null, tint = extra.warning, modifier = Modifier.size(19.dp))
                Spacer(Modifier.width(8.dp))
                Text(
                    stringResource(R.string.wants_to, (info.verb + " " + info.target).trim()),
                    style = MaterialTheme.typography.titleSmall.copy(textDirection = TextDirection.Content),
                )
            }
            val body = listOf("body", "content", "text", "command").map { args.str(it) }.firstOrNull { it.isNotBlank() }.orEmpty()
            if (body.isNotBlank()) {
                Text(
                    body.take(800),
                    style = MaterialTheme.typography.bodySmall.copy(fontFamily = FontFamily.Monospace, textDirection = TextDirection.Ltr),
                    color = extra.subtle,
                    maxLines = 8,
                    overflow = TextOverflow.Ellipsis,
                    modifier = Modifier.fillMaxWidth().clip(RoundedCornerShape(10.dp)).background(extra.codeBackground).padding(10.dp),
                )
            }
            FlowRow(horizontalArrangement = Arrangement.spacedBy(8.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                ChoiceButton(stringResource(R.string.allow_once), filled = true) { answer("allow") }
                if (data["always"]?.let { data.bool("always") } != false) ChoiceButton(stringResource(R.string.always_chat)) { answer("always") }
                ChoiceButton(stringResource(R.string.deny), danger = true) { answer(note.trim().ifBlank { "deny" }) }
            }
        }
        OutlinedTextField(
            value = note,
            onValueChange = { note = it },
            placeholder = { Text(stringResource(if (question) R.string.type_answer else R.string.instead_hint)) },
            modifier = Modifier.fillMaxWidth(),
            shape = RoundedCornerShape(14.dp),
            trailingIcon = if (question && note.isNotBlank()) {
                { androidx.compose.material3.TextButton(onClick = { answer(note.trim()) }) { Text(stringResource(R.string.send)) } }
            } else null,
            colors = OutlinedTextFieldDefaults.colors(focusedBorderColor = MaterialTheme.colorScheme.onSurface, unfocusedBorderColor = MaterialTheme.colorScheme.outline),
        )
    }
}

@Composable
private fun ChoiceButton(text: String, filled: Boolean = false, danger: Boolean = false, onClick: () -> Unit) {
    val background = if (filled) MaterialTheme.colorScheme.primary else androidx.compose.ui.graphics.Color.Transparent
    val color = when {
        filled -> MaterialTheme.colorScheme.onPrimary
        danger -> extra.danger
        else -> MaterialTheme.colorScheme.onSurface
    }
    Text(
        text,
        style = MaterialTheme.typography.labelLarge,
        color = color,
        modifier = Modifier
            .clip(RoundedCornerShape(50))
            .background(background)
            .border(1.dp, if (filled) background else MaterialTheme.colorScheme.outline, RoundedCornerShape(50))
            .clickable(onClick = onClick)
            .padding(horizontal = 16.dp, vertical = 10.dp),
    )
}

@Composable
fun LiveTurn(live: com.forkwiseai.app.data.Live, respond: (String, Any?) -> Unit) {
    Column(verticalArrangement = Arrangement.spacedBy(10.dp)) {
        if (live.reasoning.isNotBlank() && live.text.isBlank()) ThoughtView(live.reasoning, live = true)
        // Running steps already show in the turn above (the step is saved before it runs), so this only
        // covers the moments in between: a quiet shimmering "Thinking" line.
        val working = live.tools.values.any { it.running }
        if (!working && live.text.isBlank() && live.reasoning.isBlank() && live.waiting.isEmpty()) {
            ActivityLine(Lc.Psychology, stringResource(R.string.thinking_now), "", running = true)
        }
        if (live.text.isNotBlank()) Markdown(live.text)
        live.waiting.values.forEach { WaitingCard(it, respond) }

    }
}

