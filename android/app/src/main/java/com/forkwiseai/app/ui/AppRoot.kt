package com.forkwiseai.app.ui

import androidx.compose.animation.AnimatedContent
import androidx.compose.animation.core.tween
import androidx.compose.animation.fadeIn
import androidx.compose.animation.fadeOut
import androidx.compose.animation.slideInHorizontally
import androidx.compose.animation.slideOutHorizontally
import androidx.compose.animation.togetherWith
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.imePadding
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.padding
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Snackbar
import androidx.compose.material3.SnackbarHost
import androidx.compose.material3.SnackbarHostState
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.remember
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import androidx.navigation.NavHostController
import androidx.navigation.NavType
import androidx.navigation.compose.NavHost
import androidx.navigation.compose.composable
import androidx.navigation.compose.rememberNavController
import androidx.navigation.navArgument
import com.forkwiseai.app.data.Account
import com.forkwiseai.app.data.Gate
import com.forkwiseai.app.ui.auth.AuthFlow
import com.forkwiseai.app.ui.home.HomeScreen
import com.forkwiseai.app.ui.more.AboutScreen
import com.forkwiseai.app.ui.more.AutomationsScreen
import com.forkwiseai.app.ui.more.CreationsScreen
import com.forkwiseai.app.ui.more.LicensesScreen
import com.forkwiseai.app.ui.more.PluginsScreen
import com.forkwiseai.app.ui.more.ProjectScreen
import com.forkwiseai.app.ui.more.ProjectsScreen
import com.forkwiseai.app.ui.more.SkillsScreen
import com.forkwiseai.app.ui.settings.AppearanceScreen
import com.forkwiseai.app.ui.settings.ConnectionsScreen
import com.forkwiseai.app.ui.settings.KeysScreen
import com.forkwiseai.app.ui.settings.LanguageScreen
import com.forkwiseai.app.ui.settings.PersonalizeScreen
import com.forkwiseai.app.ui.settings.ProfileScreen
import com.forkwiseai.app.ui.settings.SecretsScreen
import com.forkwiseai.app.ui.settings.SecurityScreen
import com.forkwiseai.app.ui.settings.SettingsScreen
import com.forkwiseai.app.ui.settings.UsageScreen
import com.forkwiseai.app.ui.settings.VoiceSettingsScreen
import com.forkwiseai.app.ui.voice.VoiceScreen

object Routes {
    const val HOME = "home?chat={chat}&project={project}"
    fun home(chat: String = "", project: String = "") = "home?chat=$chat&project=$project"
    const val VOICE = "voice?chat={chat}"
    fun voice(chat: String = "") = "voice?chat=$chat"
    const val SETTINGS = "settings"
    const val PROFILE = "settings/profile"
    const val SECURITY = "settings/security"
    const val USAGE = "settings/usage"
    const val PERSONALIZE = "settings/personalize"
    const val VOICE_SETTINGS = "settings/voice"
    const val APPEARANCE = "settings/appearance"
    const val LANGUAGE = "settings/language"
    const val KEYS = "settings/keys"
    const val SECRETS = "settings/secrets"
    const val CONNECTIONS = "settings/connections"
    const val ABOUT = "about"
    const val LICENSES = "about/licenses"
    const val PROJECTS = "projects"
    const val PROJECT = "projects/{id}"
    fun project(id: String) = "projects/$id"
    const val SKILLS = "skills"
    const val PLUGINS = "plugins"
    const val AUTOMATIONS = "automations"
    const val CREATIONS = "creations"
}

@Composable
fun AppRoot() {
    val gate by Account.gate.collectAsStateWithLifecycle()
    val snackbar = remember { SnackbarHostState() }
    LaunchedEffect(Unit) {
        Toasts.flow.collect { snackbar.showSnackbar(it) }
    }
    Box(Modifier.fillMaxSize().background(MaterialTheme.colorScheme.background)) {
        AnimatedContent(gate, transitionSpec = { fadeIn(tween(260)) togetherWith fadeOut(tween(200)) }, label = "gate") { state ->
            when (state) {
                Gate.Checking -> Box(Modifier.fillMaxSize())
                Gate.SignedOut -> AuthFlow()
                Gate.SignedIn -> SignedIn()
            }
        }
        SnackbarHost(snackbar, Modifier.align(Alignment.BottomCenter).navigationBarsPadding().imePadding().padding(bottom = 88.dp)) { data ->
            Snackbar(
                containerColor = MaterialTheme.colorScheme.inverseSurface,
                contentColor = MaterialTheme.colorScheme.inverseOnSurface,
                shape = MaterialTheme.shapes.medium,
            ) { Text(data.visuals.message) }
        }
    }
}

