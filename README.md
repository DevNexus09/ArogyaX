# ArogyaX

Offline-first, multilingual (Bangla / English / Banglish) healthcare PWA for Bangladesh — from "I have a health concern" to screening, a verified doctor, consultation and cost-aware follow-up.

**Status: in development**

## Modules
1. **Arogya AI** — offline symptom understanding, follow-up questions, diabetes risk screening, doctor-reviewed health guidance (never diagnoses or prescribes).
2. **Nutrition** — budget-aware meal plans from Bangladeshi foods and market prices.
3. **Appointments** — verified doctors, slot booking, reminders.
4. **Telemedicine** — WebRTC consultations and signed prescriptions.
5. **Facility & Cost finder** — Dhaka facilities and itemized test/medicine cost estimates.

## Repo layout
```
frontend/   React + TypeScript PWA (runs the Arogya AI pipeline in-browser)
backend/    FastAPI modular monolith (Postgres + pgvector)
ml/         Model training & evaluation workspace
content/    Doctor-reviewed ontology, safety rules, workflows, guidance
infra/      Local dev stack and deployment config
docs/       Production plan, decisions (ADRs), changelog
```

## Docs
- Implementation plan: [`docs/production-plan/README.md`](docs/production-plan/README.md)
- System design: [`docs/production-plan/00-design.md`](docs/production-plan/00-design.md)
- Contributor / agent rules: [`CLAUDE.md`](CLAUDE.md)
