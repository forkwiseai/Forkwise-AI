package com.forkwiseai.app.voice

import android.annotation.SuppressLint
import android.media.AudioFormat
import android.media.AudioRecord
import android.media.MediaRecorder
import android.media.audiofx.AcousticEchoCanceler
import android.media.audiofx.AutomaticGainControl
import android.media.audiofx.NoiseSuppressor
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.isActive
import kotlinx.coroutines.launch
import java.io.ByteArrayOutputStream
import java.nio.ByteBuffer
import java.nio.ByteOrder
import kotlin.math.max
import kotlin.math.sqrt

/**
 * Keeps the microphone open for the whole conversation and finds where speech starts and ends.
 *
 * The platform echo canceller removes Forkwise's own voice from the microphone. On top of that, while
 * Forkwise is speaking the bar for "the person started talking" is raised, so its voice leaking through
 * does not count as an interruption, while a real interruption still stops it within a fraction of a second.
 */
class Listener(private val scope: CoroutineScope) {
    companion object {
        const val RATE = 16000
        private const val FRAME_MS = 20
        private const val FRAME = RATE * FRAME_MS / 1000
    }

    /** Microphone level, 0..1, for the animation. */
    var onLevel: (Float) -> Unit = {}
    /** The person started speaking (used to interrupt). */
    var onSpeechStart: () -> Unit = {}
    /** One finished utterance as 16-bit mono PCM. */
    var onUtterance: (ShortArray) -> Unit = {}
    /** Set by the session: true while Forkwise talks. */
    @Volatile
    var assistantSpeaking = false
    @Volatile
    var muted = false
    /** How long a pause ends a turn. People pause mid-sentence; a short pause must not cut them off. */
    @Volatile
    var endPauseMs = 850

    private var job: Job? = null
    private var record: AudioRecord? = null
    private val effects = mutableListOf<android.media.audiofx.AudioEffect>()

    @SuppressLint("MissingPermission")
    fun start(): Boolean {
        if (job?.isActive == true) return true
        val minimum = AudioRecord.getMinBufferSize(RATE, AudioFormat.CHANNEL_IN_MONO, AudioFormat.ENCODING_PCM_16BIT)
        val recorder = try {
            AudioRecord(MediaRecorder.AudioSource.VOICE_COMMUNICATION, RATE, AudioFormat.CHANNEL_IN_MONO, AudioFormat.ENCODING_PCM_16BIT, max(minimum, FRAME * 2 * 8))
        } catch (problem: Exception) {
            return false
        }
        if (recorder.state != AudioRecord.STATE_INITIALIZED) {
            recorder.release()
            return false
        }
        val session = recorder.audioSessionId
        if (AcousticEchoCanceler.isAvailable()) AcousticEchoCanceler.create(session)?.let { it.enabled = true; effects.add(it) }
        if (NoiseSuppressor.isAvailable()) NoiseSuppressor.create(session)?.let { it.enabled = true; effects.add(it) }
        if (AutomaticGainControl.isAvailable()) AutomaticGainControl.create(session)?.let { it.enabled = true; effects.add(it) }
        record = recorder
        recorder.startRecording()
        job = scope.launch(Dispatchers.IO) { loop(recorder) }
        return true
    }

    private fun loop(recorder: AudioRecord) {
        val frame = ShortArray(FRAME)
        val speech = ShortArrayBuilder()
        val preroll = ArrayDeque<ShortArray>()
        var floor = 300.0
        var voicedRun = 0
        var silentMs = 0
        var inSpeech = false
        var speechMs = 0
        while (scope.isActive && job?.isActive != false) {
            val read = recorder.read(frame, 0, FRAME)
            if (read <= 0) continue
            if (muted) {
                onLevel(0f)
                inSpeech = false; voicedRun = 0; speech.clear(); preroll.clear()
                continue
            }
            var sum = 0.0
            for (index in 0 until read) sum += frame[index].toDouble() * frame[index]
            val rms = sqrt(sum / read)
            onLevel((rms / 3000.0).toFloat().coerceIn(0f, 1f))
            // The noise floor follows the room slowly, and only while nobody is speaking.
            if (!inSpeech && !assistantSpeaking) floor = floor * 0.97 + rms * 0.03
            val factor = if (assistantSpeaking) 4.2 else 2.6
            val threshold = max(floor * factor, if (assistantSpeaking) 900.0 else 420.0)
            val voiced = rms > threshold
            val copy = frame.copyOf(read)
            if (!inSpeech) {
                preroll.addLast(copy)
                if (preroll.size > 15) preroll.removeFirst()
                voicedRun = if (voiced) voicedRun + 1 else max(0, voicedRun - 1)
                // About 160 ms of voice (240 ms while Forkwise talks) starts a turn.
                if (voicedRun >= if (assistantSpeaking) 12 else 8) {
                    inSpeech = true
                    silentMs = 0
                    speechMs = preroll.size * FRAME_MS
                    preroll.forEach { speech.add(it) }
                    preroll.clear()
                    onSpeechStart()
                }
            } else {
                speech.add(copy)
                speechMs += FRAME_MS
                silentMs = if (voiced) 0 else silentMs + FRAME_MS
                val longEnough = speechMs > 60_000
                if (silentMs >= endPauseMs || longEnough) {
                    inSpeech = false
                    voicedRun = 0
                    val audio = speech.build()
                    speech.clear()
                    if (speechMs - silentMs >= 350) onUtterance(audio)
                }
            }
        }
    }

    fun stop() {
        job?.cancel()
        job = null
        runCatching { record?.stop() }
        runCatching { record?.release() }
        record = null
        effects.forEach { runCatching { it.release() } }
        effects.clear()
    }
}

private class ShortArrayBuilder {
    private val parts = mutableListOf<ShortArray>()
    fun add(part: ShortArray) { parts.add(part) }
    fun clear() = parts.clear()
    fun build(): ShortArray {
        val out = ShortArray(parts.sumOf { it.size })
        var at = 0
        parts.forEach { it.copyInto(out, at); at += it.size }
        return out
    }
}

/** 16-bit mono PCM as a WAV file. */
fun wav(samples: ShortArray, rate: Int = Listener.RATE): ByteArray {
    val data = ByteBuffer.allocate(samples.size * 2).order(ByteOrder.LITTLE_ENDIAN)
    samples.forEach { data.putShort(it) }
    val body = data.array()
    val header = ByteBuffer.allocate(44).order(ByteOrder.LITTLE_ENDIAN)
    header.put("RIFF".toByteArray()).putInt(36 + body.size).put("WAVE".toByteArray())
    header.put("fmt ".toByteArray()).putInt(16).putShort(1).putShort(1).putInt(rate).putInt(rate * 2).putShort(2).putShort(16)
    header.put("data".toByteArray()).putInt(body.size)
    return ByteArrayOutputStream().apply { write(header.array()); write(body) }.toByteArray()
}
