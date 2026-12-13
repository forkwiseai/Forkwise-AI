package com.forkwiseai.app.ui.auth

import com.forkwiseai.app.ui.components.Lc
import android.content.Context
import android.net.Uri
import androidx.activity.compose.BackHandler
import androidx.browser.customtabs.CustomTabsIntent
import androidx.compose.animation.AnimatedContent
import androidx.compose.animation.core.tween
import androidx.compose.animation.fadeIn
import androidx.compose.animation.fadeOut
import androidx.compose.animation.slideInHorizontally
import androidx.compose.animation.slideOutHorizontally
import androidx.compose.animation.togetherWith
import androidx.compose.foundation.Image
import androidx.compose.ui.draw.clip
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.imePadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.safeDrawingPadding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.KeyboardActions
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.OutlinedTextFieldDefaults
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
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
import androidx.compose.ui.focus.FocusRequester
import androidx.compose.ui.focus.focusRequester
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.LocalUriHandler
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.text.input.VisualTransformation
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import com.forkwiseai.app.R
import com.forkwiseai.app.data.Account
import com.forkwiseai.app.data.Api
import com.forkwiseai.app.data.ApiException
import com.forkwiseai.app.data.bool
import com.forkwiseai.app.data.jsonOf
import com.forkwiseai.app.data.str
import com.forkwiseai.app.ui.Arrival
import com.forkwiseai.app.ui.Incoming
import com.forkwiseai.app.ui.components.PrimaryButton
import com.forkwiseai.app.ui.components.pressScale
import com.forkwiseai.app.ui.components.SecondaryButton
import com.forkwiseai.app.ui.settings.LanguageSheet
import com.forkwiseai.app.ui.theme.extra
import kotlinx.coroutines.launch
import kotlinx.serialization.json.JsonObject

private enum class Step { Welcome, SignIn, SignUp, Verify, TwoFactor, LoginCode, Forgot }

