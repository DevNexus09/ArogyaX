# content/ontology/ — symptom ontology

**Format:** `symptoms.json` — ~150 entries `{code, label_en, label_bn, banglish_variants[], bn_variants[], en_variants[], body_system, uci_feature?, topics[]}` (design §6.2), validated by `content/schemas/`.

**Who edits:** Claude Code drafts entries and variants; the owner adds real-world phrasings; the doctor reviews labels and mappings.

**Review requirement:** a doctor (reviewer role) must approve every change before it can reach patients. Claude Code and the owner write drafts only (CLAUDE.md MEDICAL SAFETY RULE).

**Status values:** `draft | in_review | approved | retired`. Status is recorded by the in-app review flow and exported per content hash to `content/approvals/*.json` — never hand-edited in these files. Only `approved` content is ever served to patients (server and content-pack builder both enforce it).
