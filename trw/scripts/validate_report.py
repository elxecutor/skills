#!/usr/bin/env python3
"""Check common report defects without claiming visual or technical correctness."""

import argparse
import json
import posixpath
import re
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path
from urllib.parse import unquote, urlsplit
from xml.etree import ElementTree as ET

PLACEHOLDERS = re.compile(
    r"\[\s*NEEDS VERIFICATION\b[^\]]*\]|<<TRW_[A-Z_]+>>|"
    r"\b(?:TODO|TBD|FIXME|lorem ipsum)\b",
    re.IGNORECASE,
)
HEADINGS = re.compile(r"\\(chapter|section|subsection|subsubsection)(\*?)\s*(?:\[[^\]]*\])?\s*\{([^{}]*)\}")
LEVEL = {"chapter": 1, "section": 2, "subsection": 3, "subsubsection": 4}
NS = {
    "w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main",
    "m": "http://schemas.openxmlformats.org/officeDocument/2006/math",
}
CONTENT_TYPES_NS = "http://schemas.openxmlformats.org/package/2006/content-types"
PACKAGE_RELS_NS = "http://schemas.openxmlformats.org/package/2006/relationships"
WORD_MAIN_TYPES = {
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml",
    "application/vnd.ms-word.document.macroEnabled.main+xml",
}
MAX_PACKAGE_XML_BYTES = 64 * 1024 * 1024


class Findings:
    def __init__(self) -> None:
        self.items: list[dict] = []

    def add(self, severity: str, code: str, message: str, location: str = "") -> None:
        self.items.append({"severity": severity, "code": code, "message": message, "location": location})


def uncomment(text: str) -> str:
    # Heuristic: TeX verbatim environments and custom catcodes need manual review.
    return re.sub(r"(?<!\\)%[^\n]*", "", text)


def input_arguments(text: str) -> tuple[list[str], list[str]]:
    command = re.compile(r"\\(?:input|include)(?=[\s{\\])")
    argument = re.compile(r"\\(?:input|include)(?=[\s{\\])\s*(?:\{([^{}]+)\}|([^\s{}\\%]+))")
    names, uncertain = [], []
    for match in command.finditer(text):
        parsed = argument.match(text, match.start())
        if not parsed:
            uncertain.append(match.group(0))
        else:
            names.append(parsed.group(1) or parsed.group(2))
    return names, uncertain


def read_sources(source: Path, findings: Findings) -> tuple[list[tuple[Path, str]], bool]:
    root = source.parent.resolve()
    seen: set[Path] = set()
    result: list[tuple[Path, str]] = []
    incomplete = False

    def visit(path: Path) -> None:
        nonlocal incomplete
        path = path.resolve()
        if path in seen:
            return
        seen.add(path)
        if not path.is_relative_to(root):
            incomplete = True
            findings.add("warning", "EXTERNAL_INPUT", "External include was not inspected.", str(path))
            return
        try:
            text = uncomment(path.read_text(encoding="utf-8"))
        except (OSError, UnicodeError) as exc:
            incomplete = True
            findings.add("error", "SOURCE_UNREADABLE", str(exc), str(path))
            return
        result.append((path, text))
        names, unknown = input_arguments(text)
        for command in unknown:
            incomplete = True
            findings.add("warning", "DYNAMIC_INPUT", f"Cannot resolve dynamic include: {command}", str(path))
        for name in names:
            if "\\" in name or "#" in name:
                incomplete = True
                findings.add("warning", "DYNAMIC_INPUT", f"Cannot resolve dynamic include: {name}", str(path))
                continue
            target = root / name
            if not target.suffix:
                extended = Path(str(target) + ".tex")
                if target.is_file() and extended.is_file():
                    incomplete = True
                    findings.add("warning", "AMBIGUOUS_INPUT", f"Multiple possible files for include: {name}", str(path))
                    continue
                target = extended if extended.is_file() or not target.is_file() else target
            if not target.exists():
                incomplete = True
                findings.add("error", "MISSING_INPUT", f"Included source not found: {name}", str(path))
            else:
                visit(target)

    visit(source)
    return result, incomplete


