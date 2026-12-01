# Skeleton generation and evidence-led drafting

## Produce a useful skeleton

Identify report type, reader, objectives, scope, governing format, and available evidence. Generate only the headings justified by the assignment. Under each heading identify: the question to answer, evidence needed, intended analysis, and optional figures or tables. Mark all unavailable facts as draft gaps, never as completed work.

`python3 <skill-dir>/scripts/build_report.py init --type <type> --output <new-main.tex>` creates a numbered LaTeX draft. Available types are `siwes`, `research`, `design`, `simulation`, and `experimental`; the headings are adaptable examples, not mandatory institutional chapter names. Evidence and possible visuals appear as **source comments**, not as claims that such visuals exist.

The generator converts common Latin accents, including Yoruba dot-below and tone marks, in title, author, and date metadata into `pdflatex`-compatible accent commands. It rejects unsupported characters with their Unicode code point **before writing the draft**; do not strip or change a person's name to make a build pass. This conversion applies to generated metadata, not arbitrary text later added to the report. Check the rendered name: `pdflatex` may position its accent correctly while PDF text extraction or assistive technology separates it from the letter. Adapt the template or use a separately authorised Unicode-capable workflow when visual or accessible fidelity requires it.

| Type | Questions and evidence | Potential illustrations, only if evidenced |
| --- | --- | --- |
| SIWES | What was the placement context? What did the student actually do? What problem, action and outcome are recorded? | Verified organisation structure, permitted work photographs, activity schedule |
| Research | What is the problem and gap? How were materials, data and methods selected? What results answer each objective? | Study workflow, dataset summary, findings with uncertainty |
| Design | What are the requirements and constraints? What alternatives and calculations support the design? How was it verified? | Requirements table, block diagrams, calculations and verification results |
| Simulation | What equations, assumptions, parameters, boundaries, cases and solver were used? What outcomes and limitations follow? | Model architecture, parameter register, time traces or scenario comparisons |
| Experimental | What apparatus, procedure, calibration, samples and data analysis were used? What was observed, with what uncertainty? | Apparatus diagram, specimen table, observations and uncertainty plots |

## Transform source material into chapters

1. **Ingest and classify.** Read relevant logbooks, specifications, lab notebooks, run logs, code, datasets, calculations and references. Mark each datum observed, simulated, assumed, proposed or unknown; note its original location and date.
2. **Plan each section.** Associate objectives with questions, sources, methods, expected outputs, and the relevant reader. Group related ideas; remove irrelevant material and duplicate explanations.
3. **Draft from evidence.** Explain the technical idea needed by the reader, then describe what actually happened and under what conditions. Define terms and variables and cite prior work. A detailed section should give useful rationale, method and interpretation, not generic filler.
4. **Calculate and interpret.** Check key values against the source, show derivations only to the depth required, introduce visual evidence, explain the finding and its limitation, then connect it to the objective.
5. **Reconcile globally.** Compare the abstract, objectives, methods, results, captions, conclusions and recommendations; reconcile all values, chronology, roles, claims and terminology. A finding should not appear only in the abstract or be stronger in the conclusion than in the evidence.
6. **Request missing evidence.** Ask focused questions or preserve explicit `[NEEDS VERIFICATION: ...]` markers. Do not invent a project, an 80-page result, a reference, or filler to meet a length target.

When revising an existing report, preserve its source and structure unless the user's request or a demonstrated defect warrants a change. Supply the skeleton and/or generated files only in a user-authorised location.
