"""Two-step verification, backup codes, the per-network lockout and the suspicious sign-in check."""
import re

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app import db, mailer, security, twofactor
from app.routes import auth

SENT = []


@pytest.fixture(scope="module")
def client():
    db.connect()
    application = FastAPI()
    auth.register_routes(application)
    return TestClient(application)


@pytest.fixture(autouse=True)
def quiet_mail(monkeypatch):
    SENT.clear()
    monkeypatch.setattr(mailer, "ready", lambda: False)
    auth.LOGIN_FAILS.clear()


def signup(client, email):
    reply = client.post("/api/auth/register", json={"email": email, "password": "correct horse 9"})
    assert reply.status_code == 200, reply.text
    return reply.json()["user"]["id"]


def login(client, email, ip="1.1.1.1", password="correct horse 9"):
    return client.post("/api/auth/login", json={"email": email, "password": password}, headers={"x-real-ip": ip})


def test_totp_matches_rfc_6238_vector():
    secret = "GEZDGNBVGY3TQOJQGEZDGNBVGY3TQOJQ"  # ASCII "12345678901234567890"
    assert twofactor.code_at(secret, 59 // 30) == "287082"
    assert twofactor.match_step(secret, "287082", now=59) == 1
    assert twofactor.match_step(secret, "287082", now=59, after=1) == 0


def test_two_factor_setup_login_and_backup_codes(client):
    user_id = signup(client, "tf@example.com")
    assert client.post("/api/auth/2fa/setup").status_code == 200
    secret = client.post("/api/auth/2fa/setup").json()["secret"]
    bad = client.post("/api/auth/2fa/enable", json={"code": "000000"}, headers={"x-real-ip": "2.2.2.2"})
    assert bad.status_code == 400
    good = twofactor.code_at(secret, twofactor.current_step())
    done = client.post("/api/auth/2fa/enable", json={"code": good})
    assert done.status_code == 200
    codes = done.json()["backup_codes"]
    assert len(codes) == 10 and twofactor.enabled(user_id)

    client.post("/api/auth/logout")
    client.cookies.clear()
    first = login(client, "tf@example.com")
    assert first.json()["two_factor"] is True and "user" not in first.json()
    ticket = first.json()["ticket"]
    assert client.get("/api/auth/me").status_code == 401

    wrong = client.post("/api/auth/login/2fa", json={"ticket": ticket, "code": "123456"})
    assert wrong.status_code == 400
    # a code that was already used for setup cannot be replayed
    replay = client.post("/api/auth/login/2fa", json={"ticket": ticket, "code": good})
    assert replay.status_code == 400
    # a fresh backup code works once
    ok = client.post("/api/auth/login/2fa", json={"ticket": ticket, "code": codes[0]})
    assert ok.status_code == 200 and ok.json()["user"]["two_factor"] is True
    again = client.post("/api/auth/login/2fa", json={"ticket": ticket, "code": codes[0]})
    assert again.status_code in (400, 429)
    assert twofactor.status(user_id)["backup_left"] == 9


def test_ticket_cannot_be_forged_or_reused_for_another_kind():
    ticket = twofactor.make_ticket("u-1", "2fa")
    assert twofactor.read_ticket(ticket, "2fa")[0] == "u-1"
    with pytest.raises(Exception):
        twofactor.read_ticket(ticket, "login")
    with pytest.raises(Exception):
        twofactor.read_ticket(ticket[:-4] + "AAAA", "2fa")


def test_disable_needs_password_and_code(client):
    signup(client, "off@example.com")
    secret = client.post("/api/auth/2fa/setup").json()["secret"]
    client.post("/api/auth/2fa/enable", json={"code": twofactor.code_at(secret, twofactor.current_step())})
    assert client.post("/api/auth/2fa/disable", json={"password": "nope nope 1", "code": "123456"}).status_code == 400
    row = twofactor.row_for(client.get("/api/auth/me").json()["user"]["id"])
    db.execute("UPDATE two_factor SET last_step = 0 WHERE user_id = ?", (row["user_id"],))
    code = twofactor.code_at(secret, twofactor.current_step() + 1)
    assert client.post("/api/auth/2fa/disable", json={"password": "correct horse 9", "code": code}).status_code == 200
    assert not twofactor.enabled(row["user_id"])


def test_network_is_paused_after_repeated_failures_and_the_pause_grows(client):
    signup(client, "lock@example.com")
    for _ in range(twofactor.FAIL_LIMIT):
        twofactor.record_fail("9.9.9.9")
    wait = twofactor.blocked_seconds("9.9.9.9")
    assert 250 < wait <= twofactor.FIRST_BLOCK + 1
    blocked = login(client, "lock@example.com", ip="9.9.9.9")
    assert blocked.status_code == 429
    assert login(client, "lock@example.com", ip="8.8.8.8").status_code == 200
    db.execute("UPDATE ip_guard SET blocked_until = 0 WHERE ip = ?", ("9.9.9.9",))
    for _ in range(twofactor.FAIL_LIMIT):
        twofactor.record_fail("9.9.9.9")
    assert twofactor.blocked_seconds("9.9.9.9") > twofactor.FIRST_BLOCK * 1.9
    for _ in range(40):
        db.execute("UPDATE ip_guard SET blocked_until = 0 WHERE ip = ?", ("9.9.9.9",))
        for _ in range(twofactor.FAIL_LIMIT):
            twofactor.record_fail("9.9.9.9")
    assert twofactor.blocked_seconds("9.9.9.9") <= twofactor.MAX_BLOCK + 1


def test_wrong_passwords_count_against_the_network(client):
    signup(client, "count@example.com")
    for _ in range(twofactor.FAIL_LIMIT):
        login(client, "count@example.com", ip="7.7.7.7", password="wrong wrong 1")
    assert twofactor.blocked_seconds("7.7.7.7") > 0


def test_new_network_while_account_is_in_use_needs_an_email_code(client, monkeypatch):
    user_id = signup(client, "far@example.com")
    assert login(client, "far@example.com", ip="3.3.3.3").status_code == 200
    mails = []
    monkeypatch.setattr(mailer, "ready", lambda: True)
    monkeypatch.setattr(mailer, "send", lambda to, subject, text, page=None: mails.append(text))
    client.cookies.clear()
    same = login(client, "far@example.com", ip="3.3.3.3")
    assert "user" in same.json()
    far = login(client, "far@example.com", ip="4.4.4.4")
    assert far.json()["verify_login"] is True and mails
    code = re.search(r"security code is (\d{6})", " ".join(mails)).group(1)
    ticket = far.json()["ticket"]
    assert client.post("/api/auth/login/code", json={"ticket": ticket, "code": "000000"}).status_code == 400
    ok = client.post("/api/auth/login/code", json={"ticket": ticket, "code": code})
    assert ok.status_code == 200 and ok.json()["user"]["id"] == user_id


def test_first_ever_sign_in_and_unconfigured_mail_never_block(client):
    signup(client, "calm@example.com")
    assert "user" in login(client, "calm@example.com", ip="5.5.5.5").json()
    assert "user" in login(client, "calm@example.com", ip="6.6.6.6").json()


def test_password_reset_asks_for_the_second_step(client):
    user_id = signup(client, "reset@example.com")
    secret = client.post("/api/auth/2fa/setup").json()["secret"]
    client.post("/api/auth/2fa/enable", json={"code": twofactor.code_at(secret, twofactor.current_step())})
    db.insert("password_resets", {"token": "tok-reset", "user_id": user_id, "expires_at": db.now() + 600, "used": 0})
    missing = client.post("/api/auth/reset", json={"token": "tok-reset", "password": "brand new pass 1"})
    assert missing.status_code == 403 and missing.json()["detail"] == "two_factor"
    db.execute("UPDATE two_factor SET last_step = 0 WHERE user_id = ?", (user_id,))
    code = twofactor.code_at(secret, twofactor.current_step())
    done = client.post("/api/auth/reset", json={"token": "tok-reset", "password": "brand new pass 1", "code": code})
    assert done.status_code == 200
