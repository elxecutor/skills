#!/usr/bin/env python3
"""Create the optional Pandoc Word reference template; requires Pandoc and python-docx."""

import argparse
import io
import shutil
import subprocess
import sys
from pathlib import Path


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--pandoc", default="pandoc")
    parser.add_argument("--overwrite", action="store_true")
    args = parser.parse_args()
    requested = args.output.expanduser()
    target = requested.parent.resolve() / requested.name
    if target.is_symlink():
        print(f"Refusing to replace a symbolic link: {target}", file=sys.stderr)
        return 1
    if target.exists() and not args.overwrite:
        print(f"Refusing to overwrite {target}; choose a fresh path or use --overwrite.", file=sys.stderr)
        return 1
    pandoc = shutil.which(args.pandoc)
    if not pandoc:
        print("Pandoc not found; supply its path with --pandoc.", file=sys.stderr)
        return 1
    try:
        from docx import Document
        from docx.enum.text import WD_ALIGN_PARAGRAPH
        from docx.oxml import OxmlElement
        from docx.oxml.ns import qn
        from docx.shared import Mm, Pt, RGBColor
    except ImportError:
        print("Creating the reference template requires python-docx.", file=sys.stderr)
        return 1
    result = subprocess.run(
        [pandoc, "--print-default-data-file", "reference.docx"],
        capture_output=True, check=False,
    )
    if result.returncode:
        print(result.stderr.decode(errors="replace"), file=sys.stderr)
        return 1
    doc = Document(io.BytesIO(result.stdout))
    normal = doc.styles["Normal"]
    normal.font.name = "Times New Roman"
    normal.font.size = Pt(12)
    normal.font.color.rgb = RGBColor(0, 0, 0)
    normal.paragraph_format.line_spacing = 2.0
    for index, size in ((1, 16), (2, 14), (3, 12)):
        style = doc.styles[f"Heading {index}"]
        style.font.name = "Times New Roman"
        style.font.size = Pt(size)
        style.font.bold = True
        style.font.color.rgb = RGBColor(0, 0, 0)
        style.paragraph_format.keep_with_next = True
        style.paragraph_format.page_break_before = index == 1
    for name in ("Caption", "Image Caption", "Table Caption"):
        try:
            style = doc.styles[name]
        except KeyError:
            continue
        style.font.name = "Times New Roman"
        style.font.size = Pt(10)
        style.font.color.rgb = RGBColor(0, 0, 0)
    for section in doc.sections:
        section.page_width, section.page_height = Mm(210), Mm(297)
        section.left_margin, section.right_margin = Mm(38), Mm(25)
        section.top_margin, section.bottom_margin = Mm(25), Mm(25)
        footer = section.footer.paragraphs[0]
        footer.alignment = WD_ALIGN_PARAGRAPH.CENTER
        field = OxmlElement("w:fldSimple")
        field.set(qn("w:instr"), "PAGE")
        footer._p.append(field)
    settings = doc.settings.element
    update = settings.find(qn("w:updateFields"))
    if update is None:
        update = OxmlElement("w:updateFields")
        settings.append(update)
    update.set(qn("w:val"), "true")

    # Pandoc ignores reference-document body text; make the file useful to open
    # directly as an explicitly incomplete starting document as well.
    body = doc._element.body
    for child in list(body):
        if child.tag != qn("w:sectPr"):
            body.remove(child)
    doc.add_paragraph("[NEEDS VERIFICATION: report title]", style="Title")
    doc.add_paragraph("[NEEDS VERIFICATION: author and date]", style="Subtitle")
    for heading, prompt in (
        ("Abstract", "purpose, method, supported findings and conclusion"),
        ("Introduction", "background, problem, objectives and scope"),
        ("Methodology", "actual materials, procedure and assumptions"),
        ("Results and Discussion", "supported results and interpretation"),
        ("Conclusions and Recommendations", "evidence-based conclusions and actions"),
        ("References", "verified sources cited in the text"),
    ):
        doc.add_heading(heading, level=1)
        doc.add_paragraph(f"[NEEDS VERIFICATION: {prompt}]")
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open("wb" if args.overwrite else "xb") as handle:
        doc.save(handle)
    print(f"Created Word reference template: {target}")
    print("Configure contents, section breaks and Roman/Arabic numbering for the actual assignment.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
