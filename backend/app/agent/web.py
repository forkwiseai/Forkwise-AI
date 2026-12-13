import html
import ipaddress
import re
import socket
from urllib.parse import urlparse, unquote, quote_plus
import httpx
from app import config

AGENT = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36"
MAX_BYTES = 3 * 1024 * 1024


def clean(text):
    text = re.sub(r"<[^>]+>", "", text or "")
    return html.unescape(re.sub(r"\s+", " ", text)).strip()


async def get(url, params=None, data=None):
    headers = {"User-Agent": AGENT, "Accept-Language": "en-US,en;q=0.9,fa;q=0.8"}
    async with httpx.AsyncClient(timeout=20, follow_redirects=True, headers=headers) as client:
        if data is not None:
            return await client.post(url, data=data)
        return await client.get(url, params=params)


async def get_public(url):
    headers = {"User-Agent": AGENT, "Accept-Language": "en-US,en;q=0.9,fa;q=0.8"}
    current = url
    async with httpx.AsyncClient(timeout=20, follow_redirects=False, headers=headers) as client:
        for hop in range(6):
            parts = urlparse(current)
            if parts.scheme not in ["http", "https"] or not parts.hostname:
                raise ValueError("Only http and https links can be opened.")
            if not public_host(parts.hostname):
                raise ValueError("This address is private and cannot be opened.")
            response = await client.get(current)
            if response.status_code in [301, 302, 303, 307, 308] and response.headers.get("location"):
                current = str(httpx.URL(current).join(response.headers["location"]))
                continue
            return response
    raise ValueError("Too many redirects.")


async def brave(query):
    headers = {"X-Subscription-Token": config.SEARCH_API_KEY, "Accept": "application/json"}
    async with httpx.AsyncClient(timeout=20) as client:
        response = await client.get("https://api.search.brave.com/res/v1/web/search", params={"q": query, "count": 10}, headers=headers)
    results = []
    if response.status_code != 200:
        return results
    for item in (response.json().get("web") or {}).get("results") or []:
        results.append({"title": clean(item.get("title")), "url": item.get("url", ""), "snippet": clean(item.get("description"))})
    return results


def search_lang(query):
    return ("fa", "ir") if is_persian(query) else ("en", "us")


async def serper(query):
    lang, country = search_lang(query)
    news = is_news(query)
    async with httpx.AsyncClient(timeout=20) as client:
        response = await client.post("https://google.serper.dev/" + ("news" if news else "search"), headers={"X-API-KEY": config.SERPER_API_KEY, "Content-Type": "application/json"},
                                     json={"q": query, "hl": lang, "gl": country, "num": 10})
    if response.status_code != 200:
        raise RuntimeError("HTTP " + str(response.status_code))
    data = response.json()
    results = []
    for item in (data.get("news") or []) + (data.get("organic") or []):
        snippet = clean(item.get("snippet"))
        if item.get("date"):
            snippet = (item["date"] + " · " + snippet).strip(" ·")
        results.append({"title": clean(item.get("title")), "url": item.get("link", ""), "snippet": snippet})
    return results


async def tavily(query):
    async with httpx.AsyncClient(timeout=25) as client:
        response = await client.post("https://api.tavily.com/search", json={"api_key": config.TAVILY_API_KEY, "query": query, "max_results": 10,
                                                                              "topic": "news" if is_news(query) else "general", "include_raw_content": False})
    if response.status_code != 200:
        raise RuntimeError("HTTP " + str(response.status_code))
    return [{"title": clean(item.get("title")), "url": item.get("url", ""), "snippet": clean(item.get("content"))[:400]} for item in response.json().get("results") or []]


NEWS_WORDS = re.compile(r"خبر|اخبار|تازه|جدید|امروز|دیروز|اخیر|حاشیه|news|latest|today|yesterday|breaking|this week|recent", re.I)


def is_news(query):
    return bool(NEWS_WORDS.search(query or ""))