@Composable
private fun SignedIn() {
    val nav = rememberNavController()
    LaunchedEffect(Unit) {
        Account.loadChats()
    }
    val incoming by Incoming.next.collectAsStateWithLifecycle()
    LaunchedEffect(incoming) {
        when (val arrival = incoming) {
            is Arrival.Voice -> { Incoming.take(); nav.navigate(Routes.voice()) }
            is Arrival.OpenChat -> { Incoming.take(); nav.navigate(Routes.home(arrival.id)) { popUpTo(0) } }
            is Arrival.NewChat -> { Incoming.take(); nav.navigate(Routes.home()) { popUpTo(0) } }
            else -> Unit
        }
    }
    Graph(nav)
}

@Composable
private fun Graph(nav: NavHostController) {
    val enter = slideInHorizontally(tween(280)) { it / 4 } + fadeIn(tween(280))
    val exit = fadeOut(tween(180))
    val popEnter = fadeIn(tween(220))
    val popExit = slideOutHorizontally(tween(260)) { it / 4 } + fadeOut(tween(220))
    val back: () -> Unit = { nav.popBackStack() }
    val go: (String) -> Unit = { nav.navigate(it) { launchSingleTop = true } }
    NavHost(
        nav,
        startDestination = Routes.HOME,
        enterTransition = { enter },
        exitTransition = { exit },
        popEnterTransition = { popEnter },
        popExitTransition = { popExit },
    ) {
        composable(
            Routes.HOME,
            arguments = listOf(
                navArgument("chat") { type = NavType.StringType; defaultValue = "" },
                navArgument("project") { type = NavType.StringType; defaultValue = "" },
            ),
            enterTransition = { fadeIn(tween(200)) },
            exitTransition = { fadeOut(tween(160)) },
        ) { entry ->
            HomeScreen(
                startChat = entry.arguments?.getString("chat").orEmpty(),
                startProject = entry.arguments?.getString("project").orEmpty(),
                go = go,
                openChat = { id -> nav.navigate(Routes.home(id)) { popUpTo(0) } },
            )
        }
        composable(Routes.VOICE, arguments = listOf(navArgument("chat") { type = NavType.StringType; defaultValue = "" })) { entry ->
            VoiceScreen(entry.arguments?.getString("chat").orEmpty(), onClose = back, openChat = { id -> nav.navigate(Routes.home(id)) { popUpTo(0) } })
        }
        composable(Routes.SETTINGS) { SettingsScreen(back, go) }
        composable(Routes.PROFILE) { ProfileScreen(back) }
        composable(Routes.SECURITY) { SecurityScreen(back) }
        composable(Routes.USAGE) { UsageScreen(back) }
        composable(Routes.PERSONALIZE) { PersonalizeScreen(back) }
        composable(Routes.VOICE_SETTINGS) { VoiceSettingsScreen(back) }
        composable(Routes.APPEARANCE) { AppearanceScreen(back) }
        composable(Routes.LANGUAGE) { LanguageScreen(back) }
        composable(Routes.KEYS) { KeysScreen(back) }
        composable(Routes.SECRETS) { SecretsScreen(back) }
        composable(Routes.CONNECTIONS) { ConnectionsScreen(back) }
        composable(Routes.ABOUT) { AboutScreen(back, go) }
        composable(Routes.LICENSES) { LicensesScreen(back) }
        composable(Routes.PROJECTS) { ProjectsScreen(back, go) }
        composable(Routes.PROJECT, arguments = listOf(navArgument("id") { type = NavType.StringType })) { entry ->
            ProjectScreen(
                entry.arguments?.getString("id").orEmpty(),
                back,
                openChat = { id -> nav.navigate(Routes.home(id)) { popUpTo(0) } },
                newChat = { project -> nav.navigate(Routes.home(project = project)) { popUpTo(0) } },
            )
        }
        composable(Routes.SKILLS) { SkillsScreen(back) }
        composable(Routes.PLUGINS) { PluginsScreen(back) }
        composable(Routes.AUTOMATIONS) { AutomationsScreen(back) }
        composable(Routes.CREATIONS) { CreationsScreen(back) }
    }
}
