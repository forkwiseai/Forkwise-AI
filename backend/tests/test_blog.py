from fastapi.testclient import TestClient

from app import db
from app.main import app
from app.routes import blog

HEAD = {"x-forkwise": "1"}


def admin_client():
    client = TestClient(app)
    made = client.post("/api/auth/register", json={"email": "editor@x.io", "password": "password123"}, headers=HEAD)
    if made.status_code != 200:
        client.post("/api/auth/login", json={"email": "editor@x.io", "password": "password123"}, headers=HEAD)
    db.execute("UPDATE users SET is_admin = 1 WHERE email = 'editor@x.io'")
    return client


def test_admin_writes_drafts_and_publishes():
    client = admin_client()
    made = client.post("/api/admin/blog", json={"title": "Why Forkwise finishes", "body": "## Part\n\nword " * 300, "lang": "fa",
                                                "design": {"accent": "#ff5500", "layout": "magazine", "font": "serif", "focus": 30, "bogus": 1}}, headers=HEAD)
    assert made.status_code == 200, made.text
    post = made.json()["post"]
    assert post["status"] == "draft" and post["design"]["layout"] == "magazine" and "bogus" not in post["design"]
    assert post["minutes"] >= 2 and post["slug"]
    public = TestClient(app)
    assert all(item["id"] != post["id"] for item in public.get("/api/blog").json()["posts"])
    assert public.get("/api/blog/posts/" + post["slug"]).status_code == 404
    assert client.get("/api/blog/posts/" + post["slug"]).status_code == 200
    changed = client.patch("/api/admin/blog/" + post["id"], json={**post, "body": "Hello", "status": "published", "design": post["design"]}, headers=HEAD)
    assert changed.json()["post"]["published_at"] > 0
    assert any(item["id"] == post["id"] for item in public.get("/api/blog").json()["posts"])
    assert public.get("/api/blog/posts/" + post["slug"]).json()["post"]["body"] == "Hello"


def test_only_admins_write():
    user = TestClient(app)
    user.post("/api/auth/register", json={"email": "reader@x.io", "password": "password123"}, headers=HEAD)
    assert user.post("/api/admin/blog", json={"title": "x"}, headers=HEAD).status_code == 403


def test_slugs_stay_unique_and_import_once():
    client = admin_client()
    one = client.post("/api/admin/blog", json={"title": "Same title"}, headers=HEAD).json()["post"]
    two = client.post("/api/admin/blog", json={"title": "Same title"}, headers=HEAD).json()["post"]
    assert one["slug"] != two["slug"]
    posts = [{"slug": "imported-one", "title": "Imported", "summary": "s", "body": "b", "tag": "Guide", "date": "November 9, 2026"}]
    assert client.post("/api/admin/blog/import", json={"posts": posts}, headers=HEAD).json()["added"] == 1
    assert client.post("/api/admin/blog/import", json={"posts": posts}, headers=HEAD).json()["added"] == 0


def test_cover_generation_saves_an_image(monkeypatch):
    client = admin_client()
    post = client.post("/api/admin/blog", json={"title": "Covers"}, headers=HEAD).json()["post"]

    async def fake(prompt, width, height):
        assert "no text" in prompt.lower() and width > height
        return b"\xff\xd8" + b"x" * 5000, ""
    from app.agent import tools
    monkeypatch.setattr(tools, "IMAGE_PROVIDERS", {"pollinations": fake})
    answer = client.post("/api/admin/blog/" + post["id"] + "/cover", json={}, headers=HEAD)
    assert answer.status_code == 200, answer.text
    name = answer.json()["url"].rsplit("/", 1)[-1]
    assert TestClient(app).get("/api/blog/media/" + name).status_code == 200
    assert client.get("/api/admin/blog/" + post["id"]).json()["post"]["cover"].endswith(name)
    assert TestClient(app).get("/api/blog/media/..%2Fforkwise.db").status_code == 404
    assert blog.slugify("Hello, World!") == "hello-world"


def test_blog_is_english_and_covers_have_no_writing():
    client = admin_client()
    post = client.post("/api/admin/blog", json={"title": "English only", "lang": "fa"}, headers=HEAD).json()["post"]
    assert post["lang"] == "en"
    prompt = blog.cover_prompt({"title": "x", "summary": "y"}, "")
    assert "no text" in prompt.lower() and "persian" in prompt.lower()
