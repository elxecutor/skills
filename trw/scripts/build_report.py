#!/usr/bin/env python3
"""Create a report skeleton or build trusted LaTeX with pdflatex."""

import argparse
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unicodedata
from pathlib import Path

SKILL = Path(__file__).resolve().parent.parent
TEMPLATE = SKILL / "templates" / "report-template.tex"
WORD_TEMPLATE = SKILL / "templates" / "report-template.docx"

# Chapter title, sections: (title, evidence needed, possible visuals).
SKELETONS = {
    "siwes": [
        ("Introduction", [
            ("Placement Context and Objectives", "Verified placement details, objectives and dates", "Activity schedule"),
            ("Host Organisation", "Verified organisation, role, and relevant structure", "Approved organisation diagram"),
            ("Scope of the Report", "Recorded activities and exclusions", "None required"),
        ]),
        ("Activities and Technical Work", [
            ("Work Undertaken", "Logbook, dates, responsibilities and work products", "Verified activity table"),
            ("Technical Methods and Tools", "Actual tools, methods and source material", "Permitted diagrams or photographs"),
            ("Outcomes and Limitations", "Observable outcomes; separately identify later simulations", "Supported results or examples"),
        ]),
        ("Challenges, Learning and Conclusions", [
            ("Problems and Resolutions", "Documented problem, action and evidenced outcome", "None required"),
            ("Relevance of Coursework", "Defensible links between courses and recorded work", "None required"),
            ("Conclusions and Recommendations", "Evidence-based conclusions and recommendations", "None required"),
        ]),
    ],
    "research": [
        ("Introduction", [
            ("Background and Problem", "Evidence for the problem and context", "Optional context diagram"),
            ("Objectives and Scope", "Approved objectives, boundaries and exclusions", "None required"),
        ]),
        ("Literature Review", [
            ("Relevant Prior Work", "Verified primary sources and synthesis", "Comparison of relevant studies"),
            ("Research Gap", "Evidence for the unresolved question", "None required"),
        ]),
        ("Methodology", [
            ("Materials and Data", "Materials, sources, selection and conditions", "Materials or data table"),
            ("Procedures and Analysis", "Actual procedures, assumptions and analysis", "Study workflow"),
        ]),
        ("Results and Discussion", [
            ("Findings", "Verified findings for each objective", "Results tables and graphs"),
            ("Interpretation and Limitations", "Comparisons, uncertainty and limitations", "None required"),
        ]),
        ("Conclusions and Recommendations", [
            ("Conclusions", "Conclusions traceable to results", "None required"),
            ("Recommendations", "Evidence-based actions and further work", "None required"),
        ]),
    ],
    "design": [
        ("Introduction", [
            ("Problem and Objectives", "Problem, users, objectives and scope", "Context diagram"),
            ("Requirements and Constraints", "Approved requirements, standards and constraints", "Requirements register"),
        ]),
        ("Background and Alternatives", [
            ("Technical Background", "Verified theory and prior work", "Relevant architecture"),
            ("Design Alternatives", "Options and evidence for selection criteria", "Alternative comparison"),
        ]),
        ("Design Methodology", [
            ("System Design", "Architecture, assumptions and design decisions", "System block diagram"),
            ("Calculations and Specifications", "Verified calculations, parameters and specifications", "Design parameter table"),
        ]),
        ("Verification and Discussion", [
            ("Verification Method", "Actual checks, test conditions and acceptance criteria", "Test matrix"),
            ("Results and Limitations", "Observed or simulated results and unresolved risks", "Verification results table"),
        ]),
        ("Conclusions and Recommendations", [
            ("Conclusions", "Findings tied to design objectives", "None required"),
            ("Recommendations", "Evidence-based improvements", "None required"),
        ]),
    ],
    "simulation": [
        ("Introduction", [
            ("Problem and Objectives", "Problem, objectives, scope and exclusions", "Context diagram"),
        ]),
        ("Technical Background", [
            ("Theory and Prior Work", "Verified equations, references and assumptions", "System architecture"),
        ]),
        ("Modelling and Methodology", [
            ("Model and Assumptions", "Model equations, boundaries and sign conventions", "Model diagram"),
            ("Parameters and Scenarios", "Parameters, initial conditions and cases", "Parameter and scenario tables"),
            ("Solver and Metrics", "Software version, solver settings and metric definitions", "Simulation workflow"),
        ]),
        ("Results and Discussion", [
            ("Simulation Results", "Saved run outputs and conditions", "Traces and scenario comparison"),
            ("Interpretation and Limits", "Numerical checks, uncertainty and validation status", "None required"),
        ]),
        ("Conclusions and Recommendations", [
            ("Conclusions", "Conclusions limited to supported simulation results", "None required"),
            ("Recommendations", "Evidence-based further work", "None required"),
        ]),
    ],
    "experimental": [
        ("Introduction", [
            ("Problem and Objectives", "Problem, objectives, scope and exclusions", "Context diagram"),
        ]),
        ("Background and Literature", [
            ("Relevant Theory and Prior Work", "Verified theory, standards and references", "None required"),
        ]),
        ("Materials and Methods", [
            ("Apparatus and Materials", "Actual equipment, materials, samples and calibration", "Apparatus diagram"),
            ("Experimental Procedure", "Actual procedure, conditions and safety controls", "Procedure flowchart"),
            ("Data Analysis and Uncertainty", "Analysis method, units, calibration and uncertainty", "Measurement plan"),
        ]),
        ("Results and Discussion", [
            ("Observations", "Recorded measurements and conditions", "Measurements table and plots"),
            ("Analysis and Limitations", "Calculations, uncertainty and comparison", "Uncertainty table"),
        ]),
        ("Conclusions and Recommendations", [
            ("Conclusions", "Conclusions supported by observations", "None required"),
            ("Recommendations", "Evidence-based improvements", "None required"),
        ]),
    ],
}


