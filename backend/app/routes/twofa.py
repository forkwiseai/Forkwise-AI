"""Settings endpoints for two-step verification."""
from fastapi import HTTPException, Request
from pydantic import BaseModel
from app import db, security, twofactor
from app.routes import auth


class CodeBody(BaseModel):
    code: str = ""


class OffBody(BaseModel):
    code: str = ""
    password: str = ""


def info(request: Request):
    user = auth.current_user(request)
    return twofactor.status(user["id"])


def setup(request: Request):
    user = auth.current_user(request)
    return twofactor.start_setup(user)


def enable(body: CodeBody, request: Request):
    user = auth.current_user(request)
    ip = auth.client_ip(request)
    twofactor.check_ip(ip)
    try:
        codes = twofactor.finish_setup(user, body.code)
    except HTTPException as error:
        if error.status_code == 400:
            twofactor.record_fail(ip)
        raise
    security.log(user["id"], "two_factor_on", ip, request.headers.get("user-agent", ""))
    return {"ok": True, "backup_codes": codes}


def check_owner(user, body, request):
    ip = auth.client_ip(request)
    twofactor.check_ip(ip)
    if auth.has_password(user) and not auth.check_password(body.password, user["password_hash"]):
        twofactor.record_fail(ip)
        raise HTTPException(status_code=400, detail="Your password is not right.")
    if not twofactor.check_code(user["id"], body.code):
        twofactor.record_fail(ip)
        raise HTTPException(status_code=400, detail="That code is not right. Use your authenticator app or a backup code.")


def disable(body: OffBody, request: Request):
    user = auth.current_user(request)
    if not twofactor.enabled(user["id"]):
        twofactor.turn_off(user["id"])
        return {"ok": True}
    check_owner(user, body, request)
    twofactor.turn_off(user["id"])
    security.log(user["id"], "two_factor_off", auth.client_ip(request), request.headers.get("user-agent", ""))
    return {"ok": True}


def new_backup_codes(body: OffBody, request: Request):
    user = auth.current_user(request)
    if not twofactor.enabled(user["id"]):
        raise HTTPException(status_code=400, detail="Turn on two-step verification first.")
    check_owner(user, body, request)
    codes = twofactor.make_backup_codes()
    twofactor.save_backup_codes(user["id"], codes)
    security.log(user["id"], "backup_codes_new", auth.client_ip(request), request.headers.get("user-agent", ""))
    return {"backup_codes": codes}


def register_routes(app):
    app.add_api_route("/api/auth/2fa", info, methods=["GET"])
    app.add_api_route("/api/auth/2fa/setup", setup, methods=["POST"])
    app.add_api_route("/api/auth/2fa/enable", enable, methods=["POST"])
    app.add_api_route("/api/auth/2fa/disable", disable, methods=["POST"])
    app.add_api_route("/api/auth/2fa/backup", new_backup_codes, methods=["POST"])
