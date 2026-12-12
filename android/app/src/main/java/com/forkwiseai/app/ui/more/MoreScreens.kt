package com.forkwiseai.app.ui.more

import android.net.Uri
import androidx.browser.customtabs.CustomTabsIntent
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.aspectRatio
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.lazy.grid.GridCells
import androidx.compose.foundation.lazy.grid.LazyVerticalGrid
import androidx.compose.foundation.lazy.grid.items
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.rounded.Add
import androidx.compose.material.icons.rounded.Check
import androidx.compose.material.icons.rounded.AutoAwesome
import androidx.compose.material.icons.rounded.ChatBubbleOutline
import androidx.compose.material.icons.rounded.Delete
import androidx.compose.material.icons.rounded.Description
import androidx.compose.material.icons.rounded.Extension
import androidx.compose.material.icons.rounded.Folder
import androidx.compose.material.icons.rounded.Image
import androidx.compose.material.icons.rounded.Language
import androidx.compose.material.icons.rounded.Movie
import androidx.compose.material.icons.rounded.PhotoLibrary
import androidx.compose.material.icons.rounded.PlayArrow
import androidx.compose.material.icons.rounded.Schedule
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.ExtendedFloatingActionButton
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.ModalBottomSheet
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import coil.compose.AsyncImage
import com.forkwiseai.app.R
import com.forkwiseai.app.data.Account
import com.forkwiseai.app.data.Api
import com.forkwiseai.app.data.bool
import com.forkwiseai.app.data.child
import com.forkwiseai.app.data.double
import com.forkwiseai.app.data.jsonOf
import com.forkwiseai.app.data.list
import com.forkwiseai.app.data.long
import com.forkwiseai.app.data.str
import com.forkwiseai.app.ui.auth.Field
import com.forkwiseai.app.ui.components.Badge
import com.forkwiseai.app.ui.components.Centered
import com.forkwiseai.app.ui.components.Empty
import com.forkwiseai.app.ui.components.Group
import com.forkwiseai.app.ui.components.GroupDivider
import com.forkwiseai.app.ui.components.Hue
import com.forkwiseai.app.ui.components.ListRow
import com.forkwiseai.app.ui.components.PluginFallback
import com.forkwiseai.app.ui.components.lookFor
import com.forkwiseai.app.ui.components.Page
import com.forkwiseai.app.ui.components.Pill
import com.forkwiseai.app.ui.components.PrimaryButton
import com.forkwiseai.app.ui.components.SectionTitle
import com.forkwiseai.app.ui.components.ToggleRow
import com.forkwiseai.app.ui.settings.attempt
import com.forkwiseai.app.ui.settings.whenText
import com.forkwiseai.app.ui.theme.extra
import kotlinx.coroutines.launch
import kotlinx.serialization.json.JsonObject

