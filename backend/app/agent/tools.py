import asyncio
import base64
import difflib
import fnmatch
import json
import os
import re
import shlex
import time
from pathlib import Path
import httpx
from app.agent import library
from app import db, config
from app.agent import sandbox, web, specs, mcp, integrations, venture, ship

TEXT_LIMIT = 40000
IMAGE_TYPES = [".png", ".jpg", ".jpeg", ".gif", ".webp"]
SHOT_SCRIPT_LOCAL = str(config.ROOT / "sandbox" / "shot.py")
BROWSER_SCRIPT_LOCAL = str(config.ROOT / "sandbox" / "browser.py")


def result(text, ok=True, meta=None, image=None, end_turn=False):
    return {"text": text, "ok": ok, "meta": meta or {}, "image": image, "end_turn": end_turn}


def short(text, limit=TEXT_LIMIT):
    if len(text) <= limit:
        return text
    half = limit // 2
    return text[:half] + "\n\n[... " + str(len(text) - limit) + " characters cut ...]\n\n" + text[-half:]


def numbered(text, offset, limit):
    lines = text.split("\n")
    start = max(1, offset or 1)
    count = limit or 800
    end = min(len(lines), start + count - 1)
    out = []
    line_no = start
    while line_no <= end:
        line = lines[line_no - 1]
        if len(line) > 2000:
            line = line[:2000] + " [line cut]"
        out.append(str(line_no).rjust(5) + "  " + line)
        line_no = line_no + 1
    footer = ""
    if end < len(lines):
        footer = "\n[file has " + str(len(lines)) + " lines; read more with offset=" + str(end + 1) + "]"
    if len(out) == 0:
        return "[empty file]"
    return "\n".join(out) + footer


def make_diff(old, new, path):
    lines = difflib.unified_diff(old.splitlines(), new.splitlines(), "a/" + path, "b/" + path, lineterm="", n=2)
    text = "\n".join(lines)
    if len(text) > 30000:
        text = text[:30000] + "\n[diff cut]"
    return text


def count_changes(diff):
    added = 0
    removed = 0
    for line in diff.split("\n"):
        if line.startswith("+") and not line.startswith("+++"):
            added = added + 1
        elif line.startswith("-") and not line.startswith("---"):
            removed = removed + 1
    return added, removed


def read_settings(wid):
    path = sandbox.host_root(wid) / ".forkwise" / "settings.json"
    if not path.exists():
        return {}
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except ValueError:
        return {}


def blocked_command(run, command):
    deny = read_settings(run.wid).get("deny") or []
    for pattern in deny:
        if pattern and pattern in command:
            return pattern
    return ""


def guess_kind(path):
    lower = path.lower()
    for ending in IMAGE_TYPES + [".svg"]:
        if lower.endswith(ending):
            return "image"
    for ending in [".mp4", ".webm", ".mov", ".mkv"]:
        if lower.endswith(ending):
            return "video"
    for ending in [".mp3", ".wav", ".ogg", ".m4a", ".flac"]:
        if lower.endswith(ending):
            return "audio"
    if lower.endswith(".pdf"):
        return "pdf"
    if lower.endswith(".html") or lower.endswith(".htm"):
        return "html"
    return "file"


def image_data(path):
    data = Path(path).read_bytes()
    if len(data) > 5 * 1024 * 1024:
        return None
    kind = "png"
    lower = str(path).lower()
    if lower.endswith(".jpg") or lower.endswith(".jpeg"):
        kind = "jpeg"
    elif lower.endswith(".webp"):
        kind = "webp"
    elif lower.endswith(".gif"):
        kind = "gif"
    return "data:image/" + kind + ";base64," + base64.b64encode(data).decode("ascii")


async def read_file(run, args):
    target = sandbox.resolve(run.wid, args.get("path"))
    rel = sandbox.relative(run.wid, target)
    if not target.exists():
        return result("File not found: " + rel, ok=False)
    if target.is_dir():
        return result(rel + " is a folder. Use list_dir.", ok=False)
    if target.suffix.lower() in IMAGE_TYPES:
        if run.vision:
            return result("Image " + rel + " (" + str(target.stat().st_size) + " bytes), attached below.", meta={"image": rel}, image=image_data(target))
        return result(await read_picture(run, target, rel), meta={"image": rel})
    if target.suffix.lower() == ".pdf":
        return result(await read_pdf(run, target, rel, args.get("pages")), meta={"pdf": rel})
    raw = target.read_bytes()
    if b"\x00" in raw[:4000]:
        return result(rel + " is a binary file of " + str(len(raw)) + " bytes.", ok=False)
    text = raw.decode("utf-8", "replace")
    run.read_files[rel] = True
    lines = text.count("\n") + 1
    body = short(numbered(text, args.get("offset"), args.get("limit")))
    if lines > OUTLINE_AFTER and not args.get("offset") and not args.get("limit"):
        try:
            from app.agent import codeintel
            symbols = codeintel.symbols_of(rel, text)
        except Exception:
            symbols = []
        if len(symbols) >= 3:
            listed = ", ".join(s["name"] + ":" + str(s["line"]) for s in symbols if not s.get("parent"))[:1500]
            body = body + "\n\n[" + rel + " has " + str(lines) + " lines. Its parts: " + listed + ". Next time read only the part you need with offset and limit, or use code outline.]"
    return result(body, meta={"lines": lines})


OUTLINE_AFTER = 400



OCR_LANGS = "eng+fas+ara"
PDF_PAGE_TEXT = 40
PDF_SCAN_PAGES = 8


async def ocr_text(run, rel):
    """Text of a picture from Tesseract in the sandbox, or "" when it is not installed or finds nothing."""
    out = await sandbox.run(run.wid, "command -v tesseract >/dev/null && tesseract " + shlex.quote(rel) + " stdout -l " + OCR_LANGS + " 2>/dev/null", timeout=180, limit=30000)
    return (out.get("output") or "").strip() if out.get("code") == 0 else ""


async def read_picture(run, target, rel, what=""):
    """Words for a picture the working model cannot see: a vision model reads it, else OCR. Never pretends."""
    from app.agent import vision
    words, label = await vision.transcribe(run, image_data(target), what or ("the image " + rel))
    if words:
        return "Image " + rel + ". Your model cannot see pictures, so " + label + " read it for you:\n\n" + words
    found = await ocr_text(run, rel)
    if found:
        return ("Image " + rel + ". Your model cannot see pictures and no vision model is set up, so this is the text OCR found "
                "(layout and pictures are lost, letters can be wrong):\n\n" + short(found, 20000))
    return ("Image " + rel + " (" + str(target.stat().st_size) + " bytes). You cannot see it: your model has no vision, no vision model is "
            "set up and OCR found no text. Do not guess what it shows. Tell the user, and ask them to type the important parts or to choose a model that can see.")


def page_range(text, total):
    """'3', '2-5', '1,4,7' -> sorted page numbers within 1..total."""
    pages = []
    for part in str(text or "").replace(" ", "").split(","):
        if not part:
            continue
        if "-" in part:
            a, _, b = part.partition("-")
            if a.isdigit() and b.isdigit():
                pages.extend(range(int(a), int(b) + 1))
        elif part.isdigit():
            pages.append(int(part))
    return sorted(set(p for p in pages if 1 <= p <= total))


async def read_pdf(run, target, rel, wanted=None):
    """The text of a PDF page by page. Scanned pages (no text layer) are rendered and read like pictures."""
    quoted = shlex.quote(rel)
    count = await sandbox.run(run.wid, "pdfinfo " + quoted + " 2>/dev/null | awk '/^Pages:/{print $2}'", timeout=30, limit=200)
    total = int((count.get("output") or "0").strip() or 0) if (count.get("output") or "").strip().isdigit() else 0
    if total == 0:
        return rel + " could not be opened as a PDF (it may be damaged or protected)."
    pages = page_range(wanted, total) or list(range(1, total + 1))
    out = await sandbox.run(run.wid, "pdftotext -layout -f " + str(pages[0]) + " -l " + str(pages[-1]) + " " + quoted + " - 2>/dev/null", timeout=120, limit=400000)
    texts = (out.get("output") or "").split("\f")
    parts = []
    scanned = []
    for offset, number in enumerate(range(pages[0], pages[-1] + 1)):
        if number not in pages:
            continue
        text = texts[offset].strip() if offset < len(texts) else ""
        if len(text) >= PDF_PAGE_TEXT:
            parts.append("--- page " + str(number) + " ---\n" + text)
        else:
            scanned.append(number)
    note = ""
    if scanned:
        todo = scanned[:PDF_SCAN_PAGES]
        folder = ".forkwise/pdfpages"
        for number in todo:
            image_rel = folder + "/" + target.stem[:40] + "-p" + str(number)
            await sandbox.run(run.wid, "mkdir -p " + folder + " && pdftoppm -r 140 -png -singlefile -f " + str(number) + " -l " + str(number) + " " + quoted + " " + shlex.quote(image_rel), timeout=120, limit=2000)
            image = sandbox.resolve(run.wid, image_rel + ".png")
            if not image.exists():
                parts.append("--- page " + str(number) + " ---\n[could not render this page]")
                continue
            if run.vision:
                words, label = "", ""
                from app.agent import vision
                words, label = await vision.transcribe(run, image_data(image), "page " + str(number) + " of the scanned PDF " + rel)
                parts.append("--- page " + str(number) + " (scanned, read by " + (label or "OCR") + ") ---\n" + (words or await ocr_text(run, image_rel + ".png") or "[no text found]"))
            else:
                parts.append("--- page " + str(number) + " (scanned) ---\n" + await read_picture(run, image, image_rel + ".png", "page " + str(number) + " of the scanned PDF " + rel))
        if len(scanned) > len(todo):
            rest = scanned[len(todo):]
            note = ("\n\n" + str(len(rest)) + " more scanned page(s) were not read yet (" + ", ".join(str(n) for n in rest[:20]) +
                    "). Read them with read_file path=" + rel + " pages=" + str(rest[0]) + "-" + str(rest[min(len(rest), PDF_SCAN_PAGES) - 1]) + ".")
    parts.sort(key=lambda item: int(re.search(r"page (\d+)", item).group(1)))
    head = rel + ": " + str(total) + " page(s)" + (", " + str(len(scanned)) + " of the pages shown are scanned pictures" if scanned else "") + ".\n\n"
    return head + short("\n\n".join(parts), 60000) + note


UPLOAD_NOTE = ("{rel} is a file the user uploaded. Their originals are never changed: write your result to a new file "
               "(for example outputs/{name} or {stem}-edited{suffix}) and leave {rel} as it is.")
UPLOAD_TOUCH = re.compile(r"(?:^|[;&|\s])(?:rm|mv|shred|truncate|unlink)\b[^;&|]*\buploads/|>\s*['\"]?(?:\./|/workspace/)?uploads/[^\s;&|]+|\bsed\s+-i[^;&|]*\buploads/")


def upload_original(run, target, rel):
    """Text that refuses a change to a file the user uploaded, or "" when the path is not one."""
    parts = str(rel or "").replace("\\", "/").split("/")
    if not parts or parts[0] != "uploads" or not Path(target).exists():
        return ""
    name = parts[-1]
    stem, dot, ext = name.rpartition(".")
    if not dot:
        stem, ext = name, ""
    return UPLOAD_NOTE.format(rel=rel, name=name, stem="outputs/" + stem, suffix=("." + ext) if ext else "")


