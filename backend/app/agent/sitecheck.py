"""Opens the site the agent built in a real browser, at desktop and phone width, and reports what a person would see
is broken. The code verifier only knows that the build passed and the port answers; a page can do both and still
be blank, unreadable or broken.

Checks (each is a measurement, not a judgement):
- HTTP error or load failure; uncaught JavaScript errors; same-site files that answer 4xx/5xx
- blank page: almost no visible text and no picture or canvas
- broken pictures: loaded with natural width 0
- covered text: the element at the centre of a visible text box is neither the box nor inside it
- unreadable text: WCAG contrast ratio of text colour to the nearest solid background below MIN_CONTRAST
- phone layout: page wider than the 390 px screen
- unstyled page: elements carry utility classes (flex, grid, p-4, rounded-xl, gap-6...) whose computed style shows they
  do nothing, the sign of a stylesheet that never loads its framework (a Persian shop lost `@import "tailwindcss"`
  and looked like raw HTML for 300 steps)
- empty picture boxes: large boxes with a background but no picture, text or icon in them (product cards whose image
  was never made)
- right-to-left: Persian/Arabic/Hebrew text on a page without dir="rtl"

Copied into the sandbox and run there with `python3 sitecheck.py URL...`; prints one JSON line."""

import json
import re
import sys

MIN_CONTRAST = 2.0
COVERED_SHARE = 0.10
COVERED_MIN = 3
WIDTHS = (1280, 390)


def channel(value):
    value = value / 255
    return value / 12.92 if value <= 0.03928 else ((value + 0.055) / 1.055) ** 2.4


def luminance(rgb):
    return 0.2126 * channel(rgb[0]) + 0.7152 * channel(rgb[1]) + 0.0722 * channel(rgb[2])


def contrast(a, b):
    """WCAG 2 contrast ratio, 1 (same colour) to 21 (black on white)."""
    high, low = sorted((luminance(a), luminance(b)), reverse=True)
    return (high + 0.05) / (low + 0.05)


