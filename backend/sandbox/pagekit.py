"""pagekit: designed PDF and Word documents from Markdown (or HTML), with Persian and Arabic set right to left.

    python3 /opt/forkwise/pagekit.py pdf report.md report.pdf --title "..." [--subtitle ".."] [--author ".."]
            [--date ".."] [--theme ocean|ivory|forest|sunset|graphite] [--toc] [--no-cover] [--landscape]
    python3 /opt/forkwise/pagekit.py docx report.md report.docx [--title "..."]
    python3 /opt/forkwise/pagekit.py html report.md report.html [--title "..."]   # the same design as a web page
    python3 /opt/forkwise/pagekit.py check report.pdf                              # pages, fonts, empty pages
    python3 /opt/forkwise/pagekit.py example > report.md                           # every block it understands

The PDF is printed by Chromium, so Persian letters join and run right to left exactly as in a browser (reportlab
and LaTeX without the right fonts print them broken or in boxes). Markdown extras:
    ::: note | tip | warning | key        a coloured callout box             (close with :::)
    ::: cards                             each ### heading inside becomes a card in a grid
    ::: columns                           two columns side by side
    ```chart                              {"type": "bar|hbar|donut", "labels": [...], "values": [...], "title": ".."}
"""
import html
import json
import os
import re
import subprocess
import sys
import tempfile

THEMES = {
    "ocean": {"accent": "#1D4ED8", "accent2": "#0EA5E9", "ink": "#0B2545", "muted": "#4A6380", "soft": "#EEF4FF", "line": "#D6E4F5", "cover": "linear-gradient(135deg,#0B2545 0%,#1D4ED8 70%,#0EA5E9 100%)"},
    "ivory": {"accent": "#B45309", "accent2": "#0F766E", "ink": "#1C1917", "muted": "#78716C", "soft": "#FBF6EE", "line": "#E7E5E4", "cover": "linear-gradient(135deg,#292524 0%,#78350F 70%,#B45309 100%)"},
    "forest": {"accent": "#047857", "accent2": "#CA8A04", "ink": "#0F1F1A", "muted": "#4B635B", "soft": "#ECFDF5", "line": "#D1E7DD", "cover": "linear-gradient(135deg,#0F1F1A 0%,#065F46 70%,#047857 100%)"},
    "sunset": {"accent": "#E4572E", "accent2": "#7C3AED", "ink": "#2B1B17", "muted": "#8A6A60", "soft": "#FFF3EC", "line": "#F3DDD3", "cover": "linear-gradient(135deg,#3B0D2C 0%,#9F1239 60%,#E4572E 100%)"},
    "graphite": {"accent": "#111111", "accent2": "#F97316", "ink": "#111111", "muted": "#555555", "soft": "#F4F4F5", "line": "#E4E4E7", "cover": "linear-gradient(135deg,#0A0A0A 0%,#262626 70%,#404040 100%)"},
}
RTL_LETTERS = re.compile(r"[؀-ۿ֐-׿]")


def is_rtl(text):
    plain = re.sub(r"<[^>]+>|```.*?```|https?://\S+", " ", text, flags=re.S)
    return len(RTL_LETTERS.findall(plain)) > len(re.findall(r"[A-Za-z]", plain)) * 0.5


def esc(text):
    return html.escape(str(text or ""))


