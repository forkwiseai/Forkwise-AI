import hashlib
import html
import secrets
from urllib.parse import quote, urlencode
import bcrypt
import httpx
from fastapi import HTTPException, Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from pydantic import BaseModel
from app.routes import avatar
from app import db, config, notify
from app.routes import auth

AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN_URL = "https://oauth2.googleapis.com/token"
INFO_URL = "https://openidconnect.googleapis.com/v1/userinfo"
STATE_COOKIE = "fw_oauth"
APP_COOKIE = "fw_oauth_app"
# The mobile app signs in through the phone's browser, which has its own cookies. The browser ends on the app's
# own link with a one-time code, and the app trades that code for a session of its own.
APP_RETURN = "forkwise://auth"
APP_CODE_SECONDS = 180


def enabled():
    return config.GOOGLE_CLIENT_ID != "" and config.GOOGLE_CLIENT_SECRET != ""


def callback_url():
    return config.API_URL + "/api/auth/google/callback"


def failure(reason):
    return RedirectResponse(config.SITE_URL + "/login?error=" + reason, status_code=302)


def providers():
    return {"google": enabled()}


def back_to_app(query):
    """Ends the phone's sign-in in its browser and opens the app.

    A plain redirect to forkwise:// after Google's pages is often blocked by Chrome, because no tap started it.
    So this page opens the app through an Android intent link right away, and also shows a button: a tap
    always works. The intent link falls back to the site if the app is not installed."""
    plain = APP_RETURN + "?" + query
    intent = "intent://auth?" + query + "#Intent;scheme=forkwise;package=com.forkwiseai.app;S.browser_fallback_url=" + quote(config.SITE_URL + "/download", safe="") + ";end"
    page = """<!doctype html><html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Forkwise</title><style>body{margin:0;min-height:100vh;display:flex;align-items:center;justify-content:center;background:#141413;color:#ECEAE4;font-family:system-ui,sans-serif;text-align:center}
a{display:inline-block;margin-top:20px;padding:14px 28px;border-radius:16px;background:#ECEAE4;color:#141413;text-decoration:none;font-weight:600}p{color:#A6A39B;margin:8px 24px}</style></head>
<body><div><h2>Back to Forkwise</h2><p>Opening the app…</p><a id="go" href="INTENT">Open Forkwise</a></div>
<script>setTimeout(function(){location.href="INTENT"},60);setTimeout(function(){location.href="PLAIN"},1500)</script></body></html>"""
    page = page.replace("INTENT", html.escape(intent)).replace("PLAIN", html.escape(plain))
    return HTMLResponse(page, headers={"Cache-Control": "no-store"})


def app_failure(reason):
    return back_to_app("error=" + reason)


def start(request: Request, app: int = 0):
    if not enabled():
        return app_failure("google_off") if app else failure("google_off")
    state = secrets.token_urlsafe(24)
    query = urlencode({
        "client_id": config.GOOGLE_CLIENT_ID,
        "redirect_uri": callback_url(),
        "response_type": "code",
        "scope": "openid email profile",
        "state": state,
        "prompt": "select_account",
    })
    response = RedirectResponse(AUTH_URL + "?" + query, status_code=302)
    response.set_cookie(STATE_COOKIE, state, max_age=600, httponly=True, samesite="lax", secure=config.SECURE_COOKIES, path="/")
    if app:
        response.set_cookie(APP_COOKIE, "1", max_age=600, httponly=True, samesite="lax", secure=config.SECURE_COOKIES, path="/")
    else:
        response.delete_cookie(APP_COOKIE, path="/")
    return response


def code_id(code):
    return "app_" + hashlib.sha256(code.encode("utf-8")).hexdigest()[:56]


def app_code(user_id):
    """A one-time code, valid for a few minutes, that the app trades for a session."""
    code = secrets.token_urlsafe(32)
    now = db.now()
    db.execute("DELETE FROM action_codes WHERE purpose = 'app_login' AND expires_at < ?", (now,))
    db.insert("action_codes", {"id": code_id(code), "user_id": user_id, "purpose": "app_login", "target": "", "code_hash": "",
                               "salt": "", "expires_at": now + APP_CODE_SECONDS, "attempts": 0, "last_sent": now})
    return code


