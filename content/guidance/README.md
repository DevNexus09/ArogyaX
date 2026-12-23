# content/guidance/ — knowledge-base guidance topics

**Format:** `<slug>/{bn,en}.md` with front-matter `slug, title_bn, title_en, topic_group, symptom_codes[], red_flag_rule_ids[], sources[{name,url,accessed}], authoring_status (draft|ready)`. Sections: overview · common symptoms · safe self-care · when to see a doctor · danger signs · myths (optional). Sources: WHO, DGHS/IEDCR, NHS, CDC, BMDC-aligned (design §6.6).

**Headings:** `bn.md` and `en.md` both use the same English headings (`## Overview`, `## Common symptoms`, `## Safe self-care`, `## When to see a doctor`, `## Danger signs`, optional `## Myths`). They are fixed section keys; the app shows the translated heading. Everything under them in `bn.md` is Bangla.

**Who edits:** Claude Code drafts from the cited sources (LLM-assisted drafts allowed); the owner spot-checks; the doctor approves each topic. `authoring_status: ready` only means "ready for review".

**Review requirement:** a doctor (reviewer role) must approve every change before it can reach patients. Claude Code and the owner write drafts only (CLAUDE.md MEDICAL SAFETY RULE).

**Status values:** `draft | in_review | approved | retired`. Status is recorded by the in-app review flow and exported per content hash to `content/approvals/*.json` — never hand-edited in these files. Only `approved` content is ever served to patients (server and content-pack builder both enforce it).
