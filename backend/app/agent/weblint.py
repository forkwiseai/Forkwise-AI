"""Finds the mistakes that broke real Forkwise projects, before the agent spends twenty steps guessing.

Every check here comes from a failed run: a shop whose page stayed white because main.jsx and App.jsx both
created a router, API calls hard-coded to http://localhost:8000 that cannot work in a preview, a library imported
as a default export it does not have, `'${url}'` written with quotes instead of backticks, folders created and
left empty, a FastAPI backend that crashed three times for packages missing from requirements.txt, files the review
called "583 lines" when they were 583 bytes, a "complete" shop with no sign-in, privacy or terms page, and a Persian
shop whose index.css lost its `@import "tailwindcss"` line in the first rewrite, so not one utility class applied for
three hundred steps while the agent chased contrast problems.

Two entry points:
- file_problems(path, text): fast checks on one file, run right after the agent edits it;
- project_problems(root, request): the whole project, run before the agent may say it is finished, and by the
  check_project tool whenever the agent wants it.
Everything is plain file reading: nothing runs, nothing is installed."""
import os
import re
from pathlib import Path

SKIP_DIRS = {"node_modules", ".git", ".venv", "venv", "env", "__pycache__", "dist", "build", ".next", ".nuxt", ".svelte-kit",
             ".cache", ".pytest_cache", ".mypy_cache", ".ruff_cache", "coverage", ".turbo", ".vercel", ".forkwise", ".idea", ".vscode"}
WEB_SOURCE = (".js", ".jsx", ".ts", ".tsx", ".vue", ".svelte", ".mjs")
BIG_FILE_LINES = 450
MAX_FILES = 1500

LOCALHOST_URL = re.compile(r"""["'`]https?://(?:localhost|127\.0\.0\.1|0\.0\.0\.0):(\d{2,5})(/[^"'`\s]*)?["'`]""")
ROUTER_TAG = re.compile(r"<(BrowserRouter|HashRouter|MemoryRouter|Router)\b(?![\w.])")
ROUTER_PROVIDER = re.compile(r"<RouterProvider\b")
ROUTER_IMPORT = re.compile(r"import\s*\{([^}]*)\}\s*from\s*['\"]react-router(?:-dom)?['\"]")
NO_DEFAULT = ("framer-motion", "motion/react", "lucide-react", "react-router-dom", "react-router", "@tanstack/react-query", "@headlessui/react", "@heroicons/react")
DEFAULT_PLUS_NAMED = re.compile(r"import\s+([A-Za-z_$][\w$]*)\s*,\s*\{[^}]*\}\s*from\s*['\"]([^'\"]+)['\"]")
DEFAULT_ONLY = re.compile(r"import\s+([A-Za-z_$][\w$]*)\s+from\s*['\"]([^'\"]+)['\"]")
QUOTED_TEMPLATE = re.compile(r"""(?:fetch|axios(?:\.\w+)?|get|post|put|patch|delete|href|src|url)\s*[\(=:]\s*(['"])[^'"\n]*\$\{[^}\n]+\}[^'"\n]*\1""")
PY_IMPORT = re.compile(r"^\s*(?:from\s+([A-Za-z_][\w.]*)\s+import|import\s+([A-Za-z_][\w.]*))", re.M)

# import name -> the package to put in requirements.txt
PY_PACKAGES = {
    "fastapi": "fastapi", "uvicorn": "uvicorn", "pydantic": "pydantic", "sqlalchemy": "sqlalchemy", "sqlmodel": "sqlmodel",
    "jose": "python-jose", "jwt": "pyjwt", "passlib": "passlib", "bcrypt": "bcrypt", "dotenv": "python-dotenv",
    "requests": "requests", "httpx": "httpx", "flask": "flask", "django": "django", "stripe": "stripe", "openai": "openai",
    "anthropic": "anthropic", "pandas": "pandas", "numpy": "numpy", "PIL": "pillow", "aiofiles": "aiofiles", "redis": "redis",
    "celery": "celery", "psycopg2": "psycopg2-binary", "pymysql": "pymysql", "alembic": "alembic", "jinja2": "jinja2",
    "yaml": "pyyaml", "bs4": "beautifulsoup4", "slugify": "python-slugify", "email_validator": "email-validator",
}
NEEDS_MULTIPART = re.compile(r"\b(OAuth2PasswordRequestForm|UploadFile|Form\s*\(|File\s*\()")
NEEDS_EMAIL = re.compile(r"\bEmailStr\b")

