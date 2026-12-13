package com.forkwiseai.app.ui.settings

import com.forkwiseai.app.ui.components.Lc
import android.content.Intent
import android.net.Uri
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.PickVisualMediaRequest
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.aspectRatio
import androidx.compose.foundation.border
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.ModalBottomSheet
import androidx.compose.material3.Slider
import androidx.compose.material3.SliderDefaults
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableFloatStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import com.forkwiseai.app.BuildConfig
import com.forkwiseai.app.Languages
import com.forkwiseai.app.R
import com.forkwiseai.app.Store
import com.forkwiseai.app.data.Account
import com.forkwiseai.app.data.Api
import com.forkwiseai.app.data.ApiException
import com.forkwiseai.app.data.Prefs
import com.forkwiseai.app.data.jsonOf
import com.forkwiseai.app.data.str
import com.forkwiseai.app.ui.Routes
import com.forkwiseai.app.ui.Toasts
import com.forkwiseai.app.ui.auth.Field
import com.forkwiseai.app.ui.components.Avatar
import com.forkwiseai.app.ui.components.Centered
import com.forkwiseai.app.ui.components.Group
import com.forkwiseai.app.ui.components.GroupDivider
import com.forkwiseai.app.ui.components.Hue
import com.forkwiseai.app.ui.components.ListRow
import com.forkwiseai.app.ui.components.Page
import com.forkwiseai.app.ui.components.PrimaryButton
import com.forkwiseai.app.ui.components.SectionTitle
import com.forkwiseai.app.ui.components.ToggleRow
import com.forkwiseai.app.ui.components.haptic
import com.forkwiseai.app.ui.theme.extra
import com.forkwiseai.app.voice.ReadAloud
import com.forkwiseai.app.voice.VoiceServer
import kotlinx.coroutines.launch

