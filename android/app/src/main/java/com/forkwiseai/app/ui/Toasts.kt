package com.forkwiseai.app.ui

import kotlinx.coroutines.channels.BufferOverflow
import kotlinx.coroutines.flow.MutableSharedFlow
import kotlinx.coroutines.flow.SharedFlow

/** Short messages shown at the bottom of any screen. */
object Toasts {
    private val _flow = MutableSharedFlow<String>(extraBufferCapacity = 4, onBufferOverflow = BufferOverflow.DROP_OLDEST)
    val flow: SharedFlow<String> = _flow
    fun show(text: String) {
        _flow.tryEmit(text)
    }
}