async def google_news(query):
    """Google News RSS: free, fresh, dated articles, and it understands Persian."""
    lang, country = search_lang(query)
    text = NEWS_FILLER.sub(" ", query).strip() or query
    response = await get("https://news.google.com/rss/search", params={"q": text, "hl": lang, "gl": country.upper(), "ceid": country.upper() + ":" + lang})
    results = []
    if response.status_code != 200:
        return results
    for item in re.findall(r"<item>(.*?)</item>", response.text, re.S)[:12]:
        title = re.search(r"<title>(.*?)</title>", item, re.S)
        link = re.search(r"<link>(.*?)</link>", item, re.S)
        date = re.search(r"<pubDate>(.*?)</pubDate>", item, re.S)
        source = re.search(r"<source[^>]*>(.*?)</source>", item, re.S)
        if title and link:
            snippet = " · ".join(part for part in [clean(date.group(1)) if date else "", clean(source.group(1)) if source else ""] if part)
            results.append({"title": clean(html.unescape(title.group(1))), "url": clean(link.group(1)), "snippet": snippet})
    return results


NEWS_FILLER = re.compile(r"\b(اخیرا|اخیراً|جدید|تازه|news|latest)\b", re.I)


async def searxng(query):
    response = await get(config.SEARXNG_URL + "/search", params={"q": query, "format": "json"})
    results = []
    if response.status_code != 200:
        return results
    for item in response.json().get("results", [])[:10]:
        results.append({"title": clean(item.get("title")), "url": item.get("url", ""), "snippet": clean(item.get("content"))})
    return results


async def duckduckgo(query):
    response = await get("https://html.duckduckgo.com/html/", data={"q": query})
    results = []
    if response.status_code != 200:
        return results
    page = response.text
    links = re.findall(r'<a[^>]*class="result__a"[^>]*href="([^"]+)"[^>]*>(.*?)</a>', page, re.S)
    snippets = re.findall(r'class="result__snippet"[^>]*>(.*?)</a>', page, re.S)
    position = 0
    for link, title in links:
        url = html.unescape(link)
        if "uddg=" in url:
            url = unquote(url.split("uddg=")[1].split("&")[0])
        snippet = ""
        if position < len(snippets):
            snippet = clean(snippets[position])
        position = position + 1
        if url.startswith("http"):
            results.append({"title": clean(title), "url": url, "snippet": snippet})
    return results


async def duckduckgo_lite(query):
    """The plain-HTML lite page keeps answering when the main HTML page shows a robot check."""
    response = await get("https://lite.duckduckgo.com/lite/", data={"q": query})
    results = []
    if response.status_code != 200:
        return results
    page = response.text
    links = re.findall(r"<a[^>]*rel=\"nofollow\"[^>]*href=\"([^\"]+)\"[^>]*class=['\"]result-link['\"][^>]*>(.*?)</a>", page, re.S)
    if not links:
        links = re.findall(r"<a[^>]*class=['\"]result-link['\"][^>]*href=\"([^\"]+)\"[^>]*>(.*?)</a>", page, re.S)
    snippets = re.findall(r"class=['\"]result-snippet['\"][^>]*>(.*?)</td>", page, re.S)
    for position, (link, title) in enumerate(links):
        url = html.unescape(link)
        if "uddg=" in url:
            url = unquote(url.split("uddg=")[1].split("&")[0])
        if url.startswith("//"):
            url = "https:" + url
        if url.startswith("http"):
            results.append({"title": clean(title), "url": url, "snippet": clean(snippets[position]) if position < len(snippets) else ""})
    return results


async def mojeek(query):
    """An independent index with plain HTML results and no robot wall; answers Persian queries too."""
    response = await get("https://www.mojeek.com/search", params={"q": query})
    results = []
    if response.status_code != 200:
        return results
    for block in re.findall(r"<li[^>]*>(.*?)</li>", response.text, re.S):
        found = re.search(r"<a[^>]*class=\"title\"[^>]*href=\"([^\"]+)\"[^>]*>(.*?)</a>", block, re.S) or re.search(r"<a[^>]*href=\"(https?://[^\"]+)\"[^>]*class=\"title\"[^>]*>(.*?)</a>", block, re.S)
        if not found:
            continue
        snippet = re.search(r"<p[^>]*class=\"s\"[^>]*>(.*?)</p>", block, re.S)
        results.append({"title": clean(found.group(2)), "url": html.unescape(found.group(1)), "snippet": clean(snippet.group(1)) if snippet else ""})
    return results


