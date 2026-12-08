"""What the agent knows about Forkwise itself: where every setting lives, and which accounts the user has connected.

Without this the agent guesses ("go to Studio", which no longer exists) and cannot tell the user what to click.
The `forkwise_app` tool returns this map plus live status, and a Connect card the user can press."""

from app import db

PLACES = [
    ("profile", "Profile", "/app/settings/general", "Name, photo and account."),
    ("preferences", "Preferences", "/app/settings/appearance", "Theme, voice input and notifications."),
    ("security", "Security", "/app/settings/security", "Password, two-step verification, sessions, sign-in activity and account deletion."),
    ("behavior", "Models and behavior", "/app/settings/agent", "Default model and custom instructions."),
    ("providers", "Model providers", "/app/settings/models", "Bring your own API key for OpenAI, Anthropic, Gemini, OpenRouter and others."),
    ("automations", "Automations", "/app/settings/schedules", "Tasks that run on a schedule. The same list is at /app/automations."),
    ("connections", "Connected accounts", "/app/settings/connections", "GitHub and Google (Gmail, Calendar, Drive, Docs, Sheets)."),
    ("secrets", "Secrets", "/app/settings/secrets", "Keys the agent can use without ever seeing them."),
    ("api-keys", "API keys", "/app/settings/api-keys", "Use Forkwise from your own code."),
    ("computer", "Your computer", "/app/settings/computer", "Link the Forkwise desktop app so the agent can work on your machine."),
    ("browser", "Your browser", "/app/settings/browser", "Link the Forkwise Chrome extension so the agent can use your own Chrome and its sign-ins."),
    ("video", "Video rendering", "/app/settings/video", "Videos render inside Forkwise for free. Connecting your own Modal account is optional and only makes renders faster."),
    ("usage", "Usage", "/app/settings/usage", "Tokens and tasks per day."),
    ("shortcuts", "Keyboard shortcuts", "/app/settings/shortcuts", "Keyboard shortcuts."),
    ("data", "Your data", "/app/settings/data", "Export everything."),
    ("plugins", "Plugins", "/app/plugins", "Install skills, commands and connectors (Hugging Face, GitHub, Google, docs servers and more) with one click."),
    ("customize", "Customize", "/app/customize", "Your own skills, commands and instructions."),
    ("projects", "Projects", "/app/projects", "Group chats and files by project."),
    ("templates", "Templates", "/app/templates", "Start from a ready-made app or site."),
    ("code", "Code", "/app/code", "Start a coding chat. Design (/app/design) starts a visual chat for sites, screens and posters; a plain chat is for questions, research and everything else."),
    ("billing", "Billing", "/app/billing", "Plan, credits and invoices."),
]
BY_KEY = {key: (label, path, text) for key, label, path, text in PLACES}

# What the agent itself can do, with the place the user goes for each. The agent answers "can you ...?" from this,
# never from guesses, and links the user to the page.
ABILITIES = [
    ("Deep web research", "", "The research tool runs up to 10 searches at once, reads the best pages (two per site at most) and answers with sources and dates. Use it for anything current, comparisons and prices."),
    ("Build and run software", "/app/code", "A Linux sandbox with Node, Python, Go, databases and a browser. Apps run in the Preview panel; every task ends with a proof card (tests run, pages checked, screenshots)."),
    ("Design canvas", "/app/design", "Every screen of a design chat appears as artboards at desktop, tablet and phone size. The user pins a comment on an element and it arrives as a [Canvas comment] message; Directions makes alternatives next to the original."),
    ("Video", "/app", "The video tool makes films on the Forkwise Motion engine (sets, cast with actions, props, text styles, camera, particles, composed music) or fully custom scenes in HTML, SVG and canvas, rendered to MP4 with voice and captions."),
    ("Games", "/app/code", "scaffold has game-2d (Phaser), game-3d (three.js), game-godot (Godot 4, exported to the web) and game-unity (a Unity project the user opens in Unity). Web games run and are tested in the Preview."),
    ("Code intelligence", "", "The code tool: a map of the project, search by meaning, where a name is defined and every place it is used, the outline of a big file, and which files and tests a change affects (with the command that runs only those tests)."),
    ("Helpers side by side", "", "task starts helper agents. Explore helpers and writing helpers that own separate paths run at the same time, so a big build is split into parts that are built in parallel."),
    ("Database viewer", "", "The Database tab of the workspace panel shows the project's SQLite files: tables, columns, keys, links between tables and the rows, with search."),
    ("GitHub", "/app/settings/connections", "With GitHub connected: clone, branch, commit, push and open pull requests on the user's repositories. Pushing asks first, except an automation allowed to work on its own branch."),
    ("Deploy to a server", "/app/settings/secrets", "The server tool connects over SSH using Secrets the user saved (for example SERVER_HOST, SERVER_USER and SERVER_PASSWORD or SERVER_KEY), uploads the project, runs commands and checks the site. The agent never sees the values and asks before changing a server, unless an automation has the server grant."),
    ("Automations", "/app/automations", "The schedule tool runs a task every few hours, daily or weekly, can continue the same chat and project (\"improve this project every 3 hours until morning\") and can be allowed to push to a branch or deploy."),
    ("The user's Chrome", "/app/settings/browser", "With the Forkwise extension the agent can use the user's own Chrome and its sign-ins, site by site, after the user allows each site."),
    ("The user's computer", "/app/settings/computer", "With the Forkwise desktop app the agent works in folders on the user's machine."),
    ("Rich answers", "", "Answers can carry buttons, callouts, stats, steps, charts and cards (fenced blocks), next to normal tables."),
    ("Models", "/app/settings/models", "Many models with automatic failover: a model with no credit or a refused key is shown as not available and another model answers. Users can add their own API keys."),
]

