"""Forkwise Draw sync: the narration drives the picture.

A scene lists what is said:  {"id": "intro", "lines": ["Only two of them survived."], "fn": intro}
The voice is made with the same voices as Forkwise Motion (or comes from your own recording), every word gets an exact
start and end time, and the beat is as long as the speech needs. Inside a beat:

    k.when("only two")          seconds into the beat when those words begin (zoom there, swap the scene there)
    k.until("survived")         when they end
    k.mouth(t)                  0..1 mouth opening for a speaking character
    k.speaking(t)               True while someone is talking
Captions highlight the word being spoken."""
import difflib
import json
import re
import sys
from pathlib import Path

import cairo

from drawbase import TAU, clamp, eo, eob, lerp, hexcolor

HERE = Path(__file__).resolve().parent


def norm(word):
    return re.sub(r"[^\w']+", "", word.lower(), flags=re.UNICODE)


def fwm():
    if str(HERE) not in sys.path:
        sys.path.insert(0, str(HERE))
    import fwmotion
    return fwmotion


class DrawProject:
    """Looks enough like a Forkwise Motion project for its voice and audio mixer to be reused."""

    def __init__(self, folder, config, scenes):
        m = fwm()
        self.dir = Path(folder).resolve()
        self.data = dict(config)
        self.language = config.get("language", "en")
        self.scenes = []
        for scene in scenes:
            self.scenes.append({"lines": scene.get("lines") or [], "duration": scene.get("min"), "voice_start": scene.get("voice_start", 0.4),
                                "tail": scene.get("tail", 0.6), "pause": scene.get("pause", 0.35)})
        self.build = self.dir / "build"
        self.build.mkdir(exist_ok=True)
        self.voice_for = m.Project.voice_for.__get__(self)
        self.voice_key = m.Project.voice_key.__get__(self)
        self.timing = m.Project.timing.__get__(self)


def estimated_timing(project):
    """Timing without a voice service: every word gets a plausible length. Enough to design with; render uses the real voice."""
    m = fwm()
    out = {"key": project.voice_key(), "scenes": [], "silent": True, "estimated": True}
    for scene in project.scenes:
        at = float(scene.get("voice_start", 0.4))
        lines = []
        for line in scene["lines"]:
            if isinstance(line, str):
                line = {"text": line}
            spec = project.voice_for(line.get("who") or "narrator")
            words, length = m.estimate(str(line.get("text") or ""), spec["rate"])
            start = float(line["at"]) if line.get("at") is not None else at
            lines.append({"who": line.get("who") or "narrator", "text": line.get("text"), "start": round(start, 3), "end": round(start + length, 3), "file": None, "volume": 1.0,
                          "words": [{"text": w["text"], "start": round(start + w["start"], 3), "end": round(start + w["end"], 3)} for w in words]})
            at = start + length + float(line.get("pause", scene.get("pause", 0.35)))
        need = (lines[-1]["end"] + float(scene.get("tail", 0.6))) if lines else 0
        out["scenes"].append({"duration": round(max(float(scene.get("duration") or 0), need, 0.5), 3), "lines": lines})
    return out


def get_timing(project, real):
    """real=True makes (or reuses) the actual voice; False reuses a cached one or estimates."""
    found = project.timing()
    if found:
        return found
    if real:
        return fwm().make_voices(project)
    return estimated_timing(project)


