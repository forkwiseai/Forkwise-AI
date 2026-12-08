#!/usr/bin/env python3
"""Forkwise Motion: renders an animation project (HTML/CSS/SVG/Canvas/WebGL scenes written
by the agent) into a finished video with voices, sound, transitions and subtitles.

  python3 fwmotion.py init    <project> [--size 16:9] [--language fa]
  python3 fwmotion.py voice   <project>                    make voices, print timings
  python3 fwmotion.py still   <project> --scene 2 --at 0.5,2,4 -o still.png
  python3 fwmotion.py board   <project> -o storyboard.png    one frame of every scene
  python3 fwmotion.py render  <project> -o out.mp4 [--draft] [--scenes 1-4] [--workers 4]
  python3 fwmotion.py check   <video> -o sheet.png

Project layout:
  project.json          size, fps, language, voices, scenes, music, captions
  scenes/*.html         one page per scene; animate with FW (fw.js) or any web animation
  assets/...            images, audio, lottie files
  build/                made by this tool (voices, scene clips, cache)

Every frame is rendered from a virtual clock, so the result is exact and repeatable."""

import argparse
import unicodedata
import asyncio
import base64
import hashlib
import json
import math
import mimetypes
import os
import re
import shutil
import subprocess
import sys
import traceback
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import voices  # noqa: E402

HERE = Path(__file__).resolve().parent
ENGINE_FILES = ("clock.js", "fw.js", "character.js", "scenery.js", "fx.js", "props.js", "worlds.js", "studio.js")
ENGINE = "fwmotion-1"
SIZES = {"16:9": (1920, 1080), "9:16": (1080, 1920), "1:1": (1080, 1080), "4:5": (1080, 1350), "4k": (3840, 2160)}
RTL = {"fa", "ar", "he", "ur", "ps", "ku"}
DEFAULT_VOICES = {
    "fa": "fa-IR-FaridNeural",
    "ar": "ar-SA-HamedNeural",
    "en": "en-US-AndrewMultilingualNeural",
    "tr": "tr-TR-AhmetNeural",
    "de": "de-DE-ConradNeural",
    "fr": "fr-FR-HenriNeural",
    "es": "es-ES-AlvaroNeural",
}
XFADE = {"fade", "fadeblack", "fadewhite", "dissolve", "wipeleft", "wiperight", "wipeup", "wipedown", "slideleft", "slideright", "slideup", "slidedown",
         "smoothleft", "smoothright", "smoothup", "smoothdown", "circleopen", "circleclose", "circlecrop", "rectcrop", "radial", "pixelize", "zoomin",
         "hblur", "distance", "diagtl", "diagtr", "diagbl", "diagbr", "hlslice", "hrslice", "vuslice", "vdslice", "squeezeh", "squeezev", "coverleft",
         "coverright", "revealleft", "revealright"}


# Names an editor would use, mapped to ffmpeg's: "flash" is the white flash between shots in short-form videos.
TRANSITION_NAMES = {"flash": "fadewhite", "dip": "fadeblack", "black": "fadeblack", "white": "fadewhite", "whip": "smoothleft",
                    "whipleft": "smoothleft", "whipright": "smoothright", "whipup": "smoothup", "whipdown": "smoothdown",
                    "push": "slideleft", "zoom": "zoomin", "iris": "circleopen", "pixel": "pixelize", "blur": "hblur",
                    "glitch": "pixelize", "slice": "hlslice", "radial": "radial"}


def machine_limits():
    """CPU cores and memory this process may really use. Inside a container os.cpu_count() reports the whole
    host, so a 1.5 core / 2 GB sandbox would get 7 browsers and be killed for memory. Read the cgroup limits."""
    cores = float(os.cpu_count() or 2)
    try:
        cores = min(cores, float(len(os.sched_getaffinity(0))))
    except (AttributeError, OSError):
        pass
    memory = None
    try:
        quota, period = open("/sys/fs/cgroup/cpu.max").read().split()[:2]
        if quota != "max":
            cores = min(cores, int(quota) / int(period))
    except (OSError, ValueError):
        try:
            quota = int(open("/sys/fs/cgroup/cpu/cpu.cfs_quota_us").read())
            period = int(open("/sys/fs/cgroup/cpu/cpu.cfs_period_us").read())
            if quota > 0:
                cores = min(cores, quota / period)
        except (OSError, ValueError):
            pass
    for path in ("/sys/fs/cgroup/memory.max", "/sys/fs/cgroup/memory/memory.limit_in_bytes"):
        try:
            value = open(path).read().strip()
            if value.isdigit() and int(value) < (1 << 50):
                memory = int(value)
                break
        except OSError:
            continue
    if memory is None:
        try:
            for line in open("/proc/meminfo"):
                if line.startswith("MemAvailable:"):
                    memory = int(line.split()[1]) * 1024
                    break
        except (OSError, ValueError):
            pass
    return cores, memory


def default_workers():
    """One browser per core and per ~1 GB of memory (a 1080p scene with video needs that), at least 1, at most 8."""
    cores, memory = machine_limits()
    by_memory = int(memory / (1.1 * (1 << 30))) if memory else 4
    return max(1, min(8, int(cores) if cores >= 2 else 1, by_memory))


def fail(message):
    print("ERROR: " + message, file=sys.stderr)
    sys.exit(1)


def run(command):
    done = subprocess.run(command, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    if done.returncode != 0:
        fail("Command failed: " + " ".join(command[:6]) + " ...\n" + done.stderr[-2500:])
    return done.stdout


def media_length(path):
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=nw=1:nk=1", str(path)], stdout=subprocess.PIPE, text=True).stdout.strip()
    try:
        return float(out)
    except ValueError:
        return 0.0


def stamp(seconds):
    seconds = max(0, seconds)
    return "%d:%02d" % (int(seconds // 60), int(seconds % 60)) if seconds < 3600 else "%d:%02d:%02d" % (int(seconds // 3600), int(seconds // 60 % 60), int(seconds % 60))


# ------------------------------------------------------------------ project

def parse_motion_blur(value):
    """project.json "motion_blur": true, a number of samples, or {"samples": 4, "shutter": 0.5}. Returns (samples, shutter) or None.
    Like After Effects: each frame is the average of several moments inside the shutter, so fast motion smears instead of strobing."""
    if not value:
        return None
    samples, shutter = 4, 0.5
    if isinstance(value, dict):
        samples, shutter = value.get("samples", samples), value.get("shutter", shutter)
    elif not isinstance(value, bool):
        samples = value
    try:
        samples, shutter = int(samples), float(shutter)
    except (TypeError, ValueError):
        fail('motion_blur must be true, a number of samples, or {"samples": 4, "shutter": 0.5}.')
    return max(2, min(samples, 16)), max(0.1, min(shutter, 1.0))


FILM_PAGE = """<!doctype html>
<html lang="{lang}" dir="{dir}">
<head><meta charset="utf-8"><title>{name}</title></head>
<body>
<div id="stage"></div>
{scripts}
<script>FW.film.run()</script>
</body>
</html>
"""


def film_scripts(folder):
    """The project's own engine code, in load order: designs and worlds first, then the film."""
    found = []
    for sub in ("cast", "worlds", "props"):
        found.extend(sorted(path.relative_to(folder).as_posix() for path in (folder / sub).glob("*.js")))
    if (folder / "film.js").exists():
        found.append("film.js")
    return found


def film_sources(folder):
    return "".join((folder / rel).read_text(encoding="utf-8", errors="replace") for rel in film_scripts(folder))


def write_film_page(project, index, scene):
    name = re.sub(r"[^A-Za-z0-9_-]+", "-", str(scene.get("name") or "scene")).strip("-")[:40] or "scene"
    rel = "build/film/%02d-%s.html" % (index + 1, name)
    target = project.dir / rel
    target.parent.mkdir(parents=True, exist_ok=True)
    scripts = "\n".join('<script src="/%s"></script>' % item for item in film_scripts(project.dir))
    page = FILM_PAGE.format(lang=project.language, dir="rtl" if project.language in RTL else "ltr", name=name, scripts=scripts)
    if not target.exists() or target.read_text(encoding="utf-8") != page:
        target.write_text(page, encoding="utf-8")
    return rel


class Project:
    def __init__(self, folder):
        self.dir = Path(folder).resolve()
        if self.dir.is_file():
            self.dir = self.dir.parent
        path = self.dir / "project.json"
        if not path.exists():
            fail("No project.json in " + str(self.dir) + ". Create one first (fwmotion.py init).")
        try:
            self.data = json.loads(path.read_text(encoding="utf-8"))
        except ValueError as problem:
            fail("project.json is not valid JSON: " + str(problem))
        d = self.data
        size = d.get("size", "16:9")
        if "width" in d and "height" in d:
            self.width, self.height = int(d["width"]), int(d["height"])
        elif size in SIZES:
            self.width, self.height = SIZES[size]
        else:
            fail("Unknown size " + str(size) + ". Use 16:9, 9:16, 1:1, 4:5, 4k or width/height.")
        self.fps = int(d.get("fps", 30))
        self.motion_blur = parse_motion_blur(d.get("motion_blur"))
        self.language = d.get("language", "en")
        self.scenes = d.get("scenes") or []
        if not self.scenes:
            fail("project.json has no scenes.")
        self.build = self.dir / "build"
        self.build.mkdir(exist_ok=True)
        for index, scene in enumerate(self.scenes):
            if isinstance(scene, str):
                self.scenes[index] = scene = {"file": scene}
            if not scene.get("file"):
                # A film scene: staged by the engine from film.js (written) or from this entry (directed).
                scene["file"] = write_film_page(self, index, scene)
                scene["film"] = True
            if not (self.dir / scene["file"]).exists():
                fail("Scene " + str(index + 1) + " file not found: " + scene["file"])

    def voice_for(self, who):
        voices = self.data.get("voices") or {}
        spec = voices.get(who) or voices.get("narrator") or {}
        if isinstance(spec, str):
            spec = {"voice": spec}
        out = {
            "voice": spec.get("voice") or DEFAULT_VOICES.get(self.language, DEFAULT_VOICES["en"]),
            "rate": spec.get("rate", self.data.get("rate", "+0%")),
            "pitch": spec.get("pitch", "+0Hz"),
            "volume": float(spec.get("volume", 1.0)),
        }
        # Gemini (Google AI Studio), ElevenLabs and OpenAI voices: "provider", a "style" said in words, a "model"
        for extra in ("provider", "style", "model", "stability", "expressive", "fallback"):
            if spec.get(extra) is not None:
                out[extra] = spec[extra]
        return out

    def timing(self):
        path = self.build / "timing.json"
        if path.exists():
            data = json.loads(path.read_text(encoding="utf-8"))
            if data.get("key") == self.voice_key():
                return data
        return None

    def voice_key(self):
        parts = []
        for scene in self.scenes:
            parts.append(json.dumps([scene.get("lines") or [], scene.get("duration"), scene.get("voice_start")], ensure_ascii=False, sort_keys=True))
        parts.append(json.dumps(self.data.get("voices") or {}, sort_keys=True))
        parts.append(self.language)
        return hashlib.sha1("|".join(parts).encode()).hexdigest()


# ------------------------------------------------------------------ voices

async def tts(text, spec, target):
    import edge_tts
    kwargs = {"rate": spec["rate"], "pitch": spec["pitch"]}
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


def estimate(text, rate):
    speed = 1.0
    match = re.match(r"([+-]\d+)%", rate or "")
    if match:
        speed = 1 + int(match.group(1)) / 100
    words = []
    at = 0.1
    for word in [w for w in re.split(r"\s+", text.strip()) if w]:
        length = max(0.18, len(word) / (13.0 * speed))
        words.append({"text": word, "start": round(at, 3), "end": round(at + length, 3)})
        at = at + length + 0.06
    return words, at + 0.15


KEY_MARK = re.compile(r"\*([^*]+)\*")


def split_keys(text):
    """'Almost *nobody* noticed' -> ('Almost nobody noticed', {1}): the plain text the voice reads and the
    indexes of the words written as *word* (keywords: coloured in the captions, FW.keywords() in the scene)."""
    keys, plain, index = set(), [], 0
    for piece in re.split(r"(\*[^*]+\*)", text):
        marked = len(piece) > 2 and piece.startswith("*") and piece.endswith("*")
        words = (piece[1:-1] if marked else piece).split()
        for word in words:
            if plain and not marked and not re.search(r"\w", word) and not piece[:1].isspace():
                plain[-1] += word  # "*four*." keeps its full stop on the word
                continue
            if marked:
                keys.add(index)
            plain.append(word)
            index += 1
    return " ".join(plain), keys


def norm_word(text):
    text = unicodedata.normalize("NFKC", str(text)).lower()
    text = text.replace("\u064a", "\u06cc").replace("\u0649", "\u06cc").replace("\u0643", "\u06a9")
    text = re.sub("[\u200c\u200d\u064b-\u065f\u0670\u0640]", "", text)
    return re.sub(r"[\W_]+", "", text)


def mark_keys(words, plain, keys):
    """Flag the timed words that were written as *word*. Voices may split or merge words, so match by text."""
    if not keys:
        return words
    tokens = [norm_word(t) for t in plain.split()]
    pointer = 0
    out = []
    for word in words:
        w = norm_word(word["text"])
        found = None
        for j in range(pointer, min(len(tokens), pointer + 4)):
            if w and tokens[j] and (tokens[j] == w or tokens[j].startswith(w) or w.startswith(tokens[j])):
                found = j
                break
        item = dict(word)
        if found is not None:
            pointer = found + (0 if tokens[found] != w and tokens[found].startswith(w) else 1)
            if found in keys:
                item["key"] = True
        out.append(item)
    return out


def make_voices(project):
    folder = project.build / "voice"
    folder.mkdir(exist_ok=True)
    result = {"key": project.voice_key(), "scenes": [], "silent": False}
    missing_service = None
    notes, providers = [], {}
    for index, scene in enumerate(project.scenes):
        lines = scene.get("lines") or []
        at = float(scene.get("voice_start", 0.4))
        out = []
        for number, line in enumerate(lines):
            if isinstance(line, str):
                line = {"text": line}
            text, keys = split_keys(str(line.get("text") or "").strip())
            if not text:
                continue
            who = line.get("who") or "narrator"
            spec = project.voice_for(who)
            if line.get("rate"):
                spec["rate"] = line["rate"]
            if line.get("pitch"):
                spec["pitch"] = line["pitch"]
            extra = [spec.get(k) for k in ("provider", "style", "model", "stability", "expressive")]
            key = hashlib.sha1(json.dumps([text, spec["voice"], spec["rate"], spec["pitch"]] + ([extra] if any(extra) else []), ensure_ascii=False).encode()).hexdigest()[:16]
            audio = folder / (key + ".mp3")
            info = folder / (key + ".json")
            if audio.exists() and info.exists():
                saved = json.loads(info.read_text())
                words, length, real = saved["words"], saved["length"], saved["real"]
            else:
                real = False
                words = []
                length = 0
                if not missing_service:
                    try:
                        words, used = voices.synthesize(text, spec, audio, project.language,
                                                        fallback_voice=DEFAULT_VOICES.get(project.language.split("-")[0], DEFAULT_VOICES["en"]),
                                                        log=lambda message: notes.append(message))
                        length = media_length(audio)
                        real = length > 0
                        providers[used] = providers.get(used, 0) + 1
                    except Exception as problem:
                        missing_service = str(problem)[:300]
                if not real:
                    words, length = estimate(text, spec["rate"])
                    run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "anullsrc=r=24000:cl=mono", "-t", str(round(length, 2)), "-c:a", "libmp3lame", str(audio)])
                else:
                    info.write_text(json.dumps({"words": words, "length": length, "real": True}, ensure_ascii=False))
                if not words:
                    words, _ = estimate(text, spec["rate"])
            start = float(line["at"]) if line.get("at") is not None else at
            item = {
                "who": who, "text": text, "start": round(start, 3), "end": round(start + length, 3), "file": str(audio.relative_to(project.dir)),
                "volume": spec["volume"], "words": [dict({"text": w["text"], "start": round(start + w["start"], 3), "end": round(start + w["end"], 3)}, **({"key": True} if w.get("key") else {})) for w in mark_keys(words, text, keys)],
            }
            out.append(item)
            at = start + length + float(line.get("pause", scene.get("pause", 0.35)))
            if not real:
                result["silent"] = True
        need = (out[-1]["end"] + float(scene.get("tail", 0.6))) if out else 0
        duration = max(float(scene.get("duration") or 0), need, 0.5)
        result["scenes"].append({"duration": round(duration, 3), "lines": out})
    if providers:
        result["providers"] = providers
    if notes:
        result["notes"] = sorted(set(notes))[:6]
    if missing_service:
        result["warning"] = ("No voice service could speak (" + missing_service + "). Lines are silent with estimated timing, "
                             "and the subtitles are always burned in so the video still tells the story.")
    (project.build / "timing.json").write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding="utf-8")
    return result


