"""Which models can answer right now, and in plain words why not.

Every failed call is sorted into a reason the user understands (no credit, key refused, model not offered,
daily limit, busy, provider down). The reason is kept in the database, so every worker and every restart
knows it, and the model list shows it next to the model instead of a chat that silently waits. Reasons
that do not fix themselves (no credit, a refused key, a model the provider dropped) are checked again by a
one-word probe; a single good answer clears any reason at once.
"""
import asyncio
import re
import time

import httpx

from app import config, db

REASONS = {
    "no_credit": ("No credit", "the provider account has no credit left"),
    "bad_key": ("Key refused", "the provider refused the API key"),
    "not_found": ("Not offered", "the provider does not offer this model right now"),
    "region": ("Not in this region", "the provider does not serve this model where the server is"),
    "daily_limit": ("Daily limit reached", "the daily limit with the provider is used up"),
    "rate_limited": ("Busy", "the provider is limiting requests for a minute"),
    "down": ("Not answering", "the provider is not answering"),
}
# Reasons that do not fix themselves: they hold until a probe or a real answer proves otherwise.
STICKY = {"no_credit", "bad_key", "not_found", "region"}
HOLD = {"no_credit": 6 * 3600, "bad_key": 6 * 3600, "not_found": 6 * 3600, "region": 6 * 3600, "daily_limit": 3 * 3600, "rate_limited": 120, "down": 600}
RECHECK_AFTER = 30 * 60

CREDIT = re.compile(
    r"insufficient[_ ]?(credit|funds|balance|quota)|credit balance|out of credits?|not enough credits?|requires more credits|"
    r"payment required|billing|exceeded your current quota|add (more )?credits|top ?up|balance is too low|no credits? (left|remaining)|"
    r"purchase (more )?credits|account (is |has been )?(suspended|deactivated|disabled)|negative balance|spend(ing)? limit",
    re.I,
)
KEY = re.compile(
    r"invalid[_ ]?api[_ ]?key|api key not valid|incorrect api key|invalid x-api-key|authentication[_ ]?(error|failed)|"
    r"unauthori[sz]ed|no auth credentials|api key (was |has been )?(revoked|expired|disabled|deleted)|missing authentication|user not found",
    re.I,
)
MISSING = re.compile(
    r"model[^.\n]{0,60}(not found|does not exist|is not available|not supported|unknown|deprecated|decommissioned|has been removed)|"
    r"no endpoints found|not a valid model|unknown model|no allowed providers|invalid model",
    re.I,
)
REGION = re.compile(r"not available in your (region|country)|unsupported (country|region|location)|location is not supported|user location", re.I)
DAILY = re.compile(r"per[- ]day|daily|requests per day|free-models-per-day|quota|resource_exhausted", re.I)
AFFORD = re.compile(r"can only afford (\d+)", re.I)

STATUS = {}
LOADED = {"at": 0.0}


def status_code(text):
    found = re.match(r"HTTP (\d{3})", text or "")
    return int(found.group(1)) if found else 0


def affordable(text):
    """OpenRouter answers 402 'can only afford N tokens' when a smaller answer would still fit the credit left."""
    found = AFFORD.search(text or "")
    return int(found.group(1)) if found else 0


def classify(text):
    """The availability reason behind a provider error, or '' when the error is about the request itself."""
    text = text or ""
    status = status_code(text)
    if REGION.search(text):
        return "region"
    if status == 402 or CREDIT.search(text):
        return "no_credit"
    if status in (401, 403) or KEY.search(text):
        return "bad_key"
    if status == 404 or MISSING.search(text):
        return "not_found"
    if status == 429:
        return "daily_limit" if DAILY.search(text) else "rate_limited"
    if status >= 500 or text.startswith("Connection problem") or text.startswith("Provider error"):
        return "down"
    return ""


def describe(code):
    return REASONS.get(code, ("Not available", "the provider did not answer"))


def load(force=False):
    """Reads the saved reasons (cheap; refreshed every 20 seconds so all workers agree)."""
    now = time.time()
    if not force and now - LOADED["at"] < 20:
        return
    LOADED["at"] = now
    try:
        rows = db.all_rows("SELECT * FROM model_status")
    except Exception:
        return
    STATUS.clear()
    for row in rows:
        STATUS[row["model_key"]] = {"code": row["code"], "detail": row["detail"] or "", "since": row["since"], "until": row["until"], "checked": row["checked"] or 0}


