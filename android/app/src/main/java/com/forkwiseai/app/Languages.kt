package com.forkwiseai.app

import android.content.Context
import android.os.Build
import androidx.appcompat.app.AppCompatDelegate
import androidx.core.os.LocaleListCompat
import com.forkwiseai.app.data.Prefs

data class Language(val tag: String, val name: String)

/** The app follows the phone's language; English when the phone's is not one of these. */
object Languages {
    val all = listOf(
        Language("", ""),
        Language("en", "English"),
        Language("fa", "فارسی"),
        Language("ar", "العربية"),
        Language("tr", "Türkçe"),
        Language("es", "Español"),
        Language("fr", "Français"),
        Language("de", "Deutsch"),
        Language("ru", "Русский"),
        Language("pt", "Português"),
        Language("hi", "हिन्दी"),
        Language("zh", "中文"),
    )

    const val MYKET = "ir.mservices.market"

    fun current(): String = AppCompatDelegate.getApplicationLocales().toLanguageTags().substringBefore(',').substringBefore('-')

    fun set(tag: String) {
        Prefs.languageChosen = true
        AppCompatDelegate.setApplicationLocales(if (tag.isEmpty()) LocaleListCompat.getEmptyLocaleList() else LocaleListCompat.forLanguageTags(tag))
    }

    fun installedFromMyket(context: Context): Boolean = installer(context) == MYKET

    fun installer(context: Context): String = try {
        if (Build.VERSION.SDK_INT >= 30) context.packageManager.getInstallSourceInfo(context.packageName).installingPackageName ?: ""
        else @Suppress("DEPRECATION") context.packageManager.getInstallerPackageName(context.packageName) ?: ""
    } catch (problem: Exception) {
        ""
    }

    /** Installed from Myket: the first launch opens in Persian (the user can change it in Settings). */
    fun applyFirstRunDefault(context: Context) {
        if (Prefs.languageChosen) return
        if (installedFromMyket(context) && AppCompatDelegate.getApplicationLocales().isEmpty) {
            Prefs.languageChosen = true
            AppCompatDelegate.setApplicationLocales(LocaleListCompat.forLanguageTags("fa"))
        }
    }
}
