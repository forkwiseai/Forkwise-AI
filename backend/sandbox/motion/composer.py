#!/usr/bin/env python3
"""Forkwise composer: original background music for a scene or a whole film, made from a mood and a length.

  python3 composer.py hopeful 42 -o build/music/hopeful.wav [--seed 3] [--bpm 100]

Moods: hopeful, epic, tense, calm, playful, sad, corporate, lofi, mystery, triumphant, action, dreamy.
Everything is synthesised here (no samples, no downloads), so the music is always available, always the right
length and free to use. Pads, bass, an arpeggio or melody and drums are written from a chord progression in the
mood's key; the seed varies the melody and patterns so two scenes in one mood do not sound identical. The track
ends on the tonic with a fade, so it can sit under a voice and end with the scene."""
import argparse
import math
import wave
from pathlib import Path

import numpy as np

try:
    from scipy.signal import butter, sosfilt
except Exception:  # scipy is in the sandbox image; without it the music is only a little brighter
    butter = sosfilt = None

RATE = 44100
NOTES = {"C": 0, "C#": 1, "D": 2, "D#": 3, "E": 4, "F": 5, "F#": 6, "G": 7, "G#": 8, "A": 9, "A#": 10, "B": 11}
MAJOR = {"I": (0, [0, 4, 7]), "ii": (2, [0, 3, 7]), "iii": (4, [0, 3, 7]), "IV": (5, [0, 4, 7]), "V": (7, [0, 4, 7]), "vi": (9, [0, 3, 7]),
         "bVII": (10, [0, 4, 7]), "bVI": (8, [0, 4, 7]), "i": (0, [0, 3, 7]), "iv": (5, [0, 3, 7]), "v": (7, [0, 3, 7]), "bIII": (3, [0, 4, 7]),
         "Imaj7": (0, [0, 4, 7, 11]), "vi7": (9, [0, 3, 7, 10]), "ii7": (2, [0, 3, 7, 10]), "V7": (7, [0, 4, 7, 10]), "IVmaj7": (5, [0, 4, 7, 11])}
MOODS = {
    "hopeful":    {"key": "D", "bpm": 96, "prog": ["I", "V", "vi", "IV"], "lead": "arp", "drums": "soft", "bright": 0.7},
    "epic":       {"key": "D", "bpm": 84, "prog": ["i", "bVI", "bIII", "bVII"], "lead": "brass", "drums": "epic", "bright": 0.55},
    "tense":      {"key": "E", "bpm": 112, "prog": ["i", "i", "bVI", "v"], "lead": "pulse", "drums": "tick", "bright": 0.4},
    "calm":       {"key": "F", "bpm": 72, "prog": ["Imaj7", "IVmaj7", "vi7", "IVmaj7"], "lead": "bell", "drums": "none", "bright": 0.5},
    "playful":    {"key": "G", "bpm": 118, "prog": ["I", "vi", "ii", "V"], "lead": "pluck", "drums": "bounce", "bright": 0.85},
    "sad":        {"key": "A", "bpm": 66, "prog": ["i", "bVI", "bIII", "bVII"], "lead": "bell", "drums": "none", "bright": 0.35},
    "corporate":  {"key": "C", "bpm": 104, "prog": ["I", "V", "vi", "IV"], "lead": "pluck", "drums": "clap", "bright": 0.75},
    "lofi":       {"key": "A#", "bpm": 80, "prog": ["ii7", "V7", "Imaj7", "vi7"], "lead": "keys", "drums": "lofi", "bright": 0.4},
    "mystery":    {"key": "C#", "bpm": 76, "prog": ["i", "bVI", "i", "v"], "lead": "bell", "drums": "tick", "bright": 0.3},
    "triumphant": {"key": "C", "bpm": 100, "prog": ["I", "IV", "V", "I"], "lead": "brass", "drums": "epic", "bright": 0.8},
    "action":     {"key": "E", "bpm": 128, "prog": ["i", "bVII", "bVI", "bVII"], "lead": "pulse", "drums": "drive", "bright": 0.6},
    "dreamy":     {"key": "E", "bpm": 70, "prog": ["Imaj7", "vi7", "IVmaj7", "V"], "lead": "arp", "drums": "none", "bright": 0.45},
}
ALIASES = {"happy": "playful", "inspiring": "hopeful", "motivational": "hopeful", "uplifting": "hopeful", "dark": "mystery", "suspense": "tense",
           "cinematic": "epic", "news": "corporate", "tech": "corporate", "chill": "lofi", "romantic": "dreamy", "victory": "triumphant",
           "energetic": "action", "funny": "playful", "emotional": "sad", "peaceful": "calm"}


def freq(midi):
    return 440.0 * 2 ** ((midi - 69) / 12.0)


def env(n, attack=0.01, release=0.2, sustain=1.0):
    a = max(1, int(attack * RATE))
    r = max(1, int(release * RATE))
    e = np.full(n, sustain, dtype=np.float64)
    e[:min(a, n)] = np.linspace(0, 1, min(a, n)) * sustain
    if n > r:
        e[-r:] *= np.linspace(1, 0, r)
    return e


