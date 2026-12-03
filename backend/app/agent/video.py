"""The agent's video tool. Projects live in the user's workspace. Rendering happens in the agent's own sandbox
(Chromium, ffmpeg and the voices are preinstalled there), so it works for everyone with no account and no card.
A user who connected their own Modal account can also render on it: scenes render on many machines at once."""

import asyncio
import importlib.util
import io
import json
import tarfile
import time
import uuid
from pathlib import Path

from app import config, db, vault
from app.agent import sandbox

MOTION_LOCAL = config.ROOT / "sandbox" / "motion"
TOOL_IN_BOX = "/opt/forkwise/motion/fwmotion.py"
SKIP = ("build/scenes", "build/draft", "build/assemble", "out", "node_modules", ".git")
_engine = None


def engine():
    """fwmotion.py loaded as a module (only light parts are used here: init and project checks)."""
    global _engine
    if _engine is None:
        spec = importlib.util.spec_from_file_location("fwmotion", MOTION_LOCAL / "fwmotion.py")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        _engine = module
    return _engine


CLOUD_APP = config.ROOT / "cloud" / "modal_video.py"
DEPLOYING = {}


def mode():
    """The server setting: auto (default), local, cloud or off."""
    value = (config.VIDEO_RENDER or "auto").strip().lower()
    return value if value in ("auto", "local", "cloud", "off") else "auto"


PROBES = {}
OK_FOR = 900
BAD_FOR = 45


def tool_path():
    return TOOL_IN_BOX if sandbox.is_docker() else str(MOTION_LOCAL / "fwmotion.py")


def parse_report(text):
    """The doctor prints a table and, on its last line, one JSON object."""
    for line in reversed((text or "").strip().splitlines()):
        line = line.strip()
        if line.startswith("{") and line.endswith("}"):
            try:
                return json.loads(line)
            except ValueError:
                return None
    return None


async def probe_local(run, force=False):
    """Can this sandbox render video? Asks `fwmotion.py doctor` (starts a real browser) and remembers the answer
    for a while so every render does not pay for it. Returns {ok, problems, report}."""
    key = run.wid
    found = PROBES.get(key)
    if found and not force and time.time() - found["at"] < (OK_FOR if found["ok"] else BAD_FOR):
        return found
    output = await sandbox.run(run.wid, "python3 " + shell_quote(tool_path()) + " doctor", timeout=150, limit=6000)
    parsed = parse_report(output.get("output"))
    if parsed is None:
        parsed = {"ok": False, "problems": [{"name": "doctor", "detail": (output.get("output") or "no answer")[-300:], "fix": "The video tools are missing from the sandbox. Rebuild the sandbox image (docker build -t forkwise-sandbox backend/sandbox)."}]}
    parsed["report"] = output.get("output") or ""
    parsed["at"] = time.time()
    PROBES[key] = parsed
    return parsed


def cannot_render(report, cloud_hint=True):
    """A message the agent can act on: what is broken, what fixes it, and what NOT to try."""
    lines = ["This server cannot render video right now."]
    for item in report.get("problems") or []:
        lines.append("- %s: %s. Fix: %s" % (item.get("name"), item.get("detail") or "failed", item.get("fix") or "see the server logs"))
    lines.append("Do not pip install, upgrade or reinstall playwright, chromium or ffmpeg yourself: the sandbox has no root and changing them breaks the browser that is already there.")
    lines.append("Tell the user plainly what is broken. The server owner fixes it with: sudo forkwise-update (it installs the render tools), or by rebuilding the sandbox image.")
    if cloud_hint:
        lines.append("Meanwhile the user can connect their own Modal account in Settings > Video rendering to render in the cloud. The project you wrote is saved and nothing is lost.")
    return "\n".join(lines)


