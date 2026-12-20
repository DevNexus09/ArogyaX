# content/workflows/ — screening workflows

**Format:** Versioned JSON state machines, e.g. `diabetes_screening`: the 16 UCI features, a question per feature in bn/en/banglish, entry conditions, skip logic and "don't know" handling (design §6.1 step 9).

**Who edits:** Claude Code drafts; the doctor reviews question wording, entry conditions and result bands.

**Review requirement:** a doctor (reviewer role) must approve every change before it can reach patients. Claude Code and the owner write drafts only (CLAUDE.md MEDICAL SAFETY RULE).

**Status values:** `draft | in_review | approved | retired`. Status is recorded by the in-app review flow and exported per content hash to `content/approvals/*.json` — never hand-edited in these files. Only `approved` content is ever served to patients (server and content-pack builder both enforce it).