@Composable
fun SettingsScreen(onBack: () -> Unit, go: (String) -> Unit) {
    val user by Account.user.collectAsStateWithLifecycle()
    val context = LocalContext.current
    val scope = rememberCoroutineScope()
    var signingOut by remember { mutableStateOf(false) }
    var enterSends by remember { mutableStateOf(Prefs.enterSends) }
    var thinking by remember { mutableStateOf(Prefs.showThinking) }
    var haptics by remember { mutableStateOf(Prefs.haptics) }
    val language = Languages.all.firstOrNull { it.tag == Languages.current() && it.tag.isNotEmpty() }?.name ?: stringResource(R.string.system_default)
    Page(stringResource(R.string.settings), onBack) { padding ->
        Centered(Modifier.padding(padding).verticalScroll(rememberScrollState()).navigationBarsPadding()) {
            Row(
                Modifier.fillMaxWidth().clickable { go(Routes.PROFILE) }.padding(horizontal = 20.dp, vertical = 16.dp),
                verticalAlignment = Alignment.CenterVertically,
            ) {
                Avatar(user?.name.orEmpty(), user?.avatar.orEmpty(), 56.dp)
                Spacer(Modifier.width(16.dp))
                Column(Modifier.weight(1f)) {
                    Text(user?.name.orEmpty(), style = MaterialTheme.typography.titleLarge.copy(fontWeight = FontWeight.SemiBold))
                    Text(user?.email.orEmpty(), style = MaterialTheme.typography.bodyMedium, color = extra.subtle)
                }
            }
            SectionTitle(stringResource(R.string.section_account))
            Group {
                ListRow(Lc.Person, stringResource(R.string.profile), onClick = { go(Routes.PROFILE) }, hue = Hue.Blue)
                GroupDivider()
                ListRow(Lc.Shield, stringResource(R.string.security), stringResource(R.string.security_text), onClick = { go(Routes.SECURITY) }, hue = Hue.Green)
                GroupDivider()
                ListRow(Lc.Speed, stringResource(R.string.plan_and_usage), onClick = { go(Routes.USAGE) }, hue = Hue.Orange)
            }
            SectionTitle(stringResource(R.string.section_forkwise))
            Group {
                ListRow(Lc.Psychology, stringResource(R.string.custom_instructions), onClick = { go(Routes.PERSONALIZE) }, hue = Hue.Violet)
                GroupDivider()
                ListRow(Lc.RecordVoiceOver, stringResource(R.string.voice_settings), onClick = { go(Routes.VOICE_SETTINGS) }, hue = Hue.Pink)
                GroupDivider()
                ListRow(Lc.AutoAwesome, stringResource(R.string.menu_skills), onClick = { go(Routes.SKILLS) }, hue = Hue.Amber)
                GroupDivider()
                ListRow(Lc.Extension, stringResource(R.string.menu_plugins), onClick = { go(Routes.PLUGINS) }, hue = Hue.Teal)
                GroupDivider()
                ListRow(Lc.Schedule, stringResource(R.string.menu_automations), onClick = { go(Routes.AUTOMATIONS) }, hue = Hue.Orange)
                GroupDivider()
                ListRow(Lc.Key, stringResource(R.string.own_keys), stringResource(R.string.own_keys_text), onClick = { go(Routes.KEYS) }, hue = Hue.Amber)
                GroupDivider()
                ListRow(Lc.Lock, stringResource(R.string.secrets), stringResource(R.string.secrets_text), onClick = { go(Routes.SECRETS) }, hue = Hue.Slate)
                GroupDivider()
                ListRow(Lc.Link, stringResource(R.string.connections), stringResource(R.string.connections_text), onClick = { go(Routes.CONNECTIONS) }, hue = Hue.Blue)
            }
            SectionTitle(stringResource(R.string.section_app))
            Group {
                ListRow(Lc.DarkMode, stringResource(R.string.appearance), onClick = { go(Routes.APPEARANCE) }, hue = Hue.Violet)
                GroupDivider()
                ListRow(Lc.Language, stringResource(R.string.language), value = language, onClick = { go(Routes.LANGUAGE) }, hue = Hue.Teal)
                GroupDivider()
                ToggleRow(Lc.KeyboardReturn, stringResource(R.string.enter_sends), checked = enterSends, hue = Hue.Slate) { enterSends = it; Prefs.enterSends = it }
                GroupDivider()
                ToggleRow(Lc.Psychology, stringResource(R.string.show_thinking_setting), checked = thinking, hue = Hue.Violet) { thinking = it; Prefs.showThinking = it }
                GroupDivider()
                ToggleRow(Lc.TouchApp, stringResource(R.string.haptics), checked = haptics, hue = Hue.Pink) { haptics = it; Prefs.haptics = it }
            }
            SectionTitle(stringResource(R.string.section_support))
            Group {
                if (Store.current(context) != null) {
                    ListRow(Lc.Star, stringResource(R.string.rate_app), onClick = { Store.rate(context) }, hue = Hue.Amber)
                    GroupDivider()
                }
                ListRow(Lc.SystemUpdate, stringResource(R.string.check_updates), onClick = { Store.page(context) }, hue = Hue.Green)
                GroupDivider()
                if (Store.current(context) != null) {
                    ListRow(Lc.Apps, stringResource(R.string.more_apps), onClick = { Store.developer(context) }, hue = Hue.Blue)
                    GroupDivider()
                }
                ListRow(Lc.HelpOutline, stringResource(R.string.help), onClick = {
                    runCatching { context.startActivity(Intent(Intent.ACTION_SENDTO, Uri.parse("mailto:info@forkwiseai.com"))) }
                }, hue = Hue.Teal)
                GroupDivider()
                ListRow(Lc.Info, stringResource(R.string.about), value = BuildConfig.VERSION_NAME, onClick = { go(Routes.ABOUT) }, hue = Hue.Slate)
            }
            Spacer(Modifier.height(20.dp))
            Group {
                ListRow(Lc.Logout, stringResource(R.string.sign_out), tint = extra.danger, onClick = { signingOut = true }, hue = Hue.Red)
            }
            Spacer(Modifier.height(32.dp))
        }
    }
    if (signingOut) {
        AlertDialog(
            onDismissRequest = { signingOut = false },
            title = { Text(stringResource(R.string.sign_out)) },
            text = { Text(stringResource(R.string.sign_out_text)) },
            confirmButton = { TextButton(onClick = { signingOut = false; scope.launch { Account.signOut() } }) { Text(stringResource(R.string.sign_out), color = extra.danger) } },
            dismissButton = { TextButton(onClick = { signingOut = false }) { Text(stringResource(R.string.cancel)) } },
        )
    }
}

