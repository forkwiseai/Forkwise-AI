"""Maturity: code intelligence, tolerant tool arguments, files written in parts, one backup model per task, and
writing helpers that run side by side on separate paths."""
import asyncio
import json
import os
import time

import httpx

from app import config, db
from app.agent import availability, codeintel, llm, runs, sandbox, toolcatalog, tools, specs
from tests.test_v3_reliability import answer, call, make_user_and_chat, run_until_done


def spec(name):
    return next(item for item in specs.BUILTIN if item["function"]["name"] == name)


# ---------- tolerant arguments ----------

def test_arguments_under_other_names_reach_the_tool():
    args = {"file_path": "a.txt", "contents": "hi"}
    toolcatalog.coerce(spec("write_file"), args)
    assert args == {"path": "a.txt", "content": "hi"}
    args = {"path": "a.py", "old": "x", "new": "y"}
    toolcatalog.coerce(spec("edit_file"), args)
    assert args["old_string"] == "x" and args["new_string"] == "y"
    # one missing required argument, one unknown argument: the same thing
    args = {"path": "b.txt", "file_body": "text"}
    toolcatalog.coerce(spec("write_file"), args)
    assert args == {"path": "b.txt", "content": "text"}
    # a real argument is never renamed away
    args = {"pattern": "x", "path": "src", "include": "*.py"}
    toolcatalog.coerce(spec("grep"), args)
    assert args == {"pattern": "x", "path": "src", "include": "*.py"}


# ---------- files in parts, cut calls ----------

class FakeRun:
    def __init__(self):
        self.wid = db.new_id("w")
        self.local = False
        self.changed = False
        self.read_files = {}
        self.wrote = {}
        self.vision = False


def test_write_in_parts(monkeypatch):
    monkeypatch.setattr(config, "SANDBOX", "local")
    run = FakeRun()
    first = asyncio.run(tools.write_file(run, {"path": "web/src/Home.jsx", "content": "line 1\n", "more": True}))
    assert first["ok"] and first["meta"]["partial"] and "append: true" in first["text"]
    second = asyncio.run(tools.write_file(run, {"path": "web/src/Home.jsx", "content": "line 2\n", "append": True}))
    assert second["ok"] and not second["meta"]["partial"]
    assert (sandbox.host_root(run.wid) / "web/src/Home.jsx").read_text() == "line 1\nline 2\n"
    missing = asyncio.run(tools.write_file(run, {"path": "x.txt"}))
    assert not missing["ok"] and "needs content" in missing["text"]


def test_a_cut_tool_call_is_named_not_run():
    cut = '{"path": "web/src/pages/Home.jsx", "content": "import React from \'react\'\\nexport default function Home() {'
    result = {"content": "", "reasoning": "", "tool_calls": [{"id": "c1", "type": "function", "function": {"name": "write_file", "arguments": cut}}],
              "usage": {"prompt_tokens": 1, "completion_tokens": 1, "cached_tokens": 0}, "finish": "length"}
    done = asyncio.run(llm.finish_cut_answer({"key": "m"}, {"messages": []}, None, None, result))
    assert done["tool_calls"] == []
    assert done["cut_calls"] == [{"name": "write_file", "path": "web/src/pages/Home.jsx", "chars": len(cut)}]


def test_the_agent_is_told_to_write_a_cut_file_in_parts(monkeypatch):
    monkeypatch.setattr(config, "SANDBOX", "local")
    user, chat = make_user_and_chat()
    turns = {"n": 0}
    seen_notes = []

    async def fake_stream(model, messages, tools=None, on_delta=None, **kwargs):
        turns["n"] += 1
        if turns["n"] == 1:
            result = answer()
            result["finish"] = "length"
            result["cut_calls"] = [{"name": "write_file", "path": "web/src/Home.jsx", "chars": 61234}]
            return result
        seen_notes.extend(m["content"] for m in messages if m["role"] == "user" and "cut off after" in str(m["content"]))
        if turns["n"] == 2:
            return answer(calls=[call("w1", "write_file", {"file_path": "web/src/Home.jsx", "contents": "export default 1\n"})])
        return answer("Done.")

    monkeypatch.setattr(llm, "stream_chat", fake_stream)
    run = run_until_done(chat, user, "build the home page")
    assert seen_notes and "append: true" in seen_notes[0] and "web/src/Home.jsx" in seen_notes[0]
    assert (sandbox.host_root(chat["workspace_id"]) / "web/src/Home.jsx").read_text() == "export default 1\n"


# ---------- one backup per task ----------

