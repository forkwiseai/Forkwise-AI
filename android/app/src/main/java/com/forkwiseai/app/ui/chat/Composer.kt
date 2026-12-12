package com.forkwiseai.app.ui.chat

import android.content.Intent
import android.net.Uri
import android.speech.RecognizerIntent
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.PickVisualMediaRequest
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.animation.AnimatedContent
import androidx.compose.animation.core.tween
import androidx.compose.animation.fadeIn
import androidx.compose.animation.fadeOut
import androidx.compose.animation.scaleIn
import androidx.compose.animation.scaleOut
import androidx.compose.animation.togetherWith
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.BasicTextField
import androidx.compose.foundation.text.KeyboardActions
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.rounded.Add
import androidx.compose.material.icons.rounded.AutoAwesome
import androidx.compose.material.icons.rounded.ArrowUpward
import androidx.compose.material.icons.rounded.CameraAlt
import androidx.compose.material.icons.rounded.Check
import androidx.compose.material.icons.rounded.Close
import androidx.compose.material.icons.rounded.Description
import androidx.compose.material.icons.rounded.ExpandMore
import androidx.compose.material.icons.rounded.GraphicEq
import androidx.compose.material.icons.rounded.Mic
import androidx.compose.material.icons.rounded.PhotoLibrary
import androidx.compose.material.icons.rounded.Stop
import androidx.compose.material.icons.rounded.Tune
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.ModalBottomSheet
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
import androidx.compose.ui.graphics.SolidColor
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.text.input.KeyboardCapitalization
import androidx.compose.ui.text.style.TextDirection
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.core.content.FileProvider
import coil.compose.AsyncImage
import com.forkwiseai.app.R
import com.forkwiseai.app.data.Api
import com.forkwiseai.app.data.Prefs
import com.forkwiseai.app.ui.components.color
import com.forkwiseai.app.data.str
import com.forkwiseai.app.data.bool
import com.forkwiseai.app.data.list
import com.forkwiseai.app.ui.Toasts
import com.forkwiseai.app.ui.components.haptic
import com.forkwiseai.app.ui.components.pressScale
import com.forkwiseai.app.ui.theme.extra
import java.io.File
import java.util.Locale