FENCED = re.compile(r"```[\w+.-]*[^\n]*\n(.*?)\n```", re.S)
HTML_DOC = re.compile(r"(<!DOCTYPE html.*?</html>|<html[\s>].*?</html>)", re.S | re.I)


def drafted_file(text, rel):
    """The file a model wrote out in its text this turn (a fenced block, or a whole HTML page), or None."""
    text = str(text or "")
    if len(text) < 400:
        return None
    pieces = []
    if rel.lower().endswith((".html", ".htm")):
        pieces.extend(HTML_DOC.findall(text))
    pieces.extend(FENCED.findall(text))
    pieces = [piece for piece in pieces if piece.count("\n") >= 20]
    if not pieces:
        return None
    best = max(pieces, key=len)
    return best.rstrip() + "\n"


async def write_file(run, args):
    target = sandbox.resolve(run.wid, args.get("path"))
    rel = sandbox.relative(run.wid, target)
    refused = upload_original(run, target, rel)
    if refused:
        return result(refused, ok=False)
    content = args.get("content")
    found_in_text = False
    if content is None:
        # Some models write the file in their reply or their thinking and then call write_file with the path only.
        # The text is already there: use it rather than make the model write it all again.
        content = drafted_file(getattr(run, "last_turn_text", ""), rel)
        found_in_text = content is not None
    if content is None:
        return result("write_file needs content: the whole text of " + rel + ". Nothing was written. Do not draft the file in your thinking or your reply: put it straight into write_file(path, content). For a long file, send it in parts of at most about 250 lines: the first part with more: true, then the next parts with append: true (more: true on each part except the last).", ok=False)
    if not isinstance(content, str):
        content = json.dumps(content, ensure_ascii=False, indent=2) if isinstance(content, (dict, list)) else str(content)
    old = ""
    existed = target.exists()
    if existed:
        old = target.read_text(encoding="utf-8", errors="replace")
    appending = bool(args.get("append")) and existed
    whole = old + content if appending else content
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(whole, encoding="utf-8")
    diff = make_diff(old, whole, rel)
    added, removed = count_changes(diff)
    word = "Added to " if appending else "Replaced " if existed else "Created "
    run.changed = True
    more = bool(args.get("more"))
    lines = whole.count("\n") + 1
    text = word + rel + " (" + str(lines) + " lines" + (" so far" if more else "") + ")."
    if args.get("_salvaged"):
        tail = "\n".join(whole.rstrip("\n").split("\n")[-3:])
        text = ("Your write_file call for " + rel + " was cut off by the output limit, so the " + str(content.count("\n")) + " whole lines that arrived were saved as its first part (" + str(lines - 1) + " lines in the file now). "
                "The file ends with:\n" + tail + "\nContinue right after that last line with write_file(path, content, append: true), in parts of at most about 250 lines, with more: true on every part except the last. Do not resend what is already saved.")
    elif found_in_text:
        text = text + " The call had no content, so the file was taken from the text you wrote this turn. Read it back if you are not sure it is complete."
    elif more:
        text = text + " Send the next part with write_file(path, content, append: true); the code check runs after the last part (without more)."
    return result(text, meta={"path": rel, "diff": diff, "added": added, "removed": removed, "created": not existed and not appending, "partial": more})


def nearest_hint(text, old):
    """When an edit does not match, show the closest real lines with numbers, so the next try copies them exactly."""
    import difflib
    lines = text.splitlines()
    wanted = [line.strip() for line in old.splitlines() if line.strip()]
    if not wanted or not lines:
        return "Read the file again and copy the text exactly, including spaces."
    first = wanted[0]
    best, score = -1, 0.0
    for index, line in enumerate(lines):
        value = difflib.SequenceMatcher(None, first, line.strip()).ratio() if abs(len(line.strip()) - len(first)) < 80 else 0.0
        if value > score:
            best, score = index, value
    if best < 0 or score < 0.6:
        return "Nothing close to it is in the file. Read the file (read_file) and copy the lines you want to change exactly."
    start = max(0, best - 1)
    end = min(len(lines), best + min(max(len(wanted), 1), 10) + 2)
    block = "\n".join(str(number + 1) + ": " + lines[number] for number in range(start, end))
    flat_old = " ".join(wanted)
    flat_new = " ".join(line.strip() for line in lines[best:best + len(wanted)])
    same = "The words match but spaces, tabs or line breaks differ. " if flat_old == flat_new else ""
    return same + "The closest text in the file is (line number: text):\n" + block + "\nCopy from these lines exactly, without the line numbers."


def indent_of(line):
    return line[: len(line) - len(line.lstrip(" \t"))]


def loose_replace(text, old, new, replace_all=False):
    """Matches old_string line by line ignoring the spaces and tabs at the start and end of each line (the usual
    reason a copied block does not match: a trailing space, tabs, or a different indent). Applies only when the
    match is unique (or replace_all); the new text is re-indented to the file's indent. None when nothing fits."""
    wanted = old.strip("\n").split("\n")
    if not any(line.strip() for line in wanted):
        return None
    keys = [line.strip() for line in wanted]
    lines = text.split("\n")
    size = len(keys)
    hits = []
    index = 0
    while index + size <= len(lines):
        if all(lines[index + offset].strip() == keys[offset] for offset in range(size)):
            hits.append(index)
            index = index + size
        else:
            index = index + 1
    if not hits or (len(hits) > 1 and not replace_all):
        return None
    first = next(offset for offset, key in enumerate(keys) if key)
    replacement_lines = new.strip("\n").split("\n") if new.strip("\n") else []
    for start in reversed(hits):
        theirs = indent_of(wanted[first])
        ours = indent_of(lines[start + first])
        fitted = []
        for line in replacement_lines:
            if line.strip() == "":
                fitted.append("")
            elif line.startswith(theirs):
                fitted.append(ours + line[len(theirs):])
            else:
                fitted.append(ours + line.lstrip(" \t") if not theirs else line)
        lines[start:start + size] = fitted
    return "\n".join(lines)


def replace_once(text, old, new, replace_all, rel):
    if old == "":
        return None, "old_string is empty. Use write_file to create a file."
    count = text.count(old)
    if count == 0:
        stripped = old.strip()
        if stripped and text.count(stripped) == 1:
            return text.replace(stripped, new.strip(), 1), ""
        loose = loose_replace(text, old, new, replace_all)
        if loose is not None:
            return loose, ""
        return None, "old_string was not found in " + rel + ". " + nearest_hint(text, old)
    if count > 1 and not replace_all:
        return None, "old_string appears " + str(count) + " times in " + rel + ". Add more surrounding lines to make it unique, or set replace_all."
    if replace_all:
        return text.replace(old, new), ""
    return text.replace(old, new, 1), ""


async def apply_edits(run, path, edits):
    target = sandbox.resolve(run.wid, path)
    rel = sandbox.relative(run.wid, target)
    if not target.exists():
        return result("File not found: " + rel + ". Use write_file to create it.", ok=False)
    refused = upload_original(run, target, rel)
    if refused:
        return result(refused, ok=False)
    old = target.read_text(encoding="utf-8", errors="replace")
    text = old
    number = 1
    for edit in edits:
        changed, problem = replace_once(text, edit.get("old_string", ""), edit.get("new_string", ""), bool(edit.get("replace_all")), rel)
        if changed is None:
            if len(edits) > 1:
                problem = "Edit " + str(number) + ": " + problem + " No edits were saved."
            return result(problem, ok=False)
        text = changed
        number = number + 1
    target.write_text(text, encoding="utf-8")
    diff = make_diff(old, text, rel)
    added, removed = count_changes(diff)
    run.changed = True
    return result("Edited " + rel + " (+" + str(added) + " -" + str(removed) + ").", meta={"path": rel, "diff": diff, "added": added, "removed": removed})


async def edit_file(run, args):
    return await apply_edits(run, args.get("path"), [args])


async def multi_edit(run, args):
    edits = args.get("edits") or []
    if len(edits) == 0:
        return result("edits is empty.", ok=False)
    return await apply_edits(run, args.get("path"), edits)


async def list_dir(run, args):
    target = sandbox.resolve(run.wid, args.get("path"))
    if not target.exists():
        return result("Folder not found.", ok=False)
    depth = args.get("depth") or 3
    root = sandbox.host_root(run.wid).resolve()
    lines = []
    tree_lines(target, root, 0, depth, lines)
    if len(lines) == 0:
        return result("The folder is empty.")
    return result(short("\n".join(lines[:1500])))


def tree_lines(folder, root, level, depth, lines):
    if level >= depth or len(lines) > 1500:
        return
    try:
        entries = sorted(os.scandir(folder), key=sandbox.sort_key)
    except OSError:
        return
    for entry in entries:
        pad = "  " * level
        if entry.is_dir(follow_symlinks=False):
            if entry.name in sandbox.SKIP_DIRS:
                lines.append(pad + entry.name + "/ (skipped)")
            else:
                lines.append(pad + entry.name + "/")
                tree_lines(entry.path, root, level + 1, depth, lines)
        else:
            lines.append(pad + entry.name)


def walk_files(start):
    found = []
    if start.is_file():
        found.append(start)
        return found
    for folder, dirs, files in os.walk(start):
        kept = []
        for name in dirs:
            if name not in sandbox.SKIP_DIRS:
                kept.append(name)
        dirs[:] = kept
        for name in files:
            found.append(Path(folder) / name)
            if len(found) > 20000:
                return found
    return found


async def glob_files(run, args):
    start = sandbox.resolve(run.wid, args.get("path"))
    pattern = args.get("pattern") or "*"
    root = sandbox.host_root(run.wid).resolve()
    matches = []
    for path in walk_files(start):
        rel = str(path.relative_to(root))
        if fnmatch.fnmatch(rel, pattern) or fnmatch.fnmatch(path.name, pattern) or fnmatch.fnmatch(rel, pattern.replace("**/", "")):
            matches.append(rel)
    if len(matches) == 0:
        return result("No files match " + pattern)
    matches.sort()
    text = "\n".join(matches[:500])
    if len(matches) > 500:
        text = text + "\n[" + str(len(matches) - 500) + " more]"
    return result(text)


async def grep_files(run, args):
    start = sandbox.resolve(run.wid, args.get("path"))
    flags = 0
    if args.get("ignore_case"):
        flags = re.IGNORECASE
    try:
        pattern = re.compile(args.get("pattern", ""), flags)
    except re.error as problem:
        return result("Bad regular expression: " + str(problem), ok=False)
    include = args.get("include") or ""
    context = min(int(args.get("context") or 0), 5)
    root = sandbox.host_root(run.wid).resolve()
    out = []
    for path in walk_files(start):
        if include and not fnmatch.fnmatch(path.name, include):
            continue
        try:
            if path.stat().st_size > 2 * 1024 * 1024:
                continue
            raw = path.read_bytes()
        except OSError:
            continue
        if b"\x00" in raw[:2000]:
            continue
        lines = raw.decode("utf-8", "replace").split("\n")
        rel = str(path.relative_to(root))
        index = 0
        while index < len(lines):
            if pattern.search(lines[index]):
                low = max(0, index - context)
                high = min(len(lines), index + context + 1)
                spot = low
                while spot < high:
                    mark = ":"
                    if spot != index:
                        mark = "-"
                    out.append(rel + mark + str(spot + 1) + mark + " " + lines[spot][:400])
                    spot = spot + 1
                if context:
                    out.append("--")
            index = index + 1
            if len(out) > 400:
                break
        if len(out) > 400:
            out.append("[too many matches, narrow the search]")
            break
    if len(out) == 0:
        return result("No matches.")
    return result("\n".join(out))