def mark(key, code, detail=""):
    if not code:
        return
    now = time.time()
    old = STATUS.get(key)
    since = old["since"] if old and old["code"] == code else now
    entry = {"code": code, "detail": (detail or "")[:300], "since": since, "until": now + HOLD.get(code, 600), "checked": now}
    STATUS[key] = entry
    try:
        db.execute("DELETE FROM model_status WHERE model_key = ?", (key,))
        db.insert("model_status", {"model_key": key, "code": code, "detail": entry["detail"], "since": since, "until": entry["until"], "checked": now})
    except Exception as problem:
        print("MODEL STATUS save failed", key, str(problem)[:120], flush=True)
    if not old or old["code"] != code:
        print("MODEL UNAVAILABLE", key, code, (detail or "")[:160], flush=True)


def clear(key):
    if key not in STATUS:
        return
    STATUS.pop(key, None)
    try:
        db.execute("DELETE FROM model_status WHERE model_key = ?", (key,))
    except Exception:
        pass
    print("MODEL AVAILABLE again", key, flush=True)


def state(key):
    """The current reason a model cannot answer, or None when it can."""
    load()
    entry = STATUS.get(key)
    if not entry:
        return None
    if entry["until"] <= time.time() and entry["code"] not in STICKY:
        return None
    return entry


def unavailable(key):
    entry = state(key)
    return bool(entry and (entry["code"] in STICKY or entry["until"] > time.time()))


def public(key):
    """What the model list shows: available, or the short label and the sentence why not."""
    entry = state(key)
    if not entry:
        return {"available": True}
    short, sentence = describe(entry["code"])
    result = {"available": False, "unavailable": entry["code"], "unavailable_label": short, "unavailable_text": sentence[0].upper() + sentence[1:] + ".", "unavailable_since": entry["since"]}
    if entry["code"] not in STICKY:
        result["back_in"] = max(0, int(entry["until"] - time.time()))
    return result


def note_for(model, entry):
    """One sentence for the chat when the chosen model cannot answer."""
    short, sentence = describe(entry["code"])
    name = model.get("label") or model["key"]
    if entry["code"] == "no_credit":
        return name + " is not available: " + sentence + ". Add credit with the provider or pick another model."
    if entry["code"] == "bad_key":
        return name + " is not available: " + sentence + ". Check the key in the server settings or pick another model."
    if entry["code"] == "rate_limited":
        return name + " is busy right now."
    if entry["code"] == "down":
        return name + " is not answering right now."
    return name + " is not available: " + sentence + "."


async def probe(model, timeout=25):
    """A one-word request. Returns (ok, code, detail) and records the result."""
    headers = {"content-type": "application/json"}
    try:
        from app.agent import llm
        headers = llm.headers_for(model)
    except Exception:
        pass
    url = model["url"].rstrip("/")
    if not url.endswith("/chat/completions"):
        url = url + "/chat/completions"
    body = {"model": model["id"], "messages": [{"role": "user", "content": "Reply with the word ok."}], "max_tokens": 5}
    try:
        async with httpx.AsyncClient(timeout=timeout) as client:
            reply = await client.post(url, headers=headers, json=body)
    except httpx.HTTPError as problem:
        detail = "Connection problem: " + str(problem)[:200]
        mark(model["key"], "down", detail)
        return False, "down", detail
    if reply.status_code < 300:
        clear(model["key"])
        return True, "", ""
    detail = "HTTP " + str(reply.status_code) + ": " + reply.text[:300]
    code = classify(detail)
    if code == "no_credit" and affordable(detail) >= 5:
        clear(model["key"])
        return True, "", ""
    if code:
        mark(model["key"], code, detail)
    return False, code or "error", detail


async def probe_all(models=None):
    models = models if models is not None else list(config.MODELS)
    gate = asyncio.Semaphore(6)

    async def one(model):
        async with gate:
            ok, code, detail = await probe(model)
            return {"key": model["key"], "label": model.get("label") or model["key"], "ok": ok, "code": code, "detail": detail[:300], **public(model["key"])}

    return await asyncio.gather(*(one(model) for model in models))


async def recheck_stale():
    """Probes the models held for a sticky reason once their last check is old, so a top-up shows within minutes."""
    load(force=True)
    now = time.time()
    due = []
    for model in config.MODELS:
        entry = STATUS.get(model["key"])
        if entry and (entry["until"] <= now or now - entry["checked"] > RECHECK_AFTER):
            due.append(model)
    if due:
        await probe_all(due)
    return len(due)
