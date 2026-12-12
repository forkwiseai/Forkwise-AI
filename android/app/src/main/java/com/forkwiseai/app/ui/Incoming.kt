package com.forkwiseai.app.ui

import android.net.Uri
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow

sealed class Arrival {
    data object NewChat : Arrival()
    data object Voice : Arrival()
    data class Shared(val text: String, val file: Uri?) : Arrival()
    data class GoogleCode(val code: String) : Arrival()
    data class GoogleError(val reason: String) : Arrival()
    data class OpenChat(val id: String) : Arrival()
}

/** What the app was opened with, waiting for the screen that handles it. */
object Incoming {
    private val _next = MutableStateFlow<Arrival?>(null)
    val next: StateFlow<Arrival?> = _next

    fun link(uri: Uri) {
        _next.value = when (uri.host) {
            "new" -> Arrival.NewChat
            "voice" -> Arrival.Voice
            "auth" -> uri.getQueryParameter("code")?.let { Arrival.GoogleCode(it) } ?: Arrival.GoogleError(uri.getQueryParameter("error").orEmpty())
            "chat" -> uri.lastPathSegment?.let { Arrival.OpenChat(it) }
            else -> null
        }
    }

    fun shared(text: String, file: Uri?) {
        if (text.isNotBlank() || file != null) _next.value = Arrival.Shared(text, file)
    }

    fun take(): Arrival? = _next.value.also { _next.value = null }
}