async def bash(run, args, call_id):
    command = args.get("command") or ""
    if command.strip() == "":
        return result("command is empty.", ok=False)
    blocked = blocked_command(run, command)
    if blocked:
        return result("This command is blocked by the project settings (" + blocked + ").", ok=False)
    if UPLOAD_TOUCH.search(command):
        return result("This command would delete, move or overwrite a file in uploads/, which holds the user's original files. "
                      "Copy what you need (cp uploads/x outputs/x) and change the copy instead.", ok=False)
    if args.get("run_in_background"):
        job = await sandbox.start_background(run.wid, command, args.get("description") or "")
        await run.sleep(2)
        status = await sandbox.job_output(run.wid, job["id"], tail=3000)
        state = "running"
        if not status.get("alive"):
            state = "already stopped"
        run.changed = True
        text = "Started in the background as " + job["id"] + " (" + state + ").\nFirst output:\n" + (status.get("output") or "(nothing yet)")
        return result(text, meta={"job": job["id"]})
    timeout = int(args.get("timeout") or 180)
    timeout = max(5, min(timeout, 900))

    async def on_output(piece):
        run.emit("tool_output", {"id": call_id, "text": piece})

    output = await sandbox.run(run.wid, command, timeout=timeout, on_output=on_output)
    run.changed = True
    if not hasattr(run, "commands"):
        run.commands = []
    run.commands.append((command, output["code"]))
    text = output["output"].strip() or "(no output)"
    hint = command_hint(command, output)
    return result("exit code " + str(output["code"]) + "\n" + text + hint, ok=output["code"] == 0, meta={"code": output["code"]})


def command_hint(command, output):
    """Points the model to the built-in capability when it tries to do by hand what Forkwise already does."""
    text = output["output"]
    if output["code"] == 0:
        return ""
    if re.search(r"\bgit\s+push\b|\bgh\s+(repo|pr)\b", command):
        return "\n\nHint: there are no GitHub credentials in this shell. Use the github tool: action publish (create repo + commit + push) or push."
    if "playwright" in command or "playwright" in text:
        return "\n\nHint: do not install Playwright yourself. Use the screenshot and browser tools; they come with a working browser."
    if "tailwindcss" in text and "PostCSS plugin has moved" in text:
        return "\n\nHint: this is Tailwind CSS v4. Use the scaffold tool for a working setup, or install @tailwindcss/vite and add tailwindcss() to vite.config plugins with @import \"tailwindcss\"; in the CSS."
    if re.search(r"EADDRINUSE|address already in use", text):
        return "\n\nHint: the port is busy. Use the service tool to list and restart services instead of starting another copy."
    return ""


MISSING_MODULE = re.compile(r"No module named '([A-Za-z0-9_]+)|pip install ['\"]?([A-Za-z0-9_.\-\[\]]+)|requires \"([A-Za-z0-9_.\-]+)\" to be installed")


def missing_package_advice(log, folder):
    """A Python service that died for a missing package: say which one and how to install all of them in one go,
    instead of one crash and one restart per package."""
    found = MISSING_MODULE.findall(log or "")
    if not found:
        return ""
    names = []
    for groups in found:
        name = next((part for part in groups if part), "")
        if name and name not in names:
            names.append(name)
    venv = (folder / ".venv" / "bin" / "pip").exists() or (folder.parent / ".venv" / "bin" / "pip").exists()
    pip = ".venv/bin/pip" if venv else "pip"
    return ("A Python package is missing: " + ", ".join(names[:4]) + ". Add it to requirements.txt, then run check_project on the backend folder to find every other missing package at once, install them all with " + pip + " install -r requirements.txt (in the folder with the requirements file) and start the service once.")


async def service_tool(run, args):
    action = (args.get("action") or "").strip().lower()
    name = re.sub(r"[^a-zA-Z0-9_-]", "", (args.get("name") or "").strip())[:40]
    if action in ("start", "restart"):
        known = sandbox.read_services(run.wid).get(name, {})
        command = (args.get("command") or known.get("command") or "").strip()
        if not name or not command:
            return result("Give name and command.", ok=False)
        cwd = (args.get("cwd") or known.get("cwd") or ".").strip() or "."
        try:
            folder = sandbox.resolve(run.wid, cwd)
        except ValueError as problem:
            return result(str(problem), ok=False)
        port = int(args.get("port") or known.get("port") or 0)
        state = await sandbox.service_start(run.wid, name, command, port, args.get("path") or known.get("path") or "/", sandbox.relative(run.wid, folder) or ".")
        run.changed = True
        if port and state.get("healthy"):
            run.served = True
            url = preview_url(run.wid, port, args.get("path") or "/")
            return result("Service " + name + " is up on port " + str(port) + " (HTTP " + str(state.get("http")) + "). Preview link: " + url + "\nRecent log:\n" + short(state.get("log", ""), 1500))
        if state.get("healthy"):
            return result("Service " + name + " is running.\nRecent log:\n" + short(state.get("log", ""), 1500))
        reason = "stopped" if not state.get("alive") else "running but port " + str(port) + " does not answer yet"
        advice = missing_package_advice(state.get("log", ""), folder)
        return result("Service " + name + " is " + reason + ". " + (advice or "Read the log, fix the cause and start it again.") + "\nLog:\n" + short(state.get("log", ""), 4000), ok=False)
    if action == "stop":
        found = await sandbox.service_stop(run.wid, name)
        return result("Stopped " + name + "." if found else "No service named " + name + ".", ok=found)
    if action in ("status", "logs", "list"):
        items = await sandbox.service_list(run.wid)
        if not items:
            return result("No services yet. Start one with action start.")
        lines = []
        for item in items:
            if name and item["name"] != name:
                continue
            health = "up" if item["alive"] and (not item["port"] or item["http"] not in ("", "000")) else "running, port not answering" if item["alive"] else "stopped"
            lines.append("- " + item["name"] + ": " + health + (" on port " + str(item["port"]) + " (HTTP " + str(item["http"]) + ")" if item["port"] else "") + " | " + str(item["command"]) + " in " + str(item["cwd"]))
            if action == "logs" or not item["alive"]:
                lines.append(short(item["log"], 2500))
        return result("\n".join(lines))
    return result("Unknown action. Use start, stop, restart, status or logs.", ok=False)


async def scaffold_tool(run, args):
    from app.agent import scaffolds
    template = (args.get("template") or "").strip().lower()
    folder = (args.get("folder") or "").strip().strip("/")
    if template not in scaffolds.TEMPLATES:
        return result("Unknown template. Choose: " + ", ".join(k + " (" + v + ")" for k, v in scaffolds.TEMPLATES.items()), ok=False)
    if not folder:
        return result("Give the new folder name.", ok=False)
    try:
        target = sandbox.resolve(run.wid, folder)
    except ValueError as problem:
        return result(str(problem), ok=False)
    if target.exists() and any(target.iterdir()):
        return result("The folder " + folder + " is not empty. Pick a new folder name.", ok=False)
    title = (args.get("title") or folder.replace("-", " ").title()).strip()[:60]
    name = re.sub(r"[^a-z0-9-]", "-", folder.lower()).strip("-") or "app"
    lang = scaffolds.language(args.get("language")) if args.get("language") else scaffolds.detect_language(args.get("title") or "", getattr(run, "request", ""))
    files, installs, services = scaffolds.files_for(template, title, name, lang)
    for path, text in files.items():
        file_path = target / path
        file_path.parent.mkdir(parents=True, exist_ok=True)
        file_path.write_text(text, encoding="utf-8")
        if not hasattr(run, "wrote"):
            run.wrote = {}
        run.wrote[sandbox.relative(run.wid, file_path)] = text.count("\n") + 1
    run.changed = True
    rel = sandbox.relative(run.wid, target)
    report = ["Created " + rel + " from the " + template + " starter (" + str(len(files)) + " files)."]
    if scaffolds.LANGS[lang]["dir"] == "rtl":
        font = scaffolds.LANGS[lang]["font"]
        if template == "api":
            note = "Language: " + lang + ". Write API error messages users will see in that language."
        else:
            note = ("Language: " + lang + ", right-to-left. <html> already has lang=\"" + lang + "\" dir=\"rtl\" and the " + font + " font. "
                    "Write every visible text in that language. Use logical spacing and position only (ms- me- ps- pe- start- end- text-start text-end), "
                    "never ml- mr- pl- pr- left- right- text-left text-right. ")
            if template == "static":
                note = note + "In CSS use logical properties (margin-inline-start, padding-inline-end, inset-inline-start, text-align: start), and Intl.NumberFormat / Intl.DateTimeFormat for numbers and dates."
            else:
                note = note + "Show numbers, prices and dates through the helpers in src/lib/locale.js (formatNumber, formatPrice, formatDate)."
        report.append(note)
    ok = True
    for command, where in installs:
        run.emit("notice", {"text": "Installing packages in " + (rel + "/" + where if where != "." else rel) + "..."})
        output = await sandbox.run(run.wid, "cd " + shlex.quote(rel + ("/" + where if where != "." else "")) + " && " + command, timeout=600)
        if not hasattr(run, "commands"):
            run.commands = []
        run.commands.append((command, output["code"]))
        report.append("$ " + command + " (in " + where + ") -> exit " + str(output["code"]) + "\n" + short(output["output"].strip(), 1500))
        ok = ok and output["code"] == 0
    if ok and args.get("start", True) is not False:
        for item in services:
            cwd = rel + ("/" + item["cwd"] if item["cwd"] != "." else "")
            state = await sandbox.service_start(run.wid, item["name"], item["command"], item["port"], item.get("path", "/"), cwd)
            if state.get("healthy"):
                run.served = True
                report.append("Service " + item["name"] + " is up: " + preview_url(run.wid, item["port"], "/"))
            else:
                ok = False
                report.append("Service " + item["name"] + " did not come up:\n" + short(state.get("log", ""), 1500))
    files_list = "\n".join("  " + path for path in sorted(files))
    report.append("Files:\n" + files_list)
    report.append("Next: build the real product on top (pages, data model, API), keep the services running, and use preview to show it.")
    return result("\n\n".join(report), ok=ok)


async def job_output(run, args):
    status = await sandbox.job_output(run.wid, args.get("job_id", ""))
    if not status.get("found"):
        return result("No job with this id. Jobs: " + ", ".join(job_ids(run.wid)), ok=False)
    state = "running"
    if not status["alive"]:
        state = "stopped"
    return result("Job " + status["job"]["id"] + " is " + state + ".\n" + (status["output"] or "(no output)"))


def find_job(wid, ref):
    found = None
    for job in sandbox.read_jobs(wid):
        if job["id"] == ref:
            return job
        if ref and job.get("name") == ref:
            found = job  # a service's newest job
    return found


def tail_lines(text, count=25):
    lines = [line for line in (text or "").splitlines() if line.strip()]
    return "\n".join(lines[-count:])


