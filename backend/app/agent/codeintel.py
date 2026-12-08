"""Code intelligence for big projects: a symbol index, a ranked map of the project, definitions, references,
file outlines and the impact of a change (which files and tests depend on it).

Without it the agent knows a large codebase only through grep: it reads whole files to find one function, misses
callers when it renames something and runs every test after a small change. The index is built from the files on
disk (Python through its own parser, other languages through careful patterns), cached by modification time in
.forkwise/codeindex.json, so a project of thousands of files is indexed once and then only the changed files again.
"""
import ast
import json
import os
import re
import time
from pathlib import Path

from app.agent import sandbox

LANGS = {
    ".py": "python", ".js": "js", ".jsx": "js", ".mjs": "js", ".cjs": "js", ".ts": "js", ".tsx": "js", ".vue": "js", ".svelte": "js",
    ".go": "go", ".rs": "rust", ".java": "java", ".kt": "java", ".cs": "java", ".php": "php", ".rb": "ruby", ".swift": "swift",
    ".c": "c", ".h": "c", ".cc": "c", ".cpp": "c", ".hpp": "c", ".dart": "java",
}
MAX_FILE = 600_000
MAX_FILES = 12_000
INDEX_FILE = ".forkwise/codeindex.json"
MAP_SEEN = ".forkwise/codemap.sha"
MAP_MIN_FILES = 25
VERSION = 3
IDENT = re.compile(r"[A-Za-z_$][A-Za-z0-9_$]*")
KEYWORDS = {
    "if", "for", "while", "switch", "catch", "function", "return", "constructor", "else", "do", "try", "new", "await", "typeof",
    "super", "this", "with", "elif", "def", "class", "import", "from", "export", "default", "const", "let", "var", "async",
}

JS = [
    (re.compile(r"^\s*(?:export\s+)?(?:default\s+)?(?:async\s+)?function\s*\*?\s*([A-Za-z_$][\w$]*)\s*\("), "function"),
    (re.compile(r"^\s*(?:export\s+)?(?:default\s+)?(?:abstract\s+)?class\s+([A-Za-z_$][\w$]*)"), "class"),
    (re.compile(r"^\s*(?:export\s+)?(?:declare\s+)?(?:interface|type)\s+([A-Za-z_$][\w$]*)"), "type"),
    (re.compile(r"^\s*(?:export\s+)?(?:const\s+)?enum\s+([A-Za-z_$][\w$]*)"), "enum"),
    (re.compile(r"^\s*(?:export\s+)?(?:const|let|var)\s+([A-Za-z_$][\w$]*)\s*(?::[^=]+)?=\s*(?:async\s+)?(?:function\b|\([^)]*\)\s*(?::[^=]+)?=>|[A-Za-z_$][\w$]*\s*=>|(?:React\.)?(?:memo|forwardRef|createContext|lazy)\()"), "function"),
    (re.compile(r"^\s*(?:export\s+)?const\s+([A-Z][A-Z0-9_]{2,})\s*="), "constant"),
]
JS_METHOD = re.compile(r"^\s+(?:public\s+|private\s+|protected\s+|static\s+|async\s+|get\s+|set\s+|override\s+|readonly\s+)*([A-Za-z_$][\w$]*)\s*(?:<[^>]*>)?\s*\([^;]*\)\s*(?::\s*[^{=]+)?\{\s*$")
PATTERNS = {
    "go": [
        (re.compile(r"^func\s+\(\s*\w+\s+\*?(\w+)[^)]*\)\s*(\w+)\s*\("), "method"),
        (re.compile(r"^func\s+(\w+)\s*[\[(]"), "function"),
        (re.compile(r"^type\s+(\w+)\s+(?:struct|interface)"), "type"),
        (re.compile(r"^type\s+(\w+)\s"), "type"),
    ],
    "rust": [
        (re.compile(r"^\s*(?:pub(?:\([\w:]+\))?\s+)?(?:async\s+)?(?:unsafe\s+)?(?:const\s+)?fn\s+(\w+)"), "function"),
        (re.compile(r"^\s*(?:pub(?:\([\w:]+\))?\s+)?(?:struct|enum|trait|union|type)\s+(\w+)"), "type"),
        (re.compile(r"^\s*(?:pub(?:\([\w:]+\))?\s+)?mod\s+(\w+)"), "module"),
    ],
    "java": [
        (re.compile(r"^\s*(?:[\w@]+\s+)*(?:class|interface|enum|record|struct|object)\s+(\w+)"), "class"),
        (re.compile(r"^\s*(?:(?:public|private|protected|internal|static|final|abstract|override|virtual|async|synchronized|suspend|open|inline|fun|void|Future<[^>]*>)\s+)+[\w<>\[\],.?]*\s*(\w+)\s*\([^;]*$"), "method"),
        (re.compile(r"^\s*fun\s+(?:<[^>]*>\s*)?(?:[\w.]+\.)?(\w+)\s*\("), "function"),
    ],
    "php": [
        (re.compile(r"^\s*(?:abstract\s+|final\s+)?(?:class|interface|trait|enum)\s+(\w+)"), "class"),
        (re.compile(r"^\s*(?:(?:public|private|protected|static|abstract|final)\s+)*function\s+&?(\w+)"), "function"),
    ],
    "ruby": [
        (re.compile(r"^\s*(?:class|module)\s+([\w:]+)"), "class"),
        (re.compile(r"^\s*def\s+(?:self\.)?([\w?!=]+)"), "method"),
    ],
    "swift": [
        (re.compile(r"^\s*(?:[\w@]+\s+)*(?:class|struct|enum|protocol|extension|actor)\s+(\w+)"), "class"),
        (re.compile(r"^\s*(?:[\w@]+\s+)*func\s+(\w+)"), "function"),
    ],
    "c": [
        (re.compile(r"^\s*(?:class|struct|enum|union|namespace)\s+(\w+)\s*[{:]?\s*$"), "type"),
        (re.compile(r"^(?:[\w:<>*&,\s]+?)\b(\w+)\s*\([^;]*\)\s*(?:const\s*)?\{?\s*$"), "function"),
    ],
}
JS_IMPORT = re.compile(r"""(?:from\s+|import\s*\(\s*|require\s*\(\s*|import\s+)['"]([^'"]+)['"]""")
PY_FROM = re.compile(r"^\s*from\s+([\w.]+)\s+import\s+([^\n#]+)", re.M)
PY_PLAIN = re.compile(r"^\s*import\s+([\w.]+)", re.M)
TEST_NAME = re.compile(r"(^|/)(tests?|__tests__|spec)(/|$)|(^|/)test_[^/]+$|_test\.\w+$|\.(test|spec)\.\w+$")


