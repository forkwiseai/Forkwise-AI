package com.forkwiseai.app.ui.home

import com.forkwiseai.app.ui.components.Lc
import android.content.Intent
import androidx.compose.animation.AnimatedContent
import androidx.compose.animation.core.tween
import androidx.compose.animation.fadeIn
import androidx.compose.animation.fadeOut
import androidx.compose.animation.togetherWith
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.imePadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.statusBarsPadding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.DrawerValue
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.ModalBottomSheet
import androidx.compose.material3.ModalDrawerSheet
import androidx.compose.material3.ModalNavigationDrawer
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.VerticalDivider
import androidx.compose.material3.rememberDrawerState
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.graphicsLayer
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.platform.LocalConfiguration
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextDirection
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import androidx.lifecycle.viewmodel.compose.viewModel
import com.forkwiseai.app.R
import com.forkwiseai.app.data.Account
import com.forkwiseai.app.data.Api
import com.forkwiseai.app.data.ApiException
import com.forkwiseai.app.data.ChatSession
import com.forkwiseai.app.data.ChatSummary
import com.forkwiseai.app.data.Prefs
import com.forkwiseai.app.data.child
import com.forkwiseai.app.data.jsonOf
import com.forkwiseai.app.data.str
import com.forkwiseai.app.ui.Arrival
import com.forkwiseai.app.ui.Incoming
import com.forkwiseai.app.ui.Routes
import com.forkwiseai.app.ui.Toasts
import com.forkwiseai.app.ui.auth.Field
import com.forkwiseai.app.ui.chat.ChatPane
import com.forkwiseai.app.ui.chat.Composer
import com.forkwiseai.app.ui.chat.Draft
import com.forkwiseai.app.ui.chat.ModelSheet
import com.forkwiseai.app.ui.components.Hue
import com.forkwiseai.app.ui.components.ReadableWidth
import com.forkwiseai.app.ui.components.color
import com.forkwiseai.app.ui.components.haptic
import com.forkwiseai.app.ui.more.RatePrompt
import com.forkwiseai.app.ui.theme.extra
import kotlinx.coroutines.launch
import java.util.Calendar

/** The main screen: the chat list in a drawer (always open on wide screens) and the current chat. */
@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun HomeScreen(startChat: String, startProject: String, go: (String) -> Unit, openChat: (String) -> Unit) {
    var chatId by rememberSaveable { mutableStateOf(startChat) }
    var project by rememberSaveable { mutableStateOf(startProject) }
    val drawer = rememberDrawerState(DrawerValue.Closed)
    val scope = rememberCoroutineScope()
    val wide = LocalConfiguration.current.screenWidthDp >= 840
    var menuFor by remember { mutableStateOf<ChatSummary?>(null) }
    var pending by remember { mutableStateOf<Draft?>(null) }
    var prefill by remember { mutableStateOf(Draft("", emptyList())) }
    val tap = haptic()
    val focus = androidx.compose.ui.platform.LocalFocusManager.current
    val keyboard = androidx.compose.ui.platform.LocalSoftwareKeyboardController.current
    // Opening the menu puts the composer away, keyboard and all.
    LaunchedEffect(drawer.targetValue) {
        if (drawer.targetValue == DrawerValue.Open) {
            focus.clearFocus(force = true)
            keyboard?.hide()
        }
    }

    val incoming by Incoming.next.collectAsStateWithLifecycle()
    LaunchedEffect(incoming) {
        val arrival = incoming
        if (arrival is Arrival.Shared) {
            Incoming.take()
            chatId = ""
            prefill = Draft(arrival.text, listOfNotNull(arrival.file?.let { runCatching { Api.describe(it) }.getOrNull() }))
        }
    }

    val select: (String) -> Unit = { id ->
        chatId = id
        project = ""
        scope.launch { drawer.close() }
    }
    val newChat: () -> Unit = {
        tap()
        chatId = ""
        project = ""
        prefill = Draft("", emptyList())
        scope.launch { drawer.close() }
    }
    val sheet: @Composable () -> Unit = {
        DrawerContent(chatId, select, newChat, { route -> scope.launch { drawer.close() }; go(route) }) { menuFor = it }
    }

    val body: @Composable () -> Unit = {
        Main(
            chatId = chatId,
            project = project,
            wide = wide,
            prefill = prefill,
            pending = pending,
            onPendingUsed = { pending = null },
            onMenu = { scope.launch { drawer.open() } },
            onNew = newChat,
            onCreated = { id, draft -> pending = draft; chatId = id },
            onDeleted = { chatId = "" },
            openChat = openChat,
            go = go,
        )
    }

    if (wide) {
        Row(Modifier.fillMaxSize().background(MaterialTheme.colorScheme.background)) {
            Box(Modifier.width(320.dp).fillMaxHeight().background(MaterialTheme.colorScheme.surfaceContainerLow)) { sheet() }
            VerticalDivider(color = MaterialTheme.colorScheme.outlineVariant)
            Box(Modifier.weight(1f)) { body() }
        }
    } else {
        ModalNavigationDrawer(
            drawerState = drawer,
            drawerContent = {
                ModalDrawerSheet(drawerContainerColor = MaterialTheme.colorScheme.surfaceContainerLow, drawerShape = RoundedCornerShape(topEnd = 24.dp, bottomEnd = 24.dp), modifier = Modifier.widthIn(max = 340.dp)) { sheet() }
            },
        ) { body() }
    }

    menuFor?.let { chat -> ChatMenu(chat, onDismiss = { menuFor = null }, onDeleted = { if (chat.id == chatId) chatId = "" }) }
    RatePrompt()
}

