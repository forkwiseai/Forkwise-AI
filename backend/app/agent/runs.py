import asyncio
import re
import json
import threading
import time
import traceback
from app import db, config, pricing, plans
from app.agent import weblint, verifier, toolcatalog, budget, capability, claims, engine, codecheck, agents, advisor
from app.agent import llm, tools, specs, prompt, checkpoints, sandbox, integrations, local, leaks, venture, streamguard

RUNS = {}
ACTIVE = {}
# Admission control: run_id -> user_id for every run that holds a concurrency slot, from the
# moment start() accepts it until run_main() ends (done, error, stopped or cancelled). Usage is
# only written to the DB when a run ends, so this registry is what stops parallel chats from
# each spending the full daily/weekly allowance, and what caps total sandbox load on the host.
ADMITTED = {}
_ADMISSION_LOCK = threading.Lock()


class AdmissionError(Exception):
    """A new run was refused because a concurrency limit is already reached (HTTP 429)."""


def _admission_message(user, model, mine, limit, total):
    if limit > 0 and mine >= limit:
        if model and model.get("own"):
            return ("You already have " + str(mine) + " task(s) running. Tasks on your own API key "
                    "allow " + str(limit) + " at a time -- wait for one to finish, then send again.")
        return ("You already have " + str(mine) + " task(s) running. Your plan allows " + str(limit) +
                " at a time -- wait for one to finish, then send again. "
                "Upgrade in Plan and usage for a higher limit.")
    return ("Forkwise is at capacity right now: " + str(total) + " tasks are already running. "
            "Wait a minute and send again.")


def admission_error(user, model=None):
    """The refusal message if a new run for this user would exceed a concurrency limit, else
    None. Advisory only (for callers that must not create rows before starting); start() makes
    the binding check atomically with registration."""
    with _ADMISSION_LOCK:
        mine = sum(1 for owner in ADMITTED.values() if owner == user["id"])
        limit = plans.concurrent_limit(user, model)
        if limit > 0 and mine >= limit:
            return _admission_message(user, model, mine, limit, len(ADMITTED))
        if config.CONCURRENT_GLOBAL > 0 and len(ADMITTED) >= config.CONCURRENT_GLOBAL:
            return _admission_message(user, model, mine, limit, len(ADMITTED))
    return None


def _admit(run_id, chat_id, user, model):
    """Atomically check the per-user and global caps and register the run's slot. Holding the
    lock across check-and-register means parallel sends cannot all pass the check before any
    of them is counted. Raises AdmissionError; on success the caller owns the slot and must
    release it with _release() on every exit path."""
    with _ADMISSION_LOCK:
        if chat_id in ACTIVE:
            raise AdmissionError("A task is already running in this chat. Wait for it to finish, then send again.")
        mine = sum(1 for owner in ADMITTED.values() if owner == user["id"])
        limit = plans.concurrent_limit(user, model)
        if limit > 0 and mine >= limit:
            raise AdmissionError(_admission_message(user, model, mine, limit, len(ADMITTED)))
        if config.CONCURRENT_GLOBAL > 0 and len(ADMITTED) >= config.CONCURRENT_GLOBAL:
            raise AdmissionError(_admission_message(user, model, mine, limit, len(ADMITTED)))
        ADMITTED[run_id] = user["id"]
        ACTIVE[chat_id] = run_id


def _release(run_id, chat_id):
    """Free a run's concurrency slot. Idempotent, and never removes a newer run's ACTIVE entry."""
    with _ADMISSION_LOCK:
        ADMITTED.pop(run_id, None)
        if ACTIVE.get(chat_id) == run_id:
            ACTIVE.pop(chat_id, None)


KEEP_IMAGES = 2
KEEP_FULL_OUTPUTS = 14
MASK_OVER = 1800
WAIT_SECONDS = 1800
SUB_STEPS = 60


class Run:
    def __init__(self, run_id, chat, user, project, model, effort=""):
        self.id = run_id
        self.effort = effort
        self.recent_calls = []
        self.compact_floor = 0
        self.chat = chat
        self.user = user
        self.project = project
        self.model = model
        self.wid = chat["workspace_id"]
        self.local = chat.get("local_path") or ""
        self.local_device = chat.get("local_device") or ""
        self.local_notes = ""
        self.mode = chat["mode"]
        self.vision = bool(model and model.get("vision"))
        self.events = []
        self.signal = asyncio.Event()
        self.stop_flag = asyncio.Event()
        self.waiting = {}
        self.inbox = []
        self.read_files = {}
        self.changed = False
        self.tools_changed = True
        self.engine = engine.Engine()
        self.step_edits = set()
        self.want_advice = ""
        self.helper_slots = asyncio.Semaphore(agents.MAX_PARALLEL)
        self.tool_specs = []
        self.mcp_routes = {}
        self.todos = db.load_json(chat.get("todos"), [])
        self.allowed = db.load_json(chat.get("allowed_tools"), [])
        self.done = False
        self.unattended = False
        self.tokens_in = 0
        self.tokens_out = 0
        self.finished_at = 0
        self.started_at = time.time()
        self.request_text = ""
        self.limit = 0
        self.used_before = 0
        self.cost = 0.0
        self.cached_tokens = 0
        self.money_left = None
        self.plan_left = None
        if user and not user.get("is_admin") and not (model and model.get("own")):
            from app import plans
            self.limit = plans.daily_limit(user)
            if self.limit > 0:
                used = db.usage_today(user["id"])
                self.used_before = db.counted_tokens(used.get("tokens_in"), used.get("tokens_out"))
            self.plan_left = plans.plan_left(user)
            self.money_left = plans.money_left(user)

    def emit(self, kind, data=None):
        event = {"seq": len(self.events), "type": kind, "time": time.time()}
        if kind in ("step", "start"):
            # Where a page that opens mid-run starts listening: earlier steps are already saved as messages.
            self.resume_seq = event["seq"]
        if data:
            for key in data:
                event[key] = data[key]
        self.events.append(event)
        old = self.signal
        self.signal = asyncio.Event()
        old.set()

    async def sleep(self, seconds):
        try:
            await asyncio.wait_for(self.stop_flag.wait(), seconds)
        except asyncio.TimeoutError:
            pass

    async def wait_for_user(self, call_id, kind, payload):
        if self.unattended:
            return None
        future = asyncio.get_running_loop().create_future()
        self.waiting[call_id] = future
        data = {"id": call_id, "kind": kind}
        for key in payload:
            data[key] = payload[key]
        self.emit("waiting", data)
        try:
            answer = await asyncio.wait_for(future, WAIT_SECONDS)
        except asyncio.TimeoutError:
            answer = None
        self.waiting.pop(call_id, None)
        self.emit("answered", {"id": call_id, "value": answer})
        return answer

    def respond(self, call_id, value):
        future = self.waiting.get(call_id)
        if future is None or future.done():
            return False
        future.set_result(value)
        return True

    def stop(self):
        self.stop_flag.set()
        for call_id in list(self.waiting.keys()):
            future = self.waiting[call_id]
            if not future.done():
                future.set_result(None)

    async def subagent(self, args, call_id):
        return await run_subagent(self, args, call_id)


VOICE_NOTE = (
    "\n\n[The user said this out loud in a voice conversation, and your reply will be read aloud to them. "
    "Answer the way a thoughtful person talks: usually one to three short sentences, warm and natural, "
    "in the same language they spoke. No markdown, lists, headings, code blocks, links, emoji or symbols that "
    "sound odd when read aloud. If the request needs real work such as code, files or research, say in a few "
    "words what you will do, do it with your tools, then sum up the result in a sentence or two and offer the next step.]"
)


PASTE_INLINE = 60000


def pasted_texts(row):
    """Long text the user pasted is sent as a file (uploads/pasted-text-*.txt) so the box stays usable. It is part of
    the message, so the model gets it inline, word for word, instead of a file name it may only half read."""
    meta = db.load_json(row["meta"], {})
    found = []
    room = PASTE_INLINE
    for item in meta.get("attachments") or []:
        path = str(item.get("path") or "")
        name = path.rsplit("/", 1)[-1]
        if not name.startswith("pasted-text-") or room <= 0:
            continue
        try:
            text = (sandbox.host_root(row["wid"]) / path).read_text(encoding="utf-8", errors="replace")
        except (OSError, KeyError):
            continue
        if len(text) > room:
            text = text[:room] + "\n[... the rest of this pasted text is in " + path + "; read it with read_file ...]"
        room = room - len(text)
        found.append((path, text))
    return found


def full_user_text(row):
    """The user's message with the text they pasted, as they meant it."""
    text = row["content"] or ""
    for path, pasted in pasted_texts(row):
        text = text + "\n\n[Text the user pasted with this message, also saved as " + path + "]\n" + pasted
    return text


def user_content(row, vision):
    meta = db.load_json(row["meta"], {})
    text = full_user_text(row)
    files = meta.get("attachments") or []
    if len(files) > 0:
        names = []
        for item in files:
            names.append(item.get("path", ""))
        text = text + "\n\n[Attached files, saved in the project: " + ", ".join(names) + "]"
    if meta.get("voice"):
        text = text + VOICE_NOTE
    images = []
    if vision:
        for item in files:
            if item.get("kind") == "image":
                path = sandbox.host_root(row["wid"]) / item["path"]
                if path.exists():
                    data = tools.image_data(path)
                    if data:
                        images.append(data)
    if len(images) == 0:
        return text
    parts = [{"type": "text", "text": text}]
    for data in images[:4]:
        parts.append({"type": "image_url", "image_url": {"url": data}})
    return parts


def build_context(run):
    rows = db.all_rows("SELECT * FROM messages WHERE chat_id = ? AND compacted = 0 ORDER BY created_at, id", (run.chat["id"],))
    image_rows = []
    for row in rows:
        if row["role"] == "tool":
            meta = db.load_json(row["meta"], {})
            if meta.get("image"):
                image_rows.append(row["id"])
    keep_images = image_rows[-KEEP_IMAGES:]
    system = prompt.build(run.chat, run.user, run.project, run.local_notes, getattr(run, "request", "") or "", [spec["function"]["name"] for spec in (getattr(run, "tool_specs", None) or [])])
    if not tools.images_ready():
        system = system + "\n\nThe picture service (generate_image) is used up for today: do not call it. Draw every visual with code (inline SVG illustrations and diagrams, CSS shapes and gradients, icons, charts)."
    messages = [{"role": "system", "content": system}]
    pending = []
    images = []
    for row in rows:
        row["wid"] = run.wid
        role = row["role"]
        if role != "tool" and len(pending) > 0:
            for call_id in pending:
                messages.append({"role": "tool", "tool_call_id": call_id, "content": "[this call was interrupted]"})
            pending = []
        if role != "tool" and len(images) > 0:
            add_images(messages, images, run.wid)
            images = []
        if role == "user":
            messages.append({"role": "user", "content": user_content(row, run.vision)})
        elif role == "note":
            messages.append({"role": "user", "content": row["content"]})
        elif role == "summary":
            messages.append({"role": "user", "content": "[Summary of the earlier part of this chat, written when the context got long]\n" + row["content"]})
            messages.append({"role": "assistant", "content": "Understood. I will continue from this summary."})
        elif role == "assistant":
            if row["hidden"] and db.load_json(row["meta"], {}).get("retracted"):
                continue
            calls = db.load_json(row["tool_calls"], [])
            message = {"role": "assistant", "content": row["content"] or ""}
            if len(calls) > 0:
                message["tool_calls"] = calls
                if message["content"] == "":
                    message["content"] = None
                pending = []
                for call in calls:
                    pending.append(call["id"])
            messages.append(message)
        elif role == "tool":
            if row["tool_call_id"] in pending:
                pending.remove(row["tool_call_id"])
                messages.append({"role": "tool", "tool_call_id": row["tool_call_id"], "content": row["content"]})
                meta = db.load_json(row["meta"], {})
                if run.vision and row["id"] in keep_images and meta.get("image"):
                    images.append(meta["image"])
    for call_id in pending:
        messages.append({"role": "tool", "tool_call_id": call_id, "content": "[this call was interrupted]"})
    if len(images) > 0:
        add_images(messages, images, run.wid)
    return mask_old_outputs(messages)


