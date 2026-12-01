# Report formatting and pagination

## Precedence and default profile

Apply the institution's, supervisor's, client's, publisher's, or user's actual rules first. The following are **configurable CVE 401-inspired defaults**, not proof of compliance with an unspecified department:

- A4, portrait unless a table or figure genuinely needs landscape; 12-point readable text; approximately 38 mm binding-side margin and 25 mm on the other sides; double-spaced body text. Adjust for binding or a required template.
- One coherent hierarchy of chapter, section, and subsection headings. Use generated numbering; do not type numbers into titles as well as enabling automatic numbering.
- Start a chapter on a new page. Avoid forced blank pages unless the document's binding rules require them. Keep headings with following text and avoid isolated lines, cropped content, or captions stranded away from their material.
- Distinguish the **physical PDF page number** from the printed page label. Use lower-case Roman numerals for front matter and Arabic numerals restarted at the main text if required; count title/chapter opening pages as the governing rules specify, including any pages whose numbers are intentionally hidden.
- Generate the table of contents and optional lists of tables and figures from headings and captions; compile repeatedly until references and page numbers stabilise. Check the output rather than assuming that correct source commands produced correct pages.
- Tables normally have captions above; figures have captions below. Number each in order of appearance, with separate sequences, according to the required style. Place, label, cite and discuss each item as described in `equations-figures-tables.md`.
- Centre displayed equations and place their consistent numbers at the right if this is the applicable style. Define variables on first use and check symbols, units, subscripts, superscripts, signs, overbars and equation references in the **rendered** file.
- Use a consistent reference style, hanging indentation if required, and labelled appendices. Do not impose typeface, abstract length, binding style, front-matter order, or blank-page rules that the assignment does not specify.

## LaTeX production

`../templates/report-template.tex` and the `build_report.py init` command produce editable **drafts**, not verified institutional templates. The supplied class uses `report`, Roman front matter, Arabic main matter, `geometry`, chapter-based numbering, and generated contents. It marks unknown details visibly. Adapt it before submission.

Use `pdflatex` with shell escape disabled and rerun it until contents and references stabilise; run BibTeX or Biber when the source requires it. The build helper handles common BibTeX/Biber cases and retains a log, but complex projects may require their own build system. Avoid replacing an existing project's established build process without reason.

## Word production

`../templates/report-template.docx` is a **Pandoc reference document**, not a fully written report: it supplies baseline styles, dimensions and a page-number footer for optional conversion from LaTeX. The LaTeX source and `pdflatex` PDF remain authoritative for the supported pipeline.

Word conversion may lose or alter custom LaTeX macros, citations, field values, equations, figures, cross-references, page breaks, front/main section transitions, or page numbering. In particular, the reference document **does not by itself guarantee Roman-to-Arabic pagination or a populated contents page**. Update fields and implement any needed section breaks/numbering in Word or a compatible editor, then inspect a rendered copy. Never promise Word/PDF visual equivalence without checking both.
