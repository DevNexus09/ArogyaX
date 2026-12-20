# infra/

Deployment and local-development infrastructure: Docker Compose for local dev (Postgres + pgvector, SeaweedFS as local S3 — ADR-0010, Mailpit), container definitions, and configuration for the free-tier hosts (Cloudflare Pages, Railway, Hugging Face Hub, Neon, S3-compatible storage, Brevo, Cloudflare TURN/Tunnel, cron-job.org).

No secrets live here — see `.env.example`. See [`docs/production-plan/00-design.md`](../docs/production-plan/00-design.md) C6 and Phase 0.
