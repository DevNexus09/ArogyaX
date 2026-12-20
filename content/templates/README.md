# content/templates/ — reply templates

**Format:** Versioned JSON templates with slots, per language (bn/en/banglish): clarify, emergency, screening results, limitations, disclaimer (design §6.1 step 12). Every patient-facing answer ends with the disclaimer template.

**Who edits:** Claude Code drafts; the doctor reviews all wording.

**Review requirement:** a doctor (reviewer role) must approve every change before it can reach patients. Claude Code and the owner write drafts only (CLAUDE.md MEDICAL SAFETY RULE).

**Status values:** `draft | in_review | approved | retired`. Status is recorded by the in-app review flow and exported per content hash to `content/approvals/*.json` — never hand-edited in these files. Only `approved` content is ever served to patients (server and content-pack builder both enforce it).
