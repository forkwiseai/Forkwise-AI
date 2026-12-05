"""Voices for Forkwise Motion and Draw: Gemini (Google AI Studio), ElevenLabs, OpenAI and Edge, with word timings.

Every provider returns the audio file and the start and end of every word, because scenes move on the words.
ElevenLabs gives exact timings; Edge gives word boundaries; for Gemini and OpenAI the words are aligned to the
real recording (faster-whisper when it is installed, otherwise the pauses in the audio).

Keys come from the user's secrets, which the sandbox exposes as environment variables:
GEMINI_API_KEY (or GOOGLE_API_KEY), ELEVENLABS_API_KEY, OPENAI_API_KEY (+ OPENAI_BASE_URL).
"""
import base64
import json
import os
import re
import subprocess
from pathlib import Path

GEMINI_VOICES = {"zephyr", "puck", "charon", "kore", "fenrir", "leda", "orus", "aoede", "callirrhoe", "autonoe", "enceladus", "iapetus",
                 "umbriel", "algieba", "despina", "erinome", "algenib", "rasalgethi", "laomedeia", "achernar", "alnilam", "schedar",
                 "gacrux", "pulcherrima", "achird", "zubenelgenubi", "vindemiatrix", "sadachbia", "sadaltager", "sulafat"}
OPENAI_VOICES = {"alloy", "ash", "ballad", "coral", "echo", "fable", "nova", "onyx", "sage", "shimmer", "verse", "marin", "cedar"}
PROVIDERS = ("gemini", "elevenlabs", "openai", "edge")


class VoiceLimit(Exception):
    """The provider refused for quota, rate or billing reasons: try the next one."""


def key(name):
    for env in {"gemini": ("GEMINI_API_KEY", "GOOGLE_API_KEY", "GOOGLE_AI_STUDIO_KEY"), "elevenlabs": ("ELEVENLABS_API_KEY", "XI_API_KEY"),
                "openai": ("OPENAI_API_KEY",)}.get(name, ()):
        if os.environ.get(env):
            return os.environ[env]
    return ""


def provider_of(spec):
    """Which service a voice spec means: "provider" if given, else guessed from the voice name."""
    wanted = str(spec.get("provider") or "").lower()
    if wanted in PROVIDERS:
        return wanted
    voice = str(spec.get("voice") or "")
    if re.match(r"^[a-z]{2,3}-[A-Z]{2}-\w+Neural$", voice):
        return "edge"
    if voice.lower() in GEMINI_VOICES:
        return "gemini"
    if voice.lower() in OPENAI_VOICES:
        return "openai"
    if re.match(r"^[A-Za-z0-9]{18,24}$", voice):
        return "elevenlabs"
    return "edge"


def speed_of(rate):
    match = re.match(r"\s*([+-]\d+)%", str(rate or ""))
    return 1 + int(match.group(1)) / 100 if match else 1.0


def check_reply(reply, who):
    if reply.status_code in (402, 429) or (reply.status_code == 403 and "quota" in reply.text.lower()):
        raise VoiceLimit("%s: limit reached (%d) %s" % (who, reply.status_code, reply.text[:160]))
    if reply.status_code >= 400:
        raise RuntimeError("%s: %d %s" % (who, reply.status_code, reply.text[:200]))