def language(path):
    return LANGS.get(Path(path).suffix.lower(), "")


def python_symbols(text):
    tree = ast.parse(text)
    found = []

    def visit(nodes, parent):
        for node in nodes:
            if isinstance(node, ast.ClassDef):
                found.append({"name": node.name, "kind": "class", "line": node.lineno, "end": getattr(node, "end_lineno", node.lineno), "parent": parent})
                visit(node.body, node.name)
            elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                found.append({"name": node.name, "kind": "method" if parent else "function", "line": node.lineno, "end": getattr(node, "end_lineno", node.lineno), "parent": parent})
            elif isinstance(node, ast.Assign) and not parent:
                for target in node.targets:
                    if isinstance(target, ast.Name) and target.id.isupper() and len(target.id) > 2:
                        found.append({"name": target.id, "kind": "constant", "line": node.lineno, "end": node.lineno, "parent": ""})

    visit(tree.body, "")
    return found


def pattern_symbols(text, lang):
    found = []
    lines = text.split("\n")
    classes = []  # (indent, name) for js methods
    rules = JS if lang == "js" else PATTERNS.get(lang, [])
    for number, line in enumerate(lines, 1):
        if len(line) > 400 or not line.strip() or line.lstrip().startswith(("//", "#", "*", "/*")):
            continue
        indent = len(line) - len(line.lstrip())
        while classes and indent <= classes[-1][0] and line.strip() not in ("}", "};"):
            classes.pop()
        matched = False
        for rule, kind in rules:
            hit = rule.match(line)
            if not hit:
                continue
            if kind == "method" and lang == "go":
                found.append({"name": hit.group(2), "kind": "method", "line": number, "parent": hit.group(1)})
            else:
                name = hit.group(1)
                if name in KEYWORDS:
                    break
                parent = classes[-1][1] if classes and kind == "method" else ""
                found.append({"name": name, "kind": kind, "line": number, "parent": parent})
                if kind == "class":
                    classes.append((indent, name))
            matched = True
            break
        if not matched and lang == "js" and classes:
            hit = JS_METHOD.match(line)
            if hit and hit.group(1) not in KEYWORDS:
                found.append({"name": hit.group(1), "kind": "method", "line": number, "parent": classes[-1][1]})
    return found


