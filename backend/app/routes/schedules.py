import asyncio
import time
import traceback
from fastapi import Request, HTTPException
from pydantic import BaseModel
from app import providers, db, config, plans
from app.routes.auth import current_user
from app.agent import runs

EVERY = ["hourly", "interval", "daily", "weekdays", "weekly"]
KINDS = ["chat", "code", "design", "studio"]
# What an unattended run may do without asking, because the user approved it when the schedule was made:
# push to a branch that is not the default branch and open a pull request; change their server.
GRANTS = ["github_branch", "server"]


class ScheduleBody(BaseModel):
    name: str = ""
    prompt: str = ""
    kind: str = "code"
    project_id: str = ""
    model: str = ""
    every: str = "daily"
    at_time: str = "09:00"
    tz_offset: int = 0
    enabled: bool = True
    interval_hours: int = 0
    runs: int = 0


class ScheduleChange(BaseModel):
    name: str = None
    prompt: str = None
    kind: str = None
    project_id: str = None
    model: str = None
    every: str = None
    at_time: str = None
    tz_offset: int = None
    enabled: bool = None
    interval_hours: int = None


def clean_time(value):
    parts = str(value or "09:00").split(":")
    try:
        hour = int(parts[0])
        minute = int(parts[1]) if len(parts) > 1 else 0
    except ValueError:
        return "09:00"
    hour = max(0, min(hour, 23))
    minute = max(0, min(minute, 59))
    return str(hour).rjust(2, "0") + ":" + str(minute).rjust(2, "0")


def next_time(every, at_time, tz_offset, after, interval_hours=0):
    if every == "interval" and int(interval_hours or 0) >= 1:
        return after + int(interval_hours) * 3600
    hour = int(at_time.split(":")[0])
    minute = int(at_time.split(":")[1])
    shift = max(-840, min(tz_offset, 840)) * 60
    local = after + shift
    if every == "hourly":
        base = local - (local % 3600) + minute * 60
        if base <= local:
            base = base + 3600
        return base - shift
    day_start = local - (local % 86400)
    candidate = day_start + hour * 3600 + minute * 60
    if candidate <= local:
        candidate = candidate + 86400
    if every == "weekdays":
        while time.gmtime(candidate).tm_wday > 4:
            candidate = candidate + 86400
    if every == "weekly":
        while time.gmtime(candidate).tm_wday != 0:
            candidate = candidate + 86400
    return candidate - shift


def public_schedule(row):
    return {
        "id": row["id"],
        "name": row["name"],
        "prompt": row["prompt"],
        "kind": row["kind"],
        "project_id": row["project_id"] or "",
        "model": row["model"],
        "every": row["every"],
        "at_time": row["at_time"],
        "tz_offset": row["tz_offset"],
        "enabled": bool(row["enabled"]),
        "last_run": row["last_run"],
        "next_run": row["next_run"] if row["enabled"] else 0,
        "last_chat": row["last_chat"],
        "interval_hours": row["interval_hours"] if "interval_hours" in row.keys() else 0,
        "runs_left": row["runs_left"] if "runs_left" in row.keys() else -1,
        "chat_id": row["chat_id"] if "chat_id" in row.keys() else "",
        "grants": [item for item in str(row["grants"] if "grants" in row.keys() else "").split(",") if item],
        "every_text": describe_every(row),
    }


def describe_every(row):
    every = row["every"]
    if every == "interval":
        return "every " + str(row["interval_hours"]) + " hours"
    if every == "hourly":
        return "every hour"
    return every + " at " + row["at_time"]


