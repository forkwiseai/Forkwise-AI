"""Creations: everything Forkwise made for the person, across all chats, in one place.

Sites, documents, images and videos live in each chat's workspace; finding last week's deck meant remembering which
chat made it. This lists what the agent produced (not the person's own uploads, not build output or dependencies),
newest first, each linked to the chat it came from."""
import os
import time
from pathlib import Path

from fastapi import Request

from app import db
from app.agent import sandbox
from app.routes.auth import current_user

KINDS = {
    "document": (".pdf", ".pptx", ".docx", ".xlsx", ".csv"),
    "image": (".png", ".jpg", ".jpeg", ".webp", ".svg", ".gif"),
    "video": (".mp4", ".webm", ".mov"),
}
SKIP = {"node_modules", ".git", ".venv", "venv", "__pycache__", "dist", "build", ".next", ".cache", ".forkwise", "uploads",
        "public", "assets", "src", "static", "coverage", ".pytest_cache", "site-packages"}
MAX_DEPTH = 4
MAX_FILES = 4000
MAX_CHATS = 200
MAX_ITEMS = 400
CACHE_SECONDS = 30
CACHE = {}


def kind_of(name):
    lower = name.lower()
    for kind, endings in KINDS.items():
        if lower.endswith(endings):
            return kind
    return ""


def scan(wid):
    """(kind, relative path, size, modified) for each creation in one workspace."""
    root = sandbox.host_root(wid)
    if not root.is_dir():
        return []
    found = []
    seen = 0
    base = len(root.parts)
    for folder, dirs, files in os.walk(root):
        depth = len(Path(folder).parts) - base
        dirs[:] = [] if depth >= MAX_DEPTH else [d for d in dirs if d not in SKIP and not d.startswith(".")]
        if "index.html" in files and depth >= 1 and ("package.json" in files or depth <= 2):
            full = Path(folder) / "index.html"
            stat = full.stat()
            found.append(("site", full.relative_to(root).as_posix(), stat.st_size, stat.st_mtime))
        if "package.json" in files and "index.html" not in files and depth >= 1:
            full = Path(folder) / "package.json"
            stat = full.stat()
            found.append(("site", full.relative_to(root).as_posix(), stat.st_size, stat.st_mtime))
        for name in files:
            seen = seen + 1
            if seen > MAX_FILES:
                return found
            kind = kind_of(name)
            if not kind:
                continue
            full = Path(folder) / name
            try:
                stat = full.stat()
            except OSError:
                continue
            if stat.st_size < 200:
                continue
            found.append((kind, full.relative_to(root).as_posix(), stat.st_size, stat.st_mtime))
    return found


GENERIC = {"web", "frontend", "client", "app", "site", "www", "ui"}


def site_name(path):
    """shop/web/index.html is the shop, not "web"."""
    parts = path.split("/")[:-1]
    while len(parts) > 1 and parts[-1].lower() in GENERIC:
        parts = parts[:-1]
    return parts[-1] if parts else path


def list_creations(user_id):
    cached = CACHE.get(user_id)
    if cached and time.time() - cached[0] < CACHE_SECONDS:
        return cached[1]
    chats = db.all_rows("SELECT id, title, workspace_id, kind, local_path FROM chats WHERE user_id = ? ORDER BY updated_at DESC LIMIT ?", (user_id, MAX_CHATS))
    items = []
    done = set()
    for chat in chats:
        wid = chat["workspace_id"]
        if not wid or wid in done or chat.get("local_path"):
            continue
        done.add(wid)
        for kind, path, size, modified in scan(wid):
            items.append({"kind": kind, "path": path, "name": site_name(path) if kind == "site" else path.rsplit("/", 1)[-1],
                          "size": size, "modified": modified, "wid": wid, "chat_id": chat["id"], "chat_title": chat["title"] or "Chat"})
    sites = {(item["wid"], item["path"].rsplit("/", 1)[0]) for item in items if item["kind"] == "site"}
    items = [item for item in items if item["kind"] != "site" or not any(
        wid == item["wid"] and folder != item["path"].rsplit("/", 1)[0] and item["path"].startswith(folder + "/") for wid, folder in sites)]
    items.sort(key=lambda item: item["modified"], reverse=True)
    items = items[:MAX_ITEMS]
    CACHE[user_id] = (time.time(), items)
    return items


def creations(request: Request, kind: str = "", q: str = ""):
    user = current_user(request)
    items = list_creations(user["id"])
    if kind:
        items = [item for item in items if item["kind"] == kind]
    words = q.strip().lower()
    if words:
        items = [item for item in items if words in item["name"].lower() or words in item["chat_title"].lower() or words in item["path"].lower()]
    counts = {}
    for item in list_creations(user["id"]):
        counts[item["kind"]] = counts.get(item["kind"], 0) + 1
    return {"items": items, "counts": counts}


def register_routes(app):
    app.add_api_route("/api/creations", creations, methods=["GET"])
