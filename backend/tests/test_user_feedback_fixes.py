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

    for name in ("duckduckgo", "duckduckgo_lite", "bing", "mojeek", "wikipedia"):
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
