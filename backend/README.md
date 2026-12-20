# backend/

The ArogyaX API: a FastAPI modular monolith (Python 3.12, SQLAlchemy 2 async + Alembic, Pydantic v2, uv) on Postgres 17 + pgvector.

Provides auth, consent, audit, sync, content/KB, hybrid retrieval, the switchable LLM adapter with guardrail validator, screening records, model/content manifest, appointments, notifications, telemedicine signaling, signed prescriptions, facilities/pricing, OCR, admin and jobs. Deployed to Railway (Docker, Free plan; 0.5 GB RAM budget — see ADR-0001).

See [`docs/production-plan/00-design.md`](../docs/production-plan/00-design.md) §4, §5 and Phase 1.