AUDIT = r"""
() => {
  const parse = c => { const m = c.match(/rgba?\(([^)]+)\)/); if (!m) return null; const p = m[1].split(',').map(s => parseFloat(s)); return {r: p[0], g: p[1], b: p[2], a: p.length > 3 ? p[3] : 1}; };
  const vis = el => { const s = getComputedStyle(el); if (s.visibility === 'hidden' || s.display === 'none' || parseFloat(s.opacity) === 0) return false; const r = el.getBoundingClientRect(); return r.width > 1 && r.height > 1; };
  const background = el => { for (let n = el; n && n.nodeType === 1; n = n.parentElement) { const s = getComputedStyle(n); if (s.backgroundImage && s.backgroundImage !== 'none') return null; const c = parse(s.backgroundColor); if (c && c.a >= 0.95) return c; } return {r: 255, g: 255, b: 255, a: 1}; };
  const own = el => Array.from(el.childNodes).filter(n => n.nodeType === 3).map(n => n.textContent).join('').trim();
  const texts = Array.from(document.body ? document.body.querySelectorAll('*') : []).filter(el => own(el).length >= 2 && vis(el) && !['SCRIPT','STYLE','NOSCRIPT','OPTION'].includes(el.tagName));
  const W = innerWidth, H = innerHeight;
  let covered = [], checked = 0, colors = [];
  for (const el of texts) {
    const r = el.getBoundingClientRect();
    const x = r.left + r.width / 2, y = r.top + r.height / 2;
    if (x >= 0 && y >= 0 && x < W && y < H) {
      checked++;
      const top = document.elementFromPoint(x, y);
      if (top && top !== el && !el.contains(top) && !top.contains(el)) covered.push(own(el).slice(0, 40));
    }
    const bg = background(el), fg = parse(getComputedStyle(el).color);
    if (bg && fg && fg.a > 0.5 && colors.length < 400) colors.push({text: own(el).slice(0, 40), fg: [fg.r, fg.g, fg.b], bg: [bg.r, bg.g, bg.b]});
  }
  const images = Array.from(document.images).filter(i => i.complete && i.naturalWidth === 0 && vis(i)).map(i => (i.getAttribute('src') || '').slice(0, 80));
  const media = document.querySelectorAll('img, canvas, svg, video').length;
  const words = (document.body ? document.body.innerText : '').trim().length;
  const wide = document.scrollingElement ? document.scrollingElement.scrollWidth : 0;
  const pick = sel => Array.from(document.querySelectorAll(sel)).filter(vis);
  const head = pick('header, [role=banner], body > nav, #root > nav, #app > nav')[0];
  const foot = pick('footer, [role=contentinfo]').slice(-1)[0];
  let gap = null;
  if (head && foot && !head.contains(foot) && !foot.contains(head)) gap = Math.round(foot.getBoundingClientRect().top - head.getBoundingClientRect().bottom);
  const links = Array.from(new Set(Array.from(document.querySelectorAll('a[href]')).map(a => a.getAttribute('href')).filter(h => h && h.startsWith('/') && !h.startsWith('//') && !h.startsWith('/api') && !/\.(png|jpe?g|svg|pdf|zip)$/i.test(h)))).slice(0, 40);
  const TESTS = [
    [/^(flex|inline-flex)$/, s => s.display.includes('flex')],
    [/^(grid|inline-grid)$/, s => s.display.includes('grid')],
    [/^hidden$/, s => s.display === 'none'],
    [/^rounded(-(sm|md|lg|xl|2xl|3xl|full))?$/, s => parseFloat(s.borderTopLeftRadius) > 0],
    [/^p[xytrblse]?-([1-9]\d*)$/, s => ['paddingTop','paddingRight','paddingBottom','paddingLeft'].some(k => parseFloat(s[k]) > 0)],
    [/^gap(-[xy])?-([1-9]\d*)$/, s => (parseFloat(s.columnGap) || 0) > 0 || (parseFloat(s.rowGap) || 0) > 0],
    [/^shadow(-(sm|md|lg|xl|2xl))?$/, s => s.boxShadow && s.boxShadow !== 'none'],
    [/^font-(bold|semibold|medium|extrabold|black)$/, s => parseInt(s.fontWeight) >= 500],
  ];
  let tried = 0, worked = 0;
  const sample = [];
  for (const el of Array.from(document.querySelectorAll('[class]')).slice(0, 2500)) {
    const names = (typeof el.className === 'string' ? el.className : (el.getAttribute('class') || '')).split(/\s+/).filter(n => n && !n.includes(':'));
    if (!names.length) continue;
    const s = getComputedStyle(el);
    for (const n of names) {
      const test = TESTS.find(t => t[0].test(n));
      if (!test) continue;
      tried++;
      if (test[1](s)) worked++; else if (sample.length < 6) sample.push(n);
      break;
    }
  }
  const page = parse(getComputedStyle(document.body).backgroundColor) || {r: 255, g: 255, b: 255};
  const emptyBoxes = Array.from(document.querySelectorAll('div, figure, a, span')).filter(el => {
    if (!vis(el)) return false;
    const r = el.getBoundingClientRect();
    if (r.width < 120 || r.height < 120 || r.width > W * 0.9) return false;
    if ((el.innerText || '').trim().length > 0) return false;
    if (el.querySelector('img, svg, canvas, video, picture, iframe, input, textarea, select')) return false;
    const st = getComputedStyle(el);
    if (st.backgroundImage && st.backgroundImage !== 'none') return false;
    const c = parse(st.backgroundColor);
    return c && c.a > 0.5 && (Math.abs(c.r - page.r) + Math.abs(c.g - page.g) + Math.abs(c.b - page.b)) > 6;
  });
  const empties = emptyBoxes.filter(el => !emptyBoxes.some(other => other !== el && el.contains(other))).length;
  const blankSrc = Array.from(document.images).filter(i => vis(i) && !(i.getAttribute('src') || '').trim() && !i.srcset).length;
  const sample_text = (document.body ? document.body.innerText : '').slice(0, 4000);
  const rtlChars = (sample_text.match(/[\u0590-\u05FF\u0600-\u06FF]/g) || []).length;
  const latinChars = (sample_text.match(/[A-Za-z]/g) || []).length;
  const dir = (document.documentElement.getAttribute('dir') || (document.body && document.body.getAttribute('dir')) || getComputedStyle(document.body || document.documentElement).direction || '').toLowerCase();
  const lang = (document.documentElement.getAttribute('lang') || '').toLowerCase();
  const plainButtons = Array.from(document.querySelectorAll('button, input[type=submit], input[type=button]')).filter(vis).filter(b => {
    const st = getComputedStyle(b);
    return st.backgroundColor === 'rgb(239, 239, 239)' || st.borderTopStyle === 'outset' || (st.appearance && st.appearance !== 'none' && st.appearance !== 'auto' ? false : st.backgroundColor === 'rgb(240, 240, 240)');
  }).length;
  const hugeImages = Array.from(document.images).filter(vis).filter(i => { const r = i.getBoundingClientRect(); return r.width > W * 0.6 && r.height > 420; }).length;
  return {covered, checked, colors, images, media, words, wide, width: W, height: H, gap, links, plainButtons, hugeImages,
          utility: {tried, worked, sample}, empties, blankSrc, rtlChars, latinChars, dir, lang};
}
"""


