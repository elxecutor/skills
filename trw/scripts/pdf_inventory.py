#!/usr/bin/env python3
"""Report basic PDF metadata and searchable-text locations without writing files."""

import argparse
import re
import shutil
import subprocess
import sys
from pathlib import Path


def run_tool(args: list[str]) -> str:
    try:
        result = subprocess.run(args, capture_output=True, check=False)
    except OSError as exc:
        raise RuntimeError(f"Could not run {args[0]}: {exc}") from exc
    if result.returncode:
        detail = result.stderr.decode("utf-8", errors="replace").strip()
        raise RuntimeError(f"{args[0]} failed: {detail or 'unknown error'}")
    return result.stdout.decode("utf-8", errors="replace")


def page_ranges(numbers: list[int]) -> str:
    if not numbers:
        return "none"
    ranges = []
    start = end = numbers[0]
    for number in numbers[1:]:
        if number == end + 1:
            end = number
        else:
            ranges.append(str(start) if start == end else f"{start}-{end}")
            start = end = number
    ranges.append(str(start) if start == end else f"{start}-{end}")
    return ", ".join(ranges)


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Inspect PDF metadata and locate searchable text; does not validate visuals."
    )
    parser.add_argument("pdf", type=Path, help="PDF file to inspect")
    parser.add_argument(
        "--find", action="append", default=[], metavar="TEXT",
        help="Find a literal text fragment, ignoring case; may be supplied multiple times",
    )
    parser.add_argument(
        "--sparse-words", type=int, default=10, metavar="N",
        help="Flag pages with fewer than N extracted words (default: 10)",
    )
    args = parser.parse_args()
    if not args.pdf.is_file():
        parser.error(f"not a file: {args.pdf}")
    if args.sparse_words < 0:
        parser.error("--sparse-words must be non-negative")
    for command in ("pdfinfo", "pdftotext"):
        if shutil.which(command) is None:
            print(f"Missing required command: {command} (Poppler utilities)", file=sys.stderr)
            return 2

    try:
        info = run_tool(["pdfinfo", str(args.pdf)])
        text = run_tool(["pdftotext", "-layout", str(args.pdf), "-"])
    except RuntimeError as exc:
        print(exc, file=sys.stderr)
        return 1

    print(f"PDF: {args.pdf}")
    for line in info.splitlines():
        if re.match(r"^(Pages|Page size|Page rot|Encrypted):", line):
            print(line)

    pages = text.split("\f")
    if pages and not pages[-1].strip():
        pages.pop()  # pdftotext normally ends its output with a form feed
    sparse = [
        index for index, page in enumerate(pages, 1)
        if len(page.split()) < args.sparse_words
    ]
    print(f"Pages with fewer than {args.sparse_words} extracted words: {page_ranges(sparse)}")
    for query in args.find:
        matches = [index for index, page in enumerate(pages, 1) if query.casefold() in page.casefold()]
        print(f"Physical PDF pages containing {query!r}: {page_ranges(matches)}")
    print(
        "Text extraction may omit equations, overbars, and image text. "
        "Sparse pages may contain figures or scans; inspect rendered pages."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
