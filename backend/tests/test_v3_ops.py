"""Real-world operations: repeating work that continues one chat, the user's server reached only through secret
names, and narrow grants for unattended runs."""
import asyncio
import time
import types

from app import config, db, vault
from app.agent import integrations, ops, runs, sandbox
from app.routes import schedules
from tests.test_v3_reliability import make_user_and_chat


def test_every_parses_hours_and_names():
    assert ops.parse_every("3h") == ("interval", 3)
    assert ops.parse_every("every 6 hours") == ("interval", 6)
    assert ops.parse_every("1h") == ("hourly", 0)
    assert ops.parse_every("daily") == ("daily", 0)
    assert ops.parse_every("3 ساعت") == ("interval", 3)
    assert ops.parse_every("99h") is None


def test_interval_schedule_runs_every_n_hours_and_counts_down():
    user, chat = make_user_and_chat()
    row = schedules.create_row(user, {"name": "Improve", "prompt": "improve it", "every": "interval", "interval_hours": 3, "runs_left": 2, "chat_id": chat["id"]})
    assert abs(row["next_run"] - (time.time() + 3 * 3600)) < 5
    schedules.after_launch(row, chat["id"])
    row = db.one_row("SELECT * FROM schedules WHERE id = ?", (row["id"],))
    assert row["runs_left"] == 1 and row["enabled"] == 1
    schedules.after_launch(row, chat["id"])
    row = db.one_row("SELECT * FROM schedules WHERE id = ?", (row["id"],))
    assert row["runs_left"] == 0 and row["enabled"] == 0


def test_schedule_tool_continues_this_chat(monkeypatch):
    user, chat = make_user_and_chat()
    run = types.SimpleNamespace(user=user, chat=dict(chat, kind="code"), model={"key": "main:test"}, wid=chat["workspace_id"])
    done = asyncio.run(ops.schedule(run, {"action": "create", "prompt": "Review the project, make the most valuable improvement, test, commit.", "every": "3h", "times": 4, "grants": ["github_branch", "root"]}))
    assert done["ok"] and "every 3 hours" in done["text"] and "continues in this chat" in done["text"]
    row = db.one_row("SELECT * FROM schedules WHERE id = ?", (done["meta"]["schedule"],))
    assert row["chat_id"] == chat["id"] and row["workspace_id"] == chat["workspace_id"] and row["grants"] == "github_branch" and row["runs_left"] == 4


def test_unattended_grants_are_narrow():
    grants = {"github_branch"}
    assert not integrations.always_ask("github", {"action": "push", "branch": "forkwise/improve-1"}, grants)
    assert integrations.always_ask("github", {"action": "push", "branch": "main"}, grants)
    assert integrations.always_ask("github", {"action": "push", "branch": "forkwise/x"}, set())
    assert integrations.always_ask("github", {"action": "create_repo"}, grants)
    assert integrations.always_ask("server", {"action": "deploy"}, grants)
    assert not integrations.always_ask("server", {"action": "deploy"}, {"server"})
    assert not integrations.always_ask("server", {"action": "check"}, set())
    assert integrations.always_ask("schedule", {"action": "create"}, {"server", "github_branch"})


def test_server_commands_use_secret_names_and_outputs_hide_values(monkeypatch):
    monkeypatch.setattr(config, "SANDBOX", "local")
    user, chat = make_user_and_chat()
    for name, value in (("SERVER_HOST", "203.0.113.7"), ("SERVER_PASSWORD", "very-secret-pw-123")):
        db.insert("secrets", {"id": db.new_id("s_"), "user_id": user["id"], "name": name, "value_enc": vault.seal(value), "project_id": None, "created_at": db.now(), "updated_at": db.now()})
    run = types.SimpleNamespace(wid=chat["workspace_id"], changed=False)
    seen = {}

    async def fake_run(wid, command, timeout=120, limit=30000, **kw):
        seen.setdefault("commands", []).append(command)
        return {"code": 0, "output": "ok"}
    monkeypatch.setattr(sandbox, "run", fake_run)
    done = asyncio.run(ops.server(run, {"action": "deploy", "host_secret": "SERVER_HOST", "password_secret": "SERVER_PASSWORD", "folder": ".", "remote_path": "/opt/shop", "command": "cd /opt/shop && docker compose up -d"}))
    command = seen["commands"][0]
    assert done["ok"]
    assert "very-secret-pw-123" not in command and "203.0.113.7" not in command
    assert "$SERVER_PASSWORD" in command and "$SERVER_HOST" in command and "sshpass -e ssh" in command and "rsync -az" in command
    bad = asyncio.run(ops.server(run, {"action": "upload", "host_secret": "SERVER_HOST", "password_secret": "SERVER_PASSWORD", "remote_path": "/etc"}))
    assert not bad["ok"]
    missing = asyncio.run(ops.server(run, {"action": "check", "host_secret": "NOPE", "password_secret": "SERVER_PASSWORD"}))
    assert not missing["ok"] and "SERVER_HOST" in missing["text"]
    assert sandbox.hide_secrets("password is very-secret-pw-123", ["very-secret-pw-123"]) == "password is ***"


def test_launch_continues_the_same_chat_with_grants(monkeypatch):
    from app.agent import llm
    from tests.test_v3_reliability import answer, ensure_models
    ensure_models()
    monkeypatch.setattr(config, "SANDBOX", "local")
    user, chat = make_user_and_chat()
    db.update("chats", "id", chat["id"], {"model": "main:test"})

    async def fake_stream(model, messages, tools=None, **kwargs):
        return dict(answer("Run report: improved the header."), model_key=model["key"])
    monkeypatch.setattr(llm, "stream_chat", fake_stream)
    row = schedules.create_row(user, {"name": "Night work", "prompt": "Improve the site.", "every": "interval", "interval_hours": 3, "chat_id": chat["id"], "grants": "github_branch,server"})

    async def go():
        chat_id = schedules.launch(row)
        run = runs.RUNS[runs.ACTIVE[chat_id]]
        for _ in range(200):
            if run.done:
                break
            await asyncio.sleep(0.05)
        return chat_id, run
    chat_id, run = asyncio.run(go())
    assert chat_id == chat["id"] and run.unattended and run.grants == {"github_branch", "server"}
    texts = [r["content"] for r in db.all_rows("SELECT content FROM messages WHERE chat_id = ? AND role = 'user'", (chat["id"],))]
    assert any("scheduled task Night work" in text for text in texts)
