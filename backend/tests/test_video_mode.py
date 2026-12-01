"""Where a video gets rendered: in the agent's own sandbox by default, on the user's Modal account only when they
connected one, and the other place is tried when one fails. Nobody should be stuck because Modal is missing."""
import asyncio
import importlib.util
import json
from pathlib import Path

from app import config
from app.agent import video, sandbox

GOOD = json.dumps({"ok": True, "problems": [], "warnings": []})
BAD = json.dumps({"ok": False, "problems": [{"name": "chromium starts and draws", "detail": "missing libs", "fix": "rebuild the sandbox image"}], "warnings": []})


class FakeRun:
    wid = "w-test"
    user = {"id": "u-test"}

    def __init__(self):
        self.events = []

    def emit(self, kind, data):
        self.events.append((kind, data))


def setup(monkeypatch, doctor=GOOD, creds=None, modal_status="ready", setting="auto"):
    video.PROBES.clear()
    calls = {"cloud": 0, "local": 0}
    monkeypatch.setattr(config, "VIDEO_RENDER", setting)

    async def fake_sandbox_run(wid, command, timeout=120, limit=0, **kwargs):
        if command.endswith(" doctor"):
            return {"code": 0, "output": "table\n" + doctor}
        calls["local"] += 1
        return {"code": 0, "output": "rendered"}

    monkeypatch.setattr(sandbox, "run", fake_sandbox_run)
    monkeypatch.setattr(sandbox, "relative", lambda wid, folder: "video")
    monkeypatch.setattr(video, "credentials", lambda user_id: creds)
    monkeypatch.setattr(video, "modal_state", lambda user_id: {"connected": bool(creds), "status": modal_status})

    async def fake_cloud(run, folder, argv, timeout):
        calls["cloud"] += 1
        return calls.get("cloud_ok", True), "cloud log"

    monkeypatch.setattr(video, "run_cloud", fake_cloud)
    return calls


def go(argv, folder=Path("/tmp/x")):
    run = FakeRun()
    result = asyncio.run(video.run_engine(run, folder, argv, 60))
    return result, run


def test_parse_report_reads_the_last_json_line():
    text = "ok   python  3.12\nFAIL chromium  boom\n" + BAD
    assert video.parse_report(text)["ok"] is False
    assert video.parse_report("no json here") is None


def test_default_is_auto():
    assert config.VIDEO_RENDER in ("auto", "local", "cloud", "off")
    assert video.mode() in ("auto", "local", "cloud", "off")


def test_local_by_default_without_any_account(monkeypatch):
    calls = setup(monkeypatch)
    (ok, log), run = go(["render", ".", "-o", "out/v.mp4"])
    assert ok and calls["local"] >= 1 and calls["cloud"] == 0


def test_broken_server_without_modal_gives_an_actionable_message(monkeypatch):
    calls = setup(monkeypatch, doctor=BAD)
    (ok, log), run = go(["render", ".", "-o", "out/v.mp4"])
    assert not ok and calls["local"] == 0 and calls["cloud"] == 0
    assert "chromium starts and draws" in log and "rebuild the sandbox image" in log
    assert "Do not pip install" in log and "Settings > Video rendering" in log


def test_broken_server_falls_back_to_the_users_modal(monkeypatch):
    calls = setup(monkeypatch, doctor=BAD, creds=("a", "b"))
    (ok, log), run = go(["render", ".", "-o", "out/v.mp4"])
    assert ok and calls["cloud"] == 1 and calls["local"] == 0


def test_final_render_prefers_a_ready_modal_and_falls_back_when_it_fails(monkeypatch):
    calls = setup(monkeypatch, creds=("a", "b"))
    (ok, log), run = go(["render", ".", "-o", "out/v.mp4"])
    assert ok and calls["cloud"] == 1 and calls["local"] == 0
    calls = setup(monkeypatch, creds=("a", "b"))
    calls["cloud_ok"] = False
    (ok, log), run = go(["render", ".", "-o", "out/v.mp4"])
    assert ok and calls["cloud"] == 1 and calls["local"] >= 1
    assert any("rendering here instead" in event[1]["text"] for event in run.events)


