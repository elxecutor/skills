---
name: acquaint
description: Read AGENTS.md, its linked guidance, and any workspace MILESTONES.md to identify a project's conventions, workflows, constraints, environment rules, and progress. Use at the start of a session or when the user asks to review project instructions.
---

# Acquaint

## Goal

Know what to do in the context of this project — not to summarize files, but to extract actionable guidance for how to behave, what workflows to follow, and what constraints apply.

## Steps

1. Locate project guidance
   - Try `./AGENTS.md` (workspace root)
   - Try `~/.local/share/opencode/AGENTS.md` (opencode config)
   - If neither AGENTS.md exists, ask the user for the path
   - Also check for `./MILESTONES.md` (workspace root); continue if it is absent

2. Read AGENTS.md and, if present, MILESTONES.md; extract relative links to guidance (e.g., `./docs/COLLABORATION.md`)
   - Resolve paths relative to the file's location
   - Skip broken links; note them for the user

3. Extract actionable knowledge:
   - **Behavioral expectations** — how should the agent act? (proactive vs reactive, when to ask, when to act)
   - **Workflows** — git branching, testing, linting, commit conventions, PR process
   - **Constraints** — what NOT to do (no sudo, no committing secrets, no unprompted commits)
   - **Environment** — venv paths, tool locations, system-specific rules
   - **Milestones** — project progress, pending work, dependencies, and acceptance or testing criteria; treat the roadmap as context, not authorization to start work
   - **Missing/broken files** — report any linked docs that couldn't be read

4. Internalize, don't recite
   - The output of this skill is the agent's understanding, not a report to the user
   - Only surface issues (broken links, ambiguities) that affect the ability to work
