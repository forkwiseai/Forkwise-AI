package com.forkwiseai.app.ui.settings

import android.content.Intent
import android.net.Uri
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.selection.SelectionContainer
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.rounded.Add
import androidx.compose.material.icons.rounded.Link
import androidx.compose.material.icons.rounded.Check
import androidx.compose.material.icons.rounded.Cloud
import androidx.compose.material.icons.rounded.Code
import androidx.compose.material.icons.rounded.Delete
import androidx.compose.material.icons.rounded.DeleteForever
import androidx.compose.material.icons.rounded.Devices
import androidx.compose.material.icons.rounded.Key
import androidx.compose.material.icons.rounded.Lock
import androidx.compose.material.icons.automirrored.rounded.Logout
import androidx.compose.material.icons.rounded.Password
import androidx.compose.material.icons.rounded.PhonelinkLock
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.ExtendedFloatingActionButton
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.LinearProgressIndicator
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
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.unit.dp
import com.forkwiseai.app.R
import com.forkwiseai.app.data.Account
import com.forkwiseai.app.data.Api
import com.forkwiseai.app.data.ApiException
import com.forkwiseai.app.data.arr
import com.forkwiseai.app.data.bool
import com.forkwiseai.app.data.child
import com.forkwiseai.app.data.double
import com.forkwiseai.app.data.jsonOf
import com.forkwiseai.app.data.list
import com.forkwiseai.app.data.str
import com.forkwiseai.app.ui.Toasts
import com.forkwiseai.app.ui.auth.Field
import com.forkwiseai.app.ui.components.Centered
import com.forkwiseai.app.ui.components.Empty
import com.forkwiseai.app.ui.components.Group
import com.forkwiseai.app.ui.components.GroupDivider
import com.forkwiseai.app.ui.components.Hue
import com.forkwiseai.app.ui.components.ListRow
import com.forkwiseai.app.ui.components.Page
import com.forkwiseai.app.ui.components.PrimaryButton
import com.forkwiseai.app.ui.components.SectionTitle
import com.forkwiseai.app.ui.components.ToggleRow
import com.forkwiseai.app.ui.theme.extra
import kotlinx.coroutines.launch
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import java.text.DateFormat
import java.util.Date

fun whenText(seconds: Double): String = if (seconds <= 0) "" else DateFormat.getDateTimeInstance(DateFormat.MEDIUM, DateFormat.SHORT).format(Date((seconds * 1000).toLong()))

/** Runs a request and shows its error, if any, as a toast. */
suspend fun attempt(block: suspend () -> Unit): Boolean = try {
    block()
    true
} catch (problem: ApiException) {
    Toasts.show(problem.message ?: "")
    false
}

