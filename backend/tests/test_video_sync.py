"""Word-synced direction in Forkwise Motion: *keywords*, word cues, the HUD and the checks around them."""
import importlib.util
import json
import subprocess
import sys
from pathlib import Path

import pytest

MOTION = Path(__file__).resolve().parents[1] / "sandbox" / "motion"
LINE = "That embarrassing thing you did today? Almost *nobody* noticed it, and only *two people* remember."


def load():
    spec = importlib.util.spec_from_file_location("fwmotion_sync_under_test", MOTION / "fwmotion.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def make(tmp_path, script, project_extra=None, hud=None):
    (tmp_path / "scenes").mkdir()
    (tmp_path / "assets").mkdir()
    (tmp_path / "scenes" / "01.html").write_text(
        '<!doctype html><html><head><meta charset="utf-8"><style>#stage{position:absolute;inset:0;overflow:hidden;background:#000}'
        "#box{position:absolute;left:760px;top:340px;width:400px;height:400px;background:#ff0000}</style></head>"
        '<body><div id="stage"><div id="box"></div></div><script>' + script + "</script></body></html>")
    data = {"title": "t", "size": "16:9", "fps": 30, "language": "en", "voices": {"narrator": {"voice": "en-US-AndrewMultilingualNeural"}},
            "scenes": [{"file": "scenes/01.html", "lines": [{"who": "narrator", "text": LINE}]}]}
    if hud is not None:
        (tmp_path / "scenes" / "hud.html").write_text(hud)
        data["hud"] = {"file": "scenes/hud.html"}
        data["scenes"][0]["hud"] = {"level": "LEVEL 1"}
    data.update(project_extra or {})
    (tmp_path / "project.json").write_text(json.dumps(data))


def errors(problems):
    return [p for p in problems if p["level"] == "error"]


def test_keywords_are_stripped_for_the_voice_and_marked_on_the_words():
    m = load()
    plain, keys = m.split_keys("Only *one* in *four*. Then *two people*?")
    assert plain == "Only one in four. Then two people?"
    assert keys == {1, 3, 5, 6}
    words = [{"text": t, "start": i, "end": i + 0.5} for i, t in enumerate(plain.split())]
    marked = [w["text"] for w in m.mark_keys(words, plain, keys) if w.get("key")]
    assert marked == ["one", "four.", "two", "people?"]


def test_a_cue_on_words_the_scene_says_passes(tmp_path):
    make(tmp_path, 'FW.enter("#box", "nobody", "pop"); FW.focus("#box", "two people:end+0.2")')
    assert errors(load().lint_project(tmp_path)) == []


def test_a_cue_on_words_the_scene_never_says_is_refused(tmp_path):
    make(tmp_path, 'FW.enter("#box", "nobdy", "pop")')
    problems = errors(load().lint_project(tmp_path))
    assert any("nobdy" in p["what"] for p in problems)


def test_a_long_line_with_nothing_timed_to_it_is_flagged(tmp_path):
    make(tmp_path, 'FW.fromTo("#box", { opacity: 0 }, { opacity: 1 }, 0, 1)')
    problems = load().lint_project(tmp_path)
    assert errors(problems) == []
    assert any("nothing timed" in p["what"] for p in problems)


def test_hud_file_is_checked_and_not_called_an_orphan(tmp_path):
    make(tmp_path, 'FW.enter("#box", "nobody")', hud='<b data-hud="level"></b>')
    problems = load().lint_project(tmp_path)
    assert not any("hud.html" in p["where"] for p in problems)
    (tmp_path / "scenes" / "hud.html").unlink()
    assert any("HUD file" in p["what"] for p in errors(load().lint_project(tmp_path)))


def test_hud_values_carry_forward_between_scenes(tmp_path):
    m = load()
    make(tmp_path, 'FW.enter("#box", "nobody")', hud='<b data-hud="level"></b>')
    data = json.loads((tmp_path / "project.json").read_text())
    data["scenes"].append({"file": "scenes/01.html", "hud": {"money": "$9,200"}, "lines": [{"text": LINE}]})
    data["scenes"].append({"file": "scenes/01.html", "lines": [{"text": LINE}]})
    (tmp_path / "project.json").write_text(json.dumps(data))
    states = m.hud_states(m.Project(tmp_path))
    assert states[1] == ({"level": "LEVEL 1", "money": "$9,200"}, {"level": "LEVEL 1"})
    assert states[2][0] == {"level": "LEVEL 1", "money": "$9,200"}


def test_friendly_transition_names_map_to_ffmpeg():
    m = load()
    assert m.TRANSITION_NAMES["flash"] == "fadewhite"
    assert all(v in m.XFADE for v in m.TRANSITION_NAMES.values())


def still(tmp_path, at, out):
    return subprocess.run([sys.executable, str(MOTION / "fwmotion.py"), "still", str(tmp_path), "--scene", "1", "--at", str(at), "-o", str(out)],
                          capture_output=True, text=True, timeout=180)


def test_an_entrance_lands_on_its_word(tmp_path):
    """The box is invisible before "nobody" is said and on screen just after it."""
    pytest.importorskip("playwright")
    make(tmp_path, 'FW.enter("#box", "nobody", "fade", 0.3)')
    first = still(tmp_path, 0.2, tmp_path / "a.png")
    if not (tmp_path / "a.png").exists():
        if "chromium" in (first.stdout + first.stderr).lower():
            pytest.skip("no browser here")
        raise AssertionError(first.stdout + first.stderr)
    timing = json.loads((tmp_path / "build" / "timing.json").read_text())
    cue = next(w for w in timing["scenes"][0]["lines"][0]["words"] if w["text"].startswith("nobody"))
    assert cue.get("key") is True
    still(tmp_path, max(0.0, cue["start"] - 0.25), tmp_path / "before.png")
    still(tmp_path, cue["start"] + 0.5, tmp_path / "after.png")
    from PIL import Image
    before = Image.open(tmp_path / "before.png").convert("RGB").getpixel((960, 540))
    after = Image.open(tmp_path / "after.png").convert("RGB").getpixel((960, 540))
    assert before[0] < 60, before
    assert after[0] > 200 and after[1] < 60, after


def test_still_gaps_find_long_stretches_without_moves():
    m = load()
    assert m.still_gaps([[0, 2], [2.5, 4]], 20, 5) == [(4.0, 20.0)]
    assert m.still_gaps([[0, 3], [7, 9], [12, 19.5]], 20, 5) == []
    assert m.still_gaps([], 4, 5) == []


def test_inspect_refuses_a_scene_that_freezes_while_the_voice_talks(tmp_path):
    """The box appears at 0.5 s and then nothing happens for the rest of a long line."""
    pytest.importorskip("playwright")
    long_line = " ".join(["word%d" % i for i in range(60)])
    make(tmp_path, 'FW.fromTo("#box", { opacity: 0 }, { opacity: 1 }, 0, 0.5)')
    data = json.loads((tmp_path / "project.json").read_text())
    data["scenes"][0]["lines"] = [{"who": "narrator", "text": long_line}]
    (tmp_path / "project.json").write_text(json.dumps(data))
    done = subprocess.run([sys.executable, str(MOTION / "fwmotion.py"), "inspect", str(tmp_path)], capture_output=True, text=True, timeout=300)
    text = done.stdout + done.stderr
    if "chromium" in text.lower() and "executable" in text.lower():
        pytest.skip("no browser here")
    assert done.returncode == 1, text
    assert "nothing moves" in text
    # moving on the words fixes it
    (tmp_path / "scenes" / "01.html").write_text((tmp_path / "scenes" / "01.html").read_text().replace(
        "FW.fromTo(", 'FW.to("#box", { rotate: 360 }, "word1", 40, "linear"); FW.fromTo('))
    done = subprocess.run([sys.executable, str(MOTION / "fwmotion.py"), "inspect", str(tmp_path)], capture_output=True, text=True, timeout=300)
    assert "nothing moves" not in done.stdout, done.stdout


def test_words_in_another_alphabet_are_refused(tmp_path):
    make(tmp_path, 'FW.enter("#box", "nobody")')
    data = json.loads((tmp_path / "project.json").read_text())
    data["language"] = "fa"
    data["scenes"][0]["lines"] = [{"text": "این بود 제국 آرش و زنگ‌های Банк‌ها"}]
    (tmp_path / "project.json").write_text(json.dumps(data))
    problems = errors(load().lint_project(tmp_path))
    assert any("another alphabet" in p["what"] for p in problems)


def test_a_slow_drift_is_not_a_beat(tmp_path):
    """A scene whose only motion after its opening is a 15 px bob and a slow camera drift is still frozen."""
    pytest.importorskip("playwright")
    long_line = " ".join(["word%d" % i for i in range(60)])
    make(tmp_path, 'FW.fromTo("#box", { opacity: 0 }, { opacity: 1 }, 0, 0.5);'
                   'FW.keys("#box", [{ t: 0, y: 0 }, { t: 10, y: -15 }, { t: 20, y: 10 }, { t: 30, y: 0 }]);'
                   'FW.camera("#stage", [{ t: 0, zoom: 1 }, { t: 15, zoom: 1.1, x: -60 }, { t: 30, zoom: 1.15 }])')
    data = json.loads((tmp_path / "project.json").read_text())
    data["scenes"][0]["lines"] = [{"who": "narrator", "text": long_line}]
    (tmp_path / "project.json").write_text(json.dumps(data))
    done = subprocess.run([sys.executable, str(MOTION / "fwmotion.py"), "inspect", str(tmp_path)], capture_output=True, text=True, timeout=300)
    if "chromium" in (done.stdout + done.stderr).lower() and "executable" in (done.stdout + done.stderr).lower():
        pytest.skip("no browser here")
    assert "nothing moves" in done.stdout, done.stdout