data class Draft(val text: String, val files: List<Api.Picked>, val skills: List<String> = emptyList())

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun Composer(
    running: Boolean,
    busy: Boolean,
    modelLabel: String,
    mode: String,
    initialText: String,
    initialFiles: List<Api.Picked>,
    onModel: () -> Unit,
    onMode: (String) -> Unit,
    onSend: (Draft) -> Unit,
    onStop: () -> Unit,
    onVoice: () -> Unit,
) {
    val context = LocalContext.current
    var text by rememberSaveable(initialText) { mutableStateOf(initialText) }
    var files by remember(initialFiles) { mutableStateOf(initialFiles) }
    var attachSheet by remember { mutableStateOf(false) }
    var modeSheet by remember { mutableStateOf(false) }
    var cameraUri by remember { mutableStateOf<Uri?>(null) }
    var skills by remember { mutableStateOf<List<String>>(emptyList()) }
    var skillSheet by remember { mutableStateOf(false) }
    val tap = haptic()
    val tooBig = stringResource(R.string.file_too_big, "%s", Api.MAX_UPLOAD_MB)

    fun add(uris: List<Uri>) {
        val picked = uris.mapNotNull { runCatching { Api.describe(it) }.getOrNull() }
        picked.filter { it.size > Api.MAX_UPLOAD_MB * 1024L * 1024L }.forEach { Toasts.show(tooBig.replace("%s", it.name)) }
        files = (files + picked.filter { it.size <= Api.MAX_UPLOAD_MB * 1024L * 1024L }).distinctBy { it.uri }.take(20)
    }
    val photos = rememberLauncherForActivityResult(ActivityResultContracts.PickMultipleVisualMedia(10)) { add(it) }
    val documents = rememberLauncherForActivityResult(ActivityResultContracts.OpenMultipleDocuments()) { add(it) }
    val camera = rememberLauncherForActivityResult(ActivityResultContracts.TakePicture()) { ok -> if (ok) cameraUri?.let { add(listOf(it)) } }
    val dictation = rememberLauncherForActivityResult(ActivityResultContracts.StartActivityForResult()) { result ->
        val spoken = result.data?.getStringArrayListExtra(RecognizerIntent.EXTRA_RESULTS)?.firstOrNull().orEmpty()
        if (spoken.isNotBlank()) text = if (text.isBlank()) spoken else text.trimEnd() + " " + spoken
    }
    val noDictation = stringResource(R.string.voice_unavailable)

    val canSend = (text.isNotBlank() || files.isNotEmpty()) && !busy
    val send = {
        if (canSend) {
            tap()
            onSend(Draft(text.trim(), files, skills))
            text = ""
            files = emptyList()
            skills = emptyList()
        }
    }

    Column(
        Modifier
            .fillMaxWidth()
            .padding(horizontal = 12.dp)
            .padding(bottom = 8.dp)
            .navigationBarsPadding()
            .clip(RoundedCornerShape(26.dp))
            .background(MaterialTheme.colorScheme.surfaceContainerLow)
            .border(0.8.dp, MaterialTheme.colorScheme.outlineVariant, RoundedCornerShape(26.dp)),
    ) {
        if (skills.isNotEmpty()) {
            Row(Modifier.horizontalScroll(rememberScrollState()).padding(start = 12.dp, end = 12.dp, top = 12.dp), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                skills.forEach { name -> SkillChip(name) { skills = skills - name } }
            }
        }
        if (files.isNotEmpty()) {
            Row(Modifier.horizontalScroll(rememberScrollState()).padding(start = 12.dp, end = 12.dp, top = 12.dp), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                files.forEach { file -> Attachment(file) { files = files - file } }
            }
        }
        Box(Modifier.fillMaxWidth().padding(start = 18.dp, end = 18.dp, top = 14.dp, bottom = 4.dp)) {
            if (text.isEmpty()) {
                Text(stringResource(if (running) R.string.composer_hint_running else R.string.composer_hint), style = MaterialTheme.typography.bodyLarge, color = extra.faint)
            }
            BasicTextField(
                value = text,
                onValueChange = { text = it },
                textStyle = MaterialTheme.typography.bodyLarge.copy(color = MaterialTheme.colorScheme.onSurface, textDirection = TextDirection.Content),
                cursorBrush = SolidColor(MaterialTheme.colorScheme.onSurface),
                maxLines = 8,
                keyboardOptions = KeyboardOptions(capitalization = KeyboardCapitalization.Sentences, imeAction = if (Prefs.enterSends) ImeAction.Send else ImeAction.Default),
                keyboardActions = KeyboardActions(onSend = { send() }),
                modifier = Modifier.fillMaxWidth().heightIn(min = 24.dp),
            )
        }
        Row(Modifier.fillMaxWidth().padding(horizontal = 8.dp, vertical = 8.dp), verticalAlignment = Alignment.CenterVertically) {
            RoundButton(Icons.Rounded.Add, stringResource(R.string.attach)) { tap(); attachSheet = true }
            Spacer(Modifier.width(4.dp))
            Row(
                Modifier.clip(RoundedCornerShape(50)).clickable { tap(); onModel() }.padding(horizontal = 10.dp, vertical = 8.dp),
                verticalAlignment = Alignment.CenterVertically,
            ) {
                Text(modelLabel, style = MaterialTheme.typography.labelLarge, color = extra.subtle, maxLines = 1, overflow = TextOverflow.Ellipsis, modifier = Modifier.widthIn(max = 150.dp))
                Icon(Icons.Rounded.ExpandMore, null, tint = extra.subtle, modifier = Modifier.size(18.dp))
            }
            if (mode != "auto" && mode.isNotBlank()) {
                Text(
                    stringResource(if (mode == "plan") R.string.mode_plan else R.string.mode_ask),
                    style = MaterialTheme.typography.labelMedium,
                    color = extra.accent,
                    modifier = Modifier.clip(RoundedCornerShape(50)).background(extra.accent.copy(alpha = 0.12f)).clickable { modeSheet = true }.padding(horizontal = 10.dp, vertical = 5.dp),
                )
            }
            Spacer(Modifier.weight(1f))
            AnimatedContent(
                when {
                    busy -> 0
                    canSend -> 1
                    running -> 2
                    else -> 3
                },
                transitionSpec = { (fadeIn(tween(140)) + scaleIn(tween(140), 0.8f)) togetherWith (fadeOut(tween(100)) + scaleOut(tween(100), 0.8f)) },
                label = "action",
            ) { state ->
                when (state) {
                    0 -> Box(Modifier.size(40.dp), contentAlignment = Alignment.Center) { CircularProgressIndicator(Modifier.size(20.dp), strokeWidth = 2.dp, color = extra.subtle) }
                    1 -> FilledRound(Icons.Rounded.ArrowUpward, stringResource(R.string.send)) { send() }
                    2 -> FilledRound(Icons.Rounded.Stop, stringResource(R.string.stop)) { tap(); onStop() }
                    else -> Row(verticalAlignment = Alignment.CenterVertically) {
                        RoundButton(Icons.Rounded.Mic, stringResource(R.string.dictate)) {
                            val intent = Intent(RecognizerIntent.ACTION_RECOGNIZE_SPEECH)
                                .putExtra(RecognizerIntent.EXTRA_LANGUAGE_MODEL, RecognizerIntent.LANGUAGE_MODEL_FREE_FORM)
                                .putExtra(RecognizerIntent.EXTRA_LANGUAGE, Locale.getDefault().toLanguageTag())
                            runCatching { dictation.launch(intent) }.onFailure { Toasts.show(noDictation) }
                        }
                        Spacer(Modifier.width(6.dp))
                        FilledRound(Icons.Rounded.GraphicEq, stringResource(R.string.talk)) { tap(); onVoice() }
                    }
                }
            }
        }
    }

    if (attachSheet) {
        ModalBottomSheet(onDismissRequest = { attachSheet = false }, containerColor = MaterialTheme.colorScheme.surfaceContainerLow) {
            Row(Modifier.fillMaxWidth().padding(horizontal = 16.dp).padding(bottom = 24.dp).navigationBarsPadding(), horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                SheetTile(Icons.Rounded.PhotoLibrary, stringResource(R.string.attach_photos), Modifier.weight(1f)) {
                    attachSheet = false
                    photos.launch(PickVisualMediaRequest(ActivityResultContracts.PickVisualMedia.ImageAndVideo))
                }
                SheetTile(Icons.Rounded.CameraAlt, stringResource(R.string.attach_camera), Modifier.weight(1f)) {
                    attachSheet = false
                    val folder = File(context.cacheDir, "camera").apply { mkdirs() }
                    val file = File(folder, "photo_" + System.currentTimeMillis() + ".jpg")
                    val uri = FileProvider.getUriForFile(context, context.packageName + ".files", file)
                    cameraUri = uri
                    runCatching { camera.launch(uri) }
                }
                SheetTile(Icons.Rounded.Description, stringResource(R.string.attach_files), Modifier.weight(1f)) {
                    attachSheet = false
                    documents.launch(arrayOf("*/*"))
                }
                SheetTile(Icons.Rounded.AutoAwesome, stringResource(R.string.menu_skills), Modifier.weight(1f)) {
                    attachSheet = false
                    skillSheet = true
                }
                SheetTile(Icons.Rounded.Tune, stringResource(R.string.mode), Modifier.weight(1f)) {
                    attachSheet = false
                    modeSheet = true
                }
            }
        }
    }
    if (skillSheet) {
        SkillPicker(skills, onDone = { skills = it; skillSheet = false })
    }
    if (modeSheet) {
        ModalBottomSheet(onDismissRequest = { modeSheet = false }, containerColor = MaterialTheme.colorScheme.surfaceContainerLow) {
            Column(Modifier.padding(bottom = 24.dp).navigationBarsPadding()) {
                Text(stringResource(R.string.mode), style = MaterialTheme.typography.titleMedium, modifier = Modifier.padding(horizontal = 20.dp, vertical = 8.dp))
                listOf(
                    Triple("auto", R.string.mode_auto, R.string.mode_auto_hint),
                    Triple("ask", R.string.mode_ask, R.string.mode_ask_hint),
                    Triple("plan", R.string.mode_plan, R.string.mode_plan_hint),
                ).forEach { (value, title, hint) ->
                    Row(
                        Modifier.fillMaxWidth().clickable { tap(); onMode(value); modeSheet = false }.padding(horizontal = 20.dp, vertical = 14.dp),
                        verticalAlignment = Alignment.CenterVertically,
                    ) {
                        Column(Modifier.weight(1f)) {
                            Text(stringResource(title), style = MaterialTheme.typography.bodyLarge)
                            Text(stringResource(hint), style = MaterialTheme.typography.bodySmall, color = extra.subtle)
                        }
                        if ((mode.ifBlank { "auto" }) == value) Icon(Icons.Rounded.Check, null)
                    }
                }
            }
        }
    }
}

