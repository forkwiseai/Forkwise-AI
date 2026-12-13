package com.forkwiseai.app.ui.more

import com.forkwiseai.app.ui.components.Lc
import android.content.Intent
import android.net.Uri
import androidx.compose.foundation.Image
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.LocalUriHandler
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import com.forkwiseai.app.BuildConfig
import com.forkwiseai.app.R
import com.forkwiseai.app.Store
import com.forkwiseai.app.data.Api
import com.forkwiseai.app.data.Prefs
import com.forkwiseai.app.ui.Routes
import com.forkwiseai.app.ui.components.Centered
import com.forkwiseai.app.ui.components.Group
import com.forkwiseai.app.ui.components.GroupDivider
import com.forkwiseai.app.ui.components.Hue
import com.forkwiseai.app.ui.components.ListRow
import com.forkwiseai.app.ui.components.Page
import com.forkwiseai.app.ui.components.SectionTitle
import com.forkwiseai.app.ui.theme.extra

@Composable
fun AboutScreen(onBack: () -> Unit, go: (String) -> Unit) {
    val context = LocalContext.current
    val uri = LocalUriHandler.current
    Page(stringResource(R.string.about), onBack) { padding ->
        Centered(Modifier.padding(padding).verticalScroll(rememberScrollState()).navigationBarsPadding()) {
            Column(Modifier.fillMaxWidth().padding(top = 16.dp, bottom = 8.dp), horizontalAlignment = Alignment.CenterHorizontally) {
                Image(painterResource(R.drawable.splash_mark), null, Modifier.size(72.dp))
                Spacer(Modifier.height(14.dp))
                Text(stringResource(R.string.app_name), style = MaterialTheme.typography.headlineSmall.copy(fontWeight = FontWeight.SemiBold))
                Text(stringResource(R.string.version, BuildConfig.VERSION_NAME), style = MaterialTheme.typography.bodyMedium, color = extra.subtle)
                Spacer(Modifier.height(14.dp))
                Text(stringResource(R.string.about_text), style = MaterialTheme.typography.bodyMedium, color = extra.subtle, textAlign = TextAlign.Center, modifier = Modifier.padding(horizontal = 32.dp))
            }
            SectionTitle(stringResource(R.string.made_by))
            Group {
                ListRow(Lc.Person, stringResource(R.string.developer), stringResource(R.string.developer_name), hue = Hue.Blue)
                GroupDivider()
                ListRow(Lc.Storefront, stringResource(R.string.publisher), stringResource(R.string.publisher_name), hue = Hue.Orange)
                GroupDivider()
                ListRow(Lc.Email, stringResource(R.string.contact), "info@forkwiseai.com", onClick = {
                    runCatching { context.startActivity(Intent(Intent.ACTION_SENDTO, Uri.parse("mailto:info@forkwiseai.com"))) }
                }, hue = Hue.Blue)
                GroupDivider()
                ListRow(Lc.Language, stringResource(R.string.website), "forkwiseai.com", onClick = { uri.openUri(Api.site) }, hue = Hue.Teal)
            }
            val store = Store.current(context)
            if (store != null) {
                SectionTitle(stringResource(store.label))
                Group {
                    ListRow(Lc.Star, stringResource(R.string.rate_app), onClick = { Store.rate(context) }, hue = Hue.Amber)
                    GroupDivider()
                    ListRow(Lc.SystemUpdate, stringResource(R.string.check_updates), onClick = { Store.page(context) }, hue = Hue.Green)
                    GroupDivider()
                    ListRow(Lc.Apps, stringResource(R.string.more_apps), onClick = { Store.developer(context) }, hue = Hue.Blue)
                }
            } else {
                Spacer(Modifier.height(16.dp))
                Group {
                    ListRow(Lc.SystemUpdate, stringResource(R.string.check_updates), onClick = { Store.page(context) }, hue = Hue.Green)
                }
            }
            SectionTitle(stringResource(R.string.legal))
            Group {
                ListRow(Lc.Description, stringResource(R.string.terms), onClick = { uri.openUri(Api.site + "/terms") }, hue = Hue.Slate)
                GroupDivider()
                ListRow(Lc.PrivacyTip, stringResource(R.string.privacy), onClick = { uri.openUri(Api.site + "/privacy") }, hue = Hue.Green)
                GroupDivider()
                ListRow(Lc.Code, stringResource(R.string.open_source), onClick = { go(Routes.LICENSES) }, hue = Hue.Violet)
            }
            Text(
                stringResource(R.string.package_line, context.packageName),
                style = MaterialTheme.typography.bodySmall,
                color = extra.faint,
                textAlign = TextAlign.Center,
                modifier = Modifier.fillMaxWidth().padding(24.dp),
            )
        }
    }
}

@Composable
fun LicensesScreen(onBack: () -> Unit) {
    val context = LocalContext.current
    val font = remember { runCatching { context.assets.open("licenses/vazirmatn.txt").bufferedReader().readText() }.getOrDefault("") }
    Page(stringResource(R.string.open_source), onBack) { padding ->
        Centered(Modifier.padding(padding).verticalScroll(rememberScrollState()).padding(20.dp)) {
            listOf(
                "Jetpack Compose, AndroidX" to "Apache License 2.0 · The Android Open Source Project",
                "Kotlin, kotlinx.coroutines, kotlinx.serialization" to "Apache License 2.0 · JetBrains",
                "OkHttp" to "Apache License 2.0 · Square, Inc.",
                "Coil" to "Apache License 2.0 · Coil Contributors",
                "Lucide icons" to "ISC License · Lucide Contributors",
                "Simple Icons (service logos)" to "CC0 1.0 · Simple Icons Contributors. Logos belong to their owners.",
                "Google \"G\" logo" to "Used as Google's sign-in branding guidelines describe. Google is a trademark of Google LLC.",
                "Inter" to "SIL Open Font License 1.1 · Rasmus Andersson",
            ).forEach { (name, license) ->
                Text(name, style = MaterialTheme.typography.titleSmall)
                Text(license, style = MaterialTheme.typography.bodySmall, color = extra.subtle, modifier = Modifier.padding(bottom = 14.dp))
            }
            Text("Vazirmatn", style = MaterialTheme.typography.titleSmall)
            Text(font.ifBlank { "SIL Open Font License 1.1 · Saber Rastikerdar" }, style = MaterialTheme.typography.bodySmall, color = extra.subtle)
        }
    }
}

/** After some real use, ask once for a rating in the store the app came from. Only once, ever. */
@Composable
fun RatePrompt() {
    val context = LocalContext.current
    var show by remember { mutableStateOf(false) }
    LaunchedEffect(Unit) {
        val now = System.currentTimeMillis()
        // Store rules: ask at most once, never with a reward, and never again after that.
        if (Store.available(context) && Prefs.launches >= 6 && Prefs.askedRating == 0L) {
            Prefs.askedRating = now
            show = true
        }
    }
    if (show) {
        AlertDialog(
            onDismissRequest = { show = false },
            icon = { androidx.compose.material3.Icon(Lc.Star, null, tint = extra.warning) },
            title = { Text(stringResource(R.string.rate_title)) },
            text = { Text(stringResource(R.string.rate_text)) },
            confirmButton = { TextButton(onClick = { show = false; Store.rate(context) }) { Text(stringResource(R.string.rate_now)) } },
            dismissButton = { TextButton(onClick = { show = false }) { Text(stringResource(R.string.rate_later)) } },
        )
    }
}

