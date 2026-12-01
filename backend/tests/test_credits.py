"""Extra usage credits keep a paid plan working after its daily or weekly limit."""
import pytest

from app import db, plans, pricing


@pytest.fixture(autouse=True)
def ready():
    db.connect()


def paid_user(user_id):
    db.execute("DELETE FROM users WHERE id = ?", (user_id,))
    db.insert("users", {"id": user_id, "email": user_id + "@x.dev", "name": "P", "password_hash": "x", "is_admin": 0, "settings": "{}", "verified": 1, "created_at": db.now(), "plan": "pro", "plan_until": db.now() + 86400 * 10})
    return db.one_row("SELECT * FROM users WHERE id = ?", (user_id,))


def test_limit_blocks_without_credits_and_credits_unblock(monkeypatch):
    user = paid_user("u_cr1")
    cap = plans.caps(user)["day"]
    db.add_cost(user["id"], cap + 0.01)
    state = plans.limit_state(user)
    assert state["blocked"] == "day" and state["credits"] == 0
    assert "extra usage credits" in plans.blocked_message(state)
    plans.add_credits(user["id"], 10, "buy")
    state = plans.limit_state(user)
    assert state["blocked"] is None and state["on_credits"] and state["plan_blocked"] == "day"
    assert plans.plan_left(user) == 0
    assert abs(plans.money_left(user) - 10) < 1e-6
    assert not plans.over_budget(user)


def test_only_cost_beyond_the_plan_is_charged():
    user = paid_user("u_cr2")
    plans.add_credits(user["id"], 5, "buy")
    assert plans.charge_overflow(user, 1.0, 3.0) == 0
    assert abs(plans.charge_overflow(user, 4.5, 3.0) - 1.5) < 1e-9
    assert abs(plans.credit_balance(user["id"]) - 3.5) < 1e-9
    assert abs(plans.charge_overflow(user, 20, 0) - 3.5) < 1e-9
    assert plans.credit_balance(user["id"]) == 0


def test_user_can_turn_credits_off():
    user = paid_user("u_cr3")
    db.add_cost(user["id"], plans.caps(user)["day"] + 1)
    plans.add_credits(user["id"], 10, "buy")
    db.execute("UPDATE users SET settings = ? WHERE id = ?", ('{"use_credits": false}', user["id"]))
    user = db.one_row("SELECT * FROM users WHERE id = ?", (user["id"],))
    assert plans.limit_state(user)["blocked"] == "day"
    assert plans.money_left(user) == 0


def test_buying_credits_adds_balance():
    from app.routes import billing
    user = paid_user("u_cr4")
    payment = {"id": "pay_cr4", "user_id": user["id"], "plan": "credits", "period": "25", "amount": 25, "status": "created", "invoice_id": "x", "invoice_url": "", "created_at": db.now(), "paid_at": 0}
    db.insert("payments", payment)
    billing.activate(payment, user)
    assert plans.credit_balance(user["id"]) == 25
    assert db.one_row("SELECT status FROM payments WHERE id = ?", ("pay_cr4",))["status"] == "paid"
    assert plans.active_plan(db.one_row("SELECT * FROM users WHERE id = ?", (user["id"],))) == "pro"
