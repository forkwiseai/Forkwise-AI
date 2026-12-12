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


def test_search_drops_front_pages_and_news_reads_google_news(monkeypatch):
    import asyncio
    from app.agent import web
    assert web.is_front_page("https://www.tasnimnews.com/") and web.is_front_page("https://www.bbc.com/persian") and not web.is_front_page("https://www.bbc.com/persian/articles/c123")
    assert web.is_front_page("https://www.khabaronline.ir/fa") and not web.is_front_page("https://www.khabaronline.ir/news/123/x")
    lists = [[{"title": "Tasnim", "url": "https://www.tasnimnews.com/", "snippet": "خبر"},
              {"title": "a", "url": "https://a.ir/news/1", "snippet": "خبر حاشیه ای بازیگر"},
              {"title": "b", "url": "https://b.ir/news/2", "snippet": "حاشیه ای خبر"},
              {"title": "c", "url": "https://c.ir/x/3", "snippet": "خبر حاشیه"}]]
    fused = web.fuse("خبر حاشیه ای", lists)
    assert all(not web.is_front_page(item["url"]) for item in fused)
    assert web.is_news("خبر حاشیه ای اخیرا") and web.is_news("latest AI news") and not web.is_news("python sort list")
    rss = """<rss><channel><item><title>بازیگر معروف در جشنواره - خبرآنلاین</title><link>https://news.google.com/rss/articles/abc</link>
    <pubDate>Sat, 12 Dec 2026 10:00:00 GMT</pubDate><source url="https://www.khabaronline.ir">خبرآنلاین</source></item></channel></rss>"""

    class Reply:
        status_code = 200
        text = rss

    async def fake_get(url, params=None, data=None):
        assert params["hl"] == "fa" and params["gl"] == "IR"
        return Reply()
    monkeypatch.setattr(web, "get", fake_get)
    found = asyncio.run(web.google_news("خبر حاشیه ای اخیرا"))
    assert found[0]["url"].startswith("https://news.google.com/") and "خبرآنلاین" in found[0]["snippet"] and "2026" in found[0]["snippet"]


def test_web_search_reads_the_top_results(monkeypatch):
    import asyncio
    from app.agent import tools, web

    async def fake_search(query):
        return [{"title": "Front", "url": "https://x.ir/", "snippet": ""},
                {"title": "One", "url": "https://x.ir/news/1", "snippet": "s"},
                {"title": "Two", "url": "https://y.ir/news/2", "snippet": "s"}]

    async def fake_fetch(url, max_chars=20000):
        return {"url": url, "status": 200, "title": "T", "text": "مقدمه بی ربط که درباره چیز دیگری است و طولانی است.\n\nقیمت دلار امروز در بازار آزاد ۸۲ هزار تومان شد و نسبت به دیروز بالا رفت."}
    monkeypatch.setattr(web, "search", fake_search)
    monkeypatch.setattr(web, "fetch", fake_fetch)
    out = asyncio.run(tools.web_search(None, {"query": "قیمت دلار امروز"}))
    assert out["ok"] and "Read from the top results" in out["text"] and "۸۲ هزار تومان" in out["text"]
    assert "https://x.ir/\n" not in out["text"].split("Read from the top results")[1]
    empty = asyncio.run(tools.web_search(None, {"query": None}))
    assert not empty["ok"] and "needs query" in empty["text"]
    listed = asyncio.run(tools.web_search(None, {"query": ["قیمت", "دلار"]}))
    assert listed["ok"]


def test_a_javascript_page_is_read_rendered(monkeypatch):
    import asyncio
    from app.agent import web

    class Page:
        headers = {"content-type": "text/html"}
        content = b"<html><head><title>tgju</title></head><body><div id=app></div></body></html>"
        encoding = "utf-8"
        status_code = 200
        url = "https://www.tgju.org/profile/price_dollar_rl"

    async def fake_public(url):
        return Page()

    async def fake_reader(url):
        return "Title: Dollar price\nURL Source: " + url + "\nMarkdown Content:\n" + "قیمت دلار: ۸۲۰,۰۰۰ ریال\n" * 40
    monkeypatch.setattr(web, "get_public", fake_public)
    monkeypatch.setattr(web, "read_rendered", fake_reader)
    page = asyncio.run(web.fetch("https://www.tgju.org/profile/price_dollar_rl"))
    assert page["title"] == "Dollar price" and "۸۲۰,۰۰۰" in page["text"]
