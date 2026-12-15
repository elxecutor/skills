# Install Lecture for OpenCode

This is a separate engineering coursework skill; it does not modify `teach`.

## OpenCode

Copy the entire `lecture/` folder, including its reference files. For a user-wide installation, place it at `~/.config/opencode/skills/lecture/`. For a project-only installation, use `.opencode/skills/lecture/` in the project root. The resulting path must be `lecture/SKILL.md` under the chosen skills directory.

Confirm `lecture` appears in the available skills. If needed, run `/reload` in OpenCode. Invoke it with `@lecture` or ask OpenCode to use the `lecture` skill. Keep course materials in a workspace accessible to OpenCode.

## Other hosts

For Codex, install under the configured Codex skills directory (commonly `~/.agents/skills/lecture/SKILL.md` on Linux or `%USERPROFILE%\.agents\skills\lecture\SKILL.md` on Windows) and invoke it using that host's skill syntax. For ChatGPT Projects, copy the contents of `SKILL.md` (excluding the YAML header) into project instructions, and optionally upload the reference files. This is not a native skill installation.

No scripts, external dependencies, or automatic reminders are included. Verify installation and skill discovery in the target host.

## Example requests

- Teach EEE 457 from the supplied notes, section by section. Explain the physical meaning of each transfer function and test my understanding.
- Derive the MOSFET drain current equations from the assumptions in my lecture notes.
- Guide me through this engineering past paper with hints before solutions.
- Test my recall of signals and systems using unfamiliar problems, one at a time.