def create_row(user, values):
    """Inserts a schedule from clean values and returns it as a row dict. Used by the page and by the agent."""
    every = values.get("every") if values.get("every") in EVERY else "daily"
    hours = max(0, min(int(values.get("interval_hours") or 0), 48))
    if every == "interval" and hours < 1:
        every = "daily"
    at_time = clean_time(values.get("at_time"))
    tz_offset = int(values.get("tz_offset") or 0)
    schedule_id = db.new_id("sch_")
    db.insert("schedules", {
        "id": schedule_id,
        "user_id": user["id"],
        "name": (str(values.get("name") or "").strip() or str(values.get("prompt") or "")[:40])[:80],
        "prompt": str(values.get("prompt") or "")[:8000],
        "kind": values.get("kind") if values.get("kind") in KINDS else "code",
        "project_id": values.get("project_id") or None,
        "model": str(values.get("model") or "")[:120],
        "every": every,
        "at_time": at_time,
        "tz_offset": tz_offset,
        "enabled": 1,
        "next_run": next_time(every, at_time, tz_offset, db.now(), hours),
        "created_at": db.now(),
        "interval_hours": hours,
        "runs_left": int(values.get("runs_left") if values.get("runs_left") is not None else -1),
        "chat_id": str(values.get("chat_id") or ""),
        "workspace_id": str(values.get("workspace_id") or ""),
        "grants": ",".join(item for item in str(values.get("grants") or "").split(",") if item in GRANTS),
    })
    return db.one_row("SELECT * FROM schedules WHERE id = ?", (schedule_id,))


def own_schedule(user, schedule_id):
    row = db.one_row("SELECT * FROM schedules WHERE id = ? AND user_id = ?", (schedule_id, user["id"]))
    if row is None:
        raise HTTPException(status_code=404, detail="Schedule not found.")
    return row


def check_project(user, project_id):
    if not project_id:
        return None
    project = db.one_row("SELECT id FROM projects WHERE id = ? AND user_id = ?", (project_id, user["id"]))
    if project is None:
        raise HTTPException(status_code=404, detail="Project not found.")
    return project["id"]


def list_schedules(request: Request):
    user = current_user(request)
    rows = db.all_rows("SELECT * FROM schedules WHERE user_id = ? ORDER BY created_at DESC", (user["id"],))
    return {"schedules": [public_schedule(row) for row in rows]}


def create_schedule(body: ScheduleBody, request: Request):
    user = current_user(request)
    prompt = body.prompt.strip()
    if prompt == "":
        raise HTTPException(status_code=400, detail="Write what Forkwise should do.")
    count = db.one_row("SELECT COUNT(*) AS n FROM schedules WHERE user_id = ?", (user["id"],))["n"]
    if count >= 20:
        raise HTTPException(status_code=400, detail="You can have up to 20 schedules.")
    row = create_row(user, {"name": body.name, "prompt": prompt, "kind": body.kind, "project_id": check_project(user, body.project_id), "model": body.model,
                            "every": body.every, "interval_hours": body.interval_hours, "at_time": body.at_time, "tz_offset": body.tz_offset,
                            "runs_left": body.runs if body.runs > 0 else -1})
    if not body.enabled:
        db.update("schedules", "id", row["id"], {"enabled": 0})
        row = db.one_row("SELECT * FROM schedules WHERE id = ?", (row["id"],))
    return {"schedule": public_schedule(row)}


def change_schedule(schedule_id: str, body: ScheduleChange, request: Request):
    user = current_user(request)
    row = own_schedule(user, schedule_id)
    values = {}
    if body.name is not None:
        values["name"] = body.name.strip()[:80] or row["name"]
    if body.prompt is not None and body.prompt.strip():
        values["prompt"] = body.prompt.strip()[:8000]
    if body.kind is not None and body.kind in KINDS:
        values["kind"] = body.kind
    if body.project_id is not None:
        values["project_id"] = check_project(user, body.project_id)
    if body.model is not None:
        values["model"] = body.model[:120]
    if body.every is not None and body.every in EVERY:
        values["every"] = body.every
    if body.at_time is not None:
        values["at_time"] = clean_time(body.at_time)
    if body.tz_offset is not None:
        values["tz_offset"] = body.tz_offset
    if body.enabled is not None:
        values["enabled"] = 1 if body.enabled else 0
    if body.interval_hours is not None:
        values["interval_hours"] = max(0, min(int(body.interval_hours), 48))
    if values:
        merged = dict(row)
        merged.update(values)
        values["next_run"] = next_time(merged["every"], merged["at_time"], merged["tz_offset"], db.now(), merged.get("interval_hours") or 0)
        db.update("schedules", "id", schedule_id, values)
    return {"schedule": public_schedule(db.one_row("SELECT * FROM schedules WHERE id = ?", (schedule_id,)))}


def delete_schedule(schedule_id: str, request: Request):
    user = current_user(request)
    own_schedule(user, schedule_id)
    db.execute("DELETE FROM schedules WHERE id = ?", (schedule_id,))
    return {"ok": True}