/** Sign in and sign up, one calm step at a time. */
@Composable
fun AuthFlow() {
    var step by rememberSaveable { mutableStateOf(Step.Welcome) }
    var email by rememberSaveable { mutableStateOf("") }
    var ticket by rememberSaveable { mutableStateOf("") }
    var sentTo by rememberSaveable { mutableStateOf("") }
    var google by remember { mutableStateOf(false) }
    var googleError by remember { mutableStateOf("") }
    var googleBusy by remember { mutableStateOf(false) }
    val context = LocalContext.current
    val scope = rememberCoroutineScope()

    LaunchedEffect(Unit) {
        google = runCatching { Api.get("/api/auth/providers").bool("google") }.getOrDefault(false)
    }
    val incoming by Incoming.next.collectAsStateWithLifecycle()
    LaunchedEffect(incoming) {
        val arrival = incoming
        if (arrival is Arrival.GoogleError) {
            Incoming.take()
            googleError = context.getString(R.string.google_failed)
        }
        if (arrival is Arrival.GoogleCode) {
            // Taking the link changes what this effect watches, which cancels the effect: the sign-in
            // therefore runs in the screen's own scope, so it always finishes.
            Incoming.take()
            googleBusy = true
            googleError = ""
            scope.launch {
                try {
                    Api.post("/api/auth/google/app-exchange", jsonOf("code" to arrival.code))
                    Account.load()
                } catch (problem: ApiException) {
                    googleError = if (problem.status == 0) context.getString(R.string.error_offline) else problem.message ?: context.getString(R.string.google_failed)
                }
                googleBusy = false
            }
        }
    }
    BackHandler(step != Step.Welcome) {
        step = when (step) {
            Step.Verify -> Step.SignUp
            Step.TwoFactor, Step.LoginCode, Step.Forgot -> Step.SignIn
            else -> Step.Welcome
        }
    }
    val onSignedIn: (JsonObject) -> Unit = { data ->
        when {
            data.bool("two_factor") -> { ticket = data.str("ticket"); step = Step.TwoFactor }
            data.bool("verify_login") -> { ticket = data.str("ticket"); sentTo = data.str("sent_to"); step = Step.LoginCode }
            data.bool("pending") -> { sentTo = data.str("email"); step = Step.Verify }
            else -> scope.launch { Account.load() }
        }
    }

    Box(Modifier.fillMaxSize().background(MaterialTheme.colorScheme.background)) {
        AnimatedContent(
            step,
            transitionSpec = {
                val forward = targetState.ordinal > initialState.ordinal
                (slideInHorizontally(tween(320, easing = androidx.compose.animation.core.FastOutSlowInEasing)) { width -> if (forward) width / 3 else -width / 3 } + fadeIn(tween(260))) togetherWith
                    (slideOutHorizontally(tween(260)) { width -> if (forward) -width / 4 else width / 4 } + fadeOut(tween(180)))
            },
            label = "auth",
        ) { current ->
            when (current) {
                Step.Welcome -> Welcome(
                    google = google,
                    googleBusy = googleBusy,
                    googleError = googleError,
                    onGoogle = { googleError = ""; openGoogle(context) },
                    onEmail = { step = Step.SignUp },
                    onSignIn = { step = Step.SignIn },
                )
                Step.SignIn -> SignIn(email, { email = it }, onBack = { step = Step.Welcome }, onForgot = { step = Step.Forgot }, onSignUp = { step = Step.SignUp }, onResult = onSignedIn)
                Step.SignUp -> SignUp(email, { email = it }, onBack = { step = Step.Welcome }, onSignIn = { step = Step.SignIn }, onResult = onSignedIn)
                Step.Verify -> CodeStep(
                    title = stringResource(R.string.verify_title),
                    text = stringResource(R.string.verify_text, sentTo.ifBlank { email }),
                    digitsOnly = true,
                    onBack = { step = Step.SignUp },
                    submit = { code -> Api.post("/api/auth/verify", jsonOf("email" to email, "code" to code)) },
                    resend = { Api.post("/api/auth/resend", jsonOf("email" to email)) },
                    onResult = onSignedIn,
                )
                Step.TwoFactor -> CodeStep(
                    title = stringResource(R.string.two_step_title),
                    text = stringResource(R.string.two_step_text),
                    digitsOnly = false,
                    onBack = { step = Step.SignIn },
                    submit = { code -> Api.post("/api/auth/login/2fa", jsonOf("ticket" to ticket, "code" to code)) },
                    resend = null,
                    onResult = onSignedIn,
                )
                Step.LoginCode -> CodeStep(
                    title = stringResource(R.string.confirm_title),
                    text = stringResource(R.string.confirm_text, sentTo),
                    digitsOnly = true,
                    onBack = { step = Step.SignIn },
                    submit = { code -> Api.post("/api/auth/login/code", jsonOf("ticket" to ticket, "code" to code)) },
                    resend = { Api.post("/api/auth/login/resend", jsonOf("ticket" to ticket)) },
                    onResult = onSignedIn,
                )
                Step.Forgot -> Forgot(email, { email = it }, onBack = { step = Step.SignIn })
            }
        }
    }
}

private fun openGoogle(context: Context) {
    val tab = CustomTabsIntent.Builder().setShowTitle(true).setUrlBarHidingEnabled(true).build()
    tab.launchUrl(context, Uri.parse(Api.base + "/api/auth/google/start?app=1"))
}

@Composable
private fun Frame(onBack: (() -> Unit)?, content: @Composable () -> Unit) {
    Column(Modifier.fillMaxSize().safeDrawingPadding()) {
        Row(Modifier.fillMaxWidth().height(56.dp).padding(horizontal = 4.dp), verticalAlignment = Alignment.CenterVertically) {
            if (onBack != null) IconButton(onClick = onBack) { Icon(Lc.ArrowBack, stringResource(R.string.back)) }
        }
        Box(Modifier.fillMaxSize().imePadding().verticalScroll(rememberScrollState()), contentAlignment = Alignment.TopCenter) {
            Column(Modifier.widthIn(max = 440.dp).fillMaxWidth().padding(horizontal = 24.dp)) {
                com.forkwiseai.app.ui.components.BrandOrb(Modifier.size(52.dp))
                Spacer(Modifier.height(24.dp))
                content()
            }
        }
    }
}

