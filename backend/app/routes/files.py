import io
import os
import re
import zipfile
from urllib.parse import unquote
from fastapi import Request, HTTPException, UploadFile, File
from fastapi.responses import FileResponse, StreamingResponse
from pydantic import BaseModel
from app import db, config
from app.routes.auth import current_user
from app.agent import sandbox, checkpoints, tools


class FileBody(BaseModel):
    path: str
    content: str


def own_workspace(user, wid):
    chat = db.one_row("SELECT id FROM chats WHERE workspace_id = ? AND user_id = ?", (wid, user["id"]))
    project = db.one_row("SELECT id FROM projects WHERE workspace_id = ? AND user_id = ?", (wid, user["id"]))
    if chat is None and project is None:
        raise HTTPException(status_code=404, detail="Workspace not found.")


def safe(wid, path):
    try:
        return sandbox.resolve(wid, path)
    except ValueError as problem:
        raise HTTPException(status_code=400, detail=str(problem))


def tree(wid: str, request: Request):
    own_workspace(current_user(request), wid)
    return {"items": sandbox.tree(wid), "root": sandbox.root_label(wid)}


def read(wid: str, request: Request, path: str):
    own_workspace(current_user(request), wid)
    target = safe(wid, path)
    if not target.exists() or target.is_dir():
        raise HTTPException(status_code=404, detail="File not found.")
    size = target.stat().st_size
    kind = tools.guess_kind(path)
    if kind != "file" and kind != "html":
        return {"path": path, "size": size, "binary": True, "kind": kind, "content": ""}
    if size > 3 * 1024 * 1024:
        return {"path": path, "size": size, "binary": True, "kind": "large", "content": ""}
    raw = target.read_bytes()
    if b"\x00" in raw[:4000]:
        return {"path": path, "size": size, "binary": True, "kind": "binary", "content": ""}
    return {"path": path, "size": size, "binary": False, "kind": kind, "content": raw.decode("utf-8", "replace")}


