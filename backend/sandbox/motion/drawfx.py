"""Forkwise Draw effects: camera, weather and particles, light, shapes, kinetic text, HUD and media layers.
These are methods of the kit `k` that every beat receives."""
import math
import os
import subprocess
from pathlib import Path

import cairo

from drawbase import TAU, clamp, eo, eoq, eio, eob, elastic, lerp, keys, hash01, ent, outro, mixc


class FXMixin:
    # ------------------------------------------------------------------ camera
    def camera(self, c, t, frames, shake=0.0, shake_hz=11.0):
        """Start a camera. frames = [(seconds, cx, cy, zoom[, ease])], cx/cy = the world point at the centre of the screen.
        Everything drawn until camera_end() is seen through it. Zoom 1 = the whole frame. A fifth number is rotation in radians:
        [(0, 960, 540, 1, 0), (2, 700, 400, 2.2, 0.05, "eio")]."""
        flat = []
        for item in frames:
            rest = list(item[1:])
            ease = rest.pop() if rest and isinstance(rest[-1], str) else None
            if rest and isinstance(rest[0], (tuple, list)):
                rest = list(rest[0])
            nums = tuple(rest) + (0.0,) * (4 - len(rest))
            flat.append((item[0], nums) + ((ease,) if ease else ()))
        cx, cy, zoom, rot = keys(t, flat)
        sx = sy = 0.0
        if shake:
            sx = (hash01(int(t * shake_hz), 1) - .5) * 2 * shake
            sy = (hash01(int(t * shake_hz), 2) - .5) * 2 * shake
        c.save()
        c.translate(self.W / 2 + sx, self.H / 2 + sy)
        c.rotate(rot)
        c.scale(zoom, zoom)
        c.translate(-cx, -cy)
        return zoom

    def camera_end(self, c):
        c.restore()

    def focus(self, t, t0, t1, point, zoom=2.0, home=None, hold=None, back=None):
        """Camera keyframes that glide from the whole frame to `point` between t0 and t1 and stay (or return after `hold` seconds).
        Use: k.camera(c, t, k.focus(t, 1.0, 2.2, (x, y), zoom=2.4))"""
        home = home or (self.W / 2, self.H / 2)
        frames = [(0, home[0], home[1], 1.0), (t0, home[0], home[1], 1.0), (t1, point[0], point[1], zoom, "eio")]
        if hold is not None:
            frames.append((t1 + hold, point[0], point[1], zoom))
            frames.append((t1 + hold + (back or (t1 - t0)), home[0], home[1], 1.0, "eio"))
        return frames

    def punch(self, t, at, amount=0.06, dur=0.35):
        """A quick zoom bump at time `at`, for beats and impacts. Returns a scale to apply with c.scale around the centre."""
        p = (t - at) / dur
        return 1.0 + amount * (1 - eo(p)) if 0 <= p <= 1 else 1.0

    def shake_offset(self, t, amount=12, hz=18.0, start=0.0, dur=0.5):
        p = (t - start) / dur
        if p < 0 or p > 1:
            return 0.0, 0.0
        decay = (1 - p) ** 2 * amount
        return (hash01(int(t * hz), 3) - .5) * 2 * decay, (hash01(int(t * hz), 4) - .5) * 2 * decay

    # ------------------------------------------------------------------ weather and particles
    def rain(self, c, t, density=140, wind=0.25, speed=1500, col=None, a=0.35, length=46, area=None):
        x0, y0, w, h = area or (0, 0, self.W, self.H)
        col = col or (0.75, 0.82, 1.0)
        c.save()
        c.rectangle(x0, y0, w, h)
        c.clip()
        c.set_line_width(max(1.2, self.W / 900))
        c.set_line_cap(cairo.LINE_CAP_ROUND)
        for i in range(density):
            r1, r2, r3 = hash01(i, 11), hash01(i, 12), hash01(i, 13)
            sp = speed * (0.7 + 0.6 * r2)
            y = (r1 * (h + 200) + t * sp) % (h + 200) - 100
            x = x0 + (r3 * (w + 300) - 150 + y * wind * 0.4) % (w + 300) - 100
            self.rgba(c, col, a * (0.4 + 0.6 * r2))
            c.move_to(x0 + x, y0 + y)
            c.line_to(x0 + x - length * wind, y0 + y + length)
            c.stroke()
        c.restore()

    def snow(self, c, t, density=90, col=None, a=0.8, area=None):
        x0, y0, w, h = area or (0, 0, self.W, self.H)
        col = col or (1, 1, 1)
        for i in range(density):
            r1, r2, r3, r4 = hash01(i, 21), hash01(i, 22), hash01(i, 23), hash01(i, 24)
            y = (r1 * h + t * (40 + 90 * r2)) % h
            x = (r3 * w + math.sin(t * (0.6 + r4) + i) * 30) % w
            self.rgba(c, col, a * (0.3 + 0.7 * r2))
            c.arc(x0 + x, y0 + y, 1.5 + 3.5 * r2, 0, TAU)
            c.fill()

    def confetti(self, c, t, start, count=140, dur=3.5, colors=None, origin=None, spread=1.0):
        """A burst that rains down. origin=(x, y) shoots from a point, otherwise it falls from the top."""
        age = t - start
        if age < 0 or age > dur + 1:
            return
        colors = colors or [(1, .55, .1), (.2, .8, .9), (1, .85, .2), (.9, .3, .5), (.4, .9, .5), (1, 1, 1)]
        for i in range(count):
            r = [hash01(i, k) for k in range(31, 37)]
            if origin:
                ang = -math.pi / 2 + (r[0] - .5) * 2.6 * spread
                v = 500 + 900 * r[1]
                x = origin[0] + math.cos(ang) * v * age * (1 - 0.35 * age / dur)
                y = origin[1] + math.sin(ang) * v * age + 900 * age * age * 0.5 * (0.5 + r[2])
            else:
                x = r[0] * self.W + math.sin(age * (2 + 3 * r[1]) + i) * 40
                y = -60 + age * (260 + 420 * r[2]) + r[3] * -300
            fade = clamp((dur + 1 - age) / 1.0)
            c.save()
            c.translate(x, y)
            c.rotate(age * (3 + 8 * r[4]) + i)
            c.scale(1, math.cos(age * (4 + 6 * r[5]) + i))
            self.rgba(c, colors[i % len(colors)], fade)
            c.rectangle(-7, -4, 14, 8)
            c.fill()
            c.restore()

    def sparks(self, c, t, start, x, y, count=40, dur=1.0, col=None, power=500):
        age = t - start
        if age < 0 or age > dur:
            return
        col = col or (1, .8, .3)
        for i in range(count):
            ang = hash01(i, 41) * TAU
            v = power * (0.3 + hash01(i, 42))
            px, py = x + math.cos(ang) * v * age, y + math.sin(ang) * v * age + 400 * age * age
            self.rgba(c, col, (1 - age / dur) ** 1.5)
            c.arc(px, py, 3.5 * (1 - age / dur) + 0.8, 0, TAU)
            c.fill()

    def stars(self, c, t, count=70, area=None, a=0.9):
        x0, y0, w, h = area or (0, 0, self.W, self.H * 0.6)
        for i in range(count):
            tw = 0.5 + 0.5 * math.sin(t * (1 + 2 * hash01(i, 51)) + i)
            self.rgba(c, (1, 1, 1), a * (0.2 + 0.8 * tw) * 0.8)
            c.arc(x0 + hash01(i, 52) * w, y0 + hash01(i, 53) * h, 0.8 + 1.6 * hash01(i, 54), 0, TAU)
            c.fill()

    def dust(self, c, t, count=40, a=0.25, area=None, col=None):
        x0, y0, w, h = area or (0, 0, self.W, self.H)
        col = col or (1, 1, 1)
        for i in range(count):
            x = (hash01(i, 61) * w + t * (6 + 14 * hash01(i, 62))) % w
            y = (hash01(i, 63) * h - t * (4 + 10 * hash01(i, 64))) % h
            self.glow(c, x0 + x, y0 + y, 6 + 14 * hash01(i, 65), col, a * (0.3 + 0.7 * hash01(i, 66)))

    def clouds(self, c, t, y, count=5, col=None, a=0.9, speed=20, scale=1.0):
        col = col or (1, 1, 1)
        for i in range(count):
            x = (hash01(i, 71) * (self.W + 600) + t * speed * (0.6 + hash01(i, 72))) % (self.W + 600) - 300
            s = scale * (0.7 + 0.8 * hash01(i, 73))
            yy = y + hash01(i, 74) * self.H * 0.08
            self.rgba(c, col, a)
            for dx, dy, r in ((0, 0, 60), (55, -18, 70), (115, 0, 58), (60, 14, 52)):
                c.arc(x + dx * s, yy + dy * s, r * s, 0, TAU)
                c.fill()

    # ------------------------------------------------------------------ light and colour
    def spotlight(self, c, x, y_top, y_floor, width_floor=420, width_top=60, a=0.55, col=None, pool=True):
        """A cone of light from above onto the floor, with a bright pool where it lands."""
        col = col or (1, .96, .85)
        g = cairo.LinearGradient(0, y_top, 0, y_floor)
        g.add_color_stop_rgba(0, col[0], col[1], col[2], a)
        g.add_color_stop_rgba(1, col[0], col[1], col[2], a * 0.18)
        c.save()
        c.move_to(x - width_top / 2, y_top)
        c.line_to(x + width_top / 2, y_top)
        c.line_to(x + width_floor / 2, y_floor)
        c.line_to(x - width_floor / 2, y_floor)
        c.close_path()
        c.set_source(g)
        c.fill()
        if pool:
            c.save()
            c.translate(x, y_floor)
            c.scale(1, 0.18)
            rg = cairo.RadialGradient(0, 0, 0, 0, 0, width_floor / 2)
            rg.add_color_stop_rgba(0, col[0], col[1], col[2], min(1, a * 1.4))
            rg.add_color_stop_rgba(1, col[0], col[1], col[2], 0)
            c.set_source(rg)
            c.arc(0, 0, width_floor / 2, 0, TAU)
            c.fill()
            c.restore()
        c.restore()

    def light_cone(self, c, x, y, angle, length=420, spread=0.32, a=0.5, col=None):
        """A headlight or flashlight beam from (x, y) pointing at `angle` radians."""
        col = col or (1, .95, .75)
        c.save()
        c.translate(x, y)
        c.rotate(angle)
        g = cairo.LinearGradient(0, 0, length, 0)
        g.add_color_stop_rgba(0, col[0], col[1], col[2], a)
        g.add_color_stop_rgba(1, col[0], col[1], col[2], 0)
        c.set_source(g)
        c.move_to(0, 0)
        c.line_to(length, -length * spread)
        c.line_to(length, length * spread)
        c.close_path()
        c.fill()
        c.restore()

    def tint(self, c, col, a):
        """Colour the whole frame (night blue, warm sunset, danger red)."""
        if a > 0:
            self.rgba(c, col, a)
            c.paint()

    def flash(self, c, t, at, dur=0.35, col=None, a=0.9):
        p = (t - at) / dur
        if 0 <= p <= 1:
            self.tint(c, col or (1, 1, 1), a * (1 - p) ** 2)

    def vignette_hard(self, c, a=0.5):
        g = cairo.RadialGradient(self.W / 2, self.H / 2, self.H * .25, self.W / 2, self.H / 2, self.H * .8)
        g.add_color_stop_rgba(0, 0, 0, 0, 0)
        g.add_color_stop_rgba(1, 0, 0, 0, a)
        c.set_source(g)
        c.paint()

    def gradient_bg(self, c, top, bottom, a=1.0, area=None):
        x0, y0, w, h = area or (0, 0, self.W, self.H)
        g = cairo.LinearGradient(0, y0, 0, y0 + h)
        g.add_color_stop_rgba(0, top[0], top[1], top[2], a)
        g.add_color_stop_rgba(1, bottom[0], bottom[1], bottom[2], a)
        c.set_source(g)
        c.rectangle(x0, y0, w, h)
        c.fill()

    # ------------------------------------------------------------------ scenery
    def skyline(self, c, t, y_base, seed=3, layers=3, col=None, windows=True, parallax=0.0, h_max=None):
        """A city of lit windows. Layers further away are smaller and bluer. parallax slides them as t grows."""
        col = col or (0.10, 0.12, 0.28)
        h_max = h_max or self.H * 0.38
        for layer in range(layers):
            depth = layer / max(1, layers - 1)
            shade = mixc(col, (0.2, 0.25, 0.5), 1 - depth) if layers > 1 else col
            x = -((t * parallax * (0.3 + 0.7 * depth)) % 400) - 100
            i = 0
            while x < self.W + 100:
                w = 90 + 130 * hash01(seed, layer, i, 1)
                h = h_max * (0.35 + 0.65 * hash01(seed, layer, i, 2)) * (0.6 + 0.4 * depth)
                self.rgba(c, shade, 1)
                c.rectangle(x, y_base - h, w, h + 400)
                c.fill()
                if windows:
                    step = 28 + 8 * (1 - depth)
                    for wy in range(int(y_base - h + 24), int(y_base - 20), int(step)):
                        for wx in range(int(x + 14), int(x + w - 18), int(step * 0.9)):
                            if hash01(seed, layer, i, wx // 7, wy // 7) > 0.55:
                                lit = 0.5 + 0.5 * math.sin(t * 0.3 + wx + wy)
                                self.rgba(c, (1, .82, .38), 0.45 + 0.4 * depth * lit)
                                c.rectangle(wx, wy, 11, 14)
                                c.fill()
                x += w + 6 + 14 * hash01(seed, layer, i, 3)
                i += 1

    def ground(self, c, y, col=None, h=None, line_col=None, dashes=True, t=0.0, speed=0):
        col = col or (0.08, 0.09, 0.2)
        self.rgba(c, col, 1)
        c.rectangle(0, y, self.W, h or (self.H - y))
        c.fill()
        if dashes:
            self.rgba(c, line_col or (1, 1, 1), 0.25)
            off = (t * speed) % 260
            x = -260 + off
            while x < self.W:
                c.rectangle(x, y + (h or 120) * 0.45, 130, 7)
                c.fill()
                x += 260

    # ------------------------------------------------------------------ shapes and UI
    def bubble(self, c, t, text, x, y, w=560, size=64, delay=0.0, role="sans_b", fill=None, ink=None, tail=None, a=1.0):
        """A speech or question bubble that pops in with a little overshoot."""
        p = ent(t, delay, 0.55, eob)
        if p <= 0:
            return
        fill = fill or (1, .97, .9)
        ink = ink or (0.1, 0.1, 0.12)
        lines = self.wrap(c, text, role, size, w - 70)
        h = len(lines) * size * 1.12 + 56
        c.save()
        c.translate(x, y + h / 2)
        c.scale(p, p)
        c.translate(-x, -(y + h / 2))
        self.rgba(c, (0, 0, 0), 0.25 * a)
        self.rrect(c, x - w / 2 + 6, y + 10, w, h, h / 2 if len(lines) == 1 else 60)
        c.fill()
        self.rgba(c, fill, a)
        self.rrect(c, x - w / 2, y, w, h, h / 2 if len(lines) == 1 else 60)
        c.fill()
        if tail:
            c.move_to(x - 20, y + h - 6)
            c.line_to(tail[0], tail[1])
            c.line_to(x + 28, y + h - 6)
            c.close_path()
            c.fill()
        for i, line in enumerate(lines):
            self.text(c, line, x, y + 28 + size * (0.92 + 1.12 * i), role, size, ink, a, anchor="c")
        c.restore()

    def hud(self, c, t, items, y=None, h=None, a=1.0, delay=0.0):
        """A status bar like START / AGE 22 / $3.20. items = [(text, colour, role)] laid out evenly across the width."""
        y = self.H - self.margin * 3.2 if y is None else y
        h = h or self.H * 0.045
        p = ent(t, delay, 0.6)
        if p <= 0:
            return
        x0, w = self.margin * 0.6, self.W - self.margin * 1.2
        self.rgba(c, (1, 1, 1), 0.07 * p * a)
        self.rrect(c, x0, y, w, h, h * 0.3)
        c.fill()
        n = len(items)
        for i, item in enumerate(items):
            text, col = item[0], item[1] if len(item) > 1 else self.INK
            role = item[2] if len(item) > 2 else "sans_b"
            anchor = "l" if i == 0 else "r" if i == n - 1 else "c"
            xx = x0 + h * 0.5 if i == 0 else x0 + w - h * 0.5 if i == n - 1 else x0 + w * i / (n - 1)
            self.text(c, text, xx, y + h * 0.68, role, h * 0.5, col, p * a, anchor=anchor)

    def ticker(self, c, t, y, items, col=None, speed=140, size=34):
        col = col or self.ACC
        text = "     ".join(items) + "     "
        width = self.width(c, text, "mono_b", size)
        x = -(t * speed) % width
        self.rgba(c, (1, 1, 1), 0.06)
        c.rectangle(0, y - size * 1.4, self.W, size * 2)
        c.fill()
        xx = -x
        while xx < self.W:
            self.text(c, text, xx, y, "mono_b", size, col, 0.9)
            xx += width

    def words_pop(self, c, t, text, x, y, size=110, delay=0.0, stagger=0.14, col=None, role="sans_b", anchor="c", hi=None, hi_col=None, a=1.0):
        """Kinetic text: each word pops in with an overshoot. hi = list of word indexes drawn in hi_col."""
        words = text.split()
        self.font(c, role, size)
        space = size * 0.3
        widths = [self.width(c, wd, role, size) for wd in words]
        total = sum(widths) + space * (len(words) - 1)
        cx = x - total / 2 if anchor == "c" else x
        for i, wd in enumerate(words):
            p = ent(t, delay + i * stagger, 0.5, eob)
            if p > 0:
                c.save()
                c.translate(cx + widths[i] / 2, y - size * 0.3)
                c.scale(p, p)
                self.text(c, wd, -widths[i] / 2, size * 0.3, role, size, (hi_col or self.ACC) if hi and i in hi else (col or self.INK), a * clamp(p * 1.4))
                c.restore()
            cx += widths[i] + space

    def slam(self, c, t, text, x, y, size=180, delay=0.0, col=None, role="sans_b", a=1.0):
        """A title that drops in large and settles with a shake."""
        p = (t - delay) / 0.35
        if p < 0:
            return
        s = 1 + 1.6 * (1 - eo(p))
        dx, dy = self.shake_offset(t, 14, 24, delay + 0.3, 0.35)
        c.save()
        c.translate(x + dx, y + dy)
        c.scale(s, s)
        self.text(c, text, 0, 0, role, size, col or self.INK, a * clamp(p * 2), anchor="c")
        c.restore()

    def ring(self, c, x, y, r, progress, col=None, width=14, a=1.0, back=0.12):
        self.rgba(c, self.INK, back * a)
        c.set_line_width(width)
        c.arc(x, y, r, 0, TAU)
        c.stroke()
        if progress > 0:
            self.rgba(c, col or self.ACC, a)
            c.set_line_cap(cairo.LINE_CAP_ROUND)
            c.arc(x, y, r, -math.pi / 2, -math.pi / 2 + TAU * clamp(progress))
            c.stroke()

    def starburst(self, c, x, y, r, t, col=None, a=0.6, rays=14):
        col = col or (1, .85, .3)
        c.save()
        c.translate(x, y)
        c.rotate(t * 0.4)
        for i in range(rays):
            ang = i * TAU / rays
            self.rgba(c, col, a)
            c.move_to(0, 0)
            c.arc(0, 0, r, ang, ang + TAU / rays / 2)
            c.close_path()
            c.fill()
        c.restore()

    # ------------------------------------------------------------------ media layers
    def _surface(self, path):
        cache = self.__dict__.setdefault("_images", {})
        if path in cache:
            return cache[path]
        from PIL import Image
        img = Image.open(path).convert("RGBA")
        data = bytearray(img.tobytes("raw", "BGRa"))
        surface = cairo.ImageSurface.create_for_data(data, cairo.FORMAT_ARGB32, img.width, img.height)
        if len(cache) > 24:
            cache.pop(next(iter(cache)))
        cache[path] = (surface, data, img.width, img.height)
        return cache[path]

    def image(self, c, path, x, y, w, h, fit="cover", zoom=(1.0, 1.0), pan=(0.0, 0.0), t=0.0, dur=1.0, radius=0, a=1.0, shadow=False):
        """A picture in the box (x, y, w, h). fit = cover or contain. zoom=(from, to) and pan=(dx, dy as 0..1 of the box) give a Ken Burns move over `dur` seconds."""
        full = Path(self.base_dir) / path if not os.path.isabs(path) else Path(path)
        surface, _, iw, ih = self._surface(str(full))
        p = eio(t / dur) if dur > 0 else 1.0
        zm = lerp(zoom[0], zoom[1], p)
        scale = (max if fit == "cover" else min)(w / iw, h / ih) * zm
        c.save()
        if shadow:
            self.rgba(c, (0, 0, 0), 0.35 * a)
            self.rrect(c, x + 8, y + 14, w, h, radius)
            c.fill()
        self.rrect(c, x, y, w, h, radius)
        c.clip()
        c.translate(x + w / 2 + pan[0] * w * p, y + h / 2 + pan[1] * h * p)
        c.scale(scale, scale)
        c.set_source_surface(surface, -iw / 2, -ih / 2)
        c.get_source().set_filter(cairo.FILTER_BEST)
        c.paint_with_alpha(a)
        c.restore()

    def video(self, c, path, t, x=0, y=0, w=None, h=None, fit="cover", start=0.0, radius=0, a=1.0, loop=False, speed=1.0):
        """A clip playing in the box. t is time in the beat; start is where in the clip it begins. Frames are cut once with ffmpeg and cached."""
        w = w or self.W
        h = h or self.H
        full = Path(self.base_dir) / path if not os.path.isabs(path) else Path(path)
        folder = self._clip_frames(full)
        frames = sorted(folder.glob("f*.jpg"))
        if not frames:
            return
        at = start + t * speed
        index = int(at * self.FPS)
        index = index % len(frames) if loop else min(index, len(frames) - 1)
        self.image(c, str(frames[max(0, index)]), x, y, w, h, fit=fit, radius=radius, a=a)

    def _clip_frames(self, clip):
        import hashlib
        key = hashlib.sha1((str(clip) + str(clip.stat().st_mtime_ns) + str(self.FPS) + str(self.W)).encode()).hexdigest()[:12]
        folder = Path(self.cache_dir) / ("clip-" + key)
        if (folder / "done").exists():
            return folder
        tmp = Path(str(folder) + ".tmp%d" % os.getpid())
        tmp.mkdir(parents=True, exist_ok=True)
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(clip), "-vf", "fps=%d,scale='min(%d,iw)':-2" % (self.FPS, self.W), "-q:v", "3", str(tmp / "f%06d.jpg")], check=True)
        (tmp / "done").write_text("1")
        try:
            os.rename(tmp, folder)
        except OSError:
            pass  # another worker finished first
        return folder if (folder / "done").exists() else tmp
