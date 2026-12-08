"""The database pane reads the project's SQLite files: structure, links between tables, rows, search, paging."""
import sqlite3
import types

from app import config, db
from app.agent import sandbox
from app.routes import files


def test_database_structure_and_rows(monkeypatch):
    monkeypatch.setattr(config, "SANDBOX", "local")
    wid = db.new_id("w")
    root = sandbox.host_root(wid)
    (root / "api").mkdir()
    (root / "node_modules" / "x").mkdir(parents=True)
    connection = sqlite3.connect(root / "api" / "shop.db")
    connection.executescript("CREATE TABLE users (id INTEGER PRIMARY KEY, name TEXT NOT NULL);"
                             "CREATE TABLE orders (id INTEGER PRIMARY KEY, user_id INTEGER REFERENCES users(id), total REAL);")
    connection.executemany("INSERT INTO users (name) VALUES (?)", [("Sara",), ("Arash",), ("Neda",)] + [("user%d" % i,) for i in range(80)])
    connection.execute("INSERT INTO orders (user_id, total) VALUES (1, 9.5)")
    connection.commit()
    connection.close()
    (root / "node_modules" / "x" / "skip.db").write_bytes(b"SQLite format 3\x00" + b"\x00" * 100)
    (root / "notes.db").write_text("not a database")
    monkeypatch.setattr(files, "current_user", lambda request: {"id": "u1"})
    monkeypatch.setattr(files, "own_workspace", lambda user, w: None)
    found = files.databases(wid, None)["databases"]
    assert [item["file"] for item in found] == ["api/shop.db"]
    tables = {t["name"]: t for t in found[0]["tables"]}
    assert tables["users"]["rows"] == 83 and tables["users"]["columns"][0]["pk"]
    assert tables["orders"]["links"] == [{"from": "user_id", "table": "users", "to": "id"}]
    page = files.database_rows(wid, None, "api/shop.db", "users", offset=50, limit=50)
    assert page["total"] == 83 and len(page["rows"]) == 33
    hit = files.database_rows(wid, None, "api/shop.db", "users", search="arash")
    assert hit["total"] == 1 and hit["rows"][0][1] == "Arash"


def test_design_canvas_lists_screens(monkeypatch):
    import asyncio
    monkeypatch.setattr(config, "SANDBOX", "local")
    wid = db.new_id("w")
    root = sandbox.host_root(wid)
    (root / "designs").mkdir()
    (root / "node_modules" / "pkg").mkdir(parents=True)
    (root / "designs" / "home.html").write_text("<html><head><title>Home, direction A</title></head><body>hi</body></html>")
    (root / "designs" / "home-b.html").write_text("<html><body>b</body></html>")
    (root / "index.html").write_text("<title>Root</title>")
    (root / "node_modules" / "pkg" / "readme.html").write_text("skip")
    monkeypatch.setattr(files, "current_user", lambda request: {"id": "u1"})
    monkeypatch.setattr(files, "own_workspace", lambda user, w: None)
    data = asyncio.run(files.canvas(wid, None, start=0))
    paths = [item["path"] for item in data["designs"]]
    assert set(paths) == {"designs/home.html", "designs/home-b.html", "index.html"}
    assert paths[-1] == "index.html"
    home = next(item for item in data["designs"] if item["path"] == "designs/home.html")
    assert home["title"] == "Home, direction A" and home["url"].endswith("/4599/designs/home.html")
