from fastapi.testclient import TestClient

from app.main import app

HEAD = {"x-forkwise": "1"}


def test_terminal_sign_in_flow():
    terminal = TestClient(app)
    started = terminal.post("/api/cli/start", json={"host": "behi-laptop", "platform": "Windows 11"}, headers=HEAD).json()
    assert started["url"].endswith("/cli?code=" + started["code"]) and len(started["code"]) == 9
    assert terminal.post("/api/cli/poll", json={"poll": started["poll"]}, headers=HEAD).json()["status"] == "pending"

    web = TestClient(app)
    web.post("/api/auth/register", json={"email": "cli@x.io", "password": "password123", "name": "Behi"}, headers=HEAD)
    shown = web.get("/api/cli/code/" + started["code"].lower().replace("-", "")).json()
    assert shown["host"] == "behi-laptop"
    assert web.post("/api/cli/approve", json={"code": started["code"]}, headers=HEAD).json()["ok"]
    assert web.post("/api/cli/approve", json={"code": started["code"]}, headers=HEAD).status_code == 409

    done = terminal.post("/api/cli/poll", json={"poll": started["poll"]}, headers=HEAD).json()
    assert done["status"] == "approved" and done["api_key"].startswith("fwk_") and done["device_token"].startswith("fwd_")
    assert terminal.post("/api/cli/poll", json={"poll": started["poll"]}, headers=HEAD).json()["status"] == "expired"

    api = TestClient(app)
    chats = api.get("/api/chats", headers={"Authorization": "Bearer " + done["api_key"]})
    assert chats.status_code == 200
    made = api.post("/api/chats", json={"kind": "code", "local_path": "/home/behi/shop", "local_device": done["device_id"]}, headers={"Authorization": "Bearer " + done["api_key"]})
    assert made.status_code == 200, made.text


def test_denied_and_unknown_codes():
    terminal = TestClient(app)
    started = terminal.post("/api/cli/start", json={"host": "x"}, headers=HEAD).json()
    web = TestClient(app)
    web.post("/api/auth/register", json={"email": "cli2@x.io", "password": "password123"}, headers=HEAD)
    web.post("/api/cli/deny", json={"code": started["code"]}, headers=HEAD)
    assert terminal.post("/api/cli/poll", json={"poll": started["poll"]}, headers=HEAD).json()["status"] == "denied"
    assert web.get("/api/cli/code/ZZZZ-ZZZZ").status_code == 404
    assert TestClient(app).post("/api/cli/approve", json={"code": started["code"]}, headers=HEAD).status_code == 401


def test_me_works_with_the_terminal_key():
    terminal = TestClient(app)
    started = terminal.post("/api/cli/start", json={"host": "h"}, headers=HEAD).json()
    web = TestClient(app)
    web.post("/api/auth/register", json={"email": "cli3@x.io", "password": "password123", "name": "Behi"}, headers=HEAD)
    web.post("/api/cli/approve", json={"code": started["code"]}, headers=HEAD)
    key = terminal.post("/api/cli/poll", json={"poll": started["poll"]}, headers=HEAD).json()["api_key"]
    me = TestClient(app).get("/api/cli/me", headers={"Authorization": "Bearer " + key}).json()
    assert me["email"] == "cli3@x.io" and "models" in me