def judge(width, data):
    """Turns one page measurement into problem sentences."""
    where = "at " + str(width) + " px: "
    found = []
    if data["words"] < 20 and data["media"] == 0:
        found.append(where + "the page is blank (" + str(data["words"]) + " characters of text, no pictures).")
    if data["images"]:
        found.append(where + str(len(data["images"])) + " picture(s) failed to load: " + ", ".join(data["images"][:5]))
    covered = data["covered"]
    if len(covered) >= COVERED_MIN and len(covered) >= COVERED_SHARE * max(1, data["checked"]):
        found.append(where + str(len(covered)) + " of " + str(data["checked"]) + " text blocks on screen are covered by another element, e.g. \"" + "\", \"".join(covered[:3]) + "\". Check z-index, position:absolute/fixed overlays and negative margins.")
    bad = []
    for item in data["colors"]:
        ratio = contrast(item["fg"], item["bg"])
        if ratio < MIN_CONTRAST:
            bad.append((round(ratio, 2), item["text"]))
    if bad:
        bad.sort()
        found.append(where + str(len(bad)) + " text block(s) are almost invisible against their background (contrast " + str(bad[0][0]) + ":1, readable text needs at least 4.5:1), e.g. \"" + bad[0][1] + "\".")
    utility = data.get("utility") or {}
    tried, worked = utility.get("tried", 0), utility.get("worked", 0)
    if tried >= 8 and worked < 0.4 * tried:
        found.append(where + "the page is unstyled: " + str(tried - worked) + " of " + str(tried) + " utility classes have no effect (e.g. " + ", ".join(utility.get("sample") or []) + "), so the layout falls back to plain stacked HTML. The CSS framework is not loading. For Tailwind 4 the main stylesheet (src/index.css) must start with @import \"tailwindcss\"; and main.jsx must import it; @tailwind base/components/utilities is Tailwind 3 syntax and does nothing in Tailwind 4. Fix that before any visual tweak.")
    if data.get("plainButtons", 0) >= 2:
        found.append(where + str(data["plainButtons"]) + " buttons still have the browser's default grey look, so they are not styled. Give every button the site's button style (colour, padding, radius, hover).")
    if width >= 1000 and data.get("hugeImages", 0) >= 2:
        found.append(where + str(data["hugeImages"]) + " pictures are each wider than 60% of the screen and taller than 420 px. On a shop or listing page that means the product grid is not working: cards should sit side by side with images in a fixed aspect ratio (for example aspect-square object-cover).")
    if data.get("empties", 0) >= 2:
        found.append(where + str(data["empties"]) + " large empty boxes (a coloured box with no picture, icon or text), usually product or card images that were never made or whose path is wrong. Give every product a real image (generate_image or a file that exists) and check the paths.")
    if data.get("blankSrc", 0):
        found.append(where + str(data["blankSrc"]) + " <img> element(s) have an empty src, so they show nothing. Give them real images.")
    if data.get("rtlChars", 0) > 40 and data.get("rtlChars", 0) > data.get("latinChars", 0) and data.get("dir") != "rtl":
        found.append(where + "the text is mostly Persian/Arabic/Hebrew but the page is not right-to-left (dir is \"" + str(data.get("dir") or "unset") + "\", lang \"" + str(data.get("lang") or "unset") + "\"). Set <html lang=\"fa\" dir=\"rtl\"> (or ar/he) in index.html and use logical spacing (ms-/me-/ps-/pe-/text-start).")
    gap = data.get("gap")
    if gap is not None and gap < 0.2 * data.get("height", 800):
        found.append(where + "the main content is missing or collapsed: the footer starts " + str(gap) + " px below the header. The page body between them is empty, so header and footer touch. Check that the route renders its page component inside the layout (React Router <Outlet/>), and that the main area has content or min-height: calc(100vh - header - footer).")
    if width < 600 and data["wide"] > data["width"] + 2:
        found.append(where + "the page is " + str(data["wide"]) + " px wide on a " + str(data["width"]) + " px phone screen, so it scrolls sideways. Find the element wider than the screen.")
    return found


