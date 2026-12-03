"""The project check that runs before a Forkwise Motion render, and the camera's depth-layer fix."""
import importlib.util
import json
import shutil
from pathlib import Path

import pytest

MOTION = Path(__file__).resolve().parents[1] / "sandbox" / "motion"


def load():
    spec = importlib.util.spec_from_file_location("fwmotion_under_test", MOTION / "fwmotion.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


LINE = "Every great company starts with one person who decides that the small plan is not enough and begins to build something bigger today."

SCENE = """<!doctype html><html><head><meta charset="utf-8"></head><body><div id="stage"><div id="a"></div></div>
<script>
FW.fromTo("#a", { opacity: 0 }, { opacity: 1 }, 0, 1)
FW.camera("#stage", [{ t: 0, zoom: 1 }, { t: 5, zoom: 1.1 }])
%s
</script></body></html>"""


def make(tmp_path, extra_script="", music=None, sfx=None, scene_count=1):
    scenes = []
    (tmp_path / "scenes").mkdir()
    (tmp_path / "assets").mkdir()
    for i in range(scene_count):
        name = "scenes/%02d.html" % (i + 1)
        (tmp_path / name).write_text(SCENE % extra_script)
        entry = {"file": name, "duration": 8, "lines": [{"who": "narrator", "text": LINE}]}
        if sfx:
            entry["sfx"] = sfx
        scenes.append(entry)
    (tmp_path / "project.json").write_text(json.dumps({
        "title": "t", "size": "16:9", "fps": 30, "language": "en",
        "voices": {"narrator": {"voice": "en-US-AndrewMultilingualNeural"}},
        "music": music or [], "scenes": scenes}))
    return str(tmp_path)


def errors(problems):
    return [p for p in problems if p["level"] == "error"]


def test_a_clean_project_passes(tmp_path):
    fw = load()
    assert errors(fw.lint_project(make(tmp_path))) == []


def test_set_timeout_is_refused(tmp_path):
    fw = load()
    found = errors(fw.lint_project(make(tmp_path, "setTimeout(() => draw(), 1000)")))
    assert any("setTimeout" in p["what"] for p in found)


def test_request_animation_frame_is_refused(tmp_path):
    fw = load()
    found = errors(fw.lint_project(make(tmp_path, "const loop = () => requestAnimationFrame(loop)")))
    assert any("requestAnimationFrame" in p["what"] for p in found)


def test_missing_music_file_is_refused(tmp_path):
    fw = load()
    found = errors(fw.lint_project(make(tmp_path, music=[{"file": "assets/music/one.mp3", "start_scene": 1, "end_scene": 1}])))
    assert any(p["where"].startswith("music") and "missing" in p["what"] for p in found)


def test_music_that_exists_is_fine_and_a_long_range_only_warns(tmp_path):
    fw = load()
    folder = make(tmp_path, music=[{"file": "assets/one.mp3", "start_scene": 1, "end_scene": 9}])
    (tmp_path / "assets" / "one.mp3").write_bytes(b"x")
    problems = fw.lint_project(folder)
    assert errors(problems) == []
    assert any(p["level"] == "warn" and "ends at scene 9" in p["what"] for p in problems)


def test_missing_sound_effect_file_is_refused_but_builtin_ones_pass(tmp_path):
    fw = load()
    found = errors(fw.lint_project(make(tmp_path, sfx=[{"file": "fw:whoosh", "at": 1}, {"file": "assets/boom.mp3", "at": 2}])))
    assert [p["where"] for p in found] == ["scene 1 sfx (assets/boom.mp3)"]


def test_css_animation_only_warns(tmp_path):
    fw = load()
    folder = make(tmp_path, "document.body.style.cssText = 'animation: spin 2s infinite'")
    problems = fw.lint_project(folder)
    assert errors(problems) == []
    assert any(p["level"] == "warn" and "CSS animation" in p["what"] for p in problems)


@pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="needs the render tools")
def test_camera_keeps_content_of_a_plain_depth_layer_on_screen(tmp_path):
    """A scene written as <div data-depth=1> with no size used to drift off screen under a camera move."""
    pytest.importorskip("playwright")
    import subprocess
    import sys
    (tmp_path / "scenes").mkdir()
    (tmp_path / "assets").mkdir()
    (tmp_path / "scenes" / "01.html").write_text("""<!doctype html><html><head><meta charset="utf-8"><style>#stage{position:absolute;inset:0;overflow:hidden;background:#101820}.layer-content{pointer-events:auto}</style></head><body>
<div id="stage"><div class="layer-content" data-depth="1" id="layer"></div></div>
<script>
FW.character("#layer", { kind: "man", skin: "#ffffff", x: 960, y: 800, height: 360 })
FW.camera("#stage", [{ t: 0, zoom: 1 }, { t: 3, zoom: 1.25, y: -80 }])
</script></body></html>""")
    (tmp_path / "project.json").write_text(json.dumps({
        "title": "t", "size": "16:9", "fps": 30, "language": "en", "voices": {}, "music": [],
        "scenes": [{"file": "scenes/01.html", "duration": 3, "lines": [], "static": False}]}))
    out = tmp_path / "frame.png"
    run = subprocess.run([sys.executable, str(MOTION / "fwmotion.py"), "still", str(tmp_path), "--scene", "1", "--at", "1", "-o", str(out)],
                         capture_output=True, text=True, timeout=120)
    if "chromium" in (run.stdout + run.stderr).lower() and not out.exists():
        pytest.skip("no browser here")
    assert out.exists(), run.stdout + run.stderr
    from PIL import Image
    image = Image.open(out).convert("RGB")
    white = sum(1 for x in range(0, image.width, 3) for y in range(0, image.height, 3) if min(image.getpixel((x, y))) > 240)
    assert white > 300