def mask_old_outputs(messages):
    positions = []
    for index in range(len(messages)):
        if messages[index]["role"] == "tool":
            positions.append(index)
    for index in positions[:-KEEP_FULL_OUTPUTS]:
        content = messages[index].get("content")
        if isinstance(content, str) and len(content) > MASK_OVER:
            cut = len(content) - 1000 - 600
            messages[index] = dict(messages[index])
            messages[index]["content"] = content[:1000] + "\n[... " + str(cut) + " characters of an old tool result were removed to save context; run the command or read the file again if you need them ...]\n" + content[-600:]
    return messages


def add_images(messages, paths, wid):
    parts = [{"type": "text", "text": "Screenshots and images from the tool calls above:"}]
    for path in paths:
        full = sandbox.host_root(wid) / path
        if full.exists():
            data = tools.image_data(full)
            if data:
                parts.append({"type": "image_url", "image_url": {"url": data}})
    if len(parts) > 1:
        messages.append({"role": "user", "content": parts})


def save_message(chat_id, role, content="", reasoning="", tool_calls=None, tool_call_id="", name="", meta=None, hidden=0, created=None):
    values = {
        "chat_id": chat_id,
        "role": role,
        "content": content or "",
        "reasoning": reasoning or "",
        "tool_calls": db.dump_json(tool_calls or []),
        "tool_call_id": tool_call_id,
        "name": name,
        "meta": db.dump_json(meta or {}),
        "hidden": hidden,
        "created_at": created or db.now(),
    }
    return db.insert("messages", values)


RARE_TOOLS = {
    "video": re.compile(r"video|ویدیو|ویدئو|فیلم|clip|animation|انیمیشن|reel|tiktok|تیک ?تاک|render", re.I),
    "server": re.compile(r"server|ssh|vps|deploy|host|سرور|دیپلوی|هاست|آپلود رو سرور|\b\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3}\b", re.I),
    "schedule": re.compile(r"every|schedul|daily|hourly|weekly|morning|tonight|overnight|automat|cron|remind|later|هر ?\d|هر روز|هر ساعت|روزانه|صبح|شب|زمان.?بندی|خودکار|اتومات|یادآوری|بعدا", re.I),
}


def drop_unneeded(run, found):
    # Each tool definition is sent on every step. A rarely used one is listed only when the request or the chat kind asks for it.
    text = (getattr(run, "request", "") or "") + " " + str(run.chat.get("kind") or "")
    kept = []
    for spec in found:
        pattern = RARE_TOOLS.get(spec["function"]["name"])
        if pattern is not None and run.chat.get("kind") != "studio" and not pattern.search(text):
            continue
        kept.append(spec)
    return kept


async def refresh_tools(run):
    if run.mode == "plan":
        found = specs.plan_specs()
    else:
        found = [spec for spec in specs.BUILTIN if spec["function"]["name"] != "venture" or venture.beta_access(run.user)]
    if run.mode != "plan":
        for spec in tools.custom_specs(run.user["id"]):
            found.append(spec)
        try:
            extra, routes = await tools.mcp_specs(run.user["id"])
        except Exception:
            extra, routes = [], {}
        for spec in extra:
            found.append(spec)
        run.mcp_routes = routes
        for spec in integrations.specs_for(run.user["id"]):
            found.append(spec)
        from app.routes import desktop
        devices = desktop.online_devices(run.user["id"])
        if run.local:
            devices = [device for device in devices if device["id"] == run.local_device]
        if devices and not run.unattended:
            found.append(specs.computer_spec(devices))
        from app.routes import browser as own_browser
        link = own_browser.online(run.user["id"])
        if link is not None and not run.unattended:
            found.append(specs.my_browser_spec(link.browser))
    if run.local:
        found = local.hide_sandbox_tools(found)
    found = [agents.task_spec(run, spec) if spec["function"]["name"] == "task" else spec for spec in found]
    if advisor.available(run) and not any(spec["function"]["name"] == "advisor" for spec in found):
        found.append(advisor.SPEC)
    found = drop_unneeded(run, found)
    model_key = (run.model or {}).get("key", "")
    light = run.mode != "plan" and not prompt.wants_build(run.chat, getattr(run, "request", "") or "")
    core = (toolcatalog.LIGHT_CORE if light else toolcatalog.CORE) | getattr(run, "promoted", set())
    sent, full, stubbed = toolcatalog.build(found, core=core, full_all=run.mode == "plan" or not toolcatalog.stubs_pay_off(model_key))
    run.tool_specs = sent
    run.full_specs = full
    run.stubbed = stubbed


EDIT_TOOLS = "write_file|edit_file|multi_edit"


def project_settings(run):
    if run.local:
        return {}
    try:
        return tools.read_settings(run.wid)
    except Exception:
        return {}


def build_engine(run):
    """The run's event engine: the project's permission rules and hooks, and Forkwise's own code checks."""
    found = engine.Engine()
    settings = project_settings(run)
    if not run.local:
        engine.install_permissions(found, settings)

        async def run_command(command, payload):
            return await sandbox.run(run.wid, command, timeout=60, limit=6000, extra_env={"FORKWISE_HOOK_INPUT": json.dumps(payload, ensure_ascii=False, default=str)[:60000]})
        engine.install_project_hooks(found, settings, run_command)
        if settings.get("diagnostics", True) is not False:
            async def code_check(run, event, next):
                outcome = await next(event)
                path = (outcome.get("meta") or {}).get("path") if outcome.get("ok") else ""
                if path and (outcome.get("meta") or {}).get("partial"):
                    # More parts of this file are coming: checking half a file only produces false errors.
                    return outcome
                if path:
                    run.step_edits.add(path)
                    churn_check(run, path)
                    report = await codecheck.quick(run, path)
                    lint = edit_lint(run, path)
                    if lint:
                        report = (report + "\n" if report else "") + "\n".join("- " + item for item in lint)
                    if report:
                        outcome["text"] = outcome["text"] + "\n\nCode check of " + path + " found problems:\n" + report
                        outcome.setdefault("meta", {})["diagnostics"] = report[:2000]
                return outcome
            found.on("tool.call", code_check, tier="builtin", match=EDIT_TOOLS, name="code check")
    return found


async def check_tool(run, name, args):
    async def core(event):
        return {"decision": "default", "reason": ""}
    return await run.engine.emit(run, "tool.check", {"name": name, "args": args}, core)


async def call_tool(run, name, args, call_id):
    async def core(event):
        return await tools.execute(run, event["name"], event["args"], event["call_id"])
    return await run.engine.emit(run, "tool.call", {"name": name, "args": args, "call_id": call_id}, core)


async def after_step(run):
    edited = set(getattr(run, "step_edits", set()))
    run.step_edits = set()
    if edited and not run.local and project_settings(run).get("diagnostics", True) is not False:
        try:
            note = await codecheck.after_step(run, edited)
        except Exception:
            traceback.print_exc()
            note = ""
        if note:
            save_message(run.chat["id"], "note", note, hidden=1)
    wanted = getattr(run, "want_advice", "")
    run.want_advice = ""
    if wanted and getattr(run, "advice_count", 0) < 3 and advisor.available(run):
        run.advice_count = getattr(run, "advice_count", 0) + 1
        try:
            run.emit("notice", {"text": "Stuck on the same step, so the agent is asking the advisor model."})
            text = await advisor.ask(run, wanted)
        except Exception:
            traceback.print_exc()
            text = ""
        if text:
            save_message(run.chat["id"], "note", "A stronger model looked at where you are stuck and advises:\n" + text + "\nUse this advice for your next steps.", hidden=1)


def absorb_inbox(run):
    while len(run.inbox) > 0:
        item = run.inbox.pop(0)
        message_id = save_message(run.chat["id"], "user", item["content"], meta=item.get("meta") or {})
        run.emit("user_message", {"id": message_id, "content": item["content"], "meta": item.get("meta") or {}})


def unfinished(todos):
    for item in todos:
        if item.get("status") != "completed":
            return True
    return False


SUMMARY_PROMPT = """You compress the history of a long working session between a user and an AI engineer so the engineer can keep working without the old messages. Write a dense Markdown summary with these sections, and keep every concrete detail (names, paths, ports, commands, numbers, error texts):
## Goal
The user's request in their words, and any later changes to it.
## Done so far
What is finished and verified, and how it was verified.
## Files and state
Files created or changed (full paths) and what each does, running servers and ports, installed packages, environment facts.
## Problems and fixes
Errors seen, their cause and the fix, and approaches that did NOT work, so they are not tried again.
## Decisions and preferences
Choices the user made, style and language preferences, constraints.
## Still to do
The exact next steps, in order. Include the current task list.
If there is a previous summary in the text, merge it into the new one: nothing from it may be lost."""


RTL_SCRIPT = re.compile(r"[\u0600-\u06FF\u0590-\u05FF]")
LATIN = re.compile(r"[A-Za-z]")
STRAY_SCRIPT = re.compile(r"[\uac00-\ud7af\u1100-\u11ff\u3040-\u30ff\u4e00-\u9fff\u0400-\u04ff\u0900-\u097f\u0e00-\u0e7f]")
STRAY_RUN = re.compile(r"[\uac00-\ud7af\u1100-\u11ff\u3040-\u30ff\u4e00-\u9fff\u0400-\u04ff\u0900-\u097f\u0e00-\u0e7f]+")
GERMAN_HINT = re.compile(r"\b(und|nicht|abgeschlossen|Zusammenfassung|Seiten|wurde)\b")
# A question about another language may rightly be answered with its letters.
LANGUAGE_TALK = re.compile(r"translat|languag|japanese|korean|chinese|mandarin|russian|cyrillic|hindi|thai|kanji|hangul|"
                           r"ترجمه|زبان|ژاپنی|کره\u200c?ای|چینی|روسی|هندی|تایلندی", re.I)
CODE_OR_LINK = re.compile(r"```.*?```|`[^`]*`|https?://\S+|[\w./-]+\.(?:jsx?|tsx?|py|css|html|json|md)\b", re.S)


def garbled(text, asked):
    """True when an answer is turning into a mix of alphabets: letters from three or more separate places in a
    script the user never used. Open models served cheaply do this (a Persian answer about a game came back
    with Korean, Japanese, Cyrillic and Turkish words in every line); the answer is lost, so stop it early."""
    asked = str(asked or "")
    if STRAY_SCRIPT.search(asked) or LANGUAGE_TALK.search(asked):
        return False
    plain = CODE_OR_LINK.sub(" ", str(text or ""))
    runs_found = STRAY_RUN.findall(plain)
    return len(runs_found) >= 3 and sum(len(item) for item in runs_found) >= 6


def language_problem(request, content):
    """The final answer should be in the user's language and in one script. A model that slips into English, German
    or stray Korean in a Persian chat is losing track; ask it to write the answer again."""
    text = str(content or "")
    asked = str(request or "")
    plain = CODE_OR_LINK.sub(" ", text)
    if len(plain.strip()) < 120:
        return ""
    stray = STRAY_SCRIPT.findall(plain)
    if stray and not STRAY_SCRIPT.search(asked) and not LANGUAGE_TALK.search(asked):
        return "Your answer contains characters from another writing system (" + "".join(stray[:6]) + ") that do not belong in it. Write the whole answer again, cleanly, in the user's language."
    if len(RTL_SCRIPT.findall(asked)) >= 10:
        rtl, latin = len(RTL_SCRIPT.findall(plain)), len(LATIN.findall(plain))
        if latin > 2 * max(rtl, 1) or GERMAN_HINT.search(plain):
            return "The user writes in Persian, but your answer is not in Persian. Write your answer to the user again in Persian (file names, code and commands may stay as they are)."
    return ""


SUMMARY_SECTIONS = ("## goal", "## done so far", "## files and state", "## still to do")


def alternative_model(run, avoid_key):
    """Another server model to ask after a garbled answer, or None (a person's own model is never swapped)."""
    model = run.model or {}
    if model.get("own") or not config.FAILOVER:
        return None
    for item in llm.candidates_for(model):
        if item["key"] != avoid_key and not llm.cooling(item):
            return item
    return None


def retract(run, message_id, step):
    """Takes a saved answer back: hidden from the person and left out of what the model sees next."""
    row = db.one_row("SELECT meta FROM messages WHERE id = ?", (message_id,))
    meta = db.load_json(row["meta"], {}) if row else {}
    meta["retracted"] = True
    db.execute("UPDATE messages SET hidden = 1, meta = ? WHERE id = ?", (json.dumps(meta), message_id))
    run.emit("retract", {"id": message_id, "step": step})