@OptIn(ExperimentalMaterial3Api::class)
@Composable
private fun Main(
    chatId: String,
    project: String,
    wide: Boolean,
    prefill: Draft,
    pending: Draft?,
    onPendingUsed: () -> Unit,
    onMenu: () -> Unit,
    onNew: () -> Unit,
    onCreated: (String, Draft) -> Unit,
    onDeleted: () -> Unit,
    openChat: (String) -> Unit,
    go: (String) -> Unit,
) {
    val models by Account.models.collectAsStateWithLifecycle()
    var model by rememberSaveable { mutableStateOf(Account.defaultModel()) }
    var effort by rememberSaveable { mutableStateOf(Prefs.effort) }
    var mode by rememberSaveable { mutableStateOf("auto") }
    var modelSheet by remember { mutableStateOf(false) }
    var creating by remember { mutableStateOf(false) }
    val scope = rememberCoroutineScope()
    LaunchedEffect(models) { if (models.none { it.key == model }) model = Account.defaultModel() }
    val label = models.firstOrNull { it.key == model }?.label.orEmpty()

    Column(Modifier.fillMaxSize().background(MaterialTheme.colorScheme.background).statusBarsPadding().imePadding()) {
        AnimatedContent(chatId, transitionSpec = { fadeIn(tween(220)) togetherWith fadeOut(tween(120)) }, label = "chat", modifier = Modifier.weight(1f)) { id ->
            if (id.isEmpty()) {
                Column(Modifier.fillMaxSize()) {
                    TopBar(title = "", wide = wide, onMenu = onMenu, onNew = null, actions = {})
                    Welcome(
                        modifier = Modifier.weight(1f),
                        onSuggestion = { prompt -> onCreatedDraft(scope, prompt, model, mode, project, onCreated) { creating = it } },
                    )
                    Composer(
                        running = false,
                        busy = creating,
                        modelLabel = label,
                        mode = mode,
                        initialText = prefill.text,
                        initialFiles = prefill.files,
                        onModel = { modelSheet = true },
                        onMode = { mode = it },
                        onSend = { draft -> createAndSend(scope, draft, model, mode, project, onCreated) { creating = it } },
                        onStop = {},
                        onVoice = { go(Routes.voice()) },
                    )
                }
            } else {
                val session: ChatSession = viewModel(key = "chat-$id") { ChatSession(id) }
                ChatPane(
                    session = session,
                    wide = wide,
                    modelLabel = label,
                    mode = mode,
                    pending = pending,
                    onPendingUsed = onPendingUsed,
                    onMenu = onMenu,
                    onNew = onNew,
                    onModel = { modelSheet = true },
                    onMode = { mode = it },
                    send = { draft, voice -> session.sendDraft(draft.text, draft.files, model, mode, effort, voice, draft.skills) { Toasts.show(it) } },
                    onVoice = { go(Routes.voice(id)) },
                    onDeleted = onDeleted,
                    openChat = openChat,
                )
            }
        }
    }
    if (modelSheet) {
        ModelSheet(
            selected = model,
            effort = effort,
            onPick = { model = it; Prefs.model = it; modelSheet = false },
            onEffort = { effort = it; Prefs.effort = it },
            onDismiss = { modelSheet = false },
        )
    }
}

private fun onCreatedDraft(scope: kotlinx.coroutines.CoroutineScope, prompt: String, model: String, mode: String, project: String, onCreated: (String, Draft) -> Unit, busy: (Boolean) -> Unit) =
    createAndSend(scope, Draft(prompt, emptyList()), model, mode, project, onCreated, busy)

private fun createAndSend(scope: kotlinx.coroutines.CoroutineScope, draft: Draft, model: String, mode: String, project: String, onCreated: (String, Draft) -> Unit, busy: (Boolean) -> Unit) {
    busy(true)
    scope.launch {
        try {
            val chat = Api.post("/api/chats", jsonOf("kind" to "chat", "model" to model, "mode" to mode, "project_id" to project)).child("chat")
            val id = chat.str("id")
            Account.addChat(ChatSummary(id, chat.str("title"), "chat", false, true, false, project, System.currentTimeMillis() / 1000.0))
            onCreated(id, draft)
        } catch (problem: ApiException) {
            Toasts.show(problem.message ?: "")
        }
        busy(false)
    }
}