def validate_source(source: Path, findings: Findings) -> None:
    sources, sources_incomplete = read_sources(source, findings)
    labels: dict[str, str] = {}
    refs: list[tuple[str, str]] = []
    cites: list[tuple[str, str]] = []
    bibkeys: set[str] = set()
    tags: dict[str, str] = {}
    bibliography_uncertain = False
    combined = "\n".join(text for _, text in sources)
    graphic_dirs = [source.parent]
    for group in re.findall(r"\\graphicspath\s*\{((?:\s*\{[^{}]*\}\s*)+)\}", combined):
        graphic_dirs.extend(source.parent / name for name in re.findall(r"\{([^{}]*)\}", group))
    referenced_labels = {
        name.strip()
        for group in re.findall(r"\\(?:ref|eqref|pageref|autoref|cref|Cref)\s*\{([^{}]+)\}", combined)
        for name in group.split(",")
    }
    cite_everything = bool(re.search(r"\\nocite\s*\{\s*\*\s*\}", combined))

    for path, text in sources:
        location = str(path)
        for match in PLACEHOLDERS.finditer(text):
            line = text.count("\n", 0, match.start()) + 1
            findings.add("error", "PLACEHOLDER", match.group(0), f"{location}:{line}")
        for label in re.findall(r"\\label\s*\{([^{}]+)\}", text):
            if label in labels:
                findings.add("error", "DUPLICATE_LABEL", f"Duplicate label {label!r}; first in {labels[label]}.", location)
            else:
                labels[label] = location
        for names in re.findall(r"\\(?:ref|eqref|pageref|autoref|cref|Cref)\s*\{([^{}]+)\}", text):
            refs.extend((name.strip(), location) for name in names.split(",") if name.strip())
        for names in re.findall(r"\\cite[a-zA-Z*]*(?:\s*\[[^\]]*\]){0,2}\s*\{([^{}]+)\}", text):
            cites.extend((name.strip(), location) for name in names.split(",") if name.strip() and name.strip() != "*")
        for names in re.findall(r"\\nocite\s*\{([^{}]+)\}", text):
            cites.extend((name.strip(), location) for name in names.split(",") if name.strip() and name.strip() != "*")
        bibkeys.update(re.findall(r"\\bibitem(?:\[[^\]]*\])?\s*\{([^{}]+)\}", text))
        for tag in re.findall(r"\\tag\*?\s*\{([^{}]+)\}", text):
            if tag in tags:
                findings.add(
                    "warning", "DUPLICATE_EQUATION_TAG",
                    f"Repeated manual equation tag {tag!r}; first in {tags[tag]}.", location,
                )
            else:
                tags[tag] = location

        headings = list(HEADINGS.finditer(text))
        for index, heading in enumerate(headings):
            if re.match(r"^\s*\d+(?:\.\d+)*[\s.]", heading.group(3)):
                findings.add(
                    "warning", "MANUAL_HEADING_NUMBER",
                    f"Heading includes a typed number: {heading.group(3)!r}; check for duplicate numbering.",
                    location,
                )
            following = headings[index + 1] if index + 1 < len(headings) else None
            if following and LEVEL[following.group(1)] > LEVEL[heading.group(1)]:
                continue  # Subheadings can supply a chapter/section's content.
            body = text[heading.end():following.start() if following else len(text)]
            body = re.sub(r"\\(?:label|addcontentsline)\s*(?:\{[^{}]*\}\s*)+", "", body)
            body = re.sub(r"\\(?:begin|end)\s*\{[^{}]+\}", "", body)
            body = re.sub(
                r"\\(?:clearpage|cleardoublepage|newpage|phantomsection|appendix|frontmatter|mainmatter|backmatter)\b",
                "",
                body,
            ).strip()
            if not body:
                findings.add("warning", "EMPTY_HEADING", f"Possibly empty heading: {heading.group(3)!r}.", location)

        for environment, name in (("figure", "Figure"), ("table", "Table")):
            pattern = rf"\\begin\s*\{{{environment}\*?\}}.*?\\end\s*\{{{environment}\*?\}}"
            for match in re.finditer(pattern, text, re.DOTALL):
                block = match.group(0)
                if not re.search(r"\\caption(?:\[[^\]]*\])?\s*\{", block):
                    findings.add("warning", "MISSING_CAPTION", f"{name} environment has no detectable caption.", location)
                if not re.search(r"\\label\s*\{", block):
                    findings.add("warning", "MISSING_LABEL", f"{name} environment has no detectable label.", location)
                for label in re.findall(r"\\label\s*\{([^{}]+)\}", block):
                    if label not in referenced_labels:
                        findings.add(
                            "warning", "UNREFERENCED_FLOAT",
                            f"{name} label {label!r} has no detectable text reference.", location,
                        )
                if re.search(r"\\caption(?:\[[^\]]*\])?\s*\{\s*(?:Figure|Table)\s+\d", block, re.IGNORECASE):
                    findings.add(
                        "warning", "MANUAL_CAPTION_NUMBER",
                        f"{name} caption appears to include a typed number; check for duplicate numbering.", location,
                    )
                if environment == "figure" and re.search(r"\\includegraphics", block):
                    if block.find(r"\caption") != -1 and block.find(r"\caption") < block.find(r"\includegraphics"):
                        findings.add("warning", "CAPTION_PLACEMENT", "Figure caption precedes image; check the required style.", location)

        for image in re.findall(r"\\includegraphics(?:\s*\[[^\]]*\])?\s*\{([^{}]+)\}", text):
            if "\\" in image or "#" in image:
                findings.add("warning", "DYNAMIC_IMAGE", f"Cannot resolve dynamic image path: {image}", location)
                continue
            bases = [directory / image for directory in graphic_dirs]
            candidates = [
                candidate
                for base in bases
                for candidate in ([base] if base.suffix else [
                    base.with_suffix(ext) for ext in (".pdf", ".png", ".jpg", ".jpeg", ".eps")
                ])
            ]
            if not any(candidate.is_file() for candidate in candidates):
                findings.add("error", "MISSING_IMAGE", f"Figure file not found: {image}", location)

        bibliography_names = re.findall(r"\\bibliography\s*\{([^{}]+)\}", text)
        bibliography_names += re.findall(r"\\addbibresource(?:\[[^\]]*\])?\s*\{([^{}]+)\}", text)
        for group in bibliography_names:
            for name in (part.strip() for part in group.split(",")):
                if not name or "\\" in name:
                    bibliography_uncertain = True
                    continue
                bib = source.parent / name
                if not bib.suffix:
                    bib = bib.with_suffix(".bib")
                try:
                    bibtext = bib.read_text(encoding="utf-8")
                except (OSError, UnicodeError):
                    bibliography_uncertain = True
                    findings.add("warning", "BIB_UNCHECKED", f"Could not inspect bibliography: {bib}", location)
                    continue
                bibkeys.update(re.findall(r"@\s*(?!comment\b|string\b|preamble\b)\w+\s*[{(]\s*([^,\s]+)", bibtext, re.IGNORECASE))

    external = sources_incomplete or bool(re.search(r"\\externaldocument(?:\[[^\]]*\])?\s*\{", combined))
    for ref, location in refs:
        if ref not in labels:
            severity = "warning" if external else "error"
            findings.add(severity, "UNRESOLVED_REF", f"No inspected label for reference {ref!r}.", location)
    for cite, location in cites:
        if cite not in bibkeys:
            severity = "warning" if bibliography_uncertain or sources_incomplete else "error"
            findings.add(severity, "UNRESOLVED_CITE", f"No inspected bibliography entry for citation {cite!r}.", location)
    if not cite_everything:
        used = {cite for cite, _ in cites}
        for unused in sorted(bibkeys - used):
            findings.add(
                "warning", "UNUSED_BIB_ENTRY",
                f"Reference {unused!r} has no detectable citation; verify required style and any indirect uses.",
                str(source),
            )


