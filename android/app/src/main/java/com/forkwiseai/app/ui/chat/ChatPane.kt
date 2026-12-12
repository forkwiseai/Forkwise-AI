package com.forkwiseai.app.ui.chat

import android.content.Intent
import android.net.Uri
import androidx.browser.customtabs.CustomTabsIntent
import androidx.compose.animation.fadeIn
import androidx.compose.animation.core.spring
import androidx.compose.animation.core.tween
import androidx.compose.animation.fadeOut
import androidx.compose.animation.scaleIn
import androidx.compose.animation.scaleOut
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.itemsIndexed
import androidx.compose.foundation.lazy.rememberLazyListState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.rounded.CloudOff
import androidx.compose.material.icons.rounded.ContentCopy
import androidx.compose.material.icons.rounded.Delete
import androidx.compose.material.icons.rounded.DriveFileRenameOutline
import androidx.compose.material.icons.rounded.KeyboardArrowDown
import androidx.compose.material.icons.rounded.MoreVert
import androidx.compose.material.icons.rounded.OpenInBrowser
import androidx.compose.material.icons.rounded.PushPin
import androidx.compose.material.icons.rounded.Share
import androidx.compose.material.icons.rounded.SearchOff
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.DropdownMenu
import androidx.compose.material3.DropdownMenuItem
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.ModalBottomSheet
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.derivedStateOf
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.platform.LocalClipboardManager
import androidx.compose.ui.platform.LocalContext
import androidx.lifecycle.compose.LocalLifecycleOwner
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.text.AnnotatedString
import androidx.compose.ui.unit.dp
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.LifecycleEventObserver
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import com.forkwiseai.app.R
import com.forkwiseai.app.data.Account
import com.forkwiseai.app.data.ApiException
import com.forkwiseai.app.data.ChatSession
import com.forkwiseai.app.data.Message
import com.forkwiseai.app.data.bool
import com.forkwiseai.app.data.str
import com.forkwiseai.app.ui.Toasts
import com.forkwiseai.app.ui.auth.Field
import com.forkwiseai.app.ui.components.Empty
import com.forkwiseai.app.ui.components.ReadableWidth
import com.forkwiseai.app.ui.home.SheetAction
import com.forkwiseai.app.ui.home.TopBar
import com.forkwiseai.app.ui.theme.extra
import com.forkwiseai.app.voice.ReadAloud
import kotlinx.coroutines.launch

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun ChatPane(
    session: ChatSession,
    wide: Boolean,
    modelLabel: String,
    mode: String,
    pending: Draft?,
    onPendingUsed: () -> Unit,
    onMenu: () -> Unit,
    onNew: () -> Unit,
    onModel: () -> Unit,
    onMode: (String) -> Unit,
    send: (Draft, Boolean) -> Unit,
    onVoice: () -> Unit,
    onDeleted: () -> Unit,
    openChat: (String) -> Unit,
) {
    val state by session.state.collectAsStateWithLifecycle()
    val context = LocalContext.current
    val scope = rememberCoroutineScope()
    val list = rememberLazyListState()
    val turns = remember(state.messages) { buildTurns(state.messages) }
    var menu by remember { mutableStateOf(false) }
    var renaming by remember { mutableStateOf(false) }
    var deleting by remember { mutableStateOf(false) }
    var userMenu by remember { mutableStateOf<Message?>(null) }
    var refill by remember { mutableStateOf(Draft("", emptyList())) }
    val clipboard = LocalClipboardManager.current

    LaunchedEffect(pending) {
        if (pending != null) {
            send(pending, false)
            onPendingUsed()
        }
    }
    // Back from the background: pick the live run up again where it stopped.
    val owner = LocalLifecycleOwner.current
    DisposableEffect(owner) {
        val observer = LifecycleEventObserver { _, event -> if (event == Lifecycle.Event.ON_RESUME) session.resume() }
        owner.lifecycle.addObserver(observer)
        onDispose { owner.lifecycle.removeObserver(observer) }
    }
    LaunchedEffect(state.live.running) {
        if (!state.live.running) Account.patchChat(session.chatId, running = false)
    }

    // Follow the newest text unless the person scrolled up to read. Sending always comes back down.
    val atBottom by remember { derivedStateOf { val info = list.layoutInfo; info.visibleItemsInfo.lastOrNull()?.let { it.index >= info.totalItemsCount - 2 } ?: true } }
    var follow by remember { mutableStateOf(true) }
    LaunchedEffect(list.isScrollInProgress) {
        if (list.isScrollInProgress) follow = atBottom
    }
    LaunchedEffect(atBottom) { if (atBottom) follow = true }
    val itemCount = turns.size + 2
    val jump: () -> Unit = {
        follow = true
        scope.launch { if (itemCount > 0) list.animateScrollToItem(itemCount - 1) }
    }
    val sendNow: (Draft, Boolean) -> Unit = { draft, voice -> send(draft, voice); jump() }
    LaunchedEffect(itemCount, state.live.text.length / 160, state.live.tools.size, state.live.waiting.size, state.live.running) {
        if (follow && itemCount > 0) list.animateScrollToItem(itemCount - 1)
    }
    LaunchedEffect(state.loading) {
        if (!state.loading && itemCount > 0) list.scrollToItem(itemCount - 1)
    }

    Column(Modifier.fillMaxSize()) {
        TopBar(
            title = state.title,
            wide = wide,
            onMenu = onMenu,
            onNew = onNew,
            actions = {
                if (state.previewUrl.isNotBlank()) {
                    IconButton(onClick = { CustomTabsIntent.Builder().build().launchUrl(context, Uri.parse(state.previewUrl)) }) {
                        Icon(Icons.Rounded.OpenInBrowser, stringResource(R.string.open_preview))
                    }
                }
                Box {
                    IconButton(onClick = { menu = true }) { Icon(Icons.Rounded.MoreVert, stringResource(R.string.more)) }
                    DropdownMenu(menu, { menu = false }) {
                        val pinned = state.chat.bool("pinned")
                        DropdownMenuItem({ Text(stringResource(if (pinned) R.string.unpin else R.string.pin)) }, leadingIcon = { Icon(Icons.Rounded.PushPin, null) }, onClick = {
                            menu = false
                            scope.launch { runCatching { session.setPinned(!pinned) } }
                        })
                        DropdownMenuItem({ Text(stringResource(R.string.rename)) }, leadingIcon = { Icon(Icons.Rounded.DriveFileRenameOutline, null) }, onClick = { menu = false; renaming = true })
                        DropdownMenuItem({ Text(stringResource(R.string.share_chat)) }, leadingIcon = { Icon(Icons.Rounded.Share, null) }, onClick = {
                            menu = false
                            scope.launch {
                                try {
                                    val url = session.shareLink()
                                    context.startActivity(Intent.createChooser(Intent(Intent.ACTION_SEND).setType("text/plain").putExtra(Intent.EXTRA_TEXT, url), null))
                                } catch (problem: ApiException) {
                                    Toasts.show(problem.message ?: "")
                                }
                            }
                        })
                        DropdownMenuItem({ Text(stringResource(R.string.delete_chat), color = extra.danger) }, leadingIcon = { Icon(Icons.Rounded.Delete, null, tint = extra.danger) }, onClick = { menu = false; deleting = true })
                    }
                }
            },
        )
        Box(Modifier.weight(1f).fillMaxWidth()) {
            when {
                state.loading -> CircularProgressIndicator(Modifier.align(Alignment.Center).size(26.dp), strokeWidth = 2.dp, color = extra.subtle)
                state.missing -> Empty(Icons.Rounded.SearchOff, stringResource(R.string.chat_not_found), stringResource(R.string.new_chat), onNew)
                state.offline && state.messages.isEmpty() -> Empty(Icons.Rounded.CloudOff, stringResource(R.string.error_offline), stringResource(R.string.retry)) { session.resume() }
                else -> LazyColumn(
                    state = list,
                    modifier = Modifier.fillMaxSize(),
                    contentPadding = PaddingValues(top = 8.dp, bottom = 24.dp),
                    horizontalAlignment = Alignment.CenterHorizontally,
                ) {
                    itemsIndexed(turns, key = { index, turn -> turn.user?.id ?: "t$index" }) { index, turn ->
                        val last = index == turns.lastIndex
                        Column(
                            Modifier
                                .animateItem(fadeInSpec = tween(320), placementSpec = spring(stiffness = 400f), fadeOutSpec = tween(160))
                                .widthIn(max = ReadableWidth).fillMaxWidth().padding(horizontal = 18.dp, vertical = 10.dp),
                            verticalArrangement = Arrangement.spacedBy(12.dp),
                        ) {
                            turn.user?.let { message -> UserBubble(message, state.workspace) { userMenu = message } }
                            turn.parts.forEachIndexed { partIndex, part ->
                                when (part) {
                                    is Part.Thought -> ThoughtView(part.text, live = false)
                                    is Part.Steps -> StepsView(part.calls, live = last && state.live.running)
                                    is Part.Text -> {
                                        Markdown(part.message.content)
                                        val final = partIndex == turn.parts.indexOfLast { it is Part.Text }
                                        if (final && !(last && state.live.running)) {
                                            AnswerActions(
                                                part.message,
                                                onSpeak = { ReadAloud.say(context, it) },
                                                onRetry = {
                                                    val asked = turn.user ?: return@AnswerActions
                                                    scope.launch {
                                                        try {
                                                            val text = session.rewind(asked.id)
                                                            sendNow(Draft(text.ifBlank { asked.content }, emptyList()), false)
                                                        } catch (problem: ApiException) {
                                                            Toasts.show(problem.message ?: "")
                                                        }
                                                    }
                                                },
                                                onBranch = {
                                                    scope.launch {
                                                        try {
                                                            val id = session.fork(part.message.id)
                                                            Account.loadChats()
                                                            openChat(id)
                                                        } catch (problem: ApiException) {
                                                            Toasts.show(problem.message ?: "")
                                                        }
                                                    }
                                                },
                                            )
                                        }
                                    }
                                }
                            }
                            if (!(last && state.live.running)) {
                                val calls = turn.parts.filterIsInstance<Part.Steps>().flatMap { it.calls }
                                MediaStrip(calls.mapNotNull { it.meta.str("image").ifBlank { null } }.distinct().take(8), state.workspace)
                                SourcesRow(calls.flatMap { sitesOf(it) }.distinctBy { it.first }.take(10))
                                if (last && state.previewUrl.isNotBlank()) PreviewCard(state.previewUrl)
                            }
                        }
                    }
                    item(key = "live") {
                        Column(Modifier.widthIn(max = ReadableWidth).fillMaxWidth().padding(horizontal = 18.dp, vertical = 6.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
                            if (state.live.running) {
                                TodosCard(state.todos.takeIf { list -> list.any { it.str("status") != "completed" } }.orEmpty())
                                LiveTurn(state.live, session::respond)
                            }
                            state.live.notices.lastOrNull()?.let { Text(it, style = MaterialTheme.typography.bodySmall, color = extra.warning) }
                            if (state.live.compacting) Text(stringResource(R.string.context_summarized), style = MaterialTheme.typography.bodySmall, color = extra.subtle)
                            state.live.queued.forEach { Text(stringResource(R.string.queued, it), style = MaterialTheme.typography.bodySmall, color = extra.subtle) }
                            if (state.live.error.isNotBlank()) {
                                Text(
                                    stringResource(R.string.run_failed, state.live.error),
                                    style = MaterialTheme.typography.bodyMedium,
                                    color = extra.danger,
                                    modifier = Modifier.fillMaxWidth().clip(RoundedCornerShape(14.dp)).background(extra.danger.copy(alpha = 0.08f)).clickable { session.clearError() }.padding(14.dp),
                                )
                            }
                            if (state.reconnecting) Text(stringResource(R.string.reconnecting), style = MaterialTheme.typography.bodySmall, color = extra.subtle)
                        }
                    }
                    item(key = "end") { Spacer(Modifier.height(4.dp)) }
                }
            }
            androidx.compose.animation.AnimatedVisibility(
                visible = !atBottom && !state.loading,
                enter = fadeIn() + scaleIn(initialScale = 0.8f),
                exit = fadeOut() + scaleOut(targetScale = 0.8f),
                modifier = Modifier.align(Alignment.BottomCenter).padding(bottom = 12.dp),
            ) {
                Box(
                    Modifier.size(40.dp).clip(CircleShape).background(MaterialTheme.colorScheme.surfaceContainerHigh).clickable { scope.launch { list.animateScrollToItem(itemCount - 1) } },
                    contentAlignment = Alignment.Center,
                ) { Icon(Icons.Rounded.KeyboardArrowDown, stringResource(R.string.jump_to_latest)) }
            }
        }
        Composer(
            running = state.live.running,
            busy = state.uploading > 0,
            modelLabel = modelLabel,
            mode = mode,
            initialText = refill.text,
            initialFiles = refill.files,
            onModel = onModel,
            onMode = onMode,
            onSend = { sendNow(it, false) },
            onStop = { session.stop(); jump() },
            onVoice = onVoice,
        )
    }

    userMenu?.let { message ->
        ModalBottomSheet(onDismissRequest = { userMenu = null }, containerColor = MaterialTheme.colorScheme.surfaceContainerLow) {
            Column(Modifier.padding(bottom = 28.dp)) {
                SheetAction(Icons.Rounded.ContentCopy, stringResource(R.string.copy)) {
                    clipboard.setText(AnnotatedString(message.content))
                    userMenu = null
                }
                SheetAction(Icons.Rounded.DriveFileRenameOutline, stringResource(R.string.edit)) {
                    userMenu = null
                    scope.launch {
                        try {
                            val text = session.rewind(message.id)
                            refill = Draft(text.ifBlank { message.content }, emptyList())
                        } catch (problem: ApiException) {
                            Toasts.show(problem.message ?: "")
                        }
                    }
                }
            }
        }
    }
    if (renaming) {
        var title by remember { mutableStateOf(state.title) }
        AlertDialog(
            onDismissRequest = { renaming = false },
            title = { Text(stringResource(R.string.rename_chat)) },
            text = { Field(title, { title = it }, stringResource(R.string.title), last = true) },
            confirmButton = { TextButton(onClick = { scope.launch { runCatching { session.rename(title.trim()) }; renaming = false } }) { Text(stringResource(R.string.save)) } },
            dismissButton = { TextButton(onClick = { renaming = false }) { Text(stringResource(R.string.cancel)) } },
        )
    }
    if (deleting) {
        AlertDialog(
            onDismissRequest = { deleting = false },
            title = { Text(stringResource(R.string.delete_chat)) },
            text = { Text(stringResource(R.string.delete_chat_text)) },
            confirmButton = {
                TextButton(onClick = {
                    scope.launch {
                        runCatching { session.delete() }.onSuccess { onDeleted() }.onFailure { Toasts.show(it.message ?: "") }
                        deleting = false
                    }
                }) { Text(stringResource(R.string.delete), color = extra.danger) }
            },
            dismissButton = { TextButton(onClick = { deleting = false }) { Text(stringResource(R.string.cancel)) } },
        )
    }
}

