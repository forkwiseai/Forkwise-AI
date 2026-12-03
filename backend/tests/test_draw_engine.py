"""Forkwise Draw: the pycairo frame renderer. It must make a real video from a small project, refuse projects that
would render broken, and be reachable from the video tool without needing the browser engine."""
import asyncio
import importlib.util
import subprocess
import sys
from pathlib import Path

import pytest

from app import config
from app.agent import video, sandbox

MOTION = Path(__file__).resolve().parent.parent / "sandbox" / "motion"
cairo = pytest.importorskip("cairo")
pytest.importorskip("numpy")


def load():
    spec = importlib.util.spec_from_file_location("fwdraw", MOTION / "fwdraw.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_init_check_still_and_render(tmp_path):
    draw = load()
    project = tmp_path / "p"
    draw.main(["init", str(project)])
    draw.main(["check", str(project)])
    sheet = tmp_path / "sheet.png"
    draw.main(["still", str(project), "--at", "intro:2", "--at", "numbers:4", "--sheet", "-o", str(sheet)])
    assert sheet.exists() and sheet.stat().st_size > 5000
    out = tmp_path / "out.mp4"
    draw.main(["render", str(project), "-o", str(out), "--draft", "--workers", "2"])
    assert out.exists()
    probe = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=nw=1:nk=1", str(out)], capture_output=True, text=True)
    assert abs(float(probe.stdout) - 15.5) < 0.2


def test_check_refuses_persian_text_and_duplicate_beats(tmp_path):
    draw = load()
    project = tmp_path / "bad"
    project.mkdir()
    (project / "draw.py").write_text('def a(k, c, t, d):\n    k.text(c, "سلام", 100, 100)\nBEATS = [("a", 4, a), ("a", 4, a)]\n')
    with pytest.raises(SystemExit):
        draw.main(["check", str(project)])


def test_missing_beats_is_a_clear_error(tmp_path):
    draw = load()
    project = tmp_path / "empty"
    project.mkdir()
    (project / "draw.py").write_text("CONFIG = {}\n")
    with pytest.raises(SystemExit) as problem:
        draw.main(["check", str(project)])
    assert "BEATS" in str(problem.value)


def test_fwmotion_routes_draw_to_the_engine(tmp_path):
    result = subprocess.run([sys.executable, str(MOTION / "fwmotion.py"), "draw", "init", str(tmp_path / "x")], capture_output=True, text=True)
    assert result.returncode == 0, result.stderr
    assert (tmp_path / "x" / "draw.py").exists()


def test_draw_runs_without_the_browser_probe(monkeypatch):
    seen = []

    async def fake_run(wid, command, timeout=120, limit=0, **kwargs):
        seen.append(command)
        return {"code": 0, "output": "ok"}

    class Run:
        wid = "w"
        user = {"id": "u"}

    monkeypatch.setattr(config, "VIDEO_RENDER", "auto")
    monkeypatch.setattr(sandbox, "run", fake_run)
    monkeypatch.setattr(sandbox, "relative", lambda wid, folder: "video")
    ok, log = asyncio.run(video.run_draw(Run(), Path("/x"), ["check", "."], 60))
    assert ok and len(seen) == 1 and " draw check ." in seen[0] and "doctor" not in seen[0]


def test_draw_is_off_when_video_is_off(monkeypatch):
    class Run:
        wid = "w"

    monkeypatch.setattr(config, "VIDEO_RENDER", "off")
    ok, log = asyncio.run(video.run_draw(Run(), Path("/x"), ["check", "."], 60))
    assert not ok and "off" in log


def story_project(tmp_path):
    draw = load()
    project = tmp_path / "story"
    draw.main(["init", str(project), "--template", "story"])
    return draw, project


def test_story_template_checks_and_renders_stills(tmp_path):
    draw, project = story_project(tmp_path)
    draw.main(["check", str(project)])
    sheet = tmp_path / "s.png"
    draw.main(["still", str(project), "--at", "rain:2", "--at", "group:4", "--at", "flag:3.6", "--at", "spot:4.5", "--sheet", "-o", str(sheet)])
    assert sheet.stat().st_size > 20000


def test_narration_cues_follow_the_words(tmp_path):
    draw, project = story_project(tmp_path)
    module, kit, timeline = draw.open_project(str(project))
    beat = next(b for b in timeline.beats if b["name"] == "group")
    kit.cur = beat
    start, end = kit._find("only two")
    assert 0.3 < start < end < beat["dur"]
    assert kit.when("never said", default=7.0) == 7.0
    assert kit.mouth((start + end) / 2) > 0.2
    assert kit.mouth(beat["dur"] + 5) == 0.0
    assert kit.all_words and kit.all_words == sorted(kit.all_words)


def test_every_transition_draws_without_error(tmp_path):
    draw = load()
    for name in sorted(draw.TRANSITIONS):
        project = tmp_path / ("t_" + name)
        project.mkdir()
        (project / "draw.py").write_text('def a(k, c, t, d):\n    k.text(c, "A", 100, 200, size=90)\ndef b(k, c, t, d):\n    k.text(c, "B", 100, 300, size=90)\n'
                                         'CONFIG = {"width": 640, "height": 360}\nBEATS = [("a", 3, a), ("b", 3, b, "%s")]\n' % name)
        module, kit, timeline = draw.open_project(str(project))
        surface, c = draw.surface_for(kit)
        for frame in range(int(2.4 * kit.FPS), int(3.4 * kit.FPS), 6):
            draw.render_one(kit, module, timeline, surface, c, frame)


def test_align_fits_a_recording_to_the_script(tmp_path):
    draw, project = story_project(tmp_path)
    module, config, beats, scenes = draw.load_project(str(project))
    proj = draw.DrawProject(str(project), config, scenes)
    words, at = [], 0.5
    for scene in scenes:
        for line in scene["lines"]:
            for w in line.split():
                words.append({"text": w, "start": at, "end": at + 0.3})
                at += 0.35
        at += 1.0
    timing = draw.align_voice(proj, words, "voice.mp3")
    assert len(timing["scenes"]) == len(scenes)
    assert all(s["lines"] and s["lines"][0]["clip"]["to"] > s["lines"][0]["clip"]["from"] for s in timing["scenes"])


def test_motion_blur_renders(tmp_path):
    draw = load()
    project = tmp_path / "mb"
    project.mkdir()
    (project / "draw.py").write_text('def a(k, c, t, d):\n    k.rgba(c, k.ACC)\n    c.rectangle(50 + t * 300, 100, 80, 80)\n    c.fill()\nCONFIG = {"width": 640, "height": 360, "motion_blur": 3}\nBEATS = [("a", 2, a)]\n')
    module, kit, timeline = draw.open_project(str(project))
    surface, c = draw.surface_for(kit)
    frame = draw.render_one(kit, module, timeline, surface, c, 20)
    assert frame.shape == (360, 640, 4)