@Composable
private fun Attachment(file: Api.Picked, onRemove: () -> Unit) {
    Box {
        if (file.type.startsWith("image/")) {
            AsyncImage(file.uri, file.name, contentScale = ContentScale.Crop, modifier = Modifier.size(64.dp).clip(RoundedCornerShape(14.dp)).background(MaterialTheme.colorScheme.surfaceContainerHigh))
        } else {
            Row(
                Modifier.size(width = 160.dp, height = 64.dp).clip(RoundedCornerShape(14.dp)).background(MaterialTheme.colorScheme.surfaceContainerHigh).padding(10.dp),
                verticalAlignment = Alignment.CenterVertically,
            ) {
                Icon(Icons.Rounded.Description, null, tint = extra.subtle, modifier = Modifier.size(20.dp))
                Spacer(Modifier.width(8.dp))
                Text(file.name, style = MaterialTheme.typography.bodySmall, maxLines = 2, overflow = TextOverflow.Ellipsis)
            }
        }
        Box(
            Modifier.align(Alignment.TopEnd).padding(3.dp).size(20.dp).clip(CircleShape).background(MaterialTheme.colorScheme.inverseSurface).clickable(onClick = onRemove),
            contentAlignment = Alignment.Center,
        ) { Icon(Icons.Rounded.Close, stringResource(R.string.remove), tint = MaterialTheme.colorScheme.inverseOnSurface, modifier = Modifier.size(13.dp)) }
    }
}