LOOP_NOTE = ("Your last turn got stuck repeating the same text, so it was stopped and nothing from it was kept. Do not think at length: "
             "decide the next step in a few sentences and make one tool call. Put file contents straight into write_file, in parts of at "
             "most about 250 lines (more: true, then append: true), never into your thinking.")
GARBLED_FILE_NOTE = ("The file you were writing filled up with words in other alphabets (for example Chinese, Hindi or Cyrillic in the middle of "
                     "Persian sentences), so the write was stopped and nothing was saved. Write it again in clean, natural Persian only: "
                     "technical terms may stay in English in brackets, nothing else in another alphabet. Write it in parts of at most about "
                     "250 lines (more: true, then append: true).")


def ask_again(run, bad_key, why):
    """After a garbled or wrong-language answer: count it against the model, ask once more, from another model
    when there is one, a little cooler. Returns the note for the model."""
    llm.record_turn(bad_key, False)
    other = alternative_model(run, bad_key)
    run.next_model = other
    run.next_temperature = 0.4
    if other is not None:
        run.emit("notice", {"text": why + " It was discarded and " + (other.get("label") or other["key"]) + " is answering instead."})
    else:
        run.emit("notice", {"text": why + " It was discarded and the answer is being written again."})
    return ("Write your answer to the user's last message again from the start, in the user's language only. Use only that language's "
            "alphabet: no words in other alphabets or languages, apart from names, code, file names and links. Keep it clear and correct.")


def summary_ok(text):
    """A real summary has the sections and does not start as a pasted tool call or a half sentence."""
    text = str(text or "").strip()
    if len(text) < 400 or text.startswith(("[called", "{", "```")):
        return False
    lowered = text.lower()
    return sum(1 for name in SUMMARY_SECTIONS if name in lowered) >= 3


def fallback_summary(old):
    """When the model cannot summarise: the user's words and the agent's own short statements, newest last."""
    said = []
    for row in old:
        if row["role"] == "user":
            said.append("- USER: " + (row["content"] or "")[:8000])
        elif row["role"] == "assistant" and (row["content"] or "").strip():
            said.append("- AGENT: " + llm.drop_noise(row["content"] or "")[:300])
    return "## Goal and history (plain record; the automatic summary failed)\n" + "\n".join(said[-40:])


USER_WORDS_ROOM = 40000


def ground_truth(run, rows):
    """Facts the summary must not lose, read from the database and the disk instead of a model's memory:
    every message the user wrote, and the files that exist now in the folders the agent worked in."""
    parts = []
    try:
        users = db.all_rows("SELECT content, meta FROM messages WHERE chat_id = ? AND role = 'user' ORDER BY created_at, id", (run.chat["id"],))
    except Exception:
        users = [row for row in rows if row["role"] == "user"]
    if users:
        # Word for word means whole: a long brief cut to its first lines is the "it only read half my prompt" bug.
        # The newest messages are kept in full; older ones share what is left of the room.
        said = []
        room = USER_WORDS_ROOM
        for row in reversed(users[-12:]):
            row = dict(row)
            row["wid"] = run.wid
            try:
                text = full_user_text(row)
            except Exception:
                text = row.get("content") or ""
            keep = max(1500, min(len(text), room))
            if len(text) > keep:
                text = text[:keep] + " [... cut here to save room]"
            room = max(0, room - len(text))
            said.append("- " + text)
        parts.append("## Every message from the user, word for word (newest last; the newest one is what to do now)\n" + "\n".join(reversed(said)))
    wrote = getattr(run, "wrote", {}) or {}
    try:
        heads = list(project_roots_of(list(wrote)).keys())[:4]
        listing = []
        for head in heads:
            root = sandbox.resolve(run.wid, head) if head else sandbox.host_root(run.wid)
            for rel, full in weblint.walk(root):
                if rel.endswith(weblint.WEB_SOURCE + (".py", ".css", ".html", ".json", ".md")) and not rel.endswith("package-lock.json"):
                    listing.append((head + "/" if head else "") + rel + " (" + str(weblint.line_count(full)) + " lines)")
                if len(listing) >= 120:
                    break
        if listing:
            parts.append("## Files that exist on disk now (read one before rewriting it; never recreate a file that is listed)\n" + "\n".join("- " + item for item in listing))
    except Exception:
        traceback.print_exc()
    return "\n\n".join(parts)


def split_point(rows, limit):
    budget = int(limit * 0.30)
    used = 0
    cut = len(rows)
    while cut > 0:
        row = rows[cut - 1]
        used = used + (len(row["content"] or "") + len(row["tool_calls"] or "")) // 3
        if used > budget:
            break
        cut = cut - 1
    while cut < len(rows) and rows[cut]["role"] in ["tool", "summary"]:
        cut = cut + 1
    while cut > 0 and cut < len(rows) and rows[cut]["role"] == "tool":
        cut = cut - 1
    return cut


async def compact(run, forced=False):
    rows = db.all_rows("SELECT * FROM messages WHERE chat_id = ? AND compacted = 0 ORDER BY created_at, id", (run.chat["id"],))
    if len(rows) < 6:
        return False
    cut = split_point(rows, context_limit(run))
    if forced and cut > len(rows) - 4:
        cut = max(1, len(rows) - 4)
        while cut < len(rows) and rows[cut]["role"] == "tool":
            cut = cut + 1
    old = rows[:cut]
    if len(old) < 4:
        return False
    first_request = ""
    for row in rows:
        if row["role"] == "user":
            row = dict(row)
            row["wid"] = run.wid
            first_request = full_user_text(row)[:20000]
            break
    lines = []
    for row in old:
        text = row["content"] or ""
        if row["role"] == "tool":
            text = text[:1200] + ("\n[...]\n" + text[-400:] if len(text) > 1800 else text[1200:])
        if row["role"] == "assistant":
            text = llm.drop_noise(text)
            for call in db.load_json(row["tool_calls"], []):
                text = text + "\n[called " + call["function"]["name"] + " " + call["function"].get("arguments", "")[:400] + "]"
        lines.append(row["role"].upper() + ": " + text[:6000])
    transcript = "\n\n".join(lines)
    room = min(300000, int(context_limit(run) * 3 * 0.5))
    if len(transcript) > room:
        transcript = transcript[-room:]
    todo_text = ""
    if len(run.todos) > 0:
        todo_text = "\n\nCURRENT TASK LIST:\n" + "\n".join("- [" + str(item.get("status")) + "] " + str(item.get("content") or item.get("title") or "") for item in run.todos)
    run.emit("compacting", {})
    request = [
        {"role": "system", "content": SUMMARY_PROMPT},
        {"role": "user", "content": "ORIGINAL REQUEST:\n" + first_request + todo_text + "\n\nHISTORY TO COMPRESS:\n" + transcript},
    ]
    summary = ""
    for attempt in range(2):
        try:
            summary = await llm.ask(request, model=run.model, max_tokens=4500)
        except Exception as problem:
            run.emit("notice", {"text": "Could not compress the context: " + str(problem)[:200]})
            return False
        if summary_ok(summary):
            break
        request = request + [{"role": "assistant", "content": summary[:1500]},
                             {"role": "user", "content": "That is not a summary: it copies part of the history or is cut short. Write the summary now, in Markdown, with exactly the sections ## Goal, ## Done so far, ## Files and state, ## Problems and fixes, ## Decisions and preferences, ## Still to do. Do not call tools and do not repeat file contents."}]
    if not summary_ok(summary):
        # A broken summary is worse than none: the agent forgets what it built and rewrites it. Keep a plain record.
        summary = fallback_summary(old)
    summary = summary.strip() + "\n\n" + ground_truth(run, rows)
    first_kept = rows[cut]["created_at"] if cut < len(rows) else db.now()
    for row in old:
        db.execute("UPDATE messages SET compacted = 1 WHERE id = ?", (row["id"],))
    save_message(run.chat["id"], "summary", summary, created=first_kept - 0.0005)
    run.emit("compacted", {"summary": summary[:3000]})
    return True


def charge(run, answer):
    """Adds the dollar cost of one model answer, priced for the model that really answered (after failover)."""
    usage = answer.get("usage") or {}
    key = answer.get("model_key") or (run.model or {}).get("key", "")
    model_id = key.split(":", 1)[-1] if key else (run.model or {}).get("id", "")
    cached = int(usage.get("cached_tokens") or 0)
    run.cached_tokens = getattr(run, "cached_tokens", 0) + cached
    answered = run.model if (run.model or {}).get("key") == key else (config.find_model(key) if key else run.model)
    run.cost = getattr(run, "cost", 0.0) + pricing.cost(model_id, usage.get("prompt_tokens") or 0, usage.get("completion_tokens") or 0, cached, own_key=bool((run.model or {}).get("own")), model=answered)


def small_model_note(run):
    if getattr(run, "small_noted", False):
        return
    run.small_noted = True
    save_message(run.chat["id"], "note", prompt.SMALL_MODEL, hidden=1)
    run.emit("notice", {"text": "This model often breaks tool calls, so it was given stricter step-by-step rules."})


CHURN_EDITS = 6


def churn_check(run, path):
    """Edits that all succeed can still go in circles: in the shop run index.css was changed 16 times and the
    agent chased contrast for 300 steps while the real cause (Tailwind never loaded) sat untouched."""
    counts = getattr(run, "edit_counts", None)
    if counts is None:
        counts = run.edit_counts = {}
    counts[path] = counts.get(path, 0) + 1
    if counts[path] in (CHURN_EDITS, CHURN_EDITS * 2):
        save_message(run.chat["id"], "note", "You have now changed " + path + " " + str(counts[path]) + " times in this task. Repeated small fixes to one file mean the real cause is somewhere else. Stop editing it. Step back: run check_project, open the page with screenshot, and ask what would make all the symptoms true at once (for a page that looks unstyled: is the CSS framework loaded at all? for a failing request: do the frontend call and the backend route really match?). Fix that cause, then verify.", hidden=1)
        run.emit("notice", {"text": "The same file was edited " + str(counts[path]) + " times, so the agent was told to look for the root cause."})
        run.want_advice = "The agent has edited " + path + " " + str(counts[path]) + " times without finishing. What root cause could it be missing, and how should it check it?"


def warn_if_stuck(run, name, args, outcome):
    key = name + ":" + json.dumps(args, sort_keys=True, ensure_ascii=False)[:600]
    run.recent_calls.append((key, bool(outcome["ok"])))
    run.recent_calls = run.recent_calls[-8:]
    same = 0
    for item in run.recent_calls:
        if item[0] == key and not item[1]:
            same = same + 1
    if same >= 3:
        run.recent_calls = []
        save_message(run.chat["id"], "note", "You have now run the same call three times and it failed each time. Stop repeating it. Read the error text again, find the real cause (check versions, paths, ports, permissions, the exact input), then change your approach: try a different tool or a smaller test, or search the web for the error message.", hidden=1)
        run.emit("notice", {"text": "The same step failed three times, so the agent was told to change its approach."})
        run.want_advice = "The same call failed three times in a row: " + key[:400] + "\nLast error: " + str(outcome.get("text") or "")[:800] + "\nWhat is the real cause, and what should the agent do instead?"
    failures = 0
    for item in run.recent_calls[-6:]:
        if not item[1]:
            failures = failures + 1
    if failures >= 6:
        run.recent_calls = []
        save_message(run.chat["id"], "note", "Six calls in a row failed. Pause, write down in one short paragraph what you know and what you assumed, and verify the assumption with a simple check before continuing.", hidden=1)


TROUBLE_QUOTED = re.compile(r'"[^"\n]{0,200}"|\'[^\'\n]{0,200}\'|«[^»\n]{0,200}»')
TROUBLE_FILE = re.compile(r"[\w./-]+\.(?:html?|jsx?|tsx?|py|css|json|mp4|png|md|txt)\b")
TROUBLE_LINE = re.compile(r"error|fail|refus|did not|not found|exception|traceback|cannot|could not|invalid|missing", re.I)
TROUBLE_WARN, TROUBLE_PUSH, TROUBLE_STOP = 3, 5, 7