async def monitor(run, args):
    """Waits on a background job or service until its output shows a line, it stops, or time runs out."""
    ref = str(args.get("job_id") or args.get("service") or "").strip()
    job = find_job(run.wid, ref)
    if job is None:
        return result("No job or service called " + (ref or "(empty)") + ". Jobs: " + (", ".join(job_ids(run.wid)) or "none"), ok=False)
    try:
        until = re.compile(args["until"], re.I) if args.get("until") else None
        fail = re.compile(args["fail"], re.I) if args.get("fail") else None
    except re.error as problem:
        return result("until or fail is not a valid regular expression: " + str(problem), ok=False)
    timeout = min(max(int(args.get("timeout") or 60), 1), 300)
    path = sandbox.host_root(run.wid) / job["log"]

    def read():
        return path.read_text(encoding="utf-8", errors="replace") if path.exists() else ""
    start = len(read()) if args.get("only_new") else 0
    began = time.time()
    checked = 0.0
    while True:
        text = read()
        if len(text) < start:
            start = 0
        fresh = text[start:]
        for line in fresh.splitlines():
            if fail is not None and fail.search(line):
                return result("Failure line after " + str(int(time.time() - began)) + "s: " + line.strip()[:400] + "\n\nRecent output:\n" + tail_lines(fresh), ok=False, meta={"matched": "fail"})
            if until is not None and until.search(line):
                return result("Matched after " + str(int(time.time() - began)) + "s: " + line.strip()[:400] + "\n\nRecent output:\n" + tail_lines(fresh), meta={"matched": "until"})
        now = time.time()
        if now - checked >= 3:
            checked = now
            if not await sandbox.job_alive(run.wid, job):
                said = " without printing a line that matches " + args["until"] if until is not None else ""
                return result("The job stopped after " + str(int(now - began)) + "s" + said + ".\n\nLast output:\n" + (tail_lines(fresh) or tail_lines(text) or "(none)"), ok=until is None, meta={"stopped": True})
        if now - began >= timeout:
            if until is None:
                return result("Still running after " + str(timeout) + "s.\n\nRecent output:\n" + (tail_lines(fresh) or "(no new output)"))
            return result("Waited " + str(timeout) + "s and no line matched " + args["until"] + ". The job is still running.\n\nRecent output:\n" + (tail_lines(fresh) or "(no new output)"), ok=False)
        if run.stop_flag.is_set():
            return result("Stopped by the user.", ok=False)
        await asyncio.sleep(0.5)


def job_ids(wid):
    ids = []
    for job in sandbox.read_jobs(wid):
        ids.append(job["id"] + " (" + job["command"][:40] + ")")
    return ids


async def kill_job(run, args):
    found = await sandbox.kill_job(run.wid, args.get("job_id", ""))
    if not found:
        return result("No such job.", ok=False)
    return result("Stopped.")


def preview_url(wid, port, path="/"):
    if not path.startswith("/"):
        path = "/" + path
    if config.PREVIEW_HOST:
        return config.PREVIEW_SCHEME + "://p-" + wid + "-" + str(port) + "." + config.PREVIEW_HOST + path
    return config.API_URL + "/p/" + wid + "/" + str(port) + path


async def preview(run, args):
    import httpx
    port = int(args.get("port") or 0)
    if port < 1 or port > 65535:
        return result("Give a valid port.", ok=False)
    path = args.get("path") or "/"
    info = {"port": port, "command": args.get("command") or "", "path": path}
    folder = sandbox.host_root(run.wid) / ".forkwise"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "preview.json").write_text(json.dumps(info), encoding="utf-8")
    db.update("chats", "id", run.chat["id"], {"preview_port": port})
    address = await sandbox.box_address(run.wid)
    status = 0
    problem = ""
    tries = 0
    while tries < 10:
        try:
            async with httpx.AsyncClient(timeout=5) as client:
                response = await client.get("http://" + address + ":" + str(port) + "/", headers={"Host": "localhost:" + str(port)})
            status = response.status_code
            break
        except Exception as error:
            problem = str(error)[:120]
        tries = tries + 1
        await run.sleep(1.5)
    url = preview_url(run.wid, port, path)
    run.preview_url = url
    run.emit("preview", {"url": url, "port": port})
    if status == 0:
        return result("Preview registered at " + url + " but nothing answers on port " + str(port) + " yet (" + problem + "). Check the server job output.", ok=False, meta={"url": url, "port": port})
    broken = []
    try:
        from app.routes import preview as preview_proxy
        broken = await preview_proxy.audit(run.wid, port, path)
    except Exception:
        broken = []
    if broken:
        return result("The app answers on port " + str(port) + " (HTTP " + str(status) + "), but loaded through the preview address " + url + " these things fail, so the user may see a blank or unstyled page:\n- " + "\n- ".join(broken) + "\nThe preview is served under a sub path. Fix the cause (for Vite set base: './' and prefer 'npm run build' plus a static server over the dev server; use relative URLs), then call preview again. Test on this preview address, not only on localhost.", ok=False, meta={"url": url, "port": port})
    return result("The user now sees the app in the Preview panel: " + url + " (HTTP " + str(status) + "). Loaded through that address: every file answers.", meta={"url": url, "port": port})


async def screenshot(run, args):
    url = args.get("url") or ""
    if url == "":
        return result("url is missing.", ok=False)
    folder = sandbox.host_root(run.wid) / ".forkwise" / "shots"
    folder.mkdir(parents=True, exist_ok=True)
    name = "shot_" + str(int(time.time() * 1000)) + ".png"
    rel = ".forkwise/shots/" + name
    width = int(args.get("width") or 1280)
    full = "0"
    if args.get("full_page"):
        full = "1"
    wait = int(args.get("wait_ms") or 800)
    script = "/opt/forkwise/shot.py"
    if not sandbox.is_docker():
        script = SHOT_SCRIPT_LOCAL
    command = "python3 " + script + " " + shell_quote(url) + " " + shell_quote(rel) + " " + str(width) + " " + full + " " + str(wait)
    output = await sandbox.run(run.wid, command, timeout=90, limit=6000)
    path = sandbox.host_root(run.wid) / rel
    if not path.exists():
        return result("The screenshot failed:\n" + output["output"][-3000:], ok=False)
    image = None
    if run.vision:
        image = image_data(path)
    note = output["output"].strip()
    if not run.vision:
        seen = await blind_eyes(run, path, url + " at " + str(width) + " px wide")
        note = note + ("\n\n" + seen if seen else "\n(Your model cannot see images and no vision model is available to describe them. Do not assume the page looks right: run check_project and verify the CSS framework really loads.)")
    return result(short(note, 9000) or "Screenshot taken.", meta={"image": rel, "url": url}, image=image)


BLIND_LIMIT = 25


async def blind_eyes(run, path, where=""):
    """A vision model's description of a screenshot for a model that cannot see, at most BLIND_LIMIT per run."""
    from app.agent import vision
    used = getattr(run, "blind_looks", 0)
    if used >= BLIND_LIMIT:
        return ""
    data = image_data(path)
    if not data:
        return ""
    run.blind_looks = used + 1
    return await vision.describe(run, data, where)


async def browser(run, args):
    action = args.get("action") or "screenshot"
    request = dict(args)
    rel = ""
    if action not in ["tabs", "close"]:
        folder = sandbox.host_root(run.wid) / ".forkwise" / "shots"
        folder.mkdir(parents=True, exist_ok=True)
        rel = ".forkwise/shots/browser_" + str(int(time.time() * 1000)) + ".png"
        request["out"] = rel
    script = "/opt/forkwise/browser.py"
    if not sandbox.is_docker():
        script = BROWSER_SCRIPT_LOCAL
    output = await sandbox.run(run.wid, "python3 " + script + " " + shell_quote(json.dumps(request)), timeout=150, limit=40000)
    lines = output["output"].strip().splitlines()
    try:
        answer = json.loads(lines[-1])
    except (ValueError, IndexError):
        return result("The browser failed:\n" + output["output"][-3000:], ok=False)
    text = short(answer.get("text") or "", 16000)
    meta = {"action": action, "url": args.get("url") or ""}
    image = None
    path = sandbox.host_root(run.wid) / rel if rel else None
    if path is not None and path.exists():
        meta["image"] = rel
        if run.vision:
            image = image_data(path)
        else:
            seen = await blind_eyes(run, path, args.get("url") or "") if action == "screenshot" else ""
            text = text + ("\n\n" + seen if seen else "\n(Your model cannot see images; use the clickable list and page text.)")
    return result(text or "Done.", ok=bool(answer.get("ok")), meta=meta, image=image)


async def computer(run, args):
    from app.routes import desktop
    if run.local and not args.get("device"):
        args["device"] = run.local_device
        args["exact"] = True
    answer = await desktop.call(run.user["id"], args)
    meta = {"action": args.get("action"), "device": answer.get("device", "")}
    image = None
    if answer.get("image"):
        folder = sandbox.host_root(run.wid) / ".forkwise" / "shots"
        folder.mkdir(parents=True, exist_ok=True)
        rel = ".forkwise/shots/pc_" + str(int(time.time() * 1000)) + ".png"
        (sandbox.host_root(run.wid) / rel).write_bytes(base64.b64decode(answer["image"]))
        meta["image"] = rel
        if run.vision:
            image = image_data(sandbox.host_root(run.wid) / rel)
    return result(short(answer.get("text") or "Done.", 20000), ok=bool(answer.get("ok")), meta=meta, image=image)


async def my_browser(run, args):
    from app.routes import browser as own_browser
    message = {key: value for key, value in args.items() if value is not None}
    answer = await own_browser.call(run.user["id"], message, timeout=60)
    meta = {"op": args.get("op")}
    image = None
    if answer.get("image"):
        folder = sandbox.host_root(run.wid) / ".forkwise" / "shots"
        folder.mkdir(parents=True, exist_ok=True)
        rel = ".forkwise/shots/mine_" + str(int(time.time() * 1000)) + ".png"
        (sandbox.host_root(run.wid) / rel).write_bytes(base64.b64decode(answer["image"]))
        meta["image"] = rel
        if run.vision:
            image = image_data(sandbox.host_root(run.wid) / rel)
    return result(short(answer.get("text") or "Done.", 20000), ok=bool(answer.get("ok")), meta=meta, image=image)


def shell_quote(text):
    import shlex
    return shlex.quote(text)


SEARCH_READ = 3


async def web_search(run, args):
    query = args.get("query")
    if isinstance(query, list):
        query = " ".join(str(item) for item in query)
    query = str(query or args.get("q") or args.get("question") or "").strip()
    if query == "" or query.lower() in ("none", "null"):
        return result("web_search needs query: the words to look for, for example query=\"latest Iran football news\". For a question that needs several sources read, use research.", ok=False)
    stop = search_budget(run, 1)
    if stop:
        return result(stop, ok=False)
    try:
        found = await web.search(query)
    except Exception as problem:
        return result(str(problem), ok=False)
    lines = []
    sources = []
    number = 1
    for item in found:
        lines.append(str(number) + ". " + item["title"] + "\n   " + item["url"] + "\n   " + item["snippet"])
        sources.append({"title": item["title"], "url": item["url"]})
        number = number + 1
    # Titles alone rarely answer anything: read the best few results now and keep what they say about the query.
    read = await read_top(query, found)
    if read:
        lines.append("\nRead from the top results (the parts about your query):")
        lines.extend(read)
        lines.append("For more depth, call research or web_fetch one of the links.")
    return result("\n".join(lines), meta={"sources": sources})


