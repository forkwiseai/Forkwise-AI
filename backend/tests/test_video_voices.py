"""Voice providers for the video engines: which service a voice means, the fallback chain and word timings."""
import base64
import importlib.util
import json
import subprocess
import sys
from pathlib import Path

import pytest

MOTION = Path(__file__).resolve().parents[1] / "sandbox" / "motion"


def load():
    sys.path.insert(0, str(MOTION))
    spec = importlib.util.spec_from_file_location("voices_under_test", MOTION / "voices.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class Reply:
    def __init__(self, status, data=None, content=b""):
        self.status_code = status
        self._data = data
        self.content = content
        self.text = json.dumps(data) if data is not None else ""

    def json(self):
        return self._data


def pcm(seconds):
    return b"\x00\x10" * int(24000 * seconds)


def test_provider_is_guessed_from_the_voice_name():
    v = load()
    assert v.provider_of({"voice": "fa-IR-FaridNeural"}) == "edge"
    assert v.provider_of({"voice": "Kore"}) == "gemini"
    assert v.provider_of({"voice": "coral"}) == "openai"
    assert v.provider_of({"voice": "JBFqnCBsd6RMkjVDRZzb"}) == "elevenlabs"
    assert v.provider_of({"voice": "Kore", "provider": "openai"}) == "openai"


def test_gemini_audio_is_encoded_and_words_are_timed(tmp_path, monkeypatch):
    v = load()
    import requests
    monkeypatch.setenv("GEMINI_API_KEY", "test")
    seen = {}

    def post(url, headers, data, timeout):
        seen["url"], seen["body"] = url, json.loads(data)
        return Reply(200, {"candidates": [{"content": {"parts": [{"inlineData": {"mimeType": "audio/L16;codec=pcm;rate=24000",
                                                                               "data": base64.b64encode(pcm(1.5)).decode()}}]}}]})
    monkeypatch.setattr(requests, "post", post)
    out = tmp_path / "a.mp3"
    words, used = v.synthesize("Only two people survived.", {"voice": "Kore", "style": "calm and warm"}, out, "en", fallback_voice="en-US-AndrewMultilingualNeural")
    assert used == "gemini"
    assert "gemini" in seen["url"] and seen["body"]["contents"][0]["parts"][0]["text"].startswith("Say this calm and warm:")
    assert out.exists() and v.length_of(out) > 1.0
    assert [w["text"] for w in words] == ["Only", "two", "people", "survived."]
    assert all(a["start"] <= b["start"] for a, b in zip(words, words[1:]))


def test_elevenlabs_character_timings_become_words(tmp_path, monkeypatch):
    v = load()
    import requests
    monkeypatch.setenv("ELEVENLABS_API_KEY", "test")
    mp3 = tmp_path / "src.mp3"
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "sine=f=220:d=1", str(mp3)], check=True)
    chars = list("No way")
    align = {"characters": chars, "character_start_times_seconds": [0, .1, .2, .3, .4, .5], "character_end_times_seconds": [.1, .2, .3, .4, .5, .6]}
    monkeypatch.setattr(requests, "post", lambda url, headers, data, timeout: Reply(200, {"audio_base64": base64.b64encode(mp3.read_bytes()).decode(), "alignment": align}))
    words, used = v.synthesize("No way", {"voice": "JBFqnCBsd6RMkjVDRZzb"}, tmp_path / "b.mp3", "en")
    assert used == "elevenlabs"
    assert words == [{"text": "No", "start": 0, "end": 0.2}, {"text": "way", "start": 0.3, "end": 0.6}]


def test_a_quota_error_falls_back_to_the_free_voice(tmp_path, monkeypatch):
    v = load()
    import requests
    monkeypatch.setenv("GEMINI_API_KEY", "test")
    monkeypatch.setattr(requests, "post", lambda url, headers, data, timeout: Reply(429, {"error": "quota"}))
    used_edge = {}

    def fake_edge(text, spec, target):
        used_edge["voice"] = spec["voice"]
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "sine=f=220:d=1", str(target)], check=True)
        return [{"text": "Hi", "start": 0.1, "end": 0.5}]
    monkeypatch.setitem(v.SERVICES, "edge", fake_edge)
    notes = []
    words, used = v.synthesize("Hi", {"voice": "Kore"}, tmp_path / "c.mp3", "en", fallback_voice="en-US-AvaMultilingualNeural", log=notes.append)
    assert used == "edge" and used_edge["voice"] == "en-US-AvaMultilingualNeural"
    assert notes and "limit" in notes[0]


def test_nothing_reachable_raises_so_the_line_goes_silent_with_captions(tmp_path, monkeypatch):
    v = load()
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("GOOGLE_API_KEY", raising=False)

    def broken(text, spec, target):
        raise RuntimeError("offline")
    monkeypatch.setitem(v.SERVICES, "edge", broken)
    with pytest.raises(RuntimeError):
        v.synthesize("Hi", {"voice": "Kore"}, tmp_path / "d.mp3", "en", fallback_voice="en-US-AvaMultilingualNeural")


def test_pause_alignment_skips_the_silence(tmp_path):
    v = load()
    out = tmp_path / "p.wav"
    # 1 s of sound, 1 s of silence, 1 s of sound
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "sine=f=300:d=1", "-f", "lavfi", "-i", "anullsrc=r=44100:cl=mono:d=1",
                    "-f", "lavfi", "-i", "sine=f=300:d=1", "-filter_complex", "[0][1][2]concat=n=3:v=0:a=1", str(out)], check=True)
    words = v.align_by_pauses("First part. Second part", out)
    assert len(words) == 4
    assert words[2]["start"] >= 1.8, words