@OptIn(androidx.compose.foundation.ExperimentalFoundationApi::class)
@Composable
private fun Welcome(google: Boolean, googleBusy: Boolean, googleError: String, onGoogle: () -> Unit, onEmail: () -> Unit, onSignIn: () -> Unit) {
    var languages by remember { mutableStateOf(false) }
    val uri = LocalUriHandler.current
    val features = listOf(
        Triple(Lc.Apps, R.string.feature_build_title, R.string.feature_build_text) to com.forkwiseai.app.ui.components.Hue.Blue,
        Triple(Lc.TravelExplore, R.string.feature_web_title, R.string.feature_web_text) to com.forkwiseai.app.ui.components.Hue.Teal,
        Triple(Lc.GraphicEq, R.string.feature_voice_title, R.string.feature_voice_text) to com.forkwiseai.app.ui.components.Hue.Pink,
    )
    val pager = androidx.compose.foundation.pager.rememberPagerState { features.size }
    LaunchedEffect(pager) {
        while (true) {
            kotlinx.coroutines.delay(3800)
            if (!pager.isScrollInProgress) pager.animateScrollToPage((pager.currentPage + 1) % features.size, animationSpec = tween(600))
        }
    }
    Column(Modifier.fillMaxSize().safeDrawingPadding()) {
        Row(Modifier.fillMaxWidth().padding(8.dp), horizontalArrangement = Arrangement.End) {
            IconButton(onClick = { languages = true }) { Icon(Lc.Language, stringResource(R.string.language), tint = extra.subtle) }
        }
        com.forkwiseai.app.ui.components.BrandHero(Modifier.weight(1f).fillMaxWidth().padding(horizontal = 24.dp))
        Column(Modifier.align(Alignment.CenterHorizontally).widthIn(max = 440.dp).fillMaxWidth()) {
            Text(
                stringResource(R.string.welcome_title),
                style = MaterialTheme.typography.headlineMedium.copy(fontWeight = FontWeight.SemiBold),
                textAlign = TextAlign.Center,
                modifier = Modifier.fillMaxWidth().padding(horizontal = 24.dp),
            )
            Spacer(Modifier.height(14.dp))
            androidx.compose.foundation.pager.HorizontalPager(pager, Modifier.fillMaxWidth().height(86.dp)) { page ->
                val (feature, hue) = features[page]
                Row(
                    Modifier.fillMaxWidth().padding(horizontal = 24.dp).clip(RoundedCornerShape(18.dp)).background(MaterialTheme.colorScheme.surfaceContainerLow).padding(14.dp),
                    verticalAlignment = Alignment.CenterVertically,
                ) {
                    com.forkwiseai.app.ui.components.IconTile(feature.first, hue, 44.dp)
                    Spacer(Modifier.width(14.dp))
                    Column {
                        Text(stringResource(feature.second), style = MaterialTheme.typography.titleSmall)
                        Text(stringResource(feature.third), style = MaterialTheme.typography.bodySmall, color = extra.subtle, maxLines = 2)
                    }
                }
            }
            Row(Modifier.fillMaxWidth().padding(top = 10.dp), horizontalArrangement = Arrangement.Center) {
                repeat(features.size) { index ->
                    val selected = pager.currentPage == index
                    val width by androidx.compose.animation.core.animateDpAsState(if (selected) 18.dp else 6.dp, label = "dot")
                    Box(Modifier.padding(horizontal = 3.dp).size(width = width, height = 6.dp).clip(RoundedCornerShape(3.dp)).background(if (selected) MaterialTheme.colorScheme.onSurface else MaterialTheme.colorScheme.outline))
                }
            }
        }
        Column(Modifier.align(Alignment.CenterHorizontally).widthIn(max = 440.dp).fillMaxWidth().padding(horizontal = 24.dp, vertical = 16.dp)) {
            if (google) {
                GoogleButton(stringResource(R.string.continue_google), Modifier.fillMaxWidth(), googleBusy, onGoogle)
                Spacer(Modifier.height(10.dp))
                PrimaryButton(stringResource(R.string.continue_email), Modifier.fillMaxWidth(), icon = Lc.Email, onClick = onEmail)
            } else {
                PrimaryButton(stringResource(R.string.continue_email), Modifier.fillMaxWidth(), icon = Lc.AlternateEmail, onClick = onEmail)
            }
            androidx.compose.animation.AnimatedVisibility(googleError.isNotBlank()) {
                Text(googleError, color = extra.danger, style = MaterialTheme.typography.bodySmall, modifier = Modifier.padding(top = 10.dp))
            }
            TextButton(onClick = onSignIn, modifier = Modifier.fillMaxWidth().padding(top = 6.dp)) {
                Text(stringResource(R.string.have_account), color = MaterialTheme.colorScheme.onSurface)
            }
            Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.Center) {
                Text(stringResource(R.string.terms), style = MaterialTheme.typography.bodySmall, color = extra.subtle, modifier = Modifier.clickable { uri.openUri(Api.site + "/terms") }.padding(8.dp))
                Text("·", style = MaterialTheme.typography.bodySmall, color = extra.faint, modifier = Modifier.padding(vertical = 8.dp))
                Text(stringResource(R.string.privacy), style = MaterialTheme.typography.bodySmall, color = extra.subtle, modifier = Modifier.clickable { uri.openUri(Api.site + "/privacy") }.padding(8.dp))
            }
        }
    }
    if (languages) LanguageSheet(onDismiss = { languages = false })
}

