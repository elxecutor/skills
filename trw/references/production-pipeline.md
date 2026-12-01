# Production pipeline

## Supported route and dependencies

The primary source is an editable LaTeX `.tex` report. The builder invokes **`pdflatex`** directly, with shell escape disabled, and makes three passes; it runs BibTeX or Biber if detected and available. It keeps the final LaTeX log. Standard TeX Live packages used by the template are required.

The optional Word route converts the LaTeX with **Pandoc** and the supplied `report-template.docx` reference document. Pandoc is not required for LaTeX/PDF. It must be installed or supplied by `--pandoc /path/to/pandoc`; alternatively run the builder with a Python environment containing `pypandoc-binary`. The optional `create_docx_template.py` also requires `python-docx`, but ordinary use of the included Word template does not.

Validation uses Python's standard library. PDF text and optional rendered-page checks require Poppler (`pdfinfo`, `pdftotext`, and, for `--render-blank-check`, `pdftoppm`). The scripts do not install dependencies or overwrite existing output unless `--overwrite` is explicitly supplied.

## Start a report

Choose the applicable type and a **new** path. The skeleton is deliberately incomplete:

```sh
python3 <skill-dir>/scripts/build_report.py init \
  --type simulation --output /path/to/project/main.tex \
  --title 'Report title' --author 'Verified author' --date 'Verified date'
```

Types: `siwes`, `research`, `design`, `simulation`, `experimental`. Review the generated evidence and possible-visual comments. Replace every draft marker with sourced material or remove inapplicable sections; do not fabricate missing project information. Existing projects should normally retain their existing source and build system rather than being converted to this skeleton.

## Build

```sh
python3 <skill-dir>/scripts/build_report.py build /path/to/project/main.tex \
  --output-dir /path/to/project/build --formats pdf
```

For optional Word and a copy of the root `.tex` source:

```sh
python3 <skill-dir>/scripts/build_report.py build /path/to/project/main.tex \
  --output-dir /path/to/project/build --formats pdf docx tex
```

Use a fresh destination, or use `--overwrite` **only when replacing the named outputs is authorised**. The builder refuses to overwrite statically identified source dependencies, including hard links to them, even with `--overwrite`. It also refuses an existing-output overwrite when it cannot resolve a dynamic input path; choose a fresh destination. This dependency scan is a conservative heuristic, not a complete TeX parser, so inspect unusual macros and custom packages before overwriting anything.

The `.tex` export is the root file only: included source files, images, bibliographies, and custom packages are **not** bundled, so the copy is not automatically portable. Referenced files are resolved from the original source directory during the build.

For Word export, the builder infers ordinary static `\bibliography{...}` and `\addbibresource{...}` `.bib` paths and enables Pandoc's cite processor. Alternatively, supply `--bibliography /path/sources.bib` for each verified file; repeating the option supports multiple files. Citations without a resolvable bibliography, missing citation keys, and dynamic bibliography paths without explicit files stop the build instead of silently losing references. A manual `thebibliography` environment cannot be reliably converted and is rejected for Word: replace it with a verified `.bib` workflow or use a separate Word process. The draft LaTeX template starts with a manual placeholder bibliography, so replace or remove that placeholder before requesting Word export. PDF-only builds are unaffected.

Supply `--csl /path/style.csl` to choose the required Word citation style. Without it, Pandoc's default may differ from the PDF's BibTeX or Biber style; the builder warns, and neither option guarantees exact cross-format formatting. These guards recognise common citation commands, not every custom macro; verify citations and references in the converted Word file.

The converter enables a Word contents field when it sees `\tableofcontents` and numbers headings by default; use `--word-no-number-sections` where inappropriate. Common local graphics paths and extensionless PNG/JPEG/PDF/SVG images are resolved for Word; use `--resource-dir /path/to/images` for an additional image directory. If an extensionless or otherwise ambiguous image resolves to multiple files, Word export stops: specify the intended filename and path explicitly so it cannot silently choose a different figure from `pdflatex`. It also fails if Pandoc reports a missing or unconvertible image. Update Word fields and check bibliography, heading levels and numbering. Custom TeX commands and references may still convert incorrectly. Word section breaks, Roman/Arabic page numbering, and exact layout are **not guaranteed**; adapt and inspect the actual file.

The helper is intentionally not a substitute for a project's custom `latexmk`, makefile, font, index, glossary, or multi-pass bibliography pipeline. If its three passes do not stabilise references, or the report needs special build steps, run the project-specific workflow and report the gap. Generated PDF and Word documents require separate checks.

## Validate

```sh
python3 <skill-dir>/scripts/validate_report.py \
  --source /path/to/project/main.tex \
  --pdf /path/to/project/build/main.pdf \
  --docx /path/to/project/build/main.docx \
  --log /path/to/project/build/main.build.log \
  --render-blank-check
```

Any subset of `--source`, `--pdf`, `--docx`, and `--log` can be used. Add `--json` for machine-readable findings. Exit 1 means an error was detected; warnings alone do not fail the command. A skeleton with `[NEEDS VERIFICATION: ...]` markers is expected to fail.

| Automated checks | Important limits |
| --- | --- |
| Draft markers, some missing inputs/images, duplicate labels, unresolved references/citations, unused bibliography entries | Heuristic LaTeX parsing cannot understand every macro, conditional, package, external document, or nonstandard bibliography. Inspect warnings and verify actual sources. |
| Missing float captions/labels, unreferenced float labels, typed caption/heading numbers and repeated manual equation tags | Does not infer panel counts or values inside an image, verify figure discussion, or prove all equation/caption numbering is correct. |
| PDF opens, text markers and obvious unresolved `??`; optional low-ink raster pages | A low-ink page is only *possibly* blank. Scanned/image pages, layout and page-break errors require visual inspection. |
| DOCX ZIP structure, main content type, package/document relationships and their internal targets, draft text, some unresolved cross-references and captions without detectable numbers, and presence of math; selected LaTeX log warnings | Basic package checks do not prove that an editor can open or render the file. They do not establish Word field freshness, correct section breaks, math, accessibility, citations, typography or equivalence with the PDF. Numbered LaTeX equations and figure/table captions can lose their numbers in Word conversion. |

Inspect all changed and high-risk pages in their **final rendered version**. An automated zero-error result alone does not establish technical correctness, institutional compliance, or submission readiness.