def run_external(command: list[str]) -> subprocess.CompletedProcess:
    return subprocess.run(command, stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=False)


def inspect_blank_pages(pdf: Path, page_count: int, findings: Findings) -> None:
    if not shutil.which("pdftoppm"):
        findings.add("warning", "NO_RENDERER", "pdftoppm is unavailable; blank-page rendering was skipped.", str(pdf))
        return
    for page in range(1, page_count + 1):
        result = run_external([
            "pdftoppm", "-f", str(page), "-l", str(page), "-scale-to", "500",
            "-gray", "-singlefile", str(pdf),
        ])
        if result.returncode:
            findings.add("warning", "RENDER_FAILED", f"Could not render physical page {page}.", str(pdf))
            continue
        header = re.match(rb"P5\s+(\d+)\s+(\d+)\s+255\s", result.stdout)
        if not header:
            findings.add("warning", "RENDER_FORMAT", f"Could not analyse physical page {page}.", str(pdf))
            continue
        width, height = map(int, header.groups())
        pixels = result.stdout[header.end():]
        if len(pixels) != width * height:
            findings.add("warning", "RENDER_FORMAT", f"Unexpected raster size on physical page {page}.", str(pdf))
            continue
        dark = sum(pixel < 230 for pixel in pixels)
        if dark / len(pixels) < 0.001:
            findings.add(
                "warning", "POSSIBLY_BLANK_PAGE",
                f"Physical page {page} has very little dark content; inspect it visually.",
                str(pdf),
            )