@Composable
fun ProfileScreen(onBack: () -> Unit) {
    val user by Account.user.collectAsStateWithLifecycle()
    var name by remember(user) { mutableStateOf(user?.name.orEmpty()) }
    var busy by remember { mutableStateOf(false) }
    val scope = rememberCoroutineScope()
    val saved = stringResource(R.string.saved)
    val photo = rememberLauncherForActivityResult(ActivityResultContracts.PickVisualMedia()) { uri ->
        if (uri != null) scope.launch {
            try {
                Api.uploadAvatar(Api.describe(uri))
                Account.load()
            } catch (problem: ApiException) {
                Toasts.show(problem.message ?: "")
            }
        }
    }
    Page(stringResource(R.string.profile), onBack) { padding ->
        Centered(Modifier.padding(padding).verticalScroll(rememberScrollState()).padding(20.dp)) {
            Box(Modifier.align(Alignment.CenterHorizontally).clickable { photo.launch(PickVisualMediaRequest(ActivityResultContracts.PickVisualMedia.ImageOnly)) }) {
                Avatar(user?.name.orEmpty(), user?.avatar.orEmpty(), 96.dp)
                Box(Modifier.align(Alignment.BottomEnd).size(30.dp).clip(CircleShape).background(MaterialTheme.colorScheme.primary), contentAlignment = Alignment.Center) {
                    Icon(Lc.Edit, stringResource(R.string.edit), tint = MaterialTheme.colorScheme.onPrimary, modifier = Modifier.size(16.dp))
                }
            }
            Spacer(Modifier.height(28.dp))
            Field(name, { name = it }, stringResource(R.string.name), last = true, icon = Lc.Person)
            Spacer(Modifier.height(12.dp))
            Field(user?.email.orEmpty(), {}, stringResource(R.string.email), keyboard = androidx.compose.ui.text.input.KeyboardType.Email, enabled = false)
            Spacer(Modifier.height(24.dp))
            PrimaryButton(stringResource(R.string.save), Modifier.fillMaxWidth(), enabled = name.isNotBlank() && name != user?.name, busy = busy, icon = Lc.Check) {
                busy = true
                scope.launch {
                    try {
                        Api.post("/api/auth/settings", jsonOf("name" to name.trim()))
                        Account.load()
                        Toasts.show(saved)
                    } catch (problem: ApiException) {
                        Toasts.show(problem.message ?: "")
                    }
                    busy = false
                }
            }
        }
    }
}

@Composable
fun PersonalizeScreen(onBack: () -> Unit) {
    val user by Account.user.collectAsStateWithLifecycle()
    var text by remember(user) { mutableStateOf(user?.settings?.str("instructions").orEmpty()) }
    var busy by remember { mutableStateOf(false) }
    val scope = rememberCoroutineScope()
    val saved = stringResource(R.string.saved)
    Page(stringResource(R.string.custom_instructions), onBack) { padding ->
        Centered(Modifier.padding(padding).verticalScroll(rememberScrollState()).padding(20.dp)) {
            Text(stringResource(R.string.custom_instructions_hint), style = MaterialTheme.typography.bodyMedium, color = extra.subtle)
            Spacer(Modifier.height(16.dp))
            Field(text, { text = it.take(4000) }, stringResource(R.string.custom_instructions), singleLine = false, minLines = 6)
            Spacer(Modifier.height(20.dp))
            PrimaryButton(stringResource(R.string.save), Modifier.fillMaxWidth(), busy = busy, icon = Lc.Check) {
                busy = true
                scope.launch {
                    try {
                        Api.post("/api/auth/settings", jsonOf("settings" to mapOf("instructions" to text.trim())))
                        Account.load()
                        Toasts.show(saved)
                    } catch (problem: ApiException) {
                        Toasts.show(problem.message ?: "")
                    }
                    busy = false
                }
            }
        }
    }
}

