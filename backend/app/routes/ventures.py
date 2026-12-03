"""Forkwise Venture routes: the owner's side. Only the owner can approve a spend or a public step, and only here."""
from fastapi import Request, HTTPException
from pydantic import BaseModel

from app import db
from app.agent import venture
from app.routes import schedules
from app.routes.auth import current_user


def beta_user(request):
    user = current_user(request)
    if not venture.beta_access(user):
        raise HTTPException(status_code=404, detail="Not found.")
    return user


class NewVenture(BaseModel):
    name: str = ""
    idea: str = ""
    audience: str = ""
    budget_cents: int = 0
    currency: str = "USD"
    start: bool = True
    model: str = ""


class VentureChange(BaseModel):
    name: str = None
    idea: str = None
    budget_cents: int = None
    status: str = None


class Decision(BaseModel):
    approve: bool = False


class Autopilot(BaseModel):
    on: bool = True
    at_time: str = "09:00"
    tz_offset: int = 0
    model: str = ""


class EconomicsBody(BaseModel):
    price_cents: int = 0
    unit_cost_cents: int = 0
    fee_pct: float = 0
    acquisition_cents: int = 0
    fixed_monthly_cents: int = 0
    budget_cents: int = 0
    units_per_month: int = 0


class CopyBody(BaseModel):
    text: str = ""


class MetricBody(BaseModel):
    visitors: int = None
    leads: int = None
    orders: int = None
    revenue_cents: int = None
    refunds_cents: int = None
    note: str = ""