def to_mp3(raw, target, pcm=False):
    args = ["ffmpeg", "-y", "-v", "error"]
    args += ["-f", "s16le", "-ar", "24000", "-ac", "1"] if pcm else []
    args += ["-i", "pipe:0", "-c:a", "libmp3lame", "-b:a", "160k", str(target)]
    done = subprocess.run(args, input=raw, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    if done.returncode != 0:
        raise RuntimeError("could not encode the voice: " + done.stderr.decode()[:200])


# ------------------------------------------------------------------ providers

def gemini(text, spec, target):
    import requests
    api = key("gemini")
    if not api:
        raise RuntimeError("no GEMINI_API_KEY in your secrets")
    model = spec.get("model") or "gemini-2.5-flash-preview-tts"
    style = spec.get("style") or ""
    speed = speed_of(spec.get("rate"))
    if speed > 1.06:
        style = (style + ", a little faster than normal").strip(", ")
    elif speed < 0.94:
        style = (style + ", a little slower than normal").strip(", ")
    prompt = ("Say this %s: %s" % (style, text)) if style else text
    body = {"contents": [{"parts": [{"text": prompt}]}],
            "generationConfig": {"responseModalities": ["AUDIO"],
                                 "speechConfig": {"voiceConfig": {"prebuiltVoiceConfig": {"voiceName": spec.get("voice") or "Kore"}}}}}
    reply = requests.post("https://generativelanguage.googleapis.com/v1beta/models/%s:generateContent" % model,
                          headers={"x-goog-api-key": api, "Content-Type": "application/json"}, data=json.dumps(body), timeout=120)
    check_reply(reply, "Gemini")
    try:
        part = reply.json()["candidates"][0]["content"]["parts"][0]["inlineData"]
    except (KeyError, IndexError, ValueError):
        raise RuntimeError("Gemini returned no audio: " + reply.text[:200])
    mime = part.get("mimeType", "")
    to_mp3(base64.b64decode(part["data"]), target, pcm="pcm" in mime or "L16" in mime)
    return None


def elevenlabs(text, spec, target):
    import requests
    api = key("elevenlabs")
    if not api:
        raise RuntimeError("no ELEVENLABS_API_KEY in your secrets")
    voice = spec.get("voice") or "JBFqnCBsd6RMkjVDRZzb"
    settings = {"stability": float(spec.get("stability", 0.45)), "similarity_boost": 0.8, "style": float(spec.get("expressive", 0.3)),
                "use_speaker_boost": True, "speed": max(0.7, min(1.2, speed_of(spec.get("rate"))))}
    body = {"text": text, "model_id": spec.get("model") or "eleven_multilingual_v2", "voice_settings": settings}
    reply = requests.post("https://api.elevenlabs.io/v1/text-to-speech/%s/with-timestamps?output_format=mp3_44100_128" % voice,
                          headers={"xi-api-key": api, "Content-Type": "application/json"}, data=json.dumps(body), timeout=120)
    check_reply(reply, "ElevenLabs")
    data = reply.json()
    Path(target).write_bytes(base64.b64decode(data["audio_base64"]))
    align = data.get("normalized_alignment") or data.get("alignment")
    return words_from_chars(align) if align else None


def openai(text, spec, target):
    import requests
    api = key("openai")
    if not api:
        raise RuntimeError("no OPENAI_API_KEY in your secrets")
    base = (os.environ.get("OPENAI_BASE_URL") or "https://api.openai.com/v1").rstrip("/")
    body = {"model": spec.get("model") or "gpt-4o-mini-tts", "voice": spec.get("voice") or "coral", "input": text, "response_format": "mp3"}
    if spec.get("style"):
        body["instructions"] = "Speak " + spec["style"]
    if abs(speed_of(spec.get("rate")) - 1) > 0.02:
        body["speed"] = max(0.5, min(2.0, speed_of(spec.get("rate"))))
    reply = requests.post(base + "/audio/speech", headers={"Authorization": "Bearer " + api, "Content-Type": "application/json"},
                          data=json.dumps(body), timeout=120)
    check_reply(reply, "OpenAI")
    Path(target).write_bytes(reply.content)
    return None


def edge(text, spec, target):
    """The free voice. From data-centre servers its connection often drops mid-stream, so it is tried three times."""
    import time
    last = None
    for attempt in range(3):
        try:
            words = edge_once(text, spec, target)
            if Path(target).exists() and Path(target).stat().st_size > 1000:
                return words
            last = RuntimeError("no audio received")
        except Exception as problem:  # noqa: BLE001
            last = problem
        time.sleep(1.5 * (attempt + 1))
    raise last


def edge_once(text, spec, target):
    import asyncio
    import edge_tts

    async def go():
        kwargs = {"rate": spec.get("rate") or "+0%", "pitch": spec.get("pitch") or "+0Hz"}
        try:
            talk = edge_tts.Communicate(text, spec["voice"], boundary="WordBoundary", **kwargs)
        except TypeError:
            talk = edge_tts.Communicate(text, spec["voice"], **kwargs)
        words = []
        with open(target, "wb") as handle:
            async for chunk in talk.stream():
                if chunk["type"] == "audio":
                    handle.write(chunk["data"])
                elif chunk["type"] == "WordBoundary":
                    start = chunk["offset"] / 10_000_000
                    words.append({"text": chunk["text"], "start": round(start, 3), "end": round(start + chunk["duration"] / 10_000_000, 3)})
        return words
    return asyncio.run(go())


SERVICES = {"gemini": gemini, "elevenlabs": elevenlabs, "openai": openai, "edge": edge}


# ------------------------------------------------------------------ word timings

def words_from_chars(align):
    chars, starts, ends = align["characters"], align["character_start_times_seconds"], align["character_end_times_seconds"]
    words, current = [], None
    for ch, a, b in zip(chars, starts, ends):
        if ch.isspace():
            if current:
                words.append(current)
            current = None
            continue
        if current is None:
            current = {"text": ch, "start": round(a, 3), "end": round(b, 3)}
        else:
            current["text"] += ch
            current["end"] = round(b, 3)
    if current:
        words.append(current)
    return words


def length_of(path):
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)], stdout=subprocess.PIPE, text=True)
    try:
        return float(out.stdout.strip())
    except ValueError:
        return 0.0


