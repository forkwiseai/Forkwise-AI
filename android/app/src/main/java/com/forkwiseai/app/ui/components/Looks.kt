package com.forkwiseai.app.ui.components

import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.rounded.AutoAwesome
import androidx.compose.material.icons.rounded.BarChart
import androidx.compose.material.icons.rounded.Brush
import androidx.compose.material.icons.rounded.Campaign
import androidx.compose.material.icons.rounded.Code
import androidx.compose.material.icons.rounded.Description
import androidx.compose.material.icons.rounded.Extension
import androidx.compose.material.icons.rounded.Language
import androidx.compose.material.icons.rounded.Movie
import androidx.compose.material.icons.rounded.MusicNote
import androidx.compose.material.icons.rounded.Palette
import androidx.compose.material.icons.rounded.PhoneAndroid
import androidx.compose.material.icons.rounded.Science
import androidx.compose.material.icons.rounded.Security
import androidx.compose.material.icons.rounded.ShoppingBag
import androidx.compose.material.icons.rounded.SportsEsports
import androidx.compose.material.icons.rounded.Storage
import androidx.compose.material.icons.rounded.TravelExplore
import androidx.compose.material.icons.rounded.Translate
import androidx.compose.material.icons.rounded.EditNote
import androidx.compose.material.icons.rounded.Email
import androidx.compose.material.icons.rounded.Cloud
import androidx.compose.material.icons.rounded.Payments
import androidx.compose.ui.graphics.vector.ImageVector

data class Look(val icon: ImageVector, val hue: Hue)

private val rules = listOf(
    listOf("video", "motion", "film", "animation") to Look(Icons.Rounded.Movie, Hue.Pink),
    listOf("music", "audio", "sound", "voice") to Look(Icons.Rounded.MusicNote, Hue.Pink),
    listOf("game") to Look(Icons.Rounded.SportsEsports, Hue.Violet),
    listOf("site", "web", "landing", "seo", "html") to Look(Icons.Rounded.Language, Hue.Teal),
    listOf("app", "mobile", "android", "ios") to Look(Icons.Rounded.PhoneAndroid, Hue.Blue),
    listOf("design", "ui", "brand", "logo") to Look(Icons.Rounded.Palette, Hue.Violet),
    listOf("image", "art", "draw", "illustr") to Look(Icons.Rounded.Brush, Hue.Orange),
    listOf("research", "search", "news") to Look(Icons.Rounded.TravelExplore, Hue.Teal),
    listOf("data", "chart", "analy", "sheet", "excel", "report") to Look(Icons.Rounded.BarChart, Hue.Green),
    listOf("database", "sql", "storage") to Look(Icons.Rounded.Storage, Hue.Slate),
    listOf("doc", "pdf", "word", "slide", "deck") to Look(Icons.Rounded.Description, Hue.Blue),
    listOf("write", "writing", "copy", "blog", "voice", "tone") to Look(Icons.Rounded.EditNote, Hue.Amber),
    listOf("market", "ads", "social", "campaign") to Look(Icons.Rounded.Campaign, Hue.Orange),
    listOf("shop", "store", "commerce", "sell") to Look(Icons.Rounded.ShoppingBag, Hue.Green),
    listOf("pay", "billing", "invoice", "finance") to Look(Icons.Rounded.Payments, Hue.Green),
    listOf("secur", "auth", "privacy") to Look(Icons.Rounded.Security, Hue.Red),
    listOf("translat", "language") to Look(Icons.Rounded.Translate, Hue.Teal),
    listOf("mail", "gmail", "email") to Look(Icons.Rounded.Email, Hue.Red),
    listOf("deploy", "server", "cloud", "ops") to Look(Icons.Rounded.Cloud, Hue.Blue),
    listOf("science", "math", "physics") to Look(Icons.Rounded.Science, Hue.Violet),
    listOf("code", "github", "git", "test", "debug", "api") to Look(Icons.Rounded.Code, Hue.Slate),
)

/** A fitting icon and colour for a skill or plugin, from its name and what it does. */
fun lookFor(vararg words: String, fallback: ImageVector = Icons.Rounded.AutoAwesome): Look {
    val text = words.joinToString(" ").lowercase()
    for ((keys, look) in rules) if (keys.any { it in text }) return look
    return Look(fallback, Hue.of(words.firstOrNull().orEmpty()))
}

val PluginFallback: ImageVector = Icons.Rounded.Extension
