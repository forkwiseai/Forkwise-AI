"""Agent architecture v3: many calls in one step, a nudge away from one-line edits, and proof under the answer."""
import asyncio
import json
import types

from app import config, db
from app.agent import llm, runs, sandbox
from tests.test_v3_reliability import answer, call, make_user_and_chat, run_until_done, ensure_models


def test_batch_writes_many_files_in_one_step_and_proof_is_attached(monkeypatch):
    ensure_models()
    monkeypatch.setattr(config, "SANDBOX", "local")
    user, chat = make_user_and_chat()
    chat = dict(chat, model="main:test")
    files = [{"tool": "write_file", "args": {"path": "site/page%d.html" % i, "content": "<h1>Page %d</h1>\n" % i}} for i in range(1, 7)]
    files.append({"tool": "read_file", "args": {"path": "site/page3.html"}})
    files.append({"tool": "ask_user", "args": {"question": "x"}})
    script = [answer(calls=[call("b1", "batch", {"calls": files, "stop_on_error": False})]), answer("Made six pages.")]
    seen = {"n": 0, "batch_result": ""}

    async def fake_stream(model, messages, tools=None, **kwargs):
        if tools is None:
            return dict(answer("ok"), model_key=model["key"])
        step = script[min(seen["n"], len(script) - 1)]
        seen["n"] += 1
        if seen["n"] == 2:
            seen["batch_result"] = [item for item in messages if item["role"] == "tool"][-1]["content"]
        return dict(step, model_key=model["key"])
    monkeypatch.setattr(llm, "stream_chat", fake_stream)
    monkeypatch.setattr(runs.verifier, "verify", lambda run: asyncio.sleep(0, result=[]))
    monkeypatch.setattr(runs.verifier, "verify_documents", lambda run: asyncio.sleep(0, result=[]))
    monkeypatch.setattr(runs.verifier, "verify_site", lambda run: asyncio.sleep(0, result=[]))
    monkeypatch.setattr(runs, "finish_problems", lambda run: [])
    run = run_until_done(chat, user, "make six static pages")
    root = sandbox.host_root(chat["workspace_id"])
    assert run.done and seen["n"] >= 2
    assert all((root / "site" / ("page%d.html" % i)).exists() for i in range(1, 7))
    text = seen["batch_result"]
    assert "7 call(s) ran" in text and "1 failed" in text and "Page 3" in text and "not allowed inside batch" in text
    row = db.one_row("SELECT meta FROM messages WHERE chat_id = ? AND role = 'assistant' AND content LIKE 'Made six%'", (chat["id"],))
    proof = json.loads(row["meta"]).get("proof")
    assert proof and proof["files"] >= 6 and "checks" in proof


def test_one_line_edits_get_a_nudge_after_a_window():
    notes = []
    run = types.SimpleNamespace(chat={"id": "c"}, emit=lambda kind, data: None)
    original = runs.save_message
    runs.save_message = lambda chat_id, role, content="", **kw: notes.append(content)
    try:
        for _ in range(runs.TINY_WINDOW):
            runs.tiny_edit_check(run, "edit_file", {"ok": True, "meta": {"added": 1, "removed": 1}})
    finally:
        runs.save_message = original
    assert len(notes) == 1 and "write the rest" not in notes[0] and "all of it at once" in notes[0]


def test_big_edits_do_not_trigger_the_nudge():
    notes = []
    run = types.SimpleNamespace(chat={"id": "c"}, emit=lambda kind, data: None)
    original = runs.save_message
    runs.save_message = lambda chat_id, role, content="", **kw: notes.append(content)
    try:
        for index in range(runs.TINY_WINDOW):
            runs.tiny_edit_check(run, "write_file", {"ok": True, "meta": {"added": 40 if index % 2 else 1, "removed": 0}})
    finally:
        runs.save_message = original
    assert notes == []


def test_batch_accepts_the_shapes_models_write():
    from app.agent import runs as r
    want = [("read_file", {"path": "a.py"}), ("list_dir", {"path": "."})]
    shapes = [
        {"calls": [{"tool": "read_file", "args": {"path": "a.py"}}, {"tool": "list_dir", "args": {"path": "."}}]},
        {"calls": __import__("json").dumps([{"tool": "read_file", "args": {"path": "a.py"}}, {"name": "list_dir", "arguments": __import__("json").dumps({"path": "."})}])},
        {"tool_calls": [{"function": {"name": "read_file", "arguments": "{\"path\": \"a.py\"}"}}, {"tool": "list_dir", "parameters": {"path": "."}}]},
        {"calls": [{"tool": "read_file", "path": "a.py"}, {"tool": "list_dir", "path": "."}]},
    ]
    for shape in shapes:
        assert [r.batch_item(item) for item in r.batch_items(shape)] == want, shape
    assert r.batch_items({"tool": "read_file", "args": {"path": "a.py"}}) and r.batch_items({"calls": "nonsense"}) == []


def test_question_options_are_real_answers():
    from app.agent import tools
    options, hint = tools.question_options({"options": ["سبک لوکس و تاریک | سبک مدرن و روشن | سبک گیمینگ"]})
    assert options == ["سبک لوکس و تاریک", "سبک مدرن و روشن", "سبک گیمینگ"] and hint == ""
    options, hint = tools.question_options({"options": ["نام برند را بنویسید"]})
    assert options == [] and hint == "نام برند را بنویسید"
    options, hint = tools.question_options({"options": ["You choose", "Type your own name"]})
    assert options == ["You choose"] and hint == "Type your own name"