def voiced_spans(path, total):
    """Where the recording has speech: the gaps between silences of 0.12 s or more."""
    out = subprocess.run(["ffmpeg", "-v", "info", "-i", str(path), "-af", "silencedetect=noise=-35dB:d=0.12", "-f", "null", "-"],
                         stderr=subprocess.PIPE, text=True).stderr
    starts = [float(x) for x in re.findall(r"silence_start: (-?[\d.]+)", out)]
    ends = [float(x) for x in re.findall(r"silence_end: ([\d.]+)", out)]
    spans, at = [], 0.0
    for i, s in enumerate(starts):
        if s > at + 0.03:
            spans.append([max(0.0, at), s])
        at = ends[i] if i < len(ends) else total
    if total > at + 0.03:
        spans.append([at, total])
    return spans or [[0.0, total]]


def align_by_pauses(text, path):
    """No timings from the service: share the voiced time between the words by their length, skipping the pauses."""
    total = length_of(path)
    tokens = [w for w in text.split() if w]
    if not tokens or total <= 0:
        return []
    spans = voiced_spans(path, total)
    voiced = sum(b - a for a, b in spans)
    weights = [max(2, len(re.sub(r"\W", "", t))) + (3 if re.search(r"[.,!?؟،;:]$", t) else 0) for t in tokens]
    scale = voiced / float(sum(weights))

    def real(v):
        for a, b in spans:
            if v <= b - a:
                return a + v
            v -= b - a
        return spans[-1][1]
    words, at = [], 0.0
    for token, weight in zip(tokens, weights):
        length = weight * scale
        words.append({"text": token, "start": round(real(at + 0.001), 3), "end": round(real(at + length * 0.92), 3)})
        at += length
    return words


def align_with_whisper(text, path, language):
    try:
        from faster_whisper import WhisperModel
    except ImportError:
        return None
    model = WhisperModel(os.environ.get("FW_ALIGN_MODEL", "base"), device="cpu", compute_type="int8")
    segments, _ = model.transcribe(str(path), language=language or None, word_timestamps=True, initial_prompt=text[:200], beam_size=1)
    heard = [{"text": w.word.strip(), "start": w.start, "end": w.end} for s in segments for w in (s.words or [])]
    tokens = [w for w in text.split() if w]
    if not heard or not tokens:
        return None
    import difflib
    norm = lambda s: re.sub(r"[\W_]+", "", s.lower())
    match = difflib.SequenceMatcher(a=[norm(t) for t in tokens], b=[norm(h["text"]) for h in heard], autojunk=False)
    times = [None] * len(tokens)
    for block in match.get_matching_blocks():
        for k in range(block.size):
            times[block.a + k] = heard[block.b + k]
    if sum(1 for t in times if t) < len(tokens) * 0.6:
        return None
    # fill words whisper heard differently from their neighbours
    out = []
    for i, token in enumerate(tokens):
        if times[i]:
            out.append({"text": token, "start": round(times[i]["start"], 3), "end": round(times[i]["end"], 3)})
            continue
        before = next((times[j]["end"] for j in range(i - 1, -1, -1) if times[j]), 0.0)
        after = next((times[j]["start"] for j in range(i + 1, len(tokens)) if times[j]), before + 0.3)
        out.append({"text": token, "start": round(before, 3), "end": round(max(before + 0.05, after), 3)})
    return out


# ------------------------------------------------------------------ the chain

def synthesize(text, spec, target, language="en", fallback_voice=None, log=None):
    """Makes the voice with the provider the spec asks for, then the next ones if it fails.
    Returns (words, provider). Raises when no provider at all could speak (the caller then makes it silent with captions)."""
    first = provider_of(spec)
    chain = [first] + [p for p in ("gemini", "elevenlabs", "openai") if p != first and spec.get("fallback") and key(p)]
    if first != "edge":
        chain.append("edge")
    problems = []
    for name in chain:
        attempt = dict(spec)
        if name != first:
            attempt["voice"] = fallback_voice if name == "edge" else attempt.get("fallback_voice_" + name) or None
            if name == "edge" and not attempt["voice"]:
                continue
        try:
            words = SERVICES[name](text, attempt, target)
            if length_of(target) <= 0:
                raise RuntimeError(name + " returned empty audio")
            if not words:
                words = align_with_whisper(text, target, language) or align_by_pauses(text, target)
            if log and name != first:
                log("voice: %s failed (%s), used %s instead" % (first, problems[0] if problems else "?", name))
            return words, name
        except Exception as problem:  # noqa: BLE001 - any failure moves to the next provider
            problems.append("%s: %s" % (name, str(problem)[:160]))
    raise RuntimeError("; ".join(problems) or "no voice service")
