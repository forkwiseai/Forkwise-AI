package com.forkwiseai.app.ui.components

import androidx.annotation.DrawableRes
import androidx.compose.runtime.Composable
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.res.vectorResource
import com.forkwiseai.app.R

data class Look(@DrawableRes val res: Int, val hue: Hue)

val Look.icon: ImageVector
    @Composable get() = ImageVector.vectorResource(res)

private val rules = listOf(
    listOf("video", "motion", "film", "animation") to Look(R.drawable.lc_clapperboard, Hue.Pink),
    listOf("music", "audio", "sound") to Look(R.drawable.lc_music, Hue.Pink),
    listOf("game") to Look(R.drawable.lc_gamepad_2, Hue.Violet),
    listOf("site", "web", "landing", "seo", "html", "frontend") to Look(R.drawable.lc_globe, Hue.Teal),
    listOf("app", "mobile", "android", "ios") to Look(R.drawable.lc_smartphone, Hue.Blue),
    listOf("design", "ui", "brand", "logo") to Look(R.drawable.lc_palette, Hue.Violet),
    listOf("slide", "deck", "present") to Look(R.drawable.lc_layers, Hue.Orange),
    listOf("image", "art", "draw", "illustr") to Look(R.drawable.lc_brush, Hue.Orange),
    listOf("research", "search", "news") to Look(R.drawable.lc_telescope, Hue.Teal),
    listOf("data", "chart", "analy", "sheet", "excel", "report") to Look(R.drawable.lc_chart_column, Hue.Green),
    listOf("database", "sql", "storage") to Look(R.drawable.lc_database, Hue.Slate),
    listOf("doc", "pdf", "word", "wiki", "learn") to Look(R.drawable.lc_book_open, Hue.Blue),
    listOf("write", "writing", "copy", "blog", "tone") to Look(R.drawable.lc_square_pen, Hue.Amber),
    listOf("market", "ads", "social", "campaign") to Look(R.drawable.lc_megaphone, Hue.Orange),
    listOf("shop", "store", "commerce", "sell") to Look(R.drawable.lc_shopping_bag, Hue.Green),
    listOf("pay", "billing", "invoice", "finance") to Look(R.drawable.lc_credit_card, Hue.Green),
    listOf("secur", "auth", "privacy", "audit") to Look(R.drawable.lc_shield_alert, Hue.Red),
    listOf("access") to Look(R.drawable.lc_pointer, Hue.Blue),
    listOf("translat", "language") to Look(R.drawable.lc_languages, Hue.Teal),
    listOf("mail", "email") to Look(R.drawable.lc_mail, Hue.Red),
    listOf("deploy", "server", "cloud", "ops") to Look(R.drawable.lc_cloud, Hue.Blue),
    listOf("think", "reason", "plan", "product") to Look(R.drawable.lc_brain, Hue.Violet),
    listOf("test") to Look(R.drawable.lc_list_checks, Hue.Green),
    listOf("science", "math", "physics") to Look(R.drawable.lc_flask_conical, Hue.Violet),
    listOf("code", "review", "git", "debug", "api") to Look(R.drawable.lc_code, Hue.Slate),
)

/** A fitting icon for a skill, plugin or automation, from its name and what it does. */
fun lookFor(vararg words: String, @DrawableRes fallback: Int = R.drawable.lc_sparkles): Look {
    val text = words.joinToString(" ").lowercase()
    for ((keys, look) in rules) if (keys.any { it in text }) return look
    return Look(fallback, Hue.of(words.firstOrNull().orEmpty()))
}

@DrawableRes
val PluginFallback: Int = R.drawable.lc_puzzle