async def read_top(query, found):
    import asyncio
    picks = [item for item in found if not web.is_front_page(item["url"])][:SEARCH_READ]
    wanted = list(dict.fromkeys(web.terms(query)))

    async def one(item):
        try:
            page = await asyncio.wait_for(web.fetch(item["url"], 40000), timeout=15)
        except Exception:
            return ""
        text = web.passages(page.get("text") or "", wanted, 900)
        if not text.strip():
            return ""
        return "[" + (page.get("title") or item["title"])[:120] + "] " + item["url"] + "\n" + text
    pieces = await asyncio.gather(*(one(item) for item in picks))
    return [piece for piece in pieces if piece]


SEARCH_BUDGET = 12


def search_budget(run, cost):
    """One task may search the web about SEARCH_BUDGET times. A model that keeps rephrasing a search that finds
    nothing (one task searched 14 times for the same guide and wrote nothing) is told to go on with what it has."""
    if run is None:
        return ""
    used = getattr(run, "searches", 0) + cost
    run.searches = used
    if used <= SEARCH_BUDGET:
        return ""
    return ("Search limit for this task reached (" + str(SEARCH_BUDGET) + " searches). Do not search again. Use what you already found and "
            "your own knowledge to finish the work now, and tell the user briefly which parts come from your own knowledge.")


async def research(run, args):
    stop = search_budget(run, 2)
    if stop:
        return result(stop, ok=False)
    question = str(args.get("question") or "").strip()
    if not question:
        return result("question is empty.", ok=False)
    queries = args.get("queries") if isinstance(args.get("queries"), list) else []
    run.emit("tool_output", {"id": args.get("_call_id", ""), "text": "Searching " + str(max(1, len(queries))) + " ways...\n"})
    found = await web.research(question, queries, args.get("read") or 8, str(args.get("focus") or ""))
    if not found["sources"]:
        return result("Nothing readable was found for: " + question + ". Searched: " + "; ".join(found["searched"]) +
                      ". Try other words (English often finds more), or open a known site with web_fetch or screenshot.", ok=False)
    lines = ["Read " + str(len(found["sources"])) + " sources for: " + question, "Searches: " + " | ".join(found["searched"]), ""]
    for source in found["sources"]:
        lines.append("[" + str(source["n"]) + "] " + source["title"] + (" (" + source["date"] + ")" if source["date"] else "") + "\n" + source["url"] + "\n" + source["text"] + "\n")
    if found["failed"]:
        lines.append("Could not use: " + "; ".join(item["url"] + " (" + item["why"] + ")" for item in found["failed"]))
    lines.append("\nAnswer from these sources only, cite them as [n] with the link, give dates for numbers, and say where sources disagree. If something important is missing, research again with sharper queries.")
    return result("\n".join(lines), meta={"sources": [{"title": item["title"], "url": item["url"]} for item in found["sources"]]})


async def web_fetch(run, args):
    try:
        page = await web.fetch(args.get("url") or "", int(args.get("max_chars") or 20000))
    except Exception as problem:
        return result("Could not open the page: " + str(problem)[:300], ok=False)
    text = "URL: " + page["url"] + "\nHTTP " + str(page["status"]) + "\nTitle: " + page["title"] + "\n\n" + page["text"]
    return result(text, meta={"sources": [{"title": page["title"] or page["url"], "url": page["url"]}]})


async def todo_write(run, args):
    todos = []
    for item in args.get("todos") or []:
        status = item.get("status") or "pending"
        if status not in ["pending", "in_progress", "completed"]:
            status = "pending"
        todos.append({"content": str(item.get("content", ""))[:300], "status": status})
    db.update("chats", "id", run.chat["id"], {"todos": db.dump_json(todos)})
    run.todos = todos
    run.emit("todos", {"todos": todos})
    done = 0
    for item in todos:
        if item["status"] == "completed":
            done = done + 1
    return result("Task list saved (" + str(done) + "/" + str(len(todos)) + " done).", meta={"todos": todos})


async def venture_tool(run, args):
    if not venture.beta_access(run.user):
        return result("Venture is a private beta and is not switched on for this account.", ok=False)
    try:
        return await venture_action(run, args)
    except ValueError as problem:
        return result(str(problem), ok=False)


async def venture_action(run, args):
    """Agent side of Forkwise Venture. Agents can read, score, log and PROPOSE; only the owner can approve (see routes/ventures)."""
    user_id = run.user["id"]
    action = (args.get("action") or "").strip().lower()
    if action == "list":
        rows = db.all_rows("SELECT * FROM ventures WHERE user_id = ? ORDER BY updated_at DESC", (user_id,))
        if not rows:
            return result("No ventures yet. Create one with action new.")
        return result(json.dumps([{"id": row["id"], "name": row["name"], "stage": row["stage"], "status": row["status"]} for row in rows]))
    if action == "new":
        row = venture.create(user_id, args.get("name"), args.get("idea"), args.get("audience") or "", args.get("budget_cents") or 0, args.get("currency") or "USD")
        run.emit("venture", {"id": row["id"], "name": row["name"]})
        return result("Created venture " + row["id"] + " (" + row["name"] + "). Stage 1: Validate. Do research with evidence, then run score.", meta={"venture": row["id"]})
    row = venture.find(user_id, args.get("venture"))
    if row is None:
        return result("Venture not found. Use action list, or pass the venture id or the start of its name.", ok=False)
    if action == "show":
        data = venture.public(row)
        items = db.all_rows("SELECT * FROM venture_log WHERE venture_id = ? ORDER BY created_at DESC LIMIT 30", (row["id"],))
        data["recent"] = [venture.public_log(item) for item in items]
        data["stage_guide"] = venture.stage_info(row["stage"])
        return result(json.dumps(data, ensure_ascii=False))
    if action == "score":
        return result(json.dumps(venture.record_score(row, args.get("scores") or {}, args.get("evidence") or []), ensure_ascii=False))
    if action == "economics":
        out = venture.record_economics(row, price=args.get("price_cents"), unit_cost=args.get("unit_cost_cents"), fee_pct=args.get("fee_pct") or 0,
                                       acquisition=args.get("acquisition_cents") or 0, fixed_monthly=args.get("fixed_monthly_cents") or 0,
                                       budget=row["budget_cents"], units_per_month=args.get("units_per_month") or 0)
        return result(json.dumps(out, ensure_ascii=False))
    if action == "stage":
        updated = venture.set_stage(row, args.get("stage") or "", args.get("note") or "")
        return result("Stage is now " + updated["stage"] + ". Gate: " + venture.stage_info(updated["stage"])["gate"])
    if action == "set_plan":
        plan = venture.get_plan(row)
        for key in ("offer", "audience"):
            if args.get(key):
                plan[key] = str(args[key])[:600]
        if isinstance(args.get("next"), list):
            plan["next"] = [str(item)[:200] for item in args["next"]][:10]
        venture.save_plan(row, plan)
        return result("Plan saved.")
    if action == "check_copy":
        return result(json.dumps(venture.check_copy(args.get("text") or ""), ensure_ascii=False))
    if action == "propose":
        item_id = venture.propose(row, args.get("kind") or "", args.get("title") or "", args.get("detail") or "", args.get("amount_cents") or 0)
        run.emit("venture", {"id": row["id"], "request": item_id})
        return result("Sent to the owner as request " + item_id + ". It is NOT approved. Do not act on it until the owner approves; carry on with other work.", meta={"request": item_id})
    if action == "log":
        kind = args.get("kind") if args.get("kind") in ("note", "lesson", "work") else "note"
        venture.add_log(row["id"], user_id, kind, args.get("title") or "Note", args.get("detail") or "")
        return result("Logged.")
    if action == "metric":
        values = {key: args.get(key) for key in ("visitors", "leads", "orders", "revenue_cents", "refunds_cents") if args.get(key) is not None}
        venture.record_metric(row, values, args.get("note") or "")
        return result("Numbers recorded.")
    if action == "report":
        data = venture.report(row)
        return result(venture.report_text(data) + "\n\n" + json.dumps(data, ensure_ascii=False))
    return result("Unknown venture action. Use: list, new, show, score, economics, stage, set_plan, check_copy, propose, log, metric, report.", ok=False)


async def ship_tool(run, args):
    """Agent side of Forkwise Ship. DNS and live checks go out through public resolvers; Cloudflare changes only use the owner's own saved token."""
    action = (args.get("action") or "").strip().lower()
    user_id = run.user["id"]
    try:
        if action == "domain_add":
            return result(json.dumps(ship.start_verify(user_id, args.get("domain")), ensure_ascii=False))
        if action == "domain_verify":
            return result(json.dumps(await ship.check_verify(user_id, args.get("domain")), ensure_ascii=False))
        if action == "domain_list":
            rows = db.all_rows("SELECT * FROM domains WHERE user_id = ? ORDER BY created_at", (user_id,))
            return result(json.dumps([ship.public_domain(row) for row in rows], ensure_ascii=False))
        if action == "inspect":
            return result(json.dumps(await ship.inspect(args.get("domain")), ensure_ascii=False))
        if action == "plan":
            return result(json.dumps(ship.plan_records(args.get("domain"), args.get("provider"), args.get("hosts"), args.get("target")), ensure_ascii=False))
        if action == "check":
            records = args.get("records") or []
            if not isinstance(records, list) or not records:
                return result("Give records (name, type, value), for example from plan.", ok=False)
            return result(json.dumps(await ship.check_records(records), ensure_ascii=False))
        if action == "apply":
            records = args.get("records") or []
            if not isinstance(records, list) or not records:
                return result("Give records (name, type, value), for example from plan.", ok=False)
            out = await ship.apply_records(user_id, args.get("domain"), records, bool(args.get("confirm")), args.get("connection") or "")
            return result(json.dumps(out, ensure_ascii=False))
        if action == "live":
            return result(json.dumps(await ship.live_check(args.get("domain")), ensure_ascii=False))
        if action == "audit":
            folder = sandbox.resolve(run.wid, args.get("path") or ".")
            return result(json.dumps(await asyncio.to_thread(ship.audit, folder), ensure_ascii=False))
        if action in ("headers", "bundle"):
            if action == "headers":
                files = ship.header_files(args.get("target"))
                notes = ["Add these to the project, deploy, then run live to confirm. The Content-Security-Policy is report-only first so it cannot break the site; tighten it after reading the reports."]
            else:
                made = ship.bundle(args.get("kind"), args.get("name"), args.get("domain"), args.get("port") or 3000, args.get("start") or "", args.get("database") or "")
                files = {"deploy/" + path: text for path, text in made["files"].items()}
                notes = made["notes"]
            written = []
            for rel, text in files.items():
                target = sandbox.resolve(run.wid, rel)
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text(text, encoding="utf-8")
                if rel.endswith(".sh"):
                    target.chmod(0o755)
                written.append(rel)
            return result("Wrote " + ", ".join(written) + ".\n" + "\n".join(notes), meta={"files": written})
    except ValueError as problem:
        return result(str(problem), ok=False)
    except httpx.HTTPError as problem:
        return result("The network call failed: " + type(problem).__name__ + " " + str(problem)[:200], ok=False)
    return result("Unknown ship action. Use: domain_add, domain_verify, domain_list, inspect, plan, check, apply, live, audit, headers, bundle.", ok=False)


