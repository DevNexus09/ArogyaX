# ADR-0010 — Local S3 storage: SeaweedFS replaces MinIO

## Status
Accepted

## Date
2026-12-20

## Context
- Design C6 uses S3-compatible storage: Cloudflare R2 (or Supabase Storage) in staging/production, and **MinIO** in the local Docker Compose stack (Task 0.3).
- On 2026-12-20 `make dev` failed: `minio/minio` and `minio/mc` no longer exist on Docker Hub, and `quay.io/minio/minio` is gone too. MinIO stopped publishing free images.
- Local storage only has to speak the S3 API well enough for presigned uploads/downloads (Phase 11 doctor documents, Phase 12 prescription PDFs, Phase 13 OCR uploads). Production is not affected.

## Options
### Option A — SeaweedFS *(chosen)*
- Pros: mature (since 2014), Apache-2.0, one container (`weed server -s3`), ~90 MB RAM, S3 with access-key auth, bucket created with its own `weed shell` (no extra image).
- Cons: no web console; S3 is one of several SeaweedFS features, so config looks different from MinIO.

### Option B — RustFS
- Pros: closest MinIO look-alike, has a console, Apache-2.0.
- Cons: young project still maturing.

### Option C — Versity S3 Gateway
- Pros: very light, stores plain files.
- Cons: smaller community.

### Option D — skip local S3 until Phase 11
- Pros: no work now.
- Cons: the decision just moves; Phase 0 exit criteria expect a full local stack.

## Decision
Use **SeaweedFS `chrislusf/seaweedfs:4.58`** as the `s3` service in `infra/docker-compose.yml`, S3 on port 9000, with local-dev-only keys in `infra/seaweedfs/s3.json` (`arogyax` / `arogyax-dev-secret`, matching `.env.example`). A one-shot `s3-init` service (same image) creates bucket `arogyax-dev`.

Checked on 2026-12-20: container healthy, bucket created (re-running reports "already exists"), boto3 put/get works with the dev keys, a wrong secret is rejected (`SignatureDoesNotMatch`).

## Consequences
- No new runtime or dev dependency in the app; only the dev Docker image changed. Backend code keeps talking to "S3" through `S3_ENDPOINT` + keys, so R2 in production is unchanged.
- Phase 11 storage tests use SeaweedFS (or moto) instead of MinIO.
- Pinned image tag: bump deliberately (Dependabot won't update compose images unless configured).

## Owner sign-off
- [x] Approved by owner — chose SeaweedFS, 2026-12-20
