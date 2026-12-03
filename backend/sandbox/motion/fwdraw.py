#!/usr/bin/env python3
"""Forkwise Draw: frame-by-frame motion graphics in Python (pycairo), piped straight to ffmpeg.

Think of it as a small After Effects for explainers, promos, data stories and long videos: every frame
is drawn from the time `t` alone, so there is no browser, no timeline drift and no frame that depends
on a previous one. The same project renders the same video every time, on any machine.

A project is one file, draw.py:

    CONFIG = {"width": 1920, "height": 1080, "fps": 30, "xfade": 0.5}
    def intro(k, c, t, d):               # k = kit (helpers), c = cairo context, t = seconds into the beat, d = beat length
        k.headline(c, t, ["Hello"], y=520, size=120)
    BEATS = [("intro", 5.0, intro)]       # (name, seconds, function)

Commands:  init DIR | check DIR | still DIR --at 3.2 -o out.png | render DIR -o out.mp4 [--audio a.wav]
"""
import argparse
import importlib.util
import json
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent

try:
    import cairo
    import numpy as np
except ImportError as problem:  # pragma: no cover - reported by check/doctor
    cairo = None
    np = None
    IMPORT_PROBLEM = str(problem)
else:
    IMPORT_PROBLEM = ""

if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))
from drawbase import TAU, clamp, hexcolor, lerp, eo, eoq, ei, eio, eob, elastic, bounce, smooth, ent, outro, keys, hash01, mixc  # noqa: E402
from drawfx import FXMixin  # noqa: E402
from drawcast import CastMixin  # noqa: E402
from drawsync import SyncMixin, DrawProject, get_timing, build_audio, align_voice  # noqa: E402

DEFAULT_THEME = {
    "bg": "#07090A", "ink": "#F4F4F0", "sec": "#9AA09C", "mut": "#5A605C",
    "acc": "#4ADE80", "acc2": "#9FE6B8", "dim": "#1F3A2A", "warn": "#E25B4A",
}

# Font roles. Each role lists families to try in order; the first one the machine has is used.
FONT_ROLES = {
    "sans": (["Inter", "Onest", "Noto Sans", "DejaVu Sans", "Liberation Sans"], False),
    "sans_b": (["Inter", "Onest", "Noto Sans", "DejaVu Sans", "Liberation Sans"], True),
    "mono": (["JetBrains Mono", "DejaVu Sans Mono", "Liberation Mono", "Noto Sans Mono"], False),
    "mono_b": (["JetBrains Mono", "DejaVu Sans Mono", "Liberation Mono", "Noto Sans Mono"], True),
}


def installed_families():
    try:
        out = subprocess.run(["fc-list", ":", "family"], capture_output=True, text=True, timeout=20).stdout
    except Exception:
        return set()
    names = set()
    for line in out.splitlines():
        for part in line.split(","):
            names.add(part.strip().lower())
    return names


