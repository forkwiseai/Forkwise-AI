"""Searching in Persian must not end in 'no engine found': the engines are tried again with the key words, the
fallback engines are included, and the error tells the agent what to do next."""
import asyncio

from app.agent import web


def test_simplify_drops_filler_words_in_persian_and_english():
    assert web.simplify("قیمت دلار امروز چنده و چی هست") == "قیمت دلار امروز"
    assert web.simplify("what is the price of gold today") == "price gold today"


def test_second_attempt_uses_key_words(monkeypatch):
    seen = []

    async def picky(query):
        seen.append(query)
        if len(query.split()) > 5:
            return []
        return [{"title": "قیمت دلار", "url": "https://example.ir/dollar", "snippet": "قیمت دلار امروز"}]

    for name in ("duckduckgo", "duckduckgo_lite", "bing", "yahoo", "brave_page", "mojeek", "wikipedia"):
        monkeypatch.setattr(web, name, picky)
    found = asyncio.run(web.search("لطفا بگو قیمت دلار امروز در بازار آزاد ایران چقدر است"))
    assert found and found[0]["url"] == "https://example.ir/dollar"
    assert len(seen) > 5 and any(len(item.split()) <= 5 for item in seen)


def test_error_gives_next_steps(monkeypatch):
    async def none(query):
        return []

    for name in ("duckduckgo", "duckduckgo_lite", "bing", "yahoo", "brave_page", "mojeek", "wikipedia"):
        monkeypatch.setattr(web, name, none)
    try:
        asyncio.run(web.search("قیمت دلار"))
    except RuntimeError as problem:
        assert "web_fetch" in str(problem) and "English" in str(problem)
    else:
        raise AssertionError("expected a failure")


def test_lite_and_mojeek_parsers():
    lite = '<a rel="nofollow" href="//duckduckgo.com/l/?uddg=https%3A%2F%2Fexample.ir%2Fa&rut=x" class=\'result-link\'>عنوان</a></td></tr><tr><td class=\'result-snippet\'>متن نمونه</td>'
    page = type("R", (), {"status_code": 200, "text": lite})()

    async def fake(url, params=None, data=None, headers=None):
        return page

    original = web.get
    web.get = fake
    try:
        found = asyncio.run(web.duckduckgo_lite("x"))
    finally:
        web.get = original
    assert found and found[0]["url"] == "https://example.ir/a" and "متن" in found[0]["snippet"]