def latex_escape(value: str) -> str:
    substitutions = {
        "\\": r"\textbackslash{}", "{": r"\{", "}": r"\}", "&": r"\&",
        "%": r"\%", "$": r"\$", "#": r"\#", "_": r"\_", "~": r"\textasciitilde{}",
        "^": r"\textasciicircum{}",
        "ß": r"\ss{}", "æ": r"\ae{}", "Æ": r"\AE{}", "œ": r"\oe{}",
        "Œ": r"\OE{}", "ø": r"\o{}", "Ø": r"\O{}", "ł": r"\l{}",
        "Ł": r"\L{}", "ð": r"\dh{}", "Ð": r"\DH{}", "þ": r"\th{}",
        "Þ": r"\TH{}", "ı": r"\i{}", "ȷ": r"\j{}", " ": "~",
        "–": "--", "—": "---", "‘": "`", "’": "'", "“": "``", "”": "''",
    }
    accents = {
        "\u0300": "`", "\u0301": "'", "\u0302": "^", "\u0303": "~",
        "\u0304": "=", "\u0306": "u", "\u0307": ".", "\u0308": '"',
        "\u030a": "r", "\u030b": "H", "\u030c": "v", "\u0323": "d",
        "\u0327": "c", "\u0328": "k",
    }
    below_marks = {"\u0323", "\u0327", "\u0328"}
    parts: list[str] = []
    current: str | None = None
    marks: list[str] = []

    def append_glyph() -> None:
        if current is None:
            return
        above = [mark for mark in marks if mark not in below_marks]
        below = [mark for mark in marks if mark in below_marks]
        if len(above) > 1 or len(below) > 1:
            codepoints = ", ".join(f"U+{ord(mark):04X}" for mark in marks)
            raise RuntimeError(
                f"Unsupported stacked metadata accents ({codepoints}); "
                "use a tested LaTeX representation or adapt the template."
            )
        glyph = current
        if above and glyph == "i":
            glyph = r"\i{}"
        elif above and glyph == "j":
            glyph = r"\j{}"
        # Put above accents inside below accents: \d{\'{O}} renders both
        # correctly, whereas \'{\d{O}} can displace the upper accent.
        for mark in above + below:
            glyph = f"\\{accents[mark]}{{{glyph}}}"
        parts.append(glyph)

    for char in unicodedata.normalize("NFD", value):
        if unicodedata.combining(char):
            accent = accents.get(char)
            if not accent or current is None:
                raise RuntimeError(
                    f"Unsupported metadata character U+{ord(char):04X}; "
                    "use a tested LaTeX accent or adapt the template for this character."
                )
            marks.append(char)
            continue
        append_glyph()
        marks = []
        if char in substitutions:
            current = substitutions[char]
        elif 32 <= ord(char) <= 126 or char in "\n\t":
            current = char
        else:
            raise RuntimeError(
                f"Unsupported metadata character U+{ord(char):04X}; "
                "use a tested LaTeX representation or adapt the template for this character."
            )
    append_glyph()
    return "".join(parts)