@Composable
private fun SheetTile(icon: ImageVector, label: String, modifier: Modifier, onClick: () -> Unit) {
    Column(
        modifier.clip(RoundedCornerShape(18.dp)).background(MaterialTheme.colorScheme.surfaceContainerHigh).clickable(onClick = onClick).padding(vertical = 18.dp),
        horizontalAlignment = Alignment.CenterHorizontally,
    ) {
        Icon(icon, null, modifier = Modifier.size(24.dp))
        Spacer(Modifier.size(8.dp))
        Text(label, style = MaterialTheme.typography.labelMedium, maxLines = 1)
    }
}

@Composable
fun RoundButton(icon: ImageVector, label: String, onClick: () -> Unit) {
    Box(Modifier.size(40.dp).clip(CircleShape).clickable(onClick = onClick), contentAlignment = Alignment.Center) {
        Icon(icon, label, tint = MaterialTheme.colorScheme.onSurface, modifier = Modifier.size(22.dp))
    }
}

@Composable
fun FilledRound(icon: ImageVector, label: String, onClick: () -> Unit) {
    val source = remember { androidx.compose.foundation.interaction.MutableInteractionSource() }
    Box(
        Modifier.pressScale(source).size(40.dp).clip(CircleShape).background(MaterialTheme.colorScheme.primary)
            .clickable(interactionSource = source, indication = androidx.compose.material3.ripple(), onClick = onClick),
        contentAlignment = Alignment.Center,
    ) {
        Icon(icon, label, tint = MaterialTheme.colorScheme.onPrimary, modifier = Modifier.size(21.dp))
    }
}