def trouble_signature(name, outcome):
    """The same problem seen again, whatever the details: a lint error about different words, a render refused at
    another second, the same crash on another file. One video task hit one such problem 46 times in 44 hours."""
    if outcome.get("ok"):
        return ""
    every = [line.strip() for line in str(outcome.get("text") or "").splitlines() if line.strip()]
    first = next((index for index, line in enumerate(every) if TROUBLE_LINE.search(line)), 0)
    text = " | ".join(every[first:first + 3])
    text = TROUBLE_QUOTED.sub("Q", text)
    text = TROUBLE_FILE.sub("F", text)
    text = re.sub(r"\d+(?:\.\d+)?", "N", text)
    text = re.sub(r"\s+", " ", text).strip()
    return (name + ": " + text)[:180] if text else ""


def repeat_trouble(run, name, outcome):
    """Counts how often the same problem comes back and escalates: change approach, then rethink with the advisor,
    then stop and tell the person instead of burning hours and money in a circle."""
    signature = trouble_signature(name, outcome)
    if not signature:
        return
    counts = getattr(run, "troubles", None)
    if counts is None:
        counts = run.troubles = {}
    counts[signature] = counts.get(signature, 0) + 1
    seen = counts[signature]
    example = str(outcome.get("text") or "")[:900]
    if seen == TROUBLE_WARN:
        save_message(run.chat["id"], "note", "The same problem has now come back " + str(seen) + " times (" + signature + "). Fixing its symptoms one by one is not working. Find what causes all of them at once and fix that, or choose a different way to reach the goal.\nLatest:\n" + example, hidden=1)
        run.emit("notice", {"text": "The same problem came back " + str(seen) + " times, so the agent was told to change its approach."})
        run.want_advice = "The same problem keeps coming back (" + str(seen) + " times): " + signature + "\nLatest output:\n" + example + "\nWhat is the real cause and what should the agent do differently?"
    elif seen == TROUBLE_PUSH:
        save_message(run.chat["id"], "note", "This problem has come back " + str(seen) + " times. Stop and rethink: write down in two sentences why your fixes have not worked, then take a clearly different route (a simpler design, another tool, or removing the part that fails). If the problem is outside your control, stop and tell the user exactly what blocks you and what they can do.", hidden=1)
        run.want_advice = "Fifth repeat of the same problem: " + signature + "\n" + example + "\nPropose a clearly different route."
    elif seen >= TROUBLE_STOP and not getattr(run, "wrap_up", False):
        run.wrap_up = True
        save_message(run.chat["id"], "note", "Stop working on this now: the same problem has come back " + str(seen) + " times and more attempts are only costing the user time and money. Do not call any more tools. Write the user a short, honest report in their language: what is finished, what keeps failing and why you think it fails, and the one or two options they have (for example a different approach, a stronger model, or something they need to provide).", hidden=1)
        run.emit("notice", {"text": "The agent kept hitting the same problem, so it is stopping to report instead of going in circles."})


def sent_chars(run, messages):
    return len(json.dumps(messages, ensure_ascii=False, default=str)) + toolcatalog.size(run.tool_specs or [])


def measured_size(run, messages):
    fallback = llm.estimate_tokens(messages) + llm.tools_size(run.tool_specs)
    return budget.calibrated(sent_chars(run, messages), getattr(run, "last_chars", 0), getattr(run, "last_tokens", 0), fallback)


def learn_size(run, messages, answer):
    tokens = (answer.get("usage") or {}).get("prompt_tokens") or 0
    # llm fills in its own guess when the provider sends no usage; that is not a measurement.
    if tokens and tokens != llm.estimate_tokens(messages):
        run.last_chars = sent_chars(run, messages)
        run.last_tokens = tokens


def context_limit(run):
    if run.model:
        return llm.real_context(run.model)
    return 128000


def friendly_error(text, model=None):
    from app.agent import availability
    reason = availability.classify(text)
    if reason in availability.STICKY or reason == "daily_limit":
        name = (model or {}).get("label") or "The model you picked"
        sentence = availability.describe(reason)[1]
        if model and model.get("own"):
            return name + " is not available: " + sentence + ". It runs on your own API key, so fix it with your provider or pick another model next to the send button."
        if reason == "no_credit":
            return name + " is not available: " + sentence + ". Pick another model next to the send button; the administrator needs to add credit."
        return name + " is not available: " + sentence + ". Pick another model next to the send button."
    status = llm.status_of(text)
    if status == 429:
        return "The AI model has reached its free limit for now. Pick another model next to the send button, or try again later. (" + text[:160] + ")"
    if status in [500, 502, 503, 504]:
        return "The AI model is busy right now. Pick another model next to the send button, or try again in a minute."
    if status in [401, 403]:
        return "The server could not sign in to the AI provider. The administrator needs to check the API key."
    if text.startswith("Connection problem"):
        return "Forkwise could not reach the AI provider (" + text[len("Connection problem: "):][:120] + "). If this keeps happening, the provider address in the server settings is wrong or the provider is down. Pick another model next to the send button."
    return text


def set_fallback_title(run, first_text):
    row = db.one_row("SELECT title FROM chats WHERE id = ?", (run.chat["id"],))
    if row and row["title"] == "New chat":
        title = first_text.strip().split("\n")[0][:60] or "New chat"
        db.update("chats", "id", run.chat["id"], {"title": title})
        run.emit("title", {"title": title})


async def make_title(run, first_text, answer):
    title = first_text.strip().split("\n")[0][:60] or "New chat"
    try:
        if not config.SMALL_MODEL:
            raise ValueError("no separate small model")
        asked = await llm.ask([
            {"role": "system", "content": "Write a short title (2 to 6 words) for this chat, in the same language as the user. Reply with the title only, no quotes."},
            {"role": "user", "content": "User: " + first_text[:1500] + "\n\nAssistant: " + answer[:800]},
        ], max_tokens=40)
        asked = asked.strip().strip('"').strip("'").split("\n")[0]
        if 0 < len(asked) <= 80:
            title = asked
    except Exception:
        pass
    db.update("chats", "id", run.chat["id"], {"title": title})
    run.emit("title", {"title": title})


class StreamGuard:
    """What the model stream checks to stop early: the Stop button, or an answer that has turned into garbage."""

    def __init__(self, run):
        self.run = run

    def is_set(self):
        return self.run.stop_flag.is_set() or getattr(self.run, "garbled", False)


def reset_stream(run):
    run.leak_text = ""
    run.leak_sent = 0
    run.leak_blocked = False
    run.reason_watch = streamguard.Watch()
    run.args_watch = {}
    run.text_watch = streamguard.Watch()


def stop_bad_stream(run, step, why):
    """The stream went bad (a loop, or stray alphabets in a file): stop paying for it and ask again."""
    if getattr(run, "garbled", False):
        return
    run.garbled = True
    run.garble_reason = why
    run.leak_blocked = True
    run.emit("text_reset", {"step": step})


def watch_reasoning(run, step, data):
    watch = getattr(run, "reason_watch", None)
    if watch is None:
        watch = run.reason_watch = streamguard.Watch()
    if watch.add(data) and streamguard.thinking_loops(watch.text):
        stop_bad_stream(run, step, "loop")


def watch_arguments(run, step, index, data):
    watches = getattr(run, "args_watch", None)
    if watches is None:
        watches = run.args_watch = {}
    watch = watches.get(index)
    if watch is None:
        watch = watches[index] = streamguard.Watch(800)
    if not watch.add(data):
        return
    if streamguard.arguments_loop(watch.text):
        stop_bad_stream(run, step, "loop")
    elif rtl_request(run) and garbled(watch.text, getattr(run, "request", "")):
        stop_bad_stream(run, step, "garbled")


def rtl_request(run):
    return len(RTL_SCRIPT.findall(getattr(run, "request", "") or "")) >= 10


def stream_text(run, step, data):
    if getattr(run, "leak_blocked", False):
        return
    run.leak_text = getattr(run, "leak_text", "") + data
    watch = getattr(run, "text_watch", None)
    if watch is not None and watch.add(data) and streamguard.thinking_loops(run.leak_text):
        stop_bad_stream(run, step, "loop")
        return
    if not getattr(run, "garbled", False) and len(run.leak_text) > 80 and garbled(run.leak_text, getattr(run, "request", "")):
        # Take it off the screen at once and stop paying for the rest of it; run_main asks again.
        run.garbled = True
        run.leak_blocked = True
        run.emit("text_reset", {"step": step})
        return
    sent = getattr(run, "leak_sent", 0)
    cut = leaks.first_marker(run.leak_text)
    if cut >= 0:
        if cut > sent:
            run.emit("text", {"step": step, "text": run.leak_text[sent:cut]})
        run.leak_sent = len(run.leak_text)
        run.leak_blocked = True
        return
    end = leaks.safe_end(run.leak_text)
    if end > sent:
        run.emit("text", {"step": step, "text": run.leak_text[sent:end]})
        run.leak_sent = end


def flush_stream(run, step):
    if getattr(run, "leak_blocked", False):
        return
    text = getattr(run, "leak_text", "")
    sent = getattr(run, "leak_sent", 0)
    if len(text) > sent:
        run.emit("text", {"step": step, "text": text[sent:]})
        run.leak_sent = len(text)


def tool_names(specs_list):
    names = []
    for spec in specs_list or []:
        names.append(spec["function"]["name"])
    return names


def recover_calls(answer, specs_list):
    calls = list(answer["tool_calls"])
    content = answer["content"] or ""
    reasoning = answer["reasoning"] or ""
    unknown = []
    leaked = leaks.has_leak(content) or (len(calls) == 0 and leaks.has_leak(reasoning))
    if not leaked and len(calls) == 0:
        found, cleaned = leaks.bare_calls(content, tool_names(specs_list))
        if found:
            for item in found:
                calls.append({"id": "call_" + db.new_id("t"), "type": "function", "function": {"name": item["name"], "arguments": item["arguments"]}})
            # Counted as a leak, so the model's health score still learns that it wrote calls as text.
            return calls, cleaned, reasoning, True, unknown
        if leaks.announced_only(content):
            return calls, re.sub(r"\[?\s*\\text\{[^}]*\}\s*\]?", "", content).strip(), reasoning, True, unknown
    if not leaked:
        return calls, content, reasoning, False, unknown
    if len(calls) == 0:
        found, unknown = leaks.extract_calls(content + "\n" + reasoning, tool_names(specs_list))
        for item in found:
            calls.append({"id": "call_" + db.new_id("t"), "type": "function", "function": {"name": item["name"], "arguments": item["arguments"]}})
    content, extra = leaks.clean(content)
    if leaks.has_leak(reasoning):
        reasoning, more = leaks.clean(reasoning)
        extra = (extra + "\n" + more).strip()
    if extra:
        reasoning = (reasoning + "\n" + extra).strip()
    return calls, content, reasoning, True, unknown


async def handle_delta(run, step, kind, data):
    if kind == "reset":
        reset_stream(run)
        run.emit("text_reset", {"step": step})
    elif kind == "switch":
        if getattr(run, "told_switch", "") != data["label"]:
            run.told_switch = data["label"]
            if data.get("reason"):
                text = data["reason"] + " " + data["label"] + " is answering instead."
            else:
                text = (data.get("from") or "The first model") + " is not answering, so " + data["label"] + " is answering instead."
            run.emit("notice", {"text": text, "kind": "switch", "model": data["label"]})
    elif kind == "text":
        stream_text(run, step, data)
    elif kind == "reasoning":
        if getattr(run, "garbled", False):
            return
        run.emit("reasoning", {"step": step, "text": data})
        watch_reasoning(run, step, data)
    elif kind == "tool_name":
        run.emit("tool_draft", {"step": step, "index": data["index"], "name": data["name"]})
    elif kind == "tool_args":
        run.emit("tool_args", {"step": step, "index": data["index"], "delta": data["delta"]})
        watch_arguments(run, step, data["index"], data["delta"])


def parse_args(call):
    raw = call["function"].get("arguments") or "{}"
    try:
        value = json.loads(raw)
    except ValueError:
        return None, raw
    if not isinstance(value, dict):
        return None, raw
    return value, raw


COMPUTER_SHELL = ["shell", "write_file", "wallpaper"]


def allow_key(name, args):
    if name == "computer":
        if args.get("action") in COMPUTER_SHELL:
            return "computer:shell"
        return "computer:input"
    return name


BATCHABLE = {"read_file", "write_file", "edit_file", "multi_edit", "list_dir", "glob", "grep", "code", "bash", "web_search", "web_fetch", "research", "check_project", "job_output"}
BATCH_MAX = 25
BATCH_ITEM_TEXT = 6000


