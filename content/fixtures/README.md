# content/fixtures/ — conformance and test fixtures

**Format:** JSON/JSONL golden files: safety-rule cases, workflow conversations, NLP pipeline cases, RAG eval questions. The same fixtures run against the TypeScript and Python implementations in CI (design C5).

**Who edits:** Claude Code and the owner; doctor-provided cases are copied in verbatim.

**Review requirement:** engineering data — no doctor approval needed. Changes go through normal code review and CI.

**Status values:** not used here — fixtures test content, they are never shown to patients. (Reviewed folders use `draft | in_review | approved | retired`.)