def test_one_backup_keeps_the_task_while_the_chosen_model_is_down(monkeypatch):
    primary = {"key": "steady:a", "id": "a", "label": "Model A", "url": "http://a", "api_key": "k", "vision": False, "context": 128000}
    backups = [{"key": "steady:" + c, "id": c, "label": "Model " + c.upper(), "url": "http://" + c, "api_key": "k", "vision": False, "context": 128000} for c in "bcd"]
    monkeypatch.setattr(config, "MODELS", [primary] + backups)
    monkeypatch.setattr(config, "FAILOVER", True)
    for model in [primary] + backups:
        llm.COOLDOWNS.pop(model["key"], None)
        llm.HEALTH.pop(model["key"], None)
        availability.clear(model["key"])
    calls = []
    import random
    rng = random.Random(7)
    noise = [rng.uniform(0, 0.45) for _ in range(200)]

    async def fake_once(model, body, on_delta, streamed, stop_flag, first_wait=None):
        calls.append(model["key"])
        if model["key"] == "steady:a":
            raise httpx.ReadTimeout("The model did not start answering in time.")
        # The answering model does good work; the other backups' health moves with other chats, as in real runs.
        llm.record_turn(model["key"], True)
        for other in backups:
            if other["key"] != model["key"]:
                llm.HEALTH[other["key"]] = noise.pop() if noise else 0.0
        return {"content": "ok", "reasoning": "", "tool_calls": [], "usage": {"prompt_tokens": 1, "completion_tokens": 1, "cached_tokens": 0}, "finish": "stop"}

    monkeypatch.setattr(llm, "stream_once", fake_once)
    run = type("R", (), {})()
    run.model = primary
    run.backup_model = None
    used = []
    notices = []
    for step in range(12):
        chosen = runs.steady_model(run)

        async def on_delta(kind, data):
            if kind == "switch":
                notices.append(data["label"])

        result = asyncio.run(llm.stream_chat(chosen, [{"role": "user", "content": "go"}], on_delta=on_delta))
        runs.remember_backup(run, result)
        used.append(result["model_key"])
    # the dead model is tried once, one backup answers every turn, and the user is told once
    assert calls.count("steady:a") == 1
    assert len(set(used)) == 1 and used[0] != "steady:a"
    assert len(notices) == 1
    availability.clear("steady:a")


# ---------- code intelligence ----------

PROJECT = {
    "api/app/db.py": "import sqlite3\n\ndef connect():\n    return sqlite3.connect('x')\n\ndef one_row(sql):\n    return connect().execute(sql).fetchone()\n",
    "api/app/payments.py": "from app.db import one_row\n\nclass PaymentService:\n    def retry_failed_payment(self, payment_id):\n        row = one_row('select * from payments')\n        return row\n\n    def refund(self, payment_id):\n        return one_row('select 1')\n",
    "api/app/users.py": "from app.db import one_row\n\ndef find_user(email):\n    return one_row('select * from users')\n",
    "api/tests/test_payments.py": "from app.payments import PaymentService\n\ndef test_retry():\n    assert PaymentService().retry_failed_payment(1) is None or True\n",
    "web/src/lib/api.js": "export async function request(path) {\n  return fetch(path)\n}\nexport const getProducts = () => request('/api/products')\n",
    "web/src/pages/Cart.jsx": "import { request } from '../lib/api'\nexport default function Cart() {\n  return request('/api/cart')\n}\n",
    "web/src/pages/Shop.jsx": "import { getProducts } from '../lib/api'\nexport default function Shop() {\n  return getProducts()\n}\n",
}


def make_project(tmp_path):
    for rel, text in PROJECT.items():
        target = tmp_path / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text)
    return tmp_path


def test_index_map_find_refs_outline_impact_search(tmp_path):
    root = make_project(tmp_path)
    index = codeintel.build(root)
    assert set(index["files"]) == set(PROJECT)
    symbols = {s["name"] for s in index["files"]["api/app/payments.py"]["symbols"]}
    assert {"PaymentService", "retry_failed_payment", "refund"} <= symbols
    shown = codeintel.project_map(root)
    lines = [line for line in shown.split("\n") if line.startswith("- ")]
    # the file everything else uses comes first in each language
    assert lines[0].startswith("- api/app/db.py") or lines[0].startswith("- web/src/lib/api.js")
    assert "api/app/db.py:" in codeintel.find(root, "one_row")
    assert "PaymentService.retry_failed_payment" in codeintel.find(root, "PaymentService.retry_failed_payment") or "payments.py:4" in codeintel.find(root, "PaymentService.retry_failed_payment")
    used = codeintel.refs(root, "one_row")
    assert "in 3 files" in used or "4 files" in used
    outline = codeintel.outline(root, "api/app/payments.py")
    assert "3-9  class PaymentService" in outline and "4-6  method retry_failed_payment" in outline
    text, users, tests = codeintel.impact(root, ["api/app/db.py"])
    assert {"api/app/payments.py", "api/app/users.py"} <= set(users)
    text, users, tests = codeintel.impact(root, ["api/app/payments.py"])
    assert tests == ["api/tests/test_payments.py"]
    assert codeintel.test_command(root, tests) == "python -m pytest -q api/tests/test_payments.py"
    text, users, tests = codeintel.impact(root, ["web/src/lib/api.js"])
    assert {"web/src/pages/Cart.jsx", "web/src/pages/Shop.jsx"} <= set(users)
    found = codeintel.search(root, "where are failed payments retried")
    assert found.split("\n")[1].startswith("- api/app/payments.py:4")


