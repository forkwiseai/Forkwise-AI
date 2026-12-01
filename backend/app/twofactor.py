"""Two-step verification (TOTP), backup codes, sign-in tickets and the per-network lockout."""
import base64
import hashlib
import hmac
import json
import secrets
import struct
import time
from urllib.parse import quote
from fastapi import HTTPException
from app import config, db, vault

STEP = 30
DIGITS = 6
WINDOW = 1
TICKET_MINUTES = 5
TICKET_TRIES = 5
BACKUP_COUNT = 10

FAIL_LIMIT = 8
FAIL_WINDOW = 900
FIRST_BLOCK = 300
MAX_BLOCK = 86400

SUSPICIOUS_HOURS = 1
SUSPICIOUS_DAY_IPS = 3

TRIES = {}


def new_secret():
    return base64.b32encode(secrets.token_bytes(20)).decode("ascii").rstrip("=")


def decode_secret(secret):
    text = secret.replace(" ", "").upper()
    return base64.b32decode(text + "=" * (-len(text) % 8))


def code_at(secret, step):
    digest = hmac.new(decode_secret(secret), struct.pack(">Q", step), hashlib.sha1).digest()
    offset = digest[-1] & 15
    number = struct.unpack(">I", digest[offset:offset + 4])[0] & 0x7FFFFFFF
    return str(number % (10 ** DIGITS)).zfill(DIGITS)