@Composable
fun Field(
    value: String,
    onChange: (String) -> Unit,
    label: String,
    modifier: Modifier = Modifier,
    keyboard: KeyboardType = KeyboardType.Text,
    secret: Boolean = false,
    last: Boolean = false,
    onDone: () -> Unit = {},
    supporting: String? = null,
    singleLine: Boolean = true,
    minLines: Int = 1,
    icon: ImageVector? = null,
    enabled: Boolean = true,
) {
    var visible by remember { mutableStateOf(false) }
    // Every single-line field gets a leading icon, so forms look the same across the app.
    val leading = icon ?: when {
        secret -> Lc.Lock
        keyboard == KeyboardType.Email -> Lc.AlternateEmail
        keyboard == KeyboardType.NumberPassword -> Lc.Pin
        keyboard == KeyboardType.Uri -> Lc.Link
        else -> null
    }
    OutlinedTextField(
        value = value,
        onValueChange = onChange,
        enabled = enabled,
        leadingIcon = leading?.let { { Icon(it, null, tint = extra.subtle) } },
        label = { Text(label) },
        singleLine = singleLine,
        minLines = minLines,
        modifier = modifier.fillMaxWidth(),
        shape = RoundedCornerShape(14.dp),
        supportingText = supporting?.let { { Text(it) } },
        visualTransformation = if (secret && !visible) PasswordVisualTransformation() else VisualTransformation.None,
        keyboardOptions = KeyboardOptions(keyboardType = if (secret) KeyboardType.Password else keyboard, imeAction = if (last) ImeAction.Done else ImeAction.Next),
        keyboardActions = KeyboardActions(onDone = { onDone() }),
        trailingIcon = if (secret) {
            {
                IconButton(onClick = { visible = !visible }) {
                    Icon(if (visible) Lc.VisibilityOff else Lc.Visibility, stringResource(if (visible) R.string.hide_password else R.string.show_password))
                }
            }
        } else null,
        colors = OutlinedTextFieldDefaults.colors(
            focusedBorderColor = MaterialTheme.colorScheme.onSurface,
            unfocusedBorderColor = MaterialTheme.colorScheme.outline,
            focusedLabelColor = MaterialTheme.colorScheme.onSurface,
            cursorColor = MaterialTheme.colorScheme.onSurface,
            disabledTextColor = extra.subtle,
            disabledBorderColor = MaterialTheme.colorScheme.outlineVariant,
            disabledLabelColor = extra.subtle,
            disabledLeadingIconColor = extra.faint,
        ),
    )
}

@Composable
private fun Heading(title: String, text: String? = null) {
    Text(title, style = MaterialTheme.typography.headlineMedium.copy(fontWeight = FontWeight.SemiBold))
    if (text != null) {
        Spacer(Modifier.height(8.dp))
        Text(text, style = MaterialTheme.typography.bodyLarge, color = extra.subtle)
    }
    Spacer(Modifier.height(28.dp))
}

@Composable
private fun ErrorText(text: String) {
    if (text.isNotBlank()) Text(text, color = extra.danger, style = MaterialTheme.typography.bodyMedium, modifier = Modifier.padding(top = 12.dp))
}