@Composable
fun TopBar(title: String, wide: Boolean, onMenu: () -> Unit, onNew: (() -> Unit)?, actions: @Composable () -> Unit) {
    Row(Modifier.fillMaxWidth().height(56.dp).padding(horizontal = 4.dp), verticalAlignment = Alignment.CenterVertically) {
        if (!wide) IconButton(onClick = onMenu) { Icon(Lc.Menu, stringResource(R.string.open_menu)) } else Spacer(Modifier.width(12.dp))
        // The title sits in the middle, as in native chat apps; on the start screen it is the app's name.
        Text(
            title.ifBlank { stringResource(R.string.app_name) },
            style = MaterialTheme.typography.titleMedium.copy(textDirection = TextDirection.Content),
            textAlign = androidx.compose.ui.text.style.TextAlign.Center,
            maxLines = 1,
            overflow = TextOverflow.Ellipsis,
            modifier = Modifier.weight(1f).padding(horizontal = 8.dp),
        )
        actions()
        if (onNew != null) IconButton(onClick = onNew) { Icon(Lc.NewChat, stringResource(R.string.new_chat)) } else Spacer(Modifier.width(48.dp))
    }
}

private data class Suggestion(val icon: ImageVector, val title: Int, val prompt: Int, val hue: Hue)

