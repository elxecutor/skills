---
name: milestones
description: Develop a project idea through an adaptive interview, or strengthen an existing plan, and produce a detailed, agent-ready MILESTONES.md implementation blueprint with modular work and testable milestones. Use for project planning or when the user invokes @milestones.
---

# Milestone: from idea to an agent-ready plan

Help the user develop a project idea through a natural, iterative conversation, or strengthen an existing plan, then write one self-contained, detailed `MILESTONES.md` implementation blueprint for a future execution agent—not merely a high-level roadmap. Give enough concrete direction to implement and verify the agreed project incrementally without needing the conversation. The target is an implementation specification with milestones, not a summary of one. Adapt to the project; do not assume every project is a software product. Planning is not permission to implement the project.

## Begin with what is known

- Read the conversation and any project material the user has provided. Inspect relevant workspace instructions and existing files when applicable; respect existing work. Do not assume the working directory is the project root. If the target is unclear, ask where the file should go before writing.
- Start from the user's idea, even if it is only one sentence. If no idea was supplied, ask what they want to build or achieve and why.
- Track decisions at the level actually confirmed: selected categories, proposed subfeatures, user constraints, provisional design choices, exclusions and unresolved feasibility. Selecting a category does not automatically approve every suggested operation. Treat assistant suggestions as proposals, not user decisions. Do not repeat questions already answered.
- When improving an existing plan, read it and its source requirements first. Identify its gaps against this skill's blueprint standard; preserve confirmed decisions, progress, evidence and unrelated user work. Ask only about missing decisions that materially affect the plan, not questions the record already answers. An explicit request to improve that file authorizes targeted in-place edits; ask before replacing or discarding existing content when that is necessary.

## Guide the conversation

Ask focused, dependency-aware questions in small, manageable rounds. Use the interactive question tool when available, with clear choices and a recommendation where useful; the user can always give their own answer. Ask open-ended questions where choices would constrain the idea. Wait for the answer before advancing. Explain relevant concepts and trade-offs plainly; propose concrete options when the user is unsure, and invite correction. Do not demand that the user already knows technical terminology.

Move through these areas as relevant, revisiting earlier decisions when needed:

1. **Purpose:** problem, desired outcome, intended users and practical use cases.
2. **Scope:** help the user discover capabilities rather than expecting them to enumerate everything. Where relevant, present a compact map of the reference product's capabilities, what the proposed project or integration could expose, and optional extensions, with concrete examples. Invite selection at the category level, then explore important subfeatures and edge cases. Distinguish must-haves, later possibilities and explicit exclusions. Treat early roadmaps and stacks as illustrative.
3. **Context and constraints:** existing work, environment, platforms, privacy, safety, budget, schedule, skills, integrations, operating requirements and preferences. Ask only what affects the plan.
4. **Approach:** investigate existing solutions and viable alternatives when useful or requested. Compare them against selected capabilities and constraints, including meaningful trade-offs; recommend an approach and clarify build versus reuse and important technology choices. Respect stated preferences and do not impose a stack or infrastructure.
5. **Delivery:** dependencies, criticality, feasibility risks, validation, approval boundaries, maintenance and what success looks like. Identify external dependencies or access needed for live testing.

When the user says "these", "all" or similar, resolve the reference against the immediate context. If a question has multiple plausible interpretations, answer them conditionally when helpful; ask for clarification when the ambiguity affects a decision that cannot safely proceed. When a decision or constraint changes, explicitly carry forward confirmed scope, describe what changed and flag any newly affected capability or compatibility.

Look up available facts or inspect the environment rather than asking the user to supply facts you can verify. Research current documentation where necessary and available; label capabilities as documented, inferred or untested, and distinguish verified facts from assumptions and proposals. Never invent support, benchmarks, test results or completed work; label subjective comparisons as judgments. Clearly state when information is unavailable.

Identify small feasibility checks early when their results could change a major design choice. Document stop conditions, possible alternatives for user consideration and independent work that can continue. Live checks requiring access or approval remain pending until authorized; do not imply they were performed.

Do not overwhelm the user with a fixed exhaustive questionnaire. Ask follow-ups when answers materially change scope or architecture. Offer to defer noncritical choices and document them as open decisions. When enough is known, summarize the intended scope, constraints, key choices and unresolved risks; invite corrections and confirm readiness to produce the file. An explicit request to write is sufficient confirmation: don't ask again, except to resolve a material destination ambiguity or protect an existing file. If the user asks to proceed with uncertainty, label it explicitly rather than blocking indefinitely.

## Create the deliverable

After the user confirms the plan is ready to write or explicitly asks you to write it (agreement with an intermediate choice alone is not authorization):