@Composable
private fun AddButton(label: String, onClick: () -> Unit) {
    ExtendedFloatingActionButton(
        onClick = onClick,
        icon = { Icon(Icons.Rounded.Add, null) },
        text = { Text(label) },
        containerColor = MaterialTheme.colorScheme.primary,
        contentColor = MaterialTheme.colorScheme.onPrimary,
    )
}

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun ProjectsScreen(onBack: () -> Unit, go: (String) -> Unit) {
    val scope = rememberCoroutineScope()
    var rows by remember { mutableStateOf<List<JsonObject>?>(null) }
    var reload by remember { mutableIntStateOf(0) }
    var adding by remember { mutableStateOf(false) }
    LaunchedEffect(reload) { runCatching { rows = Api.get("/api/projects").list("projects") } }
    Page(stringResource(R.string.menu_projects), onBack, floating = { AddButton(stringResource(R.string.new_project)) { adding = true } }) { padding ->
        Centered(Modifier.padding(padding).verticalScroll(rememberScrollState())) {
            Text(stringResource(R.string.projects_text), style = MaterialTheme.typography.bodyMedium, color = extra.subtle, modifier = Modifier.padding(20.dp))
            val list = rows
            if (list != null && list.isEmpty()) Empty(Icons.Rounded.Folder, stringResource(R.string.no_projects))
            if (!list.isNullOrEmpty()) Group {
                list.forEachIndexed { index, row ->
                    if (index > 0) GroupDivider()
                    ListRow(Icons.Rounded.Folder, row.str("name"), row.str("description").ifBlank { null }, value = row.long("chats").toString(), onClick = { go(com.forkwiseai.app.ui.Routes.project(row.str("id"))) }, hue = Hue.of(row.str("name")))
                }
            }
            Spacer(Modifier.height(96.dp))
        }
    }
    if (adding) {
        var name by remember { mutableStateOf("") }
        var description by remember { mutableStateOf("") }
        var instructions by remember { mutableStateOf("") }
        ModalBottomSheet(onDismissRequest = { adding = false }, containerColor = MaterialTheme.colorScheme.surfaceContainerLow) {
            Column(Modifier.padding(horizontal = 20.dp).padding(bottom = 24.dp).navigationBarsPadding().verticalScroll(rememberScrollState()), verticalArrangement = Arrangement.spacedBy(12.dp)) {
                Text(stringResource(R.string.new_project), style = MaterialTheme.typography.titleMedium)
                Field(name, { name = it }, stringResource(R.string.project_name))
                Field(description, { description = it }, stringResource(R.string.project_description))
                Field(instructions, { instructions = it }, stringResource(R.string.project_instructions), singleLine = false, minLines = 3)
                PrimaryButton(stringResource(R.string.save), Modifier.fillMaxWidth(), enabled = name.isNotBlank(), icon = Icons.Rounded.Check) {
                    scope.launch {
                        if (attempt { Api.post("/api/projects", jsonOf("name" to name.trim(), "description" to description.trim(), "instructions" to instructions.trim())) }) {
                            adding = false
                            reload++
                        }
                    }
                }
            }
        }
    }
}

