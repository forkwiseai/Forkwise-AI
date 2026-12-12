package com.forkwiseai.app.voice

import android.content.Context
import android.media.AudioAttributes
import android.media.MediaPlayer
import android.os.Build
import android.speech.tts.TextToSpeech
import android.speech.tts.UtteranceProgressListener
import com.forkwiseai.app.data.Api
import com.forkwiseai.app.data.ApiException
import com.forkwiseai.app.data.Prefs
import com.forkwiseai.app.data.bool
import com.forkwiseai.app.data.str
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.async
import kotlinx.coroutines.channels.Channel
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.launch
import kotlinx.coroutines.suspendCancellableCoroutine
import kotlinx.coroutines.withContext
import java.io.File
import java.util.Locale
import kotlin.coroutines.resume

/** What the server offers for voice. Without it, the phone's own speech engines are used. */
data class VoiceInfo(val transcribe: Boolean, val speak: Boolean, val voices: List<String>, val voice: String)

object VoiceServer {
    @Volatile
    var info: VoiceInfo? = null

    suspend fun load(): VoiceInfo {
        info?.let { return it }
        val loaded = try {
            val data = Api.get("/api/voice")
            VoiceInfo(data.bool("transcribe"), data.bool("speak"), (data["voices"] as? kotlinx.serialization.json.JsonArray)?.map { it.toString().trim('"') } ?: emptyList(), data.str("voice"))
        } catch (problem: ApiException) {
            VoiceInfo(false, false, emptyList(), "")
        }
        info = loaded
        return loaded
    }
}

/** Turns Markdown into something pleasant to hear: no symbols, no code, no long links. */
fun speakable(text: String): String {
    var out = text.replace(Regex("```[\\s\\S]*?(```|$)"), " ")
    out = out.replace(Regex("`([^`]*)`"), "$1")
    out = out.replace(Regex("!?\\[([^\\]]*)]\\([^)]*\\)"), "$1")
    out = out.replace(Regex("https?://\\S+"), " ")
    out = out.replace(Regex("(?m)^\\s*[#>|]+\\s*"), "")
    out = out.replace(Regex("(?m)^\\s*[-*+]\\s+"), "")
    out = out.replace(Regex("[*_~]{1,3}"), "")
    out = out.replace(Regex("\\|"), " ")
    return out.replace(Regex("\\s+"), " ").trim()
}

/** Splits streamed text into sentences as soon as each one is complete, so speech can start right away. */
class SentenceSplitter {
    private val buffer = StringBuilder()
    private var inCode = false

    fun push(text: String): List<String> {
        buffer.append(text)
        val ready = mutableListOf<String>()
        while (true) {
            val current = buffer.toString()
            val fence = current.indexOf("```")
            if (inCode) {
                if (fence < 0) return ready
                buffer.delete(0, fence + 3)
                inCode = false
                continue
            }
            val end = boundary(current, if (fence >= 0) fence else current.length)
            if (end < 0) {
                if (fence >= 0) {
                    val before = current.substring(0, fence)
                    if (before.isNotBlank()) ready.add(before)
                    buffer.delete(0, fence + 3)
                    inCode = true
                    continue
                }
                return ready
            }
            ready.add(current.substring(0, end))
            buffer.delete(0, end)
        }
    }

    fun rest(): String = if (inCode) "" else buffer.toString().also { buffer.clear() }

    private fun boundary(text: String, limit: Int): Int {
        for (index in 0 until limit) {
            val char = text[index]
            val next = text.getOrNull(index + 1)
            val ends = char in ".!?؟。！？\n" && (next == null || next == ' ' || next == '\n')
            if (ends && index >= 12 && index + 1 < text.length) return index + 1
            if (char == '\n' && index + 1 < text.length && text[index + 1] == '\n' && index > 0) return index + 2
        }
        return -1
    }
}

/**
 * Speaks one sentence after another. The next sentence is fetched while the current one plays,
 * so there are no gaps. stop() silences it at once (for interruptions).
 */
class Speaker(private val context: Context, private val call: Boolean = true) {
    private val usage get() = if (call) AudioAttributes.USAGE_VOICE_COMMUNICATION else AudioAttributes.USAGE_MEDIA
    private val scope = CoroutineScope(SupervisorJob() + Dispatchers.Main)
    private val queue = Channel<String>(Channel.UNLIMITED)
    private val _speaking = MutableStateFlow(false)
    val speaking: StateFlow<Boolean> = _speaking
    private var player: MediaPlayer? = null
    private var tts: TextToSpeech? = null
    private var ttsReady = false
    private var worker: Job? = null
    private var pending = 0
    var onFinished: (() -> Unit)? = null

