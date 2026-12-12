package com.forkwiseai.app.ui.home

import androidx.compose.foundation.ExperimentalFoundationApi
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.combinedClickable
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.statusBarsPadding
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.BasicTextField
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.rounded.AutoAwesome
import androidx.compose.material.icons.rounded.Close
import androidx.compose.material.icons.rounded.EditNote
import androidx.compose.material.icons.rounded.Extension
import androidx.compose.material.icons.rounded.Folder
import androidx.compose.material.icons.rounded.PhotoLibrary
import androidx.compose.material.icons.rounded.PushPin
import androidx.compose.material.icons.rounded.Schedule
import androidx.compose.material.icons.rounded.Search
import androidx.compose.material.icons.rounded.Settings
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.SolidColor
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.text.style.TextDirection
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import com.forkwiseai.app.R
import com.forkwiseai.app.data.Account
import com.forkwiseai.app.data.ChatSummary
import com.forkwiseai.app.ui.Routes
import com.forkwiseai.app.ui.components.Avatar
import com.forkwiseai.app.ui.components.Breathing
import com.forkwiseai.app.ui.components.Hue
import com.forkwiseai.app.ui.components.IconTile
import com.forkwiseai.app.ui.components.haptic
import com.forkwiseai.app.ui.theme.extra
import java.util.Calendar

private fun bucket(chat: ChatSummary): Int {
    if (chat.pinned) return 0
    val now = Calendar.getInstance()
    val then = Calendar.getInstance().apply { timeInMillis = (chat.updatedAt * 1000).toLong() }
    val startOfToday = (now.clone() as Calendar).apply { set(Calendar.HOUR_OF_DAY, 0); set(Calendar.MINUTE, 0); set(Calendar.SECOND, 0); set(Calendar.MILLISECOND, 0) }
    val day = 24L * 3600 * 1000
    val millis = then.timeInMillis
    return when {
        millis >= startOfToday.timeInMillis -> 1
        millis >= startOfToday.timeInMillis - day -> 2
        millis >= startOfToday.timeInMillis - 7 * day -> 3
        else -> 4
    }
}