ACTION_WORDS = r"add to cart|add to bag|buy|افزودن|اضافه|سبد|خرید|علاقه|wishlist|favorite|like|filter|فیلتر|sort|مرتب|subscribe|عضویت|more|بیشتر"
MAX_CLICKS = 6


def interact(page, host):
    """Uses the page the way a visitor would: clicks the shop's buttons (add to cart, wishlist, filter...) and types
    into the search box, and reports a click that breaks: an HTTP error from the site's own API, a JavaScript
    error, or a search box that is on the page but cannot be seen. Looking at a page proves nothing about it working."""
    from urllib.parse import urlparse
    found = []
    failures = []
    errors = []
    page.on("response", lambda r: failures.append(str(r.status) + " " + r.request.method + " " + urlparse(r.url).path) if r.status >= 400 and urlparse(r.url).netloc == host else None)
    page.on("pageerror", lambda e: errors.append(str(e)[:160]))
    search = page.locator("input[type=search], input[placeholder*='جستجو'], input[placeholder*='Search' i], input[name*='search' i], input[aria-label*='search' i]")
    try:
        if search.count() > 0:
            box = search.first
            if not box.is_visible():
                page.set_viewport_size({"width": 1280, "height": 800})
                if not box.is_visible():
                    found.append("there is a search box on the page but it is hidden (display, size, overflow or z-index), so visitors cannot search. Make it visible in the header.")
            else:
                start = page.url
                box.fill("a")
                box.press("Enter")
                page.wait_for_timeout(700)
                if failures:
                    found.append("searching made the site answer " + failures[-1] + ". Fix the search route or the request.")
                    failures.clear()
                if page.url != start:
                    page.go_back(wait_until="networkidle", timeout=8000)
    except Exception:
        pass
    buttons = page.locator("button, [role=button]").filter(has_text=re.compile(ACTION_WORDS, re.I))
    clicked = 0
    try:
        total = min(buttons.count(), 30)
    except Exception:
        total = 0
    for index in range(total):
        if clicked >= MAX_CLICKS:
            break
        button = buttons.nth(index)
        try:
            if not button.is_visible() or not button.is_enabled():
                continue
            label = (button.inner_text(timeout=1000) or "").strip().replace("\n", " ")[:40]
            before = len(failures), len(errors)
            start = page.url
            button.click(timeout=3000)
            page.wait_for_timeout(900)
            clicked = clicked + 1
            if len(failures) > before[0]:
                found.append("clicking \"" + label + "\" made the site answer " + failures[-1] + ", so that button does not work. Read the route's parameters and the request body, make them match, and test the click again.")
            if len(errors) > before[1]:
                found.append("clicking \"" + label + "\" throws a JavaScript error: " + errors[-1])
            if page.url != start:
                page.go_back(wait_until="networkidle", timeout=8000)
        except Exception:
            continue
    return found[:5]