def bing_target(url):
    """Bing sometimes wraps result links as bing.com/ck/a?...&u=a1<base64url>; returns the real address."""
    import base64
    if "bing.com/ck/a" not in url:
        return url
    found = re.search(r"[?&]u=a1([^&]+)", url)
    if not found:
        return url
    data = found.group(1)
    try:
        return base64.urlsafe_b64decode(data + "=" * (-len(data) % 4)).decode("utf-8", "replace")
    except (ValueError, UnicodeDecodeError):
        return url


async def bing(query):
    params = {"q": query}
    if is_persian(query):
        params["setlang"] = "fa"
    response = await get("https://www.bing.com/search", params=params)
    results = []
    if response.status_code != 200:
        return results
    for block in re.findall(r'<li class="b_algo"(.*?)</li>', response.text, re.S):
        found = re.search(r'<h2[^>]*>\s*<a[^>]*href="([^"]+)"[^>]*>(.*?)</a>', block, re.S)
        if not found:
            continue
        snippet = re.search(r"<p[^>]*>(.*?)</p>", block, re.S)
        text = ""
        if snippet:
            text = clean(snippet.group(1))
        results.append({"title": clean(found.group(2)), "url": bing_target(html.unescape(found.group(1))), "snippet": text})
    return results


def yahoo_target(url):
    """Yahoo wraps result links as r.search.yahoo.com/.../RU=<target>/RK=...; returns the real address."""
    found = re.search(r"/RU=([^/]+)/R[KS]=", url)
    return unquote(found.group(1)) if found else url


async def yahoo(query):
    """Yahoo's results page (Bing's index) is plain HTML and rarely shows a robot check to a server."""
    response = await get("https://search.yahoo.com/search", params={"p": query, "ei": "UTF-8"})
    results = []
    if response.status_code != 200:
        return results
    for block in re.split(r'<div class="[^"]*\balgo\b', response.text)[1:12]:
        link = re.search(r'<a[^>]*href="([^"]+)"[^>]*>', block)
        title = re.search(r"<h3[^>]*>(.*?)</h3>", block, re.S)
        snippet = re.search(r'<div class="compText[^"]*"[^>]*>(.*?)</div>', block, re.S)
        if not link or not title:
            continue
        url = yahoo_target(html.unescape(link.group(1)))
        if url.startswith("http") and "yahoo.com" not in urlparse(url).netloc:
            results.append({"title": clean(title.group(1)), "url": url, "snippet": clean(snippet.group(1)) if snippet else ""})
    return results


async def brave_page(query):
    """Brave's own index through its results page, for servers without a Brave API key."""
    response = await get("https://search.brave.com/search", params={"q": query, "source": "web"})
    results = []
    if response.status_code != 200:
        return results
    for block in re.split(r'<div class="snippet\b', response.text)[1:14]:
        if 'data-type="web"' not in block[:400]:
            continue
        link = re.search(r'<a[^>]*href="(https?://[^"]+)"', block)
        title = re.search(r'<div class="[^"]*title[^"]*"[^>]*>(.*?)</div>', block, re.S)
        snippet = re.search(r'<div class="[^"]*(?:snippet-description|description|content)[^"]*"[^>]*>(.*?)</div>', block, re.S)
        if not link or "brave.com" in urlparse(link.group(1)).netloc:
            continue
        results.append({"title": clean(title.group(1)) if title else link.group(1), "url": html.unescape(link.group(1)), "snippet": clean(snippet.group(1)) if snippet else ""})
    return results


def gemini_key():
    """A Google AI Studio key among the server's models (its free tier includes Google Search grounding), or ("", "")."""
    for model in config.MODELS:
        if "generativelanguage.googleapis.com" in (model.get("url") or "") and model.get("api_key"):
            return model["api_key"], (model.get("id") or "").split("/")[-1]
    return "", ""