def ensure_timing(project):
    return project.timing() or make_voices(project)


# ------------------------------------------------------------------ browser

FONT_CSS = ""


def font_css():
    global FONT_CSS
    if FONT_CSS:
        return FONT_CSS
    faces = [
        ("Vazirmatn", "vazirmatn-arabic-400-normal", 400), ("Vazirmatn", "vazirmatn-arabic-700-normal", 700), ("Vazirmatn", "vazirmatn-arabic-800-normal", 800),
        ("Inter", "inter-latin-400-normal", 400), ("Inter", "inter-latin-600-normal", 600), ("Inter", "inter-latin-800-normal", 800),
        ("Lalezar", "lalezar-arabic-400-normal", 400), ("Lalezar", "lalezar-latin-400-normal", 400),
        ("Baloo Bhaijaan 2", "baloo-bhaijaan-2-arabic-500-normal", 500), ("Baloo Bhaijaan 2", "baloo-bhaijaan-2-arabic-800-normal", 800),
        ("Baloo Bhaijaan 2", "baloo-bhaijaan-2-latin-500-normal", 500), ("Baloo Bhaijaan 2", "baloo-bhaijaan-2-latin-800-normal", 800),
        ("Fredoka", "fredoka-latin-500-normal", 500), ("Fredoka", "fredoka-latin-700-normal", 700),
        ("Playfair Display", "playfair-display-latin-500-normal", 500), ("Playfair Display", "playfair-display-latin-800-normal", 800),
        ("Bebas Neue", "bebas-neue-latin-400-normal", 400), ("Anton", "anton-latin-400-normal", 400), ("Bangers", "bangers-latin-400-normal", 400),
        ("Permanent Marker", "permanent-marker-latin-400-normal", 400), ("Caveat", "caveat-latin-700-normal", 700),
        ("JetBrains Mono", "jetbrains-mono-latin-400-normal", 400), ("JetBrains Mono", "jetbrains-mono-latin-700-normal", 700),
    ]
    css = []
    for family, name, weight in faces:
        if (HERE / "fonts" / (name + ".woff2")).exists():
            rng = "U+0600-06FF,U+0750-077F,U+08A0-08FF,U+200C-200E,U+FB50-FDFF,U+FE70-FEFF" if "arabic" in name else "U+0000-024F,U+2000-206F,U+20AC,U+2122"
            css.append("@font-face{font-family:'%s';src:url('/_fw/fonts/%s.woff2') format('woff2');font-weight:%d;font-display:block;unicode-range:%s}" % (family, name, weight, rng))
    FONT_CSS = "".join(css)
    return FONT_CSS


def hud_states(project):
    """Each scene's HUD values: its own "hud" on top of everything earlier scenes set, and the previous scene's."""
    states, now = [], {}
    for scene in project.scenes:
        before = dict(now)
        if isinstance(scene.get("hud"), dict):
            now = dict(now, **scene["hud"])
        states.append((now, before))
    return states


def hud_markup(project):
    spec = project.data.get("hud")
    if not spec:
        return ""
    if isinstance(spec, str):
        spec = {"file": spec}
    path = project.dir / str(spec.get("file") or "")
    if not path.is_file():
        return ""
    html = path.read_text(encoding="utf-8", errors="replace")
    body = re.search(r"<body[^>]*>(.*)</body>", html, re.S | re.I)
    head_styles = "".join(re.findall(r"<style[^>]*>.*?</style>", html, re.S | re.I)) if body else ""
    return head_styles + (body.group(1) if body else html)


HUD_INJECT = """
(function(){var html=%s;if(!html||window.FW_SCENE.noHud)return;var host=document.createElement('div');host.id='fw-hud';
host.style.cssText='position:absolute;left:0;top:0;width:'+FW.width+'px;height:'+FW.height+'px;z-index:2147483000;pointer-events:none';
host.innerHTML=html;document.body.appendChild(host);
host.querySelectorAll('script').forEach(function(old){var s=document.createElement('script');if(old.src)s.src=old.getAttribute('src');else s.textContent=old.textContent;old.replaceWith(s)});
FW.__bindHud(host)})();"""


def init_script(project, index, scene_timing, draft):
    scene = project.scenes[index]
    data = {
        "index": index, "number": index + 1, "duration": scene_timing["duration"], "lines": scene_timing["lines"], "fps": project.fps,
        "width": project.width, "height": project.height, "language": project.language, "rtl": project.language in RTL,
        "draft": bool(draft), "data": scene.get("data") or {},
        "spec": {key: value for key, value in scene.items() if key not in ("file", "film")},
    }
    data["autoMotion"] = project.data.get("auto_motion", True) is not False and not scene.get("static") and scene.get("auto_motion", True) is not False
    hud = hud_markup(project)
    if hud:
        data["hud"], data["hudPrev"] = hud_states(project)[index]
        data["noHud"] = scene.get("hud") is False
    base = "html,body{margin:0;padding:0;width:%dpx;height:%dpx;overflow:hidden}body{font-family:%s;-webkit-font-smoothing:antialiased}" % (
        project.width, project.height, "Vazirmatn,Inter,sans-serif" if project.language in RTL else "Inter,Vazirmatn,sans-serif")
    style = "(function(){var s=document.createElement('style');s.textContent=%s;(document.head||document.documentElement).appendChild(s)})();" % json.dumps(font_css() + base)
    parts = ["window.FW_SCENE=" + json.dumps(data, ensure_ascii=False)] + [(HERE / name).read_text() for name in ENGINE_FILES]
    inject = (HUD_INJECT % json.dumps(hud, ensure_ascii=False)) if hud else ""
    inject += "try{FW.__autoMotion()}catch(e){console.error(e)};"
    return ";\n".join(parts) + ";\ndocument.addEventListener('DOMContentLoaded',function(){" + style + inject + "});"


async def open_browser():
    from playwright.async_api import async_playwright
    play = await async_playwright().start()
    browser = await play.chromium.launch(args=["--use-angle=swiftshader", "--enable-unsafe-swiftshader", "--ignore-gpu-blocklist", "--font-render-hinting=none", "--disable-lcd-text", "--hide-scrollbars", "--autoplay-policy=no-user-gesture-required"])
    return play, browser


MEDIA_TYPES = (".mp4", ".mov", ".webm", ".mkv", ".m4v", ".avi")


def media_refs(project):
    """Video files the scenes use (found in scene files and project.json)."""
    found = {}
    texts = [(project.dir / "project.json", project.dir)]
    for scene in project.scenes:
        texts.append((project.dir / scene["file"], (project.dir / scene["file"]).parent))
    for extra in (project.dir / "assets").rglob("*.js") if (project.dir / "assets").exists() else []:
        texts.append((extra, project.dir))
    pattern = re.compile(r"""["'`(]([^"'`()\s]+\.(?:mp4|mov|webm|mkv|m4v|avi))["'`)]""", re.I)
    for path, base in texts:
        try:
            text = path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        for ref in pattern.findall(text):
            ref = ref.split("?")[0]
            for candidate in ((project.dir / ref.lstrip("/")) if ref.startswith("/") else (base / ref), project.dir / ref.lstrip("./")):
                candidate = Path(os.path.abspath(candidate))
                if candidate.is_file() and project.dir in candidate.parents and "build" not in candidate.relative_to(project.dir).parts[:1]:
                    found[candidate.relative_to(project.dir).as_posix()] = candidate
                    break
    return found


def prepare_media(project):
    """Makes seek-friendly copies of the videos the scenes use, so every frame can be shown exactly."""
    proxies = {}
    folder = project.build / "proxy"
    for rel, path in media_refs(project).items():
        stat = path.stat()
        key = hashlib.sha1((rel + ":" + str(stat.st_size) + ":" + str(int(stat.st_mtime))).encode()).hexdigest()[:16]
        target = folder / (key + ".mp4")
        if not target.exists():
            folder.mkdir(parents=True, exist_ok=True)
            print("  preparing video " + rel + " ...", flush=True)
            run(["ffmpeg", "-y", "-v", "error", "-i", str(path), "-an", "-vf", "scale='min(1920,iw)':-2:flags=bicubic,format=yuv420p",
                 "-c:v", "libx264", "-preset", "veryfast", "-crf", "17", "-g", "6", "-bf", "0", "-movflags", "+faststart", str(target.with_suffix(".tmp.mp4"))])
            target.with_suffix(".tmp.mp4").replace(target)
        proxies[rel] = target
    return proxies