class ExchangeBody(BaseModel):
    code: str


def app_exchange(body: ExchangeBody, request: Request):
    row = db.one_row("SELECT * FROM action_codes WHERE id = ? AND purpose = 'app_login'", (code_id(body.code.strip()),))
    if row is None or row["expires_at"] < db.now():
        raise HTTPException(status_code=400, detail="This sign-in link has expired. Try Continue with Google again.")
    db.execute("DELETE FROM action_codes WHERE id = ?", (row["id"],))
    user = db.one_row("SELECT * FROM users WHERE id = ?", (row["user_id"],))
    if user is None:
        raise HTTPException(status_code=400, detail="This account no longer exists.")
    response = JSONResponse({"user": auth.public_user(user)})
    auth.start_session(response, user["id"], request)
    return response


def find_or_create(email, name):
    user = db.one_row("SELECT * FROM users WHERE email = ?", (email,))
    if user is not None:
        if not user["verified"]:
            unusable = bcrypt.hashpw(secrets.token_hex(16).encode("utf-8"), bcrypt.gensalt()).decode("utf-8")
            db.update("users", "id", user["id"], {"verified": 1, "password_hash": unusable})
        return user["id"]
    count = db.one_row("SELECT COUNT(*) AS n FROM users")["n"]
    is_admin = 0
    if count == 0 or email in config.ADMIN_EMAILS:
        is_admin = 1
    user_id = db.new_id("u_")
    unusable = bcrypt.hashpw(secrets.token_hex(16).encode("utf-8"), bcrypt.gensalt()).decode("utf-8")
    db.insert("users", {"id": user_id, "email": email, "name": name, "password_hash": unusable, "is_admin": is_admin, "settings": db.dump_json({"no_password": True}), "verified": 1, "created_at": db.now()})
    notify.welcome({"email": email, "name": name})
    return user_id


async def callback(request: Request, code: str = "", state: str = "", error: str = ""):
    from_app = request.cookies.get(APP_COOKIE) == "1"
    fail = app_failure if from_app else failure
    if not enabled():
        return fail("google_off")
    saved = request.cookies.get(STATE_COOKIE) or ""
    if error != "" or code == "" or saved == "" or state != saved:
        return fail("google_failed")
    try:
        async with httpx.AsyncClient(timeout=20) as client:
            token = await client.post(TOKEN_URL, data={
                "code": code,
                "client_id": config.GOOGLE_CLIENT_ID,
                "client_secret": config.GOOGLE_CLIENT_SECRET,
                "redirect_uri": callback_url(),
                "grant_type": "authorization_code",
            })
            if token.status_code >= 300:
                print("GOOGLE TOKEN FAILED", token.status_code, token.text[:200], flush=True)
                return fail("google_failed")
            access = token.json().get("access_token") or ""
            info = await client.get(INFO_URL, headers={"Authorization": "Bearer " + access})
            if info.status_code >= 300:
                return fail("google_failed")
            data = info.json()
    except httpx.HTTPError:
        return fail("google_failed")
    email = auth.clean_email(data.get("email") or "")
    if email == "" or not data.get("email_verified"):
        return fail("google_unverified")
    name = (data.get("name") or email.split("@")[0])[:80]
    user_id = find_or_create(email, name)
    avatar.remember_google_picture(user_id, data.get("picture") or "")
    if from_app:
        response = back_to_app("code=" + app_code(user_id))
        response.delete_cookie(APP_COOKIE, path="/")
    else:
        response = RedirectResponse(config.SITE_URL + "/app", status_code=302)
        auth.start_session(response, user_id, request)
    response.delete_cookie(STATE_COOKIE, path="/")
    return response


def register_routes(app):
    app.add_api_route("/api/auth/providers", providers, methods=["GET"])
    app.add_api_route("/api/auth/google/start", start, methods=["GET"])
    app.add_api_route("/api/auth/google/callback", callback, methods=["GET"])
    app.add_api_route("/api/auth/google/app-exchange", app_exchange, methods=["POST"])
