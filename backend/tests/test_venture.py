"""Forkwise Venture: the rules that must hold whatever a model says. Budget, approvals, scorecard, economics,
copy checks, stage order and the weekly report are plain code, so they are tested as plain code."""
import asyncio
import json

import pytest
from fastapi.testclient import TestClient

from app import db
from app.agent import tools, venture
from app.main import app

client = TestClient(app)
HEAD = {"x-forkwise": "1"}


@pytest.fixture(autouse=True)
def beta_on(monkeypatch):
    """Venture is off by default; every test below runs as if the server had switched the beta on."""
    monkeypatch.setenv("VENTURE_BETA", "all")


def owner(email="owner@venture.io"):
    made = client.post("/api/auth/register", json={"email": email, "password": "password123"}, headers=HEAD)
    assert made.status_code == 200
    return made.json()["user"]["id"]


def good_scores():
    return {"demand": 8, "margin": 7, "reach": 7, "competition": 6, "effort": 7, "risk": 8}


def test_scorecard_needs_evidence_and_says_stop():
    strong = venture.scorecard(good_scores(), ["a", "b", "c"])
    assert strong["verdict"] == "go"
    thin = venture.scorecard(good_scores(), ["just my opinion"])
    assert thin["verdict"] == "test small" and any("evidence" in text for text in thin["reasons"])
    weak = venture.scorecard({"demand": 2, "margin": 8, "reach": 8, "competition": 8, "effort": 8, "risk": 8}, ["a", "b", "c"])
    assert weak["verdict"] != "go"
    junk = venture.scorecard({"demand": "lots"}, [])
    assert junk["verdict"] == "stop" and junk["score"] == 0


def test_economics_warns_when_each_sale_loses_money():
    good = venture.economics(2500, 900, 3, 400, 10000, 50000, 60)
    assert good["fees"] == 75 and good["margin"] == 1525 and good["profit_per_sale"] == 1125
    assert good["breakeven_units_per_month"] == 9 and good["units_to_recoup_budget"] == 45
    bad = venture.economics(1000, 900, 3, 500)
    assert any("loses money" in text or "more than the margin" in text for text in bad["warnings"])
    free = venture.economics(0, 100)
    assert free["margin_pct"] == 0.0 and free["warnings"]
    losing = venture.economics(1000, 400, 0, 100, 100000, 200000, 10)
    assert losing["runway_months"] is not None and any("every month" in text for text in losing["warnings"])


def test_copy_checker_blocks_fake_proof_and_promises():
    assert venture.check_copy("Hand poured candles, made in small batches.")["ok"]
    for bad in ("Thousands of happy customers love us", "Guaranteed income from day one", "Cures diabetes naturally", "As seen on TV", "درآمد تضمینی بدون ریسک"):
        checked = venture.check_copy(bad)
        assert checked["blocked"], bad
    assert venture.check_copy("Hurry, only 3 left!!")["issues"]


def test_agent_can_only_propose_and_budget_is_a_hard_wall():
    user_id = owner("budget@venture.io")
    row = venture.create(user_id, "Candles", "Soy candles for flats", "renters", 100000)
    with pytest.raises(ValueError):
        venture.propose(row, "spend", "Ads", "", 120000)
    first = venture.propose(row, "spend", "Test ads", "", 60000)
    assert venture.money(row)["left"] == 40000 and venture.money(row)["spent"] == 0
    with pytest.raises(ValueError):
        venture.propose(row, "spend", "More ads", "", 50000)
    with pytest.raises(ValueError):
        venture.propose(row, "note", "x")
    done = venture.decide(row, first, True)
    assert done["status"] == "approved" and venture.money(row)["spent"] == 60000
    with pytest.raises(ValueError):
        venture.decide(row, first, False)
    second = venture.propose(row, "spend", "Photos", "", 30000)
    venture.decide(row, second, False)
    assert venture.money(row)["left"] == 40000


def test_budget_is_rechecked_when_the_owner_approves():
    user_id = owner("recheck@venture.io")
    row = venture.create(user_id, "Tea", "Loose leaf tea", "", 10000)
    one = venture.propose(row, "spend", "A", "", 7000)
    db.execute("UPDATE ventures SET budget_cents = 5000 WHERE id = ?", (row["id"],))
    row = venture.own(user_id, row["id"])
    with pytest.raises(ValueError):
        venture.decide(row, one, True)


def test_public_text_is_checked_before_the_owner_sees_it():
    user_id = owner("copy@venture.io")
    row = venture.create(user_id, "Soap", "Handmade soap", "", 0)
    with pytest.raises(ValueError):
        venture.propose(row, "publish", "Launch post", "Join thousands of happy customers. Guaranteed results!")
    ok = venture.propose(row, "publish", "Launch post", "New batch of lavender soap, 12 bars, made this week.")
    assert db.one_row("SELECT status FROM venture_log WHERE id = ?", (ok,))["status"] == "pending"