async def memory(run, args):
    action = args.get("action") or "list"
    user_id = run.user["id"]
    if action == "save":
        content = (args.get("content") or "").strip()
        if content == "":
            return result("content is empty.", ok=False)
        project_id = None
        if args.get("scope") == "project" and run.chat.get("project_id"):
            project_id = run.chat["project_id"]
        memory_id = db.new_id("m_")
        db.insert("memories", {"id": memory_id, "user_id": user_id, "project_id": project_id, "content": content[:1000], "created_at": db.now()})
        run.emit("memory", {"action": "save", "id": memory_id, "content": content})
        return result("Saved to long term memory as " + memory_id + ".", meta={"memory": content})
    if action == "delete":
        memory_id = args.get("id") or ""
        row = db.one_row("SELECT * FROM memories WHERE id = ? AND user_id = ?", (memory_id, user_id))
        if row is None:
            return result("No memory with this id.", ok=False)
        db.execute("DELETE FROM memories WHERE id = ?", (memory_id,))
        return result("Forgot: " + row["content"], meta={"forgot": row["content"]})
    rows = db.all_rows("SELECT * FROM memories WHERE user_id = ? ORDER BY created_at", (user_id,))
    lines = []
    for row in rows:
        lines.append(row["id"] + ": " + row["content"])
    return result("\n".join(lines) or "No memories yet.")


# An option that is really an instruction to type ("Write your brand name", "نام را بنویسید") is a placeholder, not
# an answer: clicking it sent the instruction itself back as the answer.
TYPE_HINT = re.compile(r"^(type|write|enter|tell me|your answer|other)\b|(بنویسید|بنویس|وارد کنید|وارد کن|تایپ کنید|سایر|غیره)\s*[.:…]*$", re.I)


def question_options(args):
    raw = args.get("options") or []
    if isinstance(raw, str):
        raw = [raw]
    options = []
    for item in raw if isinstance(raw, list) else []:
        for part in re.split(r"\s+\|\s+|\n", str(item)):
            part = part.strip(" -•*\t")
            if part and part not in options:
                options.append(part[:200])
    placeholder = str(args.get("placeholder") or "").strip()
    kept = []
    for option in options:
        if TYPE_HINT.search(option):
            placeholder = placeholder or option
        else:
            kept.append(option)
    return kept[:8], placeholder[:120]


async def ask_user(run, args, call_id):
    question = args.get("question") or ""
    options, placeholder = question_options(args)
    answer = await run.wait_for_user(call_id, "question", {"question": question, "options": options, "placeholder": placeholder})
    if answer is None:
        return result("The user did not answer. Choose the most reasonable option yourself and say which.", ok=False)
    return result("The user answered: " + str(answer), meta={"answer": str(answer)})


async def show_file(run, args):
    target = sandbox.resolve(run.wid, args.get("path"))
    rel = sandbox.relative(run.wid, target)
    if not target.exists() or target.is_dir():
        return result("File not found: " + rel, ok=False)
    meta = {"file": rel, "size": target.stat().st_size, "kind": guess_kind(rel), "caption": args.get("caption") or ""}
    run.emit("file", meta)
    return result("The user now sees " + rel + " with a download button.", meta=meta)


async def draw_action(run, args, action, folder, rel):
    """Forkwise Draw: frame-by-frame Python (pycairo) motion graphics, no browser. Actions draw_new, draw_check, draw_still, draw_render."""
    from app.agent import video
    stamp = str(int(time.time() * 1000))
    if action == "draw_new":
        template = "story" if str(args.get("template") or "").strip().lower() == "story" else "promo"
        ok, log = await video.run_draw(run, folder, ["init", ".", "--template", template], 120)
        return result(short(log, 4000) + "\nEdit " + rel + "/draw.py (read the kit helpers at the top of /opt/forkwise/motion/fwdraw.py if you need one), then run draw_check, draw_still and draw_render.", ok=ok)
    if not (folder / "draw.py").exists():
        return result("There is no " + rel + "/draw.py. Run video with action draw_new first.", ok=False)
    if action == "draw_voice":
        ok, log = await video.run_draw(run, folder, ["voice", "."], 1800)
        return result(short(log, 6000) + "\nEvery word now has an exact time. Use k.when(\"phrase\") in the scenes to place camera moves and actions on the words, then draw_check.", ok=ok)
    if action == "draw_check":
        ok, log = await video.run_draw(run, folder, ["check", "."], 600)
        return result(short(log, 8000), ok=ok)
    if action == "draw_still":
        target = "build/review/draw-" + stamp + ".png"
        times = [t for t in str(args.get("times") or "").replace(" ", "").split(",") if t][:6] or ["0.5", "2", "4"]
        argv = ["still", "."]
        for item in times:
            argv += ["--at", item]
        argv += ["--sheet", "-o", target] if len(times) > 1 else ["-o", target]
        (folder / "build/review").mkdir(parents=True, exist_ok=True)
        ok, log = await video.run_draw(run, folder, argv, 600)
        image_path = folder / target
        if not image_path.exists():
            return result("The still failed:\n" + short(log, 6000), ok=False)
        note = "" if run.vision else "\n(Your model cannot see images; rely on the errors above.)"
        return result(short(log, 4000) + note, meta={"image": rel + "/" + target}, image=image_data(image_path) if run.vision else None)
    if action == "draw_render":
        output = (args.get("output") or "out/video.mp4").strip().lstrip("/")
        if not output.endswith(".mp4"):
            output = output + ".mp4"
        draft = bool(args.get("draft"))
        if draft and output == "out/video.mp4":
            output = "out/draft.mp4"
        argv = ["render", ".", "-o", output]
        if draft:
            argv.append("--draft")
        audio = (args.get("file") or "").strip().lstrip("/")
        if audio:
            if not (folder / audio).exists():
                return result("The audio file " + rel + "/" + audio + " does not exist.", ok=False)
            argv += ["--audio", audio]
        run.emit("notice", {"text": "Rendering the " + ("draft" if draft else "final") + " video frame by frame. Long videos can take several minutes."})
        ok, log = await video.run_draw(run, folder, argv, 5400)
        video_path = folder / output
        if not video_path.exists():
            return result("The render failed. " + failure_lines(log) + "\n\nLog (shortened):\n" + short(log, 8000), ok=False)
        meta = {"file": rel + "/" + output, "size": video_path.stat().st_size, "kind": "video", "caption": "Draft preview" if draft else ""}
        run.emit("file", meta)
        return result(short(log, 4000) + "\n\nLook at stills of the busiest moments (draw_still) if you have not, then tell the user where the file is.", ok=ok, meta=meta)
    return result("Unknown draw action " + action + ". Use draw_new, draw_check, draw_still or draw_render.", ok=False)


def failure_lines(log):
    """The lines that say why a command failed, pulled to the top so a long log of warnings cannot hide them."""
    lines = [line.rstrip() for line in str(log or "").splitlines() if line.strip()]
    picked = [line for line in lines if line.startswith(("RENDER FAILED", "ERROR:", "Error:", "Traceback")) or "Error:" in line[:80]]
    tail = [line for line in lines[-6:] if line not in picked]
    found = picked[-6:] + tail
    return ("Why:\n" + "\n".join(found)) if found else "No reason was printed."


async def video_tool(run, args):
    from argparse import Namespace
    from app.agent import video
    action = (args.get("action") or "").strip().lower()
    project = (args.get("project") or "video").strip() or "video"
    try:
        folder = sandbox.resolve(run.wid, project)
    except ValueError as problem:
        return result(str(problem), ok=False)
    rel = sandbox.relative(run.wid, folder)
    if action == "new":
        language = (args.get("language") or "en").strip()
        size = (args.get("size") or "16:9").strip()
        mode = "pages" if str(args.get("mode") or "").strip().lower() == "pages" else "film"
        video.engine().command_init(Namespace(project=str(folder), size=size, language=language, mode=mode))
        if mode == "film":
            return result("Created a film project in " + rel + ": project.json (the script: scenes, lines with *keywords*, and for directed scenes set, cast, title, counter, list, music), "
                          "film.js (scenes you write with the engine; \"opening\" is an example to replace), cast/hero.js (a character design) and worlds/. "
                          "Write the whole script first, then decide per scene: written in film.js for full control, or directed from project.json. Then run video voice, then board to look.")
        return result("Created " + rel + "/project.json, " + rel + "/scenes/01-opening.html (a starting example: replace it) and " + rel + "/assets/. "
                      "Now write the script into project.json (scenes with lines and who speaks), write one HTML file per scene, then run video voice.")
    if action.startswith("draw_"):
        return await draw_action(run, args, action, folder, rel)
    if not (folder / "project.json").exists():
        return result("There is no " + rel + "/project.json. Run video with action new first.", ok=False)
    stamp = str(int(time.time() * 1000))
    if action in ("lint", "check"):
        ok, log = await video.run_engine(run, folder, ["lint", "."], 300)
        if ok and (folder / "build" / "timing.json").exists():
            # with the voices recorded, also open every scene: frozen stretches and text that overlaps or is cut off
            seen, more = await video.run_engine(run, folder, ["inspect", "."], 600)
            ok = ok and seen
            log += "\n\n" + more
        return result(short(log, 12000) + ("" if ok else
                      "\n\nOnly BLOCK problems stop a render. Fix the errors that matter most, then render: a draft shows more than another round of checks."), ok=ok)
    if action == "voice":
        ok, log = await video.run_engine(run, folder, ["voice", "."], 900)
        return result(short(log, 12000), ok=ok)
    if action in ("storyboard", "board"):
        target = "build/review/storyboard-" + stamp + ".png"
        ok, log = await video.run_engine(run, folder, ["board", ".", "-o", target], 1200)
        image_path = folder / target
        if not image_path.exists():
            return result("The storyboard failed:\n" + short(log, 6000), ok=False)
        meta = {"file": rel + "/" + target, "size": image_path.stat().st_size, "kind": "image", "caption": "Storyboard: " + video.summary_of(folder)}
        run.emit("file", meta)
        return result(short(log, 6000) + "\n\nThe user can see this storyboard. Check it yourself, then ask the user to approve it or say what to change before the final render.", meta=meta, image=image_data(image_path) if run.vision else None)
    if action in ("preview", "still"):
        number = int(args.get("scene") or 1)
        target = "build/review/scene" + str(number) + "-" + stamp + ".png"
        argv = ["still", ".", "--scene", str(number), "-o", target]
        if (args.get("times") or "").strip():
            argv = argv[:4] + ["--at", str(args.get("times")).replace(" ", "")] + argv[4:]
        ok, log = await video.run_engine(run, folder, argv, 900)
        image_path = folder / target
        if not image_path.exists():
            return result("The preview failed:\n" + short(log, 6000), ok=False)
        note = "" if run.vision else "\n(Your model cannot see images; rely on the errors above.)"
        return result(short(log, 6000) + note, meta={"image": rel + "/" + target}, image=image_data(image_path) if run.vision else None)
    if action == "render":
        output = (args.get("output") or "out/video.mp4").strip().lstrip("/")
        if not output.endswith(".mp4"):
            output = output + ".mp4"
        draft = bool(args.get("draft"))
        if draft and output == "out/video.mp4":
            output = "out/draft.mp4"
        argv = ["render", ".", "-o", output]
        if draft:
            argv.append("--draft")
        if (args.get("scenes") or "").strip():
            argv += ["--scenes", str(args.get("scenes")).replace(" ", "")]
        run.emit("notice", {"text": "Rendering the " + ("draft" if draft else "final") + " video. Long videos can take several minutes."})
        ok, log = await video.run_engine(run, folder, argv, 5400)
        video_path = folder / output
        if not video_path.exists():
            if "Refusing to render" in (log or ""):
                return result("The render did not start: something it needs is missing (BLOCK lines below).\n\n" + short(log, 10000)
                              + "\n\nFix the scenes and project.json, then render again. Nothing was rendered, "
                                "so nothing is lost.", ok=False)
            return result("The render failed. " + failure_lines(log) + "\n\nLog (shortened):\n" + short(log, 8000), ok=False)
        meta = {"file": rel + "/" + output, "size": video_path.stat().st_size, "kind": "video", "caption": "Draft preview" if draft else ""}
        sheet = folder / (str(Path(output).with_suffix("")) + "-sheet.png")
        if sheet.exists():
            meta["image"] = rel + "/" + sheet.relative_to(folder).as_posix()
        run.emit("file", meta)
        source = folder / (str(Path(output).with_suffix("")) + "-source.zip")
        if source.exists() and not draft:
            run.emit("file", {"file": rel + "/" + source.relative_to(folder).as_posix(), "size": source.stat().st_size, "kind": "file", "caption": "Full source of the video (project, scenes and assets)"})
        advice = "\n\nThe contact sheet shows 12 frames in order. Check: text readable and inside the frame, characters and objects where they should be, no empty or broken frames, motion matches the voice, subtitles correct, sound not SILENT. Fix scenes and render again if anything is off."
        return result(short(log, 10000) + advice, ok=ok, meta=meta, image=image_data(sheet) if run.vision and sheet.exists() else None)
    if action in ("transcribe", "cuts", "beats"):
        media = (args.get("file") or "").strip().lstrip("/")
        if not media or not (folder / media).exists():
            return result("Give file: the path of the video or audio inside " + rel + " (copy the user's file into " + rel + "/assets/ first).", ok=False)
        if action == "transcribe":
            argv = ["transcribe", ".", media]
            if (args.get("language") or "").strip():
                argv += ["--language", args.get("language").strip()]
            run.emit("notice", {"text": "Transcribing " + media + " (about a third of its length)."})
            ok, log = await video.run_engine(run, folder, argv, 3600)
        elif action == "beats":
            ok, log = await video.run_engine(run, folder, ["beats", ".", media], 600)
        else:
            argv = ["cuts", ".", media, "--fillers", "--gap", str(args.get("gap") or "0.45")]
            ok, log = await video.run_engine(run, folder, argv, 600)
        return result(short(log, 30000), ok=ok)
    return result("Unknown action " + action + ". Use new, voice, storyboard, preview, render, transcribe, cuts or beats.", ok=False)