FILTERS = {}


def soften(x, cutoff, kind="lowpass"):
    """A gentle 2nd-order filter so saw waves sound warm under a voice instead of buzzing."""
    if sosfilt is None:
        return x
    key = (kind, int(cutoff))
    if key not in FILTERS:
        FILTERS[key] = butter(2, cutoff, btype=kind, fs=RATE, output="sos")
    return sosfilt(FILTERS[key], x)


def saw(f, t, detune=0.0):
    return 2.0 * ((t * f * (1 + detune)) % 1.0) - 1.0


def tone(kind, midi, length, bright):
    n = int(length * RATE)
    t = np.arange(n) / RATE
    f = freq(midi)
    if kind == "pad":
        x = (saw(f, t, -0.004) + saw(f, t, 0.004) + 0.5 * np.sin(2 * np.pi * f * t)) / 2.5
        return soften(x, 700 + 1600 * bright) * env(n, 0.6, 0.8) * 0.6
    if kind == "bass":
        x = np.sin(2 * np.pi * f * t) * 0.8 + saw(f, t) * 0.15
        return soften(x, 500) * env(n, 0.005, 0.08) * 0.9
    if kind in ("pluck", "arp"):
        x = (saw(f, t) * 0.6 + np.sin(2 * np.pi * f * t)) * np.exp(-t * (6 if kind == "pluck" else 4.5))
        return soften(x, 1800 + 2600 * bright) * env(n, 0.002, 0.05) * 0.5
    if kind == "bell":
        x = (np.sin(2 * np.pi * f * t) + 0.45 * np.sin(2 * np.pi * f * 2.76 * t) * np.exp(-t * 3) + 0.25 * np.sin(2 * np.pi * f * 5.4 * t) * np.exp(-t * 6)) * np.exp(-t * 1.6)
        return x * env(n, 0.002, 0.2) * 0.4
    if kind == "keys":
        x = (np.sin(2 * np.pi * f * t) + 0.3 * np.sin(2 * np.pi * 2 * f * t) + 0.1 * np.sin(2 * np.pi * 3 * f * t)) * np.exp(-t * 2.2)
        return x * env(n, 0.004, 0.15) * 0.5
    if kind == "brass":
        x = (saw(f, t, -0.003) + saw(f, t, 0.003)) / 2 * (1 - np.exp(-t * 8))
        return soften(x, 1400 + 1800 * bright) * env(n, 0.06, 0.25) * 0.45
    if kind == "pulse":
        x = np.sign(np.sin(2 * np.pi * f * t)) * 0.5 * np.exp(-t * 9)
        return soften(x, 2200) * env(n, 0.002, 0.03) * 0.4
    return np.zeros(n)


def kick(n):
    t = np.arange(n) / RATE
    f = 45 + 110 * np.exp(-t * 28)
    return np.sin(2 * np.pi * np.cumsum(f) / RATE) * np.exp(-t * 9) * 0.95


def snare(n, rng):
    t = np.arange(n) / RATE
    return (soften(rng.uniform(-1, 1, n), 5000) * np.exp(-t * 18) * 0.5 + np.sin(2 * np.pi * 190 * t) * np.exp(-t * 25) * 0.3)


def hat(n, rng, open_=False):
    t = np.arange(n) / RATE
    noise = soften(rng.uniform(-1, 1, n), 7000, "highpass")
    return soften(noise, 12000) * np.exp(-t * (14 if open_ else 55)) * 0.22


PATTERNS = {  # 16 steps per bar: k = kick, s = snare, h = hat, c = clap, o = open hat, t = tick
    "soft":   {"k": [0, 8], "h": [2, 6, 10, 14], "s": [12]},
    "epic":   {"k": [0, 3, 8, 11], "s": [4, 12], "h": [0, 2, 4, 6, 8, 10, 12, 14]},
    "tick":   {"t": [0, 2, 4, 6, 8, 10, 12, 14], "k": [0, 10]},
    "bounce": {"k": [0, 6, 8], "s": [4, 12], "h": [2, 6, 10, 14], "o": [14]},
    "clap":   {"k": [0, 4, 8, 12], "c": [4, 12], "h": [2, 6, 10, 14]},
    "lofi":   {"k": [0, 7, 10], "s": [4, 12], "h": [0, 2, 4, 6, 8, 10, 12, 14]},
    "drive":  {"k": [0, 4, 8, 12], "s": [4, 12], "h": list(range(0, 16))},
    "none":   {},
}


