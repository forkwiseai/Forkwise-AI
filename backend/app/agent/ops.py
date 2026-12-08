"""Work on real things outside the sandbox: the user's own server, and work that repeats on a schedule.

The server tool reaches a machine the user owns over SSH with credentials they stored as Secrets (Settings >
Secrets). The agent names the secrets; their values go into the command's environment and never into the chat:
every command output passes through sandbox.hide_secrets. Anything that changes the server asks the user first,
unless a schedule the user approved carries the "server" grant.

The schedule tool lets the agent set up repeating work the user asked for ("improve this project every 3 hours
while I sleep"): it continues in the same chat and folder, so the user wakes up to one thread of reports. Creating
or changing a schedule always waits for the user's approval, because it spends their money while they are away."""
import re
import shlex
import time

from app import db
from app.agent import sandbox
from app.agent.tools import result, short

SECRET_NAME = re.compile(r"^[A-Za-z_][A-Za-z0-9_]{0,63}$")
SERVER_ACTIONS = ("check", "run", "upload", "deploy")
CHECK_COMMAND = ("echo \"host: $(hostname)\"; uname -srm; uptime; echo; df -h / | tail -1; free -m | sed -n 2p; echo; "
                 "for tool in docker nginx caddy node python3 pm2 systemctl git; do printf '%s: ' $tool; command -v $tool >/dev/null && echo yes || echo no; done; "
                 "echo; (ss -ltnp 2>/dev/null || netstat -ltnp 2>/dev/null) | awk 'NR>1{print $4}' | sed 's/.*://' | sort -n | uniq | head -30 | tr '\\n' ' '")


def secret_ref(name):
    """'$NAME' for a valid secret name the user has stored, else None."""
    name = str(name or "").strip().lstrip("$")
    if not SECRET_NAME.match(name):
        return None
    return name


def ssh_base(args, stored):
    """The ssh/scp prefix built from secret names. Returns (env exports, ssh command, target) or an error text."""
    host = secret_ref(args.get("host_secret"))
    if host is None or host not in stored:
        return "host_secret must be the name of a stored secret that holds the server address (Settings > Secrets). Stored: " + (", ".join(sorted(stored)) or "none")
    user = str(args.get("user") or "root").strip()
    if not re.match(r"^[a-z_][a-z0-9_.-]{0,31}$", user):
        return "user is not a valid login name."
    port = int(args.get("port") or 22)
    password = secret_ref(args.get("password_secret"))
    key = secret_ref(args.get("key_secret"))
    if password and password not in stored:
        return "There is no stored secret called " + password + "."
    if key and key not in stored:
        return "There is no stored secret called " + key + "."
    if not password and not key:
        return "Give password_secret or key_secret: the name of the stored secret with the SSH password or private key."
    options = "-o StrictHostKeyChecking=accept-new -o ConnectTimeout=20 -o ServerAliveInterval=15 -p " + str(port)
    prep = "mkdir -p ~/.ssh && chmod 700 ~/.ssh && "
    if key:
        prep += "printf '%s\\n' \"$" + key + "\" > ~/.ssh/fw_server_key && chmod 600 ~/.ssh/fw_server_key && "
        ssh = "ssh -i ~/.ssh/fw_server_key " + options
        rsync_ssh = "ssh -i ~/.ssh/fw_server_key " + options
        lead = ""
    else:
        prep += "export SSHPASS=\"$" + password + "\" && "
        ssh = "sshpass -e ssh " + options
        rsync_ssh = "sshpass -e ssh " + options
        lead = ""
    target = user + "@\"$" + host + "\""
    return prep, lead + ssh, rsync_ssh, target


async def server(run, args):
    action = str(args.get("action") or "").strip().lower()
    if action not in SERVER_ACTIONS:
        return result("action must be one of: " + ", ".join(SERVER_ACTIONS), ok=False)
    stored = set(sandbox.secret_env(run.wid).keys())
    built = ssh_base(args, stored)
    if isinstance(built, str):
        return result(built, ok=False)
    prep, ssh, rsync_ssh, target = built
    remote = ""
    if action == "check":
        remote = CHECK_COMMAND
    elif action == "run":
        remote = str(args.get("command") or "").strip()
        if not remote:
            return result("command is empty.", ok=False)
    steps = []
    if action in ("upload", "deploy"):
        folder = str(args.get("folder") or "").strip() or "."
        try:
            local = sandbox.relative(run.wid, sandbox.resolve(run.wid, folder))
        except ValueError as problem:
            return result(str(problem), ok=False)
        path = str(args.get("remote_path") or "").strip()
        if not path.startswith("/") or path in ("/", "/root", "/home", "/etc", "/usr", "/var"):
            return result("remote_path must be a full folder path for the app on the server, for example /opt/myapp (not a system folder).", ok=False)
        excludes = " ".join("--exclude " + shlex.quote(item) for item in ("node_modules", ".git", ".venv", "__pycache__", ".forkwise", ".env"))
        steps.append(ssh + " " + target + " " + shlex.quote("mkdir -p " + shlex.quote(path)))
        steps.append("rsync -az " + excludes + " -e " + shlex.quote(rsync_ssh) + " " + shlex.quote(local.rstrip("/") + "/") + " " + target + ":" + shlex.quote(path.rstrip("/") + "/"))
        if action == "deploy":
            remote = str(args.get("command") or "").strip()
            if not remote:
                return result("deploy needs command: what to run on the server after the upload, for example cd /opt/myapp && docker compose up -d --build.", ok=False)
    if remote:
        steps.append(ssh + " " + target + " " + shlex.quote(remote))
    command = prep + " && ".join(steps)
    output = await sandbox.run(run.wid, command, timeout=int(args.get("timeout") or 600), limit=20000)
    run.changed = run.changed or action != "check"
    text = "exit code " + str(output["code"]) + "\n" + short(output["output"].strip(), 16000)
    check = str(args.get("check_url") or "").strip()
    if output["code"] == 0 and check.startswith(("http://", "https://")):
        probe = await sandbox.run(run.wid, "curl -sS -o /dev/null -w '%{http_code} %{time_total}s' --max-time 20 " + shlex.quote(check), timeout=40, limit=400)
        text += "\n\nHealth check " + check + ": " + (probe["output"].strip() or "no answer")
    if output["code"] == 255 and "Permission denied" in output["output"]:
        text += "\n\nThe server refused the login: the user, password or key secret is wrong, or password login is turned off on the server."
    return result(text, ok=output["code"] == 0)