def check(url, player):
    from urllib.parse import urlparse
    problems = []
    browser = player.chromium.launch(args=["--no-sandbox", "--disable-dev-shm-usage"])
    host = urlparse(url).netloc
    try:
        for width in WIDTHS:
            page = browser.new_page(viewport={"width": width, "height": 844 if width < 600 else 800})
            errors = []
            failed = []
            page.on("pageerror", lambda error: errors.append(str(error)[:200]))
            page.on("response", lambda response: failed.append(str(response.status) + " " + response.url[:120]) if response.status >= 400 and urlparse(response.url).netloc == host else None)
            try:
                response = page.goto(url, wait_until="networkidle", timeout=30000)
                if response is not None and response.status >= 400:
                    problems.append(url + " answers HTTP " + str(response.status) + ".")
                    page.close()
                    break
            except Exception as problem:
                problems.append(url + " did not load: " + str(problem)[:200])
                page.close()
                break
            page.wait_for_timeout(600)
            data = page.evaluate(AUDIT)
            seen_errors, seen_failed = list(errors), list(failed)
            if width == WIDTHS[0] and not url.startswith("file:"):
                try:
                    problems.extend(url + " " + item for item in interact(page, host))
                except Exception:
                    pass
            page.close()
            if width == WIDTHS[0]:
                if seen_errors:
                    problems.append("JavaScript error on " + url + ": " + seen_errors[0])
                if seen_failed:
                    problems.append("Files of " + url + " are missing: " + "; ".join(seen_failed[:4]))
            problems.extend(url + " " + item for item in judge(width, data))
            if width == WIDTHS[0]:
                problems.extend(check_links(browser, url, data.get("links") or [], width))
    finally:
        browser.close()
    return problems


MAX_LINKS = 8


def check_links(browser, url, links, width):
    """Opens the site's own pages linked from the first page (login, signup, products...) and judges each one.
    A site is more than its home page: a route that renders nothing between header and footer is a common bug."""
    from urllib.parse import urljoin, urlparse
    found = []
    seen = {urlparse(url).path or "/"}
    for href in links:
        target = urljoin(url, href)
        path = urlparse(target).path or "/"
        if path in seen:
            continue
        seen.add(path)
        if len(seen) > MAX_LINKS + 1:
            break
        page = browser.new_page(viewport={"width": width, "height": 800})
        errors = []
        page.on("pageerror", lambda error: errors.append(str(error)[:200]))
        try:
            response = page.goto(target, wait_until="networkidle", timeout=20000)
            if response is not None and response.status >= 400:
                found.append(target + " answers HTTP " + str(response.status) + " (linked from the home page).")
                continue
            page.wait_for_timeout(400)
            data = page.evaluate(AUDIT)
        except Exception as problem:
            found.append(target + " did not load: " + str(problem)[:160])
            continue
        finally:
            page.close()
        if errors:
            found.append("JavaScript error on " + target + ": " + errors[0])
        found.extend(target + " " + item for item in judge(width, data))
    return found


def main(urls):
    from playwright.sync_api import sync_playwright
    report = {}
    with sync_playwright() as player:
        for url in urls:
            try:
                report[url] = check(url, player)
            except Exception as problem:
                report[url] = ["Could not check " + url + ": " + type(problem).__name__ + ": " + str(problem)[:160]]
    return report


if __name__ == "__main__":
    print(json.dumps(main(sys.argv[1:]), ensure_ascii=False))
