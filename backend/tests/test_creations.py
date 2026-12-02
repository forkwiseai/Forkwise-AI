from fastapi.testclient import TestClient

from app import db
from app.agent import sandbox
from app.main import app
from app.routes import creations

client = TestClient(app)
HEAD = {"x-forkwise": "1"}


def test_lists_what_the_agent_made_not_uploads_or_dependencies():
    made = client.post("/api/auth/register", json={"email": "maker@x.io", "password": "password123"}, headers=HEAD)
    assert made.status_code == 200
    user_id = made.json()["user"]["id"]
    wid = db.new_id("w")
    db.insert("chats", {"id": db.new_id("c"), "user_id": user_id, "title": "Pitch deck", "model": "", "mode": "agent", "kind": "chat",
                        "local_path": "", "local_device": "", "workspace_id": wid, "created_at": db.now(), "updated_at": db.now()})
    root = sandbox.host_root(wid)
    for rel, size in (("deck/pitch.pptx", 4000), ("uploads/mine.pdf", 4000), ("shop/node_modules/x/logo.png", 4000),
                      ("shop/package.json", 300), ("shop/web/public/images/p.png", 4000), ("art/poster.png", 5000), ("tiny.png", 10)):
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"x" * size)
    creations.CACHE.clear()
    data = client.get("/api/creations").json()
    paths = {item["path"]: item["kind"] for item in data["items"]}
    assert paths.get("deck/pitch.pptx") == "document"
    assert paths.get("art/poster.png") == "image"
    assert paths.get("shop/package.json") == "site"
    assert not any(p.startswith(("uploads/", "shop/node_modules", "shop/web/public")) or p == "tiny.png" for p in paths)
    assert client.get("/api/creations", params={"kind": "image"}).json()["items"][0]["path"] == "art/poster.png"
    assert client.get("/api/creations", params={"q": "pitch"}).json()["items"][0]["chat_title"] == "Pitch deck"


def test_one_card_per_site():
    items = [{"kind": "site", "wid": "w1", "path": "shop/package.json"}, {"kind": "site", "wid": "w1", "path": "shop/web/index.html"}]
    folders = {(i["wid"], i["path"].rsplit("/", 1)[0]) for i in items}
    kept = [i for i in items if not any(w == i["wid"] and f != i["path"].rsplit("/", 1)[0] and i["path"].startswith(f + "/") for w, f in folders)]
    assert [i["path"] for i in kept] == ["shop/package.json"]


def test_site_named_after_its_project():
    assert creations.site_name("shop/web/index.html") == "shop"
    assert creations.site_name("landing/index.html") == "landing"
