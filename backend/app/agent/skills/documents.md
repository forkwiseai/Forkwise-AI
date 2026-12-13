---
name: documents
title: Word, Excel, PowerPoint and PDF files
category: Documents
description: Create professional docx, xlsx, pptx and pdf files (Persian right to left included) with pagekit and slidekit, and check them visually before handing over. Use when the user wants a document file.
---
# Word, Excel, PowerPoint and PDF files

## PDF reports, guides, training material, proposals: pagekit (the default)
Write the content as Markdown, then print it with Chromium through pagekit (/opt/forkwise/pagekit.py, or
/workspace/.forkwise/pagekit.py once this skill is loaded). Persian letters join and run right to left exactly as in a
browser. Never print Persian with reportlab, fpdf or pandoc+LaTeX: they print it broken, reversed or as boxes.
1. `python3 .forkwise/pagekit.py example` shows every block it understands. Write report.md in one write_file
   (in parts of about 250 lines if it is long): ## sections, ### sub-sections, tables, and these blocks:
   `::: key` (the one message to remember), `::: note`, `::: tip`, `::: warning` callouts (close each with `:::`),
   `::: cards` with a `### title` + one short paragraph per card, `::: columns`, and ```chart {"type": "bar|hbar|donut",
   "title": "..", "labels": [..], "values": [..]}``` for numbers. Pictures: ![caption](images/x.jpg).
2. `python3 .forkwise/pagekit.py pdf report.md report.pdf --title "..." --subtitle "..." --author "..." --date "..." --toc`
   (--theme ocean|ivory|forest|sunset|graphite, --landscape). It adds a full-page cover, a table of contents and page
   numbers, and prints problems (empty pages) if there are any.
3. Look at it: `pdftoppm -png -r 50 -f 1 -l 3 report.pdf page` and open the PNGs with read_file. Fix report.md, print again.
4. The same Markdown also gives a Word file (`pagekit.py docx report.md report.docx --title ".."`, right to left for
   Persian) and a web page (`pagekit.py html report.md report.html`). Hand over with show_file.
Write real content: for experts (for example certified project managers) go deep, with examples, comparisons and
practical steps, not a page of generic headings.

## PowerPoint
Load the presentations skill (use_skill presentations): slidekit builds a designed, animated deck from a JSON outline.

## Word (python-docx), when the user needs a Word file with special formatting
- Use real heading styles (Heading 1, 2) so the document has a navigation pane and a table of contents works. Set the base font and size once in the Normal style.
- Tables with a header row style, consistent column widths, no empty paragraphs used as spacing (use paragraph spacing instead).
- For Persian or Arabic text set right-to-left on paragraphs (w:bidi) and runs (w:rtl) and use Vazirmatn.

## Excel (openpyxl or xlsxwriter)
- One table per sheet starting at A1, bold frozen header row, autofilter, column widths that fit, number formats for money, percent and dates.
- Use real formulas for totals so the sheet stays live, and named ranges or a separate Inputs sheet for assumptions.
- Charts with xlsxwriter when the user wants them inside Excel. For Persian sheets set the sheet right to left (ws.sheet_view.rightToLeft = True).

## Other PDF work
Merge, split or extract with pypdf. Read text with pdftotext.

## Always check the result
Render pages to images and look at them before sending (pdftoppm, or soffice --headless --convert-to pdf for
.docx/.pptx first). Then give the user the file with show_file.