def test_stages_cannot_be_skipped_and_stop_means_stop():
    user_id = owner("stages@venture.io")
    row = venture.create(user_id, "Bags", "Tote bags", "", 5000)
    with pytest.raises(ValueError):
        venture.set_stage(row, "build")
    with pytest.raises(ValueError):
        venture.set_stage(row, "nonsense")
    venture.record_score(row, {"demand": 1, "margin": 2, "reach": 2, "competition": 2, "effort": 5, "risk": 5}, ["a", "b", "c"])
    row = venture.own(user_id, row["id"])
    row = venture.set_stage(row, "offer")
    with pytest.raises(ValueError):
        venture.set_stage(row, "build")
    venture.record_score(row, good_scores(), ["a", "b", "c"])
    row = venture.own(user_id, row["id"])
    row = venture.set_stage(row, "build", "page first")
    assert row["stage"] == "build" and venture.get_plan(row)["stages"]["offer"]["status"] == "done"


def test_weekly_report_comes_from_numbers_not_from_a_model():
    user_id = owner("report@venture.io")
    row = venture.create(user_id, "Mugs", "Printed mugs", "", 100000)
    paid = venture.propose(row, "spend", "Ads", "", 40000)
    venture.decide(row, paid, True)
    venture.record_metric(row, {"visitors": 400, "orders": 2, "revenue_cents": 5000})
    venture.add_log(row["id"], user_id, "lesson", "Blue mugs sold, white did not", "")
    waiting = venture.propose(row, "outreach", "Email 5 cafes", "Hello, we make mugs and would love to show you samples.")
    row = venture.own(user_id, row["id"])
    data = venture.report(row)
    assert data["week"]["orders"] == 2 and data["week"]["revenue_cents"] == 5000
    assert data["spent_week"] == 40000 and data["net_week"] == -35000
    assert data["conversion_pct"] == 0.5
    assert data["waiting"][0]["id"] == waiting
    assert any("Blue mugs" in text for text in data["lessons"])
    text = venture.report_text(data)
    assert "Mugs" in text and "-350.00 USD" in text and "waiting" in text.lower()
    with pytest.raises(ValueError):
        venture.record_metric(row, {})


def test_no_orders_after_most_of_budget_is_flagged():
    user_id = owner("flag@venture.io")
    row = venture.create(user_id, "Pens", "Fancy pens", "", 10000)
    venture.decide(row, venture.propose(row, "spend", "Ads", "", 9000), True)
    flags = venture.report(venture.own(user_id, row["id"]))["flags"]
    assert any("no orders" in text.lower() for text in flags)


class FakeRun:
    def __init__(self, user_id):
        self.user = {"id": user_id}
        self.events = []

    def emit(self, kind, data):
        self.events.append((kind, data))


def test_agent_tool_round_trip_and_it_cannot_approve():
    user_id = owner("tool@venture.io")
    run = FakeRun(user_id)

    def call(**args):
        return asyncio.run(tools.venture_tool(run, args))

    made = call(action="new", name="Honey", idea="Raw honey from a family farm", budget_cents=50000)
    assert made["ok"] and "vn_" in made["text"]
    scored = call(action="score", venture="Honey", scores=good_scores(), evidence=["a", "b", "c"])
    assert json.loads(scored["text"])["verdict"] == "go"
    proposed = call(action="propose", venture="Honey", kind="spend", title="Jars", amount_cents=20000)
    assert proposed["ok"] and "NOT approved" in proposed["text"]
    over = call(action="propose", venture="Honey", kind="spend", title="Too much", amount_cents=90000)
    assert not over["ok"] or "more than the budget" in over["text"]
    shown = json.loads(call(action="show", venture="Honey")["text"])
    assert shown["money"]["spent"] == 0 and shown["money"]["waiting"] == 20000
    assert not tools.needs_approval("venture", {"action": "propose"})
    missing = call(action="show", venture="Nope")
    assert not missing["ok"]
    assert call(action="check_copy", text="Guaranteed income")["ok"]