def symbols_of(path, text):
    lang = language(path)
    if lang == "python":
        try:
            return python_symbols(text)
        except (SyntaxError, ValueError, RecursionError):
            return []
    if lang:
        return pattern_symbols(text, lang)
    return []


def imports_of(path, text):
    lang = language(path)
    if lang == "js":
        return sorted({match for match in JS_IMPORT.findall(text) if match.startswith(".") or match.startswith("@/") or match.startswith("~/")})[:80]
    if lang == "python":
        names = set()
        for match in PY_FROM.finditer(text):
            module = match.group(1)
            names.add(module)
            for part in match.group(2).replace("(", " ").replace(")", " ").split(","):
                item = part.strip().split(" as ")[0].strip()
                if item and item != "*" and IDENT.fullmatch(item):
                    names.add(module.rstrip(".") + "." + item if not module.endswith(".") else module + item)
        for match in PY_PLAIN.finditer(text):
            names.add(match.group(1))
        return sorted(names)[:80]
    return []


def looks_generated(text):
    lines = text.count("\n") + 1
    return len(text) / lines > 300 or "@generated" in text[:2000] or "DO NOT EDIT" in text[:2000]


def source_files(root):
    files = []
    for folder, dirs, names in os.walk(root):
        dirs[:] = [name for name in dirs if name not in sandbox.SKIP_DIRS and not name.startswith(".") and name not in ("dist", "build", "out", "target", "vendor", "coverage", "__pycache__")]
        for name in names:
            if language(name):
                files.append(Path(folder) / name)
                if len(files) >= MAX_FILES:
                    return files
    return files


def load_index(root):
    path = root / INDEX_FILE
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        if data.get("version") == VERSION:
            return data
    except (OSError, ValueError):
        pass
    return {"version": VERSION, "files": {}}


def build(root):
    """Indexes the changed files only; returns the index {files: {rel: {mtime, lines, lang, symbols, imports, words}}}."""
    root = Path(root)
    index = load_index(root)
    old = index["files"]
    fresh = {}
    changed = 0
    for path in source_files(root):
        rel = path.relative_to(root).as_posix()
        try:
            stat = path.stat()
        except OSError:
            continue
        if stat.st_size > MAX_FILE:
            continue
        entry = old.get(rel)
        if entry and entry["mtime"] == stat.st_mtime and entry["size"] == stat.st_size:
            fresh[rel] = entry
            continue
        try:
            text = path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        if looks_generated(text):
            continue
        changed = changed + 1
        words = sorted({word for word in IDENT.findall(text) if len(word) >= 3})
        fresh[rel] = {
            "mtime": stat.st_mtime, "size": stat.st_size, "lines": text.count("\n") + 1, "lang": language(rel),
            "symbols": symbols_of(rel, text)[:400], "imports": imports_of(rel, text), "words": words[:6000],
        }
    index["files"] = fresh
    if changed or len(fresh) != len(old):
        try:
            (root / ".forkwise").mkdir(exist_ok=True)
            (root / INDEX_FILE).write_text(json.dumps(index), encoding="utf-8")
        except OSError:
            pass
    return index


def word_sets(index):
    return {rel: set(entry["words"]) for rel, entry in index["files"].items()}


def is_test(rel):
    return bool(TEST_NAME.search(rel))


def rank(index):
    """How central each file is: how many other files use its symbols, and how many import it."""
    files = index["files"]
    words = word_sets(index)
    users = {}
    for rel, entry in files.items():
        for symbol in entry["symbols"]:
            name = symbol["name"]
            if len(name) < 4 or symbol["kind"] == "method":
                continue
            users.setdefault(name, set()).add(rel)
    # A name defined in many files ("render", "handle") says little about which one is used.
    total = max(1, len(files))
    score = {rel: 0.0 for rel in files}
    symbol_score = {}
    parts = {rel: [] for rel in files}
    for name, defining in users.items():
        if len(defining) > 3:
            continue
        using = sum(1 for rel, ws in words.items() if name in ws and rel not in defining)
        # A name found in most files ("result", "text") is a common word, not a sign that the file is used:
        # weight each use by how specific the name is, (1 - share of files holding it) squared.
        specific = (1 - using / total) ** 2
        for rel in defining:
            symbol_score[(rel, name)] = using * specific
            parts[rel].append(min(using, 40) * specific / len(defining))
    for rel, values in parts.items():
        # The ten strongest symbols decide, so a huge file is not central just for being huge.
        score[rel] = sum(sorted(values, reverse=True)[:10])
    for rel, entry in files.items():
        for target in entry["imports"]:
            hit = resolve_import(rel, target, files)
            if hit and hit != rel:
                score[hit] = score[hit] + 3
    for rel in files:
        if is_test(rel):
            score[rel] = score[rel] * 0.2
    return score, symbol_score