def engine_version():
    """Changes whenever the renderer code changes, so each user's cloud copy is updated automatically."""
    import hashlib
    digest = hashlib.sha1()
    files = sorted(p for p in MOTION_LOCAL.rglob("*") if p.is_file() and "__pycache__" not in p.parts) + [CLOUD_APP]
    for path in files:
        digest.update(str(path.relative_to(config.ROOT)).encode())
        digest.update(str(path.stat().st_size).encode())
        if path.suffix in (".py", ".js"):
            digest.update(path.read_bytes())
    return digest.hexdigest()[:16]


def modal_row(user_id):
    return db.one_row("SELECT * FROM connections WHERE user_id = ? AND provider = 'modal' ORDER BY created_at DESC", (user_id,))


def modal_state(user_id):
    row = modal_row(user_id)
    if row is None:
        return {"connected": False}
    meta = db.load_json(row["meta"], {})
    status = meta.get("status") or "new"
    if user_id in DEPLOYING:
        status = "deploying"
    elif status == "ready" and meta.get("version") != engine_version():
        status = "outdated"
    return {"connected": True, "account": row["account"], "status": status, "error": meta.get("error", ""),
            "deployed_at": meta.get("deployed_at", 0), "log": meta.get("log", "")[-3000:]}


def credentials(user_id):
    row = modal_row(user_id)
    if row is None:
        return None
    token_id = vault.unseal(row["token_enc"])
    token_secret = vault.unseal(row["refresh_enc"])
    if not token_id or not token_secret:
        return None
    return token_id, token_secret


def save_meta(user_id, changes):
    row = modal_row(user_id)
    if row is None:
        return
    meta = db.load_json(row["meta"], {})
    meta.update(changes)
    db.update("connections", "id", row["id"], {"meta": json.dumps(meta), "last_used": time.time()})


def check_credentials(token_id, token_secret):
    """Blocking. Returns the workspace name, or raises with a readable reason."""
    import modal
    client = modal.Client.from_credentials(token_id, token_secret)
    modal.Volume.from_name("forkwise-video", create_if_missing=True, client=client).hydrate()
    try:
        from modal.config import config as modal_config
        return str(modal_config.get("workspace") or "")
    except Exception:
        return ""


async def deploy(user_id):
    """Installs (or updates) the Forkwise video app in the user's own Modal account. Returns (ok, log)."""
    if user_id in DEPLOYING:
        return await DEPLOYING[user_id]
    loop = asyncio.get_running_loop()
    future = loop.create_future()
    DEPLOYING[user_id] = future
    try:
        creds = credentials(user_id)
        if not creds:
            result = (False, "Connect your Modal account first (Settings > Video rendering).")
        else:
            import os
            import sys
            env = dict(os.environ)
            env["MODAL_TOKEN_ID"], env["MODAL_TOKEN_SECRET"] = creds
            env.pop("MODAL_PROFILE", None)
            version = engine_version()
            save_meta(user_id, {"status": "deploying", "error": ""})
            process = await asyncio.create_subprocess_exec(sys.executable, "-m", "modal", "deploy", str(CLOUD_APP), cwd=str(config.ROOT),
                                                           env=env, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT)
            try:
                out, _ = await asyncio.wait_for(process.communicate(), 1800)
            except asyncio.TimeoutError:
                process.kill()
                out = b"Timed out after 30 minutes."
            log = out.decode("utf-8", "replace")[-6000:]
            ok = process.returncode == 0
            if ok:
                save_meta(user_id, {"status": "ready", "version": version, "deployed_at": time.time(), "log": log, "error": ""})
            else:
                save_meta(user_id, {"status": "error", "log": log, "error": log.strip().splitlines()[-1][:300] if log.strip() else "Deploy failed."})
            result = (ok, log)
    except Exception as problem:
        save_meta(user_id, {"status": "error", "error": str(problem)[:300]})
        result = (False, str(problem))
    DEPLOYING.pop(user_id, None)
    future.set_result(result)
    return result


