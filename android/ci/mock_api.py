"""A stand-in for the Forkwise API, so the app can be opened signed in on an emulator.

Serves the same JSON shapes as the real server for the screens the screenshot check visits.
The emulator reaches it at http://10.0.2.2:8787.
"""
import json
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

NOW = time.time()
USER = {"id": "u1", "email": "sara@example.com", "name": "Sara Karimi", "avatar": "", "is_admin": False, "two_factor": False, "settings": {"instructions": "Answer briefly."}}
MODELS = [
    {"key": "fw-pro", "label": "Forkwise Pro", "vendor": "forkwise", "vendor_label": "Forkwise", "vision": True, "context": 400000, "available": True},
    {"key": "fw-fast", "label": "Forkwise Fast", "vendor": "forkwise", "vendor_label": "Forkwise", "vision": False, "context": 128000, "available": True},
    {"key": "gpt-5", "label": "GPT-5", "vendor": "openai", "vendor_label": "OpenAI", "vision": True, "context": 272000, "own": True, "available": True},
    {"key": "deep", "label": "Deep Research", "vendor": "forkwise", "vendor_label": "Forkwise", "vision": False, "context": 200000, "available": False, "unavailable_label": "Busy", "unavailable_text": "Under heavy load right now."},
]
LIMITS = {"plan": "pro", "unit": "usd", "day": {"used_pct": 34.0, "resets_at": NOW + 30000}, "week": {"used_pct": 61.5, "resets_at": NOW + 300000}, "blocked": None}
CHATS = [
    {"id": "c1", "title": "Landing page for the bakery", "kind": "chat", "pinned": True, "running": False, "waiting": False, "project_id": "", "updated_at": NOW - 600},
    {"id": "c2", "title": "تحقیق بازار عطر در دبی", "kind": "chat", "pinned": False, "running": True, "waiting": False, "project_id": "p1", "updated_at": NOW - 3600},
    {"id": "c3", "title": "Fix the login bug", "kind": "chat", "pinned": False, "running": False, "waiting": True, "project_id": "", "updated_at": NOW - 90000},
    {"id": "c4", "title": "Weekly sales report", "kind": "chat", "pinned": False, "running": False, "waiting": False, "project_id": "", "updated_at": NOW - 900000},
]
ANSWER = """## The page is ready

I built the landing page and checked it in a real browser.

- **Hero** with the bakery's name and a call to order
- A menu section with prices
- A contact form that sends to your email

| Part | Status |
| --- | --- |
| Layout on phones | Checked |
| Contact form | Sends |
| Speed | 98 / 100 |

```html
<button class="order">Order now</button>
```

Want me to add online ordering next?"""
MESSAGES = [
    {"id": "1", "role": "user", "content": "Make a landing page for my bakery, warm colors, with a menu and a contact form.", "reasoning": "", "tool_calls": [], "tool_call_id": "", "name": "", "meta": {}, "created_at": NOW - 900},
    {"id": "2", "role": "assistant", "content": "", "reasoning": "The person wants a simple, warm page. I'll start with the layout, then the form.",
     "tool_calls": [
         {"id": "t1", "type": "function", "function": {"name": "write_file", "arguments": json.dumps({"path": "site/index.html"})}},
         {"id": "t2", "type": "function", "function": {"name": "edit_file", "arguments": json.dumps({"path": "site/styles.css"})}},
         {"id": "t3", "type": "function", "function": {"name": "bash", "arguments": json.dumps({"command": "npm run build", "description": "Build the site"})}},
         {"id": "t4", "type": "function", "function": {"name": "screenshot", "arguments": json.dumps({"url": "http://localhost:3000"})}},
     ], "tool_call_id": "", "name": "", "meta": {}, "created_at": NOW - 880},
    {"id": "3", "role": "tool", "content": "Wrote 120 lines", "reasoning": "", "tool_calls": [], "tool_call_id": "t1", "name": "write_file", "meta": {}, "created_at": NOW - 870},
    {"id": "4", "role": "tool", "content": "Edited 3 places", "reasoning": "", "tool_calls": [], "tool_call_id": "t2", "name": "edit_file", "meta": {}, "created_at": NOW - 860},
    {"id": "5", "role": "tool", "content": "built in 1.2s", "reasoning": "", "tool_calls": [], "tool_call_id": "t3", "name": "bash", "meta": {}, "created_at": NOW - 850},
    {"id": "6", "role": "tool", "content": "screenshot saved", "reasoning": "", "tool_calls": [], "tool_call_id": "t4", "name": "screenshot", "meta": {}, "created_at": NOW - 840},
    {"id": "7", "role": "assistant", "content": ANSWER, "reasoning": "", "tool_calls": [], "tool_call_id": "", "name": "", "meta": {"proof": {"passed": 3}}, "created_at": NOW - 830},
]


def chat_detail(chat_id):
    chat = next((item for item in CHATS if item["id"] == chat_id), CHATS[0])
    full = dict(chat, workspace_id="w1", todos=[])
    messages = MESSAGES if chat_id == "c1" else MESSAGES[:1]
    if chat_id == "c2":
        full["todos"] = [{"content": "Find the top 10 perfume shops", "status": "completed"}, {"content": "Compare prices", "status": "in_progress"}, {"content": "Write the summary", "status": "pending"}]
    active = chat_id == "c2"
    return {"chat": full, "project": None, "messages": messages, "run": {"id": "r2" if active else "r1", "status": "running" if active else "done", "active": active, "resume": 0, "seq": 0}, "preview": {"url": "https://example.com"} if chat_id == "c1" else {}}


