package com.forkwiseai.app.voice

import android.app.Application
import android.content.Context
import android.content.Intent
import android.media.AudioManager
import android.os.Bundle
import android.speech.RecognitionListener
import android.speech.RecognizerIntent
import android.speech.SpeechRecognizer
import androidx.lifecycle.AndroidViewModel
import androidx.lifecycle.viewModelScope
import com.forkwiseai.app.data.Account
import com.forkwiseai.app.data.Api
import com.forkwiseai.app.data.ApiException
import com.forkwiseai.app.data.ChatSummary
import com.forkwiseai.app.data.bool
import com.forkwiseai.app.data.child
import com.forkwiseai.app.data.jsonOf
import com.forkwiseai.app.data.str
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.catch
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import java.util.Locale

enum class Phase { Starting, Listening, Hearing, Thinking, Speaking, Muted, Failed }

data class VoiceState(
    val phase: Phase = Phase.Starting,
    val level: Float = 0f,
    val heard: String = "",
    val reply: String = "",
    val chatId: String = "",
    val error: String = "",
)

/**
 * A spoken conversation. The microphone stays open; the reply is spoken sentence by sentence while it is
 * still being written; talking over Forkwise stops it at once and your new words are answered instead.
 */
class VoiceSession(application: Application) : AndroidViewModel(application) {
    private val _state = MutableStateFlow(VoiceState())
    val state: StateFlow<VoiceState> = _state
    private val context: Context get() = getApplication()
    private val speaker = Speaker(application)
    private val listener = Listener(viewModelScope)
    private var recognizer: SpeechRecognizer? = null
    private var deviceMode = false
    private var run: Job? = null
    private var runId = ""
    private var generation = 0
    private var audio: AudioManager? = null
    private var previousMode = AudioManager.MODE_NORMAL
    private var started = false
    /** Words already heard when the person paused and went on talking before any answer came. */
    private var carry = ""

    fun begin(chatId: String) {
        if (started) return
        started = true
        _state.update { it.copy(chatId = chatId) }
        viewModelScope.launch {
            val info = VoiceServer.load()
            deviceMode = !info.transcribe
            audio = context.getSystemService(Context.AUDIO_SERVICE) as AudioManager
            audio?.let {
                previousMode = it.mode
                // Communication mode turns on the phone's echo canceller for the speaker and microphone together.
                it.mode = AudioManager.MODE_IN_COMMUNICATION
                @Suppress("DEPRECATION")
                it.isSpeakerphoneOn = true
            }
            speaker.onFinished = {
                if (_state.value.phase == Phase.Speaking && run?.isActive != true) listen()
            }
            viewModelScope.launch { speaker.speaking.collect { listener.assistantSpeaking = it } }
            if (deviceMode) {
                startRecognizer()
            } else {
                listener.onLevel = { level -> _state.update { it.copy(level = level) } }
                listener.onSpeechStart = { viewModelScope.launch { interrupt(); _state.update { it.copy(phase = Phase.Hearing) } } }
                listener.onUtterance = { samples -> viewModelScope.launch { transcribe(samples) } }
                if (!listener.start()) {
                    deviceMode = true
                    startRecognizer()
                    return@launch
                }
                listen()
            }
        }
    }

    private fun listen() {
        if (_state.value.phase != Phase.Muted) _state.update { it.copy(phase = Phase.Listening) }
    }

    /** The person spoke over Forkwise: stop talking now, and drop the old answer. */
    private fun interrupt() {
        val speaking = speaker.speaking.value
        val thinking = run?.isActive == true
        if (!speaking && !thinking) return
        speaker.stop()
        if (thinking) {
            // No answer spoken yet: they were only pausing. Keep what they said and add the rest to it.
            if (!speaking && _state.value.reply.isBlank()) carry = _state.value.heard
            generation++
            run?.cancel()
            val id = runId
            if (id.isNotBlank()) viewModelScope.launch { runCatching { Api.post("/api/runs/$id/stop") } }
        }
    }

    private suspend fun transcribe(samples: ShortArray) {
        _state.update { it.copy(phase = Phase.Thinking) }
        val text = try {
            withContext(Dispatchers.IO) { Api.transcribe(wav(samples), "speech.wav", "audio/wav", Locale.getDefault().language) }
        } catch (problem: ApiException) {
            ""
        }
        if (text.isBlank() || text.length < 2) {
            listen()
            return
        }
        heard(text)
    }

    private fun heard(text: String) {
        val full = (carry + " " + text).trim()
        carry = ""
        _state.update { it.copy(heard = full, reply = "", phase = Phase.Thinking) }
        ask(full)
    }

