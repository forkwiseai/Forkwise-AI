"""Forkwise Venture: run a small business with agents, with the person as the owner.

The agents do the work (research, build, sell, support). This module is the part that must NOT depend on a model's
mood: the budget ledger, the approval rules, the idea scorecard, the unit economics, the copy checker and the weekly
report are plain code over plain numbers, so an agent cannot talk its way past them.

Three rules are enforced here and nowhere else can undo them:
  1. An agent can only PROPOSE spending or any public / legal step. Only the owner approves (through the route).
  2. Nothing can be proposed above the money that is left in the budget.
  3. Marketing copy with fake proof or invented promises is flagged before it is used.
Amounts are whole minor units (cents), never floats."""
import json
import re
import time

from app import config, db

def beta_access(user):
    """Venture is a private beta. Off for everyone unless the server turns it on: VENTURE_BETA=all, or
    VENTURE_BETA_USERS=a@b.com,u_123 for named testers."""
    mode = config.text("VENTURE_BETA", "off").strip().lower()
    if mode in ["all", "on", "1", "true", "yes"]:
        return True
    allowed = [item.strip().lower() for item in config.text("VENTURE_BETA_USERS", "").split(",") if item.strip()]
    if not allowed or not user:
        return False
    return str(user.get("email") or "").lower() in allowed or str(user.get("id") or "").lower() in allowed


def beta_listed():
    """True when anybody at all may see Venture, so its skill is worth listing to the agent."""
    return config.text("VENTURE_BETA", "off").strip().lower() in ["all", "on", "1", "true", "yes"] or config.text("VENTURE_BETA_USERS", "").strip() != ""


STAGES = [
    {"key": "validate", "title": "Validate", "role": "Researcher",
     "goal": "Prove people want this before anything is built: who exactly, what they pay for today, who competes.",
     "deliver": ["customer profile", "3+ real competitors with prices", "demand evidence (searches, forums, listings)", "idea scorecard"],
     "gate": "Scorecard says go or test small, and the owner agrees."},
    {"key": "offer", "title": "Offer", "role": "Strategist",
     "goal": "Decide exactly what is sold, to whom, at what price, and whether the maths works.",
     "deliver": ["one-sentence offer", "price and unit economics", "first 10 customers plan"],
     "gate": "Unit economics are positive and the budget covers the test."},
    {"key": "build", "title": "Build", "role": "Builder",
     "goal": "Make the smallest real thing that can take an order: page, product sheet, shop, forms, assets.",
     "deliver": ["landing page or shop", "product or service description", "order and contact path"],
     "gate": "Everything public is checked for honesty and approved by the owner."},
    {"key": "launch", "title": "Launch", "role": "Seller",
     "goal": "Reach the first real customers through two or three channels, with honest copy.",
     "deliver": ["channel plan", "post and message drafts", "outreach list (people who can say no)"],
     "gate": "Every message that leaves the building is approved by the owner."},
    {"key": "operate", "title": "Operate", "role": "Support and Ops",
     "goal": "Answer customers, log orders, keep promises, record numbers every week.",
     "deliver": ["support answers", "order log", "weekly numbers"],
     "gate": "Weekly review is done and the owner has seen it."},
    {"key": "grow", "title": "Grow or stop", "role": "Strategist",
     "goal": "Read the numbers honestly: double down on what sells, cut what does not, or stop.",
     "deliver": ["what worked", "what did not", "next experiment or a stop decision"],
     "gate": "The owner chooses: grow, change, or stop."},
]
STAGE_KEYS = [item["key"] for item in STAGES]

# Anything in this list leaves the building or binds the owner, so it always waits for the owner.
ALWAYS_APPROVE = ["spend", "publish", "outreach", "legal", "account", "contract", "price", "refund"]
KINDS = ["spend", "publish", "outreach", "legal", "account", "contract", "price", "refund", "note", "lesson", "metric", "work", "stage"]
MAX_PER_USER = 12
MAX_LOG = 400


def cents(value):
    try:
        return max(0, int(round(float(value))))
    except (TypeError, ValueError):
        return 0


def stage_info(key):
    for item in STAGES:
        if item["key"] == key:
            return item
    return STAGES[0]


# ── idea scorecard ────────────────────────────────────────────────────────────

WEIGHTS = {"demand": 3.0, "margin": 2.5, "reach": 1.5, "competition": 1.5, "effort": 1.0, "risk": 0.5}


