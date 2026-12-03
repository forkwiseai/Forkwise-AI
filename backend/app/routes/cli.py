"""Signing the terminal app (forkwise CLI) in, the way TVs and other CLIs do it.

The CLI asks for a short code and shows it with a link. The person opens the link while signed in on the website,
checks that the code matches, and approves. The CLI, which has been polling, then receives an API key for the REST
API and a computer token for the live link that lets the agent work in the folder the CLI runs in. Nothing secret
is ever typed into the terminal or the browser.

Pending requests live in memory: they last ten minutes and the server runs as one process (like the computer links
in routes/desktop.py)."""
import hashlib
import secrets
import time

from fastapi import HTTPException, Request
from pydantic import BaseModel, Field

from app import config, db
from app.routes import keys
from app.routes.auth import current_user
from app.routes.desktop import hash_token

LIFETIME = 600
POLL_SECONDS = 2
ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
PENDING = {}


class StartBody(BaseModel):
    host: str = Field(default="", max_length=80)
    platform: str = Field(default="", max_length=80)


class CodeBody(BaseModel):
    code: str = Field(default="", max_length=20)


class PollBody(BaseModel):
    poll: str = Field(default="", max_length=100)


def clean(code):
    return "".join(ch for ch in str(code or "").upper() if ch in ALPHABET)


def sweep():
    now = time.time()
    for key in [key for key, item in PENDING.items() if item["expires"] < now]:
        PENDING.pop(key, None)


def start(body: StartBody):
    sweep()
    if len(PENDING) > 2000:
        raise HTTPException(status_code=429, detail="Too many sign-ins are waiting. Try again in a minute.")
    raw = "".join(secrets.choice(ALPHABET) for _ in range(8))
    poll = secrets.token_urlsafe(32)
    PENDING[raw] = {"poll": hashlib.sha256(poll.encode()).hexdigest(), "host": body.host.strip()[:80] or "a computer",
                    "platform": body.platform.strip()[:80], "expires": time.time() + LIFETIME, "result": None, "denied": False}
    code = raw[:4] + "-" + raw[4:]
    return {"code": code, "poll": poll, "url": config.SITE_URL.rstrip("/") + "/cli?code=" + code, "interval": POLL_SECONDS, "expires_in": LIFETIME}


def find(code):
    sweep()
    item = PENDING.get(clean(code))
    if item is None:
        raise HTTPException(status_code=404, detail="This code has expired or does not exist. Run forkwise login again.")
    return item


def describe(code: str, request: Request):
    current_user(request)
    item = find(code)
    return {"host": item["host"], "platform": item["platform"], "approved": item["result"] is not None, "expires_in": int(item["expires"] - time.time())}


def approve(body: CodeBody, request: Request):
    user = current_user(request)
    if keys.bearer(request):
        raise HTTPException(status_code=403, detail="Approve the terminal from the website.")
    item = find(body.code)
    if item["result"] is not None or item["denied"]:
        raise HTTPException(status_code=409, detail="This code was already used.")
    host = item["host"]
    key = keys.PREFIX + secrets.token_urlsafe(32).replace("-", "a").replace("_", "b")
    db.insert("api_keys", {"id": db.new_id("k"), "user_id": user["id"], "name": ("Terminal on " + host)[:60], "prefix": key[:8],
                           "tail": key[-4:], "hash": keys.digest(key), "created_at": db.now(), "last_used_at": None})
    token = "fwd_" + secrets.token_urlsafe(32)
    device_id = db.new_id("dev_")
    db.insert("devices", {"id": device_id, "user_id": user["id"], "name": (host + " (terminal)")[:60], "token_hash": hash_token(token),
                          "platform": item["platform"], "info": "{}", "created_at": db.now(), "last_seen": 0})
    item["result"] = {"api_key": key, "device_token": token, "device_id": device_id, "server": config.API_URL,
                      "site": config.SITE_URL, "name": user.get("name") or "", "email": user.get("email") or ""}
    return {"ok": True}


def deny(body: CodeBody, request: Request):
    current_user(request)
    item = find(body.code)
    item["denied"] = True
    return {"ok": True}


def poll(body: PollBody):
    sweep()
    digest = hashlib.sha256(body.poll.encode()).hexdigest()
    for code, item in list(PENDING.items()):
        if secrets.compare_digest(item["poll"], digest):
            if item["denied"]:
                PENDING.pop(code, None)
                return {"status": "denied"}
            if item["result"] is None:
                return {"status": "pending"}
            PENDING.pop(code, None)
            return {"status": "approved", **item["result"]}
    return {"status": "expired"}


def me(request: Request):
    """Who the terminal is signed in as and which models it can use (API keys cannot read /api/auth/me)."""
    from app import providers
    user = current_user(request)
    return {"name": user.get("name") or "", "email": user.get("email") or "", "models": providers.public_models(user["id"])}


def register_routes(app):
    app.add_api_route("/api/cli/me", me, methods=["GET"])
    app.add_api_route("/api/cli/start", start, methods=["POST"])
    app.add_api_route("/api/cli/poll", poll, methods=["POST"])
    app.add_api_route("/api/cli/code/{code}", describe, methods=["GET"])
    app.add_api_route("/api/cli/approve", approve, methods=["POST"])
    app.add_api_route("/api/cli/deny", deny, methods=["POST"])