def validate_pdf(pdf: Path, findings: Findings, render_blank: bool) -> None:
    if not pdf.is_file():
        findings.add("error", "PDF_MISSING", "PDF file not found.", str(pdf))
        return
    if not shutil.which("pdfinfo") or not shutil.which("pdftotext"):
        findings.add("warning", "POPPLER_MISSING", "pdfinfo/pdftotext unavailable; PDF checks skipped.", str(pdf))
        return
    info = run_external(["pdfinfo", str(pdf)])
    if info.returncode:
        findings.add("error", "PDF_INVALID", info.stderr.decode(errors="replace").strip(), str(pdf))
        return
    match = re.search(r"^Pages:\s*(\d+)", info.stdout.decode(errors="replace"), re.MULTILINE)
    if not match:
        findings.add("warning", "PAGE_COUNT_UNKNOWN", "Could not read PDF page count.", str(pdf))
        return
    pages = int(match.group(1))
    extracted = run_external(["pdftotext", "-layout", str(pdf), "-"])
    if extracted.returncode:
        findings.add("warning", "PDF_TEXT_UNAVAILABLE", "Text extraction failed; inspect the PDF visually.", str(pdf))
    else:
        text = extracted.stdout.decode("utf-8", errors="replace")
        for page, content in enumerate(text.split("\f")[:pages], 1):
            if PLACEHOLDERS.search(content):
                findings.add("error", "PDF_PLACEHOLDER", f"Draft marker on physical page {page}.", str(pdf))
            if "??" in content:
                findings.add("warning", "PDF_QUESTION_MARKS", f"Possible unresolved reference on physical page {page}.", str(pdf))
            if not content.strip():
                findings.add("warning", "PDF_NO_TEXT", f"No extractable text on physical page {page}; it may contain graphics or a scan.", str(pdf))
    if render_blank:
        inspect_blank_pages(pdf, pages, findings)


def package_xml(archive: zipfile.ZipFile, name: str) -> ET.Element:
    info = archive.getinfo(name)
    if info.file_size > MAX_PACKAGE_XML_BYTES:
        raise ValueError(f"Package XML exceeds the inspection limit: {name}")
    return ET.fromstring(archive.read(info))