def scorecard(scores, evidence):
    """scores: 0-10 for demand, margin, reach, competition (10 = easy), effort (10 = easy), risk (10 = safe).
    evidence: list of short strings the agent actually found. No evidence caps the verdict at "test small"."""
    clean = {}
    missing = []
    for key in WEIGHTS:
        try:
            clean[key] = max(0.0, min(10.0, float(scores.get(key))))
        except (TypeError, ValueError):
            clean[key] = 0.0
            missing.append(key)
    total = sum(clean[key] * WEIGHTS[key] for key in WEIGHTS) / sum(WEIGHTS.values())
    proof = [str(item).strip()[:200] for item in (evidence or []) if str(item).strip()]
    reasons = []
    verdict = "stop"
    if total >= 7.0:
        verdict = "go"
    elif total >= 5.0:
        verdict = "test small"
    if clean["demand"] < 4:
        verdict = "stop" if verdict == "go" else verdict
        reasons.append("Demand is low: do not build before real people show interest.")
    if clean["margin"] < 3:
        reasons.append("Margin is too thin: most sales would lose money after costs.")
        if verdict == "go":
            verdict = "test small"
    if len(proof) < 3:
        reasons.append("Fewer than 3 pieces of evidence: this is an opinion, not a finding. Capped at test small.")
        if verdict == "go":
            verdict = "test small"
    if missing:
        reasons.append("Not scored: " + ", ".join(missing) + ".")
    weakest = sorted(clean, key=lambda key: clean[key])[:2]
    return {"score": round(total, 1), "verdict": verdict, "scores": clean, "evidence": proof, "weakest": weakest, "reasons": reasons}


# ── unit economics ────────────────────────────────────────────────────────────

