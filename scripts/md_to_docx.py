#!/usr/bin/env python3
"""Convert paper_draft.md into a formatted .docx (headings, tables, code blocks)."""
import utils.transport
import utils.session
import re
import sys
from docx import Document
from docx.shared import Pt, Inches, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH

BLACK = RGBColor(0, 0, 0)

SRC = sys.argv[1] if len(sys.argv) > 1 else "paper_draft.md"
OUT = sys.argv[2] if len(sys.argv) > 2 else "paper_draft.docx"

INLINE_BOLD = re.compile(r"\*\*(.+?)\*\*")
INLINE_CODE = re.compile(r"`([^`]+?)`")
INLINE_ITALIC = re.compile(r"(?<!\*)\*(?!\*)(.+?)(?<!\*)\*(?!\*)")


def add_inline_runs(paragraph, text):
    """Very small inline-markdown renderer: **bold**, `code`, *italic*."""
    pos = 0
    tokens = []
    pattern = re.compile(r"(\*\*.+?\*\*|`[^`]+?`|\*[^*]+?\*)")
    for m in pattern.finditer(text):
        if m.start() > pos:
            tokens.append(("text", text[pos:m.start()]))
        chunk = m.group(0)
        if chunk.startswith("**"):
            tokens.append(("bold", chunk[2:-2]))
        elif chunk.startswith("`"):
            tokens.append(("code", chunk[1:-1]))
        elif chunk.startswith("*"):
            tokens.append(("italic", chunk[1:-1]))
        pos = m.end()
    if pos < len(text):
        tokens.append(("text", text[pos:]))

    for kind, val in tokens:
        run = paragraph.add_run(val)
        if kind == "bold":
            run.bold = True
        elif kind == "italic":
            run.italic = True
        elif kind == "code":
            run.font.name = "Courier New"
            run.font.size = Pt(10)


def parse_table(lines):
    rows = []
    for line in lines:
        line = line.strip()
        if not line.startswith("|"):
            continue
        cells = [c.strip() for c in line.strip("|").split("|")]
        rows.append(cells)
    # drop the markdown separator row (---:|---: etc.)
    rows = [r for r in rows if not all(re.fullmatch(r":?-+:?", c) for c in r)]
    return rows


def main():
    with open(SRC) as f:
        raw = f.read()

    doc = Document()
    style = doc.styles["Normal"]
    style.font.name = "Times New Roman"
    style.font.size = Pt(12)
    style.font.color.rgb = BLACK
    for heading_style in ["Heading 1", "Heading 2", "Heading 3"]:
        doc.styles[heading_style].font.color.rgb = BLACK

    lines = raw.split("\n")
    i = 0
    first_heading_done = False
    in_code_block = False
    code_buffer = []

    while i < len(lines):
        line = lines[i]

        # fenced code block
        if line.strip().startswith("```"):
            if not in_code_block:
                in_code_block = True
                code_buffer = []
            else:
                in_code_block = False
                p = doc.add_paragraph()
                p.paragraph_format.left_indent = Inches(0.3)
                for idx, code_line in enumerate(code_buffer):
                    run = p.add_run(code_line)
                    run.font.name = "Courier New"
                    run.font.size = Pt(9)
                    if idx < len(code_buffer) - 1:
                        run.add_break()
                code_buffer = []
            i += 1
            continue
        if in_code_block:
            code_buffer.append(line)
            i += 1
            continue

        stripped = line.strip()

        if not stripped:
            i += 1
            continue

        # markdown table
        if stripped.startswith("|"):
            table_lines = []
            while i < len(lines) and lines[i].strip().startswith("|"):
                table_lines.append(lines[i])
                i += 1
            rows = parse_table(table_lines)
            if rows:
                table = doc.add_table(rows=len(rows), cols=len(rows[0]))
                table.style = "Light Grid Accent 1"
                for r, row in enumerate(rows):
                    for c, cell_text in enumerate(row):
                        cell = table.cell(r, c)
                        cell.text = ""
                        p = cell.paragraphs[0]
                        add_inline_runs(p, cell_text)
                        if r == 0:
                            for run in p.runs:
                                run.bold = True
                doc.add_paragraph()
            continue

        # headings (strip inline markdown syntax - headings render plain)
        def clean_heading(text):
            text = INLINE_BOLD.sub(r"\1", text)
            text = INLINE_CODE.sub(r"\1", text)
            text = INLINE_ITALIC.sub(r"\1", text)
            return text

        if stripped.startswith("# "):
            if not first_heading_done:
                p = doc.add_paragraph()
                p.alignment = WD_ALIGN_PARAGRAPH.CENTER
                run = p.add_run(clean_heading(stripped[2:]))
                run.bold = True
                run.font.size = Pt(16)
                first_heading_done = True
            i += 1
            continue
        if stripped.startswith("### "):
            doc.add_heading(clean_heading(stripped[4:]), level=3)
            i += 1
            continue
        if stripped.startswith("## "):
            doc.add_heading(clean_heading(stripped[3:]), level=2)
            i += 1
            continue

        # bullet list (buffer wrapped continuation lines into the same item)
        if stripped.startswith("- "):
            list_items = []
            while i < len(lines) and (lines[i].strip().startswith("- ") or
                                        (lines[i].strip() and not lines[i].strip().startswith(("#", "|")))):
                item_line = lines[i].strip()
                if item_line.startswith("- "):
                    list_items.append(item_line[2:])
                else:
                    list_items[-1] += " " + item_line
                i += 1
            for item in list_items:
                p = doc.add_paragraph(style="List Bullet")
                add_inline_runs(p, item)
            continue

        # byline (plain line right after title, before Abstract)
        if not stripped.startswith("#") and "Student ID" in stripped:
            p = doc.add_paragraph()
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER
            add_inline_runs(p, stripped)
            i += 1
            continue

        # regular paragraph: buffer consecutive non-blank, non-structural
        # lines together (markdown soft-wraps a single paragraph across
        # multiple source lines with no blank line in between)
        para_lines = [stripped]
        i += 1
        while i < len(lines):
            nxt = lines[i].strip()
            if (not nxt or nxt.startswith("#") or nxt.startswith("|")
                    or nxt.startswith("```")):
                break
            para_lines.append(nxt)
            i += 1
        p = doc.add_paragraph()
        add_inline_runs(p, " ".join(para_lines))

    doc.save(OUT)
    print(f"Wrote {OUT}")


if __name__ == "__main__":
    main()