def test_routes_owner_approves_and_others_cannot_see():
    first = owner("routes@venture.io")
    made = client.post("/api/ventures", json={"name": "Spices", "idea": "Persian saffron in small tins", "budget_cents": 50000, "start": False}, headers=HEAD)
    assert made.status_code == 200
    vid = made.json()["id"]
    row = venture.own(first, vid)
    request_id = venture.propose(row, "spend", "Tins", "", 10000)
    listed = client.get("/api/ventures").json()["ventures"]
    assert listed[0]["waiting"] == 1
    decided = client.post("/api/ventures/" + vid + "/decide/" + request_id, json={"approve": True}, headers=HEAD)
    assert decided.status_code == 200 and decided.json()["money"]["spent"] == 10000
    again = client.post("/api/ventures/" + vid + "/decide/" + request_id, json={"approve": True}, headers=HEAD)
    assert again.status_code == 400
    low = client.patch("/api/ventures/" + vid, json={"budget_cents": 5000}, headers=HEAD)
    assert low.status_code == 400
    metrics = client.post("/api/ventures/" + vid + "/metrics", json={"orders": 3, "revenue_cents": 9000}, headers=HEAD)
    assert metrics.json()["report"]["week"]["orders"] == 3
    auto = client.post("/api/ventures/" + vid + "/autopilot", json={"on": True, "tz_offset": 210}, headers=HEAD)
    assert auto.status_code == 200 and auto.json()["schedule_id"]
    sched = db.one_row("SELECT * FROM schedules WHERE id = ?", (auto.json()["schedule_id"],))
    assert sched["every"] == "weekly" and sched["enabled"] == 1 and "never spend" in sched["prompt"].lower()
    off = client.post("/api/ventures/" + vid + "/autopilot", json={"on": False}, headers=HEAD)
    assert db.one_row("SELECT enabled FROM schedules WHERE id = ?", (off.json()["schedule_id"],))["enabled"] == 0
    econ = client.post("/api/ventures/economics", json={"price_cents": 2000, "unit_cost_cents": 700}, headers=HEAD)
    assert econ.json()["margin"] == 1300
    copy = client.post("/api/ventures/check-copy", json={"text": "Guaranteed profit"}, headers=HEAD)
    assert copy.json()["blocked"]
    client.post("/api/auth/logout", headers=HEAD)
    other = TestClient(app)
    other.post("/api/auth/register", json={"email": "intruder@venture.io", "password": "password123"}, headers=HEAD)
    assert other.get("/api/ventures/" + vid).status_code == 404
    assert other.post("/api/ventures/" + vid + "/decide/" + request_id, json={"approve": True}, headers=HEAD).status_code == 404
    assert other.delete("/api/ventures/" + vid, headers=HEAD).status_code == 404


def test_close_pauses_the_weekly_review_and_delete_cleans_up():
    owner("close@venture.io")
    made = client.post("/api/ventures", json={"name": "Close me", "idea": "Test", "start": False}, headers=HEAD).json()
    vid = made["id"]
    auto = client.post("/api/ventures/" + vid + "/autopilot", json={"on": True}, headers=HEAD).json()
    sid = auto["schedule_id"]
    client.patch("/api/ventures/" + vid, json={"status": "closed"}, headers=HEAD)
    assert db.one_row("SELECT enabled FROM schedules WHERE id = ?", (sid,))["enabled"] == 0
    row = venture.own(db.one_row("SELECT user_id FROM ventures WHERE id = ?", (vid,))["user_id"], vid)
    with pytest.raises(ValueError):
        venture.propose(row, "spend", "x", "", 100)
    assert client.delete("/api/ventures/" + vid, headers=HEAD).status_code == 200
    assert db.one_row("SELECT id FROM schedules WHERE id = ?", (sid,)) is None
    assert db.one_row("SELECT id FROM venture_log WHERE venture_id = ?", (vid,)) is None


def test_venture_is_off_by_default(monkeypatch):
    monkeypatch.delenv("VENTURE_BETA", raising=False)
    monkeypatch.delenv("VENTURE_BETA_USERS", raising=False)
    owner("closed@venture.io")
    assert client.get("/api/ventures/beta").json()["enabled"] is False
    assert client.get("/api/ventures").status_code == 404
    assert client.post("/api/ventures", json={"name": "Spices", "idea": "Saffron tins", "budget_cents": 100, "start": False}, headers=HEAD).status_code == 404
    assert venture.beta_listed() is False


def test_named_testers_can_use_it(monkeypatch):
    monkeypatch.delenv("VENTURE_BETA", raising=False)
    monkeypatch.setenv("VENTURE_BETA_USERS", "tester@venture.io")
    assert venture.beta_access({"id": "u_1", "email": "Tester@Venture.io"}) is True
    assert venture.beta_access({"id": "u_2", "email": "someone@else.io"}) is False
    assert venture.beta_access(None) is False
    assert venture.beta_listed() is True


def test_the_agent_tool_refuses_when_the_beta_is_off(monkeypatch):
    monkeypatch.delenv("VENTURE_BETA", raising=False)
    monkeypatch.delenv("VENTURE_BETA_USERS", raising=False)

    class Run:
        user = {"id": "u_x", "email": "x@venture.io"}

    outcome = asyncio.run(tools.venture_tool(Run(), {"action": "list"}))
    assert "private beta" in json.dumps(outcome)