def economics(price, unit_cost, fee_pct=0.0, acquisition=0, fixed_monthly=0, budget=0, units_per_month=0):
    """All money in cents. fee_pct is the payment/market fee (e.g. 2.9). acquisition is the ad or outreach cost per sale."""
    price, unit_cost, acquisition = cents(price), cents(unit_cost), cents(acquisition)
    fixed_monthly, budget = cents(fixed_monthly), cents(budget)
    try:
        fee = max(0.0, min(60.0, float(fee_pct)))
    except (TypeError, ValueError):
        fee = 0.0
    fees = int(round(price * fee / 100.0))
    margin = price - unit_cost - fees
    after_ads = margin - acquisition
    out = {"price": price, "unit_cost": unit_cost, "fees": fees, "margin": margin, "margin_pct": round(100.0 * margin / price, 1) if price else 0.0,
           "acquisition": acquisition, "profit_per_sale": after_ads, "warnings": []}
    if price <= 0:
        out["warnings"].append("Price is zero: nothing can be earned.")
    if margin <= 0:
        out["warnings"].append("Every sale loses money before advertising. Raise the price or cut the cost.")
    elif after_ads <= 0:
        out["warnings"].append("Getting one customer costs more than the margin on that sale. Do not scale this.")
    if price and margin / price < 0.3 and margin > 0:
        out["warnings"].append("Margin is under 30 percent: little room for mistakes, returns or discounts.")
    breakeven = None
    if after_ads > 0 and fixed_monthly > 0:
        breakeven = -(-fixed_monthly // after_ads)
    out["breakeven_units_per_month"] = breakeven
    recoup = None
    if after_ads > 0 and budget > 0:
        recoup = -(-budget // after_ads)
    out["units_to_recoup_budget"] = recoup
    plan = cents(units_per_month)
    if plan:
        monthly = plan * after_ads - fixed_monthly
        out["monthly_profit_at_plan"] = monthly
        if monthly < 0 and budget > 0:
            out["runway_months"] = round(budget / float(-monthly), 1)
        else:
            out["runway_months"] = None
        if monthly < 0:
            out["warnings"].append("At the planned volume the business loses money every month.")
    return out


# ── copy checker ──────────────────────────────────────────────────────────────

RULES = [
    ("fake_proof", "high", r"\b(thousands|millions|hundreds) of (happy|satisfied) (customers|clients|users)\b", "Claims a customer base. Say only what is true today."),
    ("fake_proof", "high", r"\b(as seen (on|in)|featured (on|in)|trusted by)\b", "Press or partner badges need proof the owner can show."),
    ("fake_proof", "high", r"\b(testimonial|review)s?\b.{0,40}\b(placeholder|sample|lorem|john d|jane d)\b", "Invented testimonials are fraud. Use real ones or none."),
    ("income", "high", r"\b(guaranteed?|assured) (income|profit|returns?|results?|money)\b", "No one can guarantee income or results."),
    ("income", "high", r"\b(get rich|make \$?\d[\d,]*( a| per| every) (day|week|month)|passive income)\b", "Income promises mislead and break advertising rules."),
    ("risk", "medium", r"\brisk[- ]free\b|\bno risk\b|\b100% (safe|secure|effective|natural)\b", "Absolute safety claims need evidence; say what is actually covered."),
    ("health", "high", r"\b(cures?|treats?|heals?|prevents?|reverses?)\b.{0,40}\b(cancer|diabetes|covid|arthritis|depression|anxiety|disease)\b", "Medical cure claims are illegal for most products."),
    ("urgency", "medium", r"\b(only \d+ left|last chance|ends (tonight|today|in \d+ (minutes|hours))|hurry)\b", "Fake scarcity or deadlines are deceptive unless they are real."),
    ("spam", "medium", r"\b(dear (friend|sir|madam)|click here now|act now|buy now!!+)\b", "Reads like spam; will hurt delivery and trust."),
    ("impersonation", "high", r"\b(official (partner|distributor|store) of|authorized (dealer|reseller) of|endorsed by)\b", "Do not claim a relationship you cannot document."),
    ("ranking", "medium", r"\b(#1|number one|best in the world|world'?s best|top[- ]rated)\b", "Superlatives need a named source; otherwise drop them."),
    ("fa_income", "high", r"(درآمد|سود)\s*(تضمینی|قطعی)|بدون\s*(هیچ\s*)?ریسک|ثروتمند\s*شو", "Persian income or no-risk promises: same problem, remove."),
]


def check_copy(text):
    text = str(text or "")[:20000]
    issues = []
    for code, level, pattern, advice in RULES:
        found = re.search(pattern, text, re.I | re.S)
        if found:
            issues.append({"code": code, "level": level, "found": text[max(0, found.start()):found.end()][:80], "fix": advice})
    exclaim = len(re.findall(r"!{2,}", text))
    if exclaim >= 2:
        issues.append({"code": "shouting", "level": "low", "found": "!!", "fix": "Repeated exclamation marks lower trust."})
    high = [item for item in issues if item["level"] == "high"]
    return {"ok": len(high) == 0, "blocked": len(high) > 0, "issues": issues}


# ── storage ───────────────────────────────────────────────────────────────────

def new_plan():
    return {"stages": {item["key"]: {"status": "todo", "notes": ""} for item in STAGES}, "offer": "", "audience": "", "verdict": None, "economics": None, "next": []}


def get_plan(row):
    plan = db.load_json(row["plan"], None) or {}
    base = new_plan()
    for key, value in plan.items():
        base[key] = value
    for key in STAGE_KEYS:
        base["stages"].setdefault(key, {"status": "todo", "notes": ""})
    return base


def own(user_id, venture_id):
    return db.one_row("SELECT * FROM ventures WHERE id = ? AND user_id = ?", (venture_id, user_id))


def find(user_id, ref):
    """Accept an id, or a name (case-insensitive prefix) so an agent can say 'my candle shop'."""
    ref = str(ref or "").strip()
    if not ref:
        rows = db.all_rows("SELECT * FROM ventures WHERE user_id = ? AND status = 'active' ORDER BY updated_at DESC", (user_id,))
        return rows[0] if len(rows) == 1 else None
    row = own(user_id, ref)
    if row:
        return row
    for item in db.all_rows("SELECT * FROM ventures WHERE user_id = ? ORDER BY updated_at DESC", (user_id,)):
        if item["name"].lower().startswith(ref.lower()):
            return item
    return None


def create(user_id, name, idea, audience="", budget=0, currency="USD"):
    name = str(name or "").strip()[:80]
    idea = str(idea or "").strip()[:2000]
    if not name or not idea:
        raise ValueError("A venture needs a name and an idea.")
    count = db.one_row("SELECT COUNT(*) AS n FROM ventures WHERE user_id = ?", (user_id,))["n"]
    if count >= MAX_PER_USER:
        raise ValueError("You can run up to " + str(MAX_PER_USER) + " ventures. Close one first.")
    plan = new_plan()
    plan["audience"] = str(audience or "")[:300]
    venture_id = db.new_id("vn_")
    stamp = db.now()
    db.insert("ventures", {"id": venture_id, "user_id": user_id, "name": name, "idea": idea, "currency": str(currency or "USD").upper()[:6],
                           "budget_cents": cents(budget), "stage": "validate", "status": "active", "plan": json.dumps(plan), "schedule_id": "",
                           "created_at": stamp, "updated_at": stamp})
    add_log(venture_id, user_id, "stage", "Venture created", "Stage 1 of 6: Validate. Nothing is built or spent until the idea has evidence.")
    return own(user_id, venture_id)


def add_log(venture_id, user_id, kind, title, detail="", amount=0, status="done"):
    kind = kind if kind in KINDS else "note"
    item_id = db.new_id("vl_")
    db.insert("venture_log", {"id": item_id, "venture_id": venture_id, "user_id": user_id, "kind": kind, "title": str(title)[:200], "detail": str(detail)[:6000],
                              "amount_cents": cents(amount), "status": status, "created_at": db.now(), "decided_at": 0})
    db.execute("UPDATE ventures SET updated_at = ? WHERE id = ?", (db.now(), venture_id))
    old = db.all_rows("SELECT id FROM venture_log WHERE venture_id = ? ORDER BY created_at DESC", (venture_id,))
    for extra in old[MAX_LOG:]:
        db.execute("DELETE FROM venture_log WHERE id = ?", (extra["id"],))
    return item_id


def money(row):
    """budget, approved spend, still waiting, left. Left never counts rejected items."""
    approved = db.one_row("SELECT COALESCE(SUM(amount_cents), 0) AS n FROM venture_log WHERE venture_id = ? AND kind = 'spend' AND status = 'approved'", (row["id"],))["n"]
    waiting = db.one_row("SELECT COALESCE(SUM(amount_cents), 0) AS n FROM venture_log WHERE venture_id = ? AND kind = 'spend' AND status = 'pending'", (row["id"],))["n"]
    budget = row["budget_cents"]
    return {"budget": budget, "spent": approved, "waiting": waiting, "left": max(0, budget - approved - waiting), "free": max(0, budget - approved)}


def propose(row, kind, title, detail="", amount=0):
    """The only way an agent can ask to spend or go public. Always lands as pending."""
    if kind not in ALWAYS_APPROVE:
        raise ValueError("Use log for notes. Proposals are for: " + ", ".join(ALWAYS_APPROVE) + ".")
    if row["status"] != "active":
        raise ValueError("This venture is " + row["status"] + ". Ask the owner to reopen it.")
    amount = cents(amount)
    if kind == "spend":
        if amount <= 0:
            raise ValueError("A spend proposal needs an amount in cents.")
        left = money(row)["left"]
        if amount > left:
            raise ValueError("That is more than the budget that is left (" + str(left) + " cents). Propose less or ask the owner to raise the budget.")
    if kind in ("publish", "outreach"):
        verdict = check_copy(detail + " " + title)
        if verdict["blocked"]:
            first = verdict["issues"][0]
            raise ValueError("Blocked before it reaches the owner: " + first["fix"] + " (found: " + first["found"] + ")")
    return add_log(row["id"], row["user_id"], kind, title, detail, amount, "pending")


def decide(row, item_id, approve):
    """Called by the owner's route only. Re-checks the budget at the moment of approval."""
    item = db.one_row("SELECT * FROM venture_log WHERE id = ? AND venture_id = ?", (item_id, row["id"]))
    if item is None:
        raise ValueError("No such request.")
    if item["status"] != "pending":
        raise ValueError("This request was already decided.")
    if approve and item["kind"] == "spend":
        if item["amount_cents"] > money(row)["free"]:
            raise ValueError("The budget no longer covers this. Raise the budget first.")
    db.update("venture_log", "id", item_id, {"status": "approved" if approve else "rejected", "decided_at": db.now()})
    db.execute("UPDATE ventures SET updated_at = ? WHERE id = ?", (db.now(), row["id"]))
    return db.one_row("SELECT * FROM venture_log WHERE id = ?", (item_id,))


def set_stage(row, key, note=""):
    if key not in STAGE_KEYS:
        raise ValueError("Stage must be one of: " + ", ".join(STAGE_KEYS) + ".")
    plan = get_plan(row)
    order = STAGE_KEYS.index(key)
    current = STAGE_KEYS.index(row["stage"])
    if order > current + 1:
        raise ValueError("Do not skip stages. You are at " + row["stage"] + "; finish it first.")
    if key in ("build", "launch") and order > current:
        verdict = plan.get("verdict") or {}
        if verdict.get("verdict") not in ("go", "test small"):
            raise ValueError("The idea has no passing scorecard yet. Run score first. A verdict of stop means stop.")
    for index, item in enumerate(STAGE_KEYS):
        state = plan["stages"][item]
        if index < order:
            state["status"] = "done"
        elif index == order:
            state["status"] = "doing"
            if note:
                state["notes"] = str(note)[:600]
        elif state["status"] != "done":
            state["status"] = "todo"
    db.execute("UPDATE ventures SET stage = ?, plan = ?, updated_at = ? WHERE id = ?", (key, json.dumps(plan), db.now(), row["id"]))
    add_log(row["id"], row["user_id"], "stage", "Moved to " + stage_info(key)["title"], note)
    return own(row["user_id"], row["id"])


def save_plan(row, plan):
    db.execute("UPDATE ventures SET plan = ?, updated_at = ? WHERE id = ?", (json.dumps(plan), db.now(), row["id"]))


def record_score(row, scores, evidence):
    result = scorecard(scores, evidence)
    plan = get_plan(row)
    plan["verdict"] = result
    save_plan(row, plan)
    add_log(row["id"], row["user_id"], "work", "Idea scorecard: " + str(result["score"]) + " / 10, " + result["verdict"], "; ".join(result["reasons"]))
    return result


def record_economics(row, **values):
    result = economics(**values)
    plan = get_plan(row)
    plan["economics"] = result
    save_plan(row, plan)
    add_log(row["id"], row["user_id"], "work", "Unit economics", "Margin " + str(result["margin_pct"]) + "%, profit per sale " + str(result["profit_per_sale"]) + " cents. " + " ".join(result["warnings"]))
    return result


def record_metric(row, values, week_note=""):
    clean = {}
    for key in ("visitors", "leads", "orders", "revenue_cents", "refunds_cents"):
        if key in values:
            clean[key] = cents(values[key])
    if not clean:
        raise ValueError("Give at least one of: visitors, leads, orders, revenue_cents, refunds_cents.")
    return add_log(row["id"], row["user_id"], "metric", "Numbers", json.dumps(clean) + ("\n" + week_note if week_note else ""))


# ── weekly report ─────────────────────────────────────────────────────────────

def report(row, days=7):
    """Built from the log and the ledger, never from a model. A model may add a comment, not the numbers."""
    since = db.now() - days * 86400
    items = db.all_rows("SELECT * FROM venture_log WHERE venture_id = ? ORDER BY created_at", (row["id"],))
    week = [item for item in items if item["created_at"] >= since]
    totals = {"visitors": 0, "leads": 0, "orders": 0, "revenue_cents": 0, "refunds_cents": 0}
    all_time = dict(totals)
    for item in items:
        if item["kind"] != "metric":
            continue
        data = db.load_json(item["detail"].split("\n")[0], {}) or {}
        for key in totals:
            all_time[key] += cents(data.get(key, 0))
            if item["created_at"] >= since:
                totals[key] += cents(data.get(key, 0))
    ledger = money(row)
    plan = get_plan(row)
    spent_week = sum(item["amount_cents"] for item in week if item["kind"] == "spend" and item["status"] == "approved")
    net_week = totals["revenue_cents"] - totals["refunds_cents"] - spent_week
    net_all = all_time["revenue_cents"] - all_time["refunds_cents"] - ledger["spent"]
    waiting = [item for item in items if item["status"] == "pending"]
    lessons = [item["title"] + (": " + item["detail"] if item["detail"] else "") for item in week if item["kind"] == "lesson"]
    conversion = round(100.0 * totals["orders"] / totals["visitors"], 2) if totals["visitors"] else None
    flags = []
    if ledger["budget"] and ledger["spent"] > 0.8 * ledger["budget"] and all_time["orders"] == 0:
        flags.append("More than 80 percent of the budget is spent and there are no orders. Stop spending and rethink the offer.")
    if totals["orders"] == 0 and row["stage"] in ("operate", "grow"):
        flags.append("No orders this week.")
    if conversion is not None and totals["visitors"] >= 100 and conversion < 0.5:
        flags.append("Under 0.5 percent of visitors order: the page or the offer is not convincing.")
    if waiting:
        flags.append(str(len(waiting)) + " request(s) are waiting for the owner. Nothing moves until they decide.")
    verdict = (plan.get("verdict") or {}).get("verdict")
    if verdict == "stop":
        flags.append("The idea scorecard said stop. Do not spend on this.")
    if row["stage"] == "grow" and net_all < 0 and all_time["orders"] > 0:
        flags.append("Still below break-even overall.")
    return {"venture": row["name"], "stage": row["stage"], "stage_title": stage_info(row["stage"])["title"], "week": totals, "all_time": all_time, "spent_week": spent_week,
            "net_week": net_week, "net_all": net_all, "money": ledger, "conversion_pct": conversion, "waiting": [{"id": item["id"], "kind": item["kind"], "title": item["title"], "amount_cents": item["amount_cents"]} for item in waiting],
            "lessons": lessons[:8], "flags": flags, "next": plan.get("next") or [], "done_this_week": [item["title"] for item in week if item["kind"] in ("work", "stage")][-10:], "currency": row["currency"]}


def money_text(value, currency="USD"):
    sign = "-" if value < 0 else ""
    value = abs(int(value))
    return sign + "{:,}.{:02d}".format(value // 100, value % 100) + " " + currency


def report_text(data):
    cur = data["currency"]
    lines = ["# " + data["venture"] + ": weekly review", "", "Stage: " + data["stage_title"] + ".",
             "This week: " + str(data["week"]["visitors"]) + " visitors, " + str(data["week"]["leads"]) + " leads, " + str(data["week"]["orders"]) + " orders.",
             "Revenue " + money_text(data["week"]["revenue_cents"], cur) + ", approved spend " + money_text(data["spent_week"], cur) + ", net " + money_text(data["net_week"], cur) + ".",
             "Overall net: " + money_text(data["net_all"], cur) + ". Budget left: " + money_text(data["money"]["left"], cur) + " of " + money_text(data["money"]["budget"], cur) + "."]
    if data["conversion_pct"] is not None:
        lines.append("Conversion: " + str(data["conversion_pct"]) + "% of visitors ordered.")
    if data["flags"]:
        lines += ["", "Needs your attention:"] + ["- " + flag for flag in data["flags"]]
    if data["waiting"]:
        lines += ["", "Waiting for your decision:"] + ["- " + item["kind"] + ": " + item["title"] + (" (" + money_text(item["amount_cents"], cur) + ")" if item["amount_cents"] else "") for item in data["waiting"]]
    if data["lessons"]:
        lines += ["", "What we learned:"] + ["- " + text for text in data["lessons"]]
    if data["next"]:
        lines += ["", "Next:"] + ["- " + text for text in data["next"]]
    return "\n".join(lines)


def public(row):
    plan = get_plan(row)
    return {"id": row["id"], "name": row["name"], "idea": row["idea"], "currency": row["currency"], "stage": row["stage"], "status": row["status"],
            "plan": plan, "money": money(row), "schedule_id": row["schedule_id"] or "", "created_at": row["created_at"], "updated_at": row["updated_at"]}


def public_log(item):
    return {"id": item["id"], "kind": item["kind"], "title": item["title"], "detail": item["detail"], "amount_cents": item["amount_cents"], "status": item["status"],
            "created_at": item["created_at"], "decided_at": item["decided_at"]}


def kickoff_prompt(row):
    stage = stage_info(row["stage"])
    return ("You are the operating team of the venture \"" + row["name"] + "\" (id " + row["id"] + "). The owner's idea: " + row["idea"] + "\n\n"
            "Load the venture skill (use_skill venture) and work with the venture tool. Current stage: " + stage["title"] + ". "
            "Goal of this stage: " + stage["goal"] + " Report what you found with evidence, record it with the venture tool, and stop at the gate for the owner.")


def weekly_prompt(row):
    return ("Weekly review for the venture \"" + row["name"] + "\" (id " + row["id"] + "). Load the venture skill (use_skill venture). "
            "1) venture action show. 2) Do this week's work for the current stage. 3) Record real numbers with action metric only if you can actually read them; never invent numbers. "
            "4) Write lessons with action log kind lesson. 5) End with venture action report and give the owner the report text plus your short comment. "
            "Never spend, publish, or contact anyone yourself: use action propose and let the owner decide.")