BATCH_LIST_KEYS = ("calls", "tool_calls", "tools", "steps", "actions", "operations", "requests", "items")


def batch_items(args):
    """Models write the list in many shapes: a JSON string, another key name, one call on its own. Accept them all."""
    items = None
    if isinstance(args, list):
        items = args
    elif isinstance(args, dict):
        for key in BATCH_LIST_KEYS:
            if key in args:
                items = args[key]
                break
        if items is None and (args.get("tool") or args.get("name")):
            items = [args]
    if isinstance(items, str):
        try:
            items = json.loads(items)
        except ValueError:
            return []
    if isinstance(items, dict):
        items = [items]
    if not isinstance(items, list):
        return []
    return [item for item in items if isinstance(item, (dict, str))]


def batch_item(item):
    if isinstance(item, str):
        try:
            item = json.loads(item)
        except ValueError:
            return "", {}
    if not isinstance(item, dict):
        return "", {}
    if isinstance(item.get("function"), dict):
        item = {"tool": item["function"].get("name"), "args": item["function"].get("arguments")}
    name = str(item.get("tool") or item.get("name") or item.get("tool_name") or "").strip()
    sub_args = item.get("args")
    for key in ("arguments", "parameters", "input", "params"):
        if sub_args is None:
            sub_args = item.get(key)
    if isinstance(sub_args, str):
        try:
            sub_args = json.loads(sub_args)
        except ValueError:
            sub_args = {}
    if sub_args is None:
        # The arguments written next to the tool name: {"tool": "read_file", "path": "a.py"}.
        sub_args = {key: value for key, value in item.items() if key not in ("tool", "name", "tool_name", "id", "type")}
    if not isinstance(sub_args, dict):
        sub_args = {}
    return name, sub_args


async def run_batch(run, call, args):
    """Many tool calls in one model step. Each goes through the same rules, hooks, approvals and code checks as a
    call on its own; only the round trips to the model are saved (a site's twelve files in one step, not twelve)."""
    items = batch_items(args)
    if not items:
        return tools.result("calls must be a list like [{\"tool\": \"read_file\", \"args\": {\"path\": \"a.py\"}}]. You sent: " + json.dumps(args, ensure_ascii=False)[:300], ok=False)
    stop_on_error = args.get("stop_on_error", True) is not False
    lines = []
    failed = 0
    done = 0
    for index, item in enumerate(items[:BATCH_MAX]):
        name, sub_args = batch_item(item)
        if isinstance(sub_args, str):
            try:
                sub_args = json.loads(sub_args)
            except ValueError:
                sub_args = {}
        if name not in BATCHABLE or (run.mode == "plan" and name not in specs.READ_ONLY):
            lines.append(str(index + 1) + ". " + (name or "?") + ": not allowed inside batch. Call it on its own.")
            failed = failed + 1
            if stop_on_error:
                break
            continue
        sub = {"id": call["id"] + "-" + str(index + 1), "function": {"name": name, "arguments": json.dumps(sub_args)}}
        _, used, outcome = await execute_call(run, sub, quiet=True)
        track_call(run, name, used, outcome)
        repeat_trouble(run, name, outcome)
        done = done + 1
        text = str(outcome.get("text") or "")
        limit = BATCH_ITEM_TEXT * 2 if name == "read_file" else BATCH_ITEM_TEXT
        lines.append(str(index + 1) + ". " + name + " " + ("ok" if outcome["ok"] else "FAILED") + ": " + tools.short(text, limit))
        run.emit("tool_output", {"id": call["id"], "text": ("ok   " if outcome["ok"] else "FAIL ") + name + " " + str(used.get("path") or used.get("command") or used.get("pattern") or used.get("query") or "")[:120] + "\n"})
        if not outcome["ok"]:
            failed = failed + 1
            if stop_on_error:
                break
    head = str(done) + " call(s) ran" + (", " + str(failed) + " failed" if failed else "") + ("" if len(items) <= BATCH_MAX else ", only the first " + str(BATCH_MAX) + " were run") + "."
    if failed and stop_on_error and len(lines) < len(items[:BATCH_MAX]):
        head = head + " Stopped at the first failure; the calls after it did not run."
    return tools.result(head + "\n\n" + "\n\n".join(lines), ok=failed == 0, meta={"batch": done, "failed": failed})


async def execute_call(run, call, quiet=False):
    name = call["function"]["name"]
    args, raw = parse_args(call)
    if args is None:
        return name, {}, tools.result("Your arguments for " + name + " were not valid JSON. Send them again as one JSON object. What you sent began with: " + raw[:200], ok=False)
    toolcatalog.coerce((getattr(run, "full_specs", None) or {}).get(name), args)
    if not quiet:
        run.emit("tool_start", {"id": call["id"], "name": name, "args": args})
    if name == "batch":
        return name, args, await run_batch(run, call, args)
    shown = toolcatalog.gate(run, name, args)
    if shown is not None:
        toolcatalog.promote(run, name)
        return name, args, tools.result(shown, meta={"schema": True})
    if run.mode == "plan" and name == "task":
        args["agent"] = "explore"
    must = integrations.always_ask(name, args, getattr(run, "grants", ()))
    ask_first = must or (run.mode == "ask" and tools.needs_approval(name, args))
    check = await check_tool(run, name, args)
    if check.get("decision") == "deny":
        return name, args, tools.result("Not allowed: " + (check.get("reason") or "a rule refuses this call.") + " Do it another way, or tell the user why it cannot be done.", ok=False, meta={"denied": True, "rule": check.get("reason", "")})
    if check.get("decision") == "allow" and not must:
        ask_first = False
    forced = check.get("decision") == "ask" and not run.unattended
    if forced:
        ask_first = True
    key = allow_key(name, args)
    if name == "computer" and key not in run.allowed:
        from app.routes import desktop
        ask_first = ask_first or desktop.must_confirm(run.user, args)
    if ask_first and (must or forced or key not in run.allowed):
        answer = await run.wait_for_user(call["id"], "approval", {"name": name, "args": args, "always": not must})
        if answer == "always" and not must:
            run.allowed.append(key)
            db.update("chats", "id", run.chat["id"], {"allowed_tools": db.dump_json(run.allowed)})
        elif answer != "allow" and answer != "always":
            note = "The user denied this action."
            if run.unattended:
                note = "This action needs the user's approval and nobody is here to give it. Skip it and say so in your report."
            elif isinstance(answer, str) and answer not in ["deny", ""]:
                note = note + " Their note: " + answer
            return name, args, tools.result(note, ok=False, meta={"denied": True})
    outcome = await call_tool(run, name, args, call["id"])
    return name, args, outcome


# Calls that only read and touch no shared state. A run of two or more of them in one turn executes concurrently:
# for k calls with i.i.d. durations the wait drops from k*mean to E[max]; for exponential durations that is
# mean*H_k, a k/H_k speedup (1.92x at k=4). Results are still saved and shown in the order the model asked for.
PARALLEL_SAFE = {"read_file", "list_dir", "glob", "grep", "code", "web_search", "web_fetch", "research", "job_output"}


def scope_of(args):
    """The folders and files a writing helper owns, normalised (no ./, no trailing /)."""
    paths = (args or {}).get("paths") or []
    if isinstance(paths, str):
        paths = [paths]
    found = []
    for item in paths:
        text = str(item).strip().replace("\\", "/").lstrip("./").rstrip("/")
        if text.startswith("workspace/"):
            text = text[len("workspace/"):]
        if text:
            found.append(text)
    return found


def overlaps(left, right):
    """Two scopes overlap when one path is the other or lies inside it."""
    for a in left:
        for b in right:
            if a == b or a.startswith(b + "/") or b.startswith(a + "/"):
                return True
    return False


def parallel_groups(run, calls):
    groups = []
    current = []
    owned = []
    for call in calls:
        name = call["function"]["name"]
        args, _ = parse_args(call)
        safe = name in PARALLEL_SAFE and args is not None and name not in getattr(run, "stubbed", set())
        if name == "task" and args is not None and run.mode != "plan":
            definition = agents.available(run).get(args.get("agent") or "explore")
            safe = definition is not None and agents.read_only(definition)
            scope = scope_of(args)
            if definition is not None and not safe and scope and not any(overlaps(scope, other) for other in owned):
                # Writing helpers with separate files cannot step on each other: they run side by side, like
                # parallel agents in their own worktrees, and each is held to its own paths.
                safe = True
                owned.append(scope)
        if safe and run.mode != "ask" and not integrations.always_ask(name, args):
            current.append(call)
            continue
        if len(current) > 1:
            groups.append(current)
        current = []
        owned = []
    if len(current) > 1:
        groups.append(current)
    return groups


async def prefetch_parallel(run, calls):
    found = {}
    for group in parallel_groups(run, calls):
        results = await asyncio.gather(*(execute_call(run, call) for call in group), return_exceptions=True)
        for call, item in zip(group, results):
            if isinstance(item, Exception):
                item = (call["function"]["name"], {}, tools.result(type(item).__name__ + ": " + str(item)[:300], ok=False))
            found[call["id"]] = item
    return found


def bad_tool_position(text, specs):
    if "invalid JSON schema" not in text and "function.parameters" not in text:
        return -1
    named = re.search(r"tool ([A-Za-z0-9_-]+)", text)
    if named:
        for position in range(len(specs)):
            if specs[position]["function"]["name"] == named.group(1):
                return position
    indexed = re.search(r"tools\[([0-9]+)\]", text)
    if indexed and int(indexed.group(1)) < len(specs):
        return int(indexed.group(1))
    return -1


async def project_map_note(run):
    """In a project of 25 or more source files the agent starts with a map of it (the most used files and their
    main functions), the way an engineer looks around before changing anything. Given again only when the project
    changed since the last map."""
    if run.local:
        return
    from app.agent import codeintel
    try:
        text = await asyncio.wait_for(asyncio.to_thread(codeintel.map_note, sandbox.host_root(run.wid)), timeout=25)
    except Exception:
        return
    if text:
        save_message(run.chat["id"], "note", text + "\nUse code (search, find, refs, outline, impact) to go deeper before you read whole files.", hidden=1)


def steady_model(run):
    """The model for this turn. While the chosen model cannot answer, the backup that took over keeps the task:
    one model, one style, and no 45-second wait for a new backup at every turn. The chosen model comes back by
    itself once its cool-down ends (it is tried again first, at most once per cool-down)."""
    backup = getattr(run, "backup_model", None)
    if backup and run.model and llm.cooling(run.model) and not llm.cooling(backup):
        return backup
    run.backup_model = None
    return run.model


def remember_backup(run, answer):
    used = (answer or {}).get("model_key") or ""
    if not used or not run.model or run.model.get("own"):
        return
    if used == run.model["key"]:
        run.backup_model = None
        return
    found = next((item for item in config.MODELS if item["key"] == used), None)
    if found is not None and (getattr(run, "backup_model", None) or {}).get("key") != used:
        # Keep the plan limits of the chosen model (a free plan keeps falling back to free models only).
        run.backup_model = dict(found, plan_scope=run.model.get("plan_scope"))


async def model_turn(run, step):
    messages = build_context(run)
    estimate = measured_size(run, messages)
    if estimate > max(budget.ceiling(context_limit(run)), run.compact_floor):
        done = await compact(run)
        if done:
            messages = build_context(run)
            estimate = measured_size(run, messages)
            run.compact_floor = estimate + int(context_limit(run) * 0.12)
    run.emit("context", {"tokens": estimate, "limit": context_limit(run)})

    async def on_delta(kind, data):
        await handle_delta(run, step, kind, data)

    answer = None
    chosen = getattr(run, "next_model", None) or steady_model(run)
    temperature = getattr(run, "next_temperature", None)
    if temperature is None:
        temperature = llm.default_temperature(chosen, rtl_request(run))
    run.next_model = None
    run.next_temperature = None
    for attempt in range(4):
        if attempt > 0:
            run.emit("text_reset", {"step": step})
        reset_stream(run)
        run.garbled = False
        try:
            offered = None if getattr(run, "wrap_up", False) else run.tool_specs
            answer = await llm.stream_chat(chosen, messages, tools=offered, on_delta=on_delta, temperature=temperature, stop_flag=StreamGuard(run), effort=run.effort)
            flush_stream(run, step)
            learn_size(run, messages, answer)
            remember_backup(run, answer)
            break
        except llm.ModelError as problem:
            if llm.is_overflow(str(problem)):
                if attempt < 2:
                    await compact(run, True)
                    messages = build_context(run)
                    run.emit("context", {"tokens": llm.estimate_tokens(messages), "limit": context_limit(run)})
                    continue
            bad = bad_tool_position(str(problem), run.tool_specs)
            if bad < 0 or attempt == 3:
                raise
            removed = run.tool_specs.pop(bad)
            run.emit("notice", {"text": "Turned off the tool " + removed["function"]["name"] + " for this task because the AI provider rejected its definition."})
    return answer