ALIASES = {
    "providers": "providers", "huggingface": "plugins", "modal": "video", "browser": "browser", "computer": "computer", "google": "connections", "github": "connections", "git": "connections", "google": "connections", "gmail": "connections", "calendar": "connections", "drive": "connections",
    "modal": "video", "video": "video", "render": "video", "rendering": "video",
    "chrome": "browser", "extension": "browser", "browser": "browser",
    "desktop": "computer", "computer": "computer", "pc": "computer",
    "huggingface": "plugins", "hugging-face": "plugins", "hf": "plugins", "plugin": "plugins", "plugins": "plugins", "mcp": "plugins",
    "provider": "providers", "providers": "providers", "openai": "providers", "anthropic": "providers", "gemini": "providers", "openrouter": "providers", "model": "providers", "models": "providers", "api key": "providers",
    "2fa": "security", "password": "security", "security": "security",
    "schedule": "automations", "schedules": "automations", "automation": "automations",
}
ABILITY_WORDS = {"abilities", "ability", "capabilities", "features", "can", "skills", "what can you do", "help", "tools", "compare", "why", "difference", "versus", "vs"}


def abilities_text():
    lines = [
        "What Forkwise is for: getting from an idea to something that works, is checked and is live, for developers and for people who are not, with any model including cheap ones. "
        "Compared with Claude Code, Cursor, OpenCode and cloud coding agents (code changes for developers), Forkwise ends every task with proof (tests, checks, screenshots), finishes with cheap models (advisor, failover, garble guard, loop stops) "
        "and goes beyond code in one place (design canvas, video engine, games, database viewer, research, automations that push and deploy).",
        "What Forkwise can do (tell the user the page to open when there is one):",
    ]
    for label, path, text in ABILITIES:
        lines.append("- " + label + (" (" + path + ")" if path else "") + ": " + text)
    return lines


def model_lines():
    from app import config
    from app.agent import availability
    down = []
    for model in config.MODELS:
        info = availability.public(model["key"])
        if not info.get("available", True):
            down.append(model.get("label", model["key"]) + " (" + info["unavailable_label"].lower() + ")")
    if not down:
        return ["All server models can answer right now."]
    return ["Models that cannot answer right now, so do not suggest them: " + ", ".join(down) + "."]


def provider_connected(user_id, provider):
    return db.one_row("SELECT 1 AS x FROM connections WHERE user_id = ? AND provider = ?", (user_id, provider)) is not None


def plugin_enabled(user_id, plugin_id):
    row = db.one_row("SELECT enabled FROM plugins WHERE user_id = ? AND plugin_id = ?", (user_id, plugin_id))
    return bool(row and row["enabled"])


def google_services(user_id):
    found = []
    for row in db.all_rows("SELECT meta FROM connections WHERE user_id = ? AND provider = 'google'", (user_id,)):
        found.extend(db.load_json(row["meta"], {}).get("services", []))
    return sorted(set(found))