@Composable
private fun SkillChip(name: String, onRemove: () -> Unit) {
    val look = com.forkwiseai.app.ui.components.lookFor(name)
    val color = look.hue.color()
    Row(
        Modifier.clip(RoundedCornerShape(50)).background(color.copy(alpha = 0.14f)).padding(start = 10.dp, end = 4.dp, top = 5.dp, bottom = 5.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        Icon(look.icon, null, tint = color, modifier = Modifier.size(15.dp))
        Spacer(Modifier.width(6.dp))
        Text(name, style = MaterialTheme.typography.labelMedium, color = color)
        Box(Modifier.padding(start = 4.dp).size(20.dp).clip(CircleShape).clickable(onClick = onRemove), contentAlignment = Alignment.Center) {
            Icon(Icons.Rounded.Close, stringResource(R.string.remove), tint = color, modifier = Modifier.size(13.dp))
        }
    }
}

/** Pick up to five skills for the next message, from the built-in ones and your own. */
@OptIn(ExperimentalMaterial3Api::class)
@Composable
private fun SkillPicker(current: List<String>, onDone: (List<String>) -> Unit) {
    var all by remember { mutableStateOf<List<kotlinx.serialization.json.JsonObject>>(emptyList()) }
    var picked by remember { mutableStateOf(current) }
    androidx.compose.runtime.LaunchedEffect(Unit) {
        runCatching {
            val data = Api.get("/api/skills")
            all = data.list("skills").filter { it.bool("enabled") } + data.list("builtin")
        }
    }
    ModalBottomSheet(onDismissRequest = { onDone(picked) }, containerColor = MaterialTheme.colorScheme.surfaceContainerLow) {
        Column(Modifier.navigationBarsPadding().padding(bottom = 16.dp)) {
            Row(Modifier.fillMaxWidth().padding(horizontal = 20.dp), verticalAlignment = Alignment.CenterVertically) {
                Text(stringResource(R.string.menu_skills), style = MaterialTheme.typography.titleMedium, modifier = Modifier.weight(1f))
                androidx.compose.material3.TextButton(onClick = { onDone(picked) }) { Text(stringResource(R.string.done)) }
            }
            Text(stringResource(R.string.skills_pick_hint), style = MaterialTheme.typography.bodySmall, color = extra.subtle, modifier = Modifier.padding(horizontal = 20.dp))
            androidx.compose.foundation.lazy.LazyColumn(Modifier.heightIn(max = 480.dp).padding(top = 8.dp)) {
                items(all.size) { index ->
                    val skill = all[index]
                    val name = skill.str("name")
                    val selected = name in picked
                    val look = com.forkwiseai.app.ui.components.lookFor(name, skill.str("title"), skill.str("description"))
                    com.forkwiseai.app.ui.components.ListRow(
                        look.icon,
                        skill.str("title").ifBlank { name },
                        skill.str("description"),
                        hue = look.hue,
                        onClick = { picked = if (selected) picked - name else if (picked.size < 5) picked + name else picked },
                    ) {
                        androidx.compose.material3.Checkbox(
                            checked = selected,
                            onCheckedChange = { picked = if (selected) picked - name else if (picked.size < 5) picked + name else picked },
                        )
                    }
                }
            }
        }
    }
}