@Composable
fun SecurityScreen(onBack: () -> Unit) {
    val scope = rememberCoroutineScope()
    val context = LocalContext.current
    var sessions by remember { mutableStateOf<List<JsonObject>>(emptyList()) }
    var twoStep by remember { mutableStateOf(false) }
    var reload by remember { mutableIntStateOf(0) }
    var password by remember { mutableStateOf(false) }
    var setup by remember { mutableStateOf<JsonObject?>(null) }
    var disabling by remember { mutableStateOf(false) }
    var deleting by remember { mutableStateOf(false) }
    var backup by remember { mutableStateOf<List<String>>(emptyList()) }
    val done = stringResource(R.string.saved)
    LaunchedEffect(reload) {
        runCatching { sessions = Api.get("/api/auth/sessions").list("sessions") }
        runCatching { twoStep = Api.get("/api/auth/2fa").bool("enabled") }
    }
    Page(stringResource(R.string.security), onBack) { padding ->
        Centered(Modifier.padding(padding).verticalScroll(rememberScrollState()).navigationBarsPadding()) {
            Group {
                ListRow(Icons.Rounded.Password, stringResource(R.string.change_password), onClick = { password = true }, hue = Hue.Amber)
                GroupDivider()
                ToggleRow(Icons.Rounded.PhonelinkLock, stringResource(R.string.two_step_title), stringResource(R.string.two_step_hint), twoStep, hue = Hue.Green) { on ->
                    if (on) scope.launch { attempt { setup = Api.post("/api/auth/2fa/setup") } } else disabling = true
                }
            }
            SectionTitle(stringResource(R.string.sessions))
            Group {
                sessions.forEachIndexed { index, session ->
                    if (index > 0) GroupDivider()
                    ListRow(
                        Icons.Rounded.Devices,
                        session.str("device").ifBlank { "—" },
                        listOf(session.str("ip"), whenText(session.double("last_seen"))).filter { it.isNotBlank() }.joinToString(" · "),
                        value = if (session.bool("current")) stringResource(R.string.this_device) else null,
                        hue = Hue.Blue,
                        trailing = if (session.bool("current")) null else {
                            {
                                IconButton(onClick = { scope.launch { if (attempt { Api.delete("/api/auth/sessions/" + session.str("id")) }) reload++ } }) {
                                    Icon(Icons.AutoMirrored.Rounded.Logout, stringResource(R.string.sign_out), tint = extra.subtle)
                                }
                            }
                        },
                    )
                }
            }
            Spacer(Modifier.height(16.dp))
            Group {
                ListRow(Icons.AutoMirrored.Rounded.Logout, stringResource(R.string.sign_out_others), onClick = { scope.launch { if (attempt { Api.post("/api/auth/sign-out-others") }) { Toasts.show(done); reload++ } } }, hue = Hue.Red)
            }
            Spacer(Modifier.height(16.dp))
            Group {
                ListRow(Icons.Rounded.DeleteForever, stringResource(R.string.delete_account), tint = extra.danger, onClick = { deleting = true }, hue = Hue.Red)
            }
            Spacer(Modifier.height(32.dp))
        }
    }

    if (password) {
        var current by remember { mutableStateOf("") }
        var next by remember { mutableStateOf("") }
        AlertDialog(
            onDismissRequest = { password = false },
            title = { Text(stringResource(R.string.change_password)) },
            text = {
                Column(verticalArrangement = Arrangement.spacedBy(12.dp)) {
                    Field(current, { current = it }, stringResource(R.string.current_password), secret = true)
                    Field(next, { next = it }, stringResource(R.string.new_password), secret = true, last = true, supporting = stringResource(R.string.password_hint))
                }
            },
            confirmButton = {
                TextButton(enabled = next.length >= 8, onClick = {
                    scope.launch { if (attempt { Api.post("/api/auth/password", jsonOf("current" to current, "password" to next)) }) { password = false; Toasts.show(done) } }
                }) { Text(stringResource(R.string.save)) }
            },
            dismissButton = { TextButton(onClick = { password = false }) { Text(stringResource(R.string.cancel)) } },
        )
    }
    setup?.let { data ->
        var code by remember { mutableStateOf("") }
        AlertDialog(
            onDismissRequest = { setup = null },
            title = { Text(stringResource(R.string.two_step_title)) },
            text = {
                Column(verticalArrangement = Arrangement.spacedBy(12.dp)) {
                    Text(stringResource(R.string.two_step_setup), style = MaterialTheme.typography.bodyMedium)
                    TextButton(onClick = { runCatching { context.startActivity(Intent(Intent.ACTION_VIEW, Uri.parse(data.str("uri")))) }.onFailure { Toasts.show(context.getString(R.string.no_authenticator)) } }) {
                        Text(stringResource(R.string.open_authenticator))
                    }
                    SelectionContainer {
                        Text(data.str("secret").chunked(4).joinToString(" "), fontFamily = FontFamily.Monospace, modifier = Modifier.clip(RoundedCornerShape(10.dp)).background(extra.codeBackground).padding(12.dp))
                    }
                    Field(code, { code = it.filter(Char::isDigit).take(6) }, stringResource(R.string.code), keyboard = KeyboardType.NumberPassword, last = true)
                }
            },
            confirmButton = {
                TextButton(enabled = code.length == 6, onClick = {
                    scope.launch {
                        attempt {
                            val reply = Api.post("/api/auth/2fa/enable", jsonOf("code" to code))
                            backup = reply["backup_codes"].arr().map { (it as JsonPrimitive).content }
                            setup = null
                            reload++
                        }
                    }
                }) { Text(stringResource(R.string.turn_on)) }
            },
            dismissButton = { TextButton(onClick = { setup = null }) { Text(stringResource(R.string.cancel)) } },
        )
    }
    if (backup.isNotEmpty()) {
        AlertDialog(
            onDismissRequest = { backup = emptyList() },
            title = { Text(stringResource(R.string.backup_codes)) },
            text = {
                Column(verticalArrangement = Arrangement.spacedBy(10.dp)) {
                    Text(stringResource(R.string.backup_codes_text), style = MaterialTheme.typography.bodyMedium)
                    SelectionContainer { Text(backup.joinToString("\n"), fontFamily = FontFamily.Monospace) }
                }
            },
            confirmButton = { TextButton(onClick = { backup = emptyList() }) { Text(stringResource(R.string.done)) } },
        )
    }
    if (disabling) {
        var code by remember { mutableStateOf("") }
        var secret by remember { mutableStateOf("") }
        AlertDialog(
            onDismissRequest = { disabling = false },
            title = { Text(stringResource(R.string.turn_off_two_step)) },
            text = {
                Column(verticalArrangement = Arrangement.spacedBy(12.dp)) {
                    Field(secret, { secret = it }, stringResource(R.string.password), secret = true)
                    Field(code, { code = it.take(24) }, stringResource(R.string.code), keyboard = KeyboardType.Ascii, last = true)
                }
            },
            confirmButton = {
                TextButton(enabled = code.isNotBlank(), onClick = {
                    scope.launch { if (attempt { Api.post("/api/auth/2fa/disable", jsonOf("code" to code, "password" to secret)) }) { disabling = false; reload++ } }
                }) { Text(stringResource(R.string.turn_off), color = extra.danger) }
            },
            dismissButton = { TextButton(onClick = { disabling = false }) { Text(stringResource(R.string.cancel)) } },
        )
    }
    if (deleting) {
        var secret by remember { mutableStateOf("") }
        var code by remember { mutableStateOf("") }
        var confirm by remember { mutableStateOf("") }
        var sent by remember { mutableStateOf(false) }
        AlertDialog(
            onDismissRequest = { deleting = false },
            title = { Text(stringResource(R.string.delete_account)) },
            text = {
                Column(Modifier.verticalScroll(rememberScrollState()), verticalArrangement = Arrangement.spacedBy(12.dp)) {
                    Text(stringResource(R.string.delete_account_text), style = MaterialTheme.typography.bodyMedium)
                    Field(secret, { secret = it }, stringResource(R.string.password), secret = true)
                    run {
                        TextButton(onClick = { scope.launch { if (attempt { Api.post("/api/auth/code", jsonOf("purpose" to "delete")) }) sent = true } }) {
                            Text(stringResource(if (sent) R.string.code_sent else R.string.send_code))
                        }
                        Field(code, { code = it.filter(Char::isDigit).take(6) }, stringResource(R.string.code), keyboard = KeyboardType.NumberPassword)
                    }
                    Field(confirm, { confirm = it }, stringResource(R.string.type_delete), last = true)
                }
            },
            confirmButton = {
                TextButton(enabled = confirm.trim().equals("DELETE", true), onClick = {
                    scope.launch {
                        if (attempt { Api.post("/api/auth/delete", jsonOf("password" to secret, "code" to code, "confirm" to "DELETE")) }) {
                            deleting = false
                            Account.signOut()
                        }
                    }
                }) { Text(stringResource(R.string.delete), color = extra.danger) }
            },
            dismissButton = { TextButton(onClick = { deleting = false }) { Text(stringResource(R.string.cancel)) } },
        )
    }
}