def current_step(now=None):
    return int((now if now is not None else time.time()) // STEP)


def match_step(secret, code, now=None, after=0):
    """The matching time step for a code, or 0. Steps at or before `after` are refused (replay guard)."""
    clean = "".join(ch for ch in (code or "") if ch.isdigit())
    if len(clean) != DIGITS:
        return 0
    base = current_step(now)
    for shift in range(-WINDOW, WINDOW + 1):
        step = base + shift
        if step > after and hmac.compare_digest(code_at(secret, step), clean):
            return step
    return 0


def otpauth_uri(email, secret):
    label = quote("Forkwise:" + email, safe="")
    return "otpauth://totp/" + label + "?secret=" + secret + "&issuer=Forkwise&algorithm=SHA1&digits=" + str(DIGITS) + "&period=" + str(STEP)


def row_for(user_id):
    return db.one_row("SELECT * FROM two_factor WHERE user_id = ?", (user_id,))


def enabled(user_id):
    row = row_for(user_id)
    return bool(row and row["enabled"])


def backup_hash(code):
    clean = "".join(ch for ch in (code or "").lower() if ch.isalnum())
    return hashlib.sha256(("fw-backup:" + clean).encode("utf-8")).hexdigest()


def make_backup_codes():
    codes = []
    for _ in range(BACKUP_COUNT):
        raw = secrets.token_hex(5)
        codes.append(raw[:5] + "-" + raw[5:])
    return codes


def save_backup_codes(user_id, codes):
    hashes = [backup_hash(code) for code in codes]
    db.execute("UPDATE two_factor SET backup = ? WHERE user_id = ?", (json.dumps(hashes), user_id))


def backup_left(row):
    try:
        return len(json.loads(row["backup"] or "[]"))
    except ValueError:
        return 0


def check_code(user_id, code):
    """True when the code is a fresh authenticator code or an unused backup code. Backup codes are single-use."""
    row = row_for(user_id)
    if row is None:
        return False
    secret = vault.unseal(row["secret_enc"])
    if secret:
        step = match_step(secret, code, after=row["last_step"] or 0)
        if step:
            db.execute("UPDATE two_factor SET last_step = ? WHERE user_id = ?", (step, user_id))
            return True
    try:
        hashes = json.loads(row["backup"] or "[]")
    except ValueError:
        hashes = []
    wanted = backup_hash(code)
    for known in hashes:
        if hmac.compare_digest(known, wanted):
            hashes.remove(known)
            db.execute("UPDATE two_factor SET backup = ? WHERE user_id = ?", (json.dumps(hashes), user_id))
            return True
    return False


def start_setup(user):
    secret = new_secret()
    db.execute("DELETE FROM two_factor WHERE user_id = ? AND enabled = 0", (user["id"],))
    if row_for(user["id"]) is None:
        db.insert("two_factor", {"user_id": user["id"], "secret_enc": vault.seal(secret), "enabled": 0, "backup": "[]", "last_step": 0, "created_at": db.now()})
    else:
        raise HTTPException(status_code=409, detail="Two-step verification is already on.")
    return {"secret": secret, "uri": otpauth_uri(user["email"], secret)}


def finish_setup(user, code):
    row = row_for(user["id"])
    if row is None or row["enabled"]:
        raise HTTPException(status_code=400, detail="Start the setup first.")
    secret = vault.unseal(row["secret_enc"])
    step = match_step(secret, code)
    if not step:
        raise HTTPException(status_code=400, detail="That code is not right. Check the clock on your phone and try the newest code.")
    codes = make_backup_codes()
    db.execute("UPDATE two_factor SET enabled = 1, last_step = ? WHERE user_id = ?", (step, user["id"]))
    save_backup_codes(user["id"], codes)
    return codes


def status(user_id):
    row = row_for(user_id)
    on = bool(row and row["enabled"])
    return {"enabled": on, "pending": bool(row and not row["enabled"]), "backup_left": backup_left(row) if on else 0}


def turn_off(user_id):
    db.execute("DELETE FROM two_factor WHERE user_id = ?", (user_id,))


# Sign-in tickets: a signed, short-lived note saying "the password was right, now prove the second step".

def sign(text):
    return hmac.new(vault.signing_key(), text.encode("utf-8"), hashlib.sha256).hexdigest()[:40]


def make_ticket(user_id, kind):
    nonce = secrets.token_hex(8)
    expires = int(time.time()) + TICKET_MINUTES * 60
    body = "|".join([user_id, kind, nonce, str(expires)])
    return base64.urlsafe_b64encode((body + "|" + sign(body)).encode("utf-8")).decode("ascii")


def read_ticket(ticket, kind):
    try:
        raw = base64.urlsafe_b64decode(ticket.encode("ascii")).decode("utf-8")
        user_id, got_kind, nonce, expires, mac = raw.split("|")
        body = "|".join([user_id, got_kind, nonce, expires])
    except Exception:
        raise HTTPException(status_code=400, detail="This sign-in step has expired. Start again.")
    if got_kind != kind or not hmac.compare_digest(sign(body), mac) or int(expires) < time.time():
        raise HTTPException(status_code=400, detail="This sign-in step has expired. Start again.")
    tries = TRIES.get(nonce, 0)
    if tries >= TICKET_TRIES:
        raise HTTPException(status_code=429, detail="Too many wrong codes. Sign in again.")
    return user_id, nonce


def count_try(nonce):
    TRIES[nonce] = TRIES.get(nonce, 0) + 1
    if len(TRIES) > 5000:
        TRIES.clear()


def used_ticket(nonce):
    TRIES[nonce] = TICKET_TRIES


# Per-network lockout, kept in the database so a restart does not reset it.

def blocked_seconds(ip):
    if not ip:
        return 0
    row = db.one_row("SELECT * FROM ip_guard WHERE ip = ?", (ip,))
    if row and row["blocked_until"] > db.now():
        return int(row["blocked_until"] - db.now()) + 1
    return 0


def block_text(seconds):
    if seconds >= 7200:
        return "about " + str(round(seconds / 3600)) + " hours"
    if seconds >= 120:
        return str(round(seconds / 60)) + " minutes"
    return "a minute"


def check_ip(ip):
    wait = blocked_seconds(ip)
    if wait:
        raise HTTPException(status_code=429, detail="Too many wrong attempts from this network. Try again in " + block_text(wait) + ".")


def record_fail(ip):
    if not ip:
        return
    now = db.now()
    row = db.one_row("SELECT * FROM ip_guard WHERE ip = ?", (ip,))
    if row is None:
        db.insert("ip_guard", {"ip": ip, "fails": 1, "strikes": 0, "first_fail": now, "blocked_until": 0, "updated_at": now})
        return
    fails = row["fails"] + 1
    first = row["first_fail"]
    if now - first > FAIL_WINDOW:
        fails, first = 1, now
    strikes = row["strikes"]
    if strikes and now - row["updated_at"] > 2 * MAX_BLOCK:
        strikes = 0
    blocked = row["blocked_until"]
    if fails >= FAIL_LIMIT:
        strikes += 1
        blocked = now + min(FIRST_BLOCK * (2 ** (strikes - 1)), MAX_BLOCK)
        fails, first = 0, now
    db.execute("UPDATE ip_guard SET fails = ?, strikes = ?, first_fail = ?, blocked_until = ?, updated_at = ? WHERE ip = ?", (fails, strikes, first, blocked, now, ip))


def record_ok(ip):
    if ip:
        db.execute("UPDATE ip_guard SET fails = 0 WHERE ip = ?", (ip,))


# Suspicious sign-in: a network we have not seen, while the account is in use somewhere else or from many places.

def suspicious(user_id, ip):
    if not ip:
        return False
    seen = db.one_row("SELECT id FROM security_events WHERE user_id = ? LIMIT 1", (user_id,))
    if seen is None:
        return False
    from app import security
    if security.known_ip(user_id, ip):
        return False
    recent = db.all_rows(
        "SELECT DISTINCT ip FROM security_events WHERE user_id = ? AND kind IN ('sign_in', 'sign_in_new', 'signup') AND created_at > ? AND ip <> ''",
        (user_id, db.now() - SUSPICIOUS_HOURS * 3600),
    )
    live = db.all_rows("SELECT DISTINCT ip FROM sessions WHERE user_id = ? AND expires_at > ? AND last_seen > ? AND ip <> ''", (user_id, db.now(), db.now() - SUSPICIOUS_HOURS * 3600))
    others = {row["ip"] for row in recent} | {row["ip"] for row in live}
    others.discard(ip)
    if others:
        return True
    day = db.all_rows(
        "SELECT DISTINCT ip FROM security_events WHERE user_id = ? AND kind IN ('sign_in', 'sign_in_new', 'signup') AND created_at > ? AND ip <> ''",
        (user_id, db.now() - 86400),
    )
    return len({row["ip"] for row in day} | {ip}) > SUSPICIOUS_DAY_IPS - 1