JS_EXTS = ("", ".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs", ".vue", ".svelte", "/index.js", "/index.jsx", "/index.ts", "/index.tsx")


def resolve_import(rel, target, files):
    """The project file an import points at, or '' (packages and unknown paths)."""
    target = target.replace("\\", "/")
    if target.startswith("."):
        base = os.path.normpath(os.path.join(os.path.dirname(rel), target)).replace(os.sep, "/")
        for ext in JS_EXTS:
            if base + ext in files:
                return base + ext
        return ""
    if target.startswith(("@/", "~/")):
        tail = target[2:]
        for prefix in ("src/", "app/", ""):
            for ext in JS_EXTS:
                if prefix + tail + ext in files:
                    return prefix + tail + ext
        return ""
    if language(rel) == "python":
        dotted = target.lstrip(".").replace(".", "/")
        for candidate in (dotted + ".py", dotted + "/__init__.py"):
            for path in files:
                if path == candidate or path.endswith("/" + candidate):
                    return path
    return ""


def project_map(root, budget=7000):
    index = build(root)
    files = index["files"]
    if not files:
        return "No source files found."
    score, symbol_score = rank(index)
    langs = {}
    lines_total = 0
    for entry in files.values():
        langs[entry["lang"]] = langs.get(entry["lang"], 0) + 1
        lines_total = lines_total + entry["lines"]
    folders = {}
    for rel in files:
        top = rel.split("/")[0] if "/" in rel else "."
        folders[top] = folders.get(top, 0) + 1
    head = [
        "Project map: " + str(len(files)) + " source files, " + "{:,}".format(lines_total) + " lines (" + ", ".join(k + " " + str(v) for k, v in sorted(langs.items(), key=lambda kv: -kv[1])) + ").",
        "Folders: " + ", ".join(k + " (" + str(v) + ")" for k, v in sorted(folders.items(), key=lambda kv: -kv[1])[:14]) + ".",
        "Most used files first, with their main symbols (line numbers). Use code with action outline, find, refs or impact instead of reading whole files:",
    ]
    body = []
    used = sum(len(line) for line in head)
    for rel in sorted(files, key=lambda r: (-score[r], r)):
        entry = files[rel]
        tops = [s for s in entry["symbols"] if s["kind"] != "method" or not s.get("parent")]
        methods = [s for s in entry["symbols"] if s["kind"] == "method" and s.get("parent")]
        tops.sort(key=lambda s: -symbol_score.get((rel, s["name"]), 0))
        shown = [s["name"] + ":" + str(s["line"]) for s in tops[:8]]
        if len(tops) > 8:
            shown.append("+" + str(len(tops) - 8))
        if methods and len(shown) < 6:
            shown.append(str(len(methods)) + " methods")
        if not entry["symbols"] and entry["lines"] < 5:
            continue
        line = "- " + rel + " (" + str(entry["lines"]) + " lines)" + (": " + ", ".join(shown) if shown else "")
        if used + len(line) > budget:
            body.append("- … " + str(len(files) - len(body)) + " more files")
            break
        body.append(line)
        used = used + len(line)
    return "\n".join(head + body)


def find(root, name):
    index = build(root)
    name = name.strip()
    short = name.rsplit(".", 1)[-1]
    exact = []
    loose = []
    for rel, entry in index["files"].items():
        for symbol in entry["symbols"]:
            full = (symbol.get("parent") + "." if symbol.get("parent") else "") + symbol["name"]
            if symbol["name"] == short and (short == name or full == name):
                exact.append((rel, symbol))
            elif short.lower() in symbol["name"].lower() and len(short) >= 3:
                loose.append((rel, symbol))
    hits = exact or loose[:30]
    if not hits:
        return "No definition of " + name + " in the index. Try refs, or grep for it."
    lines = [("Definitions of " if exact else "No exact match; similar names for ") + name + ":"]
    for rel, symbol in hits[:30]:
        snippet = ""
        try:
            text = (Path(root) / rel).read_text(encoding="utf-8", errors="replace").split("\n")
            snippet = text[symbol["line"] - 1].strip()[:160]
        except (OSError, IndexError):
            pass
        where = rel + ":" + str(symbol["line"])
        owner = " in " + symbol["parent"] if symbol.get("parent") else ""
        lines.append("- " + where + " " + symbol["kind"] + owner + ("  │ " + snippet if snippet else ""))
    return "\n".join(lines)