SOURCE_TYPES = [".js", ".jsx", ".ts", ".tsx", ".vue", ".svelte", ".py", ".cs", ".go", ".rs", ".java", ".php", ".rb", ".kt", ".dart", ".html", ".css"]
APP_TYPES = [".jsx", ".tsx", ".vue", ".svelte", ".html"]
SERVER_WORDS = ["dev", "start", "serve", "uvicorn", "flask", "node ", "python -m http", "vite", "next", "dotnet run", "npm run", "pnpm", "gunicorn", "php -s"]


TINY_EDIT_LINES = 2
TINY_WINDOW = 12
TINY_SHARE = 9


def tiny_edit_check(run, name, outcome):
    """Many one-line edits in a row is slow and expensive building: each costs a full model step. After a window of
    mostly tiny edits the agent is told to plan the rest of the change and write it in one go."""
    if name not in ("edit_file", "multi_edit", "write_file") or not outcome["ok"]:
        return
    meta = outcome.get("meta") or {}
    size = int(meta.get("added") or 0) + int(meta.get("removed") or 0)
    log = getattr(run, "edit_sizes", None)
    if log is None:
        log = run.edit_sizes = []
    log.append(size)
    recent = log[-TINY_WINDOW:]
    if len(recent) == TINY_WINDOW and len(log) % TINY_WINDOW == 0 and sum(1 for item in recent if item <= TINY_EDIT_LINES) >= TINY_SHARE:
        save_message(run.chat["id"], "note", "Your last " + str(TINY_WINDOW) + " edits changed one or two lines each. That is the slowest way to build: every edit is a full step. Stop and list everything the feature or file still needs, then make all of it at once: rewrite the file completely with write_file, or put every change into one multi_edit, or write several files in one batch call. Then run and check once.", hidden=1)
        run.emit("notice", {"text": "Many one-line edits in a row, so the agent was told to write the rest in one go."})


def track_call(run, name, args, outcome):
    tiny_edit_check(run, name, outcome)
    if name == "screenshot" and outcome["ok"] and (outcome.get("meta") or {}).get("image"):
        run.last_shot = outcome["meta"]["image"]
    if not hasattr(run, "wrote"):
        run.wrote = {}
        run.last_cmd = None
        run.served = False
    if name == "write_file" and outcome["ok"]:
        path = str(args.get("path") or "")
        run.wrote[path] = str(args.get("content") or "").count("\n") + 1
    if name in ["edit_file", "multi_edit"] and outcome["ok"]:
        path = str(args.get("path") or "")
        if path not in run.wrote:
            run.wrote[path] = 0
    if name == "preview" and outcome["ok"]:
        run.served = True
    if name == "computer" and args.get("action") == "chrome":
        run.served = True
    if name == "bash":
        command = str(args.get("command") or "")
        if args.get("run_in_background"):
            lowered = command.lower()
            for word in SERVER_WORDS:
                if word in lowered:
                    run.served = True
        else:
            run.last_cmd = {"command": command[:160], "ok": bool(outcome["ok"]), "code": (outcome.get("meta") or {}).get("code")}


def ending(path):
    lowered = path.lower()
    for kind in SOURCE_TYPES:
        if lowered.endswith(kind):
            return kind
    return ""


PLACEHOLDER = re.compile(r"lorem ipsum|dolor sit amet|coming soon|\bTODO\b|\bFIXME\b|placeholder text|your (company|brand) name|insert (text|content|image) here|به\u200c?زودی|متن (نمونه|آزمایشی)|اینجا (متن|محتوا)", re.I)
DEAD_LINK = re.compile(r"""href=["']#["']|href=\{?["']#["']\}?""")
PERSIAN_DIGITS = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")
ASKED_PAGES = re.compile(r"(\d{1,3})\s*(?:(?:-|to|تا)\s*(\d{1,3})\s*)?(?:pages?\b|screens?\b|صفحه|صفحه\u200cای|پیج)", re.I)


def asked_pages(text):
    found = ASKED_PAGES.search(str(text or "").translate(PERSIAN_DIGITS))
    if not found:
        return 0
    number = int(found.group(2) or found.group(1))
    if number < 3 or number > 200:
        return 0
    return number


def page_files(sources):
    pages = []
    for path in sources:
        lowered = path.lower().replace("\\", "/")
        name = lowered.rsplit("/", 1)[-1]
        if name.startswith("_") or "/components/" in lowered or "/layout" in lowered:
            continue
        if "/pages/" in lowered or "/views/" in lowered or "/screens/" in lowered or "/routes/" in lowered:
            if ending(path) in APP_TYPES + [".js", ".ts"]:
                pages.append(path)
        elif "/app/" in lowered and name.split(".")[0] == "page":
            pages.append(path)
        elif lowered.endswith(".html") and "/node_modules/" not in lowered and "/dist/" not in lowered and "/build/" not in lowered:
            pages.append(path)
    return pages


def content_problems(run, sources):
    found = []
    dead = []
    for path in sources[:300]:
        try:
            target = sandbox.resolve(run.wid, path)
            if not target.is_file() or target.stat().st_size > 400000:
                continue
            text = target.read_text(encoding="utf-8", errors="replace")
        except Exception:
            continue
        match = PLACEHOLDER.search(text)
        if match:
            found.append(path + " (" + match.group(0)[:30] + ")")
        if ending(path) in APP_TYPES + [".js", ".ts"] and len(DEAD_LINK.findall(text)) >= 2:
            dead.append(path)
    problems = []
    if found:
        problems.append("Placeholder or unfinished content is still in the project: " + ", ".join(found[:8]) + ". A finished commercial project has real, specific text everywhere (no lorem ipsum, TODO or coming soon). Write the real content.")
    if dead:
        problems.append("Links that go nowhere (href=\"#\") in: " + ", ".join(dead[:8]) + ". Point every link and button at a real page or action, and build the pages they lead to.")
    return problems


CLAIMS_TESTS = re.compile(r"(all|every)\s+(the\s+)?tests?\s+(pass|passed|succeed|green)|tests?\s+(all\s+)?pass(ed)?\b|\u062a\u0633\u062a(\u200c|\s)?\u0647\u0627.{0,30}(\u0645\u0648\u0641\u0642|\u0627\u0646\u062c\u0627\u0645 \u0634\u062f|\u067e\u0627\u0633)", re.I)
CLAIMS_PUSH = re.compile(r"(pushed|uploaded|published)\s+(it\s+)?to\s+github|\u06af\u06cc\u062a\s?\u0647\u0627\u0628.{0,40}(\u0630\u062e\u06cc\u0631\u0647|\u0642\u0631\u0627\u0631|\u0645\u0646\u062a\u0634\u0631)", re.I)
TEST_RUNNERS = re.compile(r"\b(pytest|unittest|npm (run )?test|pnpm (run )?test|yarn test|vitest|jest|go test|cargo test|playwright test|node --test|bun test|npm run build|vite build)\b")


def honesty_problems(run):
    """The final answer must not claim checks that never happened."""
    text = getattr(run, "final_text", "") or ""
    commands = getattr(run, "commands", [])
    problems = []
    if CLAIMS_TESTS.search(text) and not any(code == 0 and TEST_RUNNERS.search(command) for command, code in commands):
        problems.append("Your answer says tests passed, but no test or build command ran successfully in this task. Run the real tests (or a build) now and report the actual result, or remove the claim.")
    if CLAIMS_PUSH.search(text) and not getattr(run, "pushed", False):
        problems.append("Your answer says the code is on GitHub, but nothing was pushed. Use the github tool (action publish) or say plainly that it was not pushed.")
    return problems


def project_roots_of(paths):
    """The project folders the agent worked in: the first folder of each path, or "" for files at the top."""
    roots = {}
    for path in paths:
        clean = str(path).replace("\\", "/").lstrip("./")
        head = clean.split("/", 1)[0] if "/" in clean else ""
        roots.setdefault(head, []).append(clean[len(head) + 1:] if head else clean)
    return roots


def edit_lint(run, path):
    """Right after an edit: the mistakes in that file, and a second router if the file just made one."""
    try:
        target = sandbox.resolve(run.wid, path)
        if not target.is_file() or target.stat().st_size > 400000:
            return []
        text = target.read_text(encoding="utf-8", errors="replace")
        found = weblint.file_problems(path, text)
        if str(path).endswith(".css"):
            folder = target.parent
            for _ in range(5):
                if (folder / "package.json").exists():
                    rel = target.relative_to(folder).as_posix()
                    found.extend(weblint.css_problems(rel, text, weblint.read(folder / "package.json") or ""))
                    break
                if folder == sandbox.host_root(run.wid):
                    break
                folder = folder.parent
        if str(path).endswith(".py"):
            folder = target.parent
            for _ in range(4):
                if (folder / "requirements.txt").exists():
                    mine = target.relative_to(folder).as_posix()
                    files = [("requirements.txt", weblint.read(folder / "requirements.txt")), (mine, text)]
                    found.extend(weblint.python_problems(files))
                    break
                if folder == sandbox.host_root(run.wid):
                    break
                folder = folder.parent
        if weblint.routers_in([(path, text)]):
            clean = str(path).replace("\\", "/").lstrip("./")
            head = clean.split("/", 1)[0] if "/" in clean else ""
            root = sandbox.resolve(run.wid, head) if head else sandbox.host_root(run.wid)
            files = []
            for rel, full in weblint.walk(root):
                if rel.endswith(weblint.WEB_SOURCE):
                    files.append((rel, weblint.read(full)))
            makers = weblint.routers_in(files)
            if len(makers) > 1:
                found.append("This makes a second router: " + ", ".join(makers[:4]) + " each create one. React stops with an error and the page goes white. Keep only the <BrowserRouter> in main.jsx; App.jsx should use <Routes> and <Route> only.")
        return found
    except Exception:
        return []


def lint_problems(run, sources):
    """weblint over every project the agent wrote to (the size check only looks at files it wrote itself)."""
    problems = []
    request = getattr(run, "request", "")
    for head, inside in list(project_roots_of(sources).items())[:4]:
        try:
            root = sandbox.resolve(run.wid, head) if head else sandbox.host_root(run.wid)
            if head == "" and len(list(root.iterdir())) > 60:
                continue
            problems.extend(weblint.project_problems(root, request, set(inside)))
        except Exception:
            traceback.print_exc()
    seen = []
    for item in problems:
        if item not in seen:
            seen.append(item)
    return seen[:8]


def finish_problems(run):
    wrote = getattr(run, "wrote", {})
    problems = honesty_problems(run)
    if unfinished(run.todos):
        left = []
        for item in run.todos:
            if item.get("status") != "completed":
                left.append(str(item.get("content") or "")[:80])
        problems.append("These items on your task list are not done: " + "; ".join(left[:6]) + ". Do them, or mark the list honestly and say why in your summary.")
    sources = []
    for path in wrote:
        if ending(path) and wrote[path] > 0:
            sources.append(path)
    if len(sources) < 3:
        return problems
    wanted = asked_pages(getattr(run, "request", ""))
    if wanted:
        built = page_files(sources)
        if len(built) < wanted:
            problems.append("The user asked for " + str(wanted) + " pages and you built " + str(len(built)) + ". Build every page with real content, link them all from the navigation or footer, and open each one to check it.")
    if not run.local:
        problems.extend(content_problems(run, sources))
    if not run.local:
        problems.extend(lint_problems(run, sources))
    app_files = []
    has_pages = False
    for path in sources:
        lowered = path.lower().replace("\\", "/")
        if ending(path) in APP_TYPES:
            app_files.append(path)
        if "/pages/" in lowered or "/routes/" in lowered or "/views/" in lowered or "/app/" in lowered or "/screens/" in lowered:
            has_pages = True
    if len(app_files) >= 1 and len(app_files) < 4 and not has_pages and len(sources) >= 4:
        problems.append("The user interface is only " + str(len(app_files)) + " file(s) with no pages folder. Unless the user asked for one simple page, build it as a real app: a router, a pages folder with one file per page, shared components, and an api or services layer.")
    if app_files and not getattr(run, "served", False):
        problems.append("You built a user interface but never started it. Start the app with the service tool, open it with preview or the browser, look at a screenshot at desktop and phone width, and fix what is broken.")
    last = getattr(run, "last_cmd", None)
    if last and not last["ok"]:
        problems.append("Your last command failed (exit code " + str(last["code"]) + "): " + last["command"] + ". Fix the cause and run it again. If it cannot work here (for example a missing runtime), install the runtime or explain clearly in your summary.")
    readme = False
    for path in wrote:
        if path.lower().endswith("readme.md"):
            readme = True
    if len(sources) >= 8 and not readme and not run.local:
        problems.append("There is no README. Add one with what the project is, how to install, configure and run it, and the main features.")
    return problems