def relationship_target(target: str, source_part: str) -> str:
    parsed = urlsplit(target)
    if parsed.scheme or parsed.netloc or parsed.query:
        raise ValueError(f"Internal relationship has an external or invalid target: {target}")
    path = unquote(parsed.path)
    if not path:
        if source_part and parsed.fragment:
            return source_part
        raise ValueError("Internal relationship has an empty target.")
    if path.startswith("/"):
        resolved = posixpath.normpath(path.lstrip("/"))
    else:
        resolved = posixpath.normpath(posixpath.join(posixpath.dirname(source_part), path))
    if resolved in ("", ".", "..") or resolved.startswith("../"):
        raise ValueError(f"Relationship escapes the package: {target}")
    return resolved


def package_relationships(
    archive: zipfile.ZipFile, part: str, source_part: str
) -> list[tuple[str, str, str, bool]]:
    root = package_xml(archive, part)
    if root.tag != f"{{{PACKAGE_RELS_NS}}}Relationships":
        raise ValueError(f"Invalid relationships root in {part}.")
    relationships = []
    seen = set()
    names = set(archive.namelist())
    for item in root:
        if item.tag != f"{{{PACKAGE_RELS_NS}}}Relationship":
            raise ValueError(f"Unexpected relationship entry in {part}.")
        identifier, kind, target = item.get("Id"), item.get("Type"), item.get("Target")
        mode = item.get("TargetMode", "Internal")
        if not identifier or not kind or not target or identifier in seen or mode not in ("Internal", "External"):
            raise ValueError(f"Invalid or duplicate relationship in {part}.")
        seen.add(identifier)
        is_external = mode == "External"
        resolved = target if is_external else relationship_target(target, source_part)
        if not is_external and resolved not in names:
            raise ValueError(f"Missing internal relationship target: {resolved}")
        relationships.append((identifier, kind, resolved, is_external))
    return relationships


def package_content_types(archive: zipfile.ZipFile) -> tuple[dict[str, str], dict[str, str]]:
    root = package_xml(archive, "[Content_Types].xml")
    if root.tag != f"{{{CONTENT_TYPES_NS}}}Types":
        raise ValueError("Invalid package content-types root.")
    defaults: dict[str, str] = {}
    overrides: dict[str, str] = {}
    for item in root:
        content_type = item.get("ContentType")
        if not content_type:
            raise ValueError("A package content type is empty.")
        if item.tag == f"{{{CONTENT_TYPES_NS}}}Default":
            extension = item.get("Extension", "").lower()
            if not extension or "/" in extension or "." in extension or extension in defaults:
                raise ValueError("Invalid or duplicate default package content type.")
            defaults[extension] = content_type
        elif item.tag == f"{{{CONTENT_TYPES_NS}}}Override":
            raw_part = item.get("PartName", "")
            part = unquote(raw_part).lstrip("/")
            if (
                not raw_part.startswith("/") or not part
                or posixpath.normpath(part) != part or part in overrides
            ):
                raise ValueError("Invalid or duplicate package content-type override.")
            overrides[part] = content_type
        else:
            raise ValueError("Unexpected package content-type entry.")
    return defaults, overrides


def declared_content_type(part: str, defaults: dict[str, str], overrides: dict[str, str]) -> str | None:
    extension = posixpath.basename(part).rpartition(".")[2].lower()
    return overrides.get(part) or defaults.get(extension)


