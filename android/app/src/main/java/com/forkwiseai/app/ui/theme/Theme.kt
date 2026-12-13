package com.forkwiseai.app.ui.theme

import androidx.compose.foundation.isSystemInDarkTheme
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.ColorScheme
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Shapes
import androidx.compose.material3.Typography
import androidx.compose.material3.darkColorScheme
import androidx.compose.material3.lightColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.runtime.CompositionLocalProvider
import androidx.compose.runtime.Immutable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.staticCompositionLocalOf
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalConfiguration
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.font.Font
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.Density
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import com.forkwiseai.app.R
import com.forkwiseai.app.data.Prefs

@Immutable
data class Extra(
    val accent: Color,
    val success: Color,
    val warning: Color,
    val danger: Color,
    val subtle: Color,
    val faint: Color,
    val codeBackground: Color,
    val userBubble: Color,
    val dark: Boolean,
)

val LocalExtra = staticCompositionLocalOf {
    Extra(Color(0xFF4B8EE8), Color(0xFF3FA772), Color(0xFFD9A03C), Color(0xFFE5645E), Color.Gray, Color.LightGray, Color.DarkGray, Color.DarkGray, true)
}

private val Dark = darkColorScheme(
    primary = Color(0xFFECEAE4),
    onPrimary = Color(0xFF151413),
    primaryContainer = Color(0xFF2B2A27),
    onPrimaryContainer = Color(0xFFECEAE4),
    secondary = Color(0xFFB9B6AE),
    onSecondary = Color(0xFF151413),
    secondaryContainer = Color(0xFF2B2A27),
    onSecondaryContainer = Color(0xFFECEAE4),
    tertiary = Color(0xFF6EA6F0),
    background = Color(0xFF121211),
    onBackground = Color(0xFFECEAE4),
    surface = Color(0xFF121211),
    onSurface = Color(0xFFECEAE4),
    surfaceVariant = Color(0xFF22211F),
    onSurfaceVariant = Color(0xFFA6A39B),
    surfaceContainerLowest = Color(0xFF0F0F0E),
    surfaceContainerLow = Color(0xFF1A1A18),
    surfaceContainer = Color(0xFF1E1E1C),
    surfaceContainerHigh = Color(0xFF252523),
    surfaceContainerHighest = Color(0xFF2E2E2B),
    outline = Color(0xFF363532),
    outlineVariant = Color(0xFF262624),
    error = Color(0xFFEF7A72),
    onError = Color(0xFF1A0605),
    inverseSurface = Color(0xFFECEAE4),
    inverseOnSurface = Color(0xFF151413),
    scrim = Color(0xCC000000),
)

private val Light = lightColorScheme(
    primary = Color(0xFF1B1A17),
    onPrimary = Color(0xFFFAF9F6),
    primaryContainer = Color(0xFFEDEBE5),
    onPrimaryContainer = Color(0xFF1B1A17),
    secondary = Color(0xFF55534D),
    onSecondary = Color(0xFFFAF9F6),
    secondaryContainer = Color(0xFFEDEBE5),
    onSecondaryContainer = Color(0xFF1B1A17),
    tertiary = Color(0xFF2E6FCB),
    background = Color(0xFFF8F7F3),
    onBackground = Color(0xFF1B1A17),
    surface = Color(0xFFF8F7F3),
    onSurface = Color(0xFF1B1A17),
    surfaceVariant = Color(0xFFEDEBE5),
    onSurfaceVariant = Color(0xFF6A675F),
    surfaceContainerLowest = Color(0xFFFFFFFF),
    surfaceContainerLow = Color(0xFFF3F2EE),
    surfaceContainer = Color(0xFFEFEEE9),
    surfaceContainerHigh = Color(0xFFE9E7E1),
    surfaceContainerHighest = Color(0xFFE2E0D9),
    outline = Color(0xFFD8D5CD),
    outlineVariant = Color(0xFFE6E3DC),
    error = Color(0xFFC9423A),
    onError = Color(0xFFFFFFFF),
    inverseSurface = Color(0xFF1B1A17),
    inverseOnSurface = Color(0xFFFAF9F6),
    scrim = Color(0x99000000),
)