# ---------------------------------------------------------------- charts as inline SVG
def chart_svg(spec, theme, rtl):
    labels = [str(item) for item in spec.get("labels") or []]
    values = [float(item) for item in spec.get("values") or []]
    kind = str(spec.get("type") or "bar")
    palette = [theme["accent"], theme["accent2"], "#64748B", "#94A3B8", "#CBD5E1", "#0F766E", "#B45309"]
    title = "<div class='chart-title'>" + esc(spec.get("title")) + "</div>" if spec.get("title") else ""
    if not values:
        return ""
    if kind in ("donut", "pie"):
        total = sum(values) or 1
        parts, legend, angle = [], [], -90.0
        import math
        for index, value in enumerate(values):
            sweep = 360.0 * value / total
            start, end = math.radians(angle), math.radians(angle + sweep)
            large = 1 if sweep > 180 else 0
            x1, y1 = 120 + 90 * math.cos(start), 120 + 90 * math.sin(start)
            x2, y2 = 120 + 90 * math.cos(end), 120 + 90 * math.sin(end)
            color = palette[index % len(palette)]
            parts.append("<path d='M%.1f %.1f A90 90 0 %d 1 %.1f %.1f' stroke='%s' stroke-width='38' fill='none'/>" % (x1, y1, large, x2, y2, color))
            legend.append("<div class='legend-row'><span style='background:%s'></span>%s · %s%%</div>" % (color, esc(labels[index] if index < len(labels) else ""), fmt(100 * value / total)))
            angle += sweep
        svg = "<svg viewBox='0 0 240 240' width='220' height='220'>" + "".join(parts) + "</svg>"
        return "<figure class='chart donut'>" + title + "<div class='donut-body'>" + svg + "<div class='legend'>" + "".join(legend) + "</div></div></figure>"
    top = max(values) or 1
    rows = []
    for index, value in enumerate(values):
        width = max(2.0, 100.0 * value / top)
        rows.append("<div class='bar-row'><div class='bar-label'>%s</div><div class='bar-track'><div class='bar' style='width:%.1f%%;background:%s'></div></div><div class='bar-value'>%s</div></div>"
                    % (esc(labels[index] if index < len(labels) else ""), width, palette[0] if kind != "hbar" else palette[index % 2], fmt(value)))
    return "<figure class='chart bars'>" + title + "".join(rows) + "</figure>"


def fmt(value):
    return str(int(value)) if float(value).is_integer() else ("%.1f" % value)


# ---------------------------------------------------------------- markdown to the document body
def markdown_body(text, theme, rtl):
    charts = []

    def keep_chart(found):
        try:
            charts.append(chart_svg(json.loads(found.group(1)), theme, rtl))
        except ValueError as error:
            charts.append("<p class='problem'>chart: " + esc(str(error)) + "</p>")
        return "\n\nFWCHARTSLOT" + str(len(charts) - 1) + "\n\n"

    text = re.sub(r"```chart\s*\n(.*?)\n```", keep_chart, text, flags=re.S)
    done = subprocess.run(["pandoc", "-f", "markdown+pipe_tables+fenced_divs+bracketed_spans+smart", "-t", "html5", "--wrap=none"],
                          input=text.encode("utf-8"), capture_output=True, timeout=120)
    if done.returncode != 0:
        raise SystemExit("pandoc could not read the Markdown: " + done.stderr.decode("utf-8", "replace")[:400])
    body = done.stdout.decode("utf-8")
    body = re.sub(r"<p>FWCHARTSLOT(\d+)</p>", lambda m: charts[int(m.group(1))], body)
    return body


def headings(body):
    """Ids on h2/h3 (pandoc makes them) and the table of contents built from them."""
    items = []
    for level, ident, inner in re.findall(r"<h([23]) id=\"([^\"]+)\"[^>]*>(.*?)</h\1>", body, re.S):
        items.append("<li class='toc-%s'><a href='#%s'>%s</a></li>" % (level, ident, re.sub(r"<[^>]+>", "", inner)))
    return "<nav class='toc'><div class='toc-title'>%s</div><ol>%s</ol></nav>" % ("{toc}", "".join(items)) if items else ""