def validate_docx(docx: Path, findings: Findings) -> None:
    if not docx.is_file():
        findings.add("error", "DOCX_MISSING", "Word file not found.", str(docx))
        return
    try:
        with zipfile.ZipFile(docx) as archive:
            names = archive.namelist()
            if len(names) != len(set(names)):
                raise ValueError("The Word package contains duplicate part names.")
            required = {"[Content_Types].xml", "_rels/.rels"}
            missing = required.difference(names)
            if missing:
                raise KeyError("Missing Word package components: " + ", ".join(sorted(missing)))
            defaults, overrides = package_content_types(archive)
            if declared_content_type("_rels/.rels", defaults, overrides) != "application/vnd.openxmlformats-package.relationships+xml":
                raise ValueError("The package relationships content type is missing or invalid.")
            package_rels = package_relationships(archive, "_rels/.rels", "")
            main = [
                item for item in package_rels
                if item[1].endswith("/officeDocument") and not item[3]
            ]
            if len(main) != 1:
                raise ValueError("The package must have exactly one internal officeDocument relationship.")
            main_part = main[0][2]
            main_type = declared_content_type(main_part, defaults, overrides)
            if main_type not in WORD_MAIN_TYPES:
                raise ValueError("The main Word document content type is missing or invalid.")
            if main_type == "application/vnd.ms-word.document.macroEnabled.main+xml":
                findings.add("warning", "DOCX_MACRO_ENABLED", "The Word document is macro-enabled.", str(docx))
            root = package_xml(archive, main_part)
            word_ns = root.tag.partition("}")[0].lstrip("{")
            if word_ns not in (
                NS["w"], "http://purl.oclc.org/ooxml/wordprocessingml/main"
            ) or root.tag != f"{{{word_ns}}}document":
                raise ValueError("The main document does not contain a WordprocessingML document.")
            if root.find(f"{{{word_ns}}}body") is None:
                raise ValueError("The main Word document has no body.")
            namespaces = dict(NS, w=word_ns)
            if word_ns != NS["w"]:
                namespaces["m"] = "http://purl.oclc.org/ooxml/officeDocument/math"
            main_dir, main_name = posixpath.split(main_part)
            main_rels_part = posixpath.join(main_dir, "_rels", main_name + ".rels")
            if main_rels_part in names:
                if declared_content_type(main_rels_part, defaults, overrides) != "application/vnd.openxmlformats-package.relationships+xml":
                    raise ValueError("The document relationships content type is missing or invalid.")
                relationships = package_relationships(archive, main_rels_part, main_part)
            else:
                relationships = []
            for _, _, target, is_external in package_rels + relationships:
                if not is_external and not declared_content_type(target, defaults, overrides):
                    raise ValueError(f"Missing content type for relationship target: {target}")
            relationship_ids = {item[0] for item in relationships}
            relationship_namespaces = {
                "http://schemas.openxmlformats.org/officeDocument/2006/relationships",
                "http://purl.oclc.org/ooxml/officeDocument/relationships",
            }
            for element in root.iter():
                for attribute, value in element.attrib.items():
                    namespace, _, local = attribute.lstrip("{").partition("}")
                    if namespace in relationship_namespaces and local in ("id", "embed", "link"):
                        if value not in relationship_ids:
                            raise ValueError(f"Missing document relationship: {value}")
            paragraphs = root.findall(".//w:p", namespaces)
            text = "\n".join(
                "".join(element.text or "" for element in paragraph.findall(".//w:t", namespaces))
                for paragraph in paragraphs
            )
            if PLACEHOLDERS.search(text):
                findings.add("error", "DOCX_PLACEHOLDER", "Word document contains a visible draft marker.", str(docx))
            if "??" in text:
                findings.add("warning", "DOCX_QUESTION_MARKS", "Possible unresolved reference in Word text.", str(docx))
            for match in re.finditer(r"\[(?:eq|fig|tab|sec|chap|ch|lst):[^\]\s]+\]", text, re.IGNORECASE):
                findings.add(
                    "warning", "DOCX_UNRESOLVED_CROSSREF",
                    f"Possible unresolved converted cross-reference: {match.group(0)}.", str(docx),
                )
            for paragraph in paragraphs:
                style = paragraph.find("w:pPr/w:pStyle", namespaces)
                if style is None:
                    continue
                style_name = style.get(f"{{{word_ns}}}val", "")
                if style_name not in ("ImageCaption", "TableCaption"):
                    continue
                caption = "".join(element.text or "" for element in paragraph.findall(".//w:t", namespaces))
                fields = " ".join(
                    (element.text or "") + " " + element.get(f"{{{word_ns}}}instr", "")
                    for element in paragraph.iter()
                )
                if not re.search(r"\b(?:Figure|Fig\.?|Table)\s+\d", caption, re.IGNORECASE) and not re.search(r"\bSEQ\b", fields):
                    findings.add(
                        "warning", "DOCX_CAPTION_NUMBER",
                        f"Caption may lack a figure/table number: {caption[:100]!r}.", str(docx),
                    )
            if not text.strip() and not root.findall(".//m:oMath", namespaces):
                findings.add("warning", "DOCX_NO_TEXT", "No ordinary text or equations found in Word document.", str(docx))
            if root.findall(".//m:oMath", namespaces):
                findings.add("warning", "DOCX_MATH_REVIEW", "Word equations exist; verify their symbols and numbering visually.", str(docx))
    except (OSError, KeyError, ValueError, zipfile.BadZipFile, ET.ParseError) as exc:
        findings.add("error", "DOCX_INVALID", f"Cannot read Word document: {exc}", str(docx))


