"""slidekit: a designed PowerPoint deck from a short JSON outline.

    python3 /opt/forkwise/slidekit.py build deck.json deck.pptx      # builds, animates, checks; prints problems
    python3 /opt/forkwise/slidekit.py example > deck.json             # a complete outline to start from
    python3 /opt/forkwise/slidekit.py preview deck.pptx               # deck.pdf and slide-N.png to look at

The outline says what each slide holds; slidekit does the design: one theme across the deck, a grid with real
margins, text sized to fit its box, Persian and Arabic right to left with the whole layout mirrored, native
(editable) charts and tables, and entrance animations with transitions through deckkit. A model only has to
write good content, which is what it is good at; the look no longer depends on hand-placed coordinates.
"""
import json
import os
import re
import sys

from pptx import Presentation
from pptx.chart.data import CategoryChartData
from pptx.dml.color import RGBColor
from pptx.enum.chart import XL_CHART_TYPE, XL_LEGEND_POSITION
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.oxml.ns import qn
from pptx.util import Emu, Inches, Pt

W, H = Inches(13.333), Inches(7.5)
M = Inches(0.7)

THEMES = {
    "midnight": {"bg": "0F172A", "surface": "1E293B", "text": "F8FAFC", "muted": "94A3B8", "accent": "38BDF8", "accent2": "F59E0B", "line": "334155", "dark": True},
    "ivory": {"bg": "FAF7F2", "surface": "FFFFFF", "text": "1C1917", "muted": "78716C", "accent": "B45309", "accent2": "0F766E", "line": "E7E5E4", "dark": False},
    "ocean": {"bg": "F0F7FF", "surface": "FFFFFF", "text": "0B2545", "muted": "4A6380", "accent": "1D4ED8", "accent2": "0EA5E9", "line": "D6E4F5", "dark": False},
    "forest": {"bg": "0F1F1A", "surface": "16302A", "text": "ECFDF5", "muted": "9BB8AE", "accent": "34D399", "accent2": "FBBF24", "line": "24443B", "dark": True},
    "sunset": {"bg": "FFF7F2", "surface": "FFFFFF", "text": "2B1B17", "muted": "8A6A60", "accent": "E4572E", "accent2": "7C3AED", "line": "F3DDD3", "dark": False},
    "graphite": {"bg": "111111", "surface": "1C1C1C", "text": "F5F5F5", "muted": "A3A3A3", "accent": "E5E5E5", "accent2": "F97316", "line": "2E2E2E", "dark": True},
}
RTL_LETTERS = re.compile(r"[؀-ۿ֐-׿]")


def color(hex_text):
    return RGBColor.from_string(hex_text.lstrip("#").upper())


def is_rtl(outline):
    text = json.dumps(outline, ensure_ascii=False)
    rtl = len(RTL_LETTERS.findall(text))
    latin = len(re.findall(r"[A-Za-z]", re.sub(r'"(layout|theme|type|image|path|font|title_font|body_font|animate|transition|chart|labels|series|name|values|notes|rtl)"', "", text)))
    return rtl > latin * 0.5