@Composable
fun VoiceSettingsScreen(onBack: () -> Unit) {
    val context = LocalContext.current
    var voices by remember { mutableStateOf<List<String>>(emptyList()) }
    var voice by remember { mutableStateOf(Prefs.voice) }
    var speed by remember { mutableFloatStateOf(Prefs.voiceSpeed) }
    var interrupt by remember { mutableStateOf(Prefs.voiceAutoSend) }
    val sample = stringResource(R.string.voice_sample)
    LaunchedEffect(Unit) {
        val info = VoiceServer.load()
        voices = info.voices
        if (voice.isBlank()) voice = info.voice
    }
    Page(stringResource(R.string.voice_settings), onBack) { padding ->
        Centered(Modifier.padding(padding).verticalScroll(rememberScrollState())) {
            if (voices.isNotEmpty()) {
                SectionTitle(stringResource(R.string.voice_choice))
                Group {
                    voices.forEachIndexed { index, item ->
                        if (index > 0) GroupDivider()
                        ListRow(Lc.RecordVoiceOver, item.replaceFirstChar { it.uppercase() }, onClick = {
                            voice = item
                            Prefs.voice = item
                            ReadAloud.stop()
                            ReadAloud.say(context, sample)
                        }, trailing = { if (voice == item) Icon(Lc.Check, null) }, hue = Hue.Pink)
                    }
                }
            }
            SectionTitle(stringResource(R.string.voice_speed))
            Group {
                Column(Modifier.padding(horizontal = 20.dp, vertical = 12.dp)) {
                    Text("×" + String.format(java.util.Locale.US, "%.1f", speed), style = MaterialTheme.typography.titleMedium)
                    Slider(
                        value = speed,
                        onValueChange = { speed = (it * 10).toInt() / 10f },
                        onValueChangeFinished = { Prefs.voiceSpeed = speed },
                        valueRange = 0.7f..1.6f,
                        steps = 8,
                        colors = SliderDefaults.colors(thumbColor = MaterialTheme.colorScheme.onSurface, activeTrackColor = MaterialTheme.colorScheme.onSurface),
                    )
                }
            }
            Spacer(Modifier.height(16.dp))
            Group {
                ToggleRow(Lc.Tune, stringResource(R.string.voice_interrupt), stringResource(R.string.voice_interrupt_text), interrupt) { interrupt = it; Prefs.voiceAutoSend = it }
            }
        }
    }
}

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun AppearanceScreen(onBack: () -> Unit) {
    val theme by Prefs.theme.collectAsStateWithLifecycle()
    val scale by Prefs.textScale.collectAsStateWithLifecycle()
    val tap = haptic()
    Page(stringResource(R.string.appearance), onBack) { padding ->
        Centered(Modifier.padding(padding).verticalScroll(rememberScrollState())) {
            SectionTitle(stringResource(R.string.theme))
            Row(Modifier.fillMaxWidth().padding(horizontal = 16.dp), horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                listOf("system" to R.string.theme_system, "light" to R.string.theme_light, "dark" to R.string.theme_dark).forEach { (value, label) ->
                    ThemeCard(value, stringResource(label), theme == value, Modifier.weight(1f)) { tap(); Prefs.setTheme(value) }
                }
            }
            SectionTitle(stringResource(R.string.text_size))
            Group {
                Column(Modifier.padding(horizontal = 20.dp, vertical = 14.dp)) {
                    Row(verticalAlignment = Alignment.CenterVertically) {
                        Icon(Lc.TextFields, null, tint = extra.subtle, modifier = Modifier.size(18.dp))
                        Spacer(Modifier.weight(1f))
                        Icon(Lc.TextFields, null, tint = extra.subtle, modifier = Modifier.size(26.dp))
                    }
                    Slider(
                        value = scale,
                        onValueChange = { Prefs.setTextScale((it * 20).toInt() / 20f) },
                        valueRange = 0.85f..1.3f,
                        steps = 8,
                        colors = SliderDefaults.colors(thumbColor = MaterialTheme.colorScheme.onSurface, activeTrackColor = MaterialTheme.colorScheme.onSurface),
                    )
                    Text(stringResource(R.string.welcome_text), style = MaterialTheme.typography.bodyLarge)
                }
            }
        }
    }
}

@Composable
fun LanguageScreen(onBack: () -> Unit) {
    Page(stringResource(R.string.language), onBack) { padding ->
        LanguageList(Modifier.padding(padding)) { onBack() }
    }
}