CSS = """
@page { size: A4 {orient}; }
* { box-sizing: border-box; }
html { -webkit-print-color-adjust: exact; print-color-adjust: exact; }
body { font-family: {font}; color: {ink}; font-size: 11.5pt; line-height: 1.85; margin: 0; text-align: start; }
.page-body { padding: 0; }
h1, h2, h3, h4 { font-weight: 800; line-height: 1.35; color: {ink}; break-after: avoid; }
h1 { font-size: 24pt; margin: 0 0 10pt; }
h2 { font-size: 17pt; margin: 26pt 0 10pt; padding-bottom: 6pt; border-bottom: 2px solid {line}; position: relative; }
h2::before { content: ""; position: absolute; inset-inline-start: 0; bottom: -2px; width: 56px; height: 2px; background: {accent}; }
h3 { font-size: 13.5pt; margin: 18pt 0 6pt; color: {accent}; }
h4 { font-size: 12pt; margin: 14pt 0 4pt; }
p { margin: 0 0 9pt; text-align: justify; }
a { color: {accent}; text-decoration: none; }
strong { color: {ink}; }
ul, ol { margin: 0 0 10pt; padding-inline-start: 20pt; }
li { margin: 3pt 0; }
li::marker { color: {accent}; }
blockquote { margin: 14pt 0; padding: 10pt 16pt; border-inline-start: 4px solid {accent}; background: {soft}; border-radius: 6px; color: {muted}; font-style: normal; }
code { font-family: "JetBrains Mono", "DejaVu Sans Mono", monospace; font-size: 9.5pt; background: {soft}; padding: 1px 5px; border-radius: 4px; direction: ltr; unicode-bidi: embed; }
pre { background: #0F172A; color: #E2E8F0; padding: 12pt; border-radius: 8px; overflow: hidden; white-space: pre-wrap; direction: ltr; text-align: left; break-inside: avoid; }
pre code { background: none; color: inherit; padding: 0; }
table { width: 100%; border-collapse: separate; border-spacing: 0; margin: 12pt 0 16pt; font-size: 10.5pt; break-inside: auto; border: 1px solid {line}; border-radius: 8px; overflow: hidden; }
thead th { background: {accent}; color: #fff; font-weight: 700; }
th, td { padding: 7pt 10pt; text-align: start; vertical-align: top; border-bottom: 1px solid {line}; }
tbody tr:nth-child(even) td { background: {soft}; }
tbody tr:last-child td { border-bottom: 0; }
tr { break-inside: avoid; }
img { max-width: 100%; border-radius: 8px; }
figure { margin: 14pt 0; break-inside: avoid; }
figcaption { font-size: 9.5pt; color: {muted}; text-align: center; margin-top: 4pt; }
hr { border: 0; border-top: 1px solid {line}; margin: 18pt 0; }
.note, .tip, .warning, .key { margin: 14pt 0; padding: 11pt 16pt; border-radius: 8px; break-inside: avoid; border-inline-start: 5px solid; }
.note { background: {soft}; border-color: {accent}; }
.tip { background: #ECFDF5; border-color: #059669; }
.warning { background: #FFF7ED; border-color: #EA580C; }
.key { background: {ink}; color: #F8FAFC; border-color: {accent2}; }
.key strong, .key h3, .key h4 { color: #fff; }
.note > :last-child, .tip > :last-child, .warning > :last-child, .key > :last-child { margin-bottom: 0; }
.cards { display: grid; grid-template-columns: repeat(2, 1fr); gap: 10pt; margin: 14pt 0; }
.cards > div, .cards > section { break-inside: avoid; }
.cards h3 { margin: 0 0 4pt; font-size: 12pt; color: {ink}; }
.card { border: 1px solid {line}; border-top: 3px solid {accent}; border-radius: 8px; padding: 10pt 12pt; background: #fff; break-inside: avoid; }
.card p { margin: 0; font-size: 10.5pt; color: {muted}; text-align: start; }
.columns { display: grid; grid-template-columns: 1fr 1fr; gap: 16pt; }
.chart { border: 1px solid {line}; border-radius: 10px; padding: 12pt 14pt; }
.chart-title { font-weight: 800; margin-bottom: 8pt; }
.bar-row { display: grid; grid-template-columns: 30% 1fr 3.2em; align-items: center; gap: 8pt; margin: 5pt 0; font-size: 10pt; }
.bar-track { background: {soft}; border-radius: 99px; height: 12pt; overflow: hidden; }
.bar { height: 100%; border-radius: 99px; }
.bar-value { font-weight: 700; color: {muted}; }
.donut-body { display: flex; align-items: center; gap: 18pt; }
.legend-row { display: flex; align-items: center; gap: 6pt; font-size: 10pt; margin: 3pt 0; }
.legend-row span { width: 10pt; height: 10pt; border-radius: 3px; display: inline-block; }
.cover { height: 297mm; width: 210mm; background: {cover}; color: #fff; padding: 34mm 22mm; position: relative; overflow: hidden; break-after: page; display: flex; flex-direction: column; justify-content: flex-end; }
.cover.landscape { height: 210mm; width: 297mm; }
.cover::before { content: ""; position: absolute; width: 150mm; height: 150mm; border-radius: 50%; background: rgba(255,255,255,.07); top: -40mm; inset-inline-end: -45mm; }
.cover::after { content: ""; position: absolute; width: 70mm; height: 70mm; border-radius: 50%; background: rgba(255,255,255,.08); top: 70mm; inset-inline-end: 40mm; }
.cover .kicker { font-size: 12pt; letter-spacing: .08em; opacity: .85; margin-bottom: 10mm; font-weight: 700; }
.cover h1 { color: #fff; font-size: 34pt; line-height: 1.3; margin: 0 0 8mm; max-width: 150mm; }
.cover .subtitle { font-size: 15pt; opacity: .9; max-width: 150mm; line-height: 1.7; }
.cover .meta { margin-top: 22mm; padding-top: 6mm; border-top: 1px solid rgba(255,255,255,.35); font-size: 11pt; opacity: .9; display: flex; gap: 14mm; }
.toc { break-after: page; padding-top: 6mm; }
.toc-title { font-size: 20pt; font-weight: 800; margin-bottom: 8mm; color: {ink}; }
.toc ol { list-style: none; padding: 0; margin: 0; counter-reset: toc; }
.toc li { border-bottom: 1px dashed {line}; padding: 5pt 0; }
.toc li.toc-2 { font-weight: 700; counter-increment: toc; }
.toc li.toc-2::before { content: counter(toc) "."; color: {accent}; margin-inline-end: 8pt; font-weight: 800; }
.toc li.toc-3 { padding-inline-start: 22pt; font-size: 10.5pt; color: {muted}; }
.toc a { color: inherit; }
.problem { color: #B91C1C; }
"""


