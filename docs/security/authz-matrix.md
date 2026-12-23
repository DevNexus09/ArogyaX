# Authorization matrix (role × capability)

Source of truth for who may do what. Every endpoint enforces it server-side with
`require_roles(...)` (role gate) and/or `ensure_owner_or_roles(owner_id, user, ...)` (row ownership),
both in `backend/app/core/authz.py`. Each phase **appends rows** when it adds endpoints, and the
"Enforced by" column is filled in once the endpoint exists.

Roles (`users.role`): **patient** (default at registration), **doctor**, **facility_admin**,
**reviewer** (doctor-reviewer for content), **admin**. Only `active` accounts pass
`get_current_active_user`. `pending_verification` and `suspended` accounts get 403.

Legend: ✅ allowed · 👤 own rows only (`ensure_owner_or_roles`) · 🔗 only with a valid, unexpired
patient share/consent · — denied (403)

| Capability | patient | doctor | facility_admin | reviewer | admin | Enforced by |
|---|---|---|---|---|---|---|
| **Identity (Phase 1)** | | | | | | |
| Register, verify email, login, refresh, logout | ✅ | ✅ | ✅ | ✅ | ✅ | public / refresh token (Task 1.1) |
| Read own account (`GET /auth/me`) | ✅ | ✅ | ✅ | ✅ | ✅ | `get_current_active_user` (Task 1.1) |
| List users, change role/status, set reviewer name and BMDC no. (`/admin/users`) | — | — | — | — | ✅ | `require_roles(ADMIN)` (Task 1.2) |
| Change own role/status via API | — | — | — | — | — (use CLI) | 409 in `PATCH /admin/users/{id}` (Task 1.2) |
| Patient profile, consents | 👤 | — | — | — | — | Task 1.3 |
| Sync push / pull / status (`/sync/*`) | 👤 | 👤 | 👤 | 👤 | 👤 | Every query filters on the caller's `owner_id`; another owner's row id is rejected (Task 3.1) |
| Personal notes (through sync only) | 👤 | 👤 | 👤 | 👤 | 👤 | as above (Task 3.1) |
| Read audit log | — | — | — | — | ✅ | Task 1.4 |
| **Arogya AI** | | | | | | |
| Chat sessions, messages, screenings | 👤 | 🔗 | — | — | — | Phase 7 |
| Submit NLP feedback (with consent) | 👤 | — | — | — | — | Phase 7 |
| NLP feedback queue | — | — | — | ✅ | ✅ | Phase 7 / admin |
| **Content / KB** (design §6.6) | | | | | | |
| Read approved content | ✅ | ✅ | ✅ | ✅ | ✅ | `status = approved` filter |
| Read review queue and items (`/review/*`) | — | — | — | ✅ | ✅ | `require_roles(REVIEWER, ADMIN)` (Task 4.6) |
| Import content, retire items, build / publish packs | — | — | — | — | — (use CLI) | `arogyax content …` (Task 4.6) |
| Approve / request changes | — | — | — | ✅ | — | `require_roles(REVIEWER)`, with name and BMDC number set (Task 4.6, per MEDICAL SAFETY RULE) |
| Read `/manifest` | ✅ | ✅ | ✅ | ✅ | ✅ | public; published packs only (Task 4.6) |
| Model registry / content-pack publish from the app | — | — | — | — | ✅ | Phase 5/14 |
| LLM provider switch | — | — | — | — | ✅ | Phase 8 |
| **Nutrition** | | | | | | |
| Own meal plans | 👤 | — | — | — | — | Phase 10 |
| Nutrition rules review | — | — | — | ✅ | ✅ | Phase 10 |
| **Appointments** | | | | | | |
| Doctor onboarding (submit BMDC reg no.) | — | 👤 | — | — | — | Phase 11 |
| Verify doctors | — | — | — | — | ✅ | Phase 11 |
| Manage own availability / slots | — | 👤 | — | — | ✅ | Phase 11 |
| Search verified doctors and slots | ✅ | ✅ | ✅ | ✅ | ✅ | Phase 11 |
| Book / reschedule / cancel | 👤 | — | — | — | ✅ | Phase 11 |
| See appointments | 👤 | 👤 (as doctor) | — | — | ✅ | Phase 11 |
| **Telemedicine** | | | | | | |
| Join consultation room | 👤 | 👤 (as doctor) | — | — | — | Phase 12 |
| Share records with a doctor (time-bounded) | 👤 | — | — | — | — | Phase 12 |
| Read shared records | — | 🔗 | — | — | — | Phase 12 |
| Write notes, sign prescriptions / test requests | — | 👤 (own consultations) | — | — | — | Phase 12 |
| Read own prescriptions | 👤 | 👤 (issued) | — | — | — | Phase 12 |
| Verify a prescription QR | ✅ | ✅ | ✅ | ✅ | ✅ | Phase 12 (public verify) |
| **Facility & cost** | | | | | | |
| Search facilities, tests, medicines, prices | ✅ | ✅ | ✅ | ✅ | ✅ | Phase 13 |
| Upload document → review extraction → estimate | 👤 | — | — | — | — | Phase 13 |
| Manage own facility's prices | — | — | 👤 (own facility) | — | ✅ | Phase 13 |
| Facility / price CSV import, facility verification | — | — | — | — | ✅ | Phase 13 |

Admins have no implicit access to patient medical rows. A capability is granted only where a ✅
appears.