@Composable
private fun LanguageList(modifier: Modifier, onPicked: () -> Unit) {
    val current = Languages.current()
    val tap = haptic()
    LazyColumn(modifier.fillMaxWidth(), verticalArrangement = Arrangement.spacedBy(0.dp)) {
        items(Languages.all) { language ->
            val selected = language.tag == current
            ListRow(
                null,
                language.name.ifEmpty { stringResource(R.string.system_default) },
                onClick = { tap(); Languages.set(language.tag); onPicked() },
                trailing = { if (selected) Icon(Lc.Check, null) },
            )
        }
    }
}

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun LanguageSheet(onDismiss: () -> Unit) {
    ModalBottomSheet(onDismissRequest = onDismiss, containerColor = MaterialTheme.colorScheme.surfaceContainerLow) {
        Text(stringResource(R.string.language), style = MaterialTheme.typography.titleMedium, modifier = Modifier.padding(horizontal = 20.dp, vertical = 8.dp))
        LanguageList(Modifier.navigationBarsPadding().padding(bottom = 16.dp), onDismiss)
    }
}

/** A small picture of the app in that theme: easier to choose than a word. */
@Composable
private fun ThemeCard(value: String, label: String, selected: Boolean, modifier: Modifier, onClick: () -> Unit) {
    val light = androidx.compose.ui.graphics.Color(0xFFF8F7F3)
    val dark = androidx.compose.ui.graphics.Color(0xFF141413)
    Column(
        modifier
            .clip(RoundedCornerShape(18.dp))
            .border(if (selected) 2.dp else 1.dp, if (selected) MaterialTheme.colorScheme.onSurface else MaterialTheme.colorScheme.outlineVariant, RoundedCornerShape(18.dp))
            .clickable(onClick = onClick)
            .padding(10.dp),
        horizontalAlignment = Alignment.CenterHorizontally,
    ) {
        Box(Modifier.fillMaxWidth().aspectRatio(0.8f).clip(RoundedCornerShape(12.dp))) {
            Row(Modifier.fillMaxSize()) {
                when (value) {
                    "light" -> MiniScreen(light, false, Modifier.weight(1f))
                    "dark" -> MiniScreen(dark, true, Modifier.weight(1f))
                    else -> {
                        MiniScreen(light, false, Modifier.weight(1f))
                        MiniScreen(dark, true, Modifier.weight(1f))
                    }
                }
            }
        }
        Spacer(Modifier.height(10.dp))
        Row(verticalAlignment = Alignment.CenterVertically) {
            Box(
                Modifier.size(16.dp).clip(CircleShape)
                    .border(1.5.dp, if (selected) MaterialTheme.colorScheme.onSurface else MaterialTheme.colorScheme.outline, CircleShape)
                    .padding(3.5.dp)
                    .clip(CircleShape)
                    .background(if (selected) MaterialTheme.colorScheme.onSurface else androidx.compose.ui.graphics.Color.Transparent),
            )
            Spacer(Modifier.width(6.dp))
            Text(label, style = MaterialTheme.typography.labelMedium, maxLines = 1, overflow = androidx.compose.ui.text.style.TextOverflow.Ellipsis)
        }
    }
}

@Composable
private fun MiniScreen(background: androidx.compose.ui.graphics.Color, dark: Boolean, modifier: Modifier) {
    val ink = if (dark) androidx.compose.ui.graphics.Color(0xFFECEAE4) else androidx.compose.ui.graphics.Color(0xFF1B1A17)
    val bubble = if (dark) androidx.compose.ui.graphics.Color(0xFF2A2926) else androidx.compose.ui.graphics.Color(0xFFE9E7E1)
    Column(modifier.fillMaxHeight().background(background).padding(8.dp), verticalArrangement = Arrangement.spacedBy(5.dp)) {
        Box(Modifier.fillMaxWidth(0.55f).height(5.dp).clip(RoundedCornerShape(3.dp)).background(ink.copy(alpha = 0.8f)))
        Box(Modifier.fillMaxWidth(0.85f).height(4.dp).clip(RoundedCornerShape(2.dp)).background(ink.copy(alpha = 0.3f)))
        Box(Modifier.fillMaxWidth(0.7f).height(4.dp).clip(RoundedCornerShape(2.dp)).background(ink.copy(alpha = 0.3f)))
        Spacer(Modifier.weight(1f))
        Box(Modifier.align(Alignment.End).fillMaxWidth(0.6f).height(12.dp).clip(RoundedCornerShape(6.dp)).background(bubble))
        Box(Modifier.fillMaxWidth().height(14.dp).clip(RoundedCornerShape(7.dp)).background(bubble))
    }
}