def test_index_is_incremental_and_the_map_note_comes_once_per_layout(tmp_path):
    root = make_project(tmp_path)
    for i in range(25):
        (root / ("api/app/mod" + str(i) + ".py")).write_text("def f" + str(i) + "():\n    return " + str(i) + "\n")
    first = codeintel.map_note(root)
    assert first.startswith("Project map: 32 source files")
    assert codeintel.map_note(root) == ""
    # editing a file or adding one keeps the layout: no new map; a new top folder changes it
    (root / "api/app/mod1.py").write_text("def f1():\n    return 100\n")
    (root / "api/app/extra.py").write_text("def extra():\n    pass\n")
    assert codeintel.map_note(root) == ""
    (root / "worker").mkdir()
    (root / "worker/jobs.py").write_text("def run_jobs():\n    pass\n")
    assert codeintel.map_note(root).startswith("Project map: 34 source files")
    index = codeintel.build(root)
    assert "f1" in {s["name"] for s in index["files"]["api/app/mod1.py"]["symbols"]}


def test_the_code_tool_and_big_file_outline(monkeypatch):
    monkeypatch.setattr(config, "SANDBOX", "local")
    run = FakeRun()
    root = sandbox.host_root(run.wid)
    for rel, text in PROJECT.items():
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text(text)
    found = asyncio.run(codeintel.run_tool(run, {"action": "find", "name": "find_user"}))
    assert found["ok"] and "api/app/users.py:3" in found["text"]
    bad = asyncio.run(codeintel.run_tool(run, {"action": "jump"}))
    assert not bad["ok"]
    big = "\n".join("def f" + str(i) + "():\n    return " + str(i) + "\n" for i in range(200))
    (root / "big.py").write_text(big)
    read = asyncio.run(tools.read_file(run, {"path": "big.py"}))
    assert "big.py has 600 lines. Its parts: f0:1, f1:4" in read["text"]
    part = asyncio.run(tools.read_file(run, {"path": "big.py", "offset": 10, "limit": 5}))
    assert "Its parts" not in part["text"]


# ---------- writing helpers side by side ----------

def test_writing_helpers_with_separate_paths_run_together():
    run = type("R", (), {})()
    run.mode = "agent"
    run.stubbed = set()
    run.user = {"id": "u"}
    run.wid = "w0"
    run.local = False

    def task(cid, paths):
        return call(cid, "task", {"description": "part", "prompt": "build it", "agent": "general", "paths": paths})

    original = runs.agents.available
    runs.agents.available = lambda r: {"explore": {"tools": "read"}, "general": {"tools": "all"}}
    original_ro = runs.agents.read_only
    runs.agents.read_only = lambda d: d.get("tools") == "read"
    try:
        separate = [task("a", ["web/src/pages/shop"]), task("b", ["web/src/pages/account"]), task("c", ["api/app"])]
        assert [[c["id"] for c in group] for group in runs.parallel_groups(run, separate)] == [["a", "b", "c"]]
        clash = [task("a", ["web/src"]), task("b", ["web/src/pages/account"])]
        assert runs.parallel_groups(run, clash) == []
        unscoped = [task("a", []), task("b", [])]
        assert runs.parallel_groups(run, unscoped) == []
    finally:
        runs.agents.available = original
        runs.agents.read_only = original_ro
    assert runs.overlaps(["web/src"], ["web/src/pages"]) and not runs.overlaps(["web/src/a"], ["web/src/ab"])


def test_a_helper_writes_only_inside_its_paths(monkeypatch):
    monkeypatch.setattr(config, "SANDBOX", "local")
    run = FakeRun()
    scope = ["web/src/pages/shop"]
    assert runs.outside_scope(run, scope, "write_file", {"path": "web/src/pages/shop/List.jsx"}) == ""
    refused = runs.outside_scope(run, scope, "edit_file", {"path": "web/src/App.jsx"})
    assert "outside the paths this helper owns" in refused
    assert runs.outside_scope(run, scope, "read_file", {"path": "web/src/App.jsx"}) == ""
    assert runs.outside_scope(run, [], "write_file", {"path": "anything"}) == ""