def page(body, options, rtl, for_print=True):
    theme = THEMES.get(options.get("theme") or "ocean", THEMES["ocean"])
    font = "'Vazirmatn', 'Noto Naskh Arabic', 'Inter', sans-serif" if rtl else "'Inter', 'Vazirmatn', 'Noto Sans', sans-serif"
    css = CSS
    for key, value in theme.items():
        css = css.replace("{" + key + "}", value)
    css = css.replace("{font}", font).replace("{orient}", "landscape" if options.get("landscape") else "portrait")
    # Cards: every ### block inside ::: cards becomes its own card.
    body = re.sub(r"<div class=\"cards\">.*?</div>", lambda m: cardify(m.group(0)), body, flags=re.S)
    title = options.get("title") or ""
    if not title:
        found = re.search(r"<h1[^>]*>(.*?)</h1>", body, re.S)
        if found:
            title = re.sub(r"<[^>]+>", "", found.group(1))
            body = body.replace(found.group(0), "", 1)
    cover = ""
    if for_print and title and not options.get("no_cover"):
        meta = [item for item in (options.get("author"), options.get("date")) if item]
        cover = ("<section class='cover%s'>" % (" landscape" if options.get("landscape") else "")
                 + ("<div class='kicker'>" + esc(options.get("kicker")) + "</div>" if options.get("kicker") else "")
                 + "<h1>" + esc(title) + "</h1>"
                 + ("<div class='subtitle'>" + esc(options.get("subtitle")) + "</div>" if options.get("subtitle") else "")
                 + ("<div class='meta'>" + "".join("<span>" + esc(item) + "</span>" for item in meta) + "</div>" if meta else "")
                 + "</section>")
    elif title:
        body = "<h1>" + esc(title) + "</h1>" + ("<p class='subtitle'>" + esc(options.get("subtitle")) + "</p>" if options.get("subtitle") else "") + body
    toc = headings(body).replace("{toc}", "فهرست مطالب" if rtl else "Contents") if options.get("toc") else ""
    screen = "" if for_print else "body{max-width:820px;margin:40px auto;padding:0 24px;background:#fff} @media(max-width:600px){.cards,.columns{grid-template-columns:1fr}}"
    return ("<!DOCTYPE html><html lang='%s' dir='%s'><head><meta charset='utf-8'><meta name='viewport' content='width=device-width,initial-scale=1'><title>%s</title><style>%s%s</style></head><body>%s%s<main class='page-body'>%s</main></body></html>"
            % ("fa" if rtl else "en", "rtl" if rtl else "ltr", esc(title), css, screen, cover, toc, body))


def cardify(block):
    inner = re.sub(r"^<div class=\"cards\">|</div>\s*$", "", block.strip(), flags=re.S)
    parts = re.split(r"(?=<h3)", inner)
    cards = [part for part in parts if part.strip().startswith("<h3")]
    if not cards:
        return block
    return "<div class=\"cards\">" + "".join("<div class='card'>" + card + "</div>" for card in cards) + "</div>"