def run(command: list[str], cwd: Path, env: dict | None = None) -> str:
    try:
        result = subprocess.run(
            command, cwd=cwd, env=env, stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT, text=True, errors="replace", check=False,
        )
    except OSError as exc:
        raise RuntimeError(f"Could not run {command[0]}: {exc}") from exc
    if result.returncode:
        raise RuntimeError(
            f"{Path(command[0]).name} failed (exit {result.returncode}):\n"
            + "\n".join(result.stdout.splitlines()[-60:])
        )
    return result.stdout


def exclusive_write(path: Path, data: bytes, overwrite: bool) -> None:
    with path.open("wb" if overwrite else "xb") as handle:
        handle.write(data)


def init_report(args: argparse.Namespace) -> int:
    requested = args.output.expanduser()
    output = requested.parent.resolve() / requested.name
    if output.is_symlink():
        raise RuntimeError(f"Refusing to replace a symbolic link: {output}")
    if output.exists() and not args.overwrite:
        raise RuntimeError(f"Refusing to overwrite {output}; choose another path or explicitly use --overwrite.")
    if output.suffix.lower() != ".tex":
        raise RuntimeError("The skeleton output must have a .tex extension.")
    chapters = []
    for chapter, sections in SKELETONS[args.type]:
        chapters.append(f"\\chapter{{{chapter}}}\n")
        for title, evidence, visual in sections:
            chapters.extend([
                f"% Evidence needed: {evidence}.\n",
                f"% Possible visual, only if supported: {visual}.\n",
                f"\\section{{{title}}}\n",
                f"\\textbf{{[NEEDS VERIFICATION: {evidence}]}}\n\n",
            ])
    text = TEMPLATE.read_text(encoding="utf-8")
    start, end = "% TRW-CHAPTERS-START", "% TRW-CHAPTERS-END"
    if text.count(start) != 1 or text.count(end) != 1:
        raise RuntimeError("The LaTeX template's chapter markers are missing or duplicated.")
    prefix, rest = text.split(start, 1)
    _, suffix = rest.split(end, 1)
    text = prefix + start + "\n" + "".join(chapters) + end + suffix
    for marker, value in {
        "<<TRW_TITLE>>": args.title or "[NEEDS VERIFICATION: report title]",
        "<<TRW_AUTHOR>>": args.author or "[NEEDS VERIFICATION: author]",
        "<<TRW_DATE>>": args.date or "[NEEDS VERIFICATION: date]",
    }.items():
        text = text.replace(marker, latex_escape(value))
    output.parent.mkdir(parents=True, exist_ok=True)
    exclusive_write(output, text.encode("utf-8"), args.overwrite)
    print(f"Created draft skeleton: {output}")
    print("Replace all NEEDS VERIFICATION markers using evidence before submission.")
    return 0


def find_pandoc(explicit: str | None) -> str:
    if explicit:
        found = shutil.which(explicit)
        if not found:
            raise RuntimeError(f"Pandoc was not found: {explicit}")
        return found
    found = shutil.which("pandoc")
    if found:
        return found
    try:
        import pypandoc  # optional; pypandoc-binary supplies its own executable
        return pypandoc.get_pandoc_path()
    except (ImportError, OSError, RuntimeError):
        raise RuntimeError(
            "DOCX export needs Pandoc. Install it separately, use --pandoc PATH, "
            "or run this command in an environment containing pypandoc-binary."
        ) from None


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