async def gemini_search(query):
    """Google Search through Gemini's grounding. Used when the scraped engines find nothing about the query: from
    some servers they answer every search with unrelated pages."""
    key, model_id = gemini_key()
    if not key:
        return []
    model_id = config.text("GROUNDING_MODEL", "") or (model_id if "flash" in model_id else "gemini-2.5-flash")
    body = {"contents": [{"role": "user", "parts": [{"text": "Search the web for: " + query + "\nList the most relevant pages and say in two or three sentences what each one says about it."}]}],
            "tools": [{"google_search": {}}]}
    async with httpx.AsyncClient(timeout=45) as client:
        response = await client.post("https://generativelanguage.googleapis.com/v1beta/models/" + model_id + ":generateContent", params={"key": key}, json=body)
    if response.status_code != 200:
        raise RuntimeError("Gemini search answered " + str(response.status_code))
    candidate = ((response.json().get("candidates") or [{}])[0]) or {}
    grounding = candidate.get("groundingMetadata") or {}
    chunks = grounding.get("groundingChunks") or []
    said = {}
    for support in grounding.get("groundingSupports") or []:
        text = ((support.get("segment") or {}).get("text") or "").strip()
        for index in support.get("groundingChunkIndices") or []:
            if text and len(said.get(index, "")) < 400:
                said[index] = (said.get(index, "") + " " + text).strip()
    answer = " ".join(part.get("text", "") for part in ((candidate.get("content") or {}).get("parts") or []))
    results = []
    for index, chunk in enumerate(chunks[:10]):
        web_item = chunk.get("web") or {}
        if not web_item.get("uri"):
            continue
        results.append({"title": web_item.get("title") or web_item["uri"], "url": web_item["uri"], "snippet": said.get(index) or clean(answer)[:300]})
    return results


async def wikipedia(query):
    """Encyclopedia hits in the query's language: few, but almost never off-topic. A whole question finds nothing
    there, so it searches with the key words, then with the longest one."""
    lang = "fa" if is_persian(query) else "en"
    words = terms(query)
    tries = [query]
    if words:
        tries.append(" ".join(words[:6]))
        tries.append(max(words, key=len))
    results = []
    for text in dict.fromkeys(tries):
        response = await get("https://" + lang + ".wikipedia.org/w/api.php", params={"action": "query", "list": "search", "srsearch": text, "format": "json", "srlimit": 5, "utf8": 1})
        if response.status_code != 200:
            continue
        for item in ((response.json().get("query") or {}).get("search") or []):
            title = item.get("title", "")
            results.append({"title": title, "url": "https://" + lang + ".wikipedia.org/wiki/" + quote_plus(title.replace(" ", "_")).replace("%2F", "/"), "snippet": clean(item.get("snippet"))})
        if results:
            break
    return results


# ---- Ranking -------------------------------------------------------------------------------------------------
# Each engine alone is noisy: the old search returned whatever the first engine that answered gave, ads and
# off-topic pages included. Now every engine runs at once and the lists are fused with Reciprocal Rank Fusion,
#     rrf(d) = sum over engines e of 1 / (K + rank_e(d)),   K = 60   (Cormack, Clarke & Buettcher, SIGIR 2009)
# which rewards a page several engines agree on without trusting any one engine's scores. Then each result is
# checked against the query itself: coverage = share of the query's distinct terms found in title + snippet
# (after Persian/Arabic letter normalisation). The final score is rrf * (0.35 + coverage); results with zero
# coverage are dropped whenever at least three results do cover the query, which removes the unrelated hits.

RRF_K = 60
STOP = {"the", "a", "an", "of", "and", "or", "in", "on", "for", "to", "is", "are", "what", "how", "who", "with", "by",
        "از", "و", "در", "به", "که", "را", "با", "این", "آن", "برای", "یک", "چه", "چی", "است", "هست", "می", "ها"}
AD_HOSTS = ("duckduckgo.com/y.js", "bing.com/aclick", "doubleclick.net", "googleadservices.com")


def is_persian(text):
    return bool(re.search(r"[\u0600-\u06FF]", text or ""))


def normalize(text):
    text = (text or "").lower()
    text = text.replace("ي", "ی").replace("ك", "ک").replace("ة", "ه").replace("\u200c", " ").replace("ـ", "")
    text = re.sub(r"[\u064B-\u065F]", "", text)  # Arabic diacritics
    return text