GET = {
    "/api/auth/providers": {"google": True},
    "/api/auth/me": {"user": USER, "models": MODELS, "limits": LIMITS, "usage": {}, "daily_limit": 0},
    "/api/chats": {"chats": CHATS},
    "/api/voice": {"transcribe": False, "speak": False, "voices": [], "voice": ""},
    "/api/projects": {"projects": [{"id": "p1", "name": "Dubai perfume shop", "description": "Market research and the online store", "instructions": "", "chats": 1}]},
    "/api/projects/p1": {"project": {"id": "p1", "name": "Dubai perfume shop", "description": "Market research and the online store", "instructions": "Prices in AED."}},
    "/api/skills": {"skills": [{"id": "s1", "name": "brand-voice", "description": "Write in our brand's voice", "enabled": True}], "builtin": [{"name": "web", "title": "Websites", "description": "Builds fast, accessible sites"}, {"name": "video", "title": "Videos", "description": "Animated videos with music"}]},
    "/api/plugins": {"plugins": [{"id": "gh", "name": "GitHub", "summary": "Repos, issues and pull requests", "category": "code", "installed": True, "enabled": True}, {"id": "nt", "name": "Notion", "summary": "Pages and databases", "category": "docs", "installed": False}]},
    "/api/schedules": {"schedules": [{"id": "a1", "name": "Morning news", "prompt": "Find the most important perfume market news and send me a summary.", "enabled": True, "every_text": "Every day at 08:00", "next_run": NOW + 40000}]},
    "/api/creations": {"items": []},
    "/api/auth/sessions": {"sessions": [{"id": "x1", "device": "Android phone", "ip": "5.12.x.x", "last_seen": NOW, "current": True}, {"id": "x2", "device": "Chrome on Windows", "ip": "91.98.x.x", "last_seen": NOW - 86400, "current": False}]},
    "/api/auth/2fa": {"enabled": False},
    "/api/usage": {"days": [], "limit": 0, "limits": LIMITS},
    "/api/providers": {"providers": [{"id": "k1", "name": "OpenAI", "preset": "openai", "models": ["gpt-5"], "enabled": True, "key_hint": "…a1b2"}]},
    "/api/providers/presets": {"presets": [{"id": "openai", "name": "OpenAI", "url": "https://api.openai.com/v1", "models": "gpt-5", "vision": True, "keys": ""}, {"id": "custom", "name": "Other", "url": "", "models": "", "keys": ""}]},
    "/api/secrets": {"secrets": [{"id": "z1", "name": "SERVER_PASSWORD"}]},
    "/api/connections": {"connections": [{"id": "g1", "provider": "github", "label": "GitHub", "account": "sara-dev"}]},
}


class Handler(BaseHTTPRequestHandler):
    def send_json(self, data, cookie=False):
        body = json.dumps(data).encode()
        self.send_response(200)
        self.send_header("content-type", "application/json")
        self.send_header("content-length", str(len(body)))
        if cookie:
            self.send_header("set-cookie", "fw_session=demo; Max-Age=86400; Path=/; HttpOnly")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        path = self.path.split("?")[0]
        if path.startswith("/api/runs/") and path.endswith("/events"):
            return self.events()
        if path.startswith("/api/chats/") and path.count("/") == 3:
            return self.send_json(chat_detail(path.rsplit("/", 1)[1]))
        self.send_json(GET.get(path, {}))

    def do_POST(self):
        length = int(self.headers.get("content-length") or 0)
        self.rfile.read(length)
        path = self.path.split("?")[0]
        if path == "/api/auth/login":
            return self.send_json({"user": USER}, cookie=True)
        if path.endswith("/messages"):
            return self.send_json({"run_id": "r3"})
        if path == "/api/chats":
            return self.send_json({"chat": {"id": "c9", "title": "New chat"}})
        self.send_json({"ok": True})

    do_PATCH = do_POST
    do_DELETE = do_POST

    def events(self):
        self.send_response(200)
        self.send_header("content-type", "text/event-stream")
        self.end_headers()
        steps = [
            {"type": "start", "run_id": "r2"},
            {"type": "reasoning", "text": "Looking for the shops that sell oud and comparing what they charge."},
            {"type": "tool_start", "id": "w1", "name": "web_search", "args": {"query": "oud perfume shops Dubai Mall prices"}},
        ]
        try:
            for number, event in enumerate(steps):
                event["seq"] = number
                self.wfile.write(("data: " + json.dumps(event) + "\n\n").encode())
                self.wfile.flush()
                time.sleep(0.3)
            # The run keeps working: the stream stays open, as it does on the real server.
            for _ in range(600):
                time.sleep(1)
                self.wfile.write(b": ping\n\n")
                self.wfile.flush()
        except (BrokenPipeError, ConnectionResetError):
            pass

    def log_message(self, *args):
        pass


ThreadingHTTPServer(("0.0.0.0", 8787), Handler).serve_forever()
