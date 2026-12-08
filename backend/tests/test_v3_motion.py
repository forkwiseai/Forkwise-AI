"""Motion engine v2: a film project (directed scenes and scenes written in film.js), props that stay upright,
a camera that follows characters, and original music composed per mood."""
import json
import subprocess
import sys
import wave
from pathlib import Path

import pytest

MOTION = Path(__file__).resolve().parents[1] / "sandbox" / "motion"
sys.path.insert(0, str(MOTION))


def engine(*args, timeout=300):
    return subprocess.run([sys.executable, str(MOTION / "fwmotion.py"), *args], capture_output=True, text=True, timeout=timeout)


def test_composer_writes_music_of_the_right_length(tmp_path):
    import composer
    target = composer.make("tense", 6.5, tmp_path / "tense.wav", seed=3)
    with wave.open(str(target)) as handle:
        seconds = handle.getnframes() / handle.getframerate()
        frames = handle.readframes(handle.getnframes())
    assert abs(seconds - 6.5) < 0.05
    assert max(frames) > 0 and len(set(frames[:2000])) > 10
    assert composer.ALIASES["chill"] == "lofi"


def test_film_project_lints_clean_and_flags_unknown_actions(tmp_path):
    folder = tmp_path / "film"
    done = engine("init", str(folder), "--language", "en")
    assert done.returncode == 0, done.stdout + done.stderr
    assert (folder / "film.js").exists() and (folder / "cast" / "hero.js").exists()
    lint = engine("lint", str(folder))
    assert lint.returncode == 0, lint.stdout
    data = json.loads((folder / "project.json").read_text())
    data["scenes"][1]["cast"][0]["action"] = "moonwalk"
    data["scenes"][1]["set"] = "atlantis"
    (folder / "project.json").write_text(json.dumps(data))
    lint = engine("lint", str(folder))
    assert "moonwalk" in lint.stdout and "atlantis" in lint.stdout


def test_film_renders_directed_and_written_scenes(tmp_path):
    pytest.importorskip("playwright")
    folder = tmp_path / "film"
    engine("init", str(folder), "--language", "en")
    voice = engine("voice", str(folder))
    assert voice.returncode == 0, voice.stdout + voice.stderr
    shot = engine("still", str(folder), "--scene", "2", "--at", "2", "-o", str(tmp_path / "s2.png"))
    text = shot.stdout + shot.stderr
    if "chromium" in text.lower() and "executable" in text.lower():
        pytest.skip("no browser here")
    assert shot.returncode == 0 and (tmp_path / "s2.png").exists(), text
    inspect = engine("inspect", str(folder))
    assert "ERROR" not in inspect.stdout, inspect.stdout
    page = (folder / "build" / "film" / "01-opening.html").read_text()
    assert '<script src="/cast/hero.js"></script>' in page and '<script src="/film.js"></script>' in page


def test_no_engine_file_overwrites_another_files_helper():
    """worlds.js once replaced FW.set (the core property setter) with a set builder, and FW.keys broke everywhere."""
    import re
    owners = {}
    clashes = []
    for name in ("clock.js", "fw.js", "character.js", "scenery.js", "fx.js", "props.js", "worlds.js", "studio.js"):
        for helper in set(re.findall(r"\bFW\.([A-Za-z_]\w*)\s*=(?!=)", (MOTION / name).read_text())):
            if helper in owners and owners[helper] != name:
                clashes.append(helper + " in " + owners[helper] + " and " + name)
            owners.setdefault(helper, name)
    assert clashes == []