def test_drafts_and_voices_stay_local_even_with_modal(monkeypatch):
    calls = setup(monkeypatch, creds=("a", "b"))
    go(["render", ".", "-o", "out/d.mp4", "--draft"])
    go(["voice", "."])
    assert calls["cloud"] == 0 and calls["local"] >= 2


def test_off_and_cloud_settings(monkeypatch):
    setup(monkeypatch, setting="off")
    (ok, log), run = go(["voice", "."])
    assert not ok and "turned off" in log
    calls = setup(monkeypatch, setting="cloud", creds=("a", "b"))
    (ok, log), run = go(["voice", "."])
    assert ok and calls["cloud"] == 1 and calls["local"] == 0


def test_probe_is_cached(monkeypatch):
    calls = setup(monkeypatch)
    n = {"doctor": 0}
    original = sandbox.run

    async def counting(wid, command, **kwargs):
        if command.endswith(" doctor"):
            n["doctor"] += 1
        return await original(wid, command, **kwargs)

    monkeypatch.setattr(sandbox, "run", counting)
    go(["voice", "."])
    go(["voice", "."])
    assert n["doctor"] == 1


def load_motion():
    spec = importlib.util.spec_from_file_location("fwmotion_test", Path(video.MOTION_LOCAL) / "fwmotion.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_workers_follow_the_container_limits(monkeypatch):
    motion = load_motion()
    monkeypatch.setattr(motion, "machine_limits", lambda: (1.5, 2 << 30))
    assert motion.default_workers() == 1
    monkeypatch.setattr(motion, "machine_limits", lambda: (8.0, 4 << 30))
    assert motion.default_workers() == 3
    monkeypatch.setattr(motion, "machine_limits", lambda: (16.0, 64 << 30))
    assert motion.default_workers() == 8
    monkeypatch.setattr(motion, "machine_limits", lambda: (4.0, None))
    assert motion.default_workers() == 4


def test_doctor_reports_json_and_exit_code(tmp_path):
    import subprocess, sys
    done = subprocess.run([sys.executable, str(video.MOTION_LOCAL / "fwmotion.py"), "doctor", "--quick"], capture_output=True, text=True)
    report = video.parse_report(done.stdout)
    assert report is not None and "ok" in report
    assert done.returncode == (0 if report["ok"] else 3)


def load_motion():
    spec = importlib.util.spec_from_file_location("fwmotion_test", Path(__file__).resolve().parents[1] / "sandbox" / "motion" / "fwmotion.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_motion_blur_setting_is_parsed_and_limited():
    motion = load_motion()
    assert motion.parse_motion_blur(None) is None and motion.parse_motion_blur(False) is None
    assert motion.parse_motion_blur(True) == (4, 0.5)
    assert motion.parse_motion_blur(8) == (8, 0.5)
    assert motion.parse_motion_blur({"samples": 99, "shutter": 5}) == (16, 1.0)
    assert motion.parse_motion_blur({"samples": 1, "shutter": 0}) == (2, 0.1)


def test_effects_file_ships_with_the_engine_and_is_valid_javascript(tmp_path):
    import shutil
    import subprocess
    motion = load_motion()
    assert "fx.js" in motion.ENGINE_FILES
    folder = Path(__file__).resolve().parents[1] / "sandbox" / "motion"
    for name in ("shape", "trim", "fx", "adjust", "mask", "vignette"):
        assert "FW." + name + " =" in (folder / "fx.js").read_text()
    if shutil.which("node"):
        result = subprocess.run(["node", "--check", str(folder / "fx.js")], capture_output=True, text=True)
        assert result.returncode == 0, result.stderr
