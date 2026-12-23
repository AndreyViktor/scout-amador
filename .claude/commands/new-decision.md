# /new-decision [title]

Use when a choice shouldn't be undone by accident, or a pending decision (DP-xx) is settled.

1. Copy `docs/decisions/000-template.md` to `docs/decisions/NNN-title.md`, with the next free number.
2. Say what was decided and why. List the options that were rejected and the reason.
3. Link measured numbers in `docs/evidence/` instead of repeating them.
4. Add it to "All decisions" in `docs/architecture.md`, and to the stack table if it belongs there.
5. If it settles a DP, remove that row from `CLAUDE.md`, and change the ADR's status if it was Proposed.
6. If it replaces an older ADR, mark that one "Superseded by ADR-NNN". Don't rewrite it.