def source_inputs(source: Path) -> tuple[list[str], set[Path], list[str]]:
    """Collect statically named inputs; TeX remains the authoritative parser."""
    root = source.parent.resolve()
    pending = [source]
    visited: set[Path] = set()
    protected: set[Path] = set()
    uncertain = []
    texts = []
    while pending:
        path = pending.pop().resolve()
        protected.add(path)
        if path in visited or not path.is_file():
            continue
        visited.add(path)
        text = re.sub(r"(?<!\\)%[^\n]*", "", path.read_text(encoding="utf-8"))
        texts.append(text)
        names, unknown = input_arguments(text)
        uncertain.extend(unknown)
        for name in names:
            if "\\" in name or "#" in name:
                uncertain.append(name)
                continue
            candidate = root / name
            if not candidate.suffix:
                pending.append(candidate)
                extended = Path(str(candidate) + ".tex")
                if not candidate.is_file() and not extended.is_file():
                    uncertain.append(name)
                candidate = extended
            elif not candidate.is_file():
                uncertain.append(name)
            pending.append(candidate)
    return texts, protected, uncertain


def additional_inputs(source: Path, texts: list[str]) -> tuple[set[Path], list[str]]:
    """Protect common bibliography, graphic and listing inputs from overwrite."""
    root = source.parent
    combined = "\n".join(texts)
    protected: set[Path] = set()
    uncertain = []
    resource_argument = re.compile(
        r"\\(?:bibliography|addbibresource|lstinputlisting|verbatiminput)"
        r"(?:\s*\[[^\]]*\])?\s*\{([^{}]+)\}"
    )
    for command in re.finditer(
        r"\\(?:bibliography|addbibresource|lstinputlisting|verbatiminput)(?=[\s\[{\\])",
        combined,
    ):
        if not resource_argument.match(combined, command.start()):
            uncertain.append(command.group(0))
    for group in re.findall(r"\\bibliography\s*\{([^{}]+)\}", combined):
        for name in group.split(","):
            name = name.strip()
            if name and "\\" not in name and "#" not in name:
                path = root / name
                protected.add((path if path.suffix else Path(str(path) + ".bib")).resolve())
            else:
                uncertain.append(name)
    for name in re.findall(r"\\addbibresource(?:\s*\[[^\]]*\])?\s*\{([^{}]+)\}", combined):
        if "\\" not in name and "#" not in name:
            path = root / name
            protected.add((path if path.suffix else Path(str(path) + ".bib")).resolve())
        else:
            uncertain.append(name)
    for name in re.findall(
        r"\\(?:lstinputlisting|verbatiminput)(?:\s*\[[^\]]*\])?\s*\{([^{}]+)\}", combined
    ):
        if "\\" not in name and "#" not in name:
            protected.add((root / name).resolve())
        else:
            uncertain.append(name)
    graphic_dirs = [root]
    graphic_path_argument = re.compile(r"\\graphicspath\s*\{((?:\s*\{[^{}]*\}\s*)+)\}")
    for command in re.finditer(r"\\graphicspath(?=[\s{\\])", combined):
        match = graphic_path_argument.match(combined, command.start())
        if not match:
            uncertain.append(command.group(0))
            continue
        for name in re.findall(r"\{([^{}]*)\}", match.group(1)):
            if "\\" in name or "#" in name:
                uncertain.append(name)
            else:
                graphic_dirs.append(root / name)
    graphic_argument = re.compile(r"\\includegraphics\*?(?:\s*\[[^\]]*\])?\s*\{([^{}]+)\}")
    for command in re.finditer(r"\\includegraphics\*?(?=[\s\[{\\])", combined):
        match = graphic_argument.match(combined, command.start())
        if not match:
            uncertain.append(command.group(0))
            continue
        name = match.group(1)
        if "\\" in name or "#" in name:
            uncertain.append(name)
            continue
        for directory in graphic_dirs:
            base = directory / name
            protected.add(base.resolve())
            if base.suffix.lower() not in {".pdf", ".png", ".jpg", ".jpeg", ".eps", ".svg"}:
                for extension in (".pdf", ".png", ".jpg", ".jpeg", ".eps", ".svg"):
                    protected.add(Path(str(base) + extension).resolve())
    return protected, uncertain


