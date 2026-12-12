package com.forkwiseai.app.ui.chat

import androidx.compose.animation.AnimatedVisibility
import androidx.compose.animation.animateContentSize
import androidx.compose.animation.core.tween
import androidx.compose.animation.expandVertically
import androidx.compose.animation.fadeIn
import androidx.compose.animation.fadeOut
import androidx.compose.animation.shrinkVertically
import androidx.compose.foundation.background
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
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.rounded.AltRoute
import androidx.compose.material.icons.rounded.CheckCircle
import androidx.compose.material.icons.rounded.ContentCopy
import androidx.compose.material.icons.rounded.Description
import androidx.compose.material.icons.rounded.ErrorOutline
import androidx.compose.material.icons.rounded.ExpandMore
import androidx.compose.material.icons.rounded.Psychology
import androidx.compose.material.icons.rounded.RadioButtonUnchecked
import androidx.compose.material.icons.rounded.Refresh
import androidx.compose.material.icons.rounded.VerifiedUser
import androidx.compose.material.icons.automirrored.rounded.VolumeUp
import androidx.compose.material.icons.rounded.WarningAmber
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

data class StepCall(val id: String, val name: String, val args: JsonObject, val output: String, val failed: Boolean, val running: Boolean)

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
                if (message.reasoning.isNotBlank()) parts.add(Part.Thought(message.reasoning))
                if (message.content.isNotBlank()) parts.add(Part.Text(message))
                if (message.calls.isNotEmpty()) {
                    val calls = message.calls.map { call ->
                        val out = outputs[call.id]
                        StepCall(call.id, call.name, call.args, out?.content.orEmpty(), out?.meta?.bool("error") == true, out == null)
                    }
                    val last = parts.lastOrNull()
                    if (last is Part.Steps) parts[parts.size - 1] = Part.Steps(last.calls + calls) else parts.add(Part.Steps(calls))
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
        Icon(Icons.Rounded.Description, null, tint = extra.subtle, modifier = Modifier.size(16.dp))
        Spacer(Modifier.width(6.dp))
        Text(name, style = MaterialTheme.typography.bodySmall, maxLines = 1, overflow = TextOverflow.Ellipsis, modifier = Modifier.widthIn(max = 180.dp))
    }
}

@Composable
fun ThoughtView(text: String, live: Boolean) {
    var open by rememberSaveable { mutableStateOf(false) }
    if (!Prefs.showThinking && !live) return
    Column(Modifier.fillMaxWidth().animateContentSize(tween(220))) {
        Row(
            Modifier.clip(RoundedCornerShape(10.dp)).clickable { open = !open }.padding(vertical = 6.dp, horizontal = 2.dp),
            verticalAlignment = Alignment.CenterVertically,
        ) {
            Icon(Icons.Rounded.Psychology, null, tint = extra.subtle, modifier = Modifier.size(17.dp))
            Spacer(Modifier.width(8.dp))
            Text(stringResource(R.string.thought_for), style = MaterialTheme.typography.labelLarge, color = extra.subtle)
            if (live) {
                Spacer(Modifier.width(8.dp))
                Breathing(color = extra.subtle)
            }
            Icon(Icons.Rounded.ExpandMore, null, tint = extra.faint, modifier = Modifier.size(18.dp).rotate(if (open) 180f else 0f))
        }
        if (open || (live && text.isNotBlank())) {
            Row(Modifier.padding(start = 8.dp, top = 2.dp, bottom = 4.dp)) {
                Box(Modifier.width(2.dp).height(if (open) 0.dp else 0.dp))
                Text(
                    if (open) text else text.takeLast(320),
                    style = MaterialTheme.typography.bodyMedium.copy(lineHeight = 21.sp, textDirection = TextDirection.Content),
                    color = extra.subtle,
                    maxLines = if (open) Int.MAX_VALUE else 4,
                    overflow = TextOverflow.Ellipsis,
                    modifier = Modifier.padding(start = 17.dp),
                )
            }
        }
    }
}