def compose(mood, seconds, seed=1, bpm=None):
    mood = ALIASES.get(mood, mood)
    spec = MOODS.get(mood, MOODS["hopeful"])
    rng = np.random.default_rng(seed)
    bpm = bpm or spec["bpm"]
    beat = 60.0 / bpm
    bar = beat * 4
    bars = max(2, int(math.ceil(seconds / bar)))
    total = int((bars * bar + 2.5) * RATE)
    left = np.zeros(total)
    right = np.zeros(total)
    root = 48 + NOTES[spec["key"]]  # C3 area
    bright = spec["bright"]
    lead = spec["lead"]

    def add(sound, at, pan=0.0, gain=1.0):
        start = int(at * RATE)
        end = min(total, start + len(sound))
        if start >= total:
            return
        piece = sound[:end - start] * gain
        left[start:end] += piece * (1 - max(0, pan))
        right[start:end] += piece * (1 + min(0, pan))

    melody_notes = None
    for b in range(bars):
        name = spec["prog"][b % len(spec["prog"])]
        offset, chord = MAJOR.get(name, MAJOR["I"])
        base = root + offset
        start = b * bar
        intro = b == 0
        # pad: the chord held through the bar, spread in stereo
        for i, interval in enumerate(chord):
            add(tone("pad", base + 12 + interval, bar + 0.6, bright), start, pan=(-0.4 + 0.8 * i / max(1, len(chord) - 1)), gain=0.16)
        # bass on the beats, root then fifth
        if not intro or spec["drums"] == "none":
            for q in range(4):
                note = base + (7 if q == 2 and rng.random() < 0.5 else 0)
                add(tone("bass", note - 12 + 12, beat * 0.9, bright), start + q * beat, gain=0.32)
        # lead line
        steps = 8 if lead in ("arp", "pluck", "pulse") else 4
        if melody_notes is None or b % 4 == 0:
            melody_notes = [int(rng.integers(0, len(chord) + 2)) for _ in range(steps)]
        for q in range(steps):
            pick = melody_notes[q]
            interval = chord[pick % len(chord)] + (12 if pick >= len(chord) else 0)
            if lead == "brass" and q % 2:
                continue
            length = beat * (4 / steps) * (1.6 if lead in ("bell", "keys", "brass") else 1.0)
            add(tone(lead, base + 24 + interval, length, bright), start + q * beat * (4 / steps), pan=0.25 if q % 2 else -0.25, gain=0.22 if not intro else 0.12)
        # drums (from the second bar, so each piece breathes in)
        pattern = PATTERNS.get(spec["drums"], {})
        if b >= 1 and pattern:
            step = beat / 4
            swing = step * 0.12 if spec["drums"] == "lofi" else 0
            for hit, positions in pattern.items():
                for p in positions:
                    at = start + p * step + (swing if p % 2 else 0)
                    if hit == "k":
                        add(kick(int(0.4 * RATE)), at, gain=0.55)
                    elif hit in ("s", "c"):
                        add(snare(int(0.25 * RATE), rng), at, pan=0.1, gain=0.32 if hit == "s" else 0.26)
                    elif hit == "h":
                        add(hat(int(0.08 * RATE), rng), at, pan=0.3, gain=0.5)
                    elif hit == "o":
                        add(hat(int(0.3 * RATE), rng, True), at, pan=0.3, gain=0.45)
                    elif hit == "t":
                        add(hat(int(0.05 * RATE), rng) * 0.8, at, pan=-0.3, gain=0.6)
    # end on the tonic
    end_at = bars * bar
    for i, interval in enumerate(MAJOR["I" if spec["prog"][0].isupper() else "i"][1]):
        add(tone("pad", root + 12 + interval, 2.4, bright), end_at, pan=-0.3 + 0.3 * i, gain=0.16)
    # space: a short stereo echo
    delay = int(beat * 0.75 * RATE)
    for channel, other in ((left, right), (right, left)):
        channel[delay:] += other[:-delay] * 0.18
    mix = np.stack([left, right], axis=1)
    length = int((seconds + 0.01) * RATE)
    mix = mix[:max(length, int(RATE))]
    fade_in = int(min(1.5, seconds * 0.1) * RATE)
    fade_out = int(min(2.5, seconds * 0.2) * RATE)
    mix[:fade_in] *= np.linspace(0, 1, fade_in)[:, None]
    mix[-fade_out:] *= np.linspace(1, 0, fade_out)[:, None]
    mix = np.stack([soften(soften(mix[:, c], 9000), 35, "highpass") for c in (0, 1)], axis=1)
    peak = np.max(np.abs(mix)) or 1.0
    mix = np.tanh(mix / peak * 1.05) * 0.85
    return mix


def write(mix, path):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    data = (np.clip(mix, -1, 1) * 32767).astype("<i2")
    with wave.open(str(path), "wb") as handle:
        handle.setnchannels(2)
        handle.setsampwidth(2)
        handle.setframerate(RATE)
        handle.writeframes(data.tobytes())
    return path


def make(mood, seconds, path, seed=1, bpm=None):
    return write(compose(mood, seconds, seed, bpm), path)


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("mood")
    parser.add_argument("seconds", type=float)
    parser.add_argument("-o", "--output", required=True)
    parser.add_argument("--seed", type=int, default=1)
    parser.add_argument("--bpm", type=int, default=0)
    args = parser.parse_args()
    make(args.mood, args.seconds, args.output, args.seed, args.bpm or None)
    print("Wrote " + args.output)


if __name__ == "__main__":
    main()