def validate_log(log: Path, findings: Findings) -> None:
    try:
        text = log.read_text(encoding="utf-8", errors="replace")
    except OSError as exc:
        findings.add("error", "LOG_UNREADABLE", str(exc), str(log))
        return
    patterns = (
        (r"Overfull \\[hv]box[^\n]*", "OVERFULL_BOX"),
        (r"Float too large[^\n]*", "FLOAT_TOO_LARGE"),
        (r"LaTeX Warning: (?:Reference|Citation)[^\n]*undefined[^\n]*", "LATEX_UNDEFINED"),
        (r"LaTeX Warning: There were undefined references[^\n]*", "LATEX_UNDEFINED"),
        (r"Rerun to get cross-references right[^\n]*", "LATEX_RERUN"),
    )
    for pattern, code in patterns:
        for match in re.finditer(pattern, text, re.IGNORECASE):
            findings.add("warning", code, match.group(0), str(log))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, help="Root LaTeX source")
    parser.add_argument("--pdf", type=Path)
    parser.add_argument("--docx", type=Path)
    parser.add_argument("--log", type=Path, help="Final LaTeX log")
    parser.add_argument("--render-blank-check", action="store_true", help="Rasterise PDF pages to flag likely blank pages")
    parser.add_argument("--json", action="store_true", help="Print machine-readable findings")
    args = parser.parse_args()
    if not any((args.source, args.pdf, args.docx, args.log)):
        parser.error("provide at least one of --source, --pdf, --docx, or --log")
    if args.render_blank_check and not args.pdf:
        parser.error("--render-blank-check requires --pdf")
    findings = Findings()
    if args.source:
        validate_source(args.source.expanduser().resolve(), findings)
    if args.pdf:
        validate_pdf(args.pdf.expanduser().resolve(), findings, args.render_blank_check)
    if args.docx:
        validate_docx(args.docx.expanduser().resolve(), findings)
    if args.log:
        validate_log(args.log.expanduser().resolve(), findings)
    errors = sum(item["severity"] == "error" for item in findings.items)
    warnings = len(findings.items) - errors
    boundary = (
        "Automated checks do not verify technical truth, image contents, equation rendering, "
        "pagination rules, accessibility or submission readiness. Inspect the final document."
    )
    if args.json:
        print(json.dumps({"errors": errors, "warnings": warnings, "findings": findings.items, "limitation": boundary}, indent=2))
    else:
        for item in findings.items:
            where = f" [{item['location']}]" if item["location"] else ""
            print(f"{item['severity'].upper()} {item['code']}{where}: {item['message']}")
        print(f"Automated findings: {errors} error(s), {warnings} warning(s).")
        print(boundary)
    return 1 if errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