NOT_CONNECTED = ("This server is set to render only on the user's own Modal account, and none is connected yet. Tell the user to open "
                 "Settings > Video rendering, create a token at modal.com/settings/tokens and paste it there. "
                 "Forkwise then installs the renderer in their account by itself. You can still write the whole project now.")


BIG = 20 * 1024 * 1024


def file_hash(path):
    import hashlib
    digest = hashlib.sha1()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 22), b""):
            digest.update(chunk)
    return digest.hexdigest()


def pack(folder, store=None):
    """Project as a tar.gz. Files over 20 MB (footage, music) go to the cloud store once, by content,
    and are listed in .fwmedia.json instead of being uploaded with every job."""
    buffer = io.BytesIO()
    media = {}
    known = None
    with tarfile.open(fileobj=buffer, mode="w:gz") as archive:
        for path in sorted(folder.rglob("*")):
            rel = path.relative_to(folder).as_posix()
            if any(rel == s or rel.startswith(s + "/") for s in SKIP) or not path.is_file():
                continue
            size = path.stat().st_size
            if size >= BIG and store is not None:
                if known is None:
                    try:
                        known = {entry.path.rsplit("/", 1)[-1] for entry in store.listdir("/media")}
                    except Exception:
                        known = set()
                name = file_hash(path) + path.suffix.lower()
                if name not in known:
                    with store.batch_upload(force=True) as upload:
                        upload.put_file(str(path), "/media/" + name)
                    known.add(name)
                media[rel] = "media/" + name
            elif size < 400 * 1024 * 1024:
                archive.add(path, arcname=rel)
        if media:
            data = json.dumps(media).encode()
            info = tarfile.TarInfo(".fwmedia.json")
            info.size = len(data)
            archive.addfile(info, io.BytesIO(data))
    return buffer.getvalue()


def cloud_run(folder, argv, timeout, creds):
    """Blocking: upload the project, run the job on the user's Modal account, download the results into folder."""
    import modal
    client = modal.Client.from_credentials(*creds)
    store = modal.Volume.from_name("forkwise-video", create_if_missing=True, client=client)
    job_id = time.strftime("%Y%m%d-%H%M%S-") + uuid.uuid4().hex[:8]
    data = pack(folder, store)
    with store.batch_upload(force=True) as upload:
        upload.put_file(io.BytesIO(data), "/in/" + job_id + ".tar.gz")
    function = modal.Function.from_name(config.MODAL_VIDEO_APP, "job", client=client)
    call = function.spawn(job_id, argv)
    result = call.get(timeout=timeout)
    for rel in result.get("files") or []:
        target = (folder / rel).resolve()
        if folder.resolve() not in target.parents:
            continue
        target.parent.mkdir(parents=True, exist_ok=True)
        with open(target, "wb") as handle:
            store.read_file_into_fileobj("/out/" + job_id + "/" + rel, handle)
    try:
        store.remove_file("/out/" + job_id, recursive=True)
    except Exception:
        pass
    return result