INTENT = re.compile(r"(\b(let me(?! know)|let's|i'll(?! be)|i will|i am going to|i'm going to|now i|next,? i|next step|then i)\b[^\n]{0,200}$)|((حالا|اکنون|در ادامه|بعد|سپس|الان)[^\n]{0,160}(می\u200cکنم|میکنم|می‌سازم|میسازم|می‌نویسم|مینویسم|اجرا)[^\n]{0,60}$)", re.I)


def announced_more(content):
    tail = content.strip()[-320:]
    if tail.endswith("?") or tail.endswith("\u061f"):
        return False
    return bool(INTENT.search(tail))


class StopRun(Exception):
    """A hook refused the message: the run ends quietly."""


async def prompt_core(event):
    return {"text": event["text"], "notes": []}


async def run_main(run, first_text):
    # The concurrency slot is freed here, whatever happens inside: normal finish, error,
    # approval timeout (wait_for_user returns and the run ends), user stop, or the task being
    # cancelled outright (CancelledError is not caught by _run_main's handlers).
    try:
        await _run_main(run, first_text)
    finally:
        run.done = True
        if not run.finished_at:
            run.finished_at = time.time()
        _release(run.id, run.chat["id"])


async def _run_main(run, first_text):
    status = "done"
    error_text = ""
    final_text = ""
    try:
        run.request = first_text
        if run.local:
            run.local_notes = await local.project_notes(run)
        if run.model and capability.verdict(run.model.get("key", "")) == "weak":
            small_model_note(run)
        run.engine = build_engine(run)
        submitted = await run.engine.emit(run, "prompt.submit", {"text": first_text}, prompt_core)
        if submitted.get("blocked"):
            run.emit("notice", {"text": submitted["blocked"][:600]})
            raise StopRun()
        for note in submitted.get("notes") or []:
            save_message(run.chat["id"], "note", note, hidden=1)
        await project_map_note(run)
        before = await checkpoints.snapshot(run.wid, "before: " + first_text[:80])
        db.update("runs", "id", run.id, {"checkpoint_before": before})
        run.emit("checkpoint", {"commit": before})
        nudges = 0
        repairs = 0
        empties = 0
        gates = 0
        promised = 0
        relanguaged = 0
        step = 0
        while step < config.MAX_STEPS:
            step = step + 1
            if run.stop_flag.is_set():
                status = "stopped"
                break
            absorb_inbox(run)
            if run.tools_changed:
                await refresh_tools(run)
                run.tools_changed = False
            run.emit("step", {"step": step})
            answer = await model_turn(run, step)
            run.tokens_in = run.tokens_in + answer["usage"]["prompt_tokens"]
            run.tokens_out = run.tokens_out + answer["usage"]["completion_tokens"]
            charge(run, answer)
            calls, content, reasoning, leaked, unknown = recover_calls(answer, run.tool_specs)
            run.last_turn_text = (content or "") + "\n" + (reasoning or "")
            if getattr(run, "garbled", False) and not run.stop_flag.is_set():
                run.garbled = False
                why = getattr(run, "garble_reason", "") or "alphabets"
                run.garble_reason = ""
                if relanguaged < 3:
                    relanguaged = relanguaged + 1
                    bad_key = answer.get("model_key") or (run.model or {}).get("key", "")
                    if why == "loop":
                        ask_again(run, bad_key, "The model got stuck repeating itself.")
                        note = LOOP_NOTE
                    elif why == "garbled":
                        ask_again(run, bad_key, "The file being written turned into a mix of alphabets.")
                        note = GARBLED_FILE_NOTE
                    else:
                        note = ask_again(run, bad_key, "The answer turned into a mix of alphabets.")
                    save_message(run.chat["id"], "note", note, hidden=1)
                    continue
                if why == "loop":
                    content = "I could not finish this: the AI model kept repeating itself. Please choose another model in the model picker and send the message again."
                else:
                    content = "I could not write a clean answer: the AI model kept mixing alphabets. Please choose another model in the model picker and send the message again."
                calls = []
            if answer.get("model_key"):
                good_turn = (bool(calls) and not unknown) or (bool(content.strip()) and not leaked)
                llm.record_turn(answer["model_key"], good_turn)
                if capability.record(answer["model_key"], good_turn) == "weak":
                    small_model_note(run)
            if run.stop_flag.is_set():
                calls = []
            said_meta = {"model": answer.get("model_key") or (run.model or {}).get("key", "")}
            if getattr(run, "continuing", False) and content.strip():
                said_meta["continues"] = True
            run.continuing = False
            message_id = save_message(run.chat["id"], "assistant", content, reasoning, calls, meta=said_meta)
            run.emit("assistant", {"step": step, "id": message_id, "content": content, "reasoning": reasoning, "tool_calls": calls, "meta": said_meta})
            run.emit("usage", {"tokens_in": run.tokens_in, "tokens_out": run.tokens_out})
            if content.strip():
                final_text = content
            if run.stop_flag.is_set():
                status = "stopped"
                break
            if run.limit > 0 and run.used_before + db.counted_tokens(run.tokens_in, run.tokens_out) >= run.limit * max(1.0, config.FINISH_GRACE):
                # The task started under the limit and was allowed to run past it to finish; this is the hard stop.
                run.emit("notice", {"text": "You reached today's usage limit, so the task stopped here. It resets tomorrow, or upgrade your plan for more."})
                status = "stopped"
                break
            if run.money_left is not None and run.cost >= run.money_left:
                state = plans.limit_state(run.user)
                state["blocked"] = state["blocked"] or ("week" if state["week"]["left"] is not None and state["week"]["left"] <= run.cost else "day")
                run.emit("notice", {"text": "This task reached your plan's limit, so it stopped here. " + plans.blocked_message(state)})
                status = "stopped"
                break
            if len(calls) == 0:
                if len(run.inbox) > 0:
                    continue
                if leaked and repairs < 5:
                    repairs = repairs + 1
                    save_message(run.chat["id"], "note", leaks.repair_note(tool_names(run.tool_specs), unknown), hidden=1)
                    continue
                if answer["finish"] in ["length", "interrupted"] and nudges < 3:
                    nudges = nudges + 1
                    why = "it was too long" if answer["finish"] == "length" else "the connection to the AI provider broke"
                    cut = answer.get("cut_calls") or []
                    run.continuing = not answer.get("tool_calls") and bool(content.strip()) and not cut
                    if cut:
                        first = cut[0]
                        target = (" for " + first["path"]) if first.get("path") else ""
                        note = ("Your " + first["name"] + target + " was cut off after " + str(first["chars"]) + " characters because " + why + ", so it did not run and nothing was written. "
                                "Do not send it whole again: it will be cut again. Write it in parts of at most about 300 lines: write_file with the first part and more: true, "
                                "then write_file with append: true for each next part (the last one without more). Or split it into smaller files (components, modules).")
                    else:
                        note = "Your answer was cut off because " + why + ". Continue exactly where you stopped, without repeating anything. Write big files in smaller parts."
                    save_message(run.chat["id"], "note", note, hidden=1)
                    continue
                if not content.strip() and answer["finish"] not in ["length", "interrupted"] and empties < 2:
                    empties = empties + 1
                    save_message(run.chat["id"], "note", "Your last turn ended with no answer and no tool call. Continue the task: call the next tool, or write your final answer to the user.", hidden=1)
                    continue
                drift = language_problem(getattr(run, "request", ""), content)
                if drift and relanguaged < 3:
                    relanguaged = relanguaged + 1
                    # The bad answer leaves the context: a model shown its own garbled text copies it again.
                    retract(run, message_id, step)
                    ask_again(run, said_meta.get("model", ""), "The answer was not cleanly in the user's language.")
                    save_message(run.chat["id"], "note", drift, hidden=1)
                    continue
                if run.mode != "plan" and content.strip() and announced_more(content) and promised < 4 and run.changed:
                    promised = promised + 1
                    save_message(run.chat["id"], "note", "You wrote what you will do next but did not call a tool, so nothing happened and the task is not finished. Do it now with a real tool call. Only write a final summary when everything is done and verified.", hidden=1)
                    continue
                if run.mode != "plan" and run.changed and gates < 3 and not run.stop_flag.is_set() and not getattr(run, "wrap_up", False):
                    run.final_text = content
                    problems = finish_problems(run)
                    if not problems and not run.local and getattr(run, "wrote", None):
                        try:
                            problems = await verifier.verify(run)
                        except Exception as problem:
                            problems = []
                            run.emit("notice", {"text": "Verification could not run: " + str(problem)[:160]})
                        if not problems:
                            run.verified = True
                            run.emit("notice", {"text": "Verified: build, tests and services passed."})
                    if not problems and not run.local:
                        try:
                            problems = await verifier.verify_documents(run)
                        except Exception as problem:
                            problems = []
                            run.emit("notice", {"text": "Document check could not run: " + str(problem)[:160]})
                    if not problems and not run.local:
                        try:
                            problems = await verifier.verify_site(run)
                        except Exception as problem:
                            problems = []
                            run.emit("notice", {"text": "Site check could not run: " + str(problem)[:160]})
                    if not problems and not run.local:
                        decks = {path: item["slides"] for path, item in (getattr(run, "doc_stats", {}) or {}).items() if "slides" in item}
                        problems = claims.check(content, lambda path: sandbox.resolve(run.wid, path).exists(), decks)
                    if problems:
                        gates = gates + 1
                        run.emit("notice", {"text": "Checking the work before finishing: " + str(len(problems)) + " thing(s) to fix."})
                        save_message(run.chat["id"], "note", "Before you finish, check your work. An automatic review found these problems:\n- " + "\n- ".join(problems) + "\nFix them now and verify by running the project. Then give your final summary. If something truly cannot be done here, say so plainly in the summary.", hidden=1)
                        continue
                if run.mode != "plan" and unfinished(run.todos) and nudges < 4 and answer["finish"] != "length" and not getattr(run, "wrap_up", False):
                    nudges = nudges + 1
                    note = "Your task list still has unfinished items. Continue working until every item is completed and verified, then update the list. If an item is truly impossible, mark the list honestly and explain why."
                    save_message(run.chat["id"], "note", note, hidden=1)
                    continue
                break
            end_turn = False
            prefetched = await prefetch_parallel(run, calls)
            for call in calls:
                if run.stop_flag.is_set() and call["id"] not in prefetched:
                    save_message(run.chat["id"], "tool", "[stopped by the user]", tool_call_id=call["id"], name=call["function"]["name"], meta={"ok": False})
                    run.emit("tool_end", {"id": call["id"], "ok": False, "text": "Stopped", "meta": {}})
                    continue
                if call["id"] in prefetched:
                    name, args, outcome = prefetched[call["id"]]
                else:
                    name, args, outcome = await execute_call(run, call)
                track_call(run, name, args, outcome)
                meta = outcome["meta"]
                meta["ok"] = outcome["ok"]
                save_message(run.chat["id"], "tool", outcome["text"], tool_call_id=call["id"], name=name, meta=meta)
                warn_if_stuck(run, name, args, outcome)
                repeat_trouble(run, name, outcome)
                run.emit("tool_end", {"id": call["id"], "ok": outcome["ok"], "text": outcome["text"][:6000], "meta": meta})
                if outcome["end_turn"]:
                    end_turn = True
            await after_step(run)
            if end_turn:
                break
        if step >= config.MAX_STEPS:
            run.emit("notice", {"text": "Stopped after " + str(config.MAX_STEPS) + " steps. Send a message to continue."})
        elif status == "done" and not final_text.strip() and step > 1:
            run.emit("notice", {"text": "The model stopped without a final answer. Send \"continue\" and it picks up where it stopped."})
    except StopRun:
        status = "stopped"
    except llm.ModelError as problem:
        status = "error"
        error_text = str(problem)
        run.emit("error", {"text": friendly_error(error_text, getattr(run, "model", None))})
        set_fallback_title(run, first_text)
    except Exception as problem:
        status = "error"
        error_text = type(problem).__name__ + ": " + str(problem)
        traceback.print_exc()
        run.emit("error", {"text": error_text[:1000]})
    try:
        after = await checkpoints.snapshot(run.wid, "after: " + first_text[:80])
        db.update("runs", "id", run.id, {"checkpoint_after": after})
        if run.changed and not run.local:
            files = await checkpoints.changed_files(run.wid, db.one_row("SELECT checkpoint_before FROM runs WHERE id = ?", (run.id,))["checkpoint_before"])
            run.emit("changes", {"files": files})
            proof = build_proof(run, status, files)
            if proof is not None:
                attach_proof(run, proof)
        async def turn_core(event):
            return None
        if getattr(run, "engine", None) is not None:
            await run.engine.emit(run, "turn.end", {"status": status, "changed": run.changed}, turn_core)
    except Exception:
        traceback.print_exc()
    db.update("runs", "id", run.id, {"status": status, "error": error_text, "ended_at": db.now(), "tokens_in": run.tokens_in, "tokens_out": run.tokens_out})
    db.update("chats", "id", run.chat["id"], {"updated_at": db.now()})
    # Work on the person's own API key is paid by them, so it doesn't count toward the plan's daily allowance.
    if run.model and run.model.get("own"):
        db.add_usage(run.user["id"], 0, 0, True)
    else:
        db.add_usage(run.user["id"], run.tokens_in, run.tokens_out, True)
    try:
        db.add_cost(run.user["id"], getattr(run, "cost", 0.0), getattr(run, "cached_tokens", 0))
        if not (run.model and run.model.get("own")) and not run.user.get("is_admin"):
            used = plans.charge_overflow(run.user, getattr(run, "cost", 0.0), getattr(run, "plan_left", None))
            if used > 0:
                run.emit("notice", {"text": "This task used $" + format(used, ".2f") + " of your extra usage credits."})
    except Exception:
        traceback.print_exc()
    chat = db.one_row("SELECT title FROM chats WHERE id = ?", (run.chat["id"],))
    if chat and chat["title"] == "New chat":
        await make_title(run, first_text, final_text)
    run.done = True
    run.finished_at = time.time()
    _release(run.id, run.chat["id"])
    run.emit("done", {"status": status})


