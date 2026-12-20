# content/safety/ — red-flag safety rules

**Format:** Versioned JSON rules evaluated over the accumulated symptom state, each with id, conditions (symptom codes, negation-aware), severity and the emergency template to show (design §6.1 step 8, C5). Golden fixtures in `content/fixtures/` are run by both the TypeScript and Python evaluators.

**Who edits:** Claude Code drafts from cited sources; the doctor reviews every rule.

**Review requirement:** a doctor (reviewer role) must approve every change before it can reach patients. Claude Code and the owner write drafts only (CLAUDE.md MEDICAL SAFETY RULE).

**Status values:** `draft | in_review | approved | retired`. Status is recorded by the in-app review flow and exported per content hash to `content/approvals/*.json` — never hand-edited in these files. Only `approved` content is ever served to patients (server and content-pack builder both enforce it).