class SyncMixin:
    cur = None
    all_words = ()

    def _words(self):
        return (self.cur or {}).get("words") or []

    def when(self, phrase, default=0.0, nth=0):
        """Seconds into this beat when `phrase` starts being spoken (the first time, or the nth)."""
        found = self._find(phrase, nth)
        return found[0] if found else default

    def until(self, phrase, default=0.0, nth=0):
        found = self._find(phrase, nth)
        return found[1] if found else default

    def _find(self, phrase, nth=0):
        words = self._words()
        target = [norm(w) for w in phrase.split() if norm(w)]
        if not target:
            return None
        tokens = [norm(w["text"]) for w in words]
        count = 0
        for i in range(len(tokens) - len(target) + 1):
            if tokens[i:i + len(target)] == target:
                if count == nth:
                    return words[i]["start"], words[i + len(target) - 1]["end"]
                count += 1
        for i, token in enumerate(tokens):  # a single word the voice split or merged
            if len(target) == 1 and token.startswith(target[0][:4]) and target[0][:4]:
                return words[i]["start"], words[i]["end"]
        return None

    def speaking(self, t):
        return any(w["start"] - 0.02 <= t <= w["end"] + 0.1 for w in self._words())

    def mouth(self, t, who=None):
        """Mouth opening 0..1 that follows the spoken words (open and close per syllable)."""
        import math
        best = 0.0
        for line in (self.cur or {}).get("lines") or []:
            if who and line.get("who") != who:
                continue
            for w in line.get("words") or []:
                if w["start"] - 0.02 <= t <= w["end"] + 0.05:
                    dur = max(w["end"] - w["start"], 0.08)
                    syll = max(1, round(len(norm(w["text"])) / 3))
                    p = (t - w["start"]) / dur
                    best = max(best, 0.25 + 0.75 * abs(math.sin(p * math.pi * syll)) * (1 - 0.35 * p))
        return best

    def word_index(self, t):
        words = self._words()
        idx = -1
        for i, w in enumerate(words):
            if w["start"] <= t:
                idx = i
        return idx

    # ------------------------------------------------------------ captions
    def captions_style(self):
        style = self.config.get("captions", {})
        if style is False:
            return None
        return style if isinstance(style, dict) else {}

    def draw_captions(self, c, T):
        """Word by word highlighted subtitles at the bottom of the frame, from the narration timing."""
        st = self.captions_style()
        if st is None or not self.all_words:
            return
        vertical = self.H > self.W
        max_words = int(st.get("words", 3 if vertical else 6))
        size = float(st.get("size", min(self.W, self.H) * (0.068 if vertical else 0.05)))
        y = float(st.get("y", self.H * (0.80 if vertical else 0.90)))
        accent = hexcolor(st.get("accent", "#FFD34D"))
        ink = hexcolor(st.get("color", "#FFFFFF"))
        chunks = self._chunks(max_words, int(st.get("chars", 22 if vertical else 40)))
        for chunk in chunks:
            if chunk[0][0] - 0.05 <= T <= chunk[-1][1] + 0.18:
                self._caption_chunk(c, T, chunk, y, size, accent, ink, st.get("style", "pop"))
                break

    def _chunks(self, max_words, max_chars):
        cache = self.__dict__.setdefault("_chunk_cache", {})
        key = (max_words, max_chars)
        if key in cache:
            return cache[key]
        out, cur = [], []
        for start, end, text in self.all_words:
            joined = " ".join(w[2] for w in cur + [(start, end, text)])
            if cur and (len(cur) >= max_words or len(joined) > max_chars or start - cur[-1][1] > 0.7 or cur[-1][2][-1:] in ".?!"):
                out.append(cur)
                cur = []
            cur.append((start, end, text))
        if cur:
            out.append(cur)
        cache[key] = out
        return out

    def _caption_chunk(self, c, T, chunk, y, size, accent, ink, style):
        self.font(c, "sans_b", size)
        space = size * 0.28
        widths = [c.text_extents(w[2])[4] for w in chunk]
        total = sum(widths) + space * (len(chunk) - 1)
        x = self.W / 2 - total / 2
        age = T - chunk[0][0]
        pop = clamp(age / 0.18)
        if style in ("box", "pop"):
            pad = size * 0.38
            self.rgba(c, (0.03, 0.03, 0.06), 0.62 * pop)
            self.rrect(c, x - pad, y - size * 1.0, total + pad * 2, size * 1.5, size * 0.42)
            c.fill()
        cx = x
        for i, (start, end, text) in enumerate(chunk):
            active = start <= T < end + 0.04 or (i == len(chunk) - 1 and T >= start)
            past = T >= start
            if not past:
                col, a = ink, 0.45
            elif active:
                col, a = accent, 1.0
            else:
                col, a = ink, 1.0
            p = clamp((T - start) / 0.14) if active else 1.0
            sc = 1 + 0.1 * (1 - abs(2 * p - 1)) if active else 1.0
            c.save()
            c.translate(cx + widths[i] / 2, y)
            c.scale(sc, sc)
            self.rgba(c, (0, 0, 0), 0.5 * a * pop)
            self.font(c, "sans_b", size)
            c.move_to(-widths[i] / 2 + 2, 4)
            c.show_text(text)
            self.rgba(c, col, a * pop)
            c.move_to(-widths[i] / 2, 0)
            c.show_text(text)
            c.restore()
            cx += widths[i] + space