def live_state(user_id):
    """One entry per thing the user can connect: key, label, connected, where to go."""
    from app.agent import video
    from app.routes import browser, desktop
    modal = video.modal_state(user_id)
    services = google_services(user_id)
    google = provider_connected(user_id, "google")
    return [
        {"key": "github", "label": "GitHub", "connected": provider_connected(user_id, "github"), "path": BY_KEY["connections"][1], "note": "Connect GitHub to read repositories, open pull requests and push your work."},
        {"key": "google", "label": "Google (Gmail, Calendar, Drive, Docs, Sheets)", "connected": google, "path": BY_KEY["connections"][1], "note": "Connect Google to read mail, make drafts and use Calendar, Drive, Docs and Sheets." + (" Linked now: " + ", ".join(services) + "." if services else "")},
        {"key": "huggingface", "label": "Hugging Face", "connected": plugin_enabled(user_id, "hugging-face"), "path": "/app/plugins?open=hugging-face", "note": "Install the Hugging Face plugin to search models, datasets, Spaces and papers."},
        {"key": "modal", "label": "Modal (optional faster video renders)", "connected": bool(modal.get("connected")) and modal.get("status") == "ready", "path": BY_KEY["video"][1], "note": "Optional. Videos already render inside Forkwise without it." + (" Status: " + str(modal.get("status")) + "." if modal.get("connected") else "")},
        {"key": "browser", "label": "Your Chrome (extension)", "connected": browser.online(user_id) is not None, "path": BY_KEY["browser"][1], "note": "Install the Forkwise Chrome extension to let the agent use your own browser."},
        {"key": "computer", "label": "Your computer (desktop app)", "connected": len(desktop.online_devices(user_id)) > 0, "path": BY_KEY["computer"][1], "note": "Install and open the Forkwise desktop app to let the agent work on your machine."},
        {"key": "providers", "label": "Your own model API keys", "connected": db.one_row("SELECT 1 AS x FROM user_providers WHERE user_id = ?", (user_id,)) is not None, "path": BY_KEY["providers"][1], "note": "Optional. Add your own OpenAI, Anthropic, Gemini or OpenRouter key."},
    ]


def pick_keys(what):
    what = (what or "").strip().lower()
    if what in ("", "all", "map", "everything", "status"):
        return None
    if what in ABILITY_WORDS or any(word in ABILITY_WORDS for word in what.replace(",", " ").split()):
        return ["abilities"]
    found = []
    for word in [what] + what.replace(",", " ").split():
        key = ALIASES.get(word, word)
        if key in BY_KEY and key not in found:
            found.append(key)
    return found


def answer(user_id, what=""):
    """Returns (text for the agent, connect links for the card)."""
    state = live_state(user_id)
    keys = pick_keys(what)
    lines = []
    links = []
    if keys is None:
        lines.append("Where things are in Forkwise (paths are inside the app, the user opens them from the sidebar or Settings):")
        for key, label, path, text in PLACES:
            lines.append("- " + label + " (" + path + "): " + text)
        lines.append("There is no Studio page any more. Video, images, sites and documents are made in normal chats.")
        lines.extend(abilities_text())
        lines.extend(model_lines())
        lines.append("Live status of what can be connected:")
        for item in state:
            lines.append("- " + item["label"] + ": " + ("connected" if item["connected"] else "not connected"))
            if not item["connected"]:
                links.append({"label": item["label"], "path": item["path"], "connected": False, "note": item["note"]})
        return "\n".join(lines), links
    if keys == ["abilities"]:
        return "\n".join(abilities_text() + model_lines()), [{"label": label, "path": path, "connected": True, "note": text} for label, path, text in ABILITIES if path and path != "/app"][:6]
    if not keys:
        return "Unknown topic " + repr(what) + ". Call forkwise_app with what=all to see every place and the live status, or what=abilities for what Forkwise can do.", []
    low = (what or "").lower()
    for key in keys:
        label, path, text = BY_KEY[key]
        lines.append(label + " is at " + path + ". " + text)
    named = [item for item in state if item["key"] in low or item["key"].replace("huggingface", "hugging") in low]
    group = [item for item in state if ALIASES.get(item["key"], item["key"]) in keys]
    for item in (named or group):
        lines.append(item["label"] + ": " + ("connected." if item["connected"] else "not connected. " + item["note"]))
        links.append({"label": item["label"], "path": item["path"], "connected": item["connected"], "note": item["note"]})
    if not links:
        for key in keys:
            label, path, text = BY_KEY[key]
            links.append({"label": label, "path": path, "connected": False, "note": text})
    return "\n".join(lines), links