def mine(user, venture_id):
    row = venture.own(user["id"], venture_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Venture not found.")
    return row


def full(row):
    data = venture.public(row)
    items = db.all_rows("SELECT * FROM venture_log WHERE venture_id = ? ORDER BY created_at DESC LIMIT 120", (row["id"],))
    data["log"] = [venture.public_log(item) for item in items]
    data["waiting"] = [venture.public_log(item) for item in items if item["status"] == "pending"]
    data["stages"] = venture.STAGES
    data["report"] = venture.report(row)
    return data


def list_ventures(request: Request):
    user = beta_user(request)
    rows = db.all_rows("SELECT * FROM ventures WHERE user_id = ? ORDER BY updated_at DESC", (user["id"],))
    out = []
    for row in rows:
        item = venture.public(row)
        item["waiting"] = db.one_row("SELECT COUNT(*) AS n FROM venture_log WHERE venture_id = ? AND status = 'pending'", (row["id"],))["n"]
        out.append(item)
    return {"ventures": out, "stages": venture.STAGES}


def create_venture(body: NewVenture, request: Request):
    user = beta_user(request)
    try:
        row = venture.create(user["id"], body.name, body.idea, body.audience, body.budget_cents, body.currency)
    except ValueError as problem:
        raise HTTPException(status_code=400, detail=str(problem))
    chat_id = ""
    if body.start:
        chat_id = start_chat(user, row, venture.kickoff_prompt(row), body.model, "Venture: " + row["name"])
    data = full(row)
    data["chat_id"] = chat_id
    return data


def start_chat(user, row, prompt, model, title):
    fake = {"id": "venture-" + row["id"], "user_id": user["id"], "project_id": "", "model": model, "name": title, "prompt": prompt, "kind": "chat"}
    try:
        return schedules.launch(fake) or ""
    except Exception:
        return ""


def get_venture(venture_id: str, request: Request):
    user = beta_user(request)
    return full(mine(user, venture_id))


def change_venture(venture_id: str, body: VentureChange, request: Request):
    user = beta_user(request)
    row = mine(user, venture_id)
    values = {}
    if body.name is not None and body.name.strip():
        values["name"] = body.name.strip()[:80]
    if body.idea is not None and body.idea.strip():
        values["idea"] = body.idea.strip()[:2000]
    if body.budget_cents is not None:
        new_budget = venture.cents(body.budget_cents)
        committed = venture.money(row)["spent"]
        if new_budget < committed:
            raise HTTPException(status_code=400, detail="The budget cannot be lower than what is already approved to spend.")
        values["budget_cents"] = new_budget
    if body.status is not None:
        if body.status not in ("active", "paused", "closed"):
            raise HTTPException(status_code=400, detail="Status must be active, paused or closed.")
        values["status"] = body.status
        if body.status != "active" and row["schedule_id"]:
            db.update("schedules", "id", row["schedule_id"], {"enabled": 0})
    if values:
        values["updated_at"] = db.now()
        db.update("ventures", "id", venture_id, values)
        if "budget_cents" in values:
            venture.add_log(venture_id, user["id"], "note", "Budget set by the owner", str(values["budget_cents"]) + " cents")
    return full(mine(user, venture_id))


def delete_venture(venture_id: str, request: Request):
    user = beta_user(request)
    row = mine(user, venture_id)
    if row["schedule_id"]:
        db.execute("DELETE FROM schedules WHERE id = ? AND user_id = ?", (row["schedule_id"], user["id"]))
    db.execute("DELETE FROM venture_log WHERE venture_id = ?", (venture_id,))
    db.execute("DELETE FROM ventures WHERE id = ?", (venture_id,))
    return {"ok": True}


def decide(venture_id: str, item_id: str, body: Decision, request: Request):
    user = beta_user(request)
    row = mine(user, venture_id)
    try:
        venture.decide(row, item_id, body.approve)
    except ValueError as problem:
        raise HTTPException(status_code=400, detail=str(problem))
    return full(mine(user, venture_id))


def record_metric(venture_id: str, body: MetricBody, request: Request):
    user = beta_user(request)
    row = mine(user, venture_id)
    values = {key: getattr(body, key) for key in ("visitors", "leads", "orders", "revenue_cents", "refunds_cents") if getattr(body, key) is not None}
    try:
        venture.record_metric(row, values, body.note)
    except ValueError as problem:
        raise HTTPException(status_code=400, detail=str(problem))
    return full(mine(user, venture_id))


def work_now(venture_id: str, request: Request):
    """Start a work session for the current stage (a normal chat the owner can follow)."""
    user = beta_user(request)
    row = mine(user, venture_id)
    if row["status"] != "active":
        raise HTTPException(status_code=400, detail="This venture is " + row["status"] + ".")
    chat_id = start_chat(user, row, venture.kickoff_prompt(row), "", "Venture: " + row["name"])
    if chat_id == "":
        raise HTTPException(status_code=429, detail="Could not start now. Check your usage limit and that a model is set up.")
    return {"chat_id": chat_id}


def autopilot(venture_id: str, body: Autopilot, request: Request):
    """Weekly review that runs by itself, using the normal schedules. It can only propose, never spend."""
    user = beta_user(request)
    row = mine(user, venture_id)
    if not body.on:
        if row["schedule_id"]:
            db.update("schedules", "id", row["schedule_id"], {"enabled": 0})
        return full(mine(user, venture_id))
    at_time = schedules.clean_time(body.at_time)
    prompt = venture.weekly_prompt(row)
    existing = db.one_row("SELECT id FROM schedules WHERE id = ? AND user_id = ?", (row["schedule_id"], user["id"])) if row["schedule_id"] else None
    next_run = schedules.next_time("weekly", at_time, body.tz_offset, db.now())
    if existing:
        db.update("schedules", "id", existing["id"], {"prompt": prompt, "at_time": at_time, "tz_offset": body.tz_offset, "enabled": 1, "next_run": next_run, "model": body.model[:120]})
    else:
        count = db.one_row("SELECT COUNT(*) AS n FROM schedules WHERE user_id = ?", (user["id"],))["n"]
        if count >= 20:
            raise HTTPException(status_code=400, detail="You can have up to 20 schedules.")
        schedule_id = db.new_id("sch_")
        db.insert("schedules", {"id": schedule_id, "user_id": user["id"], "name": ("Weekly review: " + row["name"])[:80], "prompt": prompt, "kind": "chat", "project_id": None,
                                "model": body.model[:120], "every": "weekly", "at_time": at_time, "tz_offset": body.tz_offset, "enabled": 1, "next_run": next_run, "created_at": db.now()})
        db.update("ventures", "id", venture_id, {"schedule_id": schedule_id})
    venture.add_log(venture_id, user["id"], "note", "Weekly review switched on", "Every Monday at " + at_time + ". It can only propose; you decide.")
    return full(mine(user, venture_id))


def economics(body: EconomicsBody, request: Request):
    beta_user(request)
    return venture.economics(body.price_cents, body.unit_cost_cents, body.fee_pct, body.acquisition_cents, body.fixed_monthly_cents, body.budget_cents, body.units_per_month)


def check_copy(body: CopyBody, request: Request):
    beta_user(request)
    return venture.check_copy(body.text)


def beta_status(request: Request):
    return {"enabled": venture.beta_access(current_user(request)), "beta": True}


def register_routes(app):
    app.add_api_route("/api/ventures/beta", beta_status, methods=["GET"])
    app.add_api_route("/api/ventures", list_ventures, methods=["GET"])
    app.add_api_route("/api/ventures", create_venture, methods=["POST"])
    app.add_api_route("/api/ventures/economics", economics, methods=["POST"])
    app.add_api_route("/api/ventures/check-copy", check_copy, methods=["POST"])
    app.add_api_route("/api/ventures/{venture_id}", get_venture, methods=["GET"])
    app.add_api_route("/api/ventures/{venture_id}", change_venture, methods=["PATCH"])
    app.add_api_route("/api/ventures/{venture_id}", delete_venture, methods=["DELETE"])
    app.add_api_route("/api/ventures/{venture_id}/decide/{item_id}", decide, methods=["POST"])
    app.add_api_route("/api/ventures/{venture_id}/metrics", record_metric, methods=["POST"])
    app.add_api_route("/api/ventures/{venture_id}/work", work_now, methods=["POST"])
    app.add_api_route("/api/ventures/{venture_id}/autopilot", autopilot, methods=["POST"])