# ---------------------------------------------------------------- audio
def build_audio(project, timeline, target, music=None):
    """Mix the narration (and optional music with ducking) for the whole timeline into `target`. Returns False when there is nothing to mix."""
    m = fwm()
    clips = []
    for beat in timeline.beats:
        for line in beat.get("lines") or []:
            if not line.get("file"):
                continue
            path = Path(line["file"])
            path = path if path.is_absolute() else project.dir / path
            extra = {"from": line["clip"]["from"], "to": line["clip"]["to"]} if line.get("clip") else {}
            clips.append((str(path), beat["start"] + line["start"], float(line.get("volume", 1.0)), "voice", extra))
        for fx in beat.get("sfx") or []:
            path = Path(fx["file"])
            path = path if path.is_absolute() else project.dir / path
            clips.append((str(path), beat["start"] + float(fx.get("at", 0)), float(fx.get("volume", 0.8)), "sfx", {}))
    music = music if music is not None else (project.data.get("music") or [])
    if not clips and not music:
        return False
    m.mix_audio(project, clips, music, timeline.total, Path(target))
    return True


# ---------------------------------------------------------------- an outside voice (Google AI Studio, ElevenLabs, a recording)
def align_voice(project, words, audio_file):
    """Fit a recording to the script. `words` = [{text, start, end}] from a transcript of that recording.
    Each scene's lines are matched to the transcript; the result is written as the project's timing, so the video follows YOUR voice."""
    tokens = [norm(w["text"]) for w in words]
    cursor = 0
    result = {"key": project.voice_key(), "scenes": [], "silent": False, "external": str(audio_file)}
    for scene in project.scenes:
        lines = []
        first_audio = None
        last_audio = 0.0
        pending = []
        for line in scene["lines"]:
            line = {"text": line} if isinstance(line, str) else line
            want = [norm(x) for x in str(line.get("text") or "").split() if norm(x)]
            if not want:
                continue
            matcher = difflib.SequenceMatcher(None, tokens[cursor:cursor + len(want) * 3 + 12], want, autojunk=False)
            blocks = [b for b in matcher.get_matching_blocks() if b.size]
            if not blocks:
                raise SystemExit("Could not find this line in the recording: " + str(line.get("text"))[:80] + ". Check that the recording says the script, or fix the script.")
            lo = cursor + blocks[0].a - blocks[0].b
            lo = max(cursor, lo)
            hi = min(len(words), lo + len(want))
            span = words[lo:hi] or words[cursor:cursor + 1]
            cursor = hi
            a, b = span[0]["start"], span[-1]["end"]
            first_audio = a if first_audio is None else first_audio
            last_audio = b
            pending.append((line, span, a, b))
        offset = float(scene.get("voice_start", 0.4))
        for line, span, a, b in pending:
            start = offset + (a - first_audio)
            lines.append({"who": line.get("who") or "narrator", "text": line.get("text"), "start": round(start, 3), "end": round(offset + (b - first_audio), 3), "file": str(audio_file), "volume": 1.0,
                          "clip": {"from": max(0.0, a - 0.05), "to": b + 0.12},
                          "words": [{"text": w["text"], "start": round(offset + (w["start"] - first_audio), 3), "end": round(offset + (w["end"] - first_audio), 3)} for w in span]})
        need = (lines[-1]["end"] + float(scene.get("tail", 0.6))) if lines else 0
        result["scenes"].append({"duration": round(max(float(scene.get("duration") or 0), need, 0.5), 3), "lines": lines})
    return result
