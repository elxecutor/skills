#!/usr/bin/env python3
"""Self-contained smoke and regression tests for the report helpers."""

import json
import os
import shutil
import struct
import subprocess
import sys
import tempfile
import unittest
import zlib
from pathlib import Path
from zipfile import ZipFile

SKILL = Path(__file__).resolve().parent.parent
BUILD = SKILL / "scripts" / "build_report.py"
VALIDATE = SKILL / "scripts" / "validate_report.py"


def cli(script: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, str(script), *map(str, args)],
        capture_output=True, text=True, check=False,
    )


def write_png(path: Path) -> None:
    def chunk(kind: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))

    width, height = 16, 16
    raw = b"".join(b"\0" + (b"\x20\x20\x20" * width) for _ in range(height))
    image = (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0))
        + chunk(b"IDAT", zlib.compress(raw))
        + chunk(b"IEND", b"")
    )
    path.write_bytes(image)


def write_minimal_docx(path: Path, document: str) -> None:
    content_types = (
        '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
        '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
        '<Default Extension="xml" ContentType="application/xml"/>'
        '<Override PartName="/word/document.xml" '
        'ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>'
        '</Types>'
    )
    relationships = (
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" '
        'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" '
        'Target="word/document.xml"/>'
        '</Relationships>'
    )
    with ZipFile(path, "w") as archive:
        archive.writestr("[Content_Types].xml", content_types)
        archive.writestr("_rels/.rels", relationships)
        archive.writestr("word/document.xml", document)


def pandoc_path() -> str | None:
    configured = os.environ.get("TRW_TEST_PANDOC")
    if configured:
        return shutil.which(configured)
    if shutil.which("pandoc"):
        return shutil.which("pandoc")
    try:
        import pypandoc
        return pypandoc.get_pandoc_path()
    except (ImportError, OSError, RuntimeError):
        return None


class PipelineTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory(prefix="trw-test-")
        self.root = Path(self.temp.name)

    def tearDown(self) -> None:
        self.temp.cleanup()

    def test_all_skeleton_types_and_no_overwrite(self) -> None:
        for kind in ("siwes", "research", "design", "simulation", "experimental"):
            target = self.root / kind / "main.tex"
            result = cli(
                BUILD, "init", "--type", kind, "--output", target,
                "--title", "A & B", "--author", "A_B",
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            original = target.read_text()
            self.assertIn(r"A \& B", original)
            self.assertIn(r"A\_B", original)
            self.assertIn("[NEEDS VERIFICATION:", original)
            self.assertIn("% Evidence needed:", original)
            repeat = cli(BUILD, "init", "--type", kind, "--output", target)
            self.assertNotEqual(repeat.returncode, 0)
            self.assertEqual(target.read_text(), original)

    def test_validator_detects_defects(self) -> None:
        source = self.root / "bad.tex"
        source.write_text(
            "\\documentclass{report}\n"
            "\\begin{document}\n"
            "\\chapter{Introduction}\n"
            "\\section{Empty}\n"
            "\\section{Results}\n"
            "[NEEDS VERIFICATION: result] See \\ref{missing} and \\cite{unknown}.\n"
            "\\begin{equation} x=1 \\tag{2} \\end{equation}\n"
            "\\begin{equation} y=2 \\tag{2} \\end{equation}\n"
            "\\begin{figure}\\includegraphics{missing.png}\\end{figure}\n"
            "\\label{same}\\label{same}\n"
            "\\end{document}\n"
        )
        result = cli(VALIDATE, "--source", source, "--json")
        self.assertEqual(result.returncode, 1, result.stdout)
        report = json.loads(result.stdout)
        codes = {item["code"] for item in report["findings"]}
        for code in (
            "PLACEHOLDER", "UNRESOLVED_REF", "UNRESOLVED_CITE", "DUPLICATE_LABEL",
            "DUPLICATE_EQUATION_TAG", "EMPTY_HEADING", "MISSING_IMAGE", "MISSING_CAPTION",
        ):
            self.assertIn(code, codes)

    def test_refuses_to_overwrite_symlinks(self) -> None:
        victim = self.root / "unrelated.txt"
        victim.write_text("preserve this")
        link = self.root / "main.tex"
        link.symlink_to(victim)
        attempted = cli(BUILD, "init", "--type", "research", "--output", link, "--overwrite")
        self.assertNotEqual(attempted.returncode, 0)
        self.assertEqual(victim.read_text(), "preserve this")

    def test_refuses_to_overwrite_included_source(self) -> None:
        chapter = self.root / "chapters" / "one.tex"
        chapter.parent.mkdir()
        chapter.write_text("Original included chapter.\n")
        source = self.root / "main.tex"
        source.write_text(
            "\\documentclass{report}\n\\begin{document}\n"
            "\\input{chapters/one}\n\\end{document}\n"
        )
        attempted = cli(
            BUILD, "build", source, "--output-dir", chapter.parent,
            "--formats", "tex", "--name", "one", "--overwrite",
        )
        self.assertNotEqual(attempted.returncode, 0, attempted.stdout)
        self.assertEqual(chapter.read_text(), "Original included chapter.\n")

    def test_refuses_to_overwrite_hardlinked_unbraced_input(self) -> None:
        chapter = self.root / "chapter.tex"
        chapter.write_text("Original included chapter.\n")
        alias = self.root / "output" / "copy.tex"
        alias.parent.mkdir()
        os.link(chapter, alias)
        source = self.root / "main.tex"
        source.write_text(
            "\\documentclass{report}\n\\begin{document}\n"
            "\\input chapter.tex\n\\end{document}\n"
        )
        attempted = cli(
            BUILD, "build", source, "--output-dir", alias.parent,
            "--formats", "tex", "--name", "copy", "--overwrite",
        )
        self.assertNotEqual(attempted.returncode, 0, attempted.stdout)
        self.assertEqual(chapter.read_text(), "Original included chapter.\n")

    def test_refuses_to_overwrite_dynamic_input_paths(self) -> None:
        source = self.root / "main.tex"
        source.write_text(
            "\\documentclass{report}\n\\begin{document}\n"
            "\\input{\\chapterfile}\n\\end{document}\n"
        )
        target = self.root / "output" / "main.tex"
        target.parent.mkdir()
        target.write_text("Existing user content.\n")
        attempted = cli(
            BUILD, "build", source, "--output-dir", target.parent,
            "--formats", "tex", "--overwrite",
        )
        self.assertNotEqual(attempted.returncode, 0, attempted.stdout)
        self.assertEqual(target.read_text(), "Existing user content.\n")

    def test_refuses_to_overwrite_input_graphic(self) -> None:
        figures = self.root / "figures"
        figures.mkdir()
        image = figures / "plot.pdf"
        image.write_bytes(b"Original figure data.")
        source = self.root / "main.tex"
        source.write_text(
            "\\documentclass{report}\n\\usepackage{graphicx}\n"
            "\\begin{document}\\includegraphics{figures/plot.pdf}\\end{document}\n"
        )
        attempted = cli(
            BUILD, "build", source, "--output-dir", figures,
            "--formats", "pdf", "--name", "plot", "--overwrite",
        )
        self.assertNotEqual(attempted.returncode, 0, attempted.stdout)
        self.assertEqual(image.read_bytes(), b"Original figure data.")

    def test_external_include_makes_unresolved_reference_uncertain(self) -> None:
        project = self.root / "project"
        shared = self.root / "shared"
        project.mkdir()
        shared.mkdir()
        (shared / "part.tex").write_text("\\section{Shared}\\label{sec:shared} Text.\n")
        source = project / "main.tex"
        source.write_text(
            "\\documentclass{article}\n\\begin{document}\n"
            "\\input{../shared/part}\nSee Section~\\ref{sec:shared}.\n\\end{document}\n"
        )
        result = cli(VALIDATE, "--source", source, "--json")
        self.assertEqual(result.returncode, 0, result.stdout)
        findings = json.loads(result.stdout)["findings"]
        unresolved = [item for item in findings if item["code"] == "UNRESOLVED_REF"]
        self.assertEqual(len(unresolved), 1)
        self.assertEqual(unresolved[0]["severity"], "warning")
        source.write_text(source.read_text().replace("\\input{../shared/part}", "\\input ../shared/part.tex"))
        unbraced = cli(VALIDATE, "--source", source, "--json")
        self.assertEqual(unbraced.returncode, 0, unbraced.stdout)
        findings = json.loads(unbraced.stdout)["findings"]
        unresolved = [item for item in findings if item["code"] == "UNRESOLVED_REF"]
        self.assertEqual(len(unresolved), 1)
        self.assertEqual(unresolved[0]["severity"], "warning")

    def test_dynamic_include_makes_unresolved_reference_uncertain(self) -> None:
        source = self.root / "dynamic.tex"
        source.write_text(
            "\\documentclass{article}\n\\begin{document}\n"
            "\\input\\chapterfile\nSee \\ref{sec:shared}.\n\\end{document}\n"
        )
        result = cli(VALIDATE, "--source", source, "--json")
        self.assertEqual(result.returncode, 0, result.stdout)
        report = json.loads(result.stdout)
        unresolved = [item for item in report["findings"] if item["code"] == "UNRESOLVED_REF"]
        self.assertEqual(len(unresolved), 1)
        self.assertEqual(unresolved[0]["severity"], "warning")

    def test_empty_final_section_is_reported(self) -> None:
        source = self.root / "empty.tex"
        source.write_text(
            "\\documentclass{article}\n\\begin{document}\n"
            "\\section{Last section}\\label{sec:last}\n\\end{document}\n"
        )
        result = cli(VALIDATE, "--source", source, "--json")
        self.assertEqual(result.returncode, 0, result.stdout)
        codes = {item["code"] for item in json.loads(result.stdout)["findings"]}
        self.assertIn("EMPTY_HEADING", codes)

    def test_graphicspath_and_known_citation(self) -> None:
        images = self.root / "figures"
        images.mkdir()
        write_png(images / "plot.png")
        source = self.root / "good.tex"
        source.write_text(
            "\\documentclass{report}\n\\usepackage{graphicx}\n"
            "\\graphicspath{{figures/}}\n\\begin{document}\n"
            "\\chapter{Introduction}\n\\section{Context}\n"
            "See Figure~\\ref{fig:plot} and the example source~\\cite{example}.\n"
            "\\begin{figure}\\includegraphics{plot}"
            "\\caption{Example figure}\\label{fig:plot}\\end{figure}\n"
            "\\begin{thebibliography}{9}\n\\bibitem{example} Test source.\n"
            "\\end{thebibliography}\n\\end{document}\n"
        )
        result = cli(VALIDATE, "--source", source, "--json")
        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertEqual(json.loads(result.stdout)["errors"], 0)

    def test_word_validator_reports_unresolved_numbering(self) -> None:
        docx = self.root / "numbering.docx"
        document = (
            '<?xml version="1.0" encoding="UTF-8"?>'
            '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
            '<w:body><w:p><w:r><w:t>Equation [eq:example]</w:t></w:r></w:p>'
            '<w:p><w:pPr><w:pStyle w:val="ImageCaption"/></w:pPr>'
            '<w:r><w:t>Example plot</w:t></w:r></w:p></w:body></w:document>'
        )
        write_minimal_docx(docx, document)
        result = cli(VALIDATE, "--docx", docx, "--json")
        self.assertEqual(result.returncode, 0, result.stdout)
        codes = {item["code"] for item in json.loads(result.stdout)["findings"]}
        self.assertIn("DOCX_UNRESOLVED_CROSSREF", codes)
        self.assertIn("DOCX_CAPTION_NUMBER", codes)

    def test_invalid_word_package_is_rejected(self) -> None:
        docx = self.root / "broken.docx"
        with ZipFile(docx, "w") as archive:
            archive.writestr("[Content_Types].xml", "<Types/>")
            archive.writestr("_rels/.rels", "<Relationships/>")
            archive.writestr(
                "word/document.xml",
                '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
                "<w:body><w:p/></w:body></w:document>",
            )
        result = cli(VALIDATE, "--docx", docx, "--json")
        self.assertEqual(result.returncode, 1, result.stdout)
        codes = {item["code"] for item in json.loads(result.stdout)["findings"]}
        self.assertIn("DOCX_INVALID", codes)

    def test_word_package_with_missing_relationship_target_is_rejected(self) -> None:
        docx = self.root / "missing-media.docx"
        document = (
            '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
            '<w:body><w:p><w:r><w:t>Example</w:t></w:r></w:p></w:body></w:document>'
        )
        write_minimal_docx(docx, document)
        relationships = (
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            '<Relationship Id="rId5" '
            'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/image" '
            'Target="media/absent.png"/>'
            '</Relationships>'
        )
        with ZipFile(docx, "a") as archive:
            archive.writestr("word/_rels/document.xml.rels", relationships)
        result = cli(VALIDATE, "--docx", docx, "--json")
        self.assertEqual(result.returncode, 1, result.stdout)
        report = json.loads(result.stdout)
        self.assertTrue(any(item["code"] == "DOCX_INVALID" for item in report["findings"]))

    def test_unsupported_unicode_is_rejected_without_overwrite(self) -> None:
        source = self.root / "draft.tex"
        source.write_text("Keep this existing file.\n")
        result = cli(
            BUILD, "init", "--type", "research", "--output", source,
            "--author", "Researcher \U0001f680", "--overwrite",
        )
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("U+1F680", result.stderr)
        self.assertEqual(source.read_text(), "Keep this existing file.\n")

    @unittest.skipUnless(shutil.which("pdflatex"), "requires pdflatex")
    def test_pdflatex_build_and_safe_output(self) -> None:
        source = self.root / "main.tex"
        init = cli(BUILD, "init", "--type", "simulation", "--output", source)
        self.assertEqual(init.returncode, 0, init.stderr)
        output = self.root / "build"
        result = cli(BUILD, "build", source, "--output-dir", output, "--formats", "pdf", "tex")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue((output / "main.pdf").read_bytes().startswith(b"%PDF"))
        self.assertTrue((output / "main.build.log").is_file())
        self.assertEqual((output / "main.tex").read_bytes(), source.read_bytes())
        saved = (output / "main.pdf").read_bytes()
        repeat = cli(BUILD, "build", source, "--output-dir", output, "--formats", "pdf")
        self.assertNotEqual(repeat.returncode, 0)
        self.assertEqual((output / "main.pdf").read_bytes(), saved)
        checked = cli(VALIDATE, "--source", source, "--json")
        self.assertNotEqual(checked.returncode, 0)  # Draft placeholders must fail.

    @unittest.skipUnless(shutil.which("pdflatex"), "requires pdflatex")
    def test_accented_author_compiles(self) -> None:
        source = self.root / "accent.tex"
        init = cli(
            BUILD, "init", "--type", "research", "--output", source,
            "--title", "Iwadi", "--author", "Ṣadé Ọ́lá", "--date", "2026",
        )
        self.assertEqual(init.returncode, 0, init.stderr)
        self.assertIn(r"\d{S}", source.read_text())
        self.assertIn(r"\d{\'{O}}", source.read_text())
        built = cli(BUILD, "build", source, "--output-dir", self.root / "output")
        self.assertEqual(built.returncode, 0, built.stderr)
        self.assertTrue((self.root / "output" / "accent.pdf").is_file())

    @unittest.skipUnless(shutil.which("pdflatex") and shutil.which("bibtex"), "requires pdflatex and bibtex")
    def test_bibtex_build(self) -> None:
        (self.root / "sources.bib").write_text(
            "@book{sample, author={Doe, Jane}, title={Test Book}, year={2020}, publisher={Test}}\n"
        )
        source = self.root / "cited.tex"
        source.write_text(
            "\\documentclass{article}\n\\begin{document}\n"
            "A cited statement~\\cite{sample}.\n"
            "\\bibliographystyle{plain}\n\\bibliography{sources}\n\\end{document}\n"
        )
        output = self.root / "output"
        built = cli(BUILD, "build", source, "--output-dir", output)
        self.assertEqual(built.returncode, 0, built.stderr)
        log = (output / "cited.build.log").read_text(errors="replace")
        self.assertNotIn("There were undefined references", log)
        checked = cli(VALIDATE, "--source", source, "--json")
        self.assertEqual(checked.returncode, 0, checked.stdout)

    @unittest.skipUnless(shutil.which("pdflatex"), "requires pdflatex")
    def test_multifile_pdf_build(self) -> None:
        chapters = self.root / "chapters"
        chapters.mkdir()
        (chapters / "one.tex").write_text("\\chapter{First}\\section{Context} Verified example text.\n")
        source = self.root / "main.tex"
        source.write_text(
            "\\documentclass{report}\n\\begin{document}\n"
            "\\tableofcontents\n\\include{chapters/one}\n\\end{document}\n"
        )
        output = self.root / "output"
        built = cli(BUILD, "build", source, "--output-dir", output)
        self.assertEqual(built.returncode, 0, built.stderr)
        checked = cli(VALIDATE, "--source", source, "--json")
        self.assertEqual(checked.returncode, 0, checked.stdout)

    @unittest.skipUnless(
        shutil.which("pdflatex") and shutil.which("pdfinfo") and shutil.which("pdftotext"),
        "requires pdflatex and Poppler",
    )
    def test_long_document_build(self) -> None:
        source = self.root / "long.tex"
        pages = [
            f"Synthetic fixture page {number}." + ("\\newpage\n" if number < 79 else "\n")
            for number in range(1, 80)
        ]
        source.write_text(
            "\\documentclass{report}\n\\begin{document}\n"
            "\\tableofcontents\n\\chapter{Synthetic Fixture}\n"
            + "".join(pages) + "\\end{document}\n"
        )
        output = self.root / "output"
        built = cli(BUILD, "build", source, "--output-dir", output)
        self.assertEqual(built.returncode, 0, built.stderr)
        info = subprocess.run(["pdfinfo", str(output / "long.pdf")], capture_output=True, text=True, check=True)
        self.assertRegex(info.stdout, r"(?m)^Pages:\s+80\s*$")
        last = subprocess.run(
            ["pdftotext", "-f", "80", "-l", "80", str(output / "long.pdf"), "-"],
            capture_output=True, text=True, check=True,
        )
        self.assertIn("Synthetic fixture page 79.", last.stdout)

    @unittest.skipUnless(pandoc_path(), "requires Pandoc")
    def test_word_export_contains_contents_field_and_math(self) -> None:
        source = self.root / "word.tex"
        source.write_text(
            "\\documentclass{report}\n\\usepackage{amsmath}\n\\begin{document}\n"
            "\\tableofcontents\n\\chapter{Introduction}\nA displayed identity:\n"
            "\\[ A\\oplus B=(A\\land\\overline B)\\lor(\\overline A\\land B). \\]\n"
            "\\end{document}\n"
        )
        output = self.root / "output"
        built = cli(BUILD, "build", source, "--output-dir", output, "--formats", "docx", "--pandoc", pandoc_path())
        self.assertEqual(built.returncode, 0, built.stderr)
        with ZipFile(output / "word.docx") as docx:
            xml = docx.read("word/document.xml").decode()
        self.assertIn("TOC", xml)
        self.assertIn("<m:oMath", xml)
        self.assertGreaterEqual(xml.count("<m:bar"), 2)
        checked = cli(VALIDATE, "--docx", output / "word.docx", "--json")
        self.assertEqual(checked.returncode, 0, checked.stdout)
        self.assertIn("DOCX_MATH_REVIEW", {item["code"] for item in json.loads(checked.stdout)["findings"]})

    @unittest.skipUnless(pandoc_path(), "requires Pandoc")
    def test_word_export_resolves_graphicspath(self) -> None:
        images = self.root / "figures"
        images.mkdir()
        write_png(images / "plot.png")
        source = self.root / "figures.tex"
        source.write_text(
            "\\documentclass{report}\n\\usepackage{graphicx}\n"
            "\\graphicspath{{figures/}}\n\\begin{document}\n"
            "\\chapter{Results}\n\\begin{figure}\n"
            "\\includegraphics{plot}\\caption{Example figure}\\label{fig:test}\n"
            "\\end{figure}\n\\end{document}\n"
        )
        output = self.root / "output"
        built = cli(BUILD, "build", source, "--output-dir", output, "--formats", "docx", "--pandoc", pandoc_path())
        self.assertEqual(built.returncode, 0, built.stderr + built.stdout)
        with ZipFile(output / "figures.docx") as docx:
            self.assertTrue(any(name.startswith("word/media/") for name in docx.namelist()), built.stdout)
        checked = cli(VALIDATE, "--docx", output / "figures.docx", "--json")
        self.assertEqual(checked.returncode, 0, checked.stdout)

    @unittest.skipUnless(pandoc_path(), "requires Pandoc")
    def test_word_export_rejects_ambiguous_image_formats(self) -> None:
        images = self.root / "figures"
        images.mkdir()
        write_png(images / "plot.png")
        (images / "plot.pdf").write_bytes(b"Different PDF image")
        source = self.root / "ambiguous.tex"
        source.write_text(
            "\\documentclass{report}\n\\usepackage{graphicx}\n"
            "\\graphicspath{{figures/}}\n\\begin{document}\n"
            "\\chapter{Results}\\includegraphics{plot}\n\\end{document}\n"
        )
        output = self.root / "output"
        built = cli(
            BUILD, "build", source, "--output-dir", output,
            "--formats", "docx", "--pandoc", pandoc_path(),
        )
        self.assertNotEqual(built.returncode, 0)
        self.assertIn("ambiguous", (built.stdout + built.stderr).lower())
        self.assertFalse((output / "ambiguous.docx").exists())
        source.write_text(source.read_text().replace("{plot}", "{plot.png}"))
        explicit = cli(
            BUILD, "build", source, "--output-dir", output,
            "--formats", "docx", "--pandoc", pandoc_path(),
        )
        self.assertEqual(explicit.returncode, 0, explicit.stdout + explicit.stderr)
        with ZipFile(output / "ambiguous.docx") as docx:
            images_in_docx = [name for name in docx.namelist() if name.startswith("word/media/")]
            self.assertEqual(len(images_in_docx), 1)
            self.assertEqual(docx.read(images_in_docx[0]), (images / "plot.png").read_bytes())

    @unittest.skipUnless(pandoc_path() and shutil.which("pdflatex"), "requires Pandoc and pdflatex")
    def test_pdf_and_word_use_the_same_explicit_image(self) -> None:
        figures = self.root / "figures"
        figures.mkdir()
        image = figures / "plot.png"
        write_png(image)
        (figures / "plot.pdf").write_bytes(b"Different unused file.")
        source = self.root / "main.tex"
        source.write_text(
            "\\documentclass{article}\n\\usepackage{graphicx}\n"
            "\\begin{document}\\includegraphics{figures/plot.png}\\end{document}\n"
        )
        output = self.root / "output"
        built = cli(
            BUILD, "build", source, "--output-dir", output,
            "--formats", "pdf", "docx", "--pandoc", pandoc_path(),
        )
        self.assertEqual(built.returncode, 0, built.stdout + built.stderr)
        self.assertIn("plot.png", (output / "main.build.log").read_text(errors="replace"))
        with ZipFile(output / "main.docx") as docx:
            images = [name for name in docx.namelist() if name.startswith("word/media/")]
            self.assertEqual(len(images), 1)
            self.assertEqual(docx.read(images[0]), image.read_bytes())

    @unittest.skipUnless(pandoc_path() and shutil.which("pdflatex"), "requires Pandoc and pdflatex")
    def test_ambiguous_image_does_not_publish_partial_pdf(self) -> None:
        figures = self.root / "figures"
        figures.mkdir()
        write_png(figures / "plot.png")
        fixture = self.root / "fixture.tex"
        fixture.write_text("\\documentclass{article}\\begin{document}PDF graphic.\\end{document}\n")
        pdf = subprocess.run(
            [
                "pdflatex", "-interaction=nonstopmode", "-halt-on-error",
                "-jobname=plot", f"-output-directory={figures}", str(fixture),
            ],
            cwd=self.root, capture_output=True, text=True, check=False,
        )
        self.assertEqual(pdf.returncode, 0, pdf.stdout)
        source = self.root / "main.tex"
        source.write_text(
            "\\documentclass{article}\n\\usepackage{graphicx}\n"
            "\\graphicspath{{figures/}}\n"
            "\\begin{document}\\includegraphics{plot}\\end{document}\n"
        )
        output = self.root / "output"
        built = cli(
            BUILD, "build", source, "--output-dir", output,
            "--formats", "pdf", "docx", "--pandoc", pandoc_path(),
        )
        self.assertNotEqual(built.returncode, 0, built.stdout)
        self.assertIn("ambiguous", (built.stdout + built.stderr).lower())
        self.assertFalse((output / "main.pdf").exists())
        self.assertFalse((output / "main.docx").exists())

    @unittest.skipUnless(pandoc_path(), "requires Pandoc")
    def test_word_export_auto_processes_source_bibliography(self) -> None:
        (self.root / "sources.bib").write_text(
            "@book{sample, author={Smith, Jane}, title={Example Book}, "
            "year={2020}, publisher={Example Press}}\n"
        )
        source = self.root / "cited.tex"
        source.write_text(
            "\\documentclass{article}\n\\begin{document}\n"
            "A cited statement~\\cite{sample}.\n"
            "\\bibliographystyle{plain}\n\\bibliography{sources}\n\\end{document}\n"
        )
        output = self.root / "output"
        built = cli(
            BUILD, "build", source, "--output-dir", output,
            "--formats", "docx", "--pandoc", pandoc_path(),
        )
        self.assertEqual(built.returncode, 0, built.stdout + built.stderr)
        with ZipFile(output / "cited.docx") as docx:
            xml = docx.read("word/document.xml").decode()
        self.assertGreaterEqual(xml.count("Smith"), 2)
        self.assertIn("Example", xml)
        self.assertIn("2020", xml)
        self.assertIn("default citation style", built.stdout)

    @unittest.skipUnless(pandoc_path(), "requires Pandoc")
    def test_word_export_uses_multiple_bibliography_files(self) -> None:
        (self.root / "a.bib").write_text(
            "@book{one, author={Smith, Jane}, title={First Book}, year={2020}, publisher={Press}}\n"
        )
        (self.root / "b.bib").write_text(
            "@book{two, author={Jones, Ada}, title={Second Book}, year={2021}, publisher={Press}}\n"
        )
        source = self.root / "multiple.tex"
        source.write_text(
            "\\documentclass{article}\n\\begin{document}\n"
            "See \\cite{one} and \\cite{two}.\n"
            "\\bibliography{a,b}\n\\end{document}\n"
        )
        output = self.root / "output"
        built = cli(
            BUILD, "build", source, "--output-dir", output,
            "--formats", "docx", "--pandoc", pandoc_path(),
        )
        self.assertEqual(built.returncode, 0, built.stdout + built.stderr)
        with ZipFile(output / "multiple.docx") as docx:
            xml = docx.read("word/document.xml").decode()
        self.assertGreaterEqual(xml.count("Smith"), 2)
        self.assertGreaterEqual(xml.count("Jones"), 2)

    @unittest.skipUnless(pandoc_path(), "requires Pandoc")
    def test_word_export_infers_addbibresource(self) -> None:
        (self.root / "sources.bib").write_text(
            "@book{sample, author={Smith, Jane}, title={Example}, year={2020}, publisher={Press}}\n"
        )
        source = self.root / "biblatex.tex"
        source.write_text(
            "\\documentclass{article}\n\\addbibresource{sources.bib}\n\\begin{document}\n"
            "A cited statement~\\parencite{sample}.\n\\printbibliography\n\\end{document}\n"
        )
        output = self.root / "output"
        built = cli(
            BUILD, "build", source, "--output-dir", output,
            "--formats", "docx", "--pandoc", pandoc_path(),
        )
        self.assertEqual(built.returncode, 0, built.stdout + built.stderr)
        with ZipFile(output / "biblatex.docx") as docx:
            xml = docx.read("word/document.xml").decode()
        self.assertGreaterEqual(xml.count("Smith"), 2)

    @unittest.skipUnless(pandoc_path(), "requires Pandoc")
    def test_word_export_rejects_missing_citation_key(self) -> None:
        (self.root / "sources.bib").write_text(
            "@book{known, author={Smith, Jane}, title={Example}, year={2020}, publisher={Press}}\n"
        )
        source = self.root / "missing-key.tex"
        source.write_text(
            "\\documentclass{article}\n\\begin{document}\n"
            "A cited statement~\\cite{unknown}.\n"
            "\\bibliography{sources}\n\\end{document}\n"
        )
        output = self.root / "output"
        built = cli(
            BUILD, "build", source, "--output-dir", output,
            "--formats", "docx", "--pandoc", pandoc_path(),
        )
        self.assertNotEqual(built.returncode, 0)
        self.assertIn("citation", (built.stdout + built.stderr).lower())
        self.assertFalse((output / "missing-key.docx").exists())

    @unittest.skipUnless(pandoc_path(), "requires Pandoc")
    def test_word_export_refuses_unavailable_bibliography(self) -> None:
        source = self.root / "missing-bib.tex"
        source.write_text(
            "\\documentclass{article}\n\\begin{document}\n"
            "A cited statement~\\cite{sample}.\n"
            "\\bibliography{missing}\n\\end{document}\n"
        )
        output = self.root / "output"
        built = cli(
            BUILD, "build", source, "--output-dir", output,
            "--formats", "docx", "--pandoc", pandoc_path(),
        )
        self.assertNotEqual(built.returncode, 0)
        self.assertIn("bibliograph", (built.stdout + built.stderr).lower())
        self.assertFalse((output / "missing-bib.docx").exists())

    @unittest.skipUnless(pandoc_path(), "requires Pandoc")
    def test_word_export_refuses_unconverted_manual_bibliography(self) -> None:
        source = self.root / "manual-bib.tex"
        source.write_text(
            "\\documentclass{article}\n\\begin{document}\n"
            "A cited statement~\\cite{sample}.\n"
            "\\begin{thebibliography}{1}\\bibitem{sample} Reference."
            "\\end{thebibliography}\n\\end{document}\n"
        )
        output = self.root / "output"
        built = cli(
            BUILD, "build", source, "--output-dir", output,
            "--formats", "docx", "--pandoc", pandoc_path(),
        )
        self.assertNotEqual(built.returncode, 0)
        self.assertIn("thebibliography", (built.stdout + built.stderr).lower())
        self.assertFalse((output / "manual-bib.docx").exists())

    @unittest.skipUnless(pandoc_path(), "requires Pandoc")
    def test_word_export_rejects_missing_images(self) -> None:
        source = self.root / "missing.tex"
        source.write_text(
            "\\documentclass{report}\n\\usepackage{graphicx}\n\\begin{document}\n"
            "\\chapter{Results}\\includegraphics{missing-image}\n\\end{document}\n"
        )
        output = self.root / "output"
        built = cli(BUILD, "build", source, "--output-dir", output, "--formats", "docx", "--pandoc", pandoc_path())
        self.assertNotEqual(built.returncode, 0)
        self.assertFalse((output / "missing.docx").exists())
        self.assertIn("could not include an image", built.stderr)

    @unittest.skipUnless(
        shutil.which("pdflatex") and shutil.which("pdfinfo")
        and shutil.which("pdftotext") and shutil.which("pdftoppm"),
        "requires pdflatex and Poppler",
    )
    def test_rendered_blank_page_is_only_a_warning(self) -> None:
        source = self.root / "blank.tex"
        source.write_text(
            "\\documentclass{article}\n\\pagestyle{empty}\n\\begin{document}\n"
            "First page.\\newpage\\null\\newpage Last page.\n\\end{document}\n"
        )
        output = self.root / "output"
        built = cli(BUILD, "build", source, "--output-dir", output)
        self.assertEqual(built.returncode, 0, built.stderr)
        checked = cli(VALIDATE, "--pdf", output / "blank.pdf", "--render-blank-check", "--json")
        self.assertEqual(checked.returncode, 0, checked.stdout)
        report = json.loads(checked.stdout)
        blank = [item for item in report["findings"] if item["code"] == "POSSIBLY_BLANK_PAGE"]
        self.assertTrue(any("page 2" in item["message"] for item in blank), checked.stdout)


if __name__ == "__main__":
    unittest.main(verbosity=2)
