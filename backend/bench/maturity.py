"""Numbers behind the maturity update. Run: python3 -m bench.maturity  (from backend/).

Measured on this repository itself (a real project of about 350 source files and 80,000 lines) or simulated from a
stated model, with the assumption printed next to each result."""

import asyncio
import math
import random
import re
import statistics
import time
from pathlib import Path

from app import config
from app.agent import codeintel, llm, runs

ROOT = Path(__file__).resolve().parents[2]
CHARS_PER_TOKEN = 3.6


def line(text=""):
    print(text)


def index_cost():
    line("== 1. Index of the project (this repository)")
    cache = ROOT / codeintel.INDEX_FILE
    if cache.exists():
        cache.unlink()
    start = time.time()
    index = codeintel.build(ROOT)
    cold = time.time() - start
    start = time.time()
    codeintel.build(ROOT)
    warm = time.time() - start
    files = index["files"]
    line("files %d, lines %d, symbols %d | first build %.2fs, next builds %.3fs (only changed files are read again)"
         % (len(files), sum(e["lines"] for e in files.values()), sum(len(e["symbols"]) for e in files.values()), cold, warm))
    line()
    return index


def read_cost(index):
    line("== 2. Reading the part you need instead of the whole file (10 biggest files)")
    big = sorted(index["files"].items(), key=lambda kv: -kv[1]["lines"])[:10]
    ratios = []
    for rel, entry in big:
        text = (ROOT / rel).read_text(encoding="utf-8", errors="replace")
        whole = len(text)
        outline = len(codeintel.outline(ROOT, rel))
        # one symbol of average size, read with offset and limit
        sizes = [max(1, (s.get("end") or s["line"]) - s["line"] + 1) for s in entry["symbols"] if s.get("end")] or [60]
        part_lines = min(entry["lines"], int(statistics.mean(sizes)) + 10)
        part = sum(len(l) + 1 for l in text.split("\n")[:part_lines])
        ratios.append(whole / (outline + part))
        line("  %-48s %6d lines: whole %7d chars, outline + one part %6d chars, %.1fx less" % (rel[-48:], entry["lines"], whole, outline + part, whole / (outline + part)))
    geo = math.exp(sum(math.log(r) for r in ratios) / len(ratios))
    line("geometric mean: %.1fx fewer characters per lookup in a big file" % geo)
    line()


def ranking(index):
    line("== 3. Does the map put the files the project depends on first?")
    files = index["files"]
    score, _ = codeintel.rank(index)
    # Independent ground truth: how many other files mention the file's module name next to an import keyword,
    # counted with plain text search (not with the index's resolver).
    truth = {}
    texts = {rel: (ROOT / rel).read_text(encoding="utf-8", errors="replace") for rel in files}
    for rel in files:
        stem = rel.rsplit("/", 1)[-1].rsplit(".", 1)[0]
        if stem in ("index", "__init__", "main", "App") or len(stem) < 3:
            continue
        pattern = re.compile(r"(import|from|require)[^\n]{0,80}\b" + re.escape(stem) + r"\b")
        truth[rel] = sum(1 for other, text in texts.items() if other != rel and pattern.search(text))
    keys = [rel for rel in truth]

    def ranks(values):
        order = sorted(range(len(values)), key=lambda i: values[i])
        out = [0.0] * len(values)
        i = 0
        while i < len(order):
            j = i
            while j + 1 < len(order) and values[order[j + 1]] == values[order[i]]:
                j = j + 1
            for k in range(i, j + 1):
                out[order[k]] = (i + j) / 2
            i = j + 1
        return out

    a = ranks([score[k] for k in keys])
    b = ranks([truth[k] for k in keys])
    ma, mb = statistics.mean(a), statistics.mean(b)
    cov = sum((x - ma) * (y - mb) for x, y in zip(a, b))
    rho = cov / math.sqrt(sum((x - ma) ** 2 for x in a) * sum((y - mb) ** 2 for y in b))
    top = sorted(keys, key=lambda k: -score[k])[:20]
    used = sorted(keys, key=lambda k: -truth[k])[:20]
    line("Spearman rank correlation between map score and import count, %d files: rho = %.2f" % (len(keys), rho))
    line("overlap of the top 20 by map score and the top 20 most imported: %d of 20" % len(set(top) & set(used)))
    line()