class Deck:
    def __init__(self, outline, base_dir="."):
        self.outline = outline
        self.base = base_dir
        self.theme = dict(THEMES.get(str(outline.get("theme") or "midnight").lower(), THEMES["midnight"]))
        for key in ("accent", "accent2", "bg", "text"):
            if outline.get(key):
                self.theme[key] = str(outline[key]).lstrip("#")
        self.rtl = bool(outline["rtl"]) if "rtl" in outline else is_rtl(outline)
        default_font = "Vazirmatn" if self.rtl else "Inter"
        self.title_font = outline.get("title_font") or outline.get("font") or default_font
        self.body_font = outline.get("body_font") or outline.get("font") or default_font
        self.prs = Presentation()
        self.prs.slide_width, self.prs.slide_height = W, H
        self.problems = []
        self.number = 0

    # ---- geometry: x is measured from the reading start (left in English, right in Persian) ----
    def x(self, left, width):
        return W - left - width if self.rtl else left

    def blank(self):
        slide = self.prs.slides.add_slide(self.prs.slide_layouts[6])
        fill = slide.background.fill
        fill.solid()
        fill.fore_color.rgb = color(self.theme["bg"])
        self.number = self.number + 1
        return slide

    def rect(self, slide, left, top, width, height, fill, shape=MSO_SHAPE.RECTANGLE, line=None, mirror=True):
        box = slide.shapes.add_shape(shape, self.x(left, width) if mirror else left, top, width, height)
        box.fill.solid()
        box.fill.fore_color.rgb = color(fill)
        if line:
            box.line.color.rgb = color(line)
            box.line.width = Pt(1)
        else:
            box.line.fill.background()
        box.shadow.inherit = False
        if shape == MSO_SHAPE.ROUNDED_RECTANGLE:
            box.adjustments[0] = 0.08
        return box

    def text(self, slide, left, top, width, height, content, size, bold=False, tint="text", font=None, align=None,
             anchor=MSO_ANCHOR.TOP, minimum=12, spacing=1.15, mirror=True, warn=True):
        """A text box sized to fit: the font shrinks (down to `minimum`) until the text fits the box."""
        lines = content if isinstance(content, list) else [content]
        lines = [str(item) for item in lines if str(item or "").strip()]
        if not lines:
            return None
        size = fit(lines, width, height, size, minimum, spacing)
        if warn and size == minimum and not fits(lines, width, height, size, spacing):
            self.problems.append("slide " + str(self.number) + ": text is too long for its box even at " + str(minimum) + " pt: " + lines[0][:60])
        box = slide.shapes.add_textbox(self.x(left, width) if mirror else left, top, width, height)
        frame = box.text_frame
        frame.word_wrap = True
        frame.vertical_anchor = anchor
        frame.margin_left = frame.margin_right = Inches(0.05)
        frame.margin_top = frame.margin_bottom = Inches(0.02)
        for index, line in enumerate(lines):
            paragraph = frame.paragraphs[0] if index == 0 else frame.add_paragraph()
            bullet = line.startswith("• ")
            run = paragraph.add_run()
            run.text = line
            run.font.size = Pt(size)
            run.font.bold = bold
            run.font.name = font or self.body_font
            run.font.color.rgb = color(self.theme.get(tint, tint))
            paragraph.line_spacing = spacing
            if index > 0:
                paragraph.space_before = Pt(size * (0.55 if bullet else 0.3))
            paragraph.alignment = align if align is not None else (PP_ALIGN.RIGHT if self.rtl else PP_ALIGN.LEFT)
            if self.rtl:
                paragraph._p.get_or_add_pPr().set("rtl", "1")
                for item in paragraph.runs:
                    item._r.get_or_add_rPr().set("lang", "fa-IR")
                    cs = item._r.get_or_add_rPr().find(qn("a:cs"))
                    if cs is None:
                        cs = item._r.get_or_add_rPr().makeelement(qn("a:cs"), {})
                        item._r.get_or_add_rPr().append(cs)
                    cs.set("typeface", font or self.body_font)
        return box

    def picture(self, slide, path, left, top, width, height):
        full = path if os.path.isabs(path) else os.path.join(self.base, path)
        if not path or not os.path.exists(full):
            if path:
                self.problems.append("slide " + str(self.number) + ": picture not found: " + path)
            return None
        try:
            from PIL import Image
            with Image.open(full) as image:
                ratio = image.width / image.height
        except Exception:
            ratio = width / height
        # Cover the box (crop the overflow) so every picture fills its frame cleanly.
        pic = slide.shapes.add_picture(full, self.x(left, width), top, width, height)
        box_ratio = width / height
        if ratio > box_ratio:
            cut = (1 - box_ratio / ratio) / 2
            pic.crop_left = pic.crop_right = cut
        elif ratio < box_ratio:
            cut = (1 - ratio / box_ratio) / 2
            pic.crop_top = pic.crop_bottom = cut
        return pic

    def header(self, slide, title, kicker=""):
        self.rect(slide, M, Inches(0.62), Inches(0.09), Inches(0.62), self.theme["accent"])
        if kicker:
            self.text(slide, M + Inches(0.3), Inches(0.42), Inches(9), Inches(0.35), kicker.upper() if not self.rtl else kicker, 12, True, "accent")
        self.text(slide, M + Inches(0.3), Inches(0.66 if kicker else 0.55), W - 2 * M - Inches(0.3), Inches(0.8), title, 32, True, font=self.title_font, minimum=22, anchor=MSO_ANCHOR.MIDDLE)
        self.footer(slide)

    def footer(self, slide):
        name = str(self.outline.get("footer") or self.outline.get("title") or "")
        if name:
            self.text(slide, M, H - Inches(0.5), Inches(7), Inches(0.3), name, 10, tint="muted", minimum=8)
        self.text(slide, W - M - Inches(1), H - Inches(0.5), Inches(1), Inches(0.3), digits(str(self.number), self.rtl), 10, tint="muted", minimum=8,
                  align=PP_ALIGN.LEFT if self.rtl else PP_ALIGN.RIGHT)

    # ---- layouts ----
    def cover(self, item):
        slide = self.blank()
        has_image = bool(item.get("image"))
        text_width = Inches(6.6) if has_image else W - 2 * M - Inches(1)
        if has_image:
            self.picture(slide, item["image"], W / 2 + Inches(0.3), 0, W / 2 - Inches(0.3), H)
        else:
            # A quiet graphic on the far side, so a cover without a picture is not a bare page.
            self.rect(slide, W - Inches(4.2), Inches(-1.2), Inches(5.6), Inches(5.6), self.theme["surface"] if self.theme["dark"] else self.theme["line"], MSO_SHAPE.OVAL)
            self.rect(slide, W - Inches(2.6), Inches(3.6), Inches(2.9), Inches(2.9), self.theme["accent"], MSO_SHAPE.OVAL)
            self.rect(slide, W - Inches(4.6), Inches(4.9), Inches(1.3), Inches(1.3), self.theme["accent2"], MSO_SHAPE.OVAL)
            text_width = W - 2 * M - Inches(4.4)
        self.rect(slide, M, Inches(2.0), Inches(1.4), Inches(0.1), self.theme["accent"])
        self.text(slide, M, Inches(2.35), text_width, Inches(2.2), item.get("title", ""), 50, True, font=self.title_font, minimum=30, anchor=MSO_ANCHOR.TOP, spacing=1.05)
        self.text(slide, M, Inches(4.6), text_width, Inches(1.2), item.get("subtitle", ""), 22, tint="muted", minimum=14)
        self.text(slide, M, Inches(6.3), text_width, Inches(0.5), item.get("note", ""), 14, tint="accent", minimum=10)
        return slide

    def section(self, item):
        slide = self.blank()
        self.rect(slide, 0, 0, Inches(0.35), H, self.theme["accent"])
        number = str(item.get("number") or "")
        if number:
            self.text(slide, M + Inches(0.3), Inches(1.6), Inches(4), Inches(1.6), number, 96, True, "accent", self.title_font, minimum=60)
        self.text(slide, M + Inches(0.3), Inches(3.2), W - 2 * M - Inches(1), Inches(1.6), item.get("title", ""), 44, True, font=self.title_font, minimum=28)
        self.text(slide, M + Inches(0.3), Inches(4.9), W - 2 * M - Inches(1), Inches(1.2), item.get("subtitle", ""), 20, tint="muted", minimum=14)
        return slide

    def bullets(self, item):
        slide = self.blank()
        self.header(slide, item.get("title", ""), item.get("kicker", ""))
        points = ["• " + str(point) for point in item.get("bullets") or []]
        top, height = Inches(1.75), H - Inches(2.6)
        if item.get("image"):
            width = Inches(6.9)
            self.text(slide, M + Inches(0.3), top, width, height, points, 22, minimum=14)
            self.picture(slide, item["image"], M + Inches(0.3) + width + Inches(0.5), top, W - 2 * M - width - Inches(0.8), height)
        else:
            self.text(slide, M + Inches(0.3), top, W - 2 * M - Inches(1.2), height, points, 24, minimum=14)
        if len(points) > 7:
            self.problems.append("slide " + str(self.number) + ": " + str(len(points)) + " bullets; keep it to 6 or split the slide")
        return slide

    def two_column(self, item):
        slide = self.blank()
        self.header(slide, item.get("title", ""), item.get("kicker", ""))
        gap = Inches(0.4)
        width = (W - 2 * M - Inches(0.3) - gap) / 2
        top, height = Inches(1.8), H - Inches(2.65)
        for index, side in enumerate([item.get("left") or {}, item.get("right") or {}]):
            left = M + Inches(0.3) + index * (width + gap)
            self.rect(slide, left, top, width, height, self.theme["surface"], MSO_SHAPE.ROUNDED_RECTANGLE, self.theme["line"])
            self.rect(slide, left, top, width, Inches(0.08), self.theme["accent" if index == 0 else "accent2"])
            self.text(slide, left + Inches(0.35), top + Inches(0.3), width - Inches(0.7), Inches(0.7), side.get("heading", ""), 22, True, font=self.title_font, minimum=16)
            points = ["• " + str(point) for point in side.get("bullets") or []]
            if side.get("text"):
                points = [side["text"]] + points
            self.text(slide, left + Inches(0.35), top + Inches(1.1), width - Inches(0.7), height - Inches(1.35), points, 18, minimum=12)
        return slide

    def cards(self, item):
        slide = self.blank()
        self.header(slide, item.get("title", ""), item.get("kicker", ""))
        cards = item.get("cards") or []
        count = max(1, len(cards))
        columns = int(item.get("columns") or (count if count <= 4 else 3 if count in (5, 6, 9) else 4))
        rows = -(-count // columns)
        gap = Inches(0.25)
        area_top, area_height = Inches(1.75), H - Inches(2.55)
        width = (W - 2 * M - Inches(0.3) - gap * (columns - 1)) / columns
        height = (area_height - gap * (rows - 1)) / rows
        for index, card in enumerate(cards):
            row, column = divmod(index, columns)
            left = M + Inches(0.3) + column * (width + gap)
            top = area_top + row * (height + gap)
            self.rect(slide, left, top, width, height, self.theme["surface"], MSO_SHAPE.ROUNDED_RECTANGLE, self.theme["line"])
            badge = digits(str(card.get("badge") or (index + 1)), self.rtl)
            dot = Inches(0.42)
            self.rect(slide, left + Inches(0.2), top + Inches(0.2), dot, dot, self.theme["accent"], MSO_SHAPE.OVAL)
            self.text(slide, left + Inches(0.2), top + Inches(0.2), dot, dot, badge, 13, True, "bg", align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE, minimum=8)
            # The title sits beside the number and the text below both: room for the text even with three rows of cards.
            self.text(slide, left + Inches(0.75), top + Inches(0.17), width - Inches(0.95), Inches(0.5), card.get("title", ""), 17, True, font=self.title_font, anchor=MSO_ANCHOR.MIDDLE, minimum=11)
            body_top = top + Inches(0.75)
            self.text(slide, left + Inches(0.2), body_top, width - Inches(0.4), top + height - body_top - Inches(0.1), card.get("text", ""), 14, tint="muted", minimum=9)
        if count > 12:
            self.problems.append("slide " + str(self.number) + ": " + str(count) + " cards; at most 12 fit")
        return slide

    def stats(self, item):
        slide = self.blank()
        self.header(slide, item.get("title", ""), item.get("kicker", ""))
        stats = item.get("stats") or []
        count = max(1, len(stats))
        gap = Inches(0.3)
        width = (W - 2 * M - Inches(0.3) - gap * (count - 1)) / count
        top = Inches(2.3)
        for index, stat in enumerate(stats):
            left = M + Inches(0.3) + index * (width + gap)
            self.rect(slide, left, top, width, Inches(3.2), self.theme["surface"], MSO_SHAPE.ROUNDED_RECTANGLE, self.theme["line"])
            self.text(slide, left, top + Inches(0.4), width, Inches(1.4), str(stat.get("value", "")), 60, True, "accent", self.title_font, align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE, minimum=28)
            self.text(slide, left + Inches(0.25), top + Inches(1.9), width - Inches(0.5), Inches(1.1), str(stat.get("label", "")), 16, tint="muted", align=PP_ALIGN.CENTER, minimum=11)
        if item.get("note"):
            self.text(slide, M + Inches(0.3), Inches(5.85), W - 2 * M - Inches(0.6), Inches(0.6), item["note"], 14, tint="muted", minimum=10)
        return slide

    def timeline(self, item):
        slide = self.blank()
        self.header(slide, item.get("title", ""), item.get("kicker", ""))
        steps = item.get("steps") or []
        count = max(1, len(steps))
        left0 = M + Inches(0.3)
        span = W - 2 * M - Inches(0.6)
        line_top = Inches(3.0)
        self.rect(slide, left0, line_top, span, Inches(0.06), self.theme["line"])
        width = span / count
        for index, step in enumerate(steps):
            center = left0 + width * index + width / 2
            self.rect(slide, center - Inches(0.22), line_top - Inches(0.19), Inches(0.44), Inches(0.44), self.theme["accent" if index % 2 == 0 else "accent2"], MSO_SHAPE.OVAL)
            self.text(slide, center - width / 2 + Inches(0.1), Inches(2.0), width - Inches(0.2), Inches(0.75), str(step.get("label") or ""), 14, True, "accent", align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.BOTTOM, minimum=10)
            self.text(slide, center - width / 2 + Inches(0.1), Inches(3.55), width - Inches(0.2), Inches(0.8), step.get("title", ""), 17, True, font=self.title_font, align=PP_ALIGN.CENTER, minimum=11)
            self.text(slide, center - width / 2 + Inches(0.1), Inches(4.35), width - Inches(0.2), Inches(2.0), step.get("text", ""), 13, tint="muted", align=PP_ALIGN.CENTER, minimum=9)
        return slide

    def table(self, item):
        slide = self.blank()
        self.header(slide, item.get("title", ""), item.get("kicker", ""))
        columns = [str(c) for c in item.get("columns") or []]
        rows = [[str(c) for c in row] for row in item.get("rows") or []]
        if self.rtl:
            columns = columns[::-1]
            rows = [row[::-1] for row in rows]
        if not columns:
            return slide
        top, height = Inches(1.8), min(H - Inches(2.6), Inches(0.55) * (len(rows) + 1))
        shape = slide.shapes.add_table(len(rows) + 1, len(columns), M + Inches(0.3), top, W - 2 * M - Inches(0.6), height)
        table = shape.table
        size = 16 if len(rows) <= 5 else 13 if len(rows) <= 9 else 11
        for c, name in enumerate(columns):
            self.cell(table.cell(0, c), name, size, True, "bg", self.theme["accent"])
        for r, row in enumerate(rows, start=1):
            for c in range(len(columns)):
                self.cell(table.cell(r, c), row[c] if c < len(row) else "", size, False, "text", self.theme["surface"] if r % 2 else self.theme["bg"])
        return slide

    def cell(self, cell, value, size, bold, tint, fill):
        cell.fill.solid()
        cell.fill.fore_color.rgb = color(fill)
        frame = cell.text_frame
        frame.word_wrap = True
        cell.margin_left = cell.margin_right = Inches(0.12)
        paragraph = frame.paragraphs[0]
        paragraph.text = value
        paragraph.alignment = PP_ALIGN.RIGHT if self.rtl else PP_ALIGN.LEFT
        if self.rtl:
            paragraph._p.get_or_add_pPr().set("rtl", "1")
        for run in paragraph.runs:
            run.font.size = Pt(size)
            run.font.bold = bold
            run.font.name = self.body_font
            run.font.color.rgb = color(self.theme.get(tint, tint))

    def quote(self, item):
        slide = self.blank()
        self.text(slide, M + Inches(0.5), Inches(0.5), Inches(2.4), Inches(2.6), "”" if self.rtl else "“", 150, True, "accent", self.title_font, minimum=150, warn=False)
        self.text(slide, M + Inches(0.8), Inches(2.3), W - 2 * M - Inches(1.6), Inches(2.8), item.get("quote", ""), 34, font=self.title_font, minimum=20, spacing=1.2)
        self.text(slide, M + Inches(0.8), Inches(5.4), W - 2 * M - Inches(1.6), Inches(0.6), item.get("by", ""), 16, True, "accent", minimum=11)
        self.footer(slide)
        return slide

    def chart(self, item):
        slide = self.blank()
        self.header(slide, item.get("title", ""), item.get("kicker", ""))
        spec = item.get("chart") or {}
        kind = {"bar": XL_CHART_TYPE.COLUMN_CLUSTERED, "column": XL_CHART_TYPE.COLUMN_CLUSTERED, "hbar": XL_CHART_TYPE.BAR_CLUSTERED,
                "line": XL_CHART_TYPE.LINE_MARKERS, "pie": XL_CHART_TYPE.DOUGHNUT, "doughnut": XL_CHART_TYPE.DOUGHNUT}.get(str(spec.get("type") or "bar"), XL_CHART_TYPE.COLUMN_CLUSTERED)
        data = CategoryChartData()
        data.categories = [str(label) for label in spec.get("labels") or []]
        series = spec.get("series") or ([{"name": spec.get("name") or "", "values": spec.get("values") or []}])
        for one in series:
            data.add_series(str(one.get("name") or ""), [float(v) for v in one.get("values") or []])
        width = W - 2 * M - Inches(0.6) if not item.get("text") else Inches(8)
        frame = slide.shapes.add_chart(kind, self.x(M + Inches(0.3), width), Inches(1.75), width, H - Inches(2.6), data)
        chart = frame.chart
        chart.font.size = Pt(13)
        chart.font.name = self.body_font
        chart.font.color.rgb = color(self.theme["muted"])
        chart.has_legend = len(series) > 1 or kind == XL_CHART_TYPE.DOUGHNUT
        if chart.has_legend:
            chart.legend.position = XL_LEGEND_POSITION.BOTTOM
            chart.legend.include_in_layout = False
        palette = [self.theme["accent"], self.theme["accent2"], self.theme["muted"], self.theme["text"]]
        plot = chart.plots[0]
        if kind == XL_CHART_TYPE.DOUGHNUT:
            for index, point in enumerate(plot.series[0].points):
                point.format.fill.solid()
                point.format.fill.fore_color.rgb = color(palette[index % len(palette)] if index < 2 else shade(self.theme["accent"], index))
        else:
            for index, one in enumerate(plot.series):
                fmt = one.format
                if kind == XL_CHART_TYPE.LINE_MARKERS:
                    fmt.line.color.rgb = color(palette[index % len(palette)])
                    fmt.line.width = Pt(3)
                else:
                    fmt.fill.solid()
                    fmt.fill.fore_color.rgb = color(palette[index % len(palette)])
            try:
                chart.value_axis.major_gridlines.format.line.color.rgb = color(self.theme["line"])
                chart.value_axis.format.line.fill.background()
                chart.category_axis.format.line.color.rgb = color(self.theme["line"])
            except Exception:
                pass
            if self.rtl:
                try:
                    chart.category_axis.reverse_order = True
                except Exception:
                    pass
        if item.get("text"):
            self.text(slide, M + Inches(0.3) + width + Inches(0.4), Inches(1.9), W - 2 * M - width - Inches(1.0), H - Inches(2.8), item["text"], 18, minimum=12)
        return slide

    def image(self, item):
        slide = self.blank()
        self.header(slide, item.get("title", ""), item.get("kicker", ""))
        self.picture(slide, item.get("image", ""), M + Inches(0.3), Inches(1.75), W - 2 * M - Inches(0.6), H - Inches(2.75))
        if item.get("caption"):
            self.text(slide, M + Inches(0.3), H - Inches(0.95), W - 2 * M - Inches(0.6), Inches(0.4), item["caption"], 13, tint="muted", minimum=10)
        return slide

    def closing(self, item):
        slide = self.blank()
        self.rect(slide, 0, H - Inches(0.25), W, Inches(0.25), self.theme["accent"], mirror=False)
        self.text(slide, M, Inches(2.5), W - 2 * M, Inches(1.5), item.get("title", ""), 48, True, font=self.title_font, align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE, minimum=28)
        self.text(slide, M, Inches(4.1), W - 2 * M, Inches(1.4), item.get("subtitle", ""), 20, tint="muted", align=PP_ALIGN.CENTER, minimum=13)
        return slide

    LAYOUTS = ("cover", "section", "bullets", "two_column", "cards", "stats", "timeline", "table", "quote", "chart", "image", "closing")

    def build(self):
        for index, item in enumerate(self.outline.get("slides") or []):
            layout = str(item.get("layout") or ("cover" if index == 0 else "bullets")).replace("-", "_")
            if layout not in self.LAYOUTS:
                self.problems.append("slide " + str(index + 1) + ": unknown layout " + layout + " (used bullets); layouts: " + ", ".join(self.LAYOUTS))
                layout = "bullets"
            slide = getattr(self, layout)(item)
            if item.get("notes"):
                slide.notes_slide.notes_text_frame.text = str(item["notes"])
        return self.prs


def digits(text, rtl):
    """Persian digits in a Persian deck."""
    return text.translate(str.maketrans("0123456789", "۰۱۲۳۴۵۶۷۸۹")) if rtl else text


def shade(hex_text, step):
    base = color(hex_text)
    factor = 0.55 + 0.12 * (step % 4)
    return "%02X%02X%02X" % tuple(int(min(255, c * factor + 255 * (1 - factor) * 0.35)) for c in base)


def text_width_em(text):
    """Width of a line in ems: Persian and Latin letters average about half an em, digits and spaces less."""
    width = 0.0
    for ch in text:
        width += 0.3 if ch == " " else 0.55 if ch.isupper() else 0.5
    return width


def fits(lines, width, height, size, spacing=1.15):
    usable = (width - Inches(0.1)) / 12700  # points
    total = 0.0
    for line in lines:
        per_line = max(1, int(usable / (size * 0.98)))
        ems = text_width_em(line)
        rows = max(1, -(-int(ems * 100) // int(per_line * 100))) if ems > per_line else 1
        total += rows * size * spacing * 1.17
    total += (len(lines) - 1) * size * 0.45
    return total <= height / 12700


def fit(lines, width, height, size, minimum, spacing=1.15):
    while size > minimum and not fits(lines, width, height, size, spacing):
        size -= 1
    return size


def build(source, target):
    with open(source, encoding="utf-8") as handle:
        outline = json.load(handle)
    deck = Deck(outline, os.path.dirname(os.path.abspath(source)))
    prs = deck.build()
    problems = list(deck.problems)
    prs.save(target)
    if outline.get("animate", True):
        try:
            sys.path[:0] = [os.path.dirname(os.path.abspath(__file__)), "/opt/forkwise", "/workspace/.forkwise"]
            import deckkit
            prs = Presentation(target)
            kinds = [outline.get("transition") or "fade", "push", "wipe", "fade"]
            for number, slide in enumerate(prs.slides):
                deckkit.transition(slide, kinds[number % len(kinds)] if outline.get("transition") is None else outline["transition"], speed="med")
                texts = [sh for sh in slide.shapes if sh.has_text_frame and sh.text_frame.text.strip()]
                if len(texts) > 1:
                    deckkit.animate(slide, texts[:1], "fade", duration=500)
                    deckkit.animate(slide, texts[1:12], "rise", stagger=120, duration=450)
            problems.extend(deckkit.save(prs, target))
        except Exception as error:
            problems.append("animations were not added: " + str(error)[:160])
    return problems


EXAMPLE = {
    "title": "Quarterly review", "theme": "midnight", "footer": "Acme · Q3 2026",
    "slides": [
        {"layout": "cover", "title": "Q3 2026 review", "subtitle": "Growth, delivery and the plan for Q4", "note": "Operations team · October 2026"},
        {"layout": "stats", "title": "The quarter in numbers", "stats": [{"value": "+38%", "label": "revenue vs Q2"}, {"value": "12", "label": "releases shipped"}, {"value": "4.8", "label": "customer rating"}]},
        {"layout": "cards", "title": "What changed", "cards": [{"title": "Faster delivery", "text": "Two-week cycles replaced monthly releases."}, {"title": "Value first", "text": "Every item is ranked by customer value."}, {"title": "Shared ownership", "text": "Teams own outcomes, not tasks."}]},
        {"layout": "two_column", "title": "Before and after", "left": {"heading": "Before", "bullets": ["Monthly releases", "Fixed scope"]}, "right": {"heading": "Now", "bullets": ["Two-week cycles", "Scope set by value"]}},
        {"layout": "chart", "title": "Revenue by month", "chart": {"type": "bar", "labels": ["Jul", "Aug", "Sep"], "series": [{"name": "Revenue (k$)", "values": [120, 138, 166]}]}},
        {"layout": "timeline", "title": "Plan for Q4", "steps": [{"label": "Oct", "title": "Hire", "text": "Two engineers"}, {"label": "Nov", "title": "Launch", "text": "Mobile app"}, {"label": "Dec", "title": "Review", "text": "Year plan"}]},
        {"layout": "table", "title": "Owners", "columns": ["Area", "Owner", "Due"], "rows": [["Hiring", "Sara", "Oct 30"], ["Launch", "Ali", "Nov 20"]]},
        {"layout": "closing", "title": "Thank you", "subtitle": "Questions and next steps"},
    ],
}


def preview(path):
    import subprocess
    folder = os.path.dirname(os.path.abspath(path)) or "."
    subprocess.run(["soffice", "--headless", "--convert-to", "pdf", "--outdir", folder, path], capture_output=True, timeout=240)
    pdf = os.path.splitext(path)[0] + ".pdf"
    if os.path.exists(pdf):
        subprocess.run(["pdftoppm", "-png", "-r", "45", pdf, os.path.join(folder, "slide")], capture_output=True, timeout=240)
        return pdf
    return ""


def main(argv):
    if len(argv) >= 3 and argv[0] == "build":
        problems = build(argv[1], argv[2])
        print("\n".join(problems) if problems else "OK: " + argv[2])
        return 0
    if argv and argv[0] == "example":
        print(json.dumps(EXAMPLE, ensure_ascii=False, indent=2))
        return 0
    if len(argv) >= 2 and argv[0] == "preview":
        pdf = preview(argv[1])
        print(("Made " + pdf + " and slide-N.png images; open them with read_file.") if pdf else "LibreOffice could not render the deck.")
        return 0
    print(__doc__)
    print("Layouts: " + ", ".join(Deck.LAYOUTS) + "\nThemes: " + ", ".join(THEMES))
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