def print_pdf(document, target, options, rtl):
    from playwright.sync_api import sync_playwright
    handle, path = tempfile.mkstemp(suffix=".html", dir=os.path.dirname(os.path.abspath(target)) or ".")
    with os.fdopen(handle, "w", encoding="utf-8") as out:
        out.write(document)
    label = ("صفحه <span class='pageNumber'></span> از <span class='totalPages'></span>") if rtl else ("Page <span class='pageNumber'></span> of <span class='totalPages'></span>")
    footer = ("<div style='width:100%%;font-size:8pt;color:#94A3B8;font-family:Vazirmatn,Inter,sans-serif;padding:0 18mm;direction:%s;display:flex;justify-content:space-between'><span>%s</span><span>%s</span></div>"
              % ("rtl" if rtl else "ltr", esc(options.get("footer") or options.get("title") or ""), label))
    cover_path = target + ".cover.pdf"
    body_path = target + ".body.pdf"
    has_cover = "<section class='cover" in document
    try:
        with sync_playwright() as play:
            browser = play.chromium.launch(args=["--no-sandbox"])
            tab = browser.new_page()
            tab.goto("file://" + os.path.abspath(path), wait_until="networkidle")
            tab.evaluate("document.fonts.ready")
            landscape = bool(options.get("landscape"))
            if has_cover:
                # The cover is printed alone, full bleed and without the page-number footer, then joined in front.
                tab.add_style_tag(content="main.page-body, nav.toc { display: none !important; }")
                tab.pdf(path=cover_path, format="A4", landscape=landscape, print_background=True, margin={"top": "0", "bottom": "0", "left": "0", "right": "0"}, page_ranges="1")
                tab.goto("file://" + os.path.abspath(path), wait_until="networkidle")
                tab.evaluate("document.fonts.ready")
                tab.add_style_tag(content="section.cover { display: none !important; }")
            tab.pdf(path=body_path if has_cover else target, format="A4", landscape=landscape, print_background=True,
                    display_header_footer=True, header_template="<div></div>", footer_template=footer,
                    margin={"top": "20mm", "bottom": "22mm", "left": "18mm", "right": "18mm"})
            browser.close()
        if has_cover:
            from pypdf import PdfWriter
            writer = PdfWriter()
            for part in (cover_path, body_path):
                writer.append(part)
            with open(target, "wb") as out:
                writer.write(out)
    finally:
        for item in (path, cover_path, body_path):
            if os.path.exists(item):
                os.unlink(item)


def read_source(path):
    with open(path, encoding="utf-8") as handle:
        return handle.read()


def build_html(source, options, for_print=True):
    text = read_source(source)
    rtl = options["rtl"] if "rtl" in options else is_rtl(text)
    theme = THEMES.get(options.get("theme") or "ocean", THEMES["ocean"])
    if source.lower().endswith((".html", ".htm")):
        if re.search(r"<html[\s>]", text, re.I):
            return text, rtl  # a whole page with its own design: printed as it is
        return page(text, options, rtl, for_print), rtl
    return page(markdown_body(text, theme, rtl), options, rtl, for_print), rtl


def check(path):
    problems = []
    info = subprocess.run(["pdfinfo", path], capture_output=True, text=True).stdout
    pages = int((re.search(r"Pages:\s+(\d+)", info) or [0, 0])[1])
    for number in range(1, pages + 1):
        text = subprocess.run(["pdftotext", "-f", str(number), "-l", str(number), path, "-"], capture_output=True, text=True).stdout
        if len(text.strip()) < 15:
            problems.append("page " + str(number) + " is (almost) empty")
    return pages, problems


