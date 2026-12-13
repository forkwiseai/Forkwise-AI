"""Fixes for what a tester ran into: long pasted prompts half read, a big file lost when the write was cut off,
searches that kept finding unrelated pages, unavailable models offered in the picker, a day's limit used by one task."""
import asyncio
import json
import types

from app import config, db
from app.agent import llm, runs, sandbox, tools, web


def test_cut_write_keeps_the_whole_lines_that_arrived():
    whole = json.dumps({"path": "site/index.html", "content": "".join("<p>line %d \"q\" é</p>\n" % i for i in range(60))})
    saved = llm.salvage_write("write_file", whole[: len(whole) // 2])
    assert saved["path"] == "site/index.html" and saved["more"] is True and saved["_salvaged"] is True
    assert saved["content"].endswith("</p>\n") and saved["content"].count("\n") >= 15
    # A cut inside an escape still decodes, and a call cut before any real content is not "saved".
    assert llm.salvage_write("write_file", whole[: len(whole) // 2] + "\\")["content"].endswith("</p>\n")
    assert llm.salvage_write("write_file", whole[:80]) is None
    assert llm.salvage_write("bash", whole[: len(whole) // 2]) is None


def test_cut_call_is_written_not_dropped():
    args = json.dumps({"path": "a.html", "content": "".join("row %d\n" % i for i in range(80))})
    result = {"finish": "length", "content": "", "reasoning": "", "usage": {"prompt_tokens": 1, "completion_tokens": 1},
              "tool_calls": [{"id": "c1", "type": "function", "function": {"name": "write_file", "arguments": args[:300]}}]}
    done = asyncio.run(llm.finish_cut_answer({"key": "m"}, {"messages": []}, None, None, result))
    assert len(done["tool_calls"]) == 1 and not done.get("cut_calls")
    assert json.loads(done["tool_calls"][0]["function"]["arguments"])["_salvaged"] is True


def test_salvaged_part_tells_the_model_where_to_go_on(monkeypatch):
    monkeypatch.setattr(config, "SANDBOX", "local")
    run = types.SimpleNamespace(wid=db.new_id("w"), changed=False, read_files={})
    content = "".join("line %d\n" % i for i in range(30))
    done = asyncio.run(tools.write_file(run, {"path": "page.html", "content": content, "more": True, "_salvaged": True}))
    assert done["ok"] and "cut off" in done["text"] and "line 29" in done["text"] and "append: true" in done["text"]


def test_missing_content_is_taken_from_the_page_the_model_wrote_out(monkeypatch):
    monkeypatch.setattr(config, "SANDBOX", "local")
    page = "<!DOCTYPE html>\n<html>\n" + "".join("<p>%d</p>\n" % i for i in range(40)) + "</html>"
    run = types.SimpleNamespace(wid=db.new_id("w"), changed=False, read_files={}, last_turn_text="I will write it:\n" + page)
    done = asyncio.run(tools.write_file(run, {"path": "guide/index.html"}))
    assert done["ok"] and "taken from the text" in done["text"]
    assert (sandbox.host_root(run.wid) / "guide" / "index.html").read_text().startswith("<!DOCTYPE html>")
    empty = types.SimpleNamespace(wid=db.new_id("w"), changed=False, read_files={}, last_turn_text="")
    refused = asyncio.run(tools.write_file(empty, {"path": "x.html"}))
    assert not refused["ok"] and "in parts" in refused["text"]


def test_pasted_text_reaches_the_model_inline(monkeypatch):
    monkeypatch.setattr(config, "SANDBOX", "local")
    wid = db.new_id("w")
    root = sandbox.host_root(wid)
    (root / "uploads").mkdir(parents=True, exist_ok=True)
    brief = "Section %d of the brief. " * 1 * 400
    (root / "uploads" / "pasted-text-1.txt").write_text(brief + "THE LAST LINE")
    row = {"content": "Build this", "wid": wid, "meta": json.dumps({"attachments": [{"path": "uploads/pasted-text-1.txt", "kind": "text"}]})}
    text = runs.user_content(row, False)
    assert "THE LAST LINE" in text and text.startswith("Build this")


def test_operators_are_removed_for_scraped_engines_and_unrelated_pages_are_refused(monkeypatch):
    seen = []

    async def junk(query):
        seen.append(query)
        return [{"title": "Cheap flights to Rome", "url": "https://travel.example/rome", "snippet": "Book now"}]

    for name in ("duckduckgo", "duckduckgo_lite", "bing", "yahoo", "brave_page", "mojeek", "wikipedia"):
        monkeypatch.setattr(web, name, junk)
    try:
        asyncio.run(web.search('"PMBOK 7" "12 principles" performance domains site:pmi.org OR site:projectmanagement.com'))
    except RuntimeError as problem:
        assert "No relevant results" in str(problem) and "own knowledge" in str(problem)
    else:
        raise AssertionError("unrelated pages must not count as results")
    assert seen and all('"' not in item and "site:" not in item and " OR " not in item for item in seen)


def test_search_budget_stops_endless_searching():
    run = types.SimpleNamespace()
    for _ in range(tools.SEARCH_BUDGET):
        assert tools.search_budget(run, 1) == ""
    assert "Do not search again" in tools.search_budget(run, 1)


def test_input_tokens_count_less_than_output():
    assert db.counted_tokens(1_000_000, 10_000) == int(1_000_000 * config.INPUT_TOKEN_WEIGHT) + 10_000
    assert db.counted_tokens(None, None) == 0


# ---- second round: thinking loops, garbled files, slow failover, used-up pictures, search, documents ----
import importlib.util
import os
import subprocess
import sys
import time
from pathlib import Path

import pytest

from app.agent import streamguard


def test_a_thinking_loop_is_seen_early_but_real_text_is_not():
    assert streamguard.thinking_loops("grep -n pattern " + "\\|none" * 120)
    assert streamguard.thinking_loops("I should rewrite the whole file in one go now. " * 4)
    assert not streamguard.thinking_loops("A normal paragraph about the plan. " * 2 + "-" * 800)
    table = json.dumps({"content": "<tr><td>0</td><td>0</td></tr>\n" * 40})
    assert not streamguard.arguments_loop(table)


def test_a_looping_reasoning_stream_stops_the_turn():
    run = types.SimpleNamespace(events=[], request="سلام، یک صفحه‌ی آموزشی درباره‌ی مدیریت پروژه بساز لطفا", garbled=False)
    run.emit = lambda kind, data=None: run.events.append(kind)
    runs.reset_stream(run)
    for _ in range(200):
        asyncio.run(runs.handle_delta(run, 1, "reasoning", "\\|none"))
    assert run.garbled and run.garble_reason == "loop"


def test_stray_alphabets_in_a_persian_file_stop_the_write():
    run = types.SimpleNamespace(events=[], request="یک صفحه‌ی آموزشی کامل درباره‌ی تغییرات استاندارد مدیریت پروژه بساز", garbled=False)
    run.emit = lambda kind, data=None: run.events.append(kind)
    runs.reset_stream(run)
    piece = '{"path": "a.html", "content": "<p>مدیریت 干系人 و رویکرد 敏捷 برای ارزش، ужаر و رنگ‌ها</p>\\n' * 3
    for _ in range(4):
        asyncio.run(runs.handle_delta(run, 1, "tool_args", {"index": 0, "delta": piece}))
    assert run.garbled and run.garble_reason == "garbled"


def test_open_models_sample_cooler_and_closed_ones_keep_the_default():
    assert llm.default_temperature({"key": "g:x", "id": "openai/gpt-oss-120b", "url": "https://api.groq.com"}, rtl=True) == 0.5
    assert llm.default_temperature({"key": "n:x", "id": "nvidia/nemotron-3-super", "url": "https://x"}) == 0.6
    assert llm.default_temperature({"key": "a:x", "id": "anthropic/claude-sonnet-5", "url": "https://openrouter.ai"}) is None
    assert llm.default_temperature({"key": "m:x", "id": "qwen3", "own": True}) is None


def test_a_request_over_the_providers_per_minute_limit_skips_that_model_at_once():
    model = {"key": "groq:gpt-oss-120b"}
    text = "HTTP 413: Request too large for model on tokens per minute (TPM): Limit 8000, Requested 23456, please reduce"
    assert llm.learn_request_cap(model, text) == 8000
    assert not llm.fits_request(model, 20000) and llm.fits_request(model, 3000)


def test_faster_backups_go_first():
    llm.record_speed("fast", 3000, 10)
    llm.record_speed("slow", 300, 10)
    assert llm.speed_step("fast") > llm.speed_step("slow")


def test_used_up_picture_services_are_not_asked_again(monkeypatch):
    calls = []

    async def used_up(prompt_text, width, height):
        calls.append(1)
        return None, "Cloudflare answered 429: you have used up your daily free allocation of 10,000 neurons"

    for name in list(tools.IMAGE_PROVIDERS):
        monkeypatch.setitem(tools.IMAGE_PROVIDERS, name, used_up)
    monkeypatch.setattr(tools, "IMAGE_COOL", {})
    run = types.SimpleNamespace(wid=db.new_id("w"), changed=False)
    first = asyncio.run(tools.generate_image(run, {"prompt": "a chart"}))
    asked = len(calls)
    second = asyncio.run(tools.generate_image(run, {"prompt": "another chart"}))
    assert not first["ok"] and not second["ok"] and "SVG" in second["text"]
    assert len(calls) == asked and not tools.images_ready()


def test_yahoo_links_are_unwrapped_and_two_key_words_are_enough():
    wrapped = "https://r.search.yahoo.com/_ylt=A/RV=2/RE=1/RO=10/RU=https%3a%2f%2fwww.pmi.org%2fstandards%2fpmbok/RK=2/RS=x-"
    assert web.yahoo_target(wrapped) == "https://www.pmi.org/standards/pmbok"
    good = [{"title": "PMBOK Guide seventh edition overview", "snippet": "", "url": "https://x.org/a"}]
    assert not web.off_topic("PMBOK 7th edition 12 principles 8 performance domains", good)
    assert web.off_topic("PMBOK 7th edition 12 principles 8 performance domains", [{"title": "Cheap flights", "snippet": "", "url": "https://y.com"}])


def test_a_refused_page_is_read_through_the_reader(monkeypatch):
    class Refused:
        status_code = 403
        headers = {"content-type": "text/html"}
        content = b"<title>Error | PMI</title>Something unexpected happened"
        encoding = "utf-8"
        url = "https://www.pmi.org/standards"

    async def refused(url):
        return Refused()

    async def reader(url):
        return "Title: PMBOK Guide\n\nMarkdown Content:\n" + "The standard has twelve principles and eight performance domains. " * 20

    monkeypatch.setattr(web, "get_public", refused)
    monkeypatch.setattr(web, "read_rendered", reader)
    page = asyncio.run(web.fetch("https://www.pmi.org/standards"))
    assert page["status"] == 200 and "twelve principles" in page["text"] and "reader service" in page["text"]


KITS = Path(__file__).resolve().parents[1] / "sandbox"


def kit(name):
    spec = importlib.util.spec_from_file_location(name, KITS / (name + ".py"))
    module = importlib.util.module_from_spec(spec)
    sys.path.insert(0, str(KITS))
    spec.loader.exec_module(module)
    return module


def test_slidekit_builds_a_persian_deck_right_to_left(tmp_path):
    pytest.importorskip("pptx")
    slidekit = kit("slidekit")
    outline = {"theme": "ocean", "slides": [
        {"layout": "cover", "title": "تغییرات ویرایش هفتم", "subtitle": "برای مدیران پروژه"},
        {"layout": "cards", "title": "اصول", "cards": [{"title": "ارزش", "text": "تمرکز بر ارزش"}, {"title": "تیم", "text": "محیط همکارانه"}]},
        {"layout": "chart", "title": "رویکردها", "chart": {"type": "pie", "labels": ["پیش‌بین", "چابک"], "values": [60, 40]}},
        {"layout": "table", "title": "مقایسه", "columns": ["موضوع", "ویرایش هفتم"], "rows": [["تمرکز", "ارزش"]]},
        {"layout": "closing", "title": "سپاس"}]}
    source = tmp_path / "deck.json"
    source.write_text(json.dumps(outline, ensure_ascii=False), encoding="utf-8")
    problems = slidekit.build(str(source), str(tmp_path / "deck.pptx"))
    assert not [item for item in problems if "too long" in item or "unknown layout" in item]
    from pptx import Presentation
    deck = Presentation(str(tmp_path / "deck.pptx"))
    assert len(deck.slides) == 5
    xml = deck.slides[1].shapes._spTree.xml
    assert 'rtl="1"' in xml and "Vazirmatn" in xml


def test_pagekit_turns_markdown_into_a_designed_page(tmp_path):
    if subprocess.run(["which", "pandoc"], capture_output=True).returncode != 0:
        pytest.skip("pandoc is not installed")
    pagekit = kit("pagekit")
    source = tmp_path / "r.md"
    source.write_text("## مقدمه\nمتن فارسی.\n\n::: cards\n### ارزش\nتمرکز بر ارزش.\n\n### تیم\nهمکاری.\n:::\n\n```chart\n{\"type\": \"bar\", \"labels\": [\"الف\", \"ب\"], \"values\": [3, 5]}\n```\n", encoding="utf-8")
    document, rtl = pagekit.build_html(str(source), {"title": "گزارش", "toc": True})
    assert rtl and "dir='rtl'" in document and document.count("class='card'") == 2 and "bar-row" in document and "فهرست مطالب" in document