private fun stepHue(name: String): com.forkwiseai.app.ui.components.Hue = when (name) {
    "read_file", "list_dir", "glob", "grep", "code" -> com.forkwiseai.app.ui.components.Hue.Blue
    "write_file", "edit_file", "multi_edit" -> com.forkwiseai.app.ui.components.Hue.Green
    "bash", "job_output", "kill_job", "monitor" -> com.forkwiseai.app.ui.components.Hue.Slate
    "web_search", "research", "fetch_url", "web_fetch", "read_url", "browser", "screenshot", "preview" -> com.forkwiseai.app.ui.components.Hue.Teal
    "generate_image", "image", "make_video", "video", "motion" -> com.forkwiseai.app.ui.components.Hue.Pink
    "ask_user", "advisor", "agent", "task", "subagent", "batch" -> com.forkwiseai.app.ui.components.Hue.Violet
    "todo_write", "todos", "schedule" -> com.forkwiseai.app.ui.components.Hue.Orange
    else -> com.forkwiseai.app.ui.components.Hue.Amber
}

/**
 * What Forkwise did, as a timeline: one dot per step, joined by a thin line.
 * Folded it shows the last three steps; the header opens the whole list.
 */
@Composable
fun StepsView(calls: List<StepCall>, live: Boolean) {
    var open by rememberSaveable { mutableStateOf(false) }
    val shown = if (open || calls.size <= 3) calls else calls.takeLast(3)
    val failed = calls.count { it.failed }
    Column(Modifier.fillMaxWidth().animateContentSize(tween(220))) {
        if (calls.size > 1) {
            Row(
                Modifier.clip(RoundedCornerShape(10.dp)).clickable { open = !open }.padding(vertical = 6.dp, horizontal = 2.dp),
                verticalAlignment = Alignment.CenterVertically,
            ) {
                Text(stringResource(R.string.steps, calls.size), style = MaterialTheme.typography.labelLarge, color = extra.subtle)
                if (failed > 0) {
                    Spacer(Modifier.width(8.dp))
                    com.forkwiseai.app.ui.components.Badge(failed.toString(), extra.danger)
                }
                if (calls.size > 3) Icon(Icons.Rounded.ExpandMore, null, tint = extra.faint, modifier = Modifier.size(18.dp).rotate(if (open) 180f else 0f))
            }
        }
        if (!open && calls.size > 3) {
            Text("⋮", color = extra.faint, modifier = Modifier.padding(start = 10.dp))
        }
        shown.forEachIndexed { index, call -> StepRow(call, live, last = index == shown.lastIndex) }
    }
}