@OptIn(ExperimentalFoundationApi::class)
@Composable
fun DrawerContent(current: String, onChat: (String) -> Unit, onNew: () -> Unit, go: (String) -> Unit, onChatMenu: (ChatSummary) -> Unit) {
    val chats by Account.chats.collectAsStateWithLifecycle()
    val loaded by Account.chatsLoaded.collectAsStateWithLifecycle()
    val user by Account.user.collectAsStateWithLifecycle()
    var query by remember { mutableStateOf("") }
    val tap = haptic()
    val shown = chats.filter { query.isBlank() || it.title.contains(query, true) }.sortedWith(compareBy<ChatSummary> { bucket(it) }.thenByDescending { it.updatedAt })
    val titles = listOf(R.string.pinned, R.string.today, R.string.yesterday, R.string.this_week, R.string.older)

    Column(Modifier.fillMaxHeight().statusBarsPadding().navigationBarsPadding()) {
        Row(Modifier.fillMaxWidth().padding(start = 16.dp, end = 8.dp, top = 10.dp, bottom = 6.dp), verticalAlignment = Alignment.CenterVertically) {
            Row(
                Modifier.weight(1f).height(44.dp).clip(RoundedCornerShape(50)).background(MaterialTheme.colorScheme.surfaceContainerHigh).padding(horizontal = 14.dp),
                verticalAlignment = Alignment.CenterVertically,
            ) {
                Icon(Icons.Rounded.Search, null, tint = extra.subtle, modifier = Modifier.size(19.dp))
                Spacer(Modifier.width(10.dp))
                Box(Modifier.weight(1f)) {
                    if (query.isEmpty()) Text(stringResource(R.string.search_chats), color = extra.faint, style = MaterialTheme.typography.bodyMedium)
                    BasicTextField(
                        query, { query = it }, singleLine = true,
                        textStyle = MaterialTheme.typography.bodyMedium.copy(color = MaterialTheme.colorScheme.onSurface, textDirection = TextDirection.Content),
                        cursorBrush = SolidColor(MaterialTheme.colorScheme.onSurface),
                        modifier = Modifier.fillMaxWidth(),
                    )
                }
                if (query.isNotEmpty()) Icon(Icons.Rounded.Close, stringResource(R.string.close), tint = extra.subtle, modifier = Modifier.size(18.dp).clickable { query = "" })
            }
            IconButton(onClick = { tap(); onNew() }) { Icon(Icons.Rounded.EditNote, stringResource(R.string.new_chat)) }
        }
        LazyColumn(Modifier.weight(1f)) {
            if (query.isBlank()) {
                item { NavItem(Icons.Rounded.Folder, Hue.Blue, stringResource(R.string.menu_projects)) { go(Routes.PROJECTS) } }
                item { NavItem(Icons.Rounded.Schedule, Hue.Orange, stringResource(R.string.menu_automations)) { go(Routes.AUTOMATIONS) } }
                item { NavItem(Icons.Rounded.AutoAwesome, Hue.Amber, stringResource(R.string.menu_skills)) { go(Routes.SKILLS) } }
                item { NavItem(Icons.Rounded.Extension, Hue.Teal, stringResource(R.string.menu_plugins)) { go(Routes.PLUGINS) } }
                item { NavItem(Icons.Rounded.PhotoLibrary, Hue.Pink, stringResource(R.string.menu_creations)) { go(Routes.CREATIONS) } }
                item { Spacer(Modifier.height(8.dp)) }
            }
            if (loaded && shown.isEmpty()) {
                item {
                    Text(
                        if (query.isBlank()) stringResource(R.string.no_chats) else stringResource(R.string.no_matches, query),
                        style = MaterialTheme.typography.bodyMedium, color = extra.subtle, modifier = Modifier.padding(20.dp),
                    )
                }
            }
            var lastBucket = -1
            shown.forEach { chat ->
                val group = bucket(chat)
                if (group != lastBucket) {
                    lastBucket = group
                    item(key = "h$group") {
                        Text(stringResource(titles[group]), style = MaterialTheme.typography.labelMedium, color = extra.subtle, modifier = Modifier.padding(start = 28.dp, top = 16.dp, bottom = 6.dp))
                    }
                }
                item(key = chat.id) {
                    val selected = chat.id == current
                    Row(
                        Modifier
                            .fillMaxWidth()
                            .padding(horizontal = 12.dp)
                            .clip(RoundedCornerShape(14.dp))
                            .background(if (selected) MaterialTheme.colorScheme.surfaceContainerHigh else MaterialTheme.colorScheme.surfaceContainerLow.copy(alpha = 0f))
                            .combinedClickable(onClick = { tap(); onChat(chat.id) }, onLongClick = { tap(); onChatMenu(chat) })
                            .padding(horizontal = 16.dp, vertical = 11.dp),
                        verticalAlignment = Alignment.CenterVertically,
                    ) {
                        if (chat.pinned) {
                            Icon(Icons.Rounded.PushPin, null, tint = extra.faint, modifier = Modifier.size(14.dp))
                            Spacer(Modifier.width(8.dp))
                        }
                        Text(
                            chat.title.ifBlank { stringResource(R.string.new_chat) },
                            style = MaterialTheme.typography.bodyLarge.copy(textDirection = TextDirection.Content),
                            maxLines = 1, overflow = TextOverflow.Ellipsis, modifier = Modifier.weight(1f),
                        )
                        when {
                            chat.waiting -> Box(Modifier.padding(start = 8.dp).size(8.dp).clip(CircleShape).background(extra.warning))
                            chat.running -> Breathing(Modifier.padding(start = 8.dp), color = extra.subtle)
                        }
                    }
                }
            }
            item { Spacer(Modifier.height(12.dp)) }
        }
        Row(
            Modifier.fillMaxWidth().clickable { go(Routes.SETTINGS) }.padding(horizontal = 20.dp, vertical = 14.dp),
            verticalAlignment = Alignment.CenterVertically,
        ) {
            Avatar(user?.name.orEmpty(), user?.avatar.orEmpty(), 34.dp)
            Spacer(Modifier.width(12.dp))
            Column(Modifier.weight(1f)) {
                Text(user?.name.orEmpty(), style = MaterialTheme.typography.bodyLarge, maxLines = 1, overflow = TextOverflow.Ellipsis)
                Text(user?.email.orEmpty(), style = MaterialTheme.typography.bodySmall, color = extra.subtle, maxLines = 1, overflow = TextOverflow.Ellipsis)
            }
            Icon(Icons.Rounded.Settings, stringResource(R.string.menu_settings), tint = extra.subtle)
        }
    }
}

@Composable
private fun NavItem(icon: ImageVector, hue: Hue, label: String, onClick: () -> Unit) {
    Row(
        Modifier.fillMaxWidth().padding(horizontal = 12.dp).clip(RoundedCornerShape(14.dp)).clickable(onClick = onClick).padding(horizontal = 14.dp, vertical = 8.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        IconTile(icon, hue, 30.dp)
        Spacer(Modifier.width(14.dp))
        Text(label, style = MaterialTheme.typography.bodyLarge)
    }
}