@Composable
private fun SignIn(email: String, setEmail: (String) -> Unit, onBack: () -> Unit, onForgot: () -> Unit, onSignUp: () -> Unit, onResult: (JsonObject) -> Unit) {
    var password by rememberSaveable { mutableStateOf("") }
    var busy by remember { mutableStateOf(false) }
    var error by remember { mutableStateOf("") }
    val scope = rememberCoroutineScope()
    val offline = stringResource(R.string.error_offline)
    val submit = {
        if (email.isNotBlank() && password.isNotBlank() && !busy) {
            busy = true; error = ""
            scope.launch {
                try {
                    onResult(Api.post("/api/auth/login", jsonOf("email" to email.trim(), "password" to password)))
                } catch (problem: ApiException) {
                    error = if (problem.status == 0) offline else problem.message ?: ""
                }
                busy = false
            }
        }
    }
    Frame(onBack) {
        Heading(stringResource(R.string.sign_in))
        Field(email, setEmail, stringResource(R.string.email), keyboard = KeyboardType.Email)
        Spacer(Modifier.height(12.dp))
        Field(password, { password = it }, stringResource(R.string.password), secret = true, last = true, onDone = { submit() })
        TextButton(onClick = onForgot, modifier = Modifier.padding(top = 4.dp)) { Text(stringResource(R.string.forgot_password), color = extra.subtle) }
        ErrorText(error)
        Spacer(Modifier.height(16.dp))
        PrimaryButton(stringResource(R.string.sign_in), Modifier.fillMaxWidth(), enabled = email.isNotBlank() && password.isNotBlank(), busy = busy, icon = Lc.Login) { submit() }
        TextButton(onClick = onSignUp, modifier = Modifier.fillMaxWidth().padding(top = 8.dp)) { Text(stringResource(R.string.no_account), color = MaterialTheme.colorScheme.onSurface) }
    }
}

@Composable
private fun SignUp(email: String, setEmail: (String) -> Unit, onBack: () -> Unit, onSignIn: () -> Unit, onResult: (JsonObject) -> Unit) {
    var name by rememberSaveable { mutableStateOf("") }
    var password by rememberSaveable { mutableStateOf("") }
    var busy by remember { mutableStateOf(false) }
    var error by remember { mutableStateOf("") }
    val scope = rememberCoroutineScope()
    val offline = stringResource(R.string.error_offline)
    val ready = email.contains("@") && password.length >= 8
    val submit = {
        if (ready && !busy) {
            busy = true; error = ""
            scope.launch {
                try {
                    onResult(Api.post("/api/auth/register", jsonOf("name" to name.trim(), "email" to email.trim(), "password" to password)))
                } catch (problem: ApiException) {
                    error = if (problem.status == 0) offline else problem.message ?: ""
                }
                busy = false
            }
        }
    }
    Frame(onBack) {
        Heading(stringResource(R.string.sign_up), stringResource(R.string.welcome_text))
        Field(name, { name = it }, stringResource(R.string.name), icon = Lc.Person)
        Spacer(Modifier.height(12.dp))
        Field(email, setEmail, stringResource(R.string.email), keyboard = KeyboardType.Email)
        Spacer(Modifier.height(12.dp))
        Field(password, { password = it }, stringResource(R.string.password), secret = true, last = true, onDone = { submit() }, supporting = stringResource(R.string.password_hint))
        ErrorText(error)
        Spacer(Modifier.height(16.dp))
        PrimaryButton(stringResource(R.string.sign_up), Modifier.fillMaxWidth(), enabled = ready, busy = busy, icon = Lc.PersonAdd) { submit() }
        Text(stringResource(R.string.terms_line), style = MaterialTheme.typography.bodySmall, color = extra.subtle, textAlign = TextAlign.Center, modifier = Modifier.fillMaxWidth().padding(top = 14.dp))
        TextButton(onClick = onSignIn, modifier = Modifier.fillMaxWidth().padding(top = 4.dp)) { Text(stringResource(R.string.have_account), color = MaterialTheme.colorScheme.onSurface) }
    }
}