QUERIES = [
    ("mark a model unavailable when the provider account has no credit", "backend/app/agent/availability.py"),
    ("split identifiers into words for code search", "backend/app/agent/codeintel.py"),
    ("resolve a path inside the workspace and refuse paths outside it", "backend/app/agent/sandbox.py"),
    ("detect a garbled answer that mixes alphabets", "backend/app/agent/runs.py"),
    ("run a task again every few hours on a schedule", "backend/app/routes/schedules.py"),
    ("deploy the project to a server over ssh with a saved password", "backend/app/agent/ops.py"),
    ("estimate how many tokens the messages use", "backend/app/agent/llm.py"),
    ("read scanned pdf pages with ocr", "backend/app/agent/tools.py"),
    ("artboards on the design canvas with pinned comments", "frontend/src/components/app/workspace/CanvasPane.jsx"),
    ("list the tables and rows of the project's sqlite database", "backend/app/routes/files.py"),
    ("chrome extension records recent activity", "desktop-app/chrome-extension/background.js"),
    ("model picker shows why a model is unavailable", "frontend/src/components/app/Composer.jsx"),
    ("parallel searches and read the best pages for research", "backend/app/agent/web.py"),
    ("compose background music for a scene mood", "backend/sandbox/motion/composer.py"),
    ("refuse a push to the default branch without asking", "backend/app/agent/integrations.py"),
]


def search_quality():
    line("== 4. Search by meaning: %d questions with a known answer in this repository" % len(QUERIES))
    hits1 = hits5 = 0
    reciprocal = 0.0
    for query, wanted in QUERIES:
        text = codeintel.search(ROOT, query, limit=10)
        found = [row[2:].split(":")[0] for row in text.split("\n")[1:] if row.startswith("- ")]
        seen = []
        for path in found:
            if path not in seen:
                seen.append(path)
        rank = seen.index(wanted) + 1 if wanted in seen else 0
        hits1 += rank == 1
        hits5 += 1 <= rank <= 5
        reciprocal += 1 / rank if rank else 0
        line("  %-70s rank %s" % (query[:70], rank or "-"))
    n = len(QUERIES)
    line("hit@1 %d/%d (%.0f%%), hit@5 %d/%d (%.0f%%), mean reciprocal rank %.2f" % (hits1, n, 100 * hits1 / n, hits5, n, 100 * hits5 / n, reciprocal / n))
    line()


def failover():
    line("== 5. A task while the chosen model is down: model hops and switch notices (30 turns)")
    primary = {"key": "sim:a", "id": "a", "label": "A", "url": "http://a", "api_key": "k", "vision": False, "context": 128000}
    backups = [{"key": "sim:" + c, "id": c, "label": c.upper(), "url": "http://" + c, "api_key": "k", "vision": False, "context": 128000} for c in "bcdef"]
    config.MODELS[:] = [primary] + backups

    def simulate(old):
        rng = random.Random(11)
        for model in config.MODELS:
            llm.COOLDOWNS.pop(model["key"], None)
            llm.HEALTH.pop(model["key"], None)
        llm.COOLDOWNS[primary["key"]] = time.time() + 10 ** 6
        answered = []
        for _ in range(30):
            # Health of the backups moves with the other chats on the server (uniform 0 to 0.45, all healthy).
            for model in backups:
                llm.HEALTH[model["key"]] = rng.uniform(0, 0.45)
            if old:
                order = sorted(backups, key=lambda m: llm.health_of(m["key"]))
                answered.append(order[0]["key"])
            else:
                run = state
                chosen = runs.steady_model(run)
                order = llm.candidates_for(chosen)
                pick = order[0]
                runs.remember_backup(run, {"model_key": pick["key"]})
                answered.append(pick["key"])
        hops = sum(1 for x, y in zip(answered, answered[1:]) if x != y)
        return len(set(answered)), hops

    state = type("S", (), {})()
    state.model = primary
    state.backup_model = None
    before = simulate(True)
    after = simulate(False)
    line("before: %d different models answered one task, %d hops (a notice and a new style each time)" % before)
    line("after:  %d model, %d hops" % after)
    line("With a backup that needs w seconds to start, each hop costs up to the backup wait (%ds) once more." % llm.BACKUP_WAIT)
    line()


def parallel():
    line("== 6. Writing helpers side by side (separate paths)")
    line("k parts of mean duration m: one after another E = k*m; side by side (k <= 4 slots) E[max] = m*H_k for")
    line("exponential durations (H_k = 1 + 1/2 + ... + 1/k), a k/H_k speedup:")
    for k in (2, 3, 4):
        h = sum(1 / i for i in range(1, k + 1))
        rng = random.Random(k)
        samples = [[rng.expovariate(1.0) for _ in range(k)] for _ in range(20000)]
        measured = statistics.mean(sum(s) for s in samples) / statistics.mean(max(s) for s in samples)
        line("  k=%d: theory %.2fx, simulated %.2fx" % (k, k / h, measured))
    line()


def main():
    index = index_cost()
    read_cost(index)
    ranking(index)
    search_quality()
    failover()
    parallel()
    cache = ROOT / ".forkwise"
    if cache.exists():
        import shutil
        shutil.rmtree(cache)


if __name__ == "__main__":
    main()
