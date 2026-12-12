from fastapi.testclient import TestClient

from app import db
from app.main import app
from app.routes import google

client = TestClient(app)
HEAD = {"x-forkwise": "1"}


def test_app_code_is_traded_once_for_a_session():
    made = client.post("/api/auth/register", json={"email": "phone@x.io", "password": "password123"}, headers=HEAD)
    user_id = made.json()["user"]["id"]
    phone = TestClient(app)
    code = google.app_code(user_id)
    first = phone.post("/api/auth/google/app-exchange", json={"code": code}, headers=HEAD)
    assert first.status_code == 200 and first.json()["user"]["email"] == "phone@x.io"
    assert phone.get("/api/auth/me").status_code == 200
    again = TestClient(app).post("/api/auth/google/app-exchange", json={"code": code}, headers=HEAD)
    assert again.status_code == 400


def test_expired_and_unknown_codes_fail():
    made = client.post("/api/auth/register", json={"email": "phone2@x.io", "password": "password123"}, headers=HEAD)
    code = google.app_code(made.json()["user"]["id"])
    db.execute("UPDATE action_codes SET expires_at = 0 WHERE id = ?", (google.code_id(code),))
    assert TestClient(app).post("/api/auth/google/app-exchange", json={"code": code}, headers=HEAD).status_code == 400
    assert TestClient(app).post("/api/auth/google/app-exchange", json={"code": "nope"}, headers=HEAD).status_code == 400


def test_start_marks_the_app_flow(monkeypatch):
    monkeypatch.setattr(google, "enabled", lambda: True)
    answer = TestClient(app).get("/api/auth/google/start?app=1", follow_redirects=False)
    assert answer.status_code == 302 and "fw_oauth_app=1" in answer.headers.get("set-cookie", "")
    off = TestClient(app)
    monkeypatch.setattr(google, "enabled", lambda: False)
    page = off.get("/api/auth/google/start?app=1", follow_redirects=False)
    # The app is opened from a page (an intent link plus a button): Chrome blocks a bare redirect to it.
    assert page.status_code == 200 and "forkwise://auth?error=google_off" in page.text
    assert "intent://auth?error=google_off#Intent;scheme=forkwise;package=com.forkwiseai.app" in page.text