async def image_cloudflare(prompt_text, width, height):
    account, token = config.cloudflare_credentials()
    if account == "":
        return None, "Cloudflare Workers AI is not set up"
    url = "https://api.cloudflare.com/client/v4/accounts/" + account + "/ai/run/@cf/black-forest-labs/flux-1-schnell"
    async with httpx.AsyncClient(timeout=180) as client:
        reply = await client.post(url, headers={"Authorization": "Bearer " + token}, json={"prompt": prompt_text[:2000], "steps": 6})
    if reply.status_code >= 300:
        return None, "Cloudflare answered " + str(reply.status_code) + ": " + reply.text[:160]
    return base64.b64decode(reply.json()["result"]["image"]), ""


async def image_openai(prompt_text, width, height):
    key = config.text("OPENAI_IMAGE_KEY") or config.text("OPENAI_API_KEY")
    if not key:
        return None, "no OpenAI key"
    size = "1024x1536" if height > width * 1.2 else "1536x1024" if width > height * 1.2 else "1024x1024"
    async with httpx.AsyncClient(timeout=240) as client:
        reply = await client.post("https://api.openai.com/v1/images/generations", headers={"Authorization": "Bearer " + key},
                                  json={"model": config.text("OPENAI_IMAGE_MODEL", "gpt-image-1"), "prompt": prompt_text[:3000], "size": size, "n": 1})
    if reply.status_code >= 300:
        return None, "OpenAI answered " + str(reply.status_code) + ": " + reply.text[:160]
    item = reply.json()["data"][0]
    if item.get("b64_json"):
        return base64.b64decode(item["b64_json"]), ""
    async with httpx.AsyncClient(timeout=120) as client:
        return (await client.get(item["url"])).content, ""


async def image_pollinations(prompt_text, width, height):
    from urllib.parse import quote
    url = "https://image.pollinations.ai/prompt/" + quote(prompt_text[:1500]) + "?width=" + str(width) + "&height=" + str(height) + "&nologo=true&model=flux&seed=" + str(int(time.time()) % 100000)
    async with httpx.AsyncClient(timeout=180, follow_redirects=True) as client:
        reply = await client.get(url)
    if reply.status_code >= 300 or not reply.headers.get("content-type", "").startswith("image/"):
        return None, "Pollinations answered " + str(reply.status_code)
    return reply.content, ""


async def image_huggingface(prompt_text, width, height):
    token = config.text("HF_TOKEN") or config.text("HUGGINGFACE_TOKEN")
    if not token:
        return None, "no Hugging Face token"
    model = config.text("HF_IMAGE_MODEL", "black-forest-labs/FLUX.1-schnell")
    url = "https://router.huggingface.co/hf-inference/models/" + model
    async with httpx.AsyncClient(timeout=180) as client:
        reply = await client.post(url, headers={"Authorization": "Bearer " + token, "Accept": "image/jpeg"},
                                  json={"inputs": prompt_text[:1500], "parameters": {"width": width, "height": height}})
    if reply.status_code >= 300 or not reply.headers.get("content-type", "").startswith("image/"):
        return None, "Hugging Face answered " + str(reply.status_code) + ": " + reply.text[:120]
    return reply.content, ""


IMAGE_PROVIDERS = {"cloudflare": image_cloudflare, "openai": image_openai, "pollinations": image_pollinations, "huggingface": image_huggingface}
# A provider that said no is not asked again until it can say yes: a used-up daily allowance until the next UTC
# day, a missing key for an hour, a busy service for five minutes. One task asked three used-up services for five
# pictures, one after another, before it gave up on pictures.
IMAGE_COOL = {}


