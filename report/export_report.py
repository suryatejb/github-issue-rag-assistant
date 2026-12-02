"""Export the checked Markdown report to PDF and, if available, DOCX."""

from __future__ import annotations

import html
import re
import subprocess
import tempfile
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from build_report import REPORT, build


def architecture_png() -> None:
    image = Image.new("RGB", (1400, 480), "white")
    draw = ImageDraw.Draw(image)
    font = ImageFont.truetype("arial.ttf", 23)
    small = ImageFont.truetype("arial.ttf", 18)
    boxes = [
        (20, 185, 190, 275, "GitHub API\nissues/comments"),
        (230, 185, 400, 275, "Frozen\nsnapshot"),
        (440, 185, 610, 275, "Token-aware\nchunking"),
        (650, 55, 820, 145, "Lexical\nindex"),
        (650, 315, 820, 405, "Semantic\nindex"),
        (860, 185, 1030, 275, "Hybrid\nsearch"),
        (1070, 185, 1380, 275, "Answer workflow\ncitation check / FastAPI"),
    ]
    for x1, y1, x2, y2, text in boxes:
        draw.rounded_rectangle((x1, y1, x2, y2), radius=10, fill="#eaf2fa",
                               outline="#29618d", width=3)
        draw.multiline_text(((x1 + x2) / 2, (y1 + y2) / 2), text,
                            font=font, anchor="mm", align="center", fill="#102a43")
    for start, end in [((190, 230), (230, 230)), ((400, 230), (440, 230)),
                       ((610, 210), (650, 100)), ((610, 250), (650, 360)),
                       ((820, 100), (860, 210)), ((820, 360), (860, 250)),
                       ((1030, 230), (1070, 230))]:
        draw.line((start, end), fill="#334155", width=3)
        x, y = end
        draw.ellipse((x - 4, y - 4, x + 4, y + 4), fill="#334155")
    draw.text((700, 450), "The paired answer experiment calls the model directly.",
              font=small, anchor="mm", fill="#102a43")
    image.save(REPORT / "figures" / "architecture.png")


def inline_html(text: str) -> str:
    text = html.escape(text)
    text = re.sub(r"\[([^\]]+)\]\(([^)]+)\)", r'<a href="\2">\1</a>', text)
    text = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", text)
    return re.sub(r"`([^`]+)`", r"<code>\1</code>", text)


def blocks(markdown: str) -> list[tuple[str, object]]:
    result: list[tuple[str, object]] = []
    lines = markdown.splitlines()
    i = 0
    while i < len(lines):
        line = lines[i]
        if not line.strip():
            i += 1
            continue
        image = re.fullmatch(r"!\[([^]]*)\]\(([^)]+)\)", line)
        if image:
            result.append(("image", (image.group(1), image.group(2))))
            i += 1
        elif line.startswith("| "):
            rows = []
            while i < len(lines) and lines[i].startswith("| "):
                cells = [x.strip().replace(r"\|", "|") for x in
                         re.split(r"(?<!\\)\|", lines[i].strip().strip("|"))]
                if not all(re.fullmatch(r":?-+:?", x) for x in cells):
                    rows.append(cells)
                i += 1
            result.append(("table", rows))
        elif line.startswith("#"):
            heading = re.match(r"^(#+) (.*)", line)
            if not heading:
                raise ValueError(f"Invalid heading: {line}")
            result.append(("heading", (len(heading.group(1)), heading.group(2))))
            i += 1
        elif line.startswith("- "):
            result.append(("bullet", line[2:]))
            i += 1
        else:
            para = [line]
            i += 1
            while i < len(lines) and lines[i].strip() and not lines[i].startswith(
                    ("#", "| ", "- ", "![")):
                para.append(lines[i])
                i += 1
            result.append(("paragraph", " ".join(para)))
    return result