@Composable
private fun StepRow(call: StepCall, live: Boolean, last: Boolean) {
    var open by remember { mutableStateOf(false) }
    val info = describe(call.name, call.args)
    val hue = stepHue(call.name)
    val color = if (call.failed) extra.danger else hue.color()
    Row(Modifier.fillMaxWidth().height(androidx.compose.foundation.layout.IntrinsicSize.Min)) {
        Column(Modifier.width(26.dp).fillMaxHeight(), horizontalAlignment = Alignment.CenterHorizontally) {
            Box(
                Modifier.padding(top = 6.dp).size(24.dp).clip(CircleShape).background(color.copy(alpha = if (extra.dark) 0.2f else 0.13f)),
                contentAlignment = Alignment.Center,
            ) {
                when {
                    call.running && live -> CircularProgressIndicator(Modifier.size(13.dp), strokeWidth = 1.6.dp, color = color)
                    call.failed -> Icon(Icons.Rounded.ErrorOutline, null, tint = color, modifier = Modifier.size(14.dp))
                    else -> Icon(info.icon, null, tint = color, modifier = Modifier.size(14.dp))
                }
            }
            if (!last) Box(Modifier.padding(vertical = 2.dp).width(1.5.dp).weight(1f).background(MaterialTheme.colorScheme.outlineVariant))
        }
        Spacer(Modifier.width(10.dp))
        Column(Modifier.weight(1f).padding(bottom = if (last) 2.dp else 8.dp)) {
            Row(
                Modifier.fillMaxWidth().clip(RoundedCornerShape(8.dp)).clickable(enabled = call.output.isNotBlank()) { open = !open }.padding(vertical = 8.dp),
                verticalAlignment = Alignment.CenterVertically,
            ) {
                Text(
                    buildAnnotatedString {
                        withStyle(SpanStyle(fontWeight = androidx.compose.ui.text.font.FontWeight.Medium)) { append(info.verb) }
                        if (info.target.isNotBlank()) {
                            append("  ")
                            withStyle(SpanStyle(color = extra.subtle)) { append(info.target.replace('\n', ' ')) }
                        }
                    },
                    style = MaterialTheme.typography.bodyMedium.copy(textDirection = TextDirection.Content),
                    maxLines = 1,
                    overflow = TextOverflow.Ellipsis,
                    modifier = Modifier.weight(1f),
                )
                if (call.output.isNotBlank()) Icon(Icons.Rounded.ExpandMore, null, tint = extra.faint, modifier = Modifier.size(16.dp).rotate(if (open) 180f else 0f))
            }
            AnimatedVisibility(open, enter = expandVertically() + fadeIn(), exit = shrinkVertically() + fadeOut()) {
                SelectionContainer {
                    Text(
                        call.output.take(4000),
                        style = MaterialTheme.typography.bodySmall.copy(fontFamily = FontFamily.Monospace, fontSize = 12.sp, lineHeight = 18.sp, textDirection = TextDirection.Ltr),
                        color = extra.subtle,
                        modifier = Modifier.fillMaxWidth().clip(RoundedCornerShape(10.dp)).background(extra.codeBackground).padding(12.dp),
                    )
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
        IconButton(onClick = { tap(); clipboard.setText(AnnotatedString(message.content)) }) { Icon(Icons.Rounded.ContentCopy, stringResource(R.string.copy), tint = extra.subtle, modifier = Modifier.size(18.dp)) }
        IconButton(onClick = { onSpeak(message.content) }) { Icon(Icons.AutoMirrored.Rounded.VolumeUp, stringResource(R.string.read_aloud), tint = extra.subtle, modifier = Modifier.size(19.dp)) }
        IconButton(onClick = onRetry) { Icon(Icons.Rounded.Refresh, stringResource(R.string.regenerate), tint = extra.subtle, modifier = Modifier.size(19.dp)) }
        IconButton(onClick = onBranch) { Icon(Icons.AutoMirrored.Rounded.AltRoute, stringResource(R.string.branch), tint = extra.subtle, modifier = Modifier.size(19.dp)) }
        if (proof.isNotEmpty()) {
            val passed = proof.list("checks").count { it.bool("ok") }.takeIf { it > 0 } ?: proof.long("passed").toInt()
            Row(
                Modifier.padding(start = 6.dp).clip(RoundedCornerShape(50)).background(extra.success.copy(alpha = 0.12f)).padding(horizontal = 10.dp, vertical = 5.dp),
                verticalAlignment = Alignment.CenterVertically,
            ) {
                Icon(Icons.Rounded.VerifiedUser, null, tint = extra.success, modifier = Modifier.size(14.dp))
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
                    "completed", "done" -> Icon(Icons.Rounded.CheckCircle, null, tint = extra.success, modifier = Modifier.size(17.dp))
                    "in_progress" -> CircularProgressIndicator(Modifier.size(15.dp), strokeWidth = 1.6.dp, color = extra.accent)
                    else -> Icon(Icons.Rounded.RadioButtonUnchecked, null, tint = extra.faint, modifier = Modifier.size(17.dp))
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
                Icon(Icons.Rounded.WarningAmber, null, tint = extra.warning, modifier = Modifier.size(19.dp))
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
        val tools = live.tools.values.filter { it.running }
        if (tools.isNotEmpty()) StepsView(tools.map { StepCall(it.id, it.name, it.args, it.output, false, true) }, live = true)
        if (live.text.isNotBlank()) Markdown(live.text)
        live.waiting.values.forEach { WaitingCard(it, respond) }
        if (live.waiting.isEmpty() && tools.isEmpty() && live.text.isBlank()) {
            Row(verticalAlignment = Alignment.CenterVertically, modifier = Modifier.padding(vertical = 8.dp)) {
                Box(Modifier.size(8.dp).clip(CircleShape).background(extra.accent))
                Spacer(Modifier.width(10.dp))
                Breathing(color = extra.subtle)
            }
        }
    }
}

@Suppress("unused")
private fun LiveTool.asCall() = StepCall(id, name, args, output, false, running)