def same_input(target: Path, inputs: set[Path]) -> Path | None:
    resolved = target.resolve()
    for candidate in inputs:
        if resolved == candidate:
            return candidate
        try:
            if target.exists() and candidate.exists() and os.path.samefile(target, candidate):
                return candidate
        except OSError:
            continue
    return None


def word_bibliographies(source: Path, text: str, explicit: list[Path]) -> list[Path]:
    """Resolve bibliography inputs or stop rather than silently drop citations."""
    if re.search(r"\\begin\s*\{thebibliography\}", text):
        raise RuntimeError(
            "Word export cannot reliably preserve a manual thebibliography environment. "
            "Use a verified .bib bibliography or a separate Word workflow; no outputs were published."
        )
    citations = re.search(
        r"\\[A-Za-z]*cite[A-Za-z*]*(?:\s*\[[^\]]*\]){0,2}\s*\{[^{}]+\}",
        text,
        re.IGNORECASE,
    )
    declarations = re.findall(r"\\bibliography\s*\{([^{}]+)\}", text)
    declarations += re.findall(r"\\addbibresource(?:\s*\[[^\]]*\])?\s*\{([^{}]+)\}", text)
    declaration_count = len(re.findall(
        r"\\(?:bibliography|addbibresource)(?=[\s\[{\\])", text
    ))
    if explicit:
        resolved = explicit
    else:
        if declaration_count != len(declarations):
            raise RuntimeError(
                "Cannot resolve a dynamic bibliography for Word export; "
                "supply the verified file with --bibliography."
            )
        resolved = []
        for group in declarations:
            for name in group.split(","):
                name = name.strip()
                if not name or "\\" in name or "#" in name:
                    raise RuntimeError(
                        "Cannot resolve a dynamic bibliography for Word export; "
                        "supply the verified file with --bibliography."
                    )
                path = source.parent / name
                if not path.suffix:
                    path = Path(str(path) + ".bib")
                resolved.append(path.resolve())
    if citations and not resolved:
        raise RuntimeError(
            "Word export contains citations but no verified bibliography was found; "
            "supply --bibliography with the source .bib file."
        )
    for path in resolved:
        if not path.is_file():
            raise RuntimeError(f"Word bibliography not found: {path}")
    return list(dict.fromkeys(resolved))