def terms(text):
    words = re.findall(r"[\w\u0600-\u06FF]+", normalize(text))
    return [word for word in words if word not in STOP and (len(word) > 1 or word.isdigit())]


def coverage(query_terms, result):
    if not query_terms:
        return 1.0
    haystack = normalize(result.get("title", "") + " " + result.get("snippet", "") + " " + unquote(result.get("url", "")))
    compact = haystack.replace(" ", "")
    hits = 0
    for term in query_terms:
        if len(term) >= 5 and term in compact:
            hits += 1  # "زندگینامه" matches "زندگی‌نامه" once the half-space is gone
            continue
        # prefix match covers simple inflections ("شهید" in "شهیدان", "build" in "building")
        if re.search(r"(?<![\w\u0600-\u06FF])" + re.escape(term[:max(3, len(term) - 2)] if len(term) > 5 else term), haystack):
            hits += 1
    return hits / len(query_terms)


def url_key(url):
    parts = urlparse(url)
    host = (parts.hostname or "").replace("www.", "").replace("m.", "", 1) if parts.hostname else ""
    return host + parts.path.rstrip("/").lower()


def is_front_page(url):
    parts = urlparse(url)
    path = parts.path.strip("/")
    return (not path or path.lower() in ("fa", "en", "persian", "index.html", "index.php", "home", "news")) and not parts.query


def fuse(query, lists):
    query_terms = list(dict.fromkeys(terms(query)))
    merged = {}
    for engine_results in lists:
        for rank, item in enumerate(engine_results, start=1):
            url = item.get("url", "")
            if not url.startswith("http") or any(ad in url for ad in AD_HOSTS):
                continue
            key = url_key(url)
            entry = merged.get(key)
            if entry is None:
                entry = dict(item)
                entry["rrf"] = 0.0
                merged[key] = entry
            elif len(item.get("snippet", "")) > len(entry.get("snippet", "")):
                entry["snippet"] = item["snippet"]
            entry["rrf"] += 1.0 / (RRF_K + rank)
    ranked = list(merged.values())
    for entry in ranked:
        entry["coverage"] = round(coverage(query_terms, entry), 3)
        entry["score"] = entry["rrf"] * (0.35 + entry["coverage"])
    ranked.sort(key=lambda entry: entry["score"], reverse=True)
    covered = [entry for entry in ranked if entry["coverage"] > 0]
    if len(covered) >= 3:
        ranked = covered
    # A site's front page (tasnimnews.com/) answers no particular question: keep it only when too little else came back.
    inner = [entry for entry in ranked if not is_front_page(entry.get("url", ""))]
    if len(inner) >= 3:
        ranked = inner
    for entry in ranked:
        entry.pop("rrf", None)
        entry.pop("score", None)
    return ranked


FILLER = {"لطفا", "لطفاً", "بگو", "بگید", "بگوید", "چقدر", "چنده", "چند", "کجاست", "میشه", "میخوام", "می‌خوام", "please", "tell", "me", "can", "you", "give", "find", "search"}


def simplify(query):
    """A long question often finds nothing; the key words alone usually do."""
    words = [word for word in terms(query) if word not in FILLER]
    return " ".join(words[:5]) if words else ""