def write(wid: str, body: FileBody, request: Request):
    own_workspace(current_user(request), wid)
    target = safe(wid, body.path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(body.content, encoding="utf-8")
    return {"ok": True}


def remove(wid: str, request: Request, path: str):
    own_workspace(current_user(request), wid)
    target = safe(wid, path)
    if target == sandbox.host_root(wid).resolve():
        raise HTTPException(status_code=400, detail="You cannot delete the project folder.")
    if target.is_dir():
        import shutil
        shutil.rmtree(target, ignore_errors=True)
    elif target.exists():
        target.unlink()
    return {"ok": True}


def given_name(name):
    # The phone app's fetch (Expo) sends file names URL-encoded ("my%20photo.jpg", Persian as %D8%...).
    name = name or "file"
    if re.search(r"%[0-9A-Fa-f]{2}", name):
        try:
            name = unquote(name, errors="strict")
        except UnicodeDecodeError:
            pass
    return name


def clean_name(name):
    name = os.path.basename(name or "file")
    name = re.sub(r"[^\w.\- ]", "_", name).strip() or "file"
    return name[:120]


async def upload(wid: str, request: Request, files: list[UploadFile] = File(...)):
    own_workspace(current_user(request), wid)
    folder = sandbox.host_root(wid) / "uploads"
    folder.mkdir(parents=True, exist_ok=True)
    saved = []
    limit = config.MAX_UPLOAD_MB * 1024 * 1024
    for item in files:
        shown = given_name(item.filename)
        name = clean_name(shown)
        target = folder / name
        stem = target.stem
        number = 2
        while target.exists():
            target = folder / (stem + "_" + str(number) + target.suffix)
            number = number + 1
        size = 0
        with open(target, "wb") as out:
            while True:
                chunk = await item.read(1024 * 1024)
                if not chunk:
                    break
                size = size + len(chunk)
                if size > limit:
                    out.close()
                    target.unlink()
                    raise HTTPException(status_code=413, detail=name + " is bigger than " + str(config.MAX_UPLOAD_MB) + " MB.")
                out.write(chunk)
        rel = "uploads/" + target.name
        saved.append({"path": rel, "name": shown, "size": size, "kind": tools.guess_kind(rel)})
    return {"files": saved}


def raw(wid: str, request: Request, path: str, download: int = 0):
    own_workspace(current_user(request), wid)
    target = safe(wid, path)
    if not target.exists() or target.is_dir():
        raise HTTPException(status_code=404, detail="File not found.")
    if download:
        return FileResponse(str(target), filename=target.name)
    response = FileResponse(str(target))
    response.headers["Content-Security-Policy"] = "sandbox"
    return response


def zip_all(wid: str, request: Request):
    own_workspace(current_user(request), wid)
    root = sandbox.host_root(wid).resolve()
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        for path in tools.walk_files(root):
            rel = str(path.relative_to(root))
            if rel.startswith(".forkwise/"):
                continue
            try:
                archive.write(str(path), rel)
            except OSError:
                continue
    buffer.seek(0)
    headers = {"Content-Disposition": "attachment; filename=forkwise-" + wid + ".zip"}
    return StreamingResponse(buffer, media_type="application/zip", headers=headers)


async def changes(wid: str, request: Request, since: str):
    own_workspace(current_user(request), wid)
    if not re.match(r"^[0-9a-f]{7,40}$", since or ""):
        raise HTTPException(status_code=400, detail="Bad checkpoint.")
    files = await checkpoints.changed_files(wid, since)
    return {"files": files}


async def file_diff(wid: str, request: Request, since: str, path: str):
    own_workspace(current_user(request), wid)
    if not re.match(r"^[0-9a-f]{7,40}$", since or ""):
        raise HTTPException(status_code=400, detail="Bad checkpoint.")
    before = await checkpoints.file_at(wid, since, path)
    target = safe(wid, path)
    after = None
    if target.exists() and target.is_file():
        after = target.read_text(encoding="utf-8", errors="replace")
    return {"path": path, "before": before or "", "after": after or "", "created": before is None, "deleted": after is None}


class RevertBody(BaseModel):
    since: str
    path: str


async def revert_file(wid: str, body: RevertBody, request: Request):
    own_workspace(current_user(request), wid)
    if not re.match(r"^[0-9a-f]{7,40}$", body.since or ""):
        raise HTTPException(status_code=400, detail="Bad checkpoint.")
    target = safe(wid, body.path)
    if target == sandbox.host_root(wid).resolve() or target.is_dir():
        raise HTTPException(status_code=400, detail="Pick a single file.")
    restored = await checkpoints.restore_file(wid, body.since, body.path)
    if not restored:
        if target.exists():
            target.unlink()
        return {"ok": True, "deleted": True}
    return {"ok": True, "deleted": False}


async def jobs(wid: str, request: Request):
    own_workspace(current_user(request), wid)
    result = []
    for job in sandbox.read_jobs(wid):
        alive = False
        try:
            alive = await sandbox.job_alive(wid, job)
        except Exception:
            alive = False
        job["alive"] = alive
        result.append(job)
    return {"jobs": result}


async def kill(wid: str, job_id: str, request: Request):
    own_workspace(current_user(request), wid)
    await sandbox.kill_job(wid, job_id)
    return {"ok": True}


async def job_log(wid: str, job_id: str, request: Request):
    own_workspace(current_user(request), wid)
    status = await sandbox.job_output(wid, job_id, tail=20000)
    return status


DB_TYPES = (".db", ".sqlite", ".sqlite3")
DB_SKIP = {"node_modules", ".git", ".venv", "venv", "__pycache__", "dist", "build", ".forkwise", ".next"}


def find_databases(root, limit=20):
    found = []
    for folder, dirs, files in os.walk(root):
        dirs[:] = [d for d in dirs if d not in DB_SKIP]
        for name in files:
            if name.lower().endswith(DB_TYPES):
                path = os.path.join(folder, name)
                with open(path, "rb") as handle:
                    if handle.read(16) != b"SQLite format 3\x00":
                        continue
                found.append(os.path.relpath(path, root).replace(os.sep, "/"))
                if len(found) >= limit:
                    return found
    return found


def open_readonly(target):
    import sqlite3
    connection = sqlite3.connect("file:" + str(target) + "?mode=ro", uri=True, timeout=3)
    connection.row_factory = sqlite3.Row
    return connection


def databases(wid: str, request: Request):
    """The SQLite databases in the project, with their tables, columns and row counts (read only)."""
    own_workspace(current_user(request), wid)
    root = sandbox.host_root(wid)
    out = []
    for rel in find_databases(root):
        entry = {"file": rel, "tables": []}
        try:
            connection = open_readonly(root / rel)
            for row in connection.execute("SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%' ORDER BY name").fetchall():
                name = row["name"]
                columns = [{"name": c["name"], "type": c["type"] or "", "pk": bool(c["pk"]), "notnull": bool(c["notnull"])}
                           for c in connection.execute('PRAGMA table_info("' + name.replace('"', '""') + '")').fetchall()]
                links = [{"from": f["from"], "table": f["table"], "to": f["to"]} for f in connection.execute('PRAGMA foreign_key_list("' + name.replace('"', '""') + '")').fetchall()]
                count = connection.execute('SELECT COUNT(*) FROM "' + name.replace('"', '""') + '"').fetchone()[0]
                entry["tables"].append({"name": name, "columns": columns, "links": links, "rows": count})
            connection.close()
        except Exception as problem:
            entry["error"] = str(problem)[:200]
        out.append(entry)
    return {"databases": out}


def database_rows(wid: str, request: Request, file: str, table: str, offset: int = 0, limit: int = 50, search: str = ""):
    own_workspace(current_user(request), wid)
    target = safe(wid, file)
    if not target.is_file() or not str(target).lower().endswith(DB_TYPES):
        raise HTTPException(status_code=404, detail="Database not found.")
    limit = max(1, min(int(limit), 200))
    offset = max(0, int(offset))
    try:
        connection = open_readonly(target)
        names = [row["name"] for row in connection.execute("SELECT name FROM sqlite_master WHERE type = 'table'").fetchall()]
        if table not in names:
            raise HTTPException(status_code=404, detail="Table not found.")
        quoted = '"' + table.replace('"', '""') + '"'
        columns = [c["name"] for c in connection.execute("PRAGMA table_info(" + quoted + ")").fetchall()]
        where, params = "", []
        if search.strip():
            where = " WHERE " + " OR ".join('CAST("' + c.replace('"', '""') + '" AS TEXT) LIKE ?' for c in columns)
            params = ["%" + search.strip() + "%"] * len(columns)
        total = connection.execute("SELECT COUNT(*) FROM " + quoted + where, params).fetchone()[0]
        rows = connection.execute("SELECT * FROM " + quoted + where + " LIMIT ? OFFSET ?", params + [limit, offset]).fetchall()
        connection.close()
    except HTTPException:
        raise
    except Exception as problem:
        raise HTTPException(status_code=400, detail="Could not read the table: " + str(problem)[:200])
    def cell(value):
        if isinstance(value, bytes):
            return "<" + str(len(value)) + " bytes>"
        if isinstance(value, str) and len(value) > 500:
            return value[:500] + "…"
        return value
    return {"columns": columns, "rows": [[cell(row[c]) for c in columns] for row in rows], "total": total, "offset": offset}


CANVAS_PORT = 4599
CANVAS_SKIP = {"node_modules", ".git", ".forkwise", "uploads", "__pycache__", ".venv", "venv", ".next", ".cache"}
CANVAS_MAX = 24
TITLE = re.compile(r"<title[^>]*>(.*?)</title>", re.I | re.S)


def find_designs(root):
    found = []
    for folder, dirs, names in os.walk(root):
        dirs[:] = sorted(d for d in dirs if d not in CANVAS_SKIP and not d.startswith("."))
        for name in names:
            if not name.lower().endswith((".html", ".htm")):
                continue
            path = os.path.join(folder, name)
            rel = os.path.relpath(path, root).replace(os.sep, "/")
            try:
                head = open(path, encoding="utf-8", errors="replace").read(4000)
            except OSError:
                continue
            match = TITLE.search(head)
            found.append({"path": rel, "title": (match.group(1).strip() if match else "")[:120], "modified": int(os.path.getmtime(path)), "size": os.path.getsize(path)})
    # The designs folder first (that is where design sessions keep their screens), then the newest.
    found.sort(key=lambda item: (not item["path"].startswith("designs/"), -item["modified"], item["path"]))
    return found[:CANVAS_MAX]


async def canvas_server(wid):
    command = "python3 -m http.server " + str(CANVAS_PORT) + " --bind 0.0.0.0"
    for job in sandbox.read_jobs(wid):
        if job.get("command") == command and await sandbox.job_alive(wid, job):
            return
    await sandbox.start_background(wid, command, "canvas")


async def canvas(wid: str, request: Request, start: int = 1):
    """Every screen of a design session as artboards: the HTML files of the workspace, each with an address to render it."""
    own_workspace(current_user(request), wid)
    root = sandbox.host_root(wid)
    designs = find_designs(root)
    preview = None
    info_path = root / ".forkwise" / "preview.json"
    if info_path.exists():
        try:
            import json
            preview = json.loads(info_path.read_text(encoding="utf-8"))
        except Exception:
            preview = None
    if designs and start:
        try:
            await canvas_server(wid)
        except Exception:
            pass
    for item in designs:
        if preview and item["path"] == "index.html" and int(preview.get("port") or 0) and int(preview.get("port")) != CANVAS_PORT:
            item["url"] = tools.preview_url(wid, int(preview["port"]), preview.get("path") or "/")
        else:
            item["url"] = tools.preview_url(wid, CANVAS_PORT, "/" + item["path"])
    return {"designs": designs, "port": CANVAS_PORT}


def register_routes(app):
    app.add_api_route("/api/ws/{wid}/canvas", canvas, methods=["GET"])
    app.add_api_route("/api/ws/{wid}/tree", tree, methods=["GET"])
    app.add_api_route("/api/ws/{wid}/file", read, methods=["GET"])
    app.add_api_route("/api/ws/{wid}/file", write, methods=["PUT"])
    app.add_api_route("/api/ws/{wid}/file", remove, methods=["DELETE"])
    app.add_api_route("/api/ws/{wid}/upload", upload, methods=["POST"])
    app.add_api_route("/api/ws/{wid}/raw", raw, methods=["GET"])
    app.add_api_route("/api/ws/{wid}/zip", zip_all, methods=["GET"])
    app.add_api_route("/api/ws/{wid}/changes", changes, methods=["GET"])
    app.add_api_route("/api/ws/{wid}/diff", file_diff, methods=["GET"])
    app.add_api_route("/api/ws/{wid}/revert", revert_file, methods=["POST"])
    app.add_api_route("/api/ws/{wid}/jobs", jobs, methods=["GET"])
    app.add_api_route("/api/ws/{wid}/databases", databases, methods=["GET"])
    app.add_api_route("/api/ws/{wid}/databases/rows", database_rows, methods=["GET"])
    app.add_api_route("/api/ws/{wid}/jobs/{job_id}", job_log, methods=["GET"])
    app.add_api_route("/api/ws/{wid}/jobs/{job_id}/kill", kill, methods=["POST"])
