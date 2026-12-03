"""Shared maths for Forkwise Draw: easing, interpolation, colours, keyframes. No drawing here."""
import math

TAU = 6.283185307179586


def clamp(x, a=0.0, b=1.0):
    return a if x < a else b if x > b else x


def hexcolor(value):
    if not isinstance(value, str):
        return tuple(value)
    value = value.lstrip("#")
    if len(value) == 3:
        value = "".join(ch * 2 for ch in value)
    return tuple(int(value[i:i + 2], 16) / 255.0 for i in (0, 2, 4))


def mixc(a, b, t):
    return tuple(a[i] + (b[i] - a[i]) * t for i in range(3))


def lerp(a, b, t):
    return a + (b - a) * t


def eo(t):
    t = clamp(t)
    return 1 - (1 - t) ** 3


def eoq(t):
    t = clamp(t)
    return 1 - (1 - t) ** 5


def ei(t):
    t = clamp(t)
    return t * t * t


def eio(t):
    t = clamp(t)
    return 4 * t * t * t if t < .5 else 1 - (-2 * t + 2) ** 3 / 2


def eob(t, overshoot=1.70158):
    """ease out with a small overshoot, for pops and landings"""
    t = clamp(t) - 1
    return 1 + t * t * ((overshoot + 1) * t + overshoot)


def elastic(t):
    t = clamp(t)
    if t in (0.0, 1.0):
        return t
    return 2 ** (-10 * t) * math.sin((t * 10 - 0.75) * (TAU / 3)) + 1


def bounce(t):
    t = clamp(t)
    n, d = 7.5625, 2.75
    if t < 1 / d:
        return n * t * t
    if t < 2 / d:
        t -= 1.5 / d
        return n * t * t + 0.75
    if t < 2.5 / d:
        t -= 2.25 / d
        return n * t * t + 0.9375
    t -= 2.625 / d
    return n * t * t + 0.984375


def smooth(t):
    t = clamp(t)
    return t * t * (3 - 2 * t)


EASES = {"lin": lambda t: clamp(t), "eo": eo, "eoq": eoq, "ei": ei, "eio": eio, "eob": eob, "elastic": elastic, "bounce": bounce, "smooth": smooth}


def ent(t, delay, dur=0.85, f=eoq):
    """entrance progress 0..1 for something that starts at `delay` seconds"""
    return f((t - delay) / dur) if dur > 0 else 1.0


def outro(t, start, dur=0.5):
    """1 until `start`, then fades to 0 over `dur`"""
    return 1 - eo((t - start) / dur)


def keys(t, frames, default_ease="eio"):
    """Value at time t from keyframes [(time, value[, ease]), ...]. A value can be a number or a tuple of numbers.
    The ease belongs to the segment that ENDS at that key, like After Effects easy ease."""
    if not frames:
        return 0.0
    if t <= frames[0][0]:
        return frames[0][1]
    for i in range(1, len(frames)):
        t0, v0 = frames[i - 1][0], frames[i - 1][1]
        t1, v1 = frames[i][0], frames[i][1]
        if t <= t1:
            ease = EASES.get(frames[i][2] if len(frames[i]) > 2 else default_ease, eio)
            p = ease((t - t0) / (t1 - t0)) if t1 > t0 else 1.0
            if isinstance(v0, (tuple, list)):
                return tuple(lerp(v0[j], v1[j], p) for j in range(len(v0)))
            return lerp(v0, v1, p)
    return frames[-1][1]


def hash01(*parts):
    """A repeatable pseudo random number 0..1 from any numbers, so particles never flicker between frames."""
    n = 0
    for p in parts:
        n = (n * 73856093 ^ int(p * 1000) * 19349663) & 0xFFFFFFFF
    n = (n ^ (n >> 13)) * 1274126177 & 0xFFFFFFFF
    n ^= n >> 16
    return (n & 0xFFFFFF) / 0xFFFFFF