def docx(source, target, options):
    text = read_source(source)
    rtl = is_rtl(text)
    command = ["pandoc", source, "-o", target, "-f", "markdown+pipe_tables+fenced_divs"]
    if options.get("title"):
        command += ["--metadata", "title=" + options["title"]]
    if options.get("toc"):
        command += ["--toc"]
    done = subprocess.run(command, capture_output=True, text=True, timeout=180)
    if done.returncode != 0:
        raise SystemExit("pandoc: " + done.stderr[:400])
    from docx import Document
    from docx.oxml.ns import qn
    from docx.shared import Pt, RGBColor
    document = Document(target)
    font = "Vazirmatn" if rtl else "Calibri"
    theme = THEMES.get(options.get("theme") or "ocean", THEMES["ocean"])
    for style in document.styles:
        if style.type != 1:
            continue
        style.font.name = font
        properties = style.element.get_or_add_rPr()
        fonts = properties.find(qn("w:rFonts"))
        if fonts is None:
            fonts = properties.makeelement(qn("w:rFonts"), {})
            properties.append(fonts)
        for key in ("w:ascii", "w:hAnsi", "w:cs", "w:eastAsia"):
            fonts.set(qn(key), font)
        if style.name.startswith("Heading") or style.name == "Title":
            style.font.color.rgb = RGBColor.from_string(theme["accent"].lstrip("#") if style.name != "Title" else theme["ink"].lstrip("#"))
    document.styles["Normal"].font.size = Pt(11)
    if rtl:
        for paragraph in document.paragraphs:
            properties = paragraph._p.get_or_add_pPr()
            if properties.find(qn("w:bidi")) is None:
                properties.append(properties.makeelement(qn("w:bidi"), {}))
            for run in paragraph.runs:
                rpr = run._r.get_or_add_rPr()
                if rpr.find(qn("w:rtl")) is None:
                    rpr.append(rpr.makeelement(qn("w:rtl"), {}))
        for table in document.tables:
            tpr = table._tbl.tblPr
            if tpr.find(qn("w:bidiVisual")) is None:
                tpr.append(tpr.makeelement(qn("w:bidiVisual"), {}))
            for row in table.rows:
                for cell in row.cells:
                    for paragraph in cell.paragraphs:
                        properties = paragraph._p.get_or_add_pPr()
                        if properties.find(qn("w:bidi")) is None:
                            properties.append(properties.makeelement(qn("w:bidi"), {}))
    document.save(target)


EXAMPLE = """# Project management in 2026
A short guide for experienced project managers.

## What changed
The standard moved from processes to **principles** and **performance domains**.

::: key
**In one line:** deliver value, not documents.
:::

::: cards
### Value
Every decision is judged by the value it delivers.

### Team
A shared, accountable team culture.

### Tailoring
Fit the approach to the project, not the other way round.

### Uncertainty
Plan for risk and ambiguity from day one.
:::

## The numbers

| Area | Before | Now |
|------|--------|-----|
| Structure | 49 processes | 12 principles |
| Focus | Outputs | Outcomes |

```chart
{"type": "bar", "title": "Approaches used", "labels": ["Predictive", "Agile", "Hybrid"], "values": [35, 25, 40]}
```

::: tip
Start with one pilot project and adapt the tailoring guide to it.
:::

::: warning
Do not drop the plan: adaptive does not mean unplanned.
:::
"""


def options_from(argv):
    options = {}
    flags = {"--toc": "toc", "--no-cover": "no_cover", "--landscape": "landscape"}
    index = 0
    while index < len(argv):
        item = argv[index]
        if item in flags:
            options[flags[item]] = True
        elif item.startswith("--") and index + 1 < len(argv):
            options[item[2:].replace("-", "_")] = argv[index + 1]
            index += 1
        index += 1
    return options


def main(argv):
    if len(argv) >= 3 and argv[0] in ("pdf", "html"):
        options = options_from(argv[3:])
        document, rtl = build_html(argv[1], options, for_print=argv[0] == "pdf")
        if argv[0] == "html":
            with open(argv[2], "w", encoding="utf-8") as out:
                out.write(document)
            print("OK: " + argv[2])
            return 0
        print_pdf(document, argv[2], options, rtl)
        pages, problems = check(argv[2])
        print("\n".join(problems) if problems else "OK: " + argv[2] + " (" + str(pages) + " pages). Look at it: pdftoppm -png -r 50 " + argv[2] + " page")
        return 0
    if len(argv) >= 3 and argv[0] == "docx":
        docx(argv[1], argv[2], options_from(argv[3:]))
        print("OK: " + argv[2])
        return 0
    if len(argv) >= 2 and argv[0] == "check":
        pages, problems = check(argv[1])
        print("\n".join(problems) if problems else "OK: " + str(pages) + " pages")
        return 0
    if argv and argv[0] == "example":
        print(EXAMPLE)
        return 0
    print(__doc__)
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
