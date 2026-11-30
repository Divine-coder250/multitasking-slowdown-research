#!/usr/bin/env python3
"""Convert paper_draft.md into a plain, standard-academic-styled standalone HTML file."""
import re
import sys

SRC = sys.argv[1] if len(sys.argv) > 1 else "paper_draft.md"
OUT = sys.argv[2] if len(sys.argv) > 2 else "paper_draft.html"

CSS = """
@page { size: A4; margin: 2.5cm; }
body {
    font-family: "Times New Roman", Times, Georgia, serif;
    font-size: 12pt;
    line-height: 1.5;
    color: #000;
    max-width: 17cm;
    margin: 0 auto;
}
h1.title { text-align: center; font-size: 15pt; font-weight: bold; margin-bottom: 0.2em; }
.byline { text-align: center; font-size: 12pt; margin-bottom: 1.5em; }
h2 { font-size: 13pt; font-weight: bold; margin-top: 1.4em; margin-bottom: 0.5em; color: #000; }
h3 { font-size: 12pt; font-weight: bold; font-style: italic; margin-top: 1.1em; margin-bottom: 0.4em; color: #000; }
p { margin: 0 0 0.9em 0; text-align: justify; }
ul, li { margin: 0 0 0.3em 0; }
code { font-family: "Courier New", monospace; font-size: 10.5pt; }
table { border-collapse: collapse; width: 100%; margin: 0.8em 0 1.2em 0; font-size: 10.5pt; }
th, td { border: 1px solid #333; padding: 4px 8px; text-align: right; }
th:first-child, td:first-child { text-align: left; }
th { background: #eee; font-weight: bold; }
a { color: #000; text-decoration: underline; }
"""

INLINE_PATTERN = re.compile(r"(\*\*.+?\*\*|`[^`]+?`|\*[^*]+?\*)")


def esc(text):
    return (text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;"))


def inline_html(text):
    out = []
    pos = 0
    for m in INLINE_PATTERN.finditer(text):
        if m.start() > pos:
            out.append(esc(text[pos:m.start()]))
        chunk = m.group(0)
        if chunk.startswith("**"):
            out.append(f"<strong>{esc(chunk[2:-2])}</strong>")
        elif chunk.startswith("`"):
            out.append(f"<code>{esc(chunk[1:-1])}</code>")
        elif chunk.startswith("*"):
            out.append(f"<em>{esc(chunk[1:-1])}</em>")
        pos = m.end()
    if pos < len(text):
        out.append(esc(text[pos:]))
    return "".join(out)


def parse_table_rows(table_lines):
    rows = []
    for line in table_lines:
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        rows.append(cells)
    rows = [r for r in rows if not all(re.fullmatch(r":?-+:?", c) for c in r)]
    return rows


def main():
    with open(SRC) as f:
        lines = f.read().split("\n")

    body = []
    i = 0
    first_heading_done = False

    while i < len(lines):
        line = lines[i]
        stripped = line.strip()

        if not stripped:
            i += 1
            continue

        if stripped.startswith("|"):
            table_lines = []
            while i < len(lines) and lines[i].strip().startswith("|"):
                table_lines.append(lines[i])
                i += 1
            rows = parse_table_rows(table_lines)
            if rows:
                body.append("<table>")
                body.append("<tr>" + "".join(f"<th>{inline_html(c)}</th>" for c in rows[0]) + "</tr>")
                for row in rows[1:]:
                    body.append("<tr>" + "".join(f"<td>{inline_html(c)}</td>" for c in row) + "</tr>")
                body.append("</table>")
            continue

        if stripped.startswith("# "):
            if not first_heading_done:
                body.append(f'<h1 class="title">{inline_html(stripped[2:])}</h1>')
                first_heading_done = True
            i += 1
            continue
        if stripped.startswith("### "):
            body.append(f"<h3>{inline_html(stripped[4:])}</h3>")
            i += 1
            continue
        if stripped.startswith("## "):
            body.append(f"<h2>{inline_html(stripped[3:])}</h2>")
            i += 1
            continue

        if "Student ID" in stripped and not stripped.startswith("#"):
            body.append(f'<p class="byline">{inline_html(stripped)}</p>')
            i += 1
            continue

        if stripped.startswith("- "):
            list_items = []
            while i < len(lines) and (lines[i].strip().startswith("- ") or
                                        (lines[i].strip() and not lines[i].strip().startswith(("#", "|")))):
                item_line = lines[i].strip()
                if item_line.startswith("- "):
                    list_items.append(item_line[2:])
                else:
                    # continuation of the previous bullet's wrapped text
                    list_items[-1] += " " + item_line
                i += 1
                if i < len(lines) and not lines[i].strip():
                    break
            body.append("<ul>" + "".join(f"<li>{inline_html(it)}</li>" for it in list_items) + "</ul>")
            continue

        para_lines = [stripped]
        i += 1
        while i < len(lines):
            nxt = lines[i].strip()
            if not nxt or nxt.startswith("#") or nxt.startswith("|") or nxt.startswith("- "):
                break
            para_lines.append(nxt)
            i += 1
        body.append(f"<p>{inline_html(' '.join(para_lines))}</p>")

    html = f"""<!DOCTYPE html>
<html><head><meta charset="utf-8"><style>{CSS}</style></head>
<body>{''.join(body)}</body></html>"""

    with open(OUT, "w") as f:
        f.write(html)
    print(f"Wrote {OUT}")


if __name__ == "__main__":
    main()