# ---------------------------------------------------------------- schedules
EVERY_TEXT = re.compile(r"^\s*(?:every\s+)?(\d{1,2})\s*(?:h|hours?|ساعت)\s*$", re.I)


def parse_every(text):
    """'3h', 'every 3 hours', 'hourly', 'daily', 'weekdays', 'weekly' -> (every, interval_hours) or None."""
    text = str(text or "").strip().lower()
    if text in ("hourly", "daily", "weekdays", "weekly"):
        return text, 0
    found = EVERY_TEXT.match(text)
    if found:
        hours = int(found.group(1))
        if 1 <= hours <= 48:
            return ("hourly", 0) if hours == 1 else ("interval", hours)
    return None


async def schedule(run, args):
    from app.routes import schedules
    action = str(args.get("action") or "list").strip().lower()
    user = run.user
    if action == "list":
        rows = db.all_rows("SELECT * FROM schedules WHERE user_id = ? ORDER BY created_at DESC", (user["id"],))
        if not rows:
            return result("No scheduled tasks yet.")
        lines = []
        for row in rows:
            item = schedules.public_schedule(row)
            lines.append(item["id"] + " | " + item["name"] + " | " + schedules.describe_every(row) + " | " + ("on" if item["enabled"] else "off") +
                         (" | next " + time.strftime("%Y-%m-%d %H:%M UTC", time.gmtime(item["next_run"])) if item["next_run"] else "") +
                         (" | continues chat " + row["chat_id"] if row["chat_id"] else ""))
        return result("\n".join(lines))
    if action in ("pause", "resume", "delete"):
        row = db.one_row("SELECT * FROM schedules WHERE id = ? AND user_id = ?", (str(args.get("id") or ""), user["id"]))
        if row is None:
            return result("No schedule with that id. Use action list.", ok=False)
        if action == "delete":
            db.execute("DELETE FROM schedules WHERE id = ?", (row["id"],))
            return result("Deleted " + row["name"] + ".")
        db.update("schedules", "id", row["id"], {"enabled": 1 if action == "resume" else 0})
        return result(("Resumed " if action == "resume" else "Paused ") + row["name"] + ".")
    if action != "create":
        return result("action must be create, list, pause, resume or delete.", ok=False)
    prompt = str(args.get("prompt") or "").strip()
    if not prompt:
        return result("prompt is empty: write the full instruction each run should follow.", ok=False)
    parsed = parse_every(args.get("every") or "")
    if parsed is None:
        return result("every must be like 3h, 6 hours, hourly, daily, weekdays or weekly (1 to 48 hours).", ok=False)
    every, hours = parsed
    here = args.get("here", True) is not False
    grants = [item for item in (args.get("grants") or []) if item in schedules.GRANTS]
    times = int(args.get("times") or 0)
    created = schedules.create_row(user, {
        "name": str(args.get("name") or prompt[:60]),
        "prompt": prompt,
        "kind": run.chat.get("kind") or "code",
        "project_id": run.chat.get("project_id") or "",
        "model": (run.model or {}).get("key", ""),
        "every": every,
        "interval_hours": hours,
        "at_time": str(args.get("at") or "09:00"),
        "tz_offset": int(args.get("tz_offset_minutes") or db.load_json(user.get("settings"), {}).get("tz_offset") or 0),
        "runs_left": times if times > 0 else -1,
        "chat_id": run.chat["id"] if here else "",
        "workspace_id": run.wid,
        "grants": ",".join(grants),
    })
    first = time.strftime("%Y-%m-%d %H:%M UTC", time.gmtime(created["next_run"]))
    return result("Scheduled: " + created["name"] + " (" + schedules.describe_every(created) + (", " + str(times) + " runs" if times > 0 else "") +
                  "). First run " + first + ". Each run " + ("continues in this chat and folder" if here else "starts a new chat in this folder") +
                  ". The user can see, pause or delete it under Automations. Id: " + created["id"], meta={"schedule": created["id"]})
