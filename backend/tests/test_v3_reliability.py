"""The failures seen in real runs, each pinned down: a garbled answer, a blind agent reading a scan, a user's
upload overwritten to please a check, a problem repeated for hours, a doubled workspace path."""
import asyncio
import json
import time
import types

from app import config, db
from app.agent import llm, runs, sandbox, tools

GARBLED = ("آرتور مورگان یار نزدیک دچ است. او 명예 بالایی دارد و Safe از تابستگی кться است؛ اگر 명예 پایین باشد "
           "micah او را بکوبد. در epithelialосле abigail می‌میرد و برای badde 아버지의 انتقام می‌گیرد.")
CLEAN = "آرتور مورگان یار نزدیک دچ است و در پایان داستان، پس از نجات جان، می‌میرد. " * 3


def answer(content="", calls=None, finish=None):
    return {"content": content, "reasoning": "", "tool_calls": calls or [], "finish": finish or ("stop" if not calls else "tool_calls"),
            "usage": {"prompt_tokens": 10, "completion_tokens": 5, "cached_tokens": 0}}


def call(cid, name, args):
    return {"id": cid, "type": "function", "function": {"name": name, "arguments": json.dumps(args)}}


def make_user_and_chat():
    now = time.time()
    user_id = db.new_id("u_")
    db.insert("users", {"id": user_id, "email": user_id + "@x.test", "name": "T", "password_hash": "x", "created_at": now, "settings": "{}", "plan": "premium", "plan_until": now + 86400, "is_admin": 0})
    chat_id = db.new_id("c_")
    db.insert("chats", {"id": chat_id, "user_id": user_id, "title": "New chat", "workspace_id": db.new_id("w"), "created_at": now, "updated_at": now, "model": "", "mode": "agent"})
    return db.one_row("SELECT * FROM users WHERE id = ?", (user_id,)), db.one_row("SELECT * FROM chats WHERE id = ?", (chat_id,))


def run_until_done(chat, user, text):
    async def go():
        run, _ = runs.start(chat, user, None, text, {})
        for _ in range(600):
            if run.done:
                break
            await asyncio.sleep(0.05)
        return run
    return asyncio.run(go())


def ensure_models():
    for key in ("main:test", "main:other"):
        if not any(model["key"] == key for model in config.MODELS):
            config.MODELS.append({"key": key, "id": key.split(":")[1], "label": key, "url": "http://x", "api_key": "k", "vision": False, "context": 128000})


def test_garbled_detector_ignores_honest_foreign_words():
    assert runs.garbled(GARBLED, "داستان بازی ردد 2 رو کامل توضیح بده")
    assert not runs.garbled("توکیو (東京) و اوساکا (大阪) را ببینید.", "برنامه سفر به ژاپن")
    assert not runs.garbled("Привет means hello, Спасибо thanks, Пока bye", "translate these Russian words")
    assert not runs.garbled("نام کره‌ای: 김치 و 불고기 و 비빔밥", "غذاهای کره‌ای")


def test_garbled_stream_is_stopped_discarded_and_asked_again_elsewhere(monkeypatch):
    ensure_models()
    monkeypatch.setattr(config, "SANDBOX", "local")
    monkeypatch.setattr(config, "FAILOVER", True)
    user, chat = make_user_and_chat()
    chat = dict(chat, model="main:test")
    seen = {"calls": []}

    async def fake_stream(model, messages, tools=None, on_delta=None, temperature=None, stop_flag=None, **kwargs):
        seen["calls"].append((model["key"], temperature))
        if len(seen["calls"]) == 1:
            for piece in [GARBLED[:60], GARBLED[60:]]:
                await on_delta("text", piece)
                if stop_flag.is_set():
                    return dict(answer(GARBLED[:60]), model_key=model["key"], finish="stopped")
            return dict(answer(GARBLED), model_key=model["key"])
        assert not any("명예" in str(item.get("content")) for item in messages if item["role"] == "assistant")
        await on_delta("text", CLEAN)
        return dict(answer(CLEAN), model_key=model["key"])
    monkeypatch.setattr(llm, "stream_chat", fake_stream)
    run = run_until_done(chat, user, "داستان بازی ردد 2 رو کامل توضیح بده")
    rows = db.all_rows("SELECT role, content, hidden FROM messages WHERE chat_id = ? ORDER BY id", (chat["id"],))
    shown = [row["content"] for row in rows if row["role"] == "assistant" and not row["hidden"]]
    assert run.done and len(seen["calls"]) == 2
    assert seen["calls"][1][0] == "main:other" and seen["calls"][1][1] == 0.4
    assert shown == [CLEAN]
    assert not any("명예" in str(row["content"]) for row in rows)