async def search(query):
    import asyncio
    query = str(query or "").strip()
    if not query:
        raise RuntimeError("The search had no words. Send query with what to look for.")
    engines = []
    if config.SERPER_API_KEY:
        engines.append(serper)
    if config.TAVILY_API_KEY:
        engines.append(tavily)
    if config.SEARXNG_URL:
        engines.append(searxng)
    if config.SEARCH_API_KEY:
        engines.append(brave)
    if is_news(query):
        engines.append(google_news)
    engines.extend([duckduckgo, duckduckgo_lite, bing, yahoo, brave_page, mojeek, wikipedia])
    problems = []

    async def run(engine, text):
        if engine not in (serper, tavily, brave, searxng, gemini_search):
            # Search pages scraped without an API ignore or misread quotes, OR, site: and long lists of terms, and
            # answer with unrelated pages; plain key words work.
            text = plain_query(text) or text
        try:
            found = await asyncio.wait_for(engine(text), timeout=12)
            if not found:
                problems.append(engine.__name__ + ": no results")
            return found
        except Exception as problem:
            problems.append(engine.__name__ + ": " + (str(problem)[:80] or type(problem).__name__))
            return []

    results = []
    attempts = [query]
    short = simplify(query)
    if short and short != normalize(query).strip():
        attempts.append(short)
    unrelated = False
    for text in attempts:
        lists = await asyncio.gather(*(run(engine, text) for engine in engines))
        results = fuse(text, lists)
        if results and not off_topic(text, results):
            break
        if results:
            unrelated = True
            results = []
    if not results and gemini_key()[0]:
        # The scraped engines gave nothing about the query: ask Google through Gemini's search grounding.
        try:
            found = await asyncio.wait_for(gemini_search(plain_query(query) or query), timeout=50)
        except Exception as problem:
            found = []
            problems.append("gemini: " + (str(problem)[:80] or type(problem).__name__))
        if found:
            return found[:10]
    if results:
        return results[:10]
    if unrelated:
        raise RuntimeError("No relevant results: the search engines answered with pages that are not about \"" + query[:120] + "\". "
                           "Do not keep rephrasing the same search. Search once more at most, with 2 to 4 plain key words and no quotes, OR or site:; "
                           "or open a page you know with web_fetch; otherwise go on from what you already know and tell the user which parts come from your own knowledge.")
    advice = " Try again with 2 to 5 key words, or in English; or open a site you already know with web_fetch (for example a news or price site) instead of searching."
    raise RuntimeError("Search failed (" + ("; ".join(problems[:6]) or "no engine found anything") + ")." + advice)


OPERATORS = re.compile(r"\b(?:site|filetype|inurl|intitle|intext):\S+|\bOR\b|\bAND\b|[\"“”«»()]", re.I)


def plain_query(query):
    """A query without search operators, at most eight key words long."""
    text = OPERATORS.sub(" ", str(query or ""))
    words = [word for word in text.split() if word not in ("-", "|")]
    return " ".join(words[:8]).strip()