    private fun ask(text: String) {
        val mine = ++generation
        run?.cancel()
        run = viewModelScope.launch {
            try {
                var chat = _state.value.chatId
                if (chat.isBlank()) {
                    val made = Api.post("/api/chats", jsonOf("kind" to "chat", "model" to Account.defaultModel(), "mode" to "auto")).child("chat")
                    chat = made.str("id")
                    Account.addChat(ChatSummary(chat, made.str("title"), "chat", false, true, false, "", System.currentTimeMillis() / 1000.0))
                    _state.update { it.copy(chatId = chat) }
                }
                // A run may still be going from a moment ago; stop it so this question is answered now.
                if (runId.isNotBlank()) runCatching { Api.post("/api/runs/$runId/stop") }
                val sent = Api.post("/api/chats/$chat/messages", jsonOf("content" to text, "model" to Account.defaultModel(), "mode" to "auto", "effort" to "low", "voice" to true))
                if (sent.bool("queued")) return@launch
                runId = sent.str("run_id")
                val splitter = SentenceSplitter()
                val reply = StringBuilder()
                Api.events(runId, 0).catch { }.collect { event ->
                    if (mine != generation) return@collect
                    when (event.str("type")) {
                        "text" -> {
                            val piece = event.str("text")
                            reply.append(piece)
                            _state.update { it.copy(reply = reply.toString()) }
                            splitter.push(piece).forEach { sentence ->
                                if (_state.value.phase != Phase.Muted) _state.update { it.copy(phase = Phase.Speaking) }
                                speaker.say(sentence)
                            }
                        }
                        "text_reset", "step" -> {
                            splitter.rest()
                            reply.clear()
                        }
                        "error" -> _state.update { it.copy(error = event.str("text")) }
                        "done" -> {
                            splitter.rest().takeIf { it.isNotBlank() }?.let { speaker.say(it) }
                        }
                    }
                }
            } catch (problem: ApiException) {
                _state.update { it.copy(error = problem.message ?: "", phase = Phase.Listening) }
            } finally {
                if (mine == generation && !speaker.speaking.value) listen()
                if (deviceMode && mine == generation) restartRecognizerSoon()
            }
        }
    }

    fun toggleMute() {
        val muted = _state.value.phase != Phase.Muted
        listener.muted = muted
        if (muted) {
            recognizer?.cancel()
            _state.update { it.copy(phase = Phase.Muted, level = 0f) }
        } else {
            _state.update { it.copy(phase = Phase.Listening) }
            if (deviceMode) startRecognizer()
        }
    }

    /** Tap the orb while it talks: stop and listen. */
    fun tapOrb() {
        if (speaker.speaking.value || run?.isActive == true) {
            interrupt()
            listen()
            if (deviceMode) startRecognizer()
        } else if (_state.value.phase == Phase.Muted) {
            toggleMute()
        }
    }

    // The phone's own recognizer, when the server has no speech-to-text. It listens between replies,
    // and also while Forkwise speaks so the person can still interrupt.
    private fun startRecognizer() {
        if (!SpeechRecognizer.isRecognitionAvailable(context)) {
            _state.update { it.copy(phase = Phase.Failed) }
            return
        }
        recognizer?.destroy()
        val created = SpeechRecognizer.createSpeechRecognizer(context)
        recognizer = created
        created.setRecognitionListener(object : RecognitionListener {
            override fun onReadyForSpeech(params: Bundle?) { if (_state.value.phase != Phase.Speaking && _state.value.phase != Phase.Thinking) listen() }
            override fun onBeginningOfSpeech() {
                interrupt()
                _state.update { it.copy(phase = Phase.Hearing) }
            }
            override fun onRmsChanged(rmsdB: Float) { _state.update { it.copy(level = ((rmsdB + 2f) / 12f).coerceIn(0f, 1f)) } }
            override fun onBufferReceived(buffer: ByteArray?) = Unit
            override fun onEndOfSpeech() = Unit
            override fun onError(error: Int) { restartRecognizerSoon() }
            override fun onResults(results: Bundle?) {
                val text = results?.getStringArrayList(SpeechRecognizer.RESULTS_RECOGNITION)?.firstOrNull().orEmpty()
                if (text.isNotBlank()) heard(text) else restartRecognizerSoon()
            }
            override fun onPartialResults(partialResults: Bundle?) {
                val text = partialResults?.getStringArrayList(SpeechRecognizer.RESULTS_RECOGNITION)?.firstOrNull().orEmpty()
                if (text.isNotBlank()) _state.update { it.copy(heard = text) }
            }
            override fun onEvent(eventType: Int, params: Bundle?) = Unit
        })
        val intent = Intent(RecognizerIntent.ACTION_RECOGNIZE_SPEECH)
            .putExtra(RecognizerIntent.EXTRA_LANGUAGE_MODEL, RecognizerIntent.LANGUAGE_MODEL_FREE_FORM)
            .putExtra(RecognizerIntent.EXTRA_LANGUAGE, Locale.getDefault().toLanguageTag())
            .putExtra(RecognizerIntent.EXTRA_PARTIAL_RESULTS, true)
            .putExtra(RecognizerIntent.EXTRA_SPEECH_INPUT_COMPLETE_SILENCE_LENGTH_MILLIS, 900L)
        runCatching { created.startListening(intent) }
    }

    private fun restartRecognizerSoon() {
        if (_state.value.phase == Phase.Muted) return
        viewModelScope.launch {
            kotlinx.coroutines.delay(250)
            if (_state.value.phase != Phase.Muted) startRecognizer()
        }
    }

    fun end() {
        generation++
        run?.cancel()
        speaker.stop()
        listener.stop()
        recognizer?.destroy()
        recognizer = null
        audio?.let {
            it.mode = previousMode
            @Suppress("DEPRECATION")
            it.isSpeakerphoneOn = false
        }
    }

    override fun onCleared() {
        end()
        speaker.release()
        super.onCleared()
    }
}

/** Reads one answer aloud from the chat screen. */
object ReadAloud {
    private var speaker: Speaker? = null

    fun say(context: Context, text: String) {
        val current = speaker ?: Speaker(context.applicationContext, call = false).also { speaker = it }
        if (current.speaking.value) {
            current.stop()
            return
        }
        kotlinx.coroutines.MainScope().launch {
            VoiceServer.load()
            SentenceSplitter().apply { push(text).forEach(current::say); current.say(rest()) }
        }
    }

    fun stop() {
        speaker?.stop()
    }
}