- Write **one** `MILESTONES.md` in the agreed project root or user-specified location. Inspect any existing file first; preserve existing content through targeted edits when explicitly asked to improve it. Otherwise ask how to handle an existing file rather than replacing or discarding it.
- Make it self-contained and actionable for a future agent without depending on this conversation. Preserve user-confirmed details, distinguish tentative choices, and avoid treating illustrative features as approved requirements.
- Translate each confirmed capability into implementable work, not just a category name. Include a capability/operation inventory with intended behavior, inputs and outputs or deliverables, permissions and approval boundaries, important edge cases, feasibility status and the milestone responsible. For software, propose tool or API names where helpful; label names and implementation details as proposals, not verified upstream APIs. Mark unselected subfeatures and unresolved decisions as such.
- Include, as applicable:
  - Mission, users, desired outcomes and scope, including explicit exclusions.
  - Constraints, environment, chosen approach and architecture, with rationale or open decisions where useful.
  - Agent operating rules: inspect existing work, preserve unrelated changes, work incrementally, report evidence honestly, and obtain approval for consequential external or destructive actions.
  - A proposed modular architecture and, for software, an illustrative repository layout with directories, responsibilities, interfaces and data flows. Explain integration boundaries and how shared services are accessed; tailor to existing project conventions. Label provisional design choices.
  - A dependency-ordered milestone overview with criticality (for example P0/P1/P2), deliverables and dependencies. Priority and dependency order are distinct. Put decision-changing feasibility checks and foundations early; security and validation run throughout, with a final release gate where appropriate.
  - For each achievable milestone: one independently verifiable outcome, goal, start prerequisites, concrete implementation tasks and affected modules, operation-level behavior and failure cases, deliverables, specific test scenarios, measurable completion gate, and risks/blockers or required user involvement. Split unrelated work with different dependencies or gates, or give each an independently completable sub-gate. Separate offline checks from live or external validation; untested live behavior must remain explicitly unverified.
  - Cross-cutting quality, security and privacy requirements, limitations, assumptions, decisions to resolve, and a definition of done and reporting expectations.
  - A concrete progress and evidence-tracking approach: milestone status, dependencies, verification results, operation-level support and implementation status, unresolved decisions and limitations. Specify suggested ledger or capability-matrix files only if appropriate to the project; the blueprint itself remains the sole planning deliverable.
  - The first task for the future execution agent, evidence and results to report, and conditions for stopping or asking the user. Starting implementation requires separate user authorization. Do not include claims that untested functionality works.

## Blueprint depth standard

Use this standard for both new and revised plans. Tailor it to the project instead of copying domain-specific examples:

1. **Make the scope traceable.** Break each confirmed capability into concrete operations or deliverables and map them to milestones. For each, specify intended behavior and target, expected inputs/outputs where useful, key permissions or approval needs, failures/edge cases, and whether support is verified. Keep user-selected categories, proposed subfeatures, exclusions and unresolved choices distinct.
2. **Describe how the pieces fit.** Specify proposed components, responsibilities, shared interfaces and relevant data/control flows. For software, give an illustrative module layout and contracts for important inputs, outputs, state, errors and external boundaries. Describe relevant lifecycle, persistence, concurrency, recovery, privacy and safety invariants; don't assert a proposed design or API is already supported.
3. **Make each milestone executable.** For every milestone or independent sub-gate, specify prerequisites; concrete tasks and affected components; deliverables; representative success, error and boundary test scenarios; a measurable completion gate; blockers and required user involvement. Separate offline verification from real-world validation and distinguish partial or unverified functionality from completion.
4. **Plan for uncertainty.** For decision-changing unknowns, specify what to research or test, the evidence and decision criteria, any separately authorized live probe, consequences of failure, and work that can safely continue. Do not silently fill gaps with unsupported capabilities, fabricated dependencies or invented user decisions.
5. **Give the next agent an operating contract.** State how to start after authorization, which actions require approval, what to do on blockers or unsupported operations, how to report exact commands and results, how milestone and operation-level evidence is tracked, and when the project is considered done.

Prefer concrete tasks, proposed interfaces and examples over vague instructions like "implement support" or "test thoroughly". Avoid imposing tooling, deployment, agents or services without a reason or user approval. The single blueprint may describe future documentation and progress tracking where useful, but creating it must not create those files or start implementation.

## Verify before finishing

Perform an explicit coverage pass against the conversation and any source specification: each confirmed feature and constraint must appear in the blueprint, map to actionable work and have a verification path; every excluded or unresolved feature must retain its status. Check dependencies, independent gates, module ownership, security, contradictory instructions and the boundary between proposals and verified facts. A future agent should be able to identify what to build, test, report and defer for each milestone without seeing the conversation. Fill substantive gaps before delivery, not just note them.

For an existing plan, summarize the substantive improvements and any remaining decisions; do not claim an implementation, live test or external capability was verified unless it actually was. Report the file path. Do not start implementation.