@Composable
fun UsageScreen(onBack: () -> Unit) {
    var data by remember { mutableStateOf<JsonObject?>(null) }
    LaunchedEffect(Unit) { runCatching { data = Api.get("/api/usage") } }
    Page(stringResource(R.string.plan_and_usage), onBack) { padding ->
        Centered(Modifier.padding(padding).verticalScroll(rememberScrollState()).padding(vertical = 8.dp)) {
            val limits = data?.child("limits") ?: JsonObject(emptyMap())
            val plan = limits.str("plan").replaceFirstChar { it.uppercase() }
            if (plan.isNotBlank()) {
                Text(stringResource(R.string.plan_name, plan), style = MaterialTheme.typography.headlineSmall, modifier = Modifier.padding(horizontal = 20.dp, vertical = 12.dp))
            }
            if (limits.bool("unlimited")) {
                Text(stringResource(R.string.unlimited), style = MaterialTheme.typography.bodyLarge, color = extra.subtle, modifier = Modifier.padding(horizontal = 20.dp))
            } else {
                listOf("day" to R.string.usage_today, "week" to R.string.usage_week).forEach { (key, label) ->
                    val item = limits.child(key)
                    if (item.isNotEmpty()) {
                        SectionTitle(stringResource(label))
                        Group {
                            Column(Modifier.padding(20.dp), verticalArrangement = Arrangement.spacedBy(10.dp)) {
                                val used = item.double("used_pct").toFloat()
                                Row {
                                    Text(stringResource(R.string.used_percent, used.toInt()), style = MaterialTheme.typography.titleMedium, modifier = Modifier.weight(1f))
                                }
                                LinearProgressIndicator(
                                    progress = { (used / 100f).coerceIn(0f, 1f) },
                                    modifier = Modifier.fillMaxWidth().height(8.dp).clip(RoundedCornerShape(4.dp)),
                                    color = if (used >= 90) extra.danger else MaterialTheme.colorScheme.onSurface,
                                    trackColor = MaterialTheme.colorScheme.surfaceContainerHighest,
                                    drawStopIndicator = {},
                                )
                                val resets = whenText(item.double("resets_at"))
                                if (resets.isNotBlank()) Text(stringResource(R.string.resets_at, resets), style = MaterialTheme.typography.bodySmall, color = extra.subtle)
                            }
                        }
                    }
                }
            }
        }
    }
}