SHOP_WORDS = re.compile(r"shop|store|e-?commerce|marketplace|checkout|فروشگاه|فروشگاهی|دیجی\s?کالا|digikala|amazon|خرید", re.I)
SITE_WORDS = re.compile(r"website|web site|landing|saas|platform|portal|سایت|وبسایت|وب‌سایت|پلتفرم", re.I)
ROUTE_PATH = re.compile(r"""path\s*[=:]\s*\{?\s*["'`](/[^"'`]*)["'`]""")
PAGE_NEEDS = {
    "shop": [
        ("sign in", ["login", "signin", "sign-in"]),
        ("sign up", ["register", "signup", "sign-up"]),
        ("cart", ["cart", "bag", "basket"]),
        ("checkout", ["checkout"]),
        ("product page", ["product", "products", "item"]),
        ("order history", ["orders", "order"]),
        ("account or profile", ["account", "profile", "dashboard"]),
        ("privacy policy", ["privacy"]),
        ("terms", ["terms", "tos"]),
        ("contact", ["contact", "support"]),
        ("about", ["about"]),
        ("not found (404)", ["404", "notfound", "not-found", "*"]),
    ],
    "site": [
        ("privacy policy", ["privacy"]),
        ("terms", ["terms", "tos"]),
        ("contact", ["contact", "support"]),
        ("not found (404)", ["404", "notfound", "not-found", "*"]),
    ],
}


TW_IMPORT = re.compile(r"""@import\s+(?:url\()?\s*["']tailwindcss(?:/[^"']*)?["']""")
TW_V3_DIRECTIVE = re.compile(r"^\s*@tailwind\s+(base|components|utilities)\b", re.M)
TW_CONFIG_DIRECTIVE = re.compile(r"^\s*@config\s+", re.M)
CSS_ENTRY_NAMES = ("index.css", "globals.css", "global.css", "main.css", "app.css", "styles.css", "style.css", "tailwind.css")
UTILITY_HINT = re.compile(r"""class(?:Name)?\s*=\s*[{"'`][^"'`}]*\b(?:flex|grid|px-\d|py-\d|p-\d|m[xy]?-\d|gap-\d|text-(?:xs|sm|lg|xl|\dxl)|rounded(?:-\w+)?|bg-[a-z]+-\d{2,3}|w-full|max-w-\w+)\b""")


def tailwind_major(package_text):
    """Major version of tailwindcss a package.json asks for, or 0 when it has none."""
    found = re.search(r'"tailwindcss"\s*:\s*"[^\d"]*(\d+)', package_text or "")
    return int(found.group(1)) if found else 0


def css_problems(rel, text, package_text):
    """A stylesheet that should load Tailwind but does not. One missing line here leaves every className
    in the app without effect, the page looks like raw HTML, and nothing else reports an error."""
    name = rel.lower().rsplit("/", 1)[-1]
    if text is None or not rel.lower().endswith(".css") or name not in CSS_ENTRY_NAMES:
        return []
    major = tailwind_major(package_text)
    if major >= 4:
        if TW_V3_DIRECTIVE.search(text):
            return [rel + " uses @tailwind base/components/utilities. That is Tailwind 3 syntax; this project has Tailwind " + str(major) + ", which ignores it, so no utility class (flex, grid, p-4, bg-...) is generated and the site shows as unstyled HTML. Replace those lines with the single line @import \"tailwindcss\"; at the very top of the file (a Google Fonts @import url(...) may come before it). Keep custom tokens in @theme { }."]
        if not TW_IMPORT.search(text) and ("@theme" in text or name in ("index.css", "globals.css", "global.css", "app.css", "tailwind.css")):
            return [rel + " does not contain @import \"tailwindcss\";. Without that line Tailwind generates nothing: every className such as flex, grid, gap-6, rounded-xl or bg-zinc-900 has no effect and the whole site renders as unstyled HTML stacked to one side. Put @import \"tailwindcss\"; at the top (only a Google Fonts @import url(...) may come before it) and keep it in every rewrite of this file."]
    elif major == 3 and not TW_V3_DIRECTIVE.search(text) and not TW_IMPORT.search(text) and name in ("index.css", "globals.css", "global.css", "tailwind.css"):
        return [rel + " has no @tailwind base; @tailwind components; @tailwind utilities; lines, so Tailwind 3 generates no utility classes and the site renders unstyled. Add them at the top."]
    return []


