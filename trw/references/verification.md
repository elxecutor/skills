# Verification checklist

Apply the relevant checks to the requested scope. Record what was actually inspected; a checked source file is not the same as a checked final PDF.

## Content and integrity

- [ ] The reader, problem, objective and scope are clear. Every objective is addressed, or the gap is identified.
- [ ] Each claim, activity, personal detail, date, source and result has adequate evidence. No placeholders, invented facts, unsupported success claims, or fabricated references are presented as final.
- [ ] Methods, cases, assumptions, units, limitations, time windows and outcomes are internally consistent; independent validation is not claimed without evidence.
- [ ] Conclusions follow from results. Recommendations are actionable and justified, and clearly distinguished from completed actions.
- [ ] Headings have relevant content; the logic, sequence, grammar, spelling, punctuation, abbreviations and notation are consistent.
- [ ] Every citation corresponds to a real, relevant reference, and the reference list is reconciled with citations under the required style.

## Visual and structural checks

- [ ] Each table and figure is cited and meaningfully discussed; its caption, count, labels, units, legend, data and source agree with the actual visual. Include “not reached” or equivalent status panels in the figure description.
- [ ] Tables and figures are legible at their final page size; no clipping, overlaps, low-contrast text, misleading zero values, tiny tick labels, incorrect cropping, or inaccessible colour-only distinctions.
- [ ] Equations and their symbols, signs, complement bars, exponents, subscripts, numbering and cross-references are correct in the *rendered document*. PDF text extraction may omit overlines and other positioned marks; it is not proof that they are absent or correct.
- [ ] Contents, lists, section numbers, captions, cross-references, references and appendix names match actual pagination and text. Check front matter and main matter numbering independently.
- [ ] Page dimensions, orientation, margins, running headers, landscape pages, table continuations, page breaks and blank pages meet the actual requirements. Do not assume a page with no extractable text is visually blank.
- [ ] Final PDF, if requested, opens, has the expected page count, and has been visually reviewed at normal reading and print scale; spot-check the user-specified pages and all changed/high-risk pages. If full-page inspection was not done, state the coverage.

## Build and inspect a PDF

The [production pipeline](./production-pipeline.md) documents `build_report.py` and `validate_report.py`, including dependencies, commands, limitations, and no-overwrite behaviour. Run the applicable automated checks first, then conduct the visual and evidence checks below; automated success does not replace them.

1. Determine the existing project's build method and use it without overwriting unrelated work. For LaTeX, capture errors and warnings and compile enough times for citations and cross-references to stabilise. Do not claim success after a failed or stale build.
2. Inspect basic metadata with `pdfinfo '<report.pdf>'`; inspect relevant pages' sizes and rotations with a page range if the report mixes portrait and landscape. Use `pdftotext -layout '<report.pdf>' -` for a searchable structural check, aware that equations and figures may not extract faithfully.
3. Optionally run `python3 <skill-dir>/scripts/pdf_inventory.py '<report.pdf>' --find 'Figure 2.11'`. The helper reports physical PDF pages, which may differ from the printed page numbers. Its sparse-text warning also catches image-only figures and scans; inspect them visually before deciding anything is blank.
4. Render an affected physical PDF page to a fresh review path, for example `pdftoppm -f 16 -l 16 -r 150 -png '<report.pdf>' '/tmp/opencode/report-review/page'`, with the output directory created first and a prefix that will not overwrite other work. Open the produced image to inspect it. Use the same method for every relevant changed or suspicious page, including landscape figures and equations.
5. Recheck after any final edits and final compilation, not only an earlier version. Report any unresolved LaTeX errors, overfull boxes, float placement/clipping, missing fonts/references, inaccessible elements, unverified evidence, or checks that could not be performed. Distinguish warnings from actual observed defects.

Do not claim PDF accessibility compliance solely from a visual inspection or from searchable text. If accessibility is required, assess semantic tagging, reading order, alternative text, and assistive-technology behaviour with suitable tools and disclose what was tested.
