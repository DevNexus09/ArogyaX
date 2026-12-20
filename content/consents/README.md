# content/consents/ — consent texts

**Format:** `<kind>.<locale>.md`, where kind is `online_ai | voice_server | record_share | research_feedback` (design §5) and locale is `bn | en`. Front-matter: `kind`, `version` (integer; bump it for any wording change after approval), `locale`, `authoring_status (draft|ready)`. The body is short, plain-language Markdown.

**Loading:** `cd backend && uv run arogyax seed-consents` copies these files into the `consent_texts` table. New rows always start as `draft`. A changed body is refused for a version that is no longer draft: bump `version` instead.

**Who edits:** Claude Code drafts; the owner chooses the wording; the doctor/supervisor reviews in Phase 4.

**Review requirement:** a reviewer must approve each version before it is shown to patients. A consent can only be **granted** against an approved version. Revoking always works.

**Status values:** `draft | in_review | approved | retired`, recorded by the review flow, never hand-edited in these files.