def build_proof(run, status, files):
    """What really happened, shown under the final answer: which checks ran and passed, where to see the result,
    what changed and what it cost. Forkwise does not only say "done"; it shows the evidence."""
    if not run.changed or run.mode == "plan":
        return None
    checks = []
    if getattr(run, "verified", False):
        checks.append({"ok": True, "text": "Independent check passed: build, tests and running services"})
    elif getattr(run, "wrote", None):
        checks.append({"ok": False, "text": "The independent build and test check did not pass"})
    tested = [(command, code) for command, code in getattr(run, "commands", []) if TEST_RUNNERS.search(command)]
    if tested:
        command, code = tested[-1]
        checks.append({"ok": code == 0, "text": ("Passed: " if code == 0 else "Failed: ") + command[:90]})
    for path, item in (getattr(run, "doc_stats", None) or {}).items():
        size = (str(item["slides"]) + " slides") if "slides" in item else (str(item.get("pages")) + " pages" if item.get("pages") else "")
        checks.append({"ok": True, "text": "Document checked: " + str(path)[-60:] + (" (" + size + ")" if size else "")})
    if getattr(run, "served", False):
        checks.append({"ok": True, "text": "The app was started and opened in the browser"})
    if getattr(run, "last_shot", ""):
        checks.append({"ok": True, "text": "Looked at the result in a screenshot"})
    if getattr(run, "wrap_up", False):
        checks.append({"ok": False, "text": "Stopped early: the same problem kept coming back"})
    seconds = int(max(0, time.time() - getattr(run, "started_at", time.time())))
    return {
        "status": "checked" if getattr(run, "verified", False) and status == "done" else ("stopped" if status != "done" else "unchecked"),
        "checks": checks[:8],
        "preview": getattr(run, "preview_url", "") or "",
        "shot": getattr(run, "last_shot", "") or "",
        "files": len(files or []),
        "seconds": seconds,
        "cost": round(float(getattr(run, "cost", 0.0) or 0.0), 4),
    }


def attach_proof(run, proof):
    row = db.one_row("SELECT id, meta FROM messages WHERE chat_id = ? AND role = 'assistant' AND hidden = 0 AND created_at >= ? ORDER BY created_at DESC, id DESC LIMIT 1", (run.chat["id"], getattr(run, "started_at", 0) - 1))
    if row is None:
        return
    meta = db.load_json(row["meta"], {})
    meta["proof"] = proof
    db.execute("UPDATE messages SET meta = ? WHERE id = ?", (json.dumps(meta), row["id"]))
    run.emit("proof", {"id": row["id"], "proof": proof})


async def run_subagent(run, args, call_id):
    async with run.helper_slots:
        return await helper_run(run, args, call_id)


async def helper_run(run, args, call_id):
    kind = args.get("agent") or "explore"
    definition = agents.available(run).get(kind)
    if definition is None:
        return tools.result("There is no helper called " + kind + ". Helpers: " + ", ".join(agents.available(run).keys()), ok=False)
    model = agents.model_for(run, definition)
    if kind == "explore":
        found = specs.explore_specs()
        system = prompt.SUB_EXPLORE
    elif kind == "general":
        found = specs.general_specs()
        for spec in tools.custom_specs(run.user["id"]):
            found.append(spec)
        system = prompt.SUB_GENERAL
    else:
        found = agents.specs_for(run, definition)
        base = prompt.SUB_EXPLORE if agents.read_only(definition) else prompt.SUB_GENERAL
        system = base + "\n\nYour role (" + kind + "):\n" + (definition.get("prompt") or definition["description"])
    if run.local:
        system = system + "\n\n" + prompt.local_text(run.chat, run.local_notes)
    else:
        system = system + "\n\n" + prompt.computer_text(run.wid)
    system = system + "\n\nToday is " + time.strftime("%d %B %Y", time.gmtime()) + "."
    scope = scope_of(args) if not agents.read_only(definition) else []
    if scope:
        system = system + "\n\nYou own only these paths: " + ", ".join(scope) + ". Other helpers work on the rest of the project at the same time: write only inside your paths, and read anything you need."
    messages = [{"role": "system", "content": system}, {"role": "user", "content": args.get("prompt") or args.get("description") or ""}]
    run.emit("sub", {"parent": call_id, "kind": "start", "text": args.get("description") or "Helper"})
    step = 0
    sub_repairs = 0
    last_text = ""
    while step < SUB_STEPS:
        step = step + 1
        if run.stop_flag.is_set():
            return tools.result("Stopped by the user.", ok=False)
        answer = await llm.stream_chat(model, messages, tools=found, stop_flag=run.stop_flag)
        run.tokens_in = run.tokens_in + answer["usage"]["prompt_tokens"]
        run.tokens_out = run.tokens_out + answer["usage"]["completion_tokens"]
        answer.setdefault("model_key", (model or {}).get("key", ""))
        charge(run, answer)
        calls, content, reasoning, leaked, unknown = recover_calls(answer, found)
        message = {"role": "assistant", "content": content or None}
        if len(calls) > 0:
            message["tool_calls"] = calls
        if message["content"] is None and len(calls) == 0:
            message["content"] = ""
        messages.append(message)
        if content.strip():
            last_text = content
            run.emit("sub", {"parent": call_id, "kind": "text", "text": content[:1500]})
        if len(calls) == 0 and leaked and sub_repairs < 4:
            sub_repairs = sub_repairs + 1
            messages.append({"role": "user", "content": leaks.repair_note(tool_names(found), unknown)})
            continue
        if len(calls) == 0:
            run.emit("sub", {"parent": call_id, "kind": "end", "text": "Finished in " + str(step) + " steps"})
            return tools.result(last_text or "The helper finished without a report.", meta={"steps": step})
        images = []
        for call in calls:
            name = call["function"]["name"]
            args_value, raw = parse_args(call)
            if args_value is None:
                outcome = tools.result("Arguments were not valid JSON.", ok=False)
            else:
                toolcatalog.coerce(next((spec for spec in found if spec["function"]["name"] == name), None), args_value)
                run.emit("sub", {"parent": call_id, "kind": "tool", "name": name, "args": summarize_args(args_value)})
                allowed = set(spec["function"]["name"] for spec in found)
                check = await check_tool(run, name, args_value) if name in allowed else {"decision": "deny", "reason": "this helper does not have " + name}
                outside = outside_scope(run, scope, name, args_value)
                if outside:
                    check = {"decision": "deny", "reason": outside}
                if check.get("decision") == "deny":
                    outcome = tools.result("Not allowed: " + (check.get("reason") or "a rule refuses this call."), ok=False)
                else:
                    outcome = await call_tool(run, name, args_value, call_id + "_sub")
            messages.append({"role": "tool", "tool_call_id": call["id"], "content": outcome["text"]})
            if outcome.get("image"):
                images.append(outcome["image"])
        if len(images) > 0 and run.vision:
            parts = [{"type": "text", "text": "Images from the tool calls above:"}]
            for data in images[-2:]:
                parts.append({"type": "image_url", "image_url": {"url": data}})
            messages.append({"role": "user", "content": parts})
    return tools.result(last_text or "The helper used all its steps.", ok=False)


WRITE_TOOLS = ("write_file", "edit_file", "multi_edit")


def outside_scope(run, scope, name, args):
    """A helper that owns some paths may only write there, so helpers working side by side never collide."""
    if not scope or name not in WRITE_TOOLS:
        return ""
    try:
        rel = sandbox.relative(run.wid, sandbox.resolve(run.wid, args.get("path")))
    except Exception:
        return ""
    if any(rel == item or rel.startswith(item + "/") for item in scope):
        return ""
    return rel + " is outside the paths this helper owns (" + ", ".join(scope) + "). Another helper may be working there. Leave it and mention it in your report."


def summarize_args(args):
    parts = []
    for key in args:
        value = str(args[key])
        if len(value) > 120:
            value = value[:120] + "..."
        parts.append(key + "=" + value)
    return ", ".join(parts)[:300]


def start(chat, user, project, text, meta, effort=""):
    from app import providers, plans
    model = plans.usable_model(user, providers.find(user["id"], chat["model"]))
    if model is not None and not user.get("is_admin") and plans.active_plan(user) == "free" and not model.get("own"):
        model = dict(model, plan_scope="free")  # failover stays on free and open-weight models
    run_id = db.new_id("r_")
    # Admit before saving anything: a refused run leaves no message, no run row and no slot,
    # and the check-and-register is atomic, so parallel sends cannot slip past the caps.
    _admit(run_id, chat["id"], user, model)
    try:
        message_id = save_message(chat["id"], "user", text, meta=meta)
        db.insert("runs", {"id": run_id, "chat_id": chat["id"], "user_id": user["id"], "status": "running", "first_message_id": message_id, "started_at": db.now()})
        run = Run(run_id, chat, user, project, model, effort)
        RUNS[run_id] = run
        run.emit("start", {"run_id": run_id, "message_id": message_id, "model": model["label"] if model else ""})
        task = asyncio.get_running_loop().create_task(run_main(run, text))
        # Backstop: a task cancelled before its first step never enters run_main's finally.
        task.add_done_callback(lambda _task, run_id=run_id, chat_id=chat["id"]: _release(run_id, chat_id))
    except BaseException:
        # Setup failed (or no running loop): the slot must not leak. run_main's finally
        # handles release once the task exists.
        _release(run_id, chat["id"])
        raise
    return run, message_id


async def cleaner():
    while True:
        await asyncio.sleep(120)
        for run_id in list(RUNS.keys()):
            run = RUNS[run_id]
            if run.done and time.time() - run.finished_at > 900:
                RUNS.pop(run_id, None)