class FileServer:
    """Serves the project, the engine and video proxies over http://127.0.0.1 (with byte ranges for video)."""

    def __init__(self, project, proxies):
        import http.server
        from urllib.parse import unquote
        root = project.dir
        owner = self

        class Handler(http.server.BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def target(self):
                path = unquote(self.path.split("?", 1)[0].split("#", 1)[0]).lstrip("/")
                if path.startswith("_fw/fonts/"):
                    return (HERE / "fonts" / path[len("_fw/fonts/"):]).resolve()
                if path.startswith("_fw/sfx/"):
                    return (HERE / "sfx" / path[len("_fw/sfx/"):]).resolve()
                if path.startswith("_fw/"):
                    name = path[len("_fw/"):]
                    return (HERE / name) if name in ENGINE_FILES else (HERE / "lib" / name).resolve()
                if path in proxies:
                    return proxies[path]
                found = Path(os.path.abspath(root / path))
                if found != root and root not in found.parents:
                    return None
                return found

            def do_GET(self):
                target = self.target()
                if not target or not target.is_file():
                    self.send_response(404)
                    self.end_headers()
                    return
                size = target.stat().st_size
                kind = mimetypes.guess_type(str(target))[0] or "application/octet-stream"
                if target.suffix in (".js", ".mjs"):
                    kind = "text/javascript"
                start, end = 0, size - 1
                header = self.headers.get("Range")
                if header and header.startswith("bytes="):
                    a, _, b = header[6:].split(",")[0].partition("-")
                    start = int(a) if a else max(0, size - int(b))
                    end = int(b) if a and b else size - 1
                    self.send_response(206)
                    self.send_header("Content-Range", "bytes %d-%d/%d" % (start, end, size))
                else:
                    self.send_response(200)
                self.send_header("Content-Type", kind)
                self.send_header("Accept-Ranges", "bytes")
                self.send_header("Content-Length", str(end - start + 1))
                self.send_header("Access-Control-Allow-Origin", "*")
                self.end_headers()
                try:
                    with open(target, "rb") as handle:
                        handle.seek(start)
                        left = end - start + 1
                        while left > 0:
                            chunk = handle.read(min(1 << 20, left))
                            if not chunk:
                                break
                            self.wfile.write(chunk)
                            left -= len(chunk)
                except (BrokenPipeError, ConnectionResetError):
                    pass

        import threading
        self.httpd = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.httpd.daemon_threads = True
        self.base = "http://127.0.0.1:%d/" % self.httpd.server_address[1]
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()

    def close(self):
        self.httpd.shutdown()


async def open_scene(browser, project, index, timing, draft, scale=1.0, server=None):
    scene_timing = timing["scenes"][index]
    context = await browser.new_context(viewport={"width": project.width, "height": project.height}, device_scale_factor=scale)
    base = server.base
    errors = []
    page = await context.new_page()
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.on("console", lambda message: errors.append("console: " + message.text) if message.type == "error" else None)
    page.on("requestfailed", lambda request: None if "ABORTED" in str(request.failure or "") else errors.append("failed to load " + request.url.replace(base, "") + " (" + str(request.failure) + ")"))
    page.on("response", lambda response: errors.append("missing file " + response.url.replace(base, "")) if response.status == 404 else None)
    await page.add_init_script(init_script(project, index, scene_timing, draft))
    await page.goto(base + project.scenes[index]["file"], wait_until="load", timeout=60000)
    try:
        await asyncio.wait_for(page.evaluate("Promise.all([document.fonts.ready, window.FW ? FW.__ready() : null])"), 30)
        await page.wait_for_timeout(30)
    except Exception as problem:
        errors.append("while loading: " + str(problem)[:300])
    duration = scene_timing["duration"]
    try:
        declared = await page.evaluate("window.FW && FW.scene.durationSet ? FW.duration : 0")
        if declared and declared > duration:
            duration = float(declared)
    except Exception:
        pass
    return context, page, errors, duration


async def seek(page, seconds):
    await page.evaluate("t => window.__fwClock.seek(t)", seconds * 1000.0)


async def grab(page, cdp, quality, fmt="jpeg"):
    shot = await cdp.send("Page.captureScreenshot", {"format": fmt, "quality": quality, "optimizeForSpeed": True} if fmt == "jpeg" else {"format": fmt})
    return base64.b64decode(shot["data"])


# ------------------------------------------------------------------ cache

def assets_signature(project):
    items = []
    for path in sorted(project.dir.rglob("*")):
        if not path.is_file():
            continue
        rel = path.relative_to(project.dir)
        if rel.parts[0] in ("build", "out") or rel.suffix in (".mp4",) and rel.parts[0] != "assets":
            continue
        if rel.parts[0] == "scenes" or rel.name == "project.json":
            continue
        stat = path.stat()
        with open(path, "rb") as handle:
            head = handle.read(65536)
        items.append(str(rel) + ":" + str(stat.st_size) + ":" + hashlib.sha1(head).hexdigest()[:10])
    return hashlib.sha1("\n".join(items).encode()).hexdigest()


def scene_key(project, index, timing, draft, assets):
    scene = project.scenes[index]
    engine = "".join((HERE / name).read_text() for name in ENGINE_FILES)
    parts = [ENGINE, hashlib.sha1(engine.encode()).hexdigest(), (project.dir / scene["file"]).read_text(encoding="utf-8", errors="replace"),
             json.dumps(scene, ensure_ascii=False, sort_keys=True), json.dumps(timing["scenes"][index], ensure_ascii=False, sort_keys=True),
             str(project.width), str(project.height), str(project.fps), str(bool(draft)), assets, project.language, str(project.motion_blur),
             hud_markup(project), json.dumps(hud_states(project)[index], ensure_ascii=False, sort_keys=True), str(project.data.get("auto_motion", True)),
             film_sources(project.dir) if scene.get("film") else ""]
    return hashlib.sha1("\n".join(parts).encode()).hexdigest()[:20]


# ------------------------------------------------------------------ render

async def render_one(browser, project, index, timing, draft, target, progress, server):
    scale = 0.5 if draft else 1.0
    fps = max(10, project.fps // 2) if draft else project.fps
    context, page, errors, duration = await open_scene(browser, project, index, timing, draft, scale, server)
    frames = max(1, int(round(duration * fps)))
    width, height = int(project.width * scale) // 2 * 2, int(project.height * scale) // 2 * 2
    temp = target.with_suffix(".part.mp4")
    blur = None if draft else project.motion_blur
    samples, shutter = blur if blur else (1, 0)
    mix = ("tmix=frames=%d,select='eq(mod(n,%d),%d)',setpts=N/(%d*TB)," % (samples, samples, samples - 1, fps)) if samples > 1 else ""
    encoder = subprocess.Popen([
        "ffmpeg", "-y", "-v", "error", "-f", "image2pipe", "-c:v", "mjpeg", "-framerate", str(fps * samples), "-i", "-",
        "-vf", mix + "scale=%d:%d:flags=lanczos,format=yuv420p" % (width, height), "-r", str(fps),
        "-c:v", "libx264", "-preset", "veryfast" if draft else "medium", "-crf", "26" if draft else "17", "-pix_fmt", "yuv420p", str(temp),
    ], stdin=subprocess.PIPE)
    cdp = await context.new_cdp_session(page)
    quality = 80 if draft else 94
    try:
        for frame in range(frames):
            for sample in range(samples):
                # the moments inside the shutter this frame is made of (one moment when motion blur is off)
                moment = frame + (((sample + 0.5) / samples - 0.5) * shutter if samples > 1 else 0)
                await seek(page, max(0.0, moment) / fps)
                if frame == 0 and sample == 0:
                    errors.extend(await page.evaluate("window.__fwClock.errors()"))
                encoder.stdin.write(await grab(page, cdp, quality))
            if frame % (fps * 2) == 0:
                progress(index, frame, frames)
        errors.extend(await page.evaluate("window.__fwClock.errors()"))
        audio = await page.evaluate("window.FW ? FW.__audio : []")
    finally:
        encoder.stdin.close()
        encoder.wait()
        await context.close()
    if encoder.returncode != 0 or not temp.exists():
        raise RuntimeError("Encoding scene " + str(index + 1) + " failed")
    temp.replace(target)
    return {"index": index, "frames": frames, "fps": fps, "duration": frames / fps, "errors": dedupe(errors), "audio": clean_audio(project, index, audio)}


def clean_audio(project, index, items):
    """Audio of video clips placed in a scene (from FW.clip): resolve paths against the project."""
    out = []
    scene_dir = (project.dir / project.scenes[index]["file"]).parent
    for item in items or []:
        src = str(item.get("src") or "").split("?")[0]
        path = Path(os.path.abspath((project.dir / src.lstrip("/")) if src.startswith("/") else (scene_dir / src)))
        if not path.is_file():
            path = Path(os.path.abspath(project.dir / src))
        if not path.is_file() or project.dir not in path.parents:
            continue
        out.append({"file": path.relative_to(project.dir).as_posix(), "from": float(item.get("from") or 0), "to": item.get("to"),
                    "at": float(item.get("at") or 0), "speed": float(item.get("speed") or 1), "volume": float(item.get("volume", 1)),
                    "clean": bool(item.get("clean")), "captions": item.get("captions", True) is not False})
    return out


def dedupe(errors):
    seen = []
    for item in errors:
        if item and item not in seen:
            seen.append(item)
    return seen[:12]


def parse_range(text, count):
    if not text:
        return list(range(count))
    picked = set()
    for part in str(text).split(","):
        if "-" in part:
            a, b = part.split("-", 1)
            picked.update(range(int(a) - 1, int(b)))
        elif part.strip():
            picked.add(int(part) - 1)
    return sorted(i for i in picked if 0 <= i < count)


async def render_scenes(project, timing, draft, indexes, workers):
    folder = project.build / ("draft" if draft else "scenes")
    folder.mkdir(exist_ok=True)
    assets = assets_signature(project)
    jobs = []
    results = {}
    for index in indexes:
        key = scene_key(project, index, timing, draft, assets)
        target = folder / ("%03d-%s.mp4" % (index + 1, key))
        meta = target.with_suffix(".json")
        if target.exists() and meta.exists():
            results[index] = json.loads(meta.read_text())
            results[index]["file"] = str(target)
            results[index]["cached"] = True
        else:
            jobs.append((index, target, meta))
    if jobs:
        server = FileServer(project, prepare_media(project))
        play, browser = await open_browser()
        limit = asyncio.Semaphore(max(1, workers))
        started = time.time()
        printed = {}

        def progress(index, frame, frames):
            now = time.time()
            if now - printed.get("at", 0) > 5:
                printed["at"] = now
                print("  scene %d: %d/%d frames (%.0fs)" % (index + 1, frame, frames, now - started), flush=True)

        async def job(index, target, meta):
            async with limit:
                info = await render_one(browser, project, index, timing, draft, target, progress, server)
                meta.write_text(json.dumps(info, ensure_ascii=False))
                info["file"] = str(target)
                results[index] = info
                print("  scene %d done (%.1fs of video)%s" % (index + 1, info["duration"], " with errors" if info["errors"] else ""), flush=True)

        try:
            await asyncio.gather(*[job(*item) for item in jobs])
        finally:
            await browser.close()
            await play.stop()
            server.close()
    return results


def caption_chunks(words, max_words, max_chars):
    chunks, current = [], []
    for word in words:
        text = " ".join(w["text"] for w in current + [word])
        if current and (len(current) >= max_words or len(text) > max_chars or word["start"] - current[-1]["end"] > 0.6 or re.search(r"[.!?؟،,:;]$", current[-1]["text"])):
            chunks.append(current)
            current = []
        current.append(word)
    if current:
        chunks.append(current)
    return chunks


def ass_time(seconds):
    cs = int(round(max(0, seconds) * 100))
    return "%d:%02d:%02d.%02d" % (cs // 360000, cs // 6000 % 60, cs // 100 % 60, cs % 100)


def ass_color(hex_color, alpha=0):
    h = hex_color.lstrip("#")
    if len(h) == 3:
        h = "".join(c + c for c in h)
    return "&H%02X%s%s%s" % (alpha, h[4:6], h[2:4], h[0:2])


def write_captions(project, timeline, out_ass, out_srt, silent=False):
    settings = project.data.get("captions", {})
    if (settings is False or (isinstance(settings, dict) and settings.get("enabled") is False)) and not silent:
        return None
    if not isinstance(settings, dict):
        settings = {}
    if silent:
        # no voice could be made: the subtitles carry the story, so they are always on and a little bigger
        settings = dict(settings, size=int(settings.get("size") or min(project.width, project.height) * 0.078))
    vertical = project.height > project.width
    style = settings.get("style", "reveal")
    dim = settings.get("dim", "#9a9aa6")
    accent = settings.get("accent", "#ffd400")
    color = settings.get("color", "#ffffff")
    size = int(settings.get("size", min(project.width, project.height) * (0.068 if vertical else 0.058)))
    margin = int(settings.get("margin", project.height * (0.2 if vertical else 0.075)))
    max_words = int(settings.get("words", 3 if vertical else 5))
    max_chars = int(settings.get("chars", 22 if vertical else 38))
    font = "Vazirmatn Black" if style != "clean" else "Vazirmatn"
    boxed = style in ("box", "reveal") and settings.get("box", True) is not False
    border = 3 if boxed else 1
    outline = max(6, size // 5) if boxed else max(3, size // 14)
    box_color = settings.get("box_color", "#15131f")
    back = ass_color(box_color, 0x30) if boxed else ass_color("#000000", 0x80)
    header = "\n".join([
        "[Script Info]", "ScriptType: v4.00+", "PlayResX: %d" % project.width, "PlayResY: %d" % project.height, "WrapStyle: 2", "ScaledBorderAndShadow: yes", "",
        "[V4+ Styles]",
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding",
        "Style: Cap,%s,%d,%s,%s,%s,%s,0,0,0,0,100,100,0,0,%d,%d,%d,2,60,60,%d,-1" % (font, size, ass_color(color), ass_color(accent), ass_color(box_color, 0x30) if boxed else ass_color("#000000"), back, border, outline, 0 if boxed else 2, margin),
        "", "[Events]", "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text",
    ])
    events, srt = [], []

    def clean(text):
        return text.replace("\\", "").replace("{", "(").replace("}", ")")

    number = 0
    for words in timeline:
        for chunk in caption_chunks(words, max_words, max_chars):
            number += 1
            start, end = chunk[0]["start"], chunk[-1]["end"] + 0.12
            srt.append("%d\n%s --> %s\n%s\n" % (number, srt_time(start), srt_time(end), " ".join(w["text"] for w in chunk)))
            if style in ("clean", "box"):
                events.append("Dialogue: 0,%s,%s,Cap,,0,0,0,,%s" % (ass_time(start), ass_time(end), clean(" ".join(w["text"] for w in chunk))))
                continue
            for i, word in enumerate(chunk):
                a = word["start"] if i else start
                b = chunk[i + 1]["start"] if i + 1 < len(chunk) else end
                parts = []
                for j, other in enumerate(chunk):
                    text = clean(other["text"])
                    if style == "reveal":
                        # said words white, *keywords* in the accent, words still to come dimmed (the short-form look)
                        tint = accent if other.get("key") and j <= i else color if j <= i else dim
                        grow = "\\fscx106\\fscy106" if j == i else ""
                        parts.append("{\\c%s%s}%s{\\fscx100\\fscy100}" % (ass_color(tint), grow, text))
                    elif j == i:
                        parts.append("{\\c%s\\fscx108\\fscy108}%s{\\c%s\\fscx100\\fscy100}" % (ass_color(accent), text, ass_color(color)))
                    elif other.get("key"):
                        parts.append("{\\c%s}%s{\\c%s}" % (ass_color(accent), text, ass_color(color)))
                    else:
                        parts.append(text)
                pop = "{\\fad(60,0)}" if i == 0 else ""
                events.append("Dialogue: 0,%s,%s,Cap,,0,0,0,,%s%s" % (ass_time(a), ass_time(b), pop, " ".join(parts)))
    if not events:
        return None
    out_ass.write_text(header + "\n" + "\n".join(events) + "\n", encoding="utf-8")
    out_srt.write_text("\n".join(srt), encoding="utf-8")
    return out_ass


def srt_time(seconds):
    ms = int(round(max(0, seconds) * 1000))
    return "%02d:%02d:%02d,%03d" % (ms // 3600000, ms // 60000 % 60, ms // 1000 % 60, ms % 1000)


def mix_audio(project, clips, music, total, target):
    """clips: [(file, start, volume)], music: [{file, start, end, volume, fade_in, fade_out, duck}]"""
    if not clips and not music:
        run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo", "-t", str(round(total, 3)), "-c:a", "aac", str(target)])
        return target
    inputs, filters, voice_labels, sfx_labels = [], [], [], []
    for index, clip in enumerate(clips):
        file, start, volume, kind = clip[:4]
        extra = clip[4] if len(clip) > 4 else {}
        if extra.get("from") is not None or extra.get("to") is not None:
            seek_args = ["-ss", "%.3f" % float(extra.get("from") or 0)]
            if extra.get("to") is not None:
                seek_args += ["-to", "%.3f" % float(extra["to"])]
            inputs += seek_args + ["-i", str(file)]
        else:
            inputs += ["-i", str(file)]
        delay = int(max(0, start) * 1000)
        label = ("v" if kind in ("voice", "speech") else "s") + str(index)
        chain = "aresample=48000,aformat=channel_layouts=stereo"
        speed = float(extra.get("speed") or 1)
        while speed > 2.0:
            chain += ",atempo=2.0"
            speed /= 2.0
        while speed < 0.5:
            chain += ",atempo=0.5"
            speed /= 0.5
        if abs(speed - 1) > 0.001:
            chain += ",atempo=%.4f" % speed
        if extra.get("clean"):
            chain += ",highpass=f=80,afftdn=nf=-25,acompressor=threshold=0.08:ratio=3:attack=10:release=200,equalizer=f=3000:t=q:w=1.2:g=2"
        if extra.get("fade", True) and kind == "speech":
            chain += ",afade=t=in:d=0.015"
        filters.append("[%d:a]%s,volume=%.3f,adelay=%d|%d[%s]" % (index, chain, volume, delay, delay, label))
        (voice_labels if kind in ("voice", "speech") else sfx_labels).append("[" + label + "]")
    music_labels = []
    for number, item in enumerate(music):
        index = len(clips) + number
        path = (project.dir / item["file"]).resolve()
        if not path.exists():
            fail("Music file not found: " + item["file"])
        inputs += ["-stream_loop", "-1", "-i", str(path)]
        start = float(item.get("start", 0))
        end = float(item.get("end", total))
        length = max(0.1, min(total, end) - start)
        fade_in = float(item.get("fade_in", 1.0))
        fade_out = float(item.get("fade_out", 2.0))
        delay = int(start * 1000)
        filters.append("[%d:a]aresample=48000,aformat=channel_layouts=stereo,atrim=0:%.3f,volume=%.3f,afade=t=in:st=0:d=%.2f,afade=t=out:st=%.3f:d=%.2f,adelay=%d|%d[m%d]" % (
            index, length, float(item.get("volume", 0.22)), fade_in, max(0, length - fade_out), fade_out, delay, delay, number))
        music_labels.append("[m%d]" % number)
    last = []
    if voice_labels:
        filters.append("".join(voice_labels) + "amix=inputs=%d:normalize=0,apad,atrim=0:%.3f[voice]" % (len(voice_labels), total))
    if music_labels:
        filters.append("".join(music_labels) + "amix=inputs=%d:normalize=0,apad,atrim=0:%.3f[music]" % (len(music_labels), total))
        if voice_labels and project.data.get("duck", True) is not False:
            filters.append("[voice]asplit=2[voice1][key]")
            filters.append("[music][key]sidechaincompress=threshold=0.025:ratio=10:attack=15:release=450[ducked]")
            last += ["[voice1]", "[ducked]"]
        else:
            if voice_labels:
                last.append("[voice]")
            last.append("[music]")
    elif voice_labels:
        last.append("[voice]")
    last += sfx_labels
    if len(last) > 1:
        filters.append("".join(last) + "amix=inputs=%d:normalize=0,apad,atrim=0:%.3f[mix]" % (len(last), total))
    else:
        filters.append(last[0] + "apad,atrim=0:%.3f[mix]" % total)
    filters.append("[mix]loudnorm=I=-14:TP=-1.5:LRA=11,aresample=48000[out]")
    script = target.with_suffix(".filter")
    script.write_text(";".join(filters))
    run(["ffmpeg", "-y", "-v", "error"] + inputs + ["-filter_complex_script", str(script), "-map", "[out]", "-c:a", "aac", "-b:a", "192k", str(target)])
    return target


def assemble(project, timing, results, indexes, draft, output):
    fps = max(10, project.fps // 2) if draft else project.fps
    default = project.data.get("transition", {"type": "fade", "duration": 0.4})
    starts, length = [], 0.0
    plan = []
    for position, index in enumerate(indexes):
        info = results[index]
        scene = project.scenes[index]
        trans = scene.get("transition", default) if position > 0 else {"type": "cut"}
        if isinstance(trans, str):
            trans = {"type": trans}
        kind = trans.get("type", "fade")
        dur = float(trans.get("duration", 0.4)) if kind != "cut" else 0.0
        dur = min(dur, info["duration"] * 0.45, (plan[-1]["duration"] * 0.45) if plan else 0)
        kind = TRANSITION_NAMES.get(kind, kind)
        if kind != "cut" and kind not in XFADE:
            kind = "fade"
        start = length - dur
        plan.append({"index": index, "file": info["file"], "duration": info["duration"], "type": kind, "trans": dur, "start": start})
        length = start + info["duration"]
    total = length
    work = project.build / "assemble"
    work.mkdir(exist_ok=True)
    # video chain
    inputs, filters = [], []
    for number, item in enumerate(plan):
        inputs += ["-i", item["file"]]
        filters.append("[%d:v]settb=AVTB,fps=%d,format=yuv420p[s%d]" % (number, fps, number))
    current, cur_len = "[s0]", plan[0]["duration"]
    for number, item in enumerate(plan[1:], 1):
        label = "[c%d]" % number
        if item["type"] == "cut" or item["trans"] <= 0:
            filters.append("%s[s%d]concat=n=2:v=1:a=0%s" % (current, number, label))
            cur_len = cur_len + item["duration"]
        else:
            filters.append("%s[s%d]xfade=transition=%s:duration=%.3f:offset=%.3f%s" % (current, number, item["type"], item["trans"], cur_len - item["trans"], label))
            cur_len = cur_len + item["duration"] - item["trans"]
        current = label
    # captions and audio
    timeline, clips = [], []
    for item in plan:
        scene_t = timing["scenes"][item["index"]]
        for line in scene_t["lines"]:
            clips.append((project.dir / line["file"], item["start"] + line["start"], float(line.get("volume", 1.0)), "voice"))
            if project.scenes[item["index"]].get("captions", True) is not False:
                timeline.append([{"text": w["text"], "start": item["start"] + w["start"], "end": item["start"] + w["end"], "key": bool(w.get("key"))} for w in line["words"]])
        for sound in results[item["index"]].get("audio") or []:
            path = project.dir / sound["file"]
            if not has_audio(path):
                continue
            clips.append((path, item["start"] + sound["at"], sound["volume"], "speech", sound))
            if sound.get("captions") and project.scenes[item["index"]].get("captions", True) is not False:
                words = transcript_words(project, path)
                if words:
                    a, b = sound["from"], sound["to"] if sound["to"] is not None else 1e9
                    mapped = [{"text": w["text"], "start": item["start"] + sound["at"] + (w["start"] - a) / sound["speed"], "end": item["start"] + sound["at"] + (w["end"] - a) / sound["speed"]}
                              for w in words if w["start"] >= a - 0.02 and w["end"] <= b + 0.05]
                    if mapped:
                        timeline.append(mapped)
        for sfx in project.scenes[item["index"]].get("sfx") or []:
            name = str(sfx.get("file") or "")
            path = (HERE / "sfx" / (name[3:] + ".mp3")) if name.startswith("fw:") else (project.dir / name).resolve()
            if path.exists():
                clips.append((path, item["start"] + float(sfx.get("at", 0)), float(sfx.get("volume", 0.8)), "sfx"))
            else:
                print("WARNING: sound effect not found: " + sfx["file"])
    music = []
    for entry in list(project.data.get("music") or []) + scene_music(project):
        if isinstance(entry, str):
            entry = {"file": entry} if not entry.startswith("fw:music:") else {"mood": entry[9:]}
        entry = dict(entry)
        for key in ("start", "end"):
            ref = entry.get(key + "_scene")
            if ref is not None:
                position = [p for p in plan if p["index"] == int(ref) - 1]
                if position:
                    entry[key] = position[0]["start"] + (position[0]["duration"] if key == "end" else 0)
        if entry.get("mood") and not entry.get("file"):
            start = float(entry.get("start", 0))
            end = float(entry.get("end", total))
            entry["file"] = str(composed(project, str(entry["mood"]), max(2.0, end - start), int(entry.get("seed", 1))))
            entry.setdefault("volume", 0.32)
            entry.setdefault("fade_in", 0.8)
            entry.setdefault("fade_out", 1.2)
            entry.setdefault("duck", True)
        music.append(entry)
    ass = write_captions(project, timeline, work / "captions.ass", output.with_suffix(".srt"), silent=bool(timing.get("silent")))
    post = current
    if ass:
        fonts = HERE / "fonts"
        filters.append("%ssubtitles=filename=%s:fontsdir=%s[cap]" % (current, str(ass).replace(":", "\\:"), str(fonts).replace(":", "\\:")))
        post = "[cap]"
    audio = mix_audio(project, clips, music, total, work / "audio.m4a")
    # chapters
    chapters = [(p["start"], project.scenes[p["index"]]["chapter"]) for p in plan if project.scenes[p["index"]].get("chapter")]
    meta_args = []
    if chapters:
        if chapters[0][0] > 0.5:
            chapters.insert(0, (0.0, project.data.get("title") or "Intro"))
        meta = [";FFMETADATA1", "title=" + str(project.data.get("title", ""))]
        for number, (start, title) in enumerate(chapters):
            end = chapters[number + 1][0] if number + 1 < len(chapters) else total
            meta += ["[CHAPTER]", "TIMEBASE=1/1000", "START=%d" % int(start * 1000), "END=%d" % int(end * 1000), "title=" + str(title)]
        (work / "chapters.meta").write_text("\n".join(meta) + "\n", encoding="utf-8")
        output.with_name(output.stem + "-chapters.txt").write_text("\n".join(stamp(s if n else 0) + " " + t for n, (s, t) in enumerate(chapters)) + "\n", encoding="utf-8")
        meta_args = ["-i", str(work / "chapters.meta"), "-map_metadata", str(len(plan) + 1), "-map_chapters", str(len(plan) + 1)]
    script = work / "video.filter"
    script.write_text(";".join(filters))
    command = ["ffmpeg", "-y", "-v", "error"] + inputs + ["-i", str(audio)] + meta_args + [
        "-filter_complex_script", str(script), "-map", post, "-map", "%d:a" % len(plan),
        "-c:v", "libx264", "-preset", "veryfast" if draft else ("slow" if total < 300 else "medium"), "-crf", "26" if draft else "18", "-pix_fmt", "yuv420p", "-r", str(fps),
        "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", "-t", "%.3f" % total, str(output)]
    run(command)
    return plan, total, bool(ass), chapters


_audio_cache = {}


def has_audio(path):
    key = str(path)
    if key not in _audio_cache:
        out = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "a", "-show_entries", "stream=index", "-of", "csv=p=0", str(path)], stdout=subprocess.PIPE, text=True).stdout.strip()
        _audio_cache[key] = bool(out)
    return _audio_cache[key]


def media_key(path):
    stat = Path(path).stat()
    return hashlib.sha1((Path(path).name + ":" + str(stat.st_size)).encode()).hexdigest()[:12]


def transcript_path(project, path):
    return project.build / "transcripts" / (Path(path).stem + "-" + media_key(path) + ".json")


def transcript_words(project, path):
    target = transcript_path(project, path)
    if not target.exists():
        return []
    data = json.loads(target.read_text(encoding="utf-8"))
    return data.get("words") or []


def zip_source(project, output):
    import zipfile
    target = output.with_name(output.stem + "-source.zip")
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as archive:
        for path in sorted(project.dir.rglob("*")):
            rel = path.relative_to(project.dir)
            if not path.is_file() or rel.parts[0] in ("build", "out") or path.resolve() == output.resolve() or path.suffix == ".zip":
                continue
            archive.write(path, str(Path(project.dir.name) / rel))
        archive.writestr(project.dir.name + "/README.txt", README_SOURCE)
    return target


README_SOURCE = """This is the full source of the video, made with Forkwise Motion.

project.json  - size, fps, voices, the list of scenes, music and caption settings
scenes/       - one HTML page per scene (HTML, CSS, SVG, canvas or WebGL). Open one in a browser to see it.
assets/       - images, sounds and other files used by the scenes

To change the video, edit these files and ask Forkwise to render it again.
"""


def command_render(args):
    if not getattr(args, "no_lint", False):
        problems = lint_project(args.project)
        if print_lint(problems, "Project check (before rendering)", limit=12):
            print("Refusing to render: the BLOCK problems above make the video impossible (missing files, code that does not exist).")
            sys.exit(1)
    project = Project(args.project)
    started = time.time()
    timing = ensure_timing(project)
    if not getattr(args, "no_lint", False):
        print("Inspecting the scenes (frozen stretches, text layout)...")
        try:
            report = asyncio.run(inspect_scenes(project, timing))
            frozen = print_inspection(project, report, limit=10)
            if frozen:
                print("Rendering anyway. After the render, fix the frozen stretches above and render those scenes again (--scenes).")
        except Exception as problem:
            print("Inspection skipped: %s" % str(problem)[:300])
    if timing.get("warning"):
        print("WARNING: " + timing["warning"])
    if timing.get("providers"):
        print("Voices made with: " + ", ".join("%s (%d lines)" % kv for kv in sorted(timing["providers"].items())))
    for message in timing.get("notes") or []:
        print("NOTE: " + message)
    indexes = parse_range(args.scenes, len(project.scenes))
    print("Rendering %d scene(s) at %dx%d, %d fps%s..." % (len(indexes), project.width, project.height, project.fps, " (draft: half size, half fps)" if args.draft else ""), flush=True)
    try:
        results = asyncio.run(render_scenes(project, timing, args.draft, indexes, args.workers))
    except Exception as problem:
        print("RENDER FAILED: %s: %s" % (type(problem).__name__, str(problem)[:600]), flush=True)
        traceback.print_exc(limit=6)
        sys.exit(2)
    output = Path(args.output).resolve()
    output.parent.mkdir(parents=True, exist_ok=True)
    plan, total, captions, chapters = assemble(project, timing, results, indexes, args.draft, output)
    print("Done: %s (%s, %.1f s) in %.0f s" % (output, stamp(total), total, time.time() - started))
    problems = 0
    for item in plan:
        info = results[item["index"]]
        line = "  %2d. %-34s %6.2fs at %s%s" % (item["index"] + 1, project.scenes[item["index"]]["file"][-34:], item["duration"], stamp(item["start"]), "  (cached)" if info.get("cached") else "")
        print(line)
        for error in info.get("errors") or []:
            problems += 1
            print("      ERROR: " + error[:400])
    if captions:
        print("Subtitles: burned in, also saved as " + output.with_suffix(".srt").name)
    if chapters:
        print("Chapters: " + output.with_name(output.stem + "-chapters.txt").name)
    if not args.draft:
        print("Source: " + zip_source(project, output).name)
    if timing.get("silent"):
        print("WARNING: some voice lines are silent (no voice service could speak). Subtitles were burned in so the story still reads.")
    for message in timing.get("notes") or []:
        print("NOTE: " + message)
    if problems:
        print("There were %d page error(s). Fix them in the scene files and render again." % problems)


def command_scenes(args):
    """Lists or renders scene clips without assembling (used to spread work over cloud machines)."""
    project = Project(args.project)
    timing = ensure_timing(project)
    indexes = parse_range(args.scenes, len(project.scenes))
    folder = project.build / ("draft" if args.draft else "scenes")
    folder.mkdir(exist_ok=True)
    if args.list:
        assets = assets_signature(project)
        out = []
        for index in indexes:
            key = scene_key(project, index, timing, args.draft, assets)
            name = "%03d-%s.mp4" % (index + 1, key)
            out.append({"index": index, "key": key, "file": str((folder / name).relative_to(project.dir)), "cached": (folder / name).exists() and (folder / name).with_suffix(".json").exists()})
        print(json.dumps(out))
        return
    asyncio.run(render_scenes(project, timing, args.draft, indexes, args.workers))


FILLERS = {"um", "uh", "umm", "uhh", "uhm", "erm", "er", "ah", "ahh", "hmm", "mm", "mhm", "eh"}


def find_media(project, name):
    for candidate in (project.dir / name, Path(name)):
        if candidate.is_file():
            return candidate.resolve()
    fail("Media file not found: " + name)


def command_transcribe(args):
    project = Project(args.project)
    path = find_media(project, args.media)
    target = transcript_path(project, path)
    if target.exists() and not args.force:
        data = json.loads(target.read_text(encoding="utf-8"))
    else:
        try:
            from faster_whisper import WhisperModel
        except ImportError:
            fail("Speech recognition is not installed here. Transcription runs on the cloud renderer.")
        print("Transcribing %s with the %s model..." % (path.name, args.model), flush=True)
        model = WhisperModel(args.model, device="cpu", compute_type="int8", cpu_threads=os.cpu_count() or 4)
        segments, info = model.transcribe(str(path), language=args.language or None, word_timestamps=True, vad_filter=True, beam_size=5)
        words, segs = [], []
        for seg in segments:
            segs.append({"start": round(seg.start, 3), "end": round(seg.end, 3), "text": seg.text.strip()})
            for w in seg.words or []:
                text = w.word.strip()
                if text:
                    words.append({"text": text, "start": round(w.start, 3), "end": round(w.end, 3), "p": round(w.probability, 2)})
        data = {"file": path.relative_to(project.dir).as_posix() if project.dir in path.parents else str(path), "language": info.language,
                "duration": round(info.duration, 3), "words": words, "segments": segs}
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    print("Transcript of %s: language %s, %s, %d words. Saved to %s" % (path.name, data["language"], stamp(data["duration"]), len(data["words"]), target.relative_to(project.dir)))
    for seg in data["segments"]:
        print("[%7.2f-%7.2f] %s" % (seg["start"], seg["end"], seg["text"]))


def command_cuts(args):
    project = Project(args.project)
    path = find_media(project, args.media)
    words = transcript_words(project, path)
    if not words:
        fail("No transcript for " + args.media + " yet. Run transcribe first.")
    ranges, current = [], None
    for w in words:
        plain = re.sub(r"[^\w']", "", w["text"].lower())
        if args.fillers and plain in FILLERS:
            continue
        if current and w["start"] - current["to"] <= args.gap:
            current["to"] = w["end"]
            current["text"] += " " + w["text"]
        else:
            if current:
                ranges.append(current)
            current = {"from": w["start"], "to": w["end"], "text": w["text"]}
    if current:
        ranges.append(current)
    for i, r in enumerate(ranges):
        r["from"] = round(max(0, r["from"] - args.pad, ranges[i - 1]["to"] if i else 0), 3)
        r["to"] = round(r["to"] + args.pad, 3)
    kept = sum(r["to"] - r["from"] for r in ranges)
    total = words[-1]["end"]
    print(json.dumps(ranges, ensure_ascii=False))
    print("Kept %s of %s in %d pieces (gaps over %.2f s%s removed)." % (stamp(kept), stamp(total), len(ranges), args.gap, " and filler words" if args.fillers else ""))


def command_proxies(args):
    project = Project(args.project)
    made = prepare_media(project)
    print(json.dumps({rel: path.name for rel, path in made.items()}))


def command_beats(args):
    """Beat times of a music track, to cut and animate on the beat."""
    import numpy as np
    project = Project(args.project)
    path = find_media(project, args.media)
    rate = 22050
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(path), "-ac", "1", "-ar", str(rate), "-f", "f32le", "-"], stdout=subprocess.PIPE).stdout
    signal = np.frombuffer(raw, dtype=np.float32)
    if signal.size < rate:
        fail("Could not read audio from " + args.media)
    hop, size = 512, 2048
    frames = 1 + (signal.size - size) // hop
    window = np.hanning(size).astype(np.float32)
    spectra = np.abs(np.fft.rfft(np.lib.stride_tricks.sliding_window_view(signal, size)[::hop][:frames] * window, axis=1))
    flux = np.maximum(0, np.diff(np.log1p(spectra), axis=0)).sum(axis=1)
    flux = (flux - flux.mean()) / (flux.std() + 1e-9)
    fps = rate / hop
    # tempo from autocorrelation between 70 and 180 BPM
    ac = np.correlate(flux, flux, mode="full")[flux.size - 1:]
    lags = np.arange(ac.size)
    lo, hi = int(fps * 60 / 180), int(fps * 60 / 70)
    lag = lo + int(np.argmax(ac[lo:hi]))
    a, b, c = ac[lag - 1], ac[lag], ac[lag + 1]
    exact = lag + (0.5 * (a - c) / (a - 2 * b + c) if (a - 2 * b + c) != 0 else 0)
    bpm = 60 * fps / exact
    # beat phase: the offset with the strongest onsets on the grid
    best, phase = -1, 0
    for offset in range(lag):
        score = flux[offset::lag].sum()
        if score > best:
            best, phase = score, offset
    beats = [round((phase + i * exact) / fps, 3) for i in range(int((flux.size - phase) / exact) + 1)]
    strong = [round(i / fps, 3) for i in range(1, flux.size - 1) if flux[i] > 2.0 and flux[i] >= flux[i - 1] and flux[i] >= flux[i + 1]]
    print("Tempo about %.1f BPM, %d beats over %s." % (bpm, len(beats), stamp(signal.size / rate)))
    print("beats: " + json.dumps(beats[:400]))
    print("accents (strong hits): " + json.dumps(strong[:200]))


def command_voice(args):
    project = Project(args.project)
    timing = make_voices(project)
    if timing.get("warning"):
        print("WARNING: " + timing["warning"])
    total = 0
    for index, scene in enumerate(timing["scenes"]):
        print("Scene %d (%s): %.2f s" % (index + 1, project.scenes[index]["file"], scene["duration"]))
        for line in scene["lines"]:
            print("   %5.2f-%5.2f  %s: %s" % (line["start"], line["end"], line["who"], line["text"][:90]))
        total += scene["duration"]
    print("Total about %s before transitions. Timings are in build/timing.json and in FW.lines inside each scene." % stamp(total))


async def capture(project, timing, items, draft=False):
    """items: [(scene index, [times])] -> [(scene index, time, png bytes, errors)]"""
    server = FileServer(project, prepare_media(project))
    play, browser = await open_browser()
    out = []
    try:
        for index, times in items:
            context, page, errors, duration = await open_scene(browser, project, index, timing, draft, 0.5, server)
            cdp = await context.new_cdp_session(page)
            step = 1.0 / project.fps
            t = 0.0
            for want in sorted(min(x, max(0, duration - step)) for x in times):
                while t + step < want:
                    t += step
                    await seek(page, t)
                await seek(page, want)
                t = want
                out.append((index, want, await grab(page, cdp, 88), errors))
            errors.extend(await page.evaluate("window.__fwClock.errors()"))
            await context.close()
    finally:
        await browser.close()
        await play.stop()
        server.close()
    return out


LAYOUT_JS = r"""
(opts) => {
  const W = opts.w, H = opts.h, out = []
  const seen = (el) => {
    let o = 1
    for (let e = el; e && e.nodeType === 1; e = e.parentElement) {
      const cs = getComputedStyle(e)
      if (cs.display === "none" || cs.visibility === "hidden") return 0
      o *= Number(cs.opacity)
    }
    return o
  }
  const texts = []
  document.querySelectorAll("body *").forEach((el) => {
    if (el.closest("#fw-hud") && !opts.hud) return
    if (["SCRIPT", "STYLE", "svg"].includes(el.tagName)) return
    const own = Array.from(el.childNodes).filter((n) => n.nodeType === 3).map((n) => n.textContent).join("").trim()
    if (own.length < 2) return
    const r = el.getBoundingClientRect()
    if (r.width < 4 || r.height < 4) return
    const o = seen(el)
    if (o < 0.35) return
    const size = parseFloat(getComputedStyle(el).fontSize) * (r.height / Math.max(1, el.offsetHeight || r.height))
    texts.push({ el, r, text: own.replace(/\s+/g, " ").slice(0, 40), size })
  })
  for (const t of texts) {
    const r = t.r
    const inside = Math.max(0, Math.min(r.right, W) - Math.max(r.left, 0)) * Math.max(0, Math.min(r.bottom, H) - Math.max(r.top, 0))
    const area = r.width * r.height
    if (area > 0 && inside / area < 0.85 && inside / area > 0) out.push(["cut", t.text])
    if (inside > 0 && t.size < H * opts.small) out.push(["small", t.text, Math.round(t.size)])
    if (opts.captions && r.bottom > H * 0.83 && r.top < H * 0.97 && inside > 0 && !t.el.closest("#fw-hud")) out.push(["captions", t.text])
  }
  for (let i = 0; i < texts.length; i++) for (let j = i + 1; j < texts.length; j++) {
    const a = texts[i], b = texts[j]
    if (a.el.contains(b.el) || b.el.contains(a.el)) continue
    const w = Math.min(a.r.right, b.r.right) - Math.max(a.r.left, b.r.left)
    const h = Math.min(a.r.bottom, b.r.bottom) - Math.max(a.r.top, b.r.top)
    if (w <= 0 || h <= 0) continue
    const small = Math.min(a.r.width * a.r.height, b.r.width * b.r.height)
    if (small > 0 && (w * h) / small > 0.25) out.push(["overlap", a.text, b.text])
  }
  return out
}
"""


def picture_change(shots):
    """Largest mean difference (0-255) between the given frames, at a small size."""
    from PIL import Image, ImageChops, ImageStat
    import io
    images = [Image.open(io.BytesIO(x)).convert("L").resize((240, 136)) for x in shots]
    worst = 0.0
    for i in range(len(images)):
        for j in range(i + 1, len(images)):
            worst = max(worst, ImageStat.Stat(ImageChops.difference(images[i], images[j])).mean[0])
    return worst


def merge_spans(spans, end):
    spans = sorted([max(0.0, a), min(end, b)] for a, b in spans if b > 0 and a < end)
    merged = []
    for a, b in spans:
        if merged and a <= merged[-1][1] + 0.05:
            merged[-1][1] = max(merged[-1][1], b)
        else:
            merged.append([a, b])
    return merged


def still_gaps(spans, duration, limit):
    """The stretches longer than `limit` seconds in which nothing in the scene moves."""
    gaps, at = [], 0.0
    for a, b in merge_spans(spans, duration):
        if a - at > limit:
            gaps.append((round(at, 1), round(a, 1)))
        at = max(at, b)
    if duration - 0.6 - at > limit:
        gaps.append((round(at, 1), round(duration, 1)))
    return gaps


async def inspect_scenes(project, timing, limit=5.0, step=1.0):
    """Opens every scene without rendering it: where it stands still while the voice talks, and text that is
    cut off by the frame, too small, hidden under the subtitles or on top of other text."""
    server = FileServer(project, prepare_media(project))
    play, browser = await open_browser()
    captions = project.data.get("captions", {}) is not False and (project.data.get("captions") or {}).get("enabled", True) is not False
    report = []
    try:
        for index, scene in enumerate(project.scenes):
            context, page, errors, duration = await open_scene(browser, project, index, timing, True, 0.5, server)
            entry = {"index": index, "duration": duration, "gaps": [], "layout": {}, "errors": []}
            try:
                spans = await page.evaluate("window.FW && FW.__activity ? FW.__activity() : [[0, 1e9]]")
                # judge the scene itself, not the automatic camera life
                # judge what is in the scene, not the camera: a camera drifting over a still picture is still a still picture
                await page.evaluate("document.querySelectorAll('*').forEach(r => { if (r.__fwDrift) r.__fwDrift.length = 0; if (r.__fwCam) r.__fwCam.splice(0, r.__fwCam.length, { t: 0, x: 0, y: 0, zoom: 1, rotate: 0, shake: 0 }) })")
                spoken = sum(len(l.get("words") or []) for l in timing["scenes"][index]["lines"])
                if not scene.get("static") and spoken and duration > limit + 1:
                    for a, b in still_gaps(spans, duration, limit):
                        # custom code or particles may still move things there: compare the pictures
                        shots = []
                        for at in (a + 0.3, (a + b) / 2, b - 0.3):
                            await seek(page, at)
                            shots.append(await page.screenshot(type="jpeg", quality=60))
                        if picture_change(shots) < 3.5:
                            entry["gaps"].append((a, b))
                t = 0.4
                while t < duration:
                    await seek(page, t)
                    for item in await page.evaluate(LAYOUT_JS, {"w": project.width, "h": project.height, "small": 0.0145, "captions": captions, "hud": True}):
                        entry["layout"].setdefault(tuple(item), round(t, 1))
                    t += step
                entry["errors"] = dedupe(errors + await page.evaluate("window.__fwClock.errors()"))
            except Exception as problem:
                entry["errors"].append("inspect: " + str(problem)[:200])
            await context.close()
            report.append(entry)
    finally:
        await browser.close()
        await play.stop()
        server.close()
    return report


def print_inspection(project, report, limit=40):
    """Prints the findings, the worst first and at most `limit` lines of layout warnings in all.
    Returns the number of frozen stretches (scenes that stand still while the voice talks)."""
    blocking = 0
    printed = {"layout": 0}
    words = {"cut": 'text cut off by the edge of the frame: "%s"', "small": 'text too small to read on a phone (%spx): "%s"',
             "captions": 'text under the subtitles: "%s"', "overlap": 'text on top of other text: "%s" and "%s"'}
    for entry in report:
        where = "scene %d (%s)" % (entry["index"] + 1, project.scenes[entry["index"]]["file"])
        for a, b in entry["gaps"]:
            blocking += 1
            print("  ERROR %s: nothing moves from %.1fs to %.1fs (%.0f s) while the voice talks" % (where, a, b, b - a))
        shown = 0
        for item, at in sorted(entry["layout"].items(), key=lambda kv: kv[1]):
            if shown >= 4 or printed["layout"] >= limit:
                break
            printed["layout"] += 1
            kind = item[0]
            text = words[kind] % ((item[2], item[1]) if kind == "small" else item[1:]) if kind != "overlap" else words[kind] % (item[1], item[2])
            print("  warn  %s at %.1fs: %s" % (where, at, text))
            shown += 1
        for error in entry["errors"][:3]:
            print("  ERROR %s: %s" % (where, error[:220]))
    hidden = sum(len(e["layout"]) for e in report) - printed["layout"]
    if hidden > 0:
        print("  (%d more layout warning(s) not shown)" % hidden)
    if blocking:
        print("Frozen stretches lose viewers. Put a move on the words said there: FW.enter(el, \"word\", \"pop\"), FW.focus(el, \"word\"),")
        print("FW.count(el, 0, 100, \"word\"), a character action, or a new background. A scene that must hold still: \"static\": true.")
    return blocking


def command_inspect(args):
    project = Project(args.project)
    timing = ensure_timing(project)
    report = asyncio.run(inspect_scenes(project, timing))
    blocking = print_inspection(project, report)
    print("Inspection: %d frozen stretch(es), %d layout warning(s). They do not stop a render, but fix them for a better video." % (blocking, sum(len(e["layout"]) for e in report)))
    if blocking:
        sys.exit(1)


def contact_sheet(shots, output, columns, labels):
    from PIL import Image, ImageDraw
    import io
    Path(output).parent.mkdir(parents=True, exist_ok=True)
    images = [Image.open(io.BytesIO(data)).convert("RGB") for (_, _, data, _) in shots]
    w, h = images[0].size
    scale = min(1.0, 2400 / (w * columns))
    tw, th = int(w * scale), int(h * scale)
    rows = math.ceil(len(images) / columns)
    sheet = Image.new("RGB", (columns * tw + (columns + 1) * 8, rows * (th + 30) + 8), (24, 24, 28))
    draw = ImageDraw.Draw(sheet)
    for number, image in enumerate(images):
        x = 8 + (number % columns) * (tw + 8)
        y = 8 + (number // columns) * (th + 30)
        sheet.paste(image.resize((tw, th)), (x, y))
        draw.text((x + 4, y + th + 6), labels[number], fill=(230, 230, 235))
    sheet.save(output)


def command_still(args):
    project = Project(args.project)
    timing = ensure_timing(project)
    index = int(args.scene) - 1
    if index < 0 or index >= len(project.scenes):
        fail("There is no scene " + str(args.scene))
    duration = timing["scenes"][index]["duration"]
    times = [float(x) for x in args.at.split(",")] if args.at else [round(duration * p, 2) for p in (0.05, 0.3, 0.55, 0.8, 0.98)]
    shots = asyncio.run(capture(project, timing, [(index, times)]))
    contact_sheet(shots, args.output, min(len(shots), 3 if project.height > project.width else 2) if len(shots) > 1 else 1, ["scene %d  t=%.2fs" % (index + 1, t) for (_, t, _, _) in shots])
    print("Saved %s (%d frame(s) of scene %d, %.2f s long)" % (args.output, len(shots), index + 1, duration))
    errors = dedupe(shots[0][3]) if shots else []
    for error in errors:
        print("ERROR in scene: " + error[:400])


def command_board(args):
    project = Project(args.project)
    timing = ensure_timing(project)
    items = [(i, [round(timing["scenes"][i]["duration"] * 0.55, 2)]) for i in range(len(project.scenes))]
    shots = asyncio.run(capture(project, timing, items))
    labels = []
    for (index, t, _, _) in shots:
        line = timing["scenes"][index]["lines"][0]["text"] if timing["scenes"][index]["lines"] else project.scenes[index].get("note", "")
        labels.append("%d. %.1fs  %s" % (index + 1, timing["scenes"][index]["duration"], re.sub(r"[^\x20-\x7e]", "", line)[:40]))
    contact_sheet(shots, args.output, 4 if project.height <= project.width else 6, labels)
    total = sum(s["duration"] for s in timing["scenes"])
    print("Storyboard saved to %s: %d scenes, about %s" % (args.output, len(shots), stamp(total)))
    for (index, t, _, errors) in shots:
        for error in dedupe(errors):
            print("ERROR in scene %d: %s" % (index + 1, error[:300]))


def command_check(args):
    video = Path(args.video)
    if not video.exists():
        fail("No video at " + str(video))
    info = json.loads(run(["ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", str(video)]))
    length = float(info["format"]["duration"])
    vstream = next((s for s in info["streams"] if s["codec_type"] == "video"), None)
    astream = next((s for s in info["streams"] if s["codec_type"] == "audio"), None)
    print("Length: %s (%.2f s)" % (stamp(length), length))
    if vstream:
        print("Picture: %sx%s, %s fps, %s" % (vstream["width"], vstream["height"], vstream.get("r_frame_rate"), vstream["codec_name"]))
    if astream:
        out = subprocess.run(["ffmpeg", "-v", "info", "-i", str(video), "-af", "volumedetect", "-vn", "-f", "null", "-"], stderr=subprocess.PIPE, text=True).stderr
        mean = re.search(r"mean_volume: (-?[\d.]+)", out)
        peak = re.search(r"max_volume: (-?[\d.]+)", out)
        mean_v = float(mean.group(1)) if mean else -91
        print("Sound: mean %.1f dB, peak %.1f dB%s" % (mean_v, float(peak.group(1)) if peak else -91, " (SILENT)" if mean_v < -60 else ""))
    else:
        print("Sound: none")
    count = max(4, int(args.count))
    step = length / count
    sheet_dir = Path(args.output).with_suffix("")
    sheet_dir.mkdir(parents=True, exist_ok=True)
    files = []
    for i in range(count):
        target = sheet_dir / ("f%02d.jpg" % i)
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-ss", "%.3f" % (step * (i + 0.5)), "-i", str(video), "-frames:v", "1", "-q:v", "3", str(target)])
        if target.exists():
            files.append((0, step * (i + 0.5), target.read_bytes(), []))
    columns = 4 if vstream and int(vstream["width"]) >= int(vstream["height"]) else 6
    contact_sheet(files, args.output, columns, [stamp(t) + " (%.1fs)" % t for (_, t, _, _) in files])
    shutil.rmtree(sheet_dir, ignore_errors=True)
    print("Contact sheet: %s (%d frames in order)" % (args.output, len(files)))


# ------------------------------------------------------------------ lint (runs before every render)

ARABIC = re.compile(r"[؀-ۿݐ-ݿﭐ-﷿ﹰ-﻿]")
LATIN = re.compile(r"[A-Za-z]")
RTL_LANGS = ("fa", "ar", "ur", "ps", "he", "ckb")
# Calls that actually move something. A scene with none of these is a still frame.
MOVES = ("tween", "keys", "fromTo", "from", "to", "set", "stagger", "onFrame", "camera",
         "draw", "trim", "typewriter", "count", "particles", "split", "clip", "sequence", "puppet", "focus", "push", "shake", "wide", "enter", "exit")
MAX_SCENE = 20.0


def scene_music(project):
    """Scenes that name a mood ("music": "tense") get original music, one piece per run of scenes in one mood."""
    entries = []
    current = None
    for index, scene in enumerate(project.scenes):
        mood = scene.get("music") if isinstance(scene.get("music"), str) else None
        if mood and current and current["mood"] == mood and current["end_scene"] == index:
            current["end_scene"] = index + 1
            continue
        if mood:
            current = {"mood": mood, "start_scene": index + 1, "end_scene": index + 1, "seed": index + 1}
            entries.append(current)
        else:
            current = None
    return entries


def composed(project, mood, seconds, seed=1):
    """A cached original track for a mood and a length (made by composer.py)."""
    import composer
    target = project.build / "music" / ("%s-%d-%d.wav" % (re.sub(r"[^a-z0-9]+", "", mood.lower()) or "hopeful", int(round(seconds * 10)), seed))
    if not target.exists():
        composer.make(mood.lower(), seconds, target, seed)
    return target


FILM_SETS = ("day-meadow", "sunset-hills", "night-city", "city-day", "rainy-street", "ocean", "space", "desert", "forest", "mountains",
             "office", "classroom", "studio", "snowy")
FILM_ACTIONS = ("walk-in", "run-in", "wave", "jump", "raise", "celebrate", "think", "sad", "surprised", "idle")


def fw_api():
    """Every name the engine really puts on FW, read from the shipped JS so this never drifts."""
    names = set()
    here = Path(__file__).resolve().parent
    for js in sorted(here.glob("*.js")):
        try:
            text = js.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        names |= set(re.findall(r"\bFW\.([A-Za-z_][A-Za-z0-9_]*)\s*=", text))
        for block in re.findall(r"Object\.assign\(\s*FW\s*,\s*\{(.*?)\n\s*\}\)", text, re.S):
            names |= set(re.findall(r"^\s*([A-Za-z_][A-Za-z0-9_]*)\s*[:(]", block, re.M))
        for block in re.findall(r"defineProperty\(\s*FW\s*,\s*\"([A-Za-z_][A-Za-z0-9_]*)\"", text):
            names.add(block)
    # always-present reading surface
    names |= {"scene", "lines", "words", "duration", "t", "width", "height", "fps", "ease",
              "progress", "language", "index", "data"}
    return names


def script_of(text):
    return "rtl" if len(ARABIC.findall(text)) > len(LATIN.findall(text)) else "ltr"


def shadowing(text, api):
    """Names in a project file that reimplement FW instead of using it. Shared art helpers
    (a function that returns an SVG) are fine; a second copy of sky/hills/character is not."""
    found = []
    for name in sorted(set(re.findall(r"function\s+FW_([A-Za-z0-9_]*)", text))):
        if name and name.lower() in api:
            found.append(("FW_" + name, "FW." + name + " already does this"))
    for match in re.finditer(r"window\.([A-Za-z_][A-Za-z0-9_]*)\s*=\s*\{(.*?)\n?\s*\}", text, re.S):
        holder, block = match.group(1), match.group(2)
        if holder in ("FW", "FW_SCENE"):
            continue
        keys = {k for k in re.findall(r"([A-Za-z_][A-Za-z0-9_]*)\s*:", block)}
        clash = sorted(k for k in keys if k.lower() in api)
        if len(clash) >= 2:
            found.append(("window." + holder, "it re-does FW." + ", FW.".join(clash)))
    return found


CUE_PATTERNS = (
    r"\bFW\.(?:at|on|find)\(\s*([\"'`])(.+?)\1",
    r"\bFW\.(?:focus|enter|exit|typewriter|draw|stagger)\(\s*(?:[\"'`][^\"'`]*[\"'`]|[^,()\"'`]+?)\s*,\s*([\"'`])(.+?)\3",
    r"\bFW\.(?:shake|push|wide)\(\s*([\"'`])(.+?)\5",
    r"\bt\s*:\s*([\"'])(.+?)\7",
    r"\.(?:walk|run|wave|jump|look|move|pose|face|talk|blink)\(\s*([\"'])(.+?)\9",
)


def cue_strings(html):
    """Word cues written in a scene: FW.at("two"), FW.enter(el, "nobody"), { t: "real number" }, sara.wave("hello")."""
    found = []
    for match in re.finditer("|".join(CUE_PATTERNS), html):
        groups = [g for g in match.groups()]
        for i in range(1, len(groups), 2):
            if groups[i]:
                found.append(groups[i])
    return [f for f in found if "${" not in f]


def phrase_spoken(want, spoken):
    for exact in (True, False):
        for i in range(len(spoken) - len(want) + 1):
            if all((spoken[i + j] == w) if exact else (spoken[i + j].startswith(w) or (w.startswith(spoken[i + j]) and len(spoken[i + j]) > 2))
                   for j, w in enumerate(want)):
                return True
    return False


def voices_spec_items(table):
    for who, spec in (table or {}).items():
        yield who, ({"voice": spec} if isinstance(spec, str) else dict(spec or {}))


SCRIPTS = {"hangul": r"[\uac00-\ud7af\u1100-\u11ff]", "cyrillic": r"[\u0400-\u04ff]", "cjk": r"[\u4e00-\u9fff\u3040-\u30ff]",
           "devanagari": r"[\u0900-\u097f]", "greek": r"[\u0370-\u03ff]", "hebrew": r"[\u0590-\u05ff]", "thai": r"[\u0e00-\u0e7f]"}
OWN_SCRIPTS = {"ko": "hangul", "ru": "cyrillic", "uk": "cyrillic", "zh": "cjk", "ja": "cjk", "hi": "devanagari", "el": "greek", "he": "hebrew", "th": "thai"}


def foreign_script(text, language):
    """Words written in an alphabet the video's language does not use (a common slip of weaker models)."""
    own = OWN_SCRIPTS.get((language or "en").split("-")[0])
    found = []
    for name, pattern in SCRIPTS.items():
        if name != own:
            found += [w for w in re.findall(r"\S*" + pattern + r"\S*", text)]
    return found


def lint_project(folder):
    """Static check of a project before anything is rendered. Returns a list of
    {level, where, what, fix}. level is 'error' (render is refused) or 'warn'."""
    out = []
    def bad(where, what, fix, fatal=False):
        # fatal: the video cannot be made (a file is missing, code calls what does not exist). The rest are quality
        # errors: the render still goes ahead and lists them, because refusing sent weak models round in circles.
        out.append({"level": "error", "where": where, "what": what, "fix": fix, "fatal": fatal})
    def note(where, what, fix):
        out.append({"level": "warn", "where": where, "what": what, "fix": fix})

    project = Project(folder)
    root = project.dir
    data = project.data
    language = (project.language or "en").split("-")[0].lower()
    want = "rtl" if language in RTL_LANGS else "ltr"
    api = fw_api()
    lower_api = {name.lower() for name in api}
    voices = data.get("voices") or {}

    # --- project.json ------------------------------------------------
    for who, spec in voices_spec_items(voices):
        service = globals()["voices"].provider_of(spec)
        if service != "edge" and not globals()["voices"].key(service):
            note("voices.%s" % who, '"%s" is a %s voice but no %s key is in the secrets' % (spec.get("voice"), service, service),
                 "It will fall back to the free Edge voice. Ask the user to add the key in Settings > Secrets, or pick an Edge voice.")
    total = 0.0
    spoken = 0
    referenced = set()
    for index, scene in enumerate(project.scenes):
        where = "scene %d (%s)" % (index + 1, scene.get("file"))
        referenced.add(str(scene.get("file") or "").replace("\\", "/"))
        lines = scene.get("lines") or []
        said = sum(len(str(line.get("text") or "").split()) for line in lines)
        spoken += said
        declared = scene.get("duration")
        length = float(declared) if isinstance(declared, (int, float)) else max(4.0, said / 2.4 + 1.0)
        total += length

        if isinstance(declared, (int, float)) and float(declared) > MAX_SCENE:
            bad(where, "lasts %.0f s; one scene is one shot or one idea" % float(declared),
                "Split it into scenes of 4-15 s. An 8 minute video is 60-120 scenes, not 6.")
        if not lines and length > 10 and not scene.get("static"):
            bad(where, "no lines and %.0f s long: that is %.0f s of silence on one shot" % (length, length),
                'Give it lines, or shorten it, or set "static": true if the silence is deliberate.')
        for line in lines:
            who = line.get("who") or "narrator"
            if who not in voices:
                bad(where, 'speaker "%s" is not in "voices"' % who,
                    'Add "%s" to "voices" in project.json, or use one of: %s.' % (who, ", ".join(sorted(voices)) or "none defined"), fatal=True)
            text = str(line.get("text") or "")
            if text.strip() and script_of(text) != want:
                bad(where, '"language" is "%s" but this line is written in the other script: %s'
                    % (project.language, text[:60]),
                    "The voices for %s cannot read it. Write the dialogue in %s, or change \"language\"."
                    % (project.language, project.language))

    if spoken and total > 30:
        rate = spoken / total
        if rate < 0.5:
            bad("project.json", "%d words of dialogue over %.0f s (%.2f words/second)" % (spoken, total, rate),
                "Normal narration is about 2.5 words/second. Write the script the video actually needs, "
                "or cut the length. As it stands most of the video is silence.")
        elif rate < 1.2:
            note("project.json", "%.2f words/second is sparse (normal is about 2.5)" % rate,
                 "Check that the long gaps are deliberate.")

    hud = data.get("hud")
    if hud:
        ref = hud if isinstance(hud, str) else str((hud or {}).get("file") or "")
        if not (root / ref).is_file():
            bad("project.json hud", "the HUD file %s is missing" % (ref or "(none)"),
                'Write it (an HTML page with <b data-hud="age"></b> or <b data-hud-count="money"></b>), or remove "hud".', fatal=True)

    # --- scene files -------------------------------------------------
    scenes_dir = root / "scenes"
    on_disk = {("scenes/" + p.name) for p in scenes_dir.glob("*.html")} if scenes_dir.is_dir() else set()
    hud_ref = data.get("hud") if isinstance(data.get("hud"), str) else str((data.get("hud") or {}).get("file") or "")
    referenced.add(hud_ref.replace("\\", "/"))
    for orphan in sorted(on_disk - referenced):
        note(orphan, "on disk but not used by project.json", "Add it to \"scenes\" or delete the file.")

    for index, scene in enumerate(project.scenes):
        rel = str(scene.get("file") or "")
        where = "scene %d (%s)" % (index + 1, rel)
        path = root / rel
        if not path.exists():
            bad(where, "file is missing", "Write " + rel + " or remove the scene from project.json.", fatal=True)
            continue
        html = path.read_text(encoding="utf-8", errors="ignore")
        if scene.get("film"):
            # A film scene: the engine stages it, from film.js when it is written there, otherwise from this entry.
            sources = film_sources(root)
            name = str(scene.get("name") or "")
            written = bool(name) and re.search(r"FW\.film\.scene\(\s*['\"`]" + re.escape(name) + r"['\"`]", sources)
            for name_used in sorted(set(re.findall(r"\bFW\.([A-Za-z_][A-Za-z0-9_]*)", sources)) - api):
                bad(where, "film code calls FW.%s, which does not exist" % name_used, "Check the engine names in the video-making skill.", fatal=True)
            if not written:
                if scene.get("set") and str(scene["set"]) not in FILM_SETS and not re.search(r"FW\.worlds\.define\(\s*['\"`]" + re.escape(str(scene["set"])), sources):
                    note(where, 'set "%s" is not a built-in set or one defined with FW.worlds.define' % scene["set"], "Built-in sets: " + ", ".join(FILM_SETS) + ".")
                for item in scene.get("cast") or []:
                    action = (item or {}).get("action") if isinstance(item, dict) else None
                    if action and action not in FILM_ACTIONS:
                        note(where, 'cast action "%s" is not known' % action, "Actions: " + ", ".join(FILM_ACTIONS) + ".")
                continue
            html = html + "\n" + sources

        used = set(re.findall(r"\bFW\.([A-Za-z_][A-Za-z0-9_]*)", html))
        for name in sorted(used - api):
            bad(where, "calls FW.%s, which does not exist" % name,
                "Use the real helpers: " + ", ".join("FW." + n for n in sorted(api)[:14]) + " ... (see the video-making skill).", fatal=True)

        if not (used & set(MOVES)) and not scene.get("static") and not scene.get("film"):
            bad(where, "nothing in it animates",
                "Every shot moves. Add at least a camera drift (FW.camera) and one FW.tween / FW.keys / "
                'FW.fromTo, or set "static": true if a frozen frame is really what you want.')

        for own, why in shadowing(html, lower_api):
            bad(where, "defines %s: %s" % (own, why),
                "Call FW directly from the scene. Only FW is driven by the render clock, so a home-made "
                "copy renders nothing or renders the same frame every time.")

        for number, line in enumerate(scene.get("lines") or [], 1):
            raw = line if isinstance(line, str) else str(line.get("text") or "")
            alien = foreign_script(raw, language)
            if alien:
                bad(where + " line %d" % number, "has words in another alphabet: " + ", ".join(alien[:6]),
                    "The voice will read them wrongly or skip them. Rewrite them in the video's language.")
            latin = [w for w in re.findall(r"[A-Za-zÀ-ÿ]{3,}", raw) if not w.isupper()] if language in ("fa", "ar", "ur", "ps") else []
            if latin:
                note(where + " line %d" % number, "Latin words in a %s line: %s" % (language, ", ".join(sorted(set(latin))[:6])),
                     "Keep only names the viewer should hear in English; translate the rest.")
            if len(raw.split()) > 45:
                note(where + " line %d" % number, "one line of %d words" % len(raw.split()),
                     "Split it into lines of one or two sentences and mark the words that carry a picture with *stars*, so moves can land on them.")
        spoken = []
        for line in scene.get("lines") or []:
            raw = line if isinstance(line, str) else str(line.get("text") or "")
            spoken += [norm_word(w) for w in split_keys(raw)[0].split()]
        spoken = [w for w in spoken if w]
        for query in cue_strings(html):
            phrase = re.sub(r"\s*(:(start|end))?\s*(@\d+)?\s*([+-]\s*\d*\.?\d+)?\s*$", "", query)
            if not phrase or re.fullmatch(r"-?\d*\.?\d+", phrase.strip()):
                continue
            want = [norm_word(w) for w in phrase.split() if norm_word(w)]
            if want and not phrase_spoken(want, spoken):
                bad(where, 'cues the words "%s", which are not in its lines' % phrase,
                    "A cue must be words this scene actually says (" + (" ".join(spoken[:24]) or "it has no lines") + "). Fix the spelling or the line.")
        uses_cues = bool(re.search(r"\bFW\.(at|on|keywords|find|focus|enter|lines|words)\b", html)) or bool(cue_strings(html))
        said_here = len(spoken)
        if said_here >= 14 and not uses_cues and not scene.get("static"):
            note(where, "%d spoken words and nothing timed to them" % said_here,
                 'Put the moves on the words: FW.enter("#crowd", "nobody", "pop"), FW.focus("#two", "two people"), '
                 'FW.count(el, 0, 23, "real number"). A new visual beat every 1-2 s is what keeps people watching.')
        trans = scene.get("transition")
        kind = (trans.get("type") if isinstance(trans, dict) else trans) if trans else None
        if kind and kind != "cut" and kind not in XFADE and kind not in TRANSITION_NAMES:
            note(where, 'transition "%s" is unknown, so it becomes a fade' % kind,
                 "Use cut, fade, flash, dip, whip, push, zoom, iris, pixel, blur, slice or an ffmpeg xfade name.")

        if re.search(r"\b(setTimeout|setInterval|requestAnimationFrame)\s*\(", html):
            bad(where, "uses setTimeout, setInterval or requestAnimationFrame",
                "The renderer sets the clock for each frame; a real-time timer never fires at the right moment, so the "
                "element stays blank in the video. Draw from the time with FW.onFrame(t => ...) or FW.tween / FW.keys.")
        if re.search(r"@keyframes|[^-\w]animation\s*:", html):
            note(where, "uses a CSS animation",
                 "CSS animations run on the browser's own clock and stay frozen or jump in the render. Use FW.tween / FW.keys.")

        ids = re.findall(r'\bid\s*=\s*"([^"]+)"', html)
        for duplicate in sorted({i for i in ids if ids.count(i) > 1}):
            bad(where, 'id "%s" is used more than once' % duplicate,
                "Ids must be unique on a page or FW.tween and getElementById hit the wrong element.")

        for ref in re.findall(r'<script[^>]+src\s*=\s*"([^"]+)"', html):
            if ref.startswith(("http:", "https:", "//", "/_fw/")):
                if ref.startswith(("http", "//")):
                    bad(where, "loads %s from the internet" % ref,
                        "The page must not fetch anything. Put the file in assets/ and load it from there.")
                continue
            if not ((root / ref.lstrip("/")) if ref.startswith("/") else (path.parent / ref)).resolve().exists():
                bad(where, "loads %s, which does not exist" % ref,
                    "Create the file or fix the path (scenes/ is one level below the project folder).", fatal=True)

    # --- music and sound files ---------------------------------------
    scene_count = len(project.scenes)
    for number, track in enumerate(data.get("music") or []):
        ref = str((track or {}).get("file") or "")
        where = "music %d (%s)" % (number + 1, ref)
        if ref and not ref.startswith("fw:") and not (root / ref).exists():
            bad(where, "file is missing",
                "Put the audio file there, or remove the entry. The renderer cannot invent music; use a track the user gave you or none.", fatal=True)
        last = (track or {}).get("end_scene")
        if isinstance(last, int) and last > scene_count:
            note(where, "ends at scene %d but the project has %d scenes" % (last, scene_count), "Fix start_scene and end_scene.")
    for index, scene in enumerate(project.scenes):
        for effect in scene.get("sfx") or []:
            ref = str((effect or {}).get("file") or "")
            if ref and not ref.startswith("fw:") and not (root / ref).exists():
                bad("scene %d sfx (%s)" % (index + 1, ref), "file is missing", "Use a built-in fw: sound or add the file.", fatal=True)

    # --- shared helper files ----------------------------------------
    for js in sorted((root / "assets").glob("*.js")) if (root / "assets").is_dir() else []:
        text = js.read_text(encoding="utf-8", errors="ignore")
        rel = "assets/" + js.name
        for own, why in shadowing(text, lower_api):
            bad(rel, "defines %s: %s" % (own, why),
                "Delete it and call FW.* from the scenes. Keep assets/*.js for your own SVG art (a function "
                "that returns an element), shared colours and constants - those are welcome.")
        for name in sorted(set(re.findall(r"\bFW\.([A-Za-z_][A-Za-z0-9_]*)", text)) - api):
            bad(rel, "calls FW.%s, which does not exist" % name, "Check the helper names in the video-making skill.", fatal=True)

    # --- stray folders ------------------------------------------------
    for extra in sorted(root.glob("*/assets")):
        if extra.resolve() != (root / "assets").resolve():
            note(str(extra.relative_to(root)), "a second assets folder",
                 "Keep one assets/ next to project.json; scenes load it as ../assets/.")

    return out


def print_lint(problems, title="Project check", limit=30):
    """Prints blocking problems first, then quality errors, then warnings, at most `limit` items in all.
    Returns the number of blocking (fatal) problems."""
    fatal = [p for p in problems if p["level"] == "error" and p.get("fatal")]
    errors = [p for p in problems if p["level"] == "error" and not p.get("fatal")]
    warns = [p for p in problems if p["level"] == "warn"]
    print("%s: %d blocking, %d error(s), %d warning(s)" % (title, len(fatal), len(errors), len(warns)))
    shown = 0
    for item in fatal + errors + warns:
        if shown >= limit:
            print("  ... and %d more (fix the ones above first)" % (len(fatal) + len(errors) + len(warns) - shown))
            break
        label = "BLOCK" if item.get("fatal") else ("ERROR" if item["level"] == "error" else "warn")
        print("  %-5s %s" % (label, item["where"]))
        print("        %s" % item["what"])
        print("        fix: %s" % item["fix"])
        shown += 1
    return len(fatal)


def command_lint(args):
    problems = lint_project(args.project)
    count = print_lint(problems)
    if not problems:
        print("Nothing to fix. The project is ready to render.")
    if count or any(p["level"] == "error" for p in problems):
        sys.exit(1)


EXAMPLE_SCENE = """<!doctype html>
<html lang="{lang}" dir="{dir}">
<head>
<meta charset="utf-8">
<style>
  #stage {{ position: absolute; inset: 0; overflow: hidden; background: #07090a; }}
  .layer {{ position: absolute; inset: -200px; }}
  #title {{ position: absolute; left: 120px; top: 440px; margin: 0; color: #f4f4f0;
            font-size: 96px; font-weight: 700; letter-spacing: -0.03em; }}
  #sub {{ position: absolute; left: 124px; top: 580px; margin: 0; color: #9aa09c; font-size: 36px; }}
  #bar {{ position: absolute; left: 124px; top: 548px; width: 0; height: 4px; background: #4ade80; }}
</style>
</head>
<body>
<div id="stage">
  <div class="layer" data-depth="0.2" id="sky"></div>
  <div class="layer" data-depth="1" id="world"></div>
  <h1 id="title">{title}</h1>
  <div id="bar"></div>
  <p id="sub">{sub}</p>
</div>
<script>
  // This file is the pattern to copy. Three rules it follows:
  //
  // 1. Everything is a function of time. Never CSS animations, never setTimeout: the renderer
  //    draws frame N by setting the clock to N/fps, so only FW.* is in sync with the voices.
  // 2. Something moves in every second of the shot, not just at the start. The camera drifts for
  //    the whole scene; the accent bar keeps growing; the background never sits still.
  // 3. Entrances are staggered and eased. Nothing appears all at once, nothing moves linearly.

  FW.sky("#sky", {{ time: "night" }})
  FW.stars("#sky", {{ count: 60 }})

  // text: staggered, eased, slightly offset in time so the eye lands on the title first
  FW.fromTo("#title", {{ opacity: 0, y: 48, blur: 10 }}, {{ opacity: 1, y: 0, blur: 0 }}, 0.25, 0.9, "outQuart")
  FW.fromTo("#sub", {{ opacity: 0, y: 28 }}, {{ opacity: 1, y: 0 }}, 0.55, 0.8, "outQuart")

  // a graphic that keeps moving for the whole shot, not a one-second entrance
  FW.fromTo("#bar", {{ width: 0 }}, {{ width: 420 }}, 0.4, FW.duration - 0.6, "inOutSine")

  // a slow push that never stops: this is what stops a shot looking like a slide
  FW.camera("#stage", [{{ t: 0, zoom: 1.06, x: -18 }}, {{ t: FW.duration, zoom: 1, x: 0 }}])

  // If this scene has voice lines, start actions on the word they belong to:
  //   const line = FW.lines[0]
  //   if (line) FW.fromTo("#sub", {{ scale: 1 }}, {{ scale: 1.04 }}, line.start, 0.3, "outBack")
</script>
</body>
</html>
"""


FILM_EXAMPLE = """// film.js: the scenes you write yourself, with the whole engine in hand (see the video-making skill).
// A scene in project.json with a "name" and no "file" runs the builder of that name here; a name with no
// builder is staged by the director from its project.json entry (set, cast, title, counter, list, music).
// Your own characters go in cast/*.js (FW.cast.define), your own places in worlds/*.js (FW.worlds.define).

FW.film.scene("opening", (s) => {
  const set = s.set("sunset-hills")
  const hero = s.cast("hero", { x: -200 })
  hero.walk(0.2, 2.6, { to: 760 }).move(0.2, 2.6, { x: 760 })
  hero.raise("{keyword}", 1.8).hold("flag", { color: "#ffd60a", text: "1" })
  s.title("{title}", { style: "{style}", at: 0.3, enter: "slam" })
  s.cam.focus(hero, "{keyword}", { zoom: 1.5, dur: 0.6, hold: 1.2 })
  s.fx.confetti("{keyword}")
})
"""

CAST_EXAMPLE = """// cast/hero.js: a character design used by name: s.cast("hero") or "cast": [{ "design": "hero" }].
// Every option of FW.character works here; add your own details with c.add("head", "<path .../>").
FW.cast.define("hero", { kind: "{kind}", top: "#2a9d8f", hair: { style: "short", color: "#2b1d14" }, height: 470 })
"""


def command_init(args):
    folder = Path(args.project)
    if getattr(args, "mode", "film") == "film":
        return init_film(folder, args)
    (folder / "scenes").mkdir(parents=True, exist_ok=True)
    (folder / "assets").mkdir(exist_ok=True)
    rtl = args.language in RTL
    if not (folder / "project.json").exists():
        project = {
            "title": "Untitled", "size": args.size, "fps": 30, "language": args.language,
            "voices": {"narrator": {"voice": DEFAULT_VOICES.get(args.language, DEFAULT_VOICES["en"]), "rate": "+0%"}},
            "transition": {"type": "fade", "duration": 0.4},
            "captions": {"style": "reveal"},
            "music": [],
            "scenes": [{"file": "scenes/01-opening.html", "duration": 4, "lines": []}],
        }
        (folder / "project.json").write_text(json.dumps(project, ensure_ascii=False, indent=2), encoding="utf-8")
    scene = folder / "scenes" / "01-opening.html"
    if not scene.exists():
        scene.write_text(EXAMPLE_SCENE.format(
            lang=args.language, dir="rtl" if rtl else "ltr",
            title="عنوان" if rtl else "Title",
            sub="زیرنویس" if rtl else "One line under it"), encoding="utf-8")
    print("Project ready in " + str(folder) + ". Edit project.json and the scene files.")
    print("scenes/01-opening.html is a working example: copy its shape (FW.* only, movement across the whole "
          "shot, staggered eased entrances, a camera that never stops).")
    print("Run `fwmotion.py lint .` whenever you like; a render runs it first and refuses to start if it fails.")



def command_music(args):
    import composer
    composer.make(args.mood, args.seconds, args.output, args.seed)
    print("Wrote %s (%s, %.1f s)" % (args.output, args.mood, args.seconds))


def init_film(folder, args):
    """A film project: project.json lists the scenes (directed or named in film.js), the engine stages them."""
    (folder / "cast").mkdir(parents=True, exist_ok=True)
    (folder / "worlds").mkdir(exist_ok=True)
    (folder / "assets").mkdir(exist_ok=True)
    rtl = args.language in RTL
    keyword = "آغاز" if rtl else "began"
    if not (folder / "project.json").exists():
        project = {
            "title": "Untitled", "size": args.size, "fps": 30, "language": args.language,
            "voices": {"narrator": {"voice": DEFAULT_VOICES.get(args.language, DEFAULT_VOICES["en"]), "rate": "+0%"}},
            "transition": {"type": "flash", "duration": 0.3},
            "captions": {"style": "reveal"},
            "scenes": [
                {"name": "opening", "music": "hopeful",
                 "lines": [{"who": "narrator", "text": ("همه‌چیز از یک رؤیا *%s* شد." % keyword) if rtl else ("It all *%s* with one dream." % keyword)}]},
                {"name": "numbers", "set": "night-city", "music": "hopeful",
                 "lines": [{"who": "narrator", "text": "در ده سال، *میلیون‌ها* نفر از آن استفاده کردند." if rtl else "In ten years, *millions* of people used it."}],
                 "counter": {"from": 0, "to": 1000000, "prefix": "", "suffix": "+", "at": "میلیون‌ها" if rtl else "millions"},
                 "cast": [{"kind": "woman", "x": "right", "action": "celebrate"}]},
            ],
        }
        (folder / "project.json").write_text(json.dumps(project, ensure_ascii=False, indent=2), encoding="utf-8")
    if not (folder / "film.js").exists():
        (folder / "film.js").write_text(FILM_EXAMPLE.replace("{keyword}", keyword).replace("{title}", "رؤیا" if rtl else "THE DREAM")
                                        .replace("{style}", "persian" if rtl else "headline"), encoding="utf-8")
    if not (folder / "cast" / "hero.js").exists():
        (folder / "cast" / "hero.js").write_text(CAST_EXAMPLE.replace("{kind}", "man"), encoding="utf-8")
    print("Film project ready in " + str(folder) + ":")
    print("  project.json  the script: scenes in order, their lines (*keyword* marks a beat), set, cast, title, counter, list, music mood")
    print("  film.js       scenes you write yourself with the engine (scene 1 \"opening\" is an example); scene 2 is staged by the director")
    print("  cast/, worlds/  your own character designs and places")
    print("Next: write the script, then `voice`, then `board` to look, then `render`.")


# ------------------------------------------------------------------ doctor

def doctor_checks(deep=True):
    """Everything rendering needs, checked one by one. Returns a list of {name, ok, detail, fix, required}.
    Nothing here changes the machine: it only looks, so it is safe to run before every render."""
    import importlib.util
    import platform
    import shutil as _shutil
    checks = []

    def add(name, ok, detail="", fix="", required=True):
        checks.append({"name": name, "ok": bool(ok), "detail": detail, "fix": fix, "required": required})

    add("python", sys.version_info >= (3, 9), platform.python_version(), "Use Python 3.9 or newer.")
    for tool in ("ffmpeg", "ffprobe"):
        found = _shutil.which(tool)
        add(tool, found, found or "not found", "Install ffmpeg (apt-get install -y ffmpeg).")
    version = ""
    try:
        from importlib.metadata import version as _version
        version = _version("playwright")
    except Exception:
        pass
    add("playwright (python package)", bool(version), version or "not installed", "pip install playwright==1.49.1")
    if version and deep:
        problem = ""
        started = time.time()
        try:
            async def probe():
                play, browser = await open_browser()
                try:
                    page = await browser.new_page(viewport={"width": 320, "height": 240})
                    await page.set_content("<body style='background:#123'>ok</body>")
                    shot = await page.screenshot(type="jpeg")
                    return len(shot)
                finally:
                    await browser.close()
                    await play.stop()
            size = asyncio.run(probe())
            add("chromium starts and draws", size > 500, "%d bytes in %.1fs" % (size, time.time() - started), "Run: python3 -m playwright install chromium")
        except Exception as problem_text:
            problem = str(problem_text).strip().splitlines()
            problem = " ".join(problem[:3])[:300] if problem else "failed"
            fix = "Run: python3 -m playwright install chromium"
            if "Host system is missing dependencies" in problem or "shared libraries" in problem or ".so" in problem:
                fix = "Chromium is missing system libraries. As root run: python3 -m playwright install-deps chromium"
            elif "Executable doesn't exist" in problem:
                fix = "The browser does not match the installed playwright package. Run: python3 -m playwright install chromium (do not upgrade playwright by hand)."
            add("chromium starts and draws", False, problem, fix)
    add("edge-tts (voices)", importlib.util.find_spec("edge_tts") is not None, "installed" if importlib.util.find_spec("edge_tts") else "not installed", "pip install edge-tts", required=False)
    for name, label in (("gemini", "Gemini voices (GEMINI_API_KEY)"), ("elevenlabs", "ElevenLabs voices (ELEVENLABS_API_KEY)"), ("openai", "OpenAI voices (OPENAI_API_KEY)")):
        add(label, bool(voices.key(name)), "key found" if voices.key(name) else "no key", "Add the key in Settings > Secrets to use these voices.", required=False)
    add("pillow (images)", importlib.util.find_spec("PIL") is not None, "", "pip install pillow", required=False)
    add("numpy", importlib.util.find_spec("numpy") is not None, "", "pip install numpy", required=False)
    add("faster-whisper (transcripts)", importlib.util.find_spec("faster_whisper") is not None, "", "pip install faster-whisper (only needed to edit the user's own footage)", required=False)
    fonts = ""
    if _shutil.which("fc-list"):
        fonts = subprocess.run(["fc-list"], stdout=subprocess.PIPE, text=True).stdout
    add("Persian fonts", ("Vazir" in fonts) or ("Noto Sans Arabic" in fonts) or (HERE / "fonts").exists(), "", "apt-get install -y fonts-vazirmatn fonts-noto-core", required=False)
    cpus = os.cpu_count() or 1
    free = _shutil.disk_usage(str(Path.cwd())).free / 1e9
    add("disk space", free > 2, "%.1f GB free" % free, "A render needs a few GB for frames. Free some space.")
    add("cpu", True, "%d cores" % cpus, "", required=False)
    return checks


def command_doctor(args):
    checks = doctor_checks(deep=not args.quick)
    width = max(len(item["name"]) for item in checks)
    for item in checks:
        mark = "ok  " if item["ok"] else ("FAIL" if item["required"] else "warn")
        print("%s %s  %s" % (mark, item["name"].ljust(width), item["detail"]))
        if not item["ok"] and item["fix"]:
            print("      fix: " + item["fix"])
    broken = [item for item in checks if item["required"] and not item["ok"]]
    print(json.dumps({"ok": not broken, "problems": [{"name": item["name"], "detail": item["detail"], "fix": item["fix"]} for item in broken],
                      "warnings": [item["name"] for item in checks if not item["ok"] and not item["required"]]}))
    sys.exit(0 if not broken else 3)


def command_draw(argv):
    """Forkwise Draw (pycairo frames piped to ffmpeg): fwmotion.py draw init|check|still|render ..."""
    import fwdraw
    fwdraw.main(argv)


def main():
    if len(sys.argv) > 1 and sys.argv[1] == "draw":
        sys.path.insert(0, str(HERE))
        command_draw(sys.argv[2:])
        return
    parser = argparse.ArgumentParser(description="Forkwise Motion")
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("init")
    p.add_argument("project")
    p.add_argument("--size", default="16:9")
    p.add_argument("--language", default="en")
    p.add_argument("--mode", default="film", choices=["film", "pages"])
    p = sub.add_parser("music")
    p.add_argument("mood")
    p.add_argument("seconds", type=float)
    p.add_argument("-o", "--output", required=True)
    p.add_argument("--seed", type=int, default=1)
    p = sub.add_parser("voice")
    p.add_argument("project")
    p = sub.add_parser("still")
    p.add_argument("project")
    p.add_argument("--scene", required=True)
    p.add_argument("--at", default="")
    p.add_argument("-o", "--output", required=True)
    p = sub.add_parser("board")
    p.add_argument("project")
    p.add_argument("-o", "--output", required=True)
    p = sub.add_parser("lint")
    p.add_argument("project")
    p = sub.add_parser("inspect")
    p.add_argument("project")
    p = sub.add_parser("render")
    p.add_argument("project")
    p.add_argument("-o", "--output", required=True)
    p.add_argument("--draft", action="store_true")
    p.add_argument("--no-lint", action="store_true", dest="no_lint")
    p.add_argument("--scenes", default="")
    p.add_argument("--workers", type=int, default=default_workers())
    p = sub.add_parser("scenes")
    p.add_argument("project")
    p.add_argument("--draft", action="store_true")
    p.add_argument("--scenes", default="")
    p.add_argument("--list", action="store_true")
    p.add_argument("--workers", type=int, default=default_workers())
    p = sub.add_parser("transcribe")
    p.add_argument("project")
    p.add_argument("media")
    p.add_argument("--model", default=os.environ.get("FW_WHISPER_MODEL", "medium"))
    p.add_argument("--language", default="")
    p.add_argument("--force", action="store_true")
    p = sub.add_parser("cuts")
    p.add_argument("project")
    p.add_argument("media")
    p.add_argument("--gap", type=float, default=0.45)
    p.add_argument("--pad", type=float, default=0.08)
    p.add_argument("--fillers", action="store_true")
    p = sub.add_parser("proxies")
    p.add_argument("project")
    p = sub.add_parser("beats")
    p.add_argument("project")
    p.add_argument("media")
    p = sub.add_parser("check")
    p.add_argument("video")
    p.add_argument("-o", "--output", required=True)
    p.add_argument("-n", "--count", default=12)
    p = sub.add_parser("doctor")
    p.add_argument("--quick", action="store_true", help="skip starting the browser")
    args = parser.parse_args()
    {"doctor": command_doctor, "init": command_init, "music": command_music, "voice": command_voice, "still": command_still, "board": command_board, "render": command_render, "lint": command_lint, "inspect": command_inspect, "check": command_check, "scenes": command_scenes, "transcribe": command_transcribe, "cuts": command_cuts, "proxies": command_proxies, "beats": command_beats}[args.command](args)


if __name__ == "__main__":
    main()