@OptIn(ExperimentalMaterial3Api::class, androidx.compose.foundation.layout.ExperimentalLayoutApi::class)
@Composable
fun KeysScreen(onBack: () -> Unit) {
    val scope = rememberCoroutineScope()
    var rows by remember { mutableStateOf<List<JsonObject>?>(null) }
    var presets by remember { mutableStateOf<List<JsonObject>>(emptyList()) }
    var reload by remember { mutableIntStateOf(0) }
    var adding by remember { mutableStateOf(false) }
    LaunchedEffect(reload) {
        runCatching { rows = Api.get("/api/providers").list("providers") }
        if (presets.isEmpty()) runCatching { presets = Api.get("/api/providers/presets").list("presets") }
    }
    Page(stringResource(R.string.own_keys), onBack, floating = {
        ExtendedFloatingActionButton(onClick = { adding = true }, icon = { Icon(Icons.Rounded.Add, null) }, text = { Text(stringResource(R.string.add_key)) }, containerColor = MaterialTheme.colorScheme.primary, contentColor = MaterialTheme.colorScheme.onPrimary)
    }) { padding ->
        Centered(Modifier.padding(padding).verticalScroll(rememberScrollState())) {
            Text(stringResource(R.string.own_keys_text), style = MaterialTheme.typography.bodyMedium, color = extra.subtle, modifier = Modifier.padding(20.dp))
            val list = rows
            if (list != null && list.isEmpty()) Empty(Icons.Rounded.Key, stringResource(R.string.no_keys))
            if (!list.isNullOrEmpty()) Group {
                list.forEachIndexed { index, row ->
                    if (index > 0) GroupDivider()
                    ToggleRow(Icons.Rounded.Key, row.str("name"), row["models"].arr().joinToString(", ") { (it as JsonPrimitive).content } + " · " + row.str("key_hint"), row.bool("enabled"), hue = Hue.Amber) { on ->
                        scope.launch { if (attempt { Api.patch("/api/providers/" + row.str("id"), jsonOf("enabled" to on)) }) { reload++; Account.refreshModels() } }
                    }
                    ListRow(null, stringResource(R.string.remove), tint = extra.danger, onClick = {
                        scope.launch { if (attempt { Api.delete("/api/providers/" + row.str("id")) }) { reload++; Account.refreshModels() } }
                    })
                }
            }
            Spacer(Modifier.height(96.dp))
        }
    }
    if (adding) {
        var preset by remember { mutableStateOf(presets.firstOrNull { it.str("id") == "openrouter" } ?: presets.firstOrNull() ?: JsonObject(emptyMap())) }
        var key by remember { mutableStateOf("") }
        var models by remember(preset) { mutableStateOf(preset.str("models")) }
        var url by remember(preset) { mutableStateOf(preset.str("url")) }
        var busy by remember { mutableStateOf(false) }
        ModalBottomSheet(onDismissRequest = { adding = false }, containerColor = MaterialTheme.colorScheme.surfaceContainerLow) {
            Column(Modifier.padding(horizontal = 20.dp).padding(bottom = 24.dp).navigationBarsPadding().verticalScroll(rememberScrollState()), verticalArrangement = Arrangement.spacedBy(12.dp)) {
                Text(stringResource(R.string.add_key), style = MaterialTheme.typography.titleMedium)
                Text(stringResource(R.string.provider), style = MaterialTheme.typography.labelLarge, color = extra.subtle)
                androidx.compose.foundation.layout.FlowRow(horizontalArrangement = Arrangement.spacedBy(8.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                    presets.forEach { item ->
                        com.forkwiseai.app.ui.components.Pill(item.str("name"), selected = item.str("id") == preset.str("id")) { preset = item }
                    }
                }
                Field(key, { key = it.trim() }, stringResource(R.string.api_key), secret = true)
                if (preset.str("keys").isNotBlank()) {
                    val context = LocalContext.current
                    TextButton(onClick = { runCatching { context.startActivity(Intent(Intent.ACTION_VIEW, Uri.parse(preset.str("keys")))) } }) { Text(stringResource(R.string.get_key)) }
                }
                Field(models, { models = it }, stringResource(R.string.models_list))
                if (preset.str("id") == "custom") Field(url, { url = it.trim() }, stringResource(R.string.base_url), keyboard = KeyboardType.Uri)
                PrimaryButton(stringResource(R.string.save), Modifier.fillMaxWidth(), enabled = key.isNotBlank() && models.isNotBlank() && url.isNotBlank(), busy = busy, icon = Icons.Rounded.Check) {
                    busy = true
                    scope.launch {
                        val ok = attempt {
                            Api.post("/api/providers", jsonOf("name" to preset.str("name"), "preset" to preset.str("id"), "base_url" to url, "api_key" to key, "models" to models, "vision" to preset.bool("vision")))
                        }
                        busy = false
                        if (ok) {
                            adding = false
                            reload++
                            Account.refreshModels()
                        }
                    }
                }
            }
        }
    }
}

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun SecretsScreen(onBack: () -> Unit) {
    val scope = rememberCoroutineScope()
    var rows by remember { mutableStateOf<List<JsonObject>?>(null) }
    var reload by remember { mutableIntStateOf(0) }
    var adding by remember { mutableStateOf(false) }
    LaunchedEffect(reload) { runCatching { rows = Api.get("/api/secrets").list("secrets") } }
    Page(stringResource(R.string.secrets), onBack, floating = {
        ExtendedFloatingActionButton(onClick = { adding = true }, icon = { Icon(Icons.Rounded.Add, null) }, text = { Text(stringResource(R.string.add)) }, containerColor = MaterialTheme.colorScheme.primary, contentColor = MaterialTheme.colorScheme.onPrimary)
    }) { padding ->
        Centered(Modifier.padding(padding).verticalScroll(rememberScrollState())) {
            val list = rows
            if (list != null && list.isEmpty()) Empty(Icons.Rounded.Lock, stringResource(R.string.no_secrets))
            if (!list.isNullOrEmpty()) {
                Text(stringResource(R.string.secrets_text), style = MaterialTheme.typography.bodyMedium, color = extra.subtle, modifier = Modifier.padding(20.dp))
                Group {
                    list.forEachIndexed { index, row ->
                        if (index > 0) GroupDivider()
                        ListRow(Icons.Rounded.Lock, row.str("name"), stringResource(R.string.secret_hidden), trailing = {
                            IconButton(onClick = { scope.launch { if (attempt { Api.delete("/api/secrets/" + row.str("id")) }) reload++ } }) {
                                Icon(Icons.Rounded.Delete, stringResource(R.string.delete), tint = extra.subtle)
                            }
                        }, hue = Hue.Slate)
                    }
                }
            }
            Spacer(Modifier.height(96.dp))
        }
    }
    if (adding) {
        var name by remember { mutableStateOf("") }
        var value by remember { mutableStateOf("") }
        ModalBottomSheet(onDismissRequest = { adding = false }, containerColor = MaterialTheme.colorScheme.surfaceContainerLow) {
            Column(Modifier.padding(horizontal = 20.dp).padding(bottom = 24.dp).navigationBarsPadding(), verticalArrangement = Arrangement.spacedBy(12.dp)) {
                Text(stringResource(R.string.secrets), style = MaterialTheme.typography.titleMedium)
                Field(name, { name = it.uppercase().replace(Regex("[^A-Z0-9_]"), "_") }, stringResource(R.string.secret_name))
                Field(value, { value = it }, stringResource(R.string.secret_value), secret = true, last = true)
                PrimaryButton(stringResource(R.string.save), Modifier.fillMaxWidth(), enabled = name.isNotBlank() && value.isNotBlank(), icon = Icons.Rounded.Check) {
                    scope.launch { if (attempt { Api.post("/api/secrets", jsonOf("name" to name, "value" to value)) }) { adding = false; reload++ } }
                }
            }
        }
    }
}

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun ConnectionsScreen(onBack: () -> Unit) {
    val scope = rememberCoroutineScope()
    var rows by remember { mutableStateOf<List<JsonObject>>(emptyList()) }
    var reload by remember { mutableIntStateOf(0) }
    var adding by remember { mutableStateOf("") }
    LaunchedEffect(reload) { runCatching { rows = Api.get("/api/connections").list("connections") } }
    Page(stringResource(R.string.connections), onBack) { padding ->
        Centered(Modifier.padding(padding).verticalScroll(rememberScrollState())) {
            Text(stringResource(R.string.connections_text), style = MaterialTheme.typography.bodyMedium, color = extra.subtle, modifier = Modifier.padding(20.dp))
            if (rows.isNotEmpty()) {
                Group {
                    rows.forEachIndexed { index, row ->
                        if (index > 0) GroupDivider()
                        ListRow(
                            if (row.str("provider") == "github") Icons.Rounded.Code else Icons.Rounded.Cloud,
                            row.str("label").ifBlank { row.str("provider").replaceFirstChar { it.uppercase() } },
                            row.str("account"),
                            trailing = {
                                IconButton(onClick = { scope.launch { if (attempt { Api.delete("/api/connections/" + row.str("id")) }) reload++ } }) {
                                    Icon(Icons.Rounded.Delete, stringResource(R.string.remove), tint = extra.subtle)
                                }
                            },
                        )
                    }
                }
                Spacer(Modifier.height(16.dp))
            }
            Group {
                ListRow(Icons.Rounded.Code, stringResource(R.string.connect_github), stringResource(R.string.connect_with_token), onClick = { adding = "github" }, hue = Hue.Violet)
                GroupDivider()
                ListRow(Icons.Rounded.Cloud, stringResource(R.string.connect_cloudflare), stringResource(R.string.connect_with_token), onClick = { adding = "cloudflare" }, hue = Hue.Orange)
            }
        }
    }
    if (adding.isNotBlank()) {
        var token by remember { mutableStateOf("") }
        var busy by remember { mutableStateOf(false) }
        ModalBottomSheet(onDismissRequest = { adding = "" }, containerColor = MaterialTheme.colorScheme.surfaceContainerLow) {
            Column(Modifier.padding(horizontal = 20.dp).padding(bottom = 24.dp).navigationBarsPadding(), verticalArrangement = Arrangement.spacedBy(12.dp)) {
                Text(stringResource(if (adding == "github") R.string.connect_github else R.string.connect_cloudflare), style = MaterialTheme.typography.titleMedium)
                Field(token, { token = it.trim() }, stringResource(R.string.access_token), secret = true, last = true)
                PrimaryButton(stringResource(R.string.connect), Modifier.fillMaxWidth(), enabled = token.isNotBlank(), busy = busy, icon = Icons.Rounded.Link) {
                    busy = true
                    scope.launch {
                        val ok = attempt { Api.post("/api/connections/$adding", jsonOf("token" to token)) }
                        busy = false
                        if (ok) { adding = ""; reload++ }
                    }
                }
            }
        }
    }
}