def tailwind_problems(files):
    """Per web root: Tailwind is a dependency and the code uses utility classes, but no stylesheet loads it."""
    problems = []
    for web in web_roots(files):
        package = next((text for rel, text in files if rel == web + "package.json"), "") or ""
        major = tailwind_major(package)
        if not major:
            continue
        inside = [(rel, text) for rel, text in files if rel.startswith(web)]
        for rel, text in inside:
            problems.extend(css_problems(rel[len(web):], text, package))
        uses = any(text and is_frontend(rel) and UTILITY_HINT.search(text) for rel, text in inside)
        loads = any(text and rel.endswith(".css") and (TW_IMPORT.search(text) or TW_V3_DIRECTIVE.search(text)) for rel, text in inside)
        if uses and not loads and not any("does not contain @import" in item or "@tailwind base" in item for item in problems):
            problems.append("The components in " + (web or "./") + " use Tailwind classes (flex, grid, p-4, rounded...) but no stylesheet loads Tailwind, so none of them apply and the site renders as unstyled HTML. Add @import \"tailwindcss\"; at the top of src/index.css and import that file in main.jsx.")
    return problems


def walk(root):
    """Yields (relative posix path, absolute Path) for project files, skipping dependencies and build output."""
    root = Path(root)
    count = 0
    for folder, dirs, files in os.walk(root):
        dirs[:] = sorted(d for d in dirs if d not in SKIP_DIRS and not d.startswith(".") or d in (".github",))
        for name in sorted(files):
            count = count + 1
            if count > MAX_FILES:
                return
            full = Path(folder) / name
            yield full.relative_to(root).as_posix(), full


def read(path, limit=400000):
    try:
        if path.stat().st_size > limit:
            return None
        return path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None


def is_frontend(rel):
    lowered = rel.lower()
    if not lowered.endswith(WEB_SOURCE):
        return False
    name = lowered.rsplit("/", 1)[-1]
    if name.startswith(("vite.config", "next.config", "nuxt.config", "svelte.config", "tailwind.config", "postcss.config", "eslint", "webpack.config", "jest.config", "vitest.config", "playwright.config")):
        return False
    if "/test" in lowered or ".test." in lowered or ".spec." in lowered or "/server/" in lowered or lowered.startswith(("server/", "api/", "backend/")):
        return False
    return True


def file_problems(rel, text):
    """Problems in one source file, each a short instruction the agent can act on."""
    problems = []
    if text is None:
        return problems
    if is_frontend(rel):
        for found in LOCALHOST_URL.finditer(text):
            port = found.group(1)
            path = found.group(2) or "/"
            problems.append(rel + " calls " + found.group(0)[1:-1] + " directly. That address only exists inside the sandbox, so the page fails in the preview and for the user. Call the relative path \"" + path + "\" instead (the dev server proxies /api to the backend on port " + port + "); keep the backend address only in vite.config.js.")
            break
        for found in DEFAULT_PLUS_NAMED.finditer(text):
            if found.group(2) in NO_DEFAULT:
                problems.append(rel + ": `" + found.group(0) + "` imports a default export that " + found.group(2) + " does not have, which crashes the page at runtime. Import React from \"react\" separately and use only named imports from " + found.group(2) + ".")
        for found in DEFAULT_ONLY.finditer(text):
            if found.group(2) in NO_DEFAULT and found.group(1) != "React":
                problems.append(rel + ": `" + found.group(0) + "`: " + found.group(2) + " has no default export. Use a named import, for example import { " + found.group(1) + " } from \"" + found.group(2) + "\".")
        match = QUOTED_TEMPLATE.search(text)
        if match:
            problems.append(rel + ": " + match.group(0).strip()[:90] + " puts ${...} inside quotes, so the text is sent literally. Use backticks (`...${value}...`).")
    return problems