def refs(root, name, limit=80):
    index = build(root)
    short = name.strip().rsplit(".", 1)[-1]
    if not IDENT.fullmatch(short):
        return "Give a symbol name (letters, digits, _)."
    word = re.compile(r"(?<![\w$])" + re.escape(short) + r"(?![\w$])")
    out = []
    files_hit = 0
    total = 0
    for rel, entry in sorted(index["files"].items()):
        if short not in entry["words"] and len(short) >= 3:
            continue
        try:
            lines = (Path(root) / rel).read_text(encoding="utf-8", errors="replace").split("\n")
        except OSError:
            continue
        found = [(number, line) for number, line in enumerate(lines, 1) if word.search(line)]
        if not found:
            continue
        files_hit = files_hit + 1
        total = total + len(found)
        if len(out) < limit:
            out.append(rel + (" (test)" if is_test(rel) else "") + ":")
            for number, line in found[:8]:
                out.append("  " + str(number) + ": " + line.strip()[:160])
            if len(found) > 8:
                out.append("  … " + str(len(found) - 8) + " more in this file")
    if not out:
        return "No use of " + short + " found."
    return short + " is used " + str(total) + " times in " + str(files_hit) + " files:\n" + "\n".join(out)


def outline(root, rel):
    target = sandbox_path(root, rel)
    if not target.exists() or target.is_dir():
        return "File not found: " + rel
    text = target.read_text(encoding="utf-8", errors="replace")
    symbols = symbols_of(rel, text)
    lines = text.count("\n") + 1
    if not symbols:
        return rel + " (" + str(lines) + " lines): no classes or functions found."
    out = [rel + " (" + str(lines) + " lines). Read a part with read_file offset and limit:"]
    for symbol in symbols:
        pad = "    " if symbol.get("parent") else "  "
        span = "-" + str(symbol["end"]) if symbol.get("end") and symbol["end"] != symbol["line"] else ""
        out.append(pad + str(symbol["line"]) + span + "  " + symbol["kind"] + " " + symbol["name"])
    return "\n".join(out[:400])


def sandbox_path(root, rel):
    target = (Path(root) / rel).resolve()
    if not str(target).startswith(str(Path(root).resolve())):
        raise ValueError("Path outside the project.")
    return target


def impact(root, paths):
    """What depends on these files: the files that use their symbols, and the tests among them."""
    index = build(root)
    files = index["files"]
    words = word_sets(index)
    wanted = []
    for rel in paths:
        rel = rel.strip().lstrip("./")
        if rel in files:
            wanted.append(rel)
    if not wanted:
        return "None of these files are in the index: " + ", ".join(paths), [], []
    names = {}
    for rel in wanted:
        for symbol in files[rel]["symbols"]:
            if len(symbol["name"]) >= 4 and symbol["name"] not in KEYWORDS:
                names.setdefault(symbol["name"], rel)
    users = {}
    for other, ws in words.items():
        if other in wanted:
            continue
        hit = sorted(name for name in names if name in ws)
        imported = [rel for rel in wanted if any(resolve_import(other, target, files) == rel for target in files[other]["imports"])]
        if hit or imported:
            users[other] = hit[:6] or ["imports " + rel for rel in imported]
    tests = sorted(rel for rel in users if is_test(rel)) + sorted(rel for rel in wanted if is_test(rel))
    lines = ["Changed: " + ", ".join(wanted), str(len(users)) + " files use what they define."]
    for rel in sorted(users, key=lambda r: (is_test(r), r))[:60]:
        lines.append("- " + rel + (" (test)" if is_test(rel) else "") + ": " + ", ".join(users[rel]))
    if tests:
        lines.append("Tests to run: " + " ".join(tests[:30]))
    else:
        lines.append("No test uses these files. Add one if the change matters.")
    return "\n".join(lines), sorted(users), tests