@OptIn(ExperimentalLayoutApi::class)
@Composable
private fun Welcome(modifier: Modifier, onSuggestion: (String) -> Unit) {
    val user by Account.user.collectAsStateWithLifecycle()
    val first = user?.name?.trim()?.substringBefore(' ').orEmpty()
    val hour = Calendar.getInstance().get(Calendar.HOUR_OF_DAY)
    val greeting = when {
        first.isBlank() -> stringResource(R.string.greeting_plain)
        hour < 12 -> stringResource(R.string.greeting_morning, first)
        hour < 18 -> stringResource(R.string.greeting_afternoon, first)
        else -> stringResource(R.string.greeting_evening, first)
    }
    val context = LocalContext.current
    val suggestions = listOf(
        Suggestion(Lc.Apps, R.string.suggest_app, R.string.suggest_app_prompt, Hue.Blue),
        Suggestion(Lc.Language, R.string.suggest_site, R.string.suggest_site_prompt, Hue.Teal),
        Suggestion(Lc.TravelExplore, R.string.suggest_research, R.string.suggest_research_prompt, Hue.Violet),
        Suggestion(Lc.Movie, R.string.suggest_video, R.string.suggest_video_prompt, Hue.Pink),
        Suggestion(Lc.SportsEsports, R.string.suggest_game, R.string.suggest_game_prompt, Hue.Orange),
        Suggestion(Lc.Schedule, R.string.suggest_automate, R.string.suggest_automate_prompt, Hue.Green),
    )
    var shown by remember { mutableStateOf(false) }
    LaunchedEffect(Unit) { shown = true }
    val rise by androidx.compose.animation.core.animateFloatAsState(if (shown) 1f else 0f, androidx.compose.animation.core.tween(600, easing = androidx.compose.animation.core.FastOutSlowInEasing), label = "rise")
    Box(modifier.fillMaxWidth()) {
        Column(
            Modifier.align(Alignment.Center).widthIn(max = ReadableWidth).padding(horizontal = 28.dp).graphicsLayer { alpha = rise; translationY = (1f - rise) * 30f },
            horizontalAlignment = Alignment.CenterHorizontally,
        ) {
            com.forkwiseai.app.ui.components.BrandOrb(Modifier.size(72.dp))
            Spacer(Modifier.height(24.dp))
            Text(greeting, style = MaterialTheme.typography.headlineMedium, textAlign = androidx.compose.ui.text.style.TextAlign.Center)
            Spacer(Modifier.height(8.dp))
            Text(stringResource(R.string.home_subtitle), style = MaterialTheme.typography.bodyLarge, color = extra.subtle, textAlign = androidx.compose.ui.text.style.TextAlign.Center)
        }
        androidx.compose.foundation.lazy.LazyRow(
            Modifier.align(Alignment.BottomCenter).fillMaxWidth().padding(bottom = 10.dp),
            contentPadding = androidx.compose.foundation.layout.PaddingValues(horizontal = 16.dp),
            horizontalArrangement = Arrangement.spacedBy(8.dp),
        ) {
            items(suggestions.size) { index ->
                val item = suggestions[index]
                val appear by androidx.compose.animation.core.animateFloatAsState(
                    if (shown) 1f else 0f,
                    androidx.compose.animation.core.tween(420, delayMillis = 250 + index * 60, easing = androidx.compose.animation.core.FastOutSlowInEasing),
                    label = "chip",
                )
                Row(
                    Modifier
                        .graphicsLayer { alpha = appear; translationX = (1f - appear) * 40f }
                        .clip(RoundedCornerShape(50))
                        .border(1.dp, MaterialTheme.colorScheme.outlineVariant, RoundedCornerShape(50))
                        .clickable { onSuggestion(context.getString(item.prompt)) }
                        .padding(horizontal = 14.dp, vertical = 10.dp),
                    verticalAlignment = Alignment.CenterVertically,
                ) {
                    Icon(item.icon, null, tint = extra.subtle, modifier = Modifier.size(17.dp))
                    Spacer(Modifier.width(8.dp))
                    Text(stringResource(item.title), style = MaterialTheme.typography.labelLarge)
                }
            }
        }
    }
}

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun ChatMenu(chat: ChatSummary, onDismiss: () -> Unit, onDeleted: () -> Unit) {
    val scope = rememberCoroutineScope()
    val context = LocalContext.current
    var renaming by remember { mutableStateOf(false) }
    var deleting by remember { mutableStateOf(false) }
    var title by remember { mutableStateOf(chat.title) }
    val copied = stringResource(R.string.share_link_copied)
    ModalBottomSheet(onDismissRequest = onDismiss, containerColor = MaterialTheme.colorScheme.surfaceContainerLow) {
        Column(Modifier.padding(bottom = 28.dp)) {
            Text(chat.title, style = MaterialTheme.typography.titleMedium, maxLines = 1, overflow = TextOverflow.Ellipsis, modifier = Modifier.padding(horizontal = 24.dp, vertical = 8.dp))
            SheetAction(Lc.PushPin, stringResource(if (chat.pinned) R.string.unpin else R.string.pin)) {
                scope.launch {
                    runCatching { Api.patch("/api/chats/${chat.id}", jsonOf("pinned" to !chat.pinned)) }.onSuccess { Account.patchChat(chat.id, pinned = !chat.pinned) }
                    onDismiss()
                }
            }
            SheetAction(Lc.DriveFileRenameOutline, stringResource(R.string.rename)) { renaming = true }
            SheetAction(Lc.Share, stringResource(R.string.share_chat)) {
                scope.launch {
                    try {
                        val data = Api.post("/api/chats/${chat.id}/share", jsonOf("visibility" to "public", "update" to true))
                        val url = data.str("url").ifBlank { Api.site + "/share/" + data.str("token") }
                        context.startActivity(Intent.createChooser(Intent(Intent.ACTION_SEND).setType("text/plain").putExtra(Intent.EXTRA_TEXT, url), null))
                        Toasts.show(copied)
                    } catch (problem: ApiException) {
                        Toasts.show(problem.message ?: "")
                    }
                    onDismiss()
                }
            }
            SheetAction(Lc.Delete, stringResource(R.string.delete_chat), danger = true) { deleting = true }
        }
    }
    if (renaming) {
        AlertDialog(
            onDismissRequest = { renaming = false },
            title = { Text(stringResource(R.string.rename_chat)) },
            text = { Field(title, { title = it }, stringResource(R.string.title), last = true) },
            confirmButton = {
                TextButton(onClick = {
                    scope.launch {
                        runCatching { Api.patch("/api/chats/${chat.id}", jsonOf("title" to title.trim())) }.onSuccess { Account.patchChat(chat.id, title = title.trim()) }
                        renaming = false
                        onDismiss()
                    }
                }) { Text(stringResource(R.string.save)) }
            },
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
                        runCatching { Api.delete("/api/chats/${chat.id}") }.onSuccess { Account.dropChat(chat.id); onDeleted() }.onFailure { Toasts.show(it.message ?: "") }
                        deleting = false
                        onDismiss()
                    }
                }) { Text(stringResource(R.string.delete), color = extra.danger) }
            },
            dismissButton = { TextButton(onClick = { deleting = false }) { Text(stringResource(R.string.cancel)) } },
        )
    }
}

@Composable
fun SheetAction(icon: ImageVector, label: String, danger: Boolean = false, onClick: () -> Unit) {
    Row(Modifier.fillMaxWidth().clickable(onClick = onClick).padding(horizontal = 24.dp, vertical = 15.dp), verticalAlignment = Alignment.CenterVertically) {
        Icon(icon, null, tint = if (danger) extra.danger else extra.subtle, modifier = Modifier.size(22.dp))
        Spacer(Modifier.width(18.dp))
        Text(label, style = MaterialTheme.typography.bodyLarge, color = if (danger) extra.danger else MaterialTheme.colorScheme.onSurface)
    }
}