class Kit(FXMixin, CastMixin, SyncMixin):
    """Everything a beat needs. Colours are (r, g, b) floats; roles are font roles."""

    def __init__(self, config, base_dir=".", cache_dir=None):
        self.base_dir = str(base_dir)
        self.cache_dir = str(cache_dir or Path(base_dir) / "build" / "cache")
        Path(self.cache_dir).mkdir(parents=True, exist_ok=True)
        if cairo is None:
            raise SystemExit("pycairo/numpy are missing in this machine: " + IMPORT_PROBLEM)
        self.config = config
        self.W = int(config.get("width", 1920))
        self.H = int(config.get("height", 1080))
        self.FPS = int(config.get("fps", 30))
        self.xfade = float(config.get("xfade", 0.5))
        theme = dict(DEFAULT_THEME)
        theme.update(config.get("theme") or {})
        self.theme = {key: hexcolor(val) for key, val in theme.items()}
        self.BG, self.INK, self.SEC, self.MUT = (self.theme[n] for n in ("bg", "ink", "sec", "mut"))
        self.ACC, self.ACC2, self.DIM, self.WARN = (self.theme[n] for n in ("acc", "acc2", "dim", "warn"))
        self.margin = int(config.get("margin", round(self.W * 0.0625)))
        have = installed_families()
        self.fonts = {}
        for role, (families, bold) in FONT_ROLES.items():
            custom = (config.get("fonts") or {}).get(role)
            order = ([custom] if custom else []) + families
            pick = next((name for name in order if name.lower() in have), None)
            self.fonts[role] = (pick or "sans-serif", bold)
        self.missing_fonts = [role for role, (name, _) in self.fonts.items() if name == "sans-serif"]
        self.eo, self.eoq, self.ei, self.eio, self.eob, self.lerp, self.clamp = eo, eoq, ei, eio, eob, lerp, clamp
        self.elastic, self.bounce, self.smooth, self.keys, self.hash01, self.mixc = elastic, bounce, smooth, keys, hash01, mixc
        self.ent, self.outro = ent, outro
        self._build_background()

    # ------------------------------------------------------------ paint basics
    def rgba(self, c, col, a=1.0):
        c.set_source_rgba(col[0], col[1], col[2], a)

    def font(self, c, role, size):
        family, bold = self.fonts[role]
        c.select_font_face(family, cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD if bold else cairo.FONT_WEIGHT_NORMAL)
        c.set_font_size(size)

    def width(self, c, s, role="sans", size=40, track=0.0):
        self.font(c, role, size)
        if track == 0:
            return c.text_extents(s)[4]
        return sum(c.text_extents(ch)[4] + track for ch in s) - track

    def text(self, c, s, x, y, role="sans", size=40, col=None, a=1.0, track=0.0, anchor="l"):
        """Draw one line. y is the baseline. anchor: l, c or r. track = extra letter spacing in px."""
        col = col or self.INK
        self.font(c, role, size)
        wdt = self.width(c, s, role, size, track)
        ox = 0 if anchor == "l" else -wdt / 2 if anchor == "c" else -wdt
        self.rgba(c, col, a)
        if track == 0:
            c.move_to(x + ox, y)
            c.show_text(s)
        else:
            cx = x + ox
            for ch in s:
                c.move_to(cx, y)
                c.show_text(ch)
                cx += c.text_extents(ch)[4] + track
        return wdt

    def wrap(self, c, s, role, size, maxw):
        self.font(c, role, size)
        out, line = [], ""
        for word in s.split():
            trial = (line + " " + word).strip()
            if c.text_extents(trial)[4] > maxw and line:
                out.append(line)
                line = word
            else:
                line = trial
        if line:
            out.append(line)
        return out

    def rrect(self, c, x, y, w, h, r):
        r = min(r, w / 2, h / 2)
        c.new_sub_path()
        c.arc(x + w - r, y + r, r, -math.pi / 2, 0)
        c.arc(x + w - r, y + h - r, r, 0, math.pi / 2)
        c.arc(x + r, y + h - r, r, math.pi / 2, math.pi)
        c.arc(x + r, y + r, r, math.pi, 1.5 * math.pi)
        c.close_path()

    # ------------------------------------------------------------ building blocks
    def headline(self, c, t, lines, y, size=96, col=None, role="sans_b", lead=1.08, a=1.0, x=None, stagger=0.12, delay=0.25, track=None):
        """Big lines that rise and fade in one after another. Returns the y under the last line."""
        x = self.margin if x is None else x
        tr = -size * 0.028 if track is None else track
        for i, line in enumerate(lines):
            p = ent(t, delay + i * stagger, 0.9)
            if p <= 0:
                continue
            self.text(c, line, x, y + i * size * lead + (1 - p) * size * 0.35, role, size, col or self.INK, a * p, track=tr)
        return y + len(lines) * size * lead

    def label(self, c, t, s, x, y, delay=0.0, col=None, size=30, a=1.0, role="sans", anchor="l"):
        p = ent(t, delay, 0.8)
        if p > 0:
            self.text(c, s, x, y + (1 - p) * 20, role, size, col or self.SEC, a * p * 0.92, anchor=anchor)

    def kicker(self, c, t, s, x=None, y=None, delay=0.0, a=1.0):
        """small tracked uppercase label in the accent colour"""
        p = ent(t, delay, 0.7)
        if p > 0:
            self.text(c, s.upper(), self.margin if x is None else x, (self.margin if y is None else y) + (1 - p) * 14, "mono_b", max(16, self.H // 50), self.ACC, a * p, track=4.4)

    def card(self, c, x, y, w, h, a=1.0, r=22, fill=None, stroke=None):
        self.rrect(c, x, y, w, h, r)
        self.rgba(c, fill or self.INK, 0.045 * a)
        c.fill_preserve()
        self.rgba(c, stroke or self.INK, 0.10 * a)
        c.set_line_width(1.5)
        c.stroke()

    def glow(self, c, x, y, radius, col=None, a=0.5):
        g = cairo.RadialGradient(x, y, 0, x, y, radius)
        col = col or self.ACC
        g.add_color_stop_rgba(0, col[0], col[1], col[2], a)
        g.add_color_stop_rgba(1, col[0], col[1], col[2], 0)
        c.set_source(g)
        c.arc(x, y, radius, 0, TAU)
        c.fill()

    def draw_path(self, c, points, progress, col=None, width=6, a=1.0, round_caps=True):
        """Reveal a polyline from its start. progress 0..1. Good for arrows, connectors and lines on charts."""
        if progress <= 0 or len(points) < 2:
            return
        lengths = [math.dist(points[i], points[i + 1]) for i in range(len(points) - 1)]
        goal = sum(lengths) * clamp(progress)
        c.save()
        c.set_line_width(width)
        if round_caps:
            c.set_line_cap(cairo.LINE_CAP_ROUND)
            c.set_line_join(cairo.LINE_JOIN_ROUND)
        self.rgba(c, col or self.ACC, a)
        c.move_to(*points[0])
        for i, seg in enumerate(lengths):
            if goal <= 0:
                break
            if goal >= seg:
                c.line_to(*points[i + 1])
                goal -= seg
            else:
                f = goal / seg if seg else 0
                c.line_to(lerp(points[i][0], points[i + 1][0], f), lerp(points[i][1], points[i + 1][1], f))
                goal = 0
        c.stroke()
        c.restore()

    def arrow(self, c, p, q, progress, col=None, width=6, a=1.0):
        self.draw_path(c, [p, q], progress, col, width, a)
        if progress >= 0.98:
            ang = math.atan2(q[1] - p[1], q[0] - p[0])
            size = width * 3.2
            c.save()
            self.rgba(c, col or self.ACC, a)
            c.move_to(*q)
            c.line_to(q[0] - size * math.cos(ang - 0.45), q[1] - size * math.sin(ang - 0.45))
            c.line_to(q[0] - size * math.cos(ang + 0.45), q[1] - size * math.sin(ang + 0.45))
            c.close_path()
            c.fill()
            c.restore()

    def counter(self, c, t, value, x, y, delay=0.0, dur=1.6, size=140, fmt="{:,.0f}", col=None, role="sans_b", anchor="l", a=1.0, prefix="", suffix=""):
        """A number that counts up from 0 to `value`."""
        p = eo((t - delay) / dur)
        self.text(c, prefix + fmt.format(value * p) + suffix, x, y, role, size, col or self.INK, a * clamp((t - delay) / 0.3), track=-size * 0.02, anchor=anchor)

    def typed(self, s, t, delay=0.0, cps=28.0):
        """The part of `s` typed so far (characters per second `cps`) and whether the caret should show."""
        n = int(max(0.0, t - delay) * cps)
        return s[:n], (int(t * 2.2) % 2 == 0 or n < len(s))

    def bars(self, c, t, x, y, w, h, values, labels=None, delay=0.0, col=None, a=1.0, size=26, vmax=None):
        """Animated vertical bars inside the box (x, y, w, h). y is the top of the box."""
        n = len(values)
        vmax = vmax or max(values) or 1
        gap = w / n * 0.28
        bw = w / n - gap
        for i, v in enumerate(values):
            p = ent(t, delay + i * 0.12, 0.9)
            bh = h * 0.88 * (v / vmax) * p
            bx = x + i * (bw + gap) + gap / 2
            self.rrect(c, bx, y + h - bh, bw, max(bh, 0.1), min(14, bw / 2))
            self.rgba(c, col or self.ACC, a * (0.55 + 0.45 * (v / vmax)))
            c.fill()
            if labels and p > 0.3:
                self.text(c, labels[i], bx + bw / 2, y + h + size * 1.5, "sans", size, self.SEC, a * clamp((p - 0.3) * 2), anchor="c")

    def line_chart(self, c, t, x, y, w, h, values, delay=0.0, dur=2.0, col=None, a=1.0, width=7, vmin=None, vmax=None):
        """A line that draws itself across the box (x, y, w, h)."""
        vmin = min(values) if vmin is None else vmin
        vmax = max(values) if vmax is None else vmax
        span = (vmax - vmin) or 1
        pts = [(x + w * i / (len(values) - 1), y + h - h * (v - vmin) / span) for i, v in enumerate(values)]
        p = eio((t - delay) / dur)
        self.draw_path(c, pts, p, col, width, a)
        if 0 < p < 1.0 or p >= 1.0:
            total = sum(math.dist(pts[i], pts[i + 1]) for i in range(len(pts) - 1)) * p
            walk, tip = 0.0, pts[0]
            for i in range(len(pts) - 1):
                seg = math.dist(pts[i], pts[i + 1])
                if walk + seg >= total:
                    f = (total - walk) / seg if seg else 0
                    tip = (lerp(pts[i][0], pts[i + 1][0], f), lerp(pts[i][1], pts[i + 1][1], f))
                    break
                walk += seg
                tip = pts[i + 1]
            self.glow(c, tip[0], tip[1], width * 5, col or self.ACC, 0.45 * a)
            self.rgba(c, col or self.ACC, a)
            c.arc(tip[0], tip[1], width * 0.9, 0, TAU)
            c.fill()

    def lower_third(self, c, t, title, sub="", delay=0.2, hold=3.5):
        p = ent(t, delay, 0.7) * outro(t, delay + hold, 0.5)
        if p <= 0:
            return
        x, y = self.margin, self.H - self.margin * 2.1
        c.save()
        self.rgba(c, self.ACC, p)
        c.rectangle(x, y - 54 * p, 6, 54 * p + 40)
        c.fill()
        c.restore()
        self.text(c, title, x + 26, y, "sans_b", 42, self.INK, p)
        if sub:
            self.text(c, sub, x + 26, y + 40, "sans", 28, self.SEC, p * 0.9)

    def mark(self, c, x, y, s, a=1.0, draw=1.0, col=None):
        """The Forkwise fork mark, s px tall. draw 0..1 grows the branches."""
        col = col or self.INK
        k = s / 312.0

        def P(px, py):
            return x + (px - 110) * k, y + (py - 100) * k

        c.save()
        c.set_line_width(26 * k)
        c.set_line_cap(cairo.LINE_CAP_ROUND)
        hub = P(150, 256)
        for (c1, c2, e, op) in (((230, 256), (250, 150), (352, 150), .55), ((230, 256), (250, 256), (352, 256), 1.0), ((230, 256), (250, 362), (352, 362), .55)):
            g = clamp(draw)
            if g <= 0:
                continue
            a1, a2, a3 = P(*c1), P(*c2), P(*e)

            def bez(u):
                def mix(p_, q_):
                    return (p_[0] + (q_[0] - p_[0]) * u, p_[1] + (q_[1] - p_[1]) * u)
                ab, bc, cd = mix(hub, a1), mix(a1, a2), mix(a2, a3)
                return mix(mix(ab, bc), mix(bc, cd))

            c.move_to(*hub)
            for i in range(1, 19):
                c.line_to(*bez(g * i / 18))
            self.rgba(c, col, a * op)
            c.stroke()
        self.rgba(c, col, a)
        hx, hy = P(150, 256)
        c.arc(hx, hy, 38 * k, 0, TAU)
        c.fill()
        if draw > .72:
            na = a * clamp((draw - .72) / .28)
            for (nx, ny, r, o, cc) in ((362, 150, 30, .75, col), (362, 362, 30, .75, col), (362, 256, 44, 1.0, self.ACC)):
                self.rgba(c, cc, na * o)
                px, py = P(nx, ny)
                c.arc(px, py, r * k, 0, TAU)
                c.fill()
        c.restore()

    # ------------------------------------------------------------ background, grain, chrome
    def _build_background(self):
        W, H = self.W, self.H
        rng = np.random.default_rng(7)
        self._nodes = np.column_stack([rng.uniform(-200, W + 200, 40), rng.uniform(-120, H + 120, 40), rng.uniform(0, TAU, 40), rng.uniform(.18, .55, 40)])
        self._gw, self._gh = max(8, W // 4), max(8, H // 4)
        self._gl = cairo.ImageSurface(cairo.FORMAT_RGB24, self._gw, self._gh)
        self._glc = cairo.Context(self._gl)
        vig = cairo.ImageSurface(cairo.FORMAT_ARGB32, W, H)
        vc = cairo.Context(vig)
        g = cairo.RadialGradient(W / 2, H / 2, H * .34, W / 2, H / 2, H * .95)
        g.add_color_stop_rgba(0, 0, 0, 0, 0)
        g.add_color_stop_rgba(1, 0, 0, 0, .55)
        vc.set_source(g)
        vc.paint()
        self._vig = vig
        grain = int(self.config.get("grain", 6))
        self._grain = [np.repeat(np.repeat(rng.integers(0, max(grain, 1), (H // 2 + 1, W // 2 + 1)).astype(np.uint8), 2, 0), 2, 1)[:H, :W] for _ in range(12)] if grain > 0 else []

    def ambient(self, c, T, mood=0.0, constellation=True):
        """Slow moving glow and a faint constellation behind everything. mood 0 = calm accent, 1 = tense warning colour."""
        W, H, gw, gh = self.W, self.H, self._gw, self._gh
        gc = self._glc
        self.rgba(gc, self.BG, 1)
        gc.paint()
        for i, (bx, by, br, bc) in enumerate(((0.26 + 0.09 * math.sin(T * 0.055), 0.30 + 0.07 * math.cos(T * 0.041), 0.78, self.ACC),
                                              (0.80 + 0.07 * math.cos(T * 0.037 + 1.1), 0.74 + 0.06 * math.sin(T * 0.049), 0.66, self.ACC2))):
            col = tuple(bc[j] * (1 - mood) + self.WARN[j] * mood for j in range(3))
            g = cairo.RadialGradient(bx * gw, by * gh, 0, bx * gw, by * gh, br * gh)
            g.add_color_stop_rgba(0, col[0], col[1], col[2], 0.085 if i == 0 else 0.055)
            g.add_color_stop_rgba(1, col[0], col[1], col[2], 0)
            gc.set_source(g)
            gc.paint()
        self._gl.flush()
        c.save()
        c.scale(W / gw, H / gh)
        c.set_source_surface(self._gl, 0, 0)
        c.get_source().set_filter(cairo.FILTER_BILINEAR)
        c.paint()
        c.restore()
        if constellation:
            pts = [(nx + 46 * math.sin(T * sp * .25 + ph), ny + 34 * math.cos(T * sp * .21 + ph * 1.7)) for (nx, ny, ph, sp) in self._nodes]
            arr = np.asarray(pts)
            buckets = [[], [], [], []]
            limit = (W * 0.1) ** 2 * 1.2
            for i in range(len(pts)):
                d = arr[i + 1:] - arr[i]
                d2 = d[:, 0] ** 2 + d[:, 1] ** 2
                for k in np.nonzero(d2 < limit)[0]:
                    buckets[min(int((1 - d2[k] / limit) * 4), 3)].append((pts[i], pts[i + 1 + k]))
            c.set_line_width(1.0)
            for bi, seg in enumerate(buckets):
                if not seg:
                    continue
                self.rgba(c, self.SEC, (bi + .5) / 4 * .10)
                for (p, q) in seg:
                    c.move_to(*p)
                    c.line_to(*q)
                c.stroke()
            self.rgba(c, self.SEC, .16)
            for (px, py) in pts:
                c.move_to(px + 1.9, py)
                c.arc(px, py, 1.9, 0, TAU)
            c.fill()
        c.set_source_surface(self._vig, 0, 0)
        c.paint()

    def grain(self, buf, index):
        if self._grain:
            np.add(buf[:, :, :3], self._grain[index % len(self._grain)][:, :, None], out=buf[:, :, :3], casting="unsafe")

    def chrome(self, c, T, total, chapter=None, a=1.0):
        """Optional always-on layer: chapter label, wordmark and a progress hairline. Call it from CHROME in draw.py."""
        W, H = self.W, self.H
        if chapter:
            self.text(c, chapter.upper(), self.margin, self.margin * 0.95, "mono_b", max(16, H // 52), self.ACC, a * .95, track=4.4)
        self.mark(c, self.margin, H - self.margin * 0.85, H * 0.031, a * .5)
        self.text(c, self.config.get("wordmark", "forkwise"), self.margin + H * 0.05, H - self.margin * 0.67, "sans_b", H * 0.025, self.INK, a * .42)
        self.rgba(c, self.SEC, .12)
        c.rectangle(0, H - 4, W, 2.0)
        c.fill()
        self.rgba(c, self.ACC, .55)
        c.rectangle(0, H - 4, W * clamp(T / max(total, 0.001)), 2.0)
        c.fill()


# ---------------------------------------------------------------- project loading and timeline
def load_project(folder):
    path = Path(folder) / "draw.py"
    if not path.exists():
        raise SystemExit("No draw.py in " + str(folder) + ". Run: fwmotion.py draw init " + str(folder))
    spec = importlib.util.spec_from_file_location("fw_draw_project", path)
    module = importlib.util.module_from_spec(spec)
    sys.path.insert(0, str(Path(folder)))
    spec.loader.exec_module(module)
    config = dict(getattr(module, "CONFIG", {}) or {})
    beats = list(getattr(module, "BEATS", []) or [])
    scenes = list(getattr(module, "SCENES", []) or [])
    if not beats and not scenes:
        raise SystemExit("draw.py has no BEATS or SCENES. Add BEATS = [(\"name\", seconds, function)] or SCENES = [{\"id\": \"intro\", \"lines\": [\"...\"], \"fn\": intro}]")
    return module, config, beats, scenes


TRANSITIONS = {"fade", "cut", "slide_left", "slide_right", "slide_up", "slide_down", "wipe_left", "wipe_right", "wipe_up", "wipe_down", "iris", "zoom", "whip", "flash", "glitch"}


def split_transition(spec, default, default_dur):
    if not spec:
        return default, default_dur
    if isinstance(spec, (tuple, list)):
        return spec[0], float(spec[1])
    return spec, default_dur


class Timeline:
    """Beats laid end to end. Neighbouring beats overlap by the incoming beat's transition time."""

    def __init__(self, kit, beats, scenes=None, timing=None):
        self.kit = kit
        self.beats = []
        items = []
        if scenes:
            for index, scene in enumerate(scenes):
                scene = dict(scene)
                found = (timing["scenes"][index] if timing and index < len(timing["scenes"]) else None) or {}
                lines = found.get("lines") or []
                dur = float(found.get("duration") or 0) if lines else 0
                dur = max(dur, float(scene.get("min") or 0), float(scene.get("dur") or 0)) or 3.0
                items.append({"name": scene.get("id") or "scene%d" % (index + 1), "dur": dur, "fn": scene["fn"], "lines": lines, "sfx": scene.get("sfx") or [],
                              "transition": scene.get("transition")})
        else:
            for item in beats:
                extra = item[3] if len(item) > 3 else None
                items.append({"name": item[0], "dur": float(item[1]), "fn": item[2], "lines": [], "sfx": [], "transition": extra})
        start = 0.0
        default = kit.config.get("transition", "fade")
        for index, item in enumerate(items):
            kind, x = split_transition(item["transition"], default, kit.xfade)
            if index == 0 or kind == "cut":
                x = 0.0
            if index > 0:
                start -= x
            item.update({"start": start, "x": x, "kind": kind if index else "cut"})
            item["words"] = [w for line in item["lines"] for w in line.get("words") or []]
            self.beats.append(item)
            start += item["dur"]
        self.total = self.beats[-1]["start"] + self.beats[-1]["dur"]
        self.frames = int(round(self.total * kit.FPS))
        kit.all_words = [(b["start"] + w["start"], b["start"] + w["end"], w["text"]) for b in self.beats for w in b["words"]]
        self.voiced = any(b["lines"] for b in self.beats)

    def at(self, name):
        for beat in self.beats:
            if beat["name"] == name:
                return beat["start"]
        raise SystemExit("No beat called " + name)


def transition(kit, c, kind, p, incoming):
    """Move/clip the canvas for one side of a transition and return the alpha. p runs 0..1 over the overlap."""
    W, H = kit.W, kit.H
    p = clamp(p)
    if kind == "fade":
        return eo(p) if incoming else 1 - eo(p)
    if kind.startswith("slide_"):
        d = kind[6:]
        q = eio(p)
        if incoming:
            off = (1 - q)
            c.translate({"left": 1, "right": -1}.get(d, 0) * W * off, {"up": 1, "down": -1}.get(d, 0) * H * off)
            return 1.0
        c.translate({"left": -1, "right": 1}.get(d, 0) * W * 0.25 * q, {"up": -1, "down": 1}.get(d, 0) * H * 0.25 * q)
        return 1 - 0.8 * q
    if kind.startswith("wipe_"):
        if not incoming:
            return 1.0
        d = kind[5:]
        q = eio(p)
        if d == "left":
            c.rectangle(W * (1 - q), 0, W * q, H)
        elif d == "right":
            c.rectangle(0, 0, W * q, H)
        elif d == "up":
            c.rectangle(0, H * (1 - q), W, H * q)
        else:
            c.rectangle(0, 0, W, H * q)
        c.clip()
        return 1.0
    if kind == "iris":
        if not incoming:
            return 1.0
        c.arc(W / 2, H / 2, math.hypot(W, H) / 2 * eio(p), 0, TAU)
        c.clip()
        return 1.0
    if kind == "zoom":
        if incoming:
            s = lerp(1.35, 1.0, eo(p))
            c.translate(W / 2, H / 2)
            c.scale(s, s)
            c.translate(-W / 2, -H / 2)
            return eo(p)
        s = lerp(1.0, 0.9, eo(p))
        c.translate(W / 2, H / 2)
        c.scale(s, s)
        c.translate(-W / 2, -H / 2)
        return 1 - eo(p)
    if kind == "whip":
        q = eio(p)
        c.translate((1 - q) * W * 1.1 if incoming else -q * W * 1.1, 0)
        return 1.0
    if kind == "flash":
        return (1.0 if p > 0.5 else 0.0) if incoming else (1.0 if p < 0.5 else 0.0)
    if kind == "glitch":
        j = (hash01(int(p * 24), 7) - .5) * W * 0.06 * (1 - p)
        c.translate(j, 0)
        return eo(p * 1.6) if incoming else 1 - eo(p * 1.6)
    return eo(p) if incoming else 1 - eo(p)


def draw_frame(kit, module, timeline, c, frame):
    T = frame / kit.FPS
    mood_fn = getattr(module, "MOOD", None)
    kit.ambient(c, T, mood_fn(T) if mood_fn else 0.0, constellation=kit.config.get("constellation", True))
    last = len(timeline.beats) - 1
    flash_amount = 0.0
    for i, beat in enumerate(timeline.beats):
        local = T - beat["start"]
        if local < 0 or local > beat["dur"]:
            continue
        c.save()
        alpha = 1.0
        if i > 0 and beat["x"] > 0 and local < beat["x"]:
            alpha *= transition(kit, c, beat["kind"], local / beat["x"], True)
            if beat["kind"] == "flash":
                flash_amount = max(flash_amount, 1 - abs(2 * local / beat["x"] - 1))
        if i < last:
            nxt = timeline.beats[i + 1]
            begin = beat["dur"] - nxt["x"]
            if nxt["x"] > 0 and local > begin:
                alpha *= transition(kit, c, nxt["kind"], (local - begin) / nxt["x"], False)
        if alpha > 0.001:
            kit.cur = beat
            c.push_group()
            beat["fn"](kit, c, local, beat["dur"])
            c.pop_group_to_source()
            c.paint_with_alpha(alpha)
        c.restore()
    if flash_amount > 0:
        kit.tint(c, (1, 1, 1), 0.85 * flash_amount)
    chrome = getattr(module, "CHROME", None)
    if chrome:
        chrome(kit, c, T, timeline.total)
    kit.draw_captions(c, T)


def open_project(folder, real_voice=False):
    module, config, beats, scenes = load_project(folder)
    kit = Kit(config, base_dir=folder)
    timing = project = None
    if scenes:
        project = DrawProject(folder, config, scenes)
        if any(s.get("lines") for s in scenes):
            timing = get_timing(project, real_voice)
    timeline = Timeline(kit, beats, scenes, timing)
    timeline.project, timeline.timing = project, timing
    return module, kit, timeline


# ---------------------------------------------------------------- commands
def surface_for(kit):
    surface = cairo.ImageSurface(cairo.FORMAT_ARGB32, kit.W, kit.H)
    c = cairo.Context(surface)
    c.set_antialias(cairo.ANTIALIAS_BEST)
    return surface, c


def blank(c):
    c.save()
    c.set_operator(cairo.OPERATOR_CLEAR)
    c.paint()
    c.restore()


def frame_bytes(kit, surface, frame):
    surface.flush()
    buf = np.frombuffer(surface.get_data(), dtype=np.uint8).reshape(kit.H, kit.W, 4)
    kit.grain(buf, int(frame))
    return buf


def render_one(kit, module, timeline, surface, c, frame):
    """One output frame. With motion blur it is the average of several moments inside the shutter, like After Effects."""
    blur = kit.config.get("motion_blur")
    samples = int(blur if isinstance(blur, (int, float)) and not isinstance(blur, bool) else 4) if blur else 1
    if samples <= 1:
        blank(c)
        c.save()
        draw_frame(kit, module, timeline, c, frame)
        c.restore()
        return frame_bytes(kit, surface, frame)
    shutter = float(kit.config.get("shutter", 0.5))
    acc = None
    for j in range(samples):
        blank(c)
        c.save()
        draw_frame(kit, module, timeline, c, frame + (j / (samples - 1) - 0.5) * shutter)
        c.restore()
        surface.flush()
        buf = np.frombuffer(surface.get_data(), dtype=np.uint8).reshape(kit.H, kit.W, 4)
        acc = buf.astype(np.uint16) if acc is None else acc + buf
    out = (acc // samples).astype(np.uint8)
    kit.grain(out, int(frame))
    return out


def encode_args(kit, output, crf, preset):
    return ["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "bgra", "-s", "%dx%d" % (kit.W, kit.H), "-r", str(kit.FPS), "-i", "-",
            "-c:v", "libx264", "-preset", preset, "-crf", str(crf), "-pix_fmt", "yuv420p", "-g", str(kit.FPS), "-movflags", "+faststart", str(output)]


def render_range(folder, first, last, output, draft):
    module, kit, timeline = open_project(folder)
    surface, c = surface_for(kit)
    proc = subprocess.Popen(encode_args(kit, output, 26 if draft else 17, "ultrafast" if draft else "veryfast"), stdin=subprocess.PIPE)
    for frame in range(first, last):
        proc.stdin.write(render_one(kit, module, timeline, surface, c, frame).tobytes())
    proc.stdin.close()
    if proc.wait() != 0:
        raise SystemExit("ffmpeg failed on frames %d-%d" % (first, last))


def default_workers():
    try:
        cores = len(os.sched_getaffinity(0))
    except Exception:
        cores = os.cpu_count() or 2
    return max(1, min(cores, 6))


def command_init(args):
    folder = Path(args.project)
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / "draw.py"
    if target.exists():
        raise SystemExit(str(target) + " already exists")
    target.write_text(STORY if args.template == "story" else SAMPLE)
    print("Created " + str(target) + ". Next: fwmotion.py draw check " + str(folder))


def command_check(args):
    module, kit, timeline = open_project(args.project)
    problems = []
    if kit.missing_fonts:
        problems.append("No installed font found for roles " + ", ".join(kit.missing_fonts) + ". Text will use a generic font; set CONFIG['fonts'] to an installed family (fc-list).")
    source = (Path(args.project) / "draw.py").read_text()
    if re.search(r"[\u0600-\u06FF\u0750-\u077F]", source):
        problems.append("draw.py contains Persian/Arabic letters. The cairo text API cannot join or reverse them, so they render broken. Use the HTML scene engine (fwmotion.py render) for right-to-left text.")
    for beat in timeline.beats:
        if beat["dur"] <= beat["x"] * 2 and len(timeline.beats) > 1:
            problems.append("Beat '%s' is %.1fs, shorter than two transitions (%.1fs); make it longer or shorten the transition." % (beat["name"], beat["dur"], beat["x"] * 2))
        if beat["kind"] not in TRANSITIONS:
            problems.append("Beat '%s' uses an unknown transition '%s'. Use one of: %s." % (beat["name"], beat["kind"], ", ".join(sorted(TRANSITIONS))))
    names = [b["name"] for b in timeline.beats]
    if len(set(names)) != len(names):
        problems.append("Two beats share a name: names must be unique so stills can find them.")
    surface, c = surface_for(kit)
    samples = sorted({int(timeline.frames * f) for f in (0.15, 0.5, 0.85)})
    start = time.time()
    for frame in samples:
        render_one(kit, module, timeline, surface, c, min(frame, timeline.frames - 1))
    per = (time.time() - start) / len(samples)
    workers = default_workers()
    print("%d beats, %.1f s, %d frames at %dx%d %d fps" % (len(timeline.beats), timeline.total, timeline.frames, kit.W, kit.H, kit.FPS))
    print("about %.0f ms per frame, so a full render takes roughly %.1f min with %d workers" % (per * 1000, per * timeline.frames / workers / 60, workers))
    if timeline.voiced:
        real = bool(timeline.timing and not timeline.timing.get("estimated"))
        print("narration timing: " + ("real voice" if real else "ESTIMATED (run: fwmotion.py draw voice %s to get the real word times)" % args.project))
    for beat in timeline.beats:
        print("  %7.2fs  %-16s %5.1fs  %s%s" % (beat["start"], beat["name"], beat["dur"], beat["kind"], "  " + (beat["lines"][0]["text"][:48] if beat["lines"] else "")))
    if problems:
        print("\nFIX BEFORE RENDERING:")
        for item in problems:
            print(" - " + item)
        raise SystemExit(1)
    print("check passed")


def command_voice(args):
    """Make the narration with the Forkwise voices and save every word's start and end time."""
    module, config, beats, scenes = load_project(args.project)
    if not scenes:
        raise SystemExit("draw.py has no SCENES with lines to voice.")
    project = DrawProject(args.project, config, scenes)
    timing = get_timing(project, True)
    if timing.get("warning"):
        print("WARNING: " + timing["warning"])
    for i, scene in enumerate(timing["scenes"]):
        print("scene %d: %.2fs  %d lines" % (i + 1, scene["duration"], len(scene["lines"])))
    print("Saved build/timing.json" + (" (silent, estimated)" if timing.get("silent") else ""))


def command_align(args):
    """Fit your own recording (Google AI Studio, ElevenLabs, a microphone) to the script so the picture follows that voice."""
    module, config, beats, scenes = load_project(args.project)
    project = DrawProject(args.project, config, scenes)
    data = json.loads(Path(args.words).read_text(encoding="utf-8"))
    words = data["words"] if isinstance(data, dict) else data
    timing = align_voice(project, words, args.audio)
    (project.build / "timing.json").write_text(json.dumps(timing, ensure_ascii=False, indent=1), encoding="utf-8")
    for i, scene in enumerate(timing["scenes"]):
        print("scene %d: %.2fs" % (i + 1, scene["duration"]))
    print("Saved build/timing.json. Render now: the video follows your recording.")


def command_still(args):
    module, kit, timeline = open_project(args.project)
    times = []
    for item in args.at:
        if ":" in item:
            name, _, offset = item.partition(":")
            times.append(timeline.at(name) + float(offset or 0))
        else:
            times.append(float(item))
    surface, c = surface_for(kit)
    out = Path(args.output)
    if args.sheet and len(times) > 1:
        cols = 2 if len(times) <= 4 else 3
        rows = math.ceil(len(times) / cols)
        cw, ch = 1440 // cols, int(1440 // cols * kit.H / kit.W)
        sheet = cairo.ImageSurface(cairo.FORMAT_ARGB32, cw * cols, ch * rows)
        sc = cairo.Context(sheet)
        sc.set_source_rgb(0, 0, 0)
        sc.paint()
        for index, T in enumerate(times):
            frame = min(int(round(T * kit.FPS)), timeline.frames - 1)
            blank(c)
            draw_frame(kit, module, timeline, c, frame)
            surface.flush()
            sc.save()
            sc.translate((index % cols) * cw, (index // cols) * ch)
            sc.scale(cw / kit.W, ch / kit.H)
            sc.set_source_surface(surface, 0, 0)
            sc.get_source().set_filter(cairo.FILTER_BEST)
            sc.paint()
            sc.restore()
            print("frame %d: t=%.2fs" % (index + 1, frame / kit.FPS))
        sheet.write_to_png(str(out))
        print(str(out))
        return
    for index, T in enumerate(times):
        frame = min(int(round(T * kit.FPS)), timeline.frames - 1)
        blank(c)
        draw_frame(kit, module, timeline, c, frame)
        target = out if len(times) == 1 else out.with_name("%s_%d%s" % (out.stem, index + 1, out.suffix or ".png"))
        surface.write_to_png(str(target))
        print(str(target) + "  (t=%.2fs)" % (frame / kit.FPS))


def command_render(args):
    module, kit, timeline = open_project(args.project, real_voice=not args.draft)
    if timeline.voiced and timeline.timing and timeline.timing.get("warning"):
        print("WARNING: " + timeline.timing["warning"])
    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    workers = max(1, min(args.workers, timeline.frames))
    folder = Path(tempfile.mkdtemp(prefix="fwdraw-"))
    try:
        step = math.ceil(timeline.frames / workers)
        jobs = []
        for i in range(workers):
            first, last = i * step, min(timeline.frames, (i + 1) * step)
            if first >= last:
                continue
            part = folder / ("part%02d.mp4" % i)
            jobs.append((subprocess.Popen([sys.executable, str(Path(__file__).resolve()), "_part", args.project, str(first), str(last), str(part)] + (["--draft"] if args.draft else [])), part))
        failed = False
        for proc, _ in jobs:
            if proc.wait() != 0:
                failed = True
        if failed:
            raise SystemExit("A render worker failed")
        listing = folder / "parts.txt"
        listing.write_text("".join("file '%s'\n" % part for _, part in jobs))
        silent = folder / "silent.mp4"
        run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", str(listing), "-c", "copy", str(silent)])
        temp = output.with_name(output.stem + ".part.mp4")
        audio = args.audio
        if not audio and timeline.project is not None:
            mixed = folder / "mix.m4a"
            if build_audio(timeline.project, timeline, mixed):
                audio = str(mixed)
        if audio:
            run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(silent), "-i", audio, "-map", "0:v", "-map", "1:a", "-c:v", "copy", "-c:a", "aac", "-b:a", "192k",
                 "-af", "afade=t=out:st=%.2f:d=1.5" % max(0.0, timeline.total - 1.5), "-t", "%.3f" % timeline.total, str(temp)])
        else:
            shutil.copyfile(silent, temp)
        os.replace(temp, output)
        print("Rendered %s (%.1f s, %d frames)" % (output, timeline.total, timeline.frames))
    finally:
        shutil.rmtree(folder, ignore_errors=True)


def run(command):
    result = subprocess.run(command, capture_output=True, text=True)
    if result.returncode != 0:
        raise SystemExit("Command failed: " + " ".join(command[:3]) + "\n" + result.stderr[-800:])


STORY = '"""A voiced story in Forkwise Draw. The narration drives everything: k.when("phrase") gives the second a phrase is spoken,\nso the camera, the characters and the scenery move exactly with the voice.\n\n    fwmotion.py draw voice .      # make the voice and save every word\'s time (needs the voice service)\n    fwmotion.py draw check .\n    fwmotion.py draw still . --at rain:2 --at group:3 --sheet -o build/sheet.png\n    fwmotion.py draw render . -o out/story.mp4\n"""\nCONFIG = {\n    "width": 1080, "height": 1920, "fps": 30,          # vertical, for Reels / Shorts / TikTok\n    "language": "en",\n    "voices": {"narrator": {"voice": "en-US-AndrewMultilingualNeural"}},\n    "transition": "fade", "xfade": 0.5,\n    "captions": {"style": "pop", "accent": "#FFD34D"},   # words light up as they are spoken\n    "theme": {"bg": "#070A18", "acc": "#FFB347", "acc2": "#FFD98A", "dim": "#2A2145"},\n    "constellation": False,\n    "wordmark": "forkwise",\n    # "music": [{"file": "assets/music.mp3", "volume": 0.2}],   # ducks under the voice\n    # "motion_blur": 4,                                          # smooth fast motion\n}\n\nNIGHT = (0.04, 0.05, 0.16)\n\n\ndef rain_scene(k, c, t, d):\n    W, H = k.W, k.H\n    k.gradient_bg(c, (0.03, 0.04, 0.14), (0.14, 0.16, 0.36))\n    k.stars(c, t, 36, area=(0, 0, W, H * 0.3), a=0.5)\n    k.camera(c, t, [(0, W / 2, H * 0.52, 1.0), (d, W / 2 + 40, H * 0.55, 1.14)])\n    k.skyline(c, t, H * 0.56, seed=2, parallax=24)\n    floor = H * 0.64\n    k.ground(c, floor - 30, t=t, speed=340, h=H * 0.3)\n    hero = k.character(skin="#F2B27E", hair="#3A2A1E", shirt="#F28C28", pants="#232846", hat="helmet", seed=1)\n    walk = k.pose.walk(t, 1.5)\n    j = hero.draw(c, W * 0.42, floor + 40, k.pose.blend(k.pose.idle(t), walk, k.ent(t, 0.0, 0.6)), size=H * 0.34, mouth=k.mouth(t), t=t)\n    k.light_cone(c, j["head"][0] + 60, j["head"][1] + 40, 0.15, 520, 0.28, 0.35)\n    k.camera_end(c)\n    k.rain(c, t, density=170, wind=0.3, a=0.35)\n    k.hud(c, t, [("START", k.INK), ("AGE 22", k.INK), ("$3.20", (0.3, 0.9, 0.55))], y=H * 0.68, delay=0.3)\n\n\ndef group_scene(k, c, t, d):\n    W, H = k.W, k.H\n    k.gradient_bg(c, (0.07, 0.06, 0.2), (0.16, 0.12, 0.3))\n    cue = k.when("only two", 3.0)\n    cols, rows, cell = 6, 2, W * 0.1\n    x0, y0, span = W * 0.1, H * 0.42, W * 0.8\n    spots = {4: (x0 + 4.5 * span / cols, y0 + 0 * cell * 1.35), 9: (x0 + 3.5 * span / cols, y0 + 1 * cell * 1.35)}\n    mid = ((spots[4][0] + spots[9][0]) / 2, (spots[4][1] + spots[9][1]) / 2 - cell * 0.3)\n    k.camera(c, t, k.focus(t, cue, cue + 0.9, mid, zoom=2.1))\n    for i in range(rows * cols):\n        r, q = divmod(i, cols)\n        p = k.clamp((t - 0.3 - i * 0.07) / 0.4)\n        if p <= 0:\n            continue\n        chosen = i in spots\n        dim = k.clamp((t - cue) / 0.5)\n        a = p * (1 - 0.8 * dim) if not chosen else p\n        col = (1.0, 0.7, 0.25) if (chosen and dim > 0) else (0.45, 0.47, 0.75)\n        k.person_icon(c, x0 + (q + 0.5) * span / cols, y0 + r * cell * 1.35 - (1 - k.eo(p)) * 24, cell, col, a=a, glow=(1, .8, .3) if chosen and dim > 0 else None)\n    k.camera_end(c)\n    k.words_pop(c, t, "FIFTY STARTED", W / 2, H * 0.2, size=100, delay=0.2, hi=[1], stagger=0.18, a=1 - k.eo((t - cue) / 0.4))\n    k.words_pop(c, t, "THE CLIMB", W / 2, H * 0.2 + 110, size=100, delay=0.6, stagger=0.18, a=1 - k.eo((t - cue) / 0.4))\n    if t > cue:\n        k.slam(c, t, "ONLY TWO", W / 2, H * 0.24, size=170, delay=cue + 0.1, col=(1, .82, .3))\n\n\ndef flag_scene(k, c, t, d):\n    W, H = k.W, k.H\n    cue = k.when("raised the flag", 4.0)\n    k.gradient_bg(c, (0.95, 0.62, 0.35), (0.35, 0.24, 0.5))\n    k.clouds(c, t, H * 0.2, count=4, col=(1, .9, .85), a=0.55, speed=18)\n    k.camera(c, t, [(0, W / 2, H * 0.55, 1.0), (cue, W * 0.55, H * 0.5, 1.25, "eio"), (cue + 1.2, W * 0.55, H * 0.46, 1.12, "eio")])\n    floor = H * 0.7\n    k.rgba(c, (0.2, 0.16, 0.3), 1)\n    c.rectangle(-200, floor, W + 400, H)\n    c.fill()\n    pole_x = W * 0.68\n    progress = k.ent(t, cue - 2.6, 2.4, k.eio)\n    top = k.flag_pole(c, pole_x, floor, H * 0.42, progress, t, col=(0.95, 0.25, 0.3))\n    hero = k.character(skin="#D9985F", hair="#1E1A18", shirt="#3E7BD9", pants="#2B3150", seed=2)\n    x, moving = k.walk_x(t, 0.2, cue - 2.7, W * 0.1, pole_x - 170)\n    pose = k.pose.walk(t, 1.7) if moving else (k.pose.pull(t) if t < cue else k.pose.cheer(t - cue))\n    j = hero.draw(c, x, floor + 20, pose, size=H * 0.3, mouth=k.mouth(t), t=t)\n    if cue - 2.7 < t < cue:\n        k.rgba(c, (0.9, 0.9, 0.9), 0.8)\n        c.set_line_width(3)\n        c.move_to(*j["hand_r"])\n        c.line_to(pole_x, top[1] + H * 0.12)\n        c.stroke()\n    k.camera_end(c)\n    k.confetti(c, t, cue, count=150, dur=3.5)\n    k.flash(c, t, cue, 0.4, (1, .95, .8), 0.6)\n\n\ndef spot_scene(k, c, t, d):\n    W, H = k.W, k.H\n    k.gradient_bg(c, (0.02, 0.02, 0.08), (0.08, 0.07, 0.16))\n    floor = H * 0.66\n    k.dust(c, t, 30, a=0.18)\n    cue = k.when("twenty three", 3.0)\n    k.spotlight(c, W / 2, -20, floor, 520, 90, 0.5)\n    hero = k.character(skin="#F6D3B3", hair="#6B4A2B", shirt="#FFD34D", pants="#2B3150", seed=3)\n    pose = k.pose.blend(k.pose.sad(t), k.pose.shrug(t), k.clamp((t - cue) / 0.6)) if t < cue else k.pose.shrug(t)\n    hero.draw(c, W / 2, floor, pose, size=H * 0.3, mouth=k.mouth(t), t=t)\n    for i in range(10):\n        q = i % 5\n        r = i // 5\n        k.person_icon(c, W * (0.14 + 0.18 * q) + (r % 2) * 40, H * 0.86 + r * H * 0.07, W * 0.09, (0.22, 0.24, 0.42), a=0.9 * k.ent(t, 0.3 + i * 0.05, 0.4))\n    k.bubble(c, t, "How many noticed me?", W / 2, H * 0.12, w=W * 0.78, size=70, delay=0.4)\n    if t > cue:\n        k.counter(c, t, 23, W / 2, H * 0.37, delay=cue, dur=1.2, size=200, suffix="%", anchor="c", col=(1, .83, .3))\n\n\nSCENES = [\n    {"id": "rain", "lines": ["Rain. You have three dollars, and a delivery that is already late."], "fn": rain_scene},\n    {"id": "group", "lines": ["Fifty people started the climb. Only two of them survived."], "fn": group_scene, "transition": "wipe_left"},\n    {"id": "flag", "lines": ["They reached the summit, and raised the flag."], "fn": flag_scene, "transition": "iris"},\n    {"id": "spot", "lines": ["Everyone felt watched. But only twenty three percent even noticed."], "fn": spot_scene, "transition": "zoom"},\n]\n\n\ndef CHROME(k, c, T, total):\n    k.text(c, "@forkwiseai", k.W / 2, k.H * 0.035, "mono", 26, k.SEC, 0.55, anchor="c", track=2)\n    k.text(c, "$3.20  →  $1,100,000,000", k.W / 2, k.H * 0.085, "sans_b", 54, (1, .82, .3), 0.95, anchor="c", track=-1)\n'

SAMPLE = '''"""Forkwise Draw project. Edit the beats, then:  check -> still (look at it) -> render.

Every beat is a function of time. Nothing is remembered between frames, so you can jump to any moment.
k = kit of helpers, c = cairo context, t = seconds into this beat, d = how long the beat lasts.
"""
CONFIG = {
    "width": 1920, "height": 1080, "fps": 30,
    "xfade": 0.5,                      # seconds that neighbouring beats overlap and crossfade
    "wordmark": "forkwise",
    # "theme": {"acc": "#4ADE80"},     # override any colour
}


def intro(k, c, t, d):
    k.mark(c, k.W / 2 - 60, k.H / 2 - 330, 120, a=k.ent(t, 0.1, 0.6), draw=k.ent(t, 0.2, 1.4))
    k.headline(c, t, ["Say it once."], y=k.H / 2 - 20, size=150, x=k.W / 2 - 520)
    k.label(c, t, "A promo built frame by frame", k.W / 2 - 520, k.H / 2 + 80, delay=0.9, size=40)


def numbers(k, c, t, d):
    k.kicker(c, t, "The result", y=k.margin * 1.5)
    k.headline(c, t, ["Faster every week"], y=300, size=96)
    k.bars(c, t, k.margin, 440, 820, 400, [3, 5, 8, 13, 21], ["W1", "W2", "W3", "W4", "W5"], delay=0.8)
    k.counter(c, t, 21, 1100, 640, delay=1.0, size=260, suffix="x")
    k.label(c, t, "faster than where we started", 1100, 700, delay=1.4, size=36)


def outro_beat(k, c, t, d):
    k.mark(c, k.W / 2 - 45, k.H / 2 - 260, 90, a=k.ent(t, 0.0, 0.6), draw=k.ent(t, 0.0, 1.2))
    k.text(c, "forkwise", k.W / 2, k.H / 2 + 20, "sans_b", 120, k.INK, k.ent(t, 0.3, 0.8), anchor="c", track=-3)
    k.text(c, "forkwiseai.com", k.W / 2, k.H / 2 + 100, "mono", 36, k.ACC, k.ent(t, 0.8, 0.8), anchor="c", track=2)


BEATS = [("intro", 5.0, intro), ("numbers", 7.0, numbers), ("outro", 4.5, outro_beat)]


def CHROME(k, c, T, total):
    k.chrome(c, T, total)
'''


def main(argv=None):
    parser = argparse.ArgumentParser(prog="fwdraw", description="Forkwise Draw: pycairo frame renderer")
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("init")
    p.add_argument("project")
    p.add_argument("--template", default="promo", choices=["promo", "story"])
    p = sub.add_parser("voice")
    p.add_argument("project")
    p = sub.add_parser("align")
    p.add_argument("project")
    p.add_argument("--audio", required=True, help="your recording")
    p.add_argument("--words", required=True, help="JSON transcript of it with word times: [{text, start, end}]")
    p = sub.add_parser("check")
    p.add_argument("project")
    p = sub.add_parser("still")
    p.add_argument("project")
    p.add_argument("--at", action="append", required=True, help="seconds, or beat:offset, repeatable")
    p.add_argument("--sheet", action="store_true", help="put all the frames on one contact sheet")
    p.add_argument("-o", "--output", required=True)
    p = sub.add_parser("render")
    p.add_argument("project")
    p.add_argument("-o", "--output", required=True)
    p.add_argument("--audio", default="")
    p.add_argument("--draft", action="store_true")
    p.add_argument("--workers", type=int, default=default_workers())
    p = sub.add_parser("_part")
    p.add_argument("project")
    p.add_argument("first", type=int)
    p.add_argument("last", type=int)
    p.add_argument("output")
    p.add_argument("--draft", action="store_true")
    args = parser.parse_args(argv)
    if args.command == "_part":
        render_range(args.project, args.first, args.last, args.output, args.draft)
        return
    {"init": command_init, "check": command_check, "still": command_still, "render": command_render, "voice": command_voice, "align": command_align}[args.command](args)


if __name__ == "__main__":
    main()