def test_command(root, tests):
    """A command that runs only these tests, or '' when the project's runner is unknown."""
    root = Path(root)
    py = [t for t in tests if t.endswith(".py")]
    js = [t for t in tests if language(t) == "js"]
    if py:
        return "python -m pytest -q " + " ".join(py[:30])
    if js:
        try:
            package = json.loads((root / "package.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            package = {}
        deps = {**package.get("dependencies", {}), **package.get("devDependencies", {})}
        if "vitest" in deps:
            return "npx vitest run " + " ".join(js[:30])
        if "jest" in deps:
            return "npx jest " + " ".join(js[:30])
        return "node --test " + " ".join(js[:30])
    go = sorted({"./" + t.rsplit("/", 1)[0] if "/" in t else "." for t in tests if t.endswith("_test.go")})
    if go:
        return "go test " + " ".join(go)
    return ""


def map_note(root):
    """The project map for the start of a task, once per change of the project. '' for small projects."""
    root = Path(root)
    try:
        count = len(source_files(root))
    except OSError:
        return ""
    if count < MAP_MIN_FILES:
        return ""
    index = build(root)
    # A new map only when the layout really changed: a new top folder, or a fifth more or fewer files. Edits inside
    # files, or a few new files while building, do not need one; a map in every message would cost about 1,500
    # tokens each time.
    count = len(index["files"])
    folders = sorted({rel.split("/")[0] for rel in index["files"] if "/" in rel})
    seen = root / MAP_SEEN
    try:
        last = json.loads(seen.read_text()) if seen.exists() else None
    except (OSError, ValueError):
        last = None
    if isinstance(last, dict) and last.get("folders") == folders and abs(count - last.get("count", 0)) < 0.2 * max(1, last.get("count", 0)):
        return ""
    try:
        seen.parent.mkdir(exist_ok=True)
        seen.write_text(json.dumps({"count": count, "folders": folders}))
    except OSError:
        pass
    return project_map(root, budget=6000)


# Search by meaning, with no embedding service: BM25 over the project's functions and classes. Identifiers are
# split into words (handlePaymentRetry -> handle, payment, retry) and lightly stemmed, so "where do we retry failed
# payments" finds retryPayment in billing/stripe.py. BM25 scores a chunk d for query q as
#   sum over terms t in q of idf(t) * f(t,d) * (k1 + 1) / (f(t,d) + k1 * (1 - b + b * |d| / avgdl)),
# with idf(t) = ln(1 + (N - n(t) + 0.5) / (n(t) + 0.5)); k1 = 1.2 and b = 0.75 are the standard values.
WORD = re.compile(r"[A-Za-z][a-z]+|[A-Z]+(?![a-z])|\d+")
STOP = {"the", "and", "for", "with", "this", "that", "from", "where", "what", "how", "does", "into", "are", "was", "our", "use", "used",
        "when", "which", "there", "then", "than", "get", "set", "new", "return", "const", "function", "def", "self", "let", "var",
        "import", "export", "class", "true", "false", "none", "null", "await", "async", "do", "we", "is", "it", "of", "to", "in", "on", "an", "a"}
K1 = 1.2
B = 0.75


def stem(word):
    for tail in ("ing", "ies", "ied", "ed", "es", "s"):
        if word.endswith(tail) and len(word) - len(tail) >= 3:
            return word[: -len(tail)] + ("y" if tail in ("ies", "ied") else "")
    return word


def terms(text):
    found = []
    for token in IDENT.findall(text):
        for part in WORD.findall(token):
            word = part.lower()
            if len(word) >= 2 and word not in STOP:
                found.append(stem(word))
    return found


def chunks_of(rel, text, symbols):
    lines = text.split("\n")
    starts = sorted({s["line"] for s in symbols if s["line"] >= 1})
    pieces = []
    if not starts:
        for start in range(0, len(lines), 60):
            pieces.append((start + 1, min(len(lines), start + 60), "", ""))
        return pieces
    if starts[0] > 1:
        pieces.append((1, starts[0] - 1, "", ""))
    by_line = {}
    for symbol in symbols:
        by_line.setdefault(symbol["line"], symbol)
    for index, start in enumerate(starts):
        end = (starts[index + 1] - 1) if index + 1 < len(starts) else len(lines)
        symbol = by_line[start]
        label = ((symbol.get("parent") + ".") if symbol.get("parent") else "") + symbol["name"]
        pieces.append((start, min(end, start + 120), symbol["kind"], label))
    return pieces


def search(root, query, limit=12):
    index = build(root)
    wanted = terms(query)
    if not wanted:
        return "Write what you are looking for in a few words, for example: where failed payments are retried."
    wanted_set = set(wanted)
    candidates = []
    for rel, entry in index["files"].items():
        words = {stem(part.lower()) for word in entry["words"] for part in WORD.findall(word)}
        path_words = set(terms(rel.replace("/", " ")))
        if wanted_set & (words | path_words):
            candidates.append(rel)
    documents = []
    for rel in candidates:
        try:
            text = (Path(root) / rel).read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        lines = text.split("\n")
        path_terms = terms(rel.replace("/", " "))
        for start, end, kind, label in chunks_of(rel, text, index["files"][rel]["symbols"]):
            body = "\n".join(lines[start - 1:end])
            # The name of a function and its file say what it is for: they count three times.
            words = terms(body) + 3 * (terms(label) + path_terms)
            if words:
                documents.append((rel, start, end, kind, label, words))
    if not documents:
        return "Nothing in the code matches " + repr(query) + ". Try other words, or grep for a name."
    count = len(documents)
    average = sum(len(doc[5]) for doc in documents) / count
    holding = {}
    for doc in documents:
        for word in set(doc[5]) & wanted_set:
            holding[word] = holding.get(word, 0) + 1
    import math
    scored = []
    for rel, start, end, kind, label, words in documents:
        counts = {}
        for word in words:
            if word in wanted_set:
                counts[word] = counts.get(word, 0) + 1
        if not counts:
            continue
        score = 0.0
        for word, freq in counts.items():
            idf = math.log(1 + (count - holding[word] + 0.5) / (holding[word] + 0.5))
            score = score + idf * freq * (K1 + 1) / (freq + K1 * (1 - B + B * len(words) / average))
        scored.append((score, rel, start, end, kind, label))
    scored.sort(key=lambda item: -item[0])
    out = ["Best matches for " + repr(query) + " (file:lines, what, score):"]
    for score, rel, start, end, kind, label in scored[:limit]:
        out.append("- " + rel + ":" + str(start) + "-" + str(end) + "  " + ((kind + " " + label) if label else "top of file") + "  (" + str(round(score, 1)) + ")")
    return "\n".join(out)


ACTIONS = ("map", "search", "find", "refs", "outline", "impact")


async def run_tool(run, args):
    from app.agent import tools
    import asyncio
    if run.local:
        return tools.result("code works on the cloud workspace. On the user's computer use grep and glob.", ok=False)
    action = str(args.get("action") or "").strip().lower()
    if action not in ACTIONS:
        return tools.result("action must be one of: " + ", ".join(ACTIONS) + ".", ok=False)
    root = sandbox.host_root(run.wid)
    name = str(args.get("name") or args.get("query") or "").strip()
    try:
        if action == "map":
            text = await asyncio.to_thread(project_map, root, 9000)
        elif action == "search":
            text = await asyncio.to_thread(search, root, args.get("query") or name, 12)
        elif action in ("find", "refs"):
            if not name:
                return tools.result("Give name: the function, class or variable.", ok=False)
            text = await asyncio.to_thread(find if action == "find" else refs, root, name)
        elif action == "outline":
            path = str(args.get("path") or "").strip()
            if not path:
                return tools.result("Give path: the file to outline.", ok=False)
            rel = sandbox.relative(run.wid, sandbox.resolve(run.wid, path))
            text = await asyncio.to_thread(outline, root, rel)
        else:
            paths = args.get("paths") or ([args["path"]] if args.get("path") else [])
            if isinstance(paths, str):
                paths = [part.strip() for part in re.split(r"[,\n]", paths) if part.strip()]
            if not paths:
                paths = sorted(getattr(run, "wrote", {}) or {})
            if not paths:
                return tools.result("Give paths: the files you changed.", ok=False)
            text, users, tests = await asyncio.to_thread(impact, root, [sandbox.relative(run.wid, sandbox.resolve(run.wid, p)) for p in paths])
            command = test_command(root, tests) if tests else ""
            if command:
                text = text + "\nRun only these tests: " + command
    except (OSError, ValueError) as problem:
        return tools.result("code " + action + " failed: " + str(problem)[:300], ok=False)
    return tools.result(text[:24000])