async def run_cloud(run, folder, argv, timeout):
    user_id = run.user["id"]
    creds = credentials(user_id)
    if not creds:
        return False, NOT_CONNECTED
    state = modal_state(user_id)
    if state.get("status") != "ready":
        run.emit("notice", {"text": "Installing the video renderer in your Modal account (first time takes a few minutes)."})
        ok, log = await deploy(user_id)
        if not ok:
            return False, "Installing the renderer in the user's Modal account failed. The token may be wrong (Settings > Video rendering).\n" + log[-2000:]
    try:
        result = await asyncio.wait_for(asyncio.to_thread(cloud_run, folder, argv, timeout, creds), timeout + 120)
    except asyncio.TimeoutError:
        return False, "The cloud render took longer than " + str(timeout // 60) + " minutes and was stopped. Render fewer scenes at a time (scenes argument), or use a draft first."
    except Exception as problem:
        text = str(problem)
        if "not found" in text.lower():
            save_meta(user_id, {"status": "outdated"})
            text = "The renderer was missing in the Modal account; it will be installed again on the next try. (" + text[:300] + ")"
        return False, "Cloud rendering failed: " + text[:1500]
    return bool(result.get("ok")), result.get("log") or ""


async def run_local(run, folder, argv, timeout):
    """Inside the agent's own sandbox."""
    tool = tool_path()
    rel = sandbox.relative(run.wid, folder)
    quoted = " ".join(shell_quote(a) for a in argv)
    output = await sandbox.run(run.wid, "cd " + shell_quote(rel) + " && python3 " + tool + " " + quoted, timeout=timeout, limit=14000)
    ok = output.get("code", 0) == 0 and "ERROR:" not in output["output"]
    if ok and argv[0] == "render":
        out_rel = argv[argv.index("-o") + 1]
        sheet = str(Path(out_rel).with_suffix("")) + "-sheet.png"
        check = await sandbox.run(run.wid, "cd " + shell_quote(rel) + " && python3 " + tool + " check " + shell_quote(out_rel) + " -o " + shell_quote(sheet) + " -n 12", timeout=300, limit=4000)
        output["output"] = output["output"] + "\n" + check["output"]
    return ok, output["output"]


async def run_engine(run, folder, argv, timeout):
    """Runs one fwmotion command for the project in folder. Returns (ok, log).

    auto (default): render here in the sandbox. A user who connected Modal gets the cloud for big final renders
    (many machines at once), and if either place fails the other is tried, so one broken setup never blocks the video."""
    setting = mode()
    if setting == "off":
        return False, "Video rendering is turned off on this server."
    if setting == "cloud":
        return await run_cloud(run, folder, argv, timeout)
    final = argv[0] == "render" and "--draft" not in argv
    want_cloud = setting == "auto" and final and credentials(run.user["id"]) is not None and modal_state(run.user["id"]).get("status") == "ready"
    if want_cloud:
        run.emit("notice", {"text": "Rendering on your Modal account."})
        ok, log = await run_cloud(run, folder, argv, timeout)
        if ok:
            return ok, log
        run.emit("notice", {"text": "The cloud render failed, rendering here instead."})
        report = await probe_local(run)
        if not report.get("ok"):
            return False, log + "\n\n" + cannot_render(report, cloud_hint=False)
        return await run_local(run, folder, argv, timeout)
    if setting == "auto":
        report = await probe_local(run)
        if not report.get("ok"):
            if credentials(run.user["id"]) is not None:
                run.emit("notice", {"text": "This server cannot render video itself, using your Modal account."})
                return await run_cloud(run, folder, argv, timeout)
            return False, cannot_render(report)
    return await run_local(run, folder, argv, timeout)


async def run_draw(run, folder, argv, timeout):
    """Forkwise Draw (pycairo) needs no browser: it always runs inside the agent's own sandbox."""
    if mode() == "off":
        return False, "Video rendering is turned off on this server."
    rel = sandbox.relative(run.wid, folder)
    quoted = " ".join(shell_quote(a) for a in argv)
    output = await sandbox.run(run.wid, "cd " + shell_quote(rel) + " && python3 " + shell_quote(tool_path()) + " draw " + quoted, timeout=timeout, limit=14000)
    return output.get("code", 0) == 0, output["output"]


def shell_quote(text):
    import shlex
    return shlex.quote(str(text))


def summary_of(folder):
    try:
        data = json.loads((folder / "project.json").read_text(encoding="utf-8"))
    except Exception as problem:
        return "project.json problem: " + str(problem)
    scenes = data.get("scenes") or []
    lines = sum(len(s.get("lines") or []) for s in scenes if isinstance(s, dict))
    return "%d scenes, %d voice lines, size %s, language %s" % (len(scenes), lines, data.get("size", "16:9"), data.get("language", "en"))