/** Inter for Latin scripts: clean and even, made for screens. Persian and Arabic use Vazirmatn. */
private val Inter = FontFamily(
    Font(R.font.inter_regular, FontWeight.Normal),
    Font(R.font.inter_medium, FontWeight.Medium),
    Font(R.font.inter_semibold, FontWeight.SemiBold),
)

private val Vazirmatn = FontFamily(
    Font(R.font.vazirmatn_regular, FontWeight.Normal),
    Font(R.font.vazirmatn_medium, FontWeight.Medium),
    Font(R.font.vazirmatn_semibold, FontWeight.SemiBold),
)

fun typography(family: FontFamily): Typography {
    val base = Typography()
    fun TextStyle.f() = copy(fontFamily = family)
    return Typography(
        displayLarge = base.displayLarge.f(), displayMedium = base.displayMedium.f(), displaySmall = base.displaySmall.f(),
        headlineLarge = base.headlineLarge.f().copy(fontWeight = FontWeight.SemiBold, letterSpacing = (-0.4).sp),
        headlineMedium = base.headlineMedium.f().copy(fontWeight = FontWeight.SemiBold, fontSize = 27.sp, lineHeight = 34.sp, letterSpacing = (-0.6).sp),
        headlineSmall = base.headlineSmall.f().copy(fontWeight = FontWeight.SemiBold, letterSpacing = (-0.2).sp),
        titleLarge = base.titleLarge.f().copy(fontWeight = FontWeight.SemiBold, letterSpacing = (-0.1).sp),
        titleMedium = base.titleMedium.f().copy(fontWeight = FontWeight.SemiBold, fontSize = 16.sp, letterSpacing = (-0.1).sp),
        titleSmall = base.titleSmall.f().copy(fontWeight = FontWeight.Medium),
        bodyLarge = base.bodyLarge.f().copy(fontSize = 16.sp, lineHeight = 25.sp, letterSpacing = 0.sp),
        bodyMedium = base.bodyMedium.f().copy(fontSize = 14.5.sp, lineHeight = 21.sp),
        bodySmall = base.bodySmall.f().copy(fontSize = 12.5.sp, lineHeight = 17.sp),
        labelLarge = base.labelLarge.f().copy(fontWeight = FontWeight.Medium, fontSize = 14.5.sp),
        labelMedium = base.labelMedium.f(),
        labelSmall = base.labelSmall.f(),
    )
}

@Composable
fun ForkwiseTheme(content: @Composable () -> Unit) {
    val choice by Prefs.theme.collectAsStateWithLifecycle()
    val scale by Prefs.textScale.collectAsStateWithLifecycle()
    val dark = when (choice) {
        "dark" -> true
        "light" -> false
        else -> isSystemInDarkTheme()
    }
    val colors: ColorScheme = if (dark) Dark else Light
    val language = LocalConfiguration.current.locales[0].language
    val family = if (language == "fa" || language == "ar" || language == "ur") Vazirmatn else if (language in listOf("zh", "ja", "ko", "hi")) FontFamily.Default else Inter
    val extra = if (dark) {
        Extra(Color(0xFF6EA6F0), Color(0xFF55C08A), Color(0xFFE2B15A), Color(0xFFEF7A72), Color(0xFFA6A39B), Color(0xFF6D6A63), Color(0xFF191918), Color(0xFF272725), true)
    } else {
        Extra(Color(0xFF2E6FCB), Color(0xFF23885A), Color(0xFFB07A12), Color(0xFFC9423A), Color(0xFF6A675F), Color(0xFF9B988F), Color(0xFFF1EFEA), Color(0xFFEDEBE5), false)
    }
    val density = LocalDensity.current
    CompositionLocalProvider(LocalExtra provides extra, LocalDensity provides Density(density.density, density.fontScale * scale)) {
        MaterialTheme(
            colorScheme = colors,
            typography = typography(family),
            shapes = Shapes(
                extraSmall = RoundedCornerShape(6.dp),
                small = RoundedCornerShape(10.dp),
                medium = RoundedCornerShape(14.dp),
                large = RoundedCornerShape(20.dp),
                extraLarge = RoundedCornerShape(28.dp),
            ),
        ) {
            // Text outside a Surface takes this colour, so it stays readable in dark mode.
            CompositionLocalProvider(androidx.compose.material3.LocalContentColor provides colors.onBackground, content = content)
        }
    }
}

val extra: Extra
    @Composable get() = LocalExtra.current