@Composable
fun ProjectScreen(id: String, onBack: () -> Unit, openChat: (String) -> Unit, newChat: (String) -> Unit) {
    val scope = rememberCoroutineScope()
    var project by remember { mutableStateOf<JsonObject?>(null) }
    var instructions by remember { mutableStateOf("") }
    var deleting by remember { mutableStateOf(false) }
    val chats by Account.chats.collectAsStateWithLifecycle()
    val saved = stringResource(R.string.saved)
    LaunchedEffect(id) {
        runCatching {
            val data = Api.get("/api/projects/$id")
            project = data.child("project").takeIf { it.isNotEmpty() } ?: data
            instructions = project?.str("instructions").orEmpty()
        }
    }
    Page(project?.str("name").orEmpty(), onBack, actions = {
        IconButton(onClick = { deleting = true }) { Icon(Icons.Rounded.Delete, stringResource(R.string.delete)) }
    }, floating = { AddButton(stringResource(R.string.new_chat)) { newChat(id) } }) { padding ->
        Centered(Modifier.padding(padding).verticalScroll(rememberScrollState())) {
            project?.str("description")?.takeIf { it.isNotBlank() }?.let {
                Text(it, style = MaterialTheme.typography.bodyLarge, color = extra.subtle, modifier = Modifier.padding(20.dp))
            }
            SectionTitle(stringResource(R.string.project_instructions))
            Column(Modifier.padding(horizontal = 16.dp)) {
                Field(instructions, { instructions = it }, stringResource(R.string.project_instructions), singleLine = false, minLines = 3)
                TextButton(onClick = { scope.launch { if (attempt { Api.patch("/api/projects/$id", jsonOf("instructions" to instructions)) }) com.forkwiseai.app.ui.Toasts.show(saved) } }) {
                    Text(stringResource(R.string.save))
                }
            }
            SectionTitle(stringResource(R.string.project_chats))
            val mine = chats.filter { it.projectId == id }
            if (mine.isEmpty()) {
                Empty(Icons.Rounded.ChatBubbleOutline, stringResource(R.string.no_chats))
            } else {
                Group {
                    mine.forEachIndexed { index, chat ->
                        if (index > 0) GroupDivider()
                        ListRow(Icons.Rounded.ChatBubbleOutline, chat.title.ifBlank { stringResource(R.string.new_chat) }, onClick = { openChat(chat.id) }, hue = Hue.Slate)
                    }
                }
            }
            Spacer(Modifier.height(96.dp))
        }
    }
    if (deleting) {
        AlertDialog(
            onDismissRequest = { deleting = false },
            title = { Text(stringResource(R.string.delete)) },
            text = { Text(project?.str("name").orEmpty()) },
            confirmButton = { TextButton(onClick = { scope.launch { if (attempt { Api.delete("/api/projects/$id") }) { deleting = false; onBack() } } }) { Text(stringResource(R.string.delete), color = extra.danger) } },
            dismissButton = { TextButton(onClick = { deleting = false }) { Text(stringResource(R.string.cancel)) } },
        )
    }
}

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun SkillsScreen(onBack: () -> Unit) {
    val scope = rememberCoroutineScope()
    var mine by remember { mutableStateOf<List<JsonObject>>(emptyList()) }
    var builtin by remember { mutableStateOf<List<JsonObject>>(emptyList()) }
    var reload by remember { mutableIntStateOf(0) }
    var adding by remember { mutableStateOf(false) }
    LaunchedEffect(reload) {
        runCatching {
            val data = Api.get("/api/skills")
            mine = data.list("skills")
            builtin = data.list("builtin")
        }
    }
    Page(stringResource(R.string.menu_skills), onBack, floating = { AddButton(stringResource(R.string.new_skill)) { adding = true } }) { padding ->
        Centered(Modifier.padding(padding).verticalScroll(rememberScrollState())) {
            Text(stringResource(R.string.skills_text), style = MaterialTheme.typography.bodyMedium, color = extra.subtle, modifier = Modifier.padding(20.dp))
            if (mine.isNotEmpty()) {
                SectionTitle(stringResource(R.string.yours))
                Group {
                    mine.forEachIndexed { index, skill ->
                        if (index > 0) GroupDivider()
                        val look = lookFor(skill.str("name"), skill.str("description"))
                        ToggleRow(look.icon, skill.str("name"), skill.str("description"), skill.bool("enabled"), hue = look.hue) { on ->
                            scope.launch { if (attempt { Api.patch("/api/skills/" + skill.str("id"), jsonOf("enabled" to on)) }) reload++ }
                        }
                    }
                }
            }
            if (builtin.isNotEmpty()) {
                SectionTitle(stringResource(R.string.builtin))
                Group {
                    builtin.forEachIndexed { index, skill ->
                        if (index > 0) GroupDivider()
                        val look = lookFor(skill.str("name"), skill.str("title"), skill.str("description"))
                        ListRow(look.icon, skill.str("title").ifBlank { skill.str("name") }, skill.str("description"), hue = look.hue)
                    }
                }
            }
            Spacer(Modifier.height(96.dp))
        }
    }
    if (adding) {
        var name by remember { mutableStateOf("") }
        var description by remember { mutableStateOf("") }
        var body by remember { mutableStateOf("") }
        ModalBottomSheet(onDismissRequest = { adding = false }, containerColor = MaterialTheme.colorScheme.surfaceContainerLow) {
            Column(Modifier.padding(horizontal = 20.dp).padding(bottom = 24.dp).navigationBarsPadding().verticalScroll(rememberScrollState()), verticalArrangement = Arrangement.spacedBy(12.dp)) {
                Text(stringResource(R.string.new_skill), style = MaterialTheme.typography.titleMedium)
                Field(name, { name = it.lowercase().replace(' ', '-').filter { char -> char.isLetterOrDigit() || char == '-' } }, stringResource(R.string.skill_name))
                Field(description, { description = it }, stringResource(R.string.skill_description))
                Field(body, { body = it }, stringResource(R.string.skill_body), singleLine = false, minLines = 5)
                PrimaryButton(stringResource(R.string.save), Modifier.fillMaxWidth(), enabled = name.isNotBlank() && description.isNotBlank() && body.isNotBlank(), icon = Icons.Rounded.Check) {
                    scope.launch {
                        if (attempt { Api.post("/api/skills", jsonOf("name" to name, "description" to description.trim(), "body" to body.trim())) }) {
                            adding = false
                            reload++
                        }
                    }
                }
            }
        }
    }
}