def build_report(args: argparse.Namespace) -> int:
    source = args.source.expanduser().resolve()
    if not source.is_file() or source.suffix.lower() != ".tex":
        raise RuntimeError(f"Expected an existing .tex source: {source}")
    outdir = args.output_dir.expanduser().resolve()
    name = args.name or source.stem
    if not re.fullmatch(r"[A-Za-z0-9_-]+", name):
        raise RuntimeError("Output name must contain only letters, digits, underscores and hyphens.")
    formats = set(args.formats)
    targets = {fmt: outdir / f"{name}.{fmt}" for fmt in formats}
    if "pdf" in formats:
        targets["log"] = outdir / f"{name}.build.log"
    if "pdf" in formats and not shutil.which("pdflatex"):
        raise RuntimeError("PDF production requires pdflatex.")
    pandoc = find_pandoc(args.pandoc) if "docx" in formats else None
    reference_doc = (args.reference_docx or WORD_TEMPLATE).expanduser().resolve()
    if "docx" in formats and not reference_doc.is_file():
        raise RuntimeError(f"Word reference template not found: {reference_doc}")
    bibliographies = [path.expanduser().resolve() for path in args.bibliography]
    csl = args.csl.expanduser().resolve() if args.csl else None
    for path in [*bibliographies, csl]:
        if path and not path.is_file():
            raise RuntimeError(f"File not found: {path}")

    source_texts, protected_inputs, uncertain_inputs = source_inputs(source)
    combined_source = "\n".join(source_texts)
    word_bibs = word_bibliographies(source, combined_source, bibliographies) if "docx" in formats else []
    if csl and not word_bibs:
        raise RuntimeError("--csl requires a bibliography for Word conversion.")
    resource_inputs, uncertain_resources = additional_inputs(source, source_texts)
    protected_inputs.update(resource_inputs)
    uncertain_inputs.extend(uncertain_resources)
    protected_inputs.update(bibliographies)
    protected_inputs.update(word_bibs)
    if csl:
        protected_inputs.add(csl)
    if "docx" in formats:
        protected_inputs.add(reference_doc)
    for target in targets.values():
        if target.is_symlink():
            raise RuntimeError(f"Refusing to replace a symbolic link: {target}")
        conflict = same_input(target, protected_inputs)
        if conflict:
            raise RuntimeError(f"Output would overwrite an input dependency: {conflict}")
        if target.exists() and not args.overwrite:
            raise RuntimeError(f"Refusing to overwrite {target}; use a fresh destination or explicitly use --overwrite.")
        if target.exists() and args.overwrite and uncertain_inputs:
            raise RuntimeError(
                "Cannot safely overwrite an existing output while dynamic input paths remain unresolved; "
                "choose a fresh destination."
            )
    with tempfile.TemporaryDirectory(prefix="trw-build-") as temporary:
        temp = Path(temporary)
        outputs = {}
        if "tex" in formats:
            outputs["tex"] = source.read_bytes()
        if "pdf" in formats:
            for include_name in re.findall(r"\\include\s*\{([^{}]+)\}", combined_source):
                relative = Path(include_name)
                if not relative.is_absolute() and ".." not in relative.parts and "\\" not in include_name:
                    (temp / relative.parent).mkdir(parents=True, exist_ok=True)
            environment = os.environ.copy()
            for variable in ("BIBINPUTS", "BSTINPUTS"):
                environment[variable] = str(source.parent) + os.pathsep + environment.get(variable, "") + os.pathsep
            command = [
                "pdflatex", "-interaction=nonstopmode", "-halt-on-error",
                "-file-line-error", "-no-shell-escape", f"-jobname={name}",
                f"-output-directory={temp}", str(source),
            ]
            transcripts = [run(command, source.parent, environment)]
            aux = temp / f"{name}.aux"
            bcf = temp / f"{name}.bcf"
            if bcf.exists():
                if not shutil.which("biber"):
                    raise RuntimeError("The source requires Biber, but biber was not found.")
                transcripts.append(run(
                    ["biber", f"--input-directory={temp}", f"--output-directory={temp}", name],
                    source.parent, environment,
                ))
            elif aux.exists() and re.search(r"\\bibdata\s*\{", aux.read_text(errors="replace")):
                if not shutil.which("bibtex"):
                    raise RuntimeError("The source requires BibTeX, but bibtex was not found.")
                transcripts.append(run(["bibtex", name], temp, environment))
            transcripts.extend([run(command, source.parent, environment), run(command, source.parent, environment)])
            pdf = temp / f"{name}.pdf"
            log = temp / f"{name}.log"
            if not pdf.is_file() or not log.is_file():
                raise RuntimeError("pdflatex did not produce the expected PDF and log.")
            outputs["pdf"] = pdf.read_bytes()
            outputs["log"] = log.read_bytes()
            warnings = [
                line for line in log.read_text(errors="replace").splitlines()
                if re.search(r"Overfull \\[hv]box|LaTeX Warning:|Package .* Warning:", line)
            ]
            if warnings:
                print("Final LaTeX log warnings (inspect the full log):")
                for warning in warnings[:20]:
                    print("  " + warning)
                if len(warnings) > 20:
                    print(f"  ... {len(warnings) - 20} more")
        if "docx" in formats:
            output = temp / f"{name}.docx"
            image_dirs = [source.parent]
            for group in re.findall(r"\\graphicspath\s*\{((?:\s*\{[^{}]*\}\s*)+)\}", combined_source):
                image_dirs.extend(source.parent / item for item in re.findall(r"\{([^{}]*)\}", group))
            image_dirs.extend(directory.expanduser().resolve() for directory in args.resource_dir)
            word_environment = os.environ.copy()
            word_environment["TRW_IMAGE_DIRS"] = "\n".join(str(path) for path in image_dirs)
            command = [
                pandoc, "--from=latex", "--to=docx", "--standalone",
                f"--reference-doc={reference_doc}", f"--resource-path={source.parent}",
                f"--lua-filter={SKILL / 'scripts' / 'resolve_images.lua'}",
                "--output", str(output), str(source),
            ]
            if re.search(r"\\tableofcontents\b", combined_source):
                command.append("--toc")
            if not args.word_no_number_sections:
                command.append("--number-sections")
            if word_bibs:
                command.append("--citeproc")
                command.extend(f"--bibliography={bibliography}" for bibliography in word_bibs)
                if not csl:
                    print(
                        "Warning: Word will use Pandoc's default citation style; "
                        "supply --csl if the required style must match the PDF."
                    )
            if csl:
                command.append(f"--csl={csl}")
            message = run(command, source.parent, word_environment)
            if message.strip():
                print("Pandoc notes:\n" + message.strip())
            if re.search(r"\[WARNING\].*(?:could not fetch resource|could not convert image)", message, re.IGNORECASE):
                raise RuntimeError(
                    "Word conversion could not include an image; no outputs were published. "
                    "Resolve the image path or supply --resource-dir, then retry."
                )
            if re.search(
                r"\[WARNING\].*(?:citation|reference).*(?:not found|undefined|missing)",
                message,
                re.IGNORECASE,
            ):
                raise RuntimeError(
                    "Word conversion reported an unresolved citation or reference; "
                    "check the bibliography and source before retrying."
                )
            if re.search(r"\\begin\s*\{(?:figure|table)\*?\}", combined_source):
                print(
                    "Warning: Word conversion may omit figure/table caption numbers; "
                    "check captions against their cross-references."
                )
            if re.search(r"\\begin\s*\{(?:equation|align|gather|multline)\}", combined_source):
                print(
                    "Warning: Word conversion may omit equation numbers or leave unresolved equation references."
                )
            if not output.is_file():
                raise RuntimeError("Pandoc did not produce the expected Word file.")
            outputs["docx"] = output.read_bytes()
        outdir.mkdir(parents=True, exist_ok=True)
        for fmt, data in outputs.items():
            exclusive_write(targets[fmt], data, args.overwrite)
            print(f"Created: {targets[fmt]}")
    if "tex" in formats:
        print("The TeX export is a source copy only; referenced assets and included files are not bundled.")
    if "docx" in formats:
        print("Word conversion is best-effort: verify equations, references, fields, pagination and layout separately.")
    if "pdf" in formats:
        print("The PDF was compiled by pdflatex. Inspect the final log and rendered pages before submission.")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(dest="command", required=True)
    init = subparsers.add_parser("init", help="Create a draft LaTeX skeleton.")
    init.add_argument("--type", required=True, choices=sorted(SKELETONS))
    init.add_argument("--output", required=True, type=Path)
    init.add_argument("--title")
    init.add_argument("--author")
    init.add_argument("--date")
    init.add_argument("--overwrite", action="store_true", help="Explicitly permit replacing the target.")
    init.set_defaults(action=init_report)
    build = subparsers.add_parser("build", help="Compile a trusted .tex report or export it to Word.")
    build.add_argument("source", type=Path)
    build.add_argument("--output-dir", required=True, type=Path)
    build.add_argument("--formats", nargs="+", choices=("pdf", "tex", "docx"), default=["pdf"])
    build.add_argument("--name", help="Output basename (letters, digits, underscores, hyphens).")
    build.add_argument("--pandoc", help="Optional Pandoc executable for Word export.")
    build.add_argument("--reference-docx", type=Path, help="Optional Pandoc reference document.")
    build.add_argument(
        "--resource-dir", action="append", default=[], type=Path,
        help="Additional image directory for Word export; may be supplied multiple times.",
    )
    build.add_argument(
        "--bibliography", action="append", type=Path, default=[],
        help="Verified Word bibliography; repeat for multiple files. Inferred from the source when omitted.",
    )
    build.add_argument("--csl", type=Path, help="Optional citation-style file for Word citeproc.")
    build.add_argument(
        "--word-no-number-sections", action="store_true",
        help="Do not ask Pandoc to number Word headings automatically.",
    )
    build.add_argument("--overwrite", action="store_true", help="Explicitly permit replacing output files.")
    build.set_defaults(action=build_report)
    args = parser.parse_args()
    try:
        return args.action(args)
    except (OSError, UnicodeError, RuntimeError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