    init {
        tts = TextToSpeech(context.applicationContext) { status -> ttsReady = status == TextToSpeech.SUCCESS }
        start()
    }

    private fun start() {
        worker = scope.launch {
            val waiting = ArrayDeque<String>()
            var prefetched: kotlinx.coroutines.Deferred<File?>? = null
            var prefetchedText = ""
            while (true) {
                if (waiting.isEmpty()) waiting.addLast(queue.receive())
                while (true) waiting.addLast(queue.tryReceive().getOrNull() ?: break)
                val clean = speakable(waiting.removeFirst())
                if (clean.isBlank()) {
                    pending--
                    finishIfIdle()
                    continue
                }
                _speaking.value = true
                if (VoiceServer.info?.speak == true) {
                    val file = if (prefetched != null && prefetchedText == clean) prefetched.await() else fetch(clean)
                    prefetched = null
                    // Fetch the next sentence while this one plays, so there is no pause between them.
                    while (true) waiting.addLast(queue.tryReceive().getOrNull() ?: break)
                    val next = waiting.firstOrNull()?.let(::speakable).orEmpty()
                    if (next.isNotBlank()) {
                        prefetchedText = next
                        prefetched = async(Dispatchers.IO) { fetch(next) }
                    }
                    if (file != null) play(file) else device(clean)
                } else {
                    device(clean)
                }
                pending--
                finishIfIdle()
            }
        }
    }

    private fun finishIfIdle() {
        if (pending <= 0) {
            pending = 0
            _speaking.value = false
            onFinished?.invoke()
        }
    }

    fun say(sentence: String) {
        if (sentence.isBlank()) return
        pending++
        queue.trySend(sentence)
    }

    fun stop() {
        worker?.cancel()
        while (queue.tryReceive().isSuccess) Unit
        pending = 0
        runCatching { player?.stop() }
        runCatching { player?.release() }
        player = null
        runCatching { tts?.stop() }
        _speaking.value = false
        start()
    }

    private suspend fun fetch(text: String): File? = withContext(Dispatchers.IO) {
        try {
            val bytes = Api.speak(text.take(3800), Prefs.voice)
            File.createTempFile("say", ".mp3", context.cacheDir).apply { writeBytes(bytes); deleteOnExit() }
        } catch (problem: Exception) {
            null
        }
    }

    private suspend fun play(file: File) = suspendCancellableCoroutine { continuation ->
        val media = MediaPlayer()
        player = media
        try {
            media.setAudioAttributes(AudioAttributes.Builder().setUsage(usage).setContentType(AudioAttributes.CONTENT_TYPE_SPEECH).build())
            media.setDataSource(file.absolutePath)
            media.setOnCompletionListener {
                file.delete()
                it.release()
                if (player === it) player = null
                if (continuation.isActive) continuation.resume(Unit)
            }
            media.setOnErrorListener { _, _, _ ->
                if (continuation.isActive) continuation.resume(Unit)
                true
            }
            media.prepare()
            if (Build.VERSION.SDK_INT >= 23) media.playbackParams = media.playbackParams.setSpeed(Prefs.voiceSpeed.coerceIn(0.6f, 2f))
            media.start()
        } catch (problem: Exception) {
            if (continuation.isActive) continuation.resume(Unit)
        }
        continuation.invokeOnCancellation { runCatching { media.stop(); media.release() } }
    }

    private suspend fun device(text: String) {
        val engine = tts ?: return
        if (!ttsReady) return
        suspendCancellableCoroutine { continuation ->
            engine.language = Locale.getDefault()
            engine.setSpeechRate(Prefs.voiceSpeed)
            engine.setAudioAttributes(AudioAttributes.Builder().setUsage(usage).setContentType(AudioAttributes.CONTENT_TYPE_SPEECH).build())
            val id = "u" + System.nanoTime()
            engine.setOnUtteranceProgressListener(object : UtteranceProgressListener() {
                override fun onStart(utteranceId: String?) = Unit
                override fun onDone(utteranceId: String?) {
                    if (utteranceId == id && continuation.isActive) continuation.resume(Unit)
                }
                @Deprecated("Deprecated in Java")
                override fun onError(utteranceId: String?) {
                    if (continuation.isActive) continuation.resume(Unit)
                }
                override fun onStop(utteranceId: String?, interrupted: Boolean) {
                    if (continuation.isActive) continuation.resume(Unit)
                }
            })
            engine.speak(text, TextToSpeech.QUEUE_ADD, null, id)
            continuation.invokeOnCancellation { engine.stop() }
        }
    }

    fun release() {
        stop()
        worker?.cancel()
        runCatching { tts?.shutdown() }
        tts = null
    }
}