def has_room(user):
    return not plans.over_budget(user)


def launch(row):
    user = db.one_row("SELECT * FROM users WHERE id = ?", (row["user_id"],))
    if user is None:
        return ""
    if not has_room(user):
        return ""
    grants = set(item for item in str(row["grants"] or "").split(",") if item)
    note = ("\n\n(This is scheduled task " + row["name"] + ". Nobody is watching right now, so decide things yourself, finish what you start, "
            "and end with a short report: what you changed, how you checked it, what is next.)")
    if row["chat_id"]:
        # Continue the same thread: the user wakes up to one chat with every run's report in it.
        chat = db.one_row("SELECT * FROM chats WHERE id = ? AND user_id = ?", (row["chat_id"], user["id"]))
        if chat is None:
            db.update("schedules", "id", row["id"], {"enabled": 0})
            return ""
        if runs.ACTIVE.get(chat["id"]):
            return ""
        project = db.one_row("SELECT * FROM projects WHERE id = ?", (chat["project_id"],)) if chat["project_id"] else None
        try:
            run, message_id = runs.start(chat, user, project, row["prompt"] + note, {"scheduled": row["id"]})
        except runs.AdmissionError:
            return ""  # at the concurrency cap: skip this firing, like an over-budget user
        run.unattended = True
        run.grants = grants
        return chat["id"]
    project = None
    workspace_id = row["workspace_id"] or db.new_id("w")
    project_id = None
    if row["project_id"]:
        project = db.one_row("SELECT * FROM projects WHERE id = ? AND user_id = ?", (row["project_id"], user["id"]))
        if project:
            workspace_id = project["workspace_id"]
            project_id = project["id"]
    model = providers.find(user["id"], row["model"] or db.load_json(user["settings"], {}).get("model") or "")
    if model is None:
        return ""
    if runs.admission_error(user, model) is not None:
        return ""  # at the concurrency cap: skip without leaving an empty chat behind
    chat_id = db.new_id("c_")
    created = db.now()
    db.insert("chats", {"id": chat_id, "user_id": user["id"], "project_id": project_id, "title": row["name"], "model": model["key"], "mode": "auto", "kind": row["kind"], "workspace_id": workspace_id, "created_at": created, "updated_at": created})
    chat = db.one_row("SELECT * FROM chats WHERE id = ?", (chat_id,))
    try:
        run, message_id = runs.start(chat, user, project, row["prompt"] + note, {"scheduled": row["id"]})
    except runs.AdmissionError:
        return ""  # lost a race for the last slot after the pre-check above
    run.unattended = True
    run.grants = grants
    return chat_id


def after_launch(row, chat_id):
    values = {"last_run": db.now(), "next_run": next_time(row["every"], row["at_time"], row["tz_offset"], db.now(), row["interval_hours"])}
    if chat_id:
        values["last_chat"] = chat_id
        if row["runs_left"] > 0:
            values["runs_left"] = row["runs_left"] - 1
            if values["runs_left"] == 0:
                values["enabled"] = 0
    db.update("schedules", "id", row["id"], values)


async def loop():
    while True:
        await asyncio.sleep(30)
        try:
            due = db.all_rows("SELECT * FROM schedules WHERE enabled = 1 AND next_run <= ?", (db.now(),))
            for row in due:
                chat_id = ""
                try:
                    chat_id = launch(row)
                except Exception:
                    traceback.print_exc()
                after_launch(row, chat_id)
        except Exception:
            traceback.print_exc()


async def run_now(schedule_id: str, request: Request):
    user = current_user(request)
    row = own_schedule(user, schedule_id)
    chat_id = launch(row)
    if chat_id == "":
        raise HTTPException(status_code=429, detail="Could not start now. Check your usage limit and that a model is set up.")
    after_launch(row, chat_id)
    return {"chat_id": chat_id}


def register_routes(app):
    app.add_api_route("/api/schedules", list_schedules, methods=["GET"])
    app.add_api_route("/api/schedules", create_schedule, methods=["POST"])
    app.add_api_route("/api/schedules/{schedule_id}", change_schedule, methods=["PATCH"])
    app.add_api_route("/api/schedules/{schedule_id}", delete_schedule, methods=["DELETE"])
    app.add_api_route("/api/schedules/{schedule_id}/run", run_now, methods=["POST"])