def image_cooldown(why):
    lowered = (why or "").lower()
    now = time.time()
    if any(word in lowered for word in ("daily", "allocation", "quota", "402", "credit", "exhausted", "limit")):
        return (int(now // 86400) + 1) * 86400 + 60
    if any(word in lowered for word in ("no openai key", "not set up", "no hugging face token", "401", "403")):
        return now + 3600
    return now + 300


def images_ready():
    """The image providers that may be asked now."""
    order = [name.strip() for name in config.text("IMAGE_PROVIDERS", "cloudflare,openai,huggingface,pollinations").split(",") if name.strip() in IMAGE_PROVIDERS]
    return [name for name in order if IMAGE_COOL.get(name, 0) <= time.time()]


IMAGES_DOWN = ("Pictures cannot be made right now, so do not call generate_image again in this task. Make the visuals with "
               "code instead: inline SVG illustrations and diagrams, CSS gradients and shapes, icons, and charts. Tell the user "
               "in one line that the image service is busy and the visuals were drawn instead.")


async def generate_image(run, args):
    prompt_text = (args.get("prompt") or "").strip()
    if prompt_text == "":
        return result("Describe the image in the prompt.", ok=False)
    ratio = str(args.get("size") or "").strip()
    width, height = {"portrait": (768, 1344), "9:16": (768, 1344), "landscape": (1344, 768), "16:9": (1344, 768), "square": (1024, 1024), "1:1": (1024, 1024)}.get(ratio, (1024, 1024))
    order = images_ready()
    if not order:
        return result(IMAGES_DOWN, ok=False, meta={"images_down": True})
    data = None
    failures = []
    for name in order:
        try:
            data, why = await IMAGE_PROVIDERS[name](prompt_text, width, height)
        except Exception as problem:
            data, why = None, str(problem)[:160] or type(problem).__name__
        if data and len(data) > 1000:
            break
        data = None
        IMAGE_COOL[name] = image_cooldown(why)
        failures.append(name + ": " + why[:120])
    if data is None:
        return result("No image service could make this image (" + "; ".join(failures) + "). " + IMAGES_DOWN, ok=False, meta={"images_down": True})
    path = (args.get("path") or "").strip()
    if path == "":
        slug = re.sub(r"[^a-z0-9]+", "-", prompt_text.lower())[:40].strip("-") or "image"
        path = "images/" + slug + "-" + str(int(time.time()) % 100000) + ".jpg"
    target = sandbox.resolve(run.wid, path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(data)
    run.changed = True
    rel = sandbox.relative(run.wid, target)
    meta = {"file": rel, "size": len(data), "kind": "image", "caption": prompt_text[:120]}
    run.emit("file", meta)
    return result("Saved the image as " + rel + " and showed it to the user. Use this path in pages and documents.", meta=meta)


def tool_folder(user_id):
    folder = config.TOOLS_DIR / user_id
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def tool_path_in_box(user_id, name):
    if sandbox.is_docker():
        return "/opt/fwtools/" + user_id + "/" + name + ".py"
    return str(tool_folder(user_id) / (name + ".py"))


async def run_custom(run, name, args):
    row = db.one_row("SELECT * FROM custom_tools WHERE user_id = ? AND name = ? AND enabled = 1", (run.user["id"], name))
    if row is None:
        return result("This tool does not exist any more.", ok=False)
    path = tool_folder(run.user["id"]) / (name + ".py")
    path.write_text(row["code"], encoding="utf-8")
    temp = sandbox.host_root(run.wid) / ".forkwise" / "tmp"
    temp.mkdir(parents=True, exist_ok=True)
    args_name = "args_" + str(int(time.time() * 1000)) + ".json"
    (temp / args_name).write_text(json.dumps(args, ensure_ascii=False), encoding="utf-8")
    command = "python3 " + shell_quote(tool_path_in_box(run.user["id"], name)) + " < .forkwise/tmp/" + args_name
    output = await sandbox.run(run.wid, command, timeout=300)
    try:
        (temp / args_name).unlink()
    except OSError:
        pass
    db.execute("UPDATE custom_tools SET uses = uses + 1 WHERE id = ?", (row["id"],))
    text = output["output"].strip() or "(no output)"
    return result(short(text), ok=output["code"] == 0)


async def create_tool(run, args):
    name = re.sub(r"[^a-z0-9_]", "_", (args.get("name") or "").strip().lower())[:40].strip("_")
    if name == "":
        return result("Give the tool a name.", ok=False)
    code = args.get("code") or ""
    parameters = args.get("parameters") or {"type": "object", "properties": {}}
    if isinstance(parameters, str):
        try:
            parameters = json.loads(parameters)
        except ValueError:
            return result("parameters must be a JSON schema object.", ok=False)
    parameters = clean_parameters(parameters)
    if "json.load" not in code and "stdin" not in code:
        return result("The code must read its arguments from stdin with json.load(sys.stdin).", ok=False)
    user_id = run.user["id"]
    existing = db.one_row("SELECT id FROM custom_tools WHERE user_id = ? AND name = ?", (user_id, name))
    values = {"description": (args.get("description") or "")[:1000], "parameters": db.dump_json(parameters), "code": code, "enabled": 1, "updated_at": db.now()}
    if existing:
        db.update("custom_tools", "id", existing["id"], values)
    else:
        values["id"] = db.new_id("t_")
        values["user_id"] = user_id
        values["name"] = name
        values["created_at"] = db.now()
        db.insert("custom_tools", values)
    (tool_folder(user_id) / (name + ".py")).write_text(code, encoding="utf-8")
    run.tools_changed = True
    text = "Saved the tool my_" + name + ". It is available now and in every later chat."
    if args.get("test_input") is not None:
        sample = args.get("test_input") or {}
        if isinstance(sample, str):
            try:
                sample = json.loads(sample)
            except ValueError:
                sample = {}
        if not isinstance(sample, dict):
            sample = {}
        test = await run_custom(run, name, sample)
        text = text + "\n\nTest run:\n" + test["text"]
        if not test["ok"]:
            text = text + "\n\nThe test failed. Fix the code and call create_tool again with the same name."
    run.emit("capability", {"kind": "tool", "name": "my_" + name})
    return result(text, meta={"tool": "my_" + name})


async def save_skill(run, args):
    name = re.sub(r"[^a-z0-9-]", "-", (args.get("name") or "").strip().lower())[:50].strip("-")
    if name == "":
        return result("Give the skill a name.", ok=False)
    user_id = run.user["id"]
    values = {"description": (args.get("description") or "")[:500], "body": args.get("instructions") or "", "enabled": 1, "updated_at": db.now()}
    existing = db.one_row("SELECT id FROM skills WHERE user_id = ? AND name = ?", (user_id, name))
    if existing:
        db.update("skills", "id", existing["id"], values)
    else:
        values["id"] = db.new_id("s_")
        values["user_id"] = user_id
        values["name"] = name
        values["created_at"] = db.now()
        db.insert("skills", values)
    run.emit("capability", {"kind": "skill", "name": name})
    return result("Saved the skill " + name + ".", meta={"skill": name})


DOCUMENT_KITS = ("deckkit.py", "slidekit.py", "pagekit.py")


def install_deckkit(run):
    """Copies the deck and document helpers into the project, so they work even in a sandbox built before they existed."""
    for name in DOCUMENT_KITS:
        source = config.ROOT / "sandbox" / name
        try:
            target = sandbox.host_root(run.wid) / ".forkwise" / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(source.read_text(encoding="utf-8"), encoding="utf-8")
        except OSError:
            pass


async def check_project(run, args):
    from app.agent import weblint
    folder = (args.get("path") or "").strip()
    try:
        root = sandbox.resolve(run.wid, folder) if folder else sandbox.host_root(run.wid)
    except ValueError as problem:
        return result(str(problem), ok=False)
    if not root.is_dir():
        return result("Folder not found: " + (folder or "."), ok=False)
    goal = args.get("goal") or getattr(run, "request", "")
    problems = weblint.project_problems(root, goal)
    rel = sandbox.relative(run.wid, root) or "the workspace"
    if not problems:
        return result("No known problems in " + rel + ". This is a static check: still start the app and open it in the preview.", meta={"problems": 0})
    return result(str(len(problems)) + " problem(s) in " + rel + ":\n- " + "\n- ".join(problems), meta={"problems": len(problems)})


async def forkwise_app(run, args):
    from app.agent import appmap
    text, links = appmap.answer(run.user["id"], args.get("what") or "all")
    return result(text, meta={"connect": links})


async def use_skill(run, args):
    name = (args.get("name") or "").strip()
    row = db.one_row("SELECT * FROM skills WHERE user_id = ? AND name = ?", (run.user["id"], name))
    if row is None:
        path = sandbox.host_root(run.wid) / ".forkwise" / "skills" / (name + ".md")
        if path.exists():
            return result(path.read_text(encoding="utf-8", errors="replace"))
        found = library.find(name)
        if found:
            run.emit("capability", {"kind": "skill_used", "name": name})
            if name in ("presentations", "documents"):
                install_deckkit(run)
            return result(found["body"], meta={"skill": name})
        return result("No skill named " + name + ".", ok=False)
    return result(row["body"])


async def exit_plan_mode(run, args):
    plan = args.get("plan") or ""
    run.emit("plan", {"plan": plan})
    return result("The plan was shown to the user. Stop here and wait for their approval.", meta={"plan": plan}, end_turn=True)


TYPE_ALIASES = {"str": "string", "text": "string", "int": "integer", "float": "number", "double": "number", "bool": "boolean", "list": "array", "dict": "object", "map": "object", "any": "string"}
SCHEMA_TYPES = ["string", "number", "integer", "boolean", "array", "object", "null"]


def clean_type(value):
    if isinstance(value, list):
        found = []
        for item in value:
            name = TYPE_ALIASES.get(str(item).lower(), str(item).lower())
            if name in SCHEMA_TYPES:
                found.append(name)
        if len(found) == 0:
            return "string"
        return found[0]
    name = TYPE_ALIASES.get(str(value).lower(), str(value).lower())
    if name in SCHEMA_TYPES:
        return name
    return "string"


def clean_property(value):
    if isinstance(value, str):
        return {"type": clean_type(value)}
    if not isinstance(value, dict):
        return {"type": "string"}
    result = {"type": clean_type(value.get("type", "string"))}
    if isinstance(value.get("description"), str):
        result["description"] = value["description"][:500]
    if isinstance(value.get("enum"), list) and len(value["enum"]) > 0:
        result["enum"] = value["enum"][:50]
    if isinstance(value.get("default"), (str, int, float, bool)):
        result["default"] = value["default"]
    if result["type"] == "array":
        result["items"] = clean_property(value.get("items", {"type": "string"}))
    if result["type"] == "object":
        result["properties"] = clean_properties(value.get("properties"))
    return result


def clean_properties(value):
    result = {}
    if isinstance(value, dict):
        for key in value:
            result[str(key)[:64]] = clean_property(value[key])
    return result


def clean_parameters(parameters):
    if isinstance(parameters, str):
        try:
            parameters = json.loads(parameters)
        except ValueError:
            parameters = {}
    if not isinstance(parameters, dict):
        parameters = {}
    properties = clean_properties(parameters.get("properties"))
    cleaned = {"type": "object", "properties": properties}
    required = []
    if isinstance(parameters.get("required"), list):
        for name in parameters["required"]:
            if isinstance(name, str) and name in properties:
                required.append(name)
    if len(required) > 0:
        cleaned["required"] = required
    return cleaned


def custom_specs(user_id):
    rows = db.all_rows("SELECT * FROM custom_tools WHERE user_id = ? AND enabled = 1 ORDER BY name", (user_id,))
    found = []
    for row in rows:
        found.append({"type": "function", "function": {
            "name": "my_" + row["name"],
            "description": row["description"] + " (a tool you created)",
            "parameters": clean_parameters(db.load_json(row["parameters"], {"type": "object", "properties": {}})),
        }})
    return found


async def mcp_specs(user_id):
    rows = db.all_rows("SELECT * FROM mcp_servers WHERE user_id = ? AND enabled = 1", (user_id,))
    servers = []
    for row in rows:
        row["headers"] = db.load_json(row["headers"], {})
        servers.append(row)
    if len(servers) == 0:
        return [], {}
    found, routes = await mcp.tools_for(servers)
    for spec in found:
        spec["function"]["parameters"] = clean_parameters(spec["function"].get("parameters"))
    return found, routes


def needs_approval(name, args):
    if name in specs.READ_ONLY:
        return False
    if name == "venture":
        return False
    if name == "ship":
        return args.get("action") == "apply" and bool(args.get("confirm"))
    if name == "github" and args.get("action") in integrations.GITHUB_READ:
        return False
    if name == "gmail" and args.get("action") in ["search", "read", "labels"]:
        return False
    if name == "google_api" and (args.get("method") or "GET").upper() == "GET":
        return False
    if name == "browser" and args.get("action") in specs.BROWSER_READ_ONLY:
        return False
    if name == "computer" and args.get("action") in specs.COMPUTER_READ_ONLY:
        return False
    if name == "task" and (args.get("agent") or "explore") == "explore":
        return False
    return True


async def execute(run, name, args, call_id):
    try:
        if run.local:
            from app.agent import local
            outcome = await local.execute(run, name, args, call_id)
            if outcome is not None:
                return outcome
        if name == "read_file":
            return await read_file(run, args)
        if name == "write_file":
            return await write_file(run, args)
        if name == "edit_file":
            return await edit_file(run, args)
        if name == "multi_edit":
            return await multi_edit(run, args)
        if name == "list_dir":
            return await list_dir(run, args)
        if name == "glob":
            return await glob_files(run, args)
        if name == "grep":
            return await grep_files(run, args)
        if name == "code":
            from app.agent import codeintel
            return await codeintel.run_tool(run, args)
        if name == "bash":
            return await bash(run, args, call_id)
        if name == "job_output":
            return await job_output(run, args)
        if name == "service":
            return await service_tool(run, args)
        if name == "scaffold":
            return await scaffold_tool(run, args)
        if name == "kill_job":
            return await kill_job(run, args)
        if name == "monitor":
            return await monitor(run, args)
        if name == "advisor":
            from app.agent import advisor
            return await advisor.consult(run, args.get("question") or "", args.get("context") or "")
        if name == "preview":
            return await preview(run, args)
        if name == "screenshot":
            return await screenshot(run, args)
        if name == "browser":
            return await browser(run, args)
        if name == "computer":
            return await computer(run, args)
        if name == "my_browser":
            return await my_browser(run, args)
        if name == "video":
            return await video_tool(run, args)
        if name in ["github", "gmail", "google_api"]:
            return await integrations.execute(run, name, args)
        if name == "web_search":
            return await web_search(run, args)
        if name == "web_fetch":
            return await web_fetch(run, args)
        if name == "server":
            from app.agent import ops
            return await ops.server(run, args)
        if name == "schedule":
            from app.agent import ops
            return await ops.schedule(run, args)
        if name == "research":
            return await research(run, dict(args, _call_id=call_id))
        if name == "todo_write":
            return await todo_write(run, args)
        if name == "memory":
            return await memory(run, args)
        if name == "venture":
            return await venture_tool(run, args)
        if name == "ship":
            return await ship_tool(run, args)
        if name == "ask_user":
            return await ask_user(run, args, call_id)
        if name == "show_file":
            return await show_file(run, args)
        if name == "generate_image":
            return await generate_image(run, args)
        if name == "create_tool":
            return await create_tool(run, args)
        if name == "save_skill":
            return await save_skill(run, args)
        if name == "use_skill":
            return await use_skill(run, args)
        if name == "check_project":
            return await check_project(run, args)
        if name == "forkwise_app":
            return await forkwise_app(run, args)
        if name == "exit_plan_mode":
            return await exit_plan_mode(run, args)
        if name == "task":
            return await run.subagent(args, call_id)
        if name.startswith("my_"):
            return await run_custom(run, name[3:], args)
        if name in run.mcp_routes:
            route = run.mcp_routes[name]
            text = await mcp.call_tool(route["server"], route["name"], args)
            return result(short(text))
        return result("Unknown tool " + name + ". Use only the tools in your tool list.", ok=False)
    except ValueError as problem:
        return result(str(problem), ok=False)
    except Exception as problem:
        return result("The tool failed: " + type(problem).__name__ + ": " + str(problem)[:500], ok=False)