def routers_in(files):
    """Frontend files that create a router of their own."""
    found = []
    for rel, text in files:
        if not text or not is_frontend(rel):
            continue
        names = set()
        for imported in ROUTER_IMPORT.finditer(text):
            for part in imported.group(1).split(","):
                bits = part.strip().split(" as ")
                if bits and bits[0].strip() in ("BrowserRouter", "HashRouter", "MemoryRouter", "Router") and len(bits) == 2:
                    names.add(bits[1].strip())
        tags = [m.group(1) for m in ROUTER_TAG.finditer(text)]
        tags = tags + [name for name in names if re.search(r"<" + re.escape(name) + r"\b(?![\w.])", text)]
        if tags or ROUTER_PROVIDER.search(text):
            found.append(rel)
    return found


def web_roots(files):
    """Folders that hold a package.json with a frontend in them (src/ next to it)."""
    roots = set()
    for rel, _ in files:
        if rel.endswith("package.json") and "/node_modules/" not in rel:
            roots.add(rel[: -len("package.json")])
    return roots or {""}


def requirement_names(text):
    names = set()
    for line in (text or "").splitlines():
        line = line.split("#", 1)[0].strip()
        if not line or line.startswith("-"):
            continue
        name = re.split(r"[\[<>=!~;\s]", line, maxsplit=1)[0].strip().lower().replace("_", "-")
        if name:
            names.add(name)
    return names


def python_problems(files):
    """Third-party imports a backend uses that its requirements.txt does not list."""
    problems = []
    groups = {}
    for rel, text in files:
        if rel.endswith("requirements.txt"):
            groups.setdefault(rel[: -len("requirements.txt")], {"req": text, "code": []})
    if not groups:
        return problems
    for rel, text in files:
        if not rel.endswith(".py") or text is None:
            continue
        owner = max((folder for folder in groups if rel.startswith(folder)), key=len, default=None)
        if owner is not None:
            groups[owner]["code"].append((rel, text))
    for folder, group in groups.items():
        have = requirement_names(group["req"])
        if "uvicorn[standard]" in (group["req"] or ""):
            have.add("uvicorn")
        missing = {}
        local = {Path(rel).stem for rel, _ in group["code"]} | {part for rel, _ in group["code"] for part in Path(rel).parts}
        for rel, text in group["code"]:
            for found in PY_IMPORT.finditer(text):
                module = (found.group(1) or found.group(2) or "").split(".")[0]
                package = PY_PACKAGES.get(module)
                if package and module not in local and package.lower() not in have and not (package == "pyjwt" and "python-jose" in have):
                    missing.setdefault(package, rel)
            if NEEDS_EMAIL.search(text) and "email-validator" not in have and "pydantic[email]" not in (group["req"] or "").lower():
                missing.setdefault("email-validator", rel)
            if NEEDS_MULTIPART.search(text) and "python-multipart" not in have:
                missing.setdefault("python-multipart", rel)
        if missing:
            names = sorted(missing)
            where = (folder or "./") + "requirements.txt"
            problems.append("The backend uses " + ", ".join(names) + " but " + where + " does not list " + ("it" if len(names) == 1 else "them") + ", so the server crashes on a fresh install. Add " + ("it" if len(names) == 1 else "them") + " to " + where + ", install with the project's own virtualenv (" + (folder or "") + ".venv/bin/pip install -r requirements.txt, or pip install -r requirements.txt when there is none), then restart the service.")
    return problems