def test_wrong_language_answer_is_retracted_from_context(monkeypatch):
    ensure_models()
    monkeypatch.setattr(config, "SANDBOX", "local")
    monkeypatch.setattr(config, "FAILOVER", False)
    user, chat = make_user_and_chat()
    chat = dict(chat, model="main:test")
    english = "Here is the full story of the game. " * 8
    seen = {"n": 0}

    async def fake_stream(model, messages, tools=None, **kwargs):
        seen["n"] += 1
        if seen["n"] == 1:
            return dict(answer(english), model_key=model["key"])
        assert not any(item["role"] == "assistant" and english[:30] in str(item.get("content")) for item in messages)
        return dict(answer(CLEAN), model_key=model["key"])
    monkeypatch.setattr(llm, "stream_chat", fake_stream)
    run = run_until_done(chat, user, "داستان بازی ردد ۲ را برایم به فارسی و کامل تعریف کن لطفا")
    rows = db.all_rows("SELECT role, content, hidden, meta FROM messages WHERE chat_id = ? ORDER BY id", (chat["id"],))
    bad = [row for row in rows if row["role"] == "assistant" and english[:30] in row["content"]]
    assert run.done and seen["n"] == 2
    assert bad and bad[0]["hidden"] == 1 and json.loads(bad[0]["meta"]).get("retracted")


def test_same_problem_escalates_then_stops_for_a_report():
    notes = []
    run = types.SimpleNamespace(chat={"id": "c"}, emit=lambda kind, data: None)
    original = runs.save_message
    runs.save_message = lambda chat_id, role, content="", **kw: notes.append(content)
    try:
        for word in ["factory floor", "important enough", "tesla", "mars", "rocket", "orbit", "boost"]:
            outcome = {"ok": False, "text": 'Project check: 1 error(s)\n  ERROR scene 3 (scenes/0%d.html)\n    cues the words "%s", which are not in its lines' % (len(word) % 9, word)}
            runs.repeat_trouble(run, "video", outcome)
    finally:
        runs.save_message = original
    assert len(notes) == 3
    assert "come back 3 times" in notes[0] and "rethink" in notes[1] and "Stop working on this now" in notes[2]
    assert run.wrap_up is True


def test_success_never_counts_as_trouble():
    assert runs.trouble_signature("bash", {"ok": True, "text": "error: nothing"}) == ""


def test_uploads_are_never_overwritten(monkeypatch):
    monkeypatch.setattr(config, "SANDBOX", "local")
    wid = db.new_id("w")
    root = sandbox.host_root(wid)
    (root / "uploads").mkdir(parents=True, exist_ok=True)
    (root / "uploads" / "exam.pdf").write_bytes(b"%PDF-1.4 original")
    run = types.SimpleNamespace(wid=wid, changed=False, read_files={})
    done = asyncio.run(tools.write_file(run, {"path": "uploads/exam.pdf", "content": "fake"}))
    assert not done["ok"] and "never changed" in done["text"]
    assert (root / "uploads" / "exam.pdf").read_bytes() == b"%PDF-1.4 original"
    fresh = asyncio.run(tools.write_file(run, {"path": "uploads/notes.txt", "content": "new file is fine"}))
    assert fresh["ok"]
    for command in ["rm uploads/exam.pdf", "python make.py > uploads/exam.pdf", "mv ./uploads/exam.pdf old.pdf"]:
        assert tools.UPLOAD_TOUCH.search(command)
    assert not tools.UPLOAD_TOUCH.search("cp uploads/exam.pdf outputs/exam.pdf")


def test_workspace_written_without_its_slash_is_the_project_folder(monkeypatch):
    monkeypatch.setattr(config, "SANDBOX", "local")
    wid = db.new_id("w")
    root = sandbox.host_root(wid).resolve()
    assert sandbox.resolve(wid, "workspace/video/scenes") == root / "video" / "scenes"
    (root / "workspace").mkdir()
    assert sandbox.resolve(wid, "workspace/video") == root / "workspace" / "video"


def test_pdf_page_ranges():
    assert tools.page_range("2-4,7", 10) == [2, 3, 4, 7]
    assert tools.page_range("9-14", 10) == [9, 10]
    assert tools.page_range("", 5) == []


def test_render_failure_reason_comes_first():
    log = "\n".join(["  warn scene %d text on top of other text" % i for i in range(300)]) + "\nRENDER FAILED: OSError: ffmpeg could not encode scene 4"
    text = tools.failure_lines(log)
    assert text.startswith("Why:") and "RENDER FAILED" in text