@Composable
private fun CodeStep(
    title: String,
    text: String,
    digitsOnly: Boolean,
    onBack: () -> Unit,
    submit: suspend (String) -> JsonObject,
    resend: (suspend () -> Unit)?,
    onResult: (JsonObject) -> Unit,
) {
    var code by rememberSaveable { mutableStateOf("") }
    var busy by remember { mutableStateOf(false) }
    var error by remember { mutableStateOf("") }
    var note by remember { mutableStateOf("") }
    val scope = rememberCoroutineScope()
    val focus = remember { FocusRequester() }
    val sent = stringResource(R.string.code_sent)
    val offline = stringResource(R.string.error_offline)
    LaunchedEffect(Unit) { runCatching { focus.requestFocus() } }
    val go = {
        if (code.isNotBlank() && !busy) {
            busy = true; error = ""
            scope.launch {
                try {
                    onResult(submit(code.trim()))
                } catch (problem: ApiException) {
                    error = if (problem.status == 0) offline else problem.message ?: ""
                }
                busy = false
            }
        }
    }
    Frame(onBack) {
        Heading(title, text)
        Field(
            code,
            { value ->
                code = if (digitsOnly) value.filter { it.isDigit() }.take(6) else value.take(24)
                if (digitsOnly && code.length == 6) go()
            },
            stringResource(R.string.code),
            Modifier.focusRequester(focus),
            keyboard = if (digitsOnly) KeyboardType.NumberPassword else KeyboardType.Ascii,
            last = true,
            onDone = { go() },
        )
        ErrorText(error)
        if (note.isNotBlank()) Text(note, color = extra.success, style = MaterialTheme.typography.bodyMedium, modifier = Modifier.padding(top = 12.dp))
        Spacer(Modifier.height(16.dp))
        PrimaryButton(stringResource(R.string.continue_), Modifier.fillMaxWidth(), enabled = code.isNotBlank(), busy = busy, icon = Lc.ArrowForward) { go() }
        if (resend != null) {
            TextButton(
                onClick = { scope.launch { runCatching { resend() }.onSuccess { note = sent }.onFailure { error = it.message ?: "" } } },
                modifier = Modifier.fillMaxWidth().padding(top = 8.dp),
            ) { Text(stringResource(R.string.resend_code), color = MaterialTheme.colorScheme.onSurface) }
        }
    }
}

@Composable
private fun Forgot(email: String, setEmail: (String) -> Unit, onBack: () -> Unit) {
    var busy by remember { mutableStateOf(false) }
    var error by remember { mutableStateOf("") }
    var done by remember { mutableStateOf(false) }
    val scope = rememberCoroutineScope()
    Frame(onBack) {
        Heading(stringResource(R.string.reset_title), stringResource(R.string.reset_text))
        Field(email, setEmail, stringResource(R.string.email), keyboard = KeyboardType.Email, last = true)
        ErrorText(error)
        if (done) Text(stringResource(R.string.reset_sent), color = extra.success, style = MaterialTheme.typography.bodyMedium, modifier = Modifier.padding(top = 12.dp))
        Spacer(Modifier.height(16.dp))
        PrimaryButton(stringResource(R.string.send_link), Modifier.fillMaxWidth(), enabled = email.contains("@") && !done, busy = busy, icon = Lc.Send) {
            busy = true; error = ""
            scope.launch {
                try {
                    Api.post("/api/auth/forgot", jsonOf("email" to email.trim()))
                    done = true
                } catch (problem: ApiException) {
                    error = problem.message ?: ""
                }
                busy = false
            }
        }
    }
}

/**
 * Google's own sign-in button style: the official four-colour "G" on a neutral button
 * (white with a grey border in light mode, near-black in dark mode), as Google's branding rules ask.
 */
@Composable
private fun GoogleButton(text: String, modifier: Modifier, busy: Boolean, onClick: () -> Unit) {
    val dark = extra.dark
    val source = remember { androidx.compose.foundation.interaction.MutableInteractionSource() }
    Row(
        modifier
            .then(Modifier.pressScale(source))
            .height(52.dp)
            .clip(RoundedCornerShape(16.dp))
            .background(if (dark) androidx.compose.ui.graphics.Color(0xFF131314) else androidx.compose.ui.graphics.Color.White)
            .border(1.dp, if (dark) androidx.compose.ui.graphics.Color(0xFF8E918F) else androidx.compose.ui.graphics.Color(0xFF747775), RoundedCornerShape(16.dp))
            .clickable(interactionSource = source, indication = androidx.compose.material3.ripple(), enabled = !busy, onClick = onClick),
        horizontalArrangement = Arrangement.Center,
        verticalAlignment = Alignment.CenterVertically,
    ) {
        if (busy) {
            androidx.compose.material3.CircularProgressIndicator(Modifier.size(18.dp), strokeWidth = 2.dp, color = if (dark) androidx.compose.ui.graphics.Color(0xFFE3E3E3) else androidx.compose.ui.graphics.Color(0xFF1F1F1F))
        } else {
            Image(painterResource(R.drawable.br_google), null, Modifier.size(20.dp))
        }
        Spacer(Modifier.width(12.dp))
        Text(
            text,
            style = MaterialTheme.typography.labelLarge,
            color = if (dark) androidx.compose.ui.graphics.Color(0xFFE3E3E3) else androidx.compose.ui.graphics.Color(0xFF1F1F1F),
        )
    }
}