def empty_folders(root):
    """Folders inside the project with nothing in them (left over from mkdir -p plans)."""
    root = Path(root)
    found = []
    for folder, dirs, files in os.walk(root):
        dirs[:] = [d for d in dirs if d not in SKIP_DIRS and not d.startswith(".")]
        if folder == str(root):
            continue
        if not dirs and not files:
            found.append(Path(folder).relative_to(root).as_posix())
        if len(found) > 30:
            break
    # a parent that only holds empty folders is itself empty
    return sorted(found)


def route_names(files):
    """Lower-case words of the pages a frontend has: route paths and page file names."""
    names = set()
    for rel, text in files:
        lowered = rel.lower()
        if not is_frontend(rel) and not lowered.endswith((".html", ".py")):
            continue
        if any(part in lowered for part in ("/pages/", "/views/", "/screens/", "/routes/", "/app/")) or lowered.endswith(".html"):
            stem = lowered.rsplit("/", 1)[-1].split(".")[0]
            names.update(re.split(r"[^a-z0-9*]+", stem))
            folder = lowered.rsplit("/", 2)
            if len(folder) == 3 and folder[2].startswith(("page.", "index.", "+page.")):
                names.update(re.split(r"[^a-z0-9*]+", folder[1]))
        if text and is_frontend(rel):
            for found in ROUTE_PATH.finditer(text):
                path = found.group(1).lower()
                names.update(word for word in re.split(r"[^a-z0-9*]+", path) if word)
                if path.strip() in ("*", "/*"):
                    names.add("*")
    names.discard("")
    return names


def missing_pages(files, request):
    """Pages a real shop or public website needs that the project does not have."""
    text = str(request or "")
    kind = "shop" if SHOP_WORDS.search(text) else ("site" if SITE_WORDS.search(text) else "")
    if not kind:
        return []
    have = route_names(files)
    if len(have) < 2:
        return []
    missing = []
    for label, words in PAGE_NEEDS[kind]:
        if not any(word in have or any(name.startswith(word) for name in have if word != "*") for word in words):
            missing.append(label)
    return missing


def line_count(path):
    try:
        with open(path, "rb") as handle:
            return sum(1 for _ in handle)
    except OSError:
        return 0


def project_problems(root, request="", written=None):
    """Every project-wide problem as a list of instructions. `written` limits the size check to files the agent wrote."""
    root = Path(root)
    if not root.is_dir():
        return []
    files = []
    for rel, full in walk(root):
        if rel.endswith(WEB_SOURCE + (".py", ".html", ".txt", ".json", ".css")):
            files.append((rel, read(full)))
    problems = []
    for rel, text in files:
        problems.extend(file_problems(rel, text))
    for web in web_roots(files):
        inside = [(rel, text) for rel, text in files if rel.startswith(web)]
        makers = routers_in(inside)
        if len(makers) > 1:
            problems.append("More than one router: " + ", ".join(makers[:4]) + " each create one (BrowserRouter/Router/RouterProvider). React stops with an error and the page stays white. Keep the single <BrowserRouter> in main.jsx and use only <Routes>/<Route> in App.jsx.")
    problems.extend(python_problems(files))
    problems.extend(tailwind_problems(files))
    empty = empty_folders(root)
    if empty:
        problems.append("Empty folders: " + ", ".join(empty[:12]) + (" and " + str(len(empty) - 12) + " more" if len(empty) > 12 else "") + ". Folders without files are not structure, they are clutter. Put the real code in them or delete them (rmdir).")
    big = []
    for rel, full in walk(root):
        if not rel.endswith(WEB_SOURCE + (".py",)):
            continue
        if written is not None and rel not in written:
            continue
        lines = line_count(full)
        if lines > BIG_FILE_LINES:
            big.append(rel + " (" + str(lines) + " lines)")
    if big:
        problems.append("Very large single files: " + ", ".join(big[:4]) + ". Split them into pages, components, hooks, services and routes, and keep the app working.")
    missing = missing_pages(files, request)
    if missing:
        problems.append("A real " + ("shop" if SHOP_WORDS.search(str(request or "")) else "website") + " needs these pages, and this one has none for: " + ", ".join(missing) + ". Build each with real content, add its route, and link it from the header or footer.")
    return problems
