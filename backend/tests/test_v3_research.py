"""Deep research: many searches, distinct sources read in parallel, only the passages that answer the question."""
import asyncio

from app.agent import web


def test_research_reads_distinct_sources_and_keeps_relevant_passages(monkeypatch):
    results = {
        "rtx 5090 price": [{"title": "Shop A", "url": "https://a.test/5090", "snippet": "x"}, {"title": "Shop A2", "url": "https://a.test/5090b", "snippet": "x"},
                           {"title": "Shop A3", "url": "https://a.test/5090c", "snippet": "x"}, {"title": "Blog", "url": "https://blog.test/js", "snippet": "x"}],
        "rtx 5090 msrp": [{"title": "News", "url": "https://news.test/msrp", "snippet": "x"}, {"title": "Shop A", "url": "https://a.test/5090", "snippet": "x"}],
    }

    async def fake_search(query):
        return results.get(query, [])

    pages = {
        "https://a.test/5090": "Welcome to the shop.\n\nThe RTX 5090 price today is $2,199 in stock.\n\nFree delivery on cables.\n\nAbout us and our team history.",
        "https://a.test/5090b": "RTX 5090 price drop: now $2,099 at checkout. Published Mar 3, 2026.",
        "https://a.test/5090c": "RTX 5090 price list with 12 offers.",
        "https://blog.test/js": "Loading",
        "https://news.test/msrp": "Nvidia set the RTX 5090 MSRP at $1,999 in January 2026.\n\nOther news about phones.",
    }

    async def fake_fetch(url, max_chars=20000):
        return {"url": url, "status": 200, "title": url.split("/")[2], "text": pages[url] + "\n\nFooter links, legal notes and cookie settings for this site." * 8}
    monkeypatch.setattr(web, "search", fake_search)
    monkeypatch.setattr(web, "fetch", fake_fetch)
    found = asyncio.run(web.research("What does the RTX 5090 cost?", ["rtx 5090 price", "rtx 5090 msrp"], read=5))
    urls = [item["url"] for item in found["sources"]]
    assert urls[0] == "https://a.test/5090"
    assert sum(1 for url in urls if "a.test" in url) <= web.PER_HOST
    assert "https://news.test/msrp" in urls
    assert any(item["url"] == "https://blog.test/js" for item in found["failed"])
    first = found["sources"][0]["text"]
    assert "$2,199" in first and "About us" not in first