@OptIn(ExperimentalLayoutApi::class)
@Composable
fun PluginsScreen(onBack: () -> Unit) {
    val scope = rememberCoroutineScope()
    var items by remember { mutableStateOf<List<JsonObject>>(emptyList()) }
    var category by remember { mutableStateOf("") }
    var reload by remember { mutableIntStateOf(0) }
    LaunchedEffect(reload) { runCatching { items = Api.get("/api/plugins").list("plugins") } }
    val categories = items.map { it.str("category") }.filter { it.isNotBlank() }.distinct()
    Page(stringResource(R.string.menu_plugins), onBack) { padding ->
        Centered(Modifier.padding(padding).verticalScroll(rememberScrollState())) {
            Text(stringResource(R.string.plugins_text), style = MaterialTheme.typography.bodyMedium, color = extra.subtle, modifier = Modifier.padding(20.dp))
            if (categories.size > 1) {
                FlowRow(Modifier.padding(horizontal = 16.dp), horizontalArrangement = Arrangement.spacedBy(8.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                    Pill(stringResource(R.string.all), selected = category.isEmpty()) { category = "" }
                    categories.forEach { name -> Pill(name.replaceFirstChar { it.uppercase() }, selected = category == name) { category = name } }
                }
                Spacer(Modifier.height(12.dp))
            }
            Group {
                items.filter { category.isEmpty() || it.str("category") == category }.forEachIndexed { index, item ->
                    if (index > 0) GroupDivider()
                    val installed = item.bool("installed")
                    val look = lookFor(item.str("name"), item.str("category"), item.str("summary"), fallback = PluginFallback)
                    ListRow(
                        look.icon,
                        item.str("name"),
                        item.str("summary"),
                        hue = look.hue,
                        trailing = {
                            if (installed) {
                                Row(verticalAlignment = Alignment.CenterVertically) {
                                    androidx.compose.material3.Switch(
                                        checked = item.bool("enabled"),
                                        onCheckedChange = { on -> scope.launch { if (attempt { Api.patch("/api/plugins/" + item.str("id"), jsonOf("enabled" to on)) }) reload++ } },
                                    )
                                    IconButton(onClick = { scope.launch { if (attempt { Api.delete("/api/plugins/" + item.str("id")) }) reload++ } }) {
                                        Icon(Icons.Rounded.Delete, stringResource(R.string.remove), tint = extra.subtle)
                                    }
                                }
                            } else {
                                Pill(stringResource(R.string.install)) { scope.launch { if (attempt { Api.post("/api/plugins/" + item.str("id") + "/install") }) reload++ } }
                            }
                        },
                    )
                }
            }
            Spacer(Modifier.height(32.dp))
        }
    }
}

@OptIn(ExperimentalMaterial3Api::class, ExperimentalLayoutApi::class)
@Composable
fun AutomationsScreen(onBack: () -> Unit) {
    val scope = rememberCoroutineScope()
    var rows by remember { mutableStateOf<List<JsonObject>?>(null) }
    var reload by remember { mutableIntStateOf(0) }
    var adding by remember { mutableStateOf(false) }
    val started = stringResource(R.string.started)
    LaunchedEffect(reload) { runCatching { rows = Api.get("/api/schedules").list("schedules") } }
    Page(stringResource(R.string.menu_automations), onBack, floating = { AddButton(stringResource(R.string.new_automation)) { adding = true } }) { padding ->
        Centered(Modifier.padding(padding).verticalScroll(rememberScrollState())) {
            Text(stringResource(R.string.automations_text), style = MaterialTheme.typography.bodyMedium, color = extra.subtle, modifier = Modifier.padding(20.dp))
            val list = rows
            if (list != null && list.isEmpty()) Empty(Icons.Rounded.Schedule, stringResource(R.string.no_automations))
            list?.forEach { row ->
                Column(
                    Modifier.padding(horizontal = 16.dp, vertical = 6.dp).fillMaxWidth().clip(MaterialTheme.shapes.large).background(MaterialTheme.colorScheme.surfaceContainerLow).padding(16.dp),
                    verticalArrangement = Arrangement.spacedBy(8.dp),
                ) {
                    Row(verticalAlignment = Alignment.CenterVertically) {
                        val look = lookFor(row.str("name"), row.str("prompt"), fallback = Icons.Rounded.Schedule)
                        com.forkwiseai.app.ui.components.IconTile(look.icon, look.hue)
                        androidx.compose.foundation.layout.Spacer(Modifier.size(12.dp))
                        Text(row.str("name").ifBlank { row.str("prompt").take(40) }, style = MaterialTheme.typography.titleSmall, modifier = Modifier.weight(1f), maxLines = 1, overflow = TextOverflow.Ellipsis)
                        Badge(stringResource(if (row.bool("enabled")) R.string.active else R.string.paused), if (row.bool("enabled")) extra.success else extra.subtle)
                    }
                    Text(row.str("prompt"), style = MaterialTheme.typography.bodyMedium, color = extra.subtle, maxLines = 3, overflow = TextOverflow.Ellipsis)
                    Text(
                        listOf(row.str("every_text"), whenText(row.double("next_run")).takeIf { it.isNotBlank() }?.let { stringResourceSafe(R.string.next_run, it) }).filterNotNull().filter { it.isNotBlank() }.joinToString(" · "),
                        style = MaterialTheme.typography.bodySmall,
                        color = extra.subtle,
                    )
                    FlowRow(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                        Pill(stringResource(R.string.run_now), Icons.Rounded.PlayArrow) { scope.launch { if (attempt { Api.post("/api/schedules/" + row.str("id") + "/run") }) com.forkwiseai.app.ui.Toasts.show(started); Account.loadChats() } }
                        Pill(stringResource(if (row.bool("enabled")) R.string.pause else R.string.resume)) {
                            scope.launch { if (attempt { Api.patch("/api/schedules/" + row.str("id"), jsonOf("enabled" to !row.bool("enabled"))) }) reload++ }
                        }
                        Pill(stringResource(R.string.delete), Icons.Rounded.Delete) { scope.launch { if (attempt { Api.delete("/api/schedules/" + row.str("id")) }) reload++ } }
                    }
                }
            }
            Spacer(Modifier.height(96.dp))
        }
    }
    if (adding) {
        var prompt by remember { mutableStateOf("") }
        var every by remember { mutableStateOf("daily") }
        var time by remember { mutableStateOf("09:00") }
        ModalBottomSheet(onDismissRequest = { adding = false }, containerColor = MaterialTheme.colorScheme.surfaceContainerLow) {
            Column(Modifier.padding(horizontal = 20.dp).padding(bottom = 24.dp).navigationBarsPadding().verticalScroll(rememberScrollState()), verticalArrangement = Arrangement.spacedBy(12.dp)) {
                Text(stringResource(R.string.new_automation), style = MaterialTheme.typography.titleMedium)
                Field(prompt, { prompt = it }, stringResource(R.string.automation_prompt), singleLine = false, minLines = 3)
                Text(stringResource(R.string.automation_every), style = MaterialTheme.typography.labelLarge, color = extra.subtle)
                FlowRow(horizontalArrangement = Arrangement.spacedBy(8.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                    Pill(stringResource(R.string.every_hours, 6), selected = every == "hours") { every = "hours" }
                    Pill(stringResource(R.string.every_day), selected = every == "daily") { every = "daily" }
                    Pill(stringResource(R.string.every_week), selected = every == "weekly") { every = "weekly" }
                }
                if (every != "hours") Field(time, { time = it.filter { char -> char.isDigit() || char == ':' }.take(5) }, stringResource(R.string.at_time))
                PrimaryButton(stringResource(R.string.save), Modifier.fillMaxWidth(), enabled = prompt.isNotBlank(), icon = Icons.Rounded.Check) {
                    val offset = java.util.TimeZone.getDefault().getOffset(System.currentTimeMillis()) / 60000
                    scope.launch {
                        val body = jsonOf(
                            "name" to prompt.trim().take(60),
                            "prompt" to prompt.trim(),
                            "kind" to "chat",
                            "model" to Account.defaultModel(),
                            "every" to if (every == "hours") "interval" else every,
                            "interval_hours" to if (every == "hours") 6 else 0,
                            "at_time" to time,
                            "tz_offset" to offset,
                        )
                        if (attempt { Api.post("/api/schedules", body) }) {
                            adding = false
                            reload++
                        }
                    }
                }
            }
        }
    }
}

@Composable
private fun stringResourceSafe(id: Int, value: String): String = stringResource(id, value)

@OptIn(ExperimentalLayoutApi::class)
@Composable
fun CreationsScreen(onBack: () -> Unit) {
    val context = LocalContext.current
    var items by remember { mutableStateOf<List<JsonObject>?>(null) }
    var kind by remember { mutableStateOf("") }
    LaunchedEffect(kind) { runCatching { items = Api.get("/api/creations" + if (kind.isNotEmpty()) "?kind=$kind" else "").list("items") } }
    Page(stringResource(R.string.menu_creations), onBack) { padding ->
        Column(Modifier.padding(padding).fillMaxSize()) {
            FlowRow(Modifier.padding(horizontal = 16.dp, vertical = 8.dp), horizontalArrangement = Arrangement.spacedBy(8.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                Pill(stringResource(R.string.all), selected = kind.isEmpty()) { kind = "" }
                Pill(stringResource(R.string.kind_images), Icons.Rounded.Image, selected = kind == "image") { kind = "image" }
                Pill(stringResource(R.string.kind_videos), Icons.Rounded.Movie, selected = kind == "video") { kind = "video" }
                Pill(stringResource(R.string.kind_sites), Icons.Rounded.Language, selected = kind == "site") { kind = "site" }
                Pill(stringResource(R.string.kind_documents), Icons.Rounded.Description, selected = kind == "document") { kind = "document" }
            }
            val list = items
            if (list != null && list.isEmpty()) Empty(Icons.Rounded.PhotoLibrary, stringResource(R.string.no_creations))
            if (!list.isNullOrEmpty()) {
                LazyVerticalGrid(GridCells.Adaptive(150.dp), contentPadding = PaddingValues(12.dp), horizontalArrangement = Arrangement.spacedBy(10.dp), verticalArrangement = Arrangement.spacedBy(10.dp)) {
                    items(list, key = { it.str("wid") + it.str("path") }) { item ->
                        val url = Api.rawUrl(item.str("wid"), item.str("path"))
                        Column(
                            Modifier.clip(RoundedCornerShape(16.dp)).background(MaterialTheme.colorScheme.surfaceContainerLow).clickable {
                                runCatching { CustomTabsIntent.Builder().build().launchUrl(context, Uri.parse(url)) }
                            },
                        ) {
                            Box(Modifier.fillMaxWidth().aspectRatio(1f).background(MaterialTheme.colorScheme.surfaceContainerHigh), contentAlignment = Alignment.Center) {
                                when (item.str("kind")) {
                                    "image" -> AsyncImage(url, item.str("name"), contentScale = ContentScale.Crop, modifier = Modifier.fillMaxSize())
                                    "video" -> Icon(Icons.Rounded.Movie, null, tint = extra.subtle, modifier = Modifier.size(34.dp))
                                    "site" -> Icon(Icons.Rounded.Language, null, tint = extra.subtle, modifier = Modifier.size(34.dp))
                                    else -> Icon(Icons.Rounded.Description, null, tint = extra.subtle, modifier = Modifier.size(34.dp))
                                }
                            }
                            Text(item.str("name"), style = MaterialTheme.typography.labelLarge, maxLines = 1, overflow = TextOverflow.Ellipsis, modifier = Modifier.padding(start = 10.dp, end = 10.dp, top = 8.dp))
                            Text(item.str("chat_title"), style = MaterialTheme.typography.bodySmall, color = extra.subtle, maxLines = 1, overflow = TextOverflow.Ellipsis, modifier = Modifier.padding(start = 10.dp, end = 10.dp, bottom = 10.dp))
                        }
                    }
                }
            }
        }
    }
}