def make_html(items: list[tuple[str, object]]) -> str:
    output = ["""<!doctype html><html><head><meta charset="utf-8"><style>
    @page { size: A4 landscape; margin: 15mm; }
    body { font: 11pt Arial, sans-serif; color: #172a3a; line-height: 1.35; }
    h1,h2,h3,h4 { color: #123d5e; break-after: avoid; }
    h2 { border-bottom: 1px solid #a6bccb; }
    p { margin: 0.6em 0; } code { overflow-wrap: anywhere; }
    table { border-collapse: collapse; width: 100%; font-size: 8pt; }
    th,td { border: 1px solid #a9bac6; padding: 3px 4px; text-align: left; }
    th { background: #eaf2fa; } tr { break-inside: avoid; }
    img { max-width: 100%; max-height: 160mm; object-fit: contain; }
    .figure { text-align: center; break-inside: avoid; }
    a { color: #075985; } li { margin: 3px 0; }
    </style></head><body>"""]
    for kind, value in items:
        if kind == "heading":
            level, text = value
            output.append(f"<h{level}>{inline_html(text)}</h{level}>")
        elif kind == "image":
            alt, path = value
            image_uri = (REPORT / path).resolve().as_uri()
            output.append(f'<div class="figure"><img src="{image_uri}" alt="{html.escape(alt)}"></div>')
        elif kind == "table":
            output.append("<table>")
            for idx, row in enumerate(value):
                tag = "th" if idx == 0 else "td"
                output.append("<tr>" + "".join(f"<{tag}>{inline_html(c)}</{tag}>" for c in row) + "</tr>")
            output.append("</table>")
        elif kind == "bullet":
            output.append(f"<p>• {inline_html(value)}</p>")
        else:
            output.append(f"<p>{inline_html(value)}</p>")
    return "\n".join(output) + "</body></html>"


def plain(text: str) -> str:
    text = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", text)
    return text.replace("**", "").replace("`", "")


def make_docx(items: list[tuple[str, object]]) -> None:
    try:
        from docx import Document
        from docx.shared import Inches, Pt
    except ImportError:
        print("DOCX not created: python-docx is unavailable.")
        return
    doc = Document()
    section = doc.sections[0]
    section.page_width, section.page_height = Inches(11.69), Inches(8.27)
    section.left_margin = section.right_margin = Inches(0.65)
    doc.styles["Normal"].font.size = Pt(10)
    for kind, value in items:
        if kind == "heading":
            level, text = value
            doc.add_heading(plain(text), level=min(level, 4))
        elif kind == "image":
            alt, path = value
            image = REPORT / path
            if image.suffix == ".svg":
                image = image.with_suffix(".png")
            doc.add_picture(str(image), width=Inches(8.5))
            doc.add_paragraph(alt, style="Caption")
        elif kind == "table":
            t = doc.add_table(rows=0, cols=len(value[0]))
            t.style = "Table Grid"
            for row in value:
                cells = t.add_row().cells
                for cell, text in zip(cells, row):
                    cell.text = plain(text)
                    for paragraph in cell.paragraphs:
                        for run in paragraph.runs:
                            run.font.size = Pt(8)
        else:
            doc.add_paragraph(plain(value), style="List Bullet" if kind == "bullet" else None)
    doc.save(REPORT / "REPORT.docx")
    print("Created REPORT.docx.")


def main() -> None:
    expected, _ = build()
    actual = (REPORT / "REPORT.md").read_text(encoding="utf-8")
    if actual != expected:
        raise ValueError("Report does not match verified source-derived output.")
    architecture_png()
    items = blocks(actual)
    make_docx(items)
    browser = next((p for p in [
        Path(r"C:\Program Files\Google\Chrome\Application\chrome.exe"),
        Path(r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe")
    ] if p.is_file()), None)
    if browser is None:
        raise RuntimeError("PDF export requires Chrome or Edge at its standard Windows path.")
    with tempfile.TemporaryDirectory(prefix="issue-rag-report-") as directory:
        temp = Path(directory)
        page = temp / "report.html"
        page.write_text(make_html(items), encoding="utf-8")
        result = subprocess.run([
            str(browser), "--headless", "--disable-gpu", "--disable-extensions",
            "--no-first-run", "--no-default-browser-check",
            f"--user-data-dir={temp / 'profile'}", "--no-pdf-header-footer",
            f"--print-to-pdf={REPORT / 'REPORT.pdf'}", page.as_uri()
        ], capture_output=True, text=True, timeout=120)
        if result.returncode or not (REPORT / "REPORT.pdf").is_file():
            raise RuntimeError(f"PDF export failed ({result.returncode}): {result.stderr}")
    print("Created REPORT.pdf.")


if __name__ == "__main__":
    main()