def off_topic(query, results):
    """True when not one of the top results mentions at least two of the query's key words (a quarter of a long query)."""
    wanted = list(dict.fromkeys(terms(plain_query(query) or query)))
    if len(wanted) < 3:
        return False
    # At least two of the key words (a quarter of a long query): a junk page shares one at most by chance, and
    # a good page on "PMBOK 7th edition principles domains" need not repeat every word of the query.
    need = max(2, -(-len(wanted) // 4)) / len(wanted)
    best = max(coverage(wanted, entry) for entry in results[:10])
    return best < need - 1e-9


def public_host(host):
    try:
        infos = socket.getaddrinfo(host, None)
    except socket.gaierror:
        return False
    for info in infos:
        address = ipaddress.ip_address(info[4][0].split("%")[0])
        if address.is_private or address.is_loopback or address.is_link_local or address.is_reserved or address.is_multicast or address.is_unspecified:
            return False
    return True


def page_text(page):
    title = ""
    found = re.search(r"<title[^>]*>(.*?)</title>", page, re.S | re.I)
    if found:
        title = clean(found.group(1))
    page = re.sub(r"(?is)<(script|style|noscript|svg|iframe|head)[^>]*>.*?</\1>", " ", page)
    page = re.sub(r"(?is)<a[^>]*href=\"(http[^\"]+)\"[^>]*>(.*?)</a>", r"\2 (\1)", page)
    page = re.sub(r"(?i)<br\s*/?>", "\n", page)
    page = re.sub(r"(?i)</(p|div|li|tr|h[1-6]|section|article|table)>", "\n", page)
    page = re.sub(r"(?i)<(td|th)[^>]*>", " | ", page)
    page = re.sub(r"(?i)<li[^>]*>", "\n- ", page)
    page = re.sub(r"(?i)<h([1-6])[^>]*>", "\n\n## ", page)
    page = re.sub(r"<[^>]+>", " ", page)
    page = html.unescape(page)
    lines = []
    for line in page.split("\n"):
        line = re.sub(r"[ \t ]+", " ", line).strip()
        if line:
            lines.append(line)
    return title, "\n".join(lines)


async def read_rendered(url):
    """A page that is empty without JavaScript, rendered by a reader service and returned as text."""
    if config.READER in ("off", "none", "0", ""):
        return ""
    headers = {"Accept": "text/plain", "User-Agent": AGENT}
    if config.JINA_API_KEY:
        headers["Authorization"] = "Bearer " + config.JINA_API_KEY
    async with httpx.AsyncClient(timeout=30, follow_redirects=True) as client:
        response = await client.get("https://r.jina.ai/" + url, headers=headers)
    if response.status_code != 200:
        return ""
    return response.text[:MAX_BYTES]


BLOCKED_STATUS = (401, 403, 429, 451, 503)


async def read_elsewhere(url, max_chars):
    """The page read through the reader service or the Internet Archive, or None."""
    try:
        rendered = await read_rendered(url)
    except Exception:
        rendered = ""
    body = rendered.split("Markdown Content:", 1)[-1].strip() if rendered else ""
    if len(body) > 400 and not re.search(r"\b(403|forbidden|access denied|something unexpected happened)\b", body[:600], re.I):
        found = re.search(r"^Title:\s*(.+)$", rendered, re.M)
        return {"url": url, "status": 200, "title": clean(found.group(1)) if found else url,
                "text": "[The site refused this server, so this was read through a reader service.]\n" + body[:max_chars]}
    try:
        async with httpx.AsyncClient(timeout=25, follow_redirects=True, headers={"User-Agent": AGENT}) as client:
            snap = await client.get("https://archive.org/wayback/available", params={"url": url})
            closest = ((snap.json().get("archived_snapshots") or {}).get("closest") or {}) if snap.status_code == 200 else {}
            if closest.get("available") and closest.get("url"):
                copy = await client.get(closest["url"].replace("/http", "id_/http", 1))
                if copy.status_code == 200:
                    title, text = page_text(copy.text[:MAX_BYTES])
                    if len(text) > 400:
                        when = closest.get("timestamp", "")[:8]
                        return {"url": url, "status": 200, "title": title or url,
                                "text": "[The site refused this server, so this is the Internet Archive copy from " + when + ".]\n" + text[:max_chars]}
    except Exception:
        pass
    return None


async def fetch(url, max_chars=20000):
    if not url.startswith("http"):
        url = "https://" + url
    parts = urlparse(url)
    if parts.scheme not in ["http", "https"] or not parts.hostname:
        raise ValueError("Only http and https links can be opened.")
    response = await get_public(url)
    if response.status_code in BLOCKED_STATUS:
        # The site refuses this server (a country block, a bot wall, a rate limit). A reader service fetches it
        # from elsewhere; failing that, the latest copy in the Internet Archive.
        other = await read_elsewhere(url, max_chars)
        if other is not None:
            return other
    kind = response.headers.get("content-type", "")
    raw = response.content[:MAX_BYTES]
    text = raw.decode(response.encoding or "utf-8", "replace")
    if "json" in kind or "text/plain" in kind or "csv" in kind or "xml" in kind and "html" not in kind:
        title = url
        body = text
    else:
        title, body = page_text(text)
        if len(body) < 600 and response.status_code < 400:
            # Built by JavaScript (prices, dashboards, many news sites): read it rendered instead.
            try:
                rendered = await read_rendered(str(response.url))
            except Exception:
                rendered = ""
            if len(rendered) > len(body) + 200:
                found = re.search(r"^Title:\s*(.+)$", rendered, re.M)
                title = clean(found.group(1)) if found else title
                body = rendered.split("Markdown Content:", 1)[-1].strip()
    if len(body) > max_chars:
        body = body[:max_chars] + "\n\n[page cut at " + str(max_chars) + " characters]"
    return {"url": str(response.url), "status": response.status_code, "title": title, "text": body}


def search_link(query):
    return "https://duckduckgo.com/?q=" + quote_plus(query)


# ---------------------------------------------------------------- deep research
DATE = re.compile(r"\b(20\d\d-\d\d-\d\d|(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\.? \d{1,2},? 20\d\d|\d{1,2} (?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]* 20\d\d|1[34]\d\d/\d{1,2}/\d{1,2})\b")
PER_HOST = 2
PASSAGE_CHARS = 2200


def variants(question, given=None):
    """The searches to run: the ones the model wrote, or the question plus its key words."""
    found = []
    for item in (given or []):
        text = str(item or "").strip()
        if text and text not in found:
            found.append(text)
    if not found:
        found.append(question.strip())
        short = simplify(question)
        if short and short not in found:
            found.append(short)
    return found[:10]


def passages(text, wanted, limit=PASSAGE_CHARS):
    """The parts of a page that talk about the question: paragraphs ranked by how many question words they hold,
    kept in page order, up to `limit` characters."""
    paragraphs = [item.strip() for item in re.split(r"\n\s*\n|\n(?=## )", text) if len(item.strip()) > 40]
    if not paragraphs:
        paragraphs = [line for line in text.split("\n") if len(line.strip()) > 40]
    scored = []
    for index, item in enumerate(paragraphs):
        hay = normalize(item)
        hits = sum(1 for word in wanted if word in hay)
        numbers = len(re.findall(r"\d", item)) > 3
        scored.append((hits + (0.5 if numbers and hits else 0), index, item))
    best = sorted(scored, key=lambda entry: (-entry[0], entry[1]))
    kept, size = [], 0
    for score, index, item in best:
        if score <= 0:
            break
        piece = item[:900]
        if size + len(piece) > limit:
            continue
        kept.append((index, piece))
        size += len(piece)
    return "\n".join(piece for _, piece in sorted(kept))


async def research(question, queries=None, read=8, focus=""):
    """Many searches at once, the best distinct sources read in parallel, the relevant passages of each kept.
    Returns {"sources": [{n, title, url, date, text}], "searched": [...], "failed": [...]}."""
    import asyncio
    searches = variants(question, queries)
    read = max(3, min(int(read or 8), 15))
    gate = asyncio.Semaphore(5)

    async def one(query):
        async with gate:
            try:
                return await search(query)
            except Exception:
                return []
    lists = await asyncio.gather(*(one(query) for query in searches))
    seen, order = {}, []
    for results in lists:
        for rank, item in enumerate(results):
            key = url_key(item["url"])
            if key not in seen:
                seen[key] = {"item": item, "score": 0.0}
                order.append(key)
            seen[key]["score"] += 1.0 / (6 + rank)
    ranked = sorted(order, key=lambda key: -seen[key]["score"])
    picked, hosts = [], {}
    for key in ranked:
        host = (urlparse(seen[key]["item"]["url"]).hostname or "").replace("www.", "")
        if hosts.get(host, 0) >= PER_HOST:
            continue
        hosts[host] = hosts.get(host, 0) + 1
        picked.append(seen[key]["item"])
        if len(picked) >= read + 4:
            break
    wanted = list(dict.fromkeys(terms(question + " " + (focus or "") + " " + " ".join(searches))))

    async def read_one(item):
        async with gate:
            try:
                page = await asyncio.wait_for(fetch(item["url"], 60000), timeout=20)
            except Exception as problem:
                return item, None, str(problem)[:100] or type(problem).__name__
        body = page.get("text") or ""
        if len(body) < 300:
            return item, None, "almost no text (the page may need JavaScript)"
        return item, page, ""
    pages = await asyncio.gather(*(read_one(item) for item in picked))
    sources, failed = [], []
    for item, page, problem in pages:
        if page is None:
            failed.append({"url": item["url"], "why": problem})
            continue
        if len(sources) >= read:
            break
        text = passages(page["text"], wanted)
        if not text.strip():
            failed.append({"url": item["url"], "why": "nothing about the question"})
            continue
        found = DATE.search(page["text"][:6000])
        sources.append({"n": len(sources) + 1, "title": page.get("title") or item.get("title") or page["url"], "url": page["url"],
                        "date": found.group(1) if found else "", "text": text})
    return {"sources": sources, "searched": searches, "failed": failed[:8]}
