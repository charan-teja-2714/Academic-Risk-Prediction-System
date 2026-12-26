# Engineering Academic Data Ingestion — Architecture Review & Roadmap

**Parent Architecture:** [engineering_data_ingestion_architecture.md](engineering_data_ingestion_architecture.md)  
**Document Type:** Read-Only Compatibility Review, Gap Analysis & Implementation Plan  
**Repository Baseline Inspected:** `I:\FYP26_27\ABC` (schema `v0.3.0-draft`, templates `v0.3.1`, domain-separated backend & frontend)

---

## 1. Existing Architecture Compatibility Matrix

| Existing Component | Actual Repository Path | Compatibility Status | Notes |
| :--- | :--- | :---: | :--- |
| Academic schema (`v0.3.0-draft`) | `docs/engineering_college_data_schema.md` | **Compatible (No Changes)** | 20 MVP + 6 deferred tables; immutable attempts/revisions align cleanly with Stages 6–13 |
| Institution config schema | `config/engineering_institution_config.schema.json` | **Compatible (No Changes)** | Draft 2020-12, `draft` vs `active`, typed override `$defs` (`ltpMetadata`, `subjectRuleOverride`, `offeringPolicyOverride`) |
| Example draft config | `config/engineering_institution_config.example.json` | **Compatible (No Changes)** | Useful for dev/tests; must be blocked for `active` ingestion (`CFG_DRAFT_NOT_ALLOWED_ACTIVE`) |
| Config validator | `backend/src/data/engineering_college/config_validator.py` | **Compatible (Ready to Reuse)** | Directly plugs into Stage 5 (`validate_institution_config()`, `require_valid_active()`, `compute_canonical_config_checksum()`, `validate_assignment_ranges_non_overlapping()`) |
| Excel templates (`v0.3.1`) | `templates/engineering_college/*_v0.3.1.xlsx` | **Compatible (Ready to Reuse)** | Byte-reproducible, `142` verified OOXML validations, `0` formulas/macros/PII |
| Template generator & tests | `scripts/generate_engineering_templates.py`, `tests/data/test_engineering_templates*.py` | **Compatible** | Supports `--config` pre-population after validator check |
| Engineering API router | `backend/app/routers/engineering_api.py` | **Ready to Extend** | Strict domain isolation; prediction endpoints stay HTTP `503 MODEL_NOT_VALIDATED`; ingestion routes should mount under `/api/engineering/ingestion/*` |
| Backend config | `backend/app/config.py` | **Needs Addition (Next Phase)** | Add `ENGINEERING_DB_PATH` (default `backend/data/engineering_college.db`) without touching `DB_PATH` (`academic_risk.db`) |
| Existing SQLite DB | `backend/data/academic_risk.db` (`372,736` B) | **Isolated (DO NOT TOUCH)** | Contains OULAD (`oulad_batches`, `oulad_results`) and legacy synthetic Phase 1 tables only |
| Frontend engineering client & pages | `frontend/src/api/engineeringClient.ts`, `frontend/src/pages/engineering/` | **Ready to Extend** | Isolated `/api/engineering` client; add ingestion pages only when backend ingestion APIs exist |
| OULAD research stack | `backend/models/oulad/`, `oulad_api.py`, `oulad_*` services | **Untouched & Isolated** | Zero shared prediction/ingestion code |

---

## 2. Identified Gaps (Not Yet Implemented)

1. **No engineering database or migrations yet:** `backend/data/engineering_college.db` and DDL migrations for the 20 MVP tables (plus ephemeral staging tables `ingestion_staging_batches`, `ingestion_staging_rows`) do not exist yet.
2. **No authentication / RBAC / faculty identity layer:** Neither FastAPI nor `engineering_api.py` enforces faculty login, `institution_id` session binding, or department/offering authorization yet.
3. **No isolated institutional identity-matching directory:** Required only if faculty ever search by student name in Channel B or future Channel C.
4. **Placeholder `/api/engineering/schema` endpoint:** Currently returns `schema_status: "draft_not_finalized"`, `schema_version: None`, `fields: []` — needs to expose read-only `v0.3.0-draft` ingestion descriptors later.
5. **No rule-based engineering risk assessment implemented:** `/api/engineering/status` currently reports `rule_based_recommendations: False`; if introduced later, it must carry explicit non-ML labeling.
6. **Packaging gap:** `jsonschema` (`4.23.0` installed locally) is still not pinned in `backend/requirements.txt`.
7. **Staging table design outside core 20 MVP tables:** The `v0.3.0-draft` schema defines `data_ingestion_batches` (#20) but does not yet define temporary staging tables for Stage 11 review. They can be added as two strictly ephemeral operational tables (`ingestion_staging_batches`, `ingestion_staging_rows`) without altering any of the 20 canonical academic tables.
8. **Legacy/Pre-existing note:** `ml_pipeline/train.py` has a known pre-existing `SyntaxError` (unrelated legacy Phase 1 code — leave untouched unless requested).

---

## 3. Key Design Decisions Recorded

| # | Decision | Rationale |
| :-: | :--- | :--- |
| **D1** | **All 3 channels share one 15-stage canonical pipeline** | Eliminates validation drift between Excel, manual forms, and future AI entry |
| **D2** | **All-or-nothing atomic batch commit as initial default** | Prevents orphaned cross-sheet records and simplifies audit/rollback |
| **D3** | **Separate SQLite file (`engineering_college.db`)** | Guarantees zero risk to `academic_risk.db` (OULAD + legacy demo) while keeping dev simple |
| **D4** | **Dialect-neutral repository layer** | Avoids SQLite lock-in and preserves clean migration to PostgreSQL (RLS + `EXCLUDE USING gist`) |
| **D5** | **Two-phase Validate/Stage -> Explicit Approve/Commit** | Guarantees human review and idempotent retries before canonical writes |
| **D6** | **Immutable multi-attempt & multi-revision history** | Preserves `v0.3.0-draft` semantics (`attempt_seq >= 2`, `outcome_revision_seq >= 2`) |
| **D7** | **Ephemeral staging separate from canonical MVP tables** | Keeps `20` canonical tables pure and free of invalid/unapproved rows |
| **D8** | **Zero LLM implementation in current phase** | Keeps Channel C strictly behind an unimplemented protocol interface |

---

## 4. Risks & Mitigations

| Risk | Likelihood | Impact | Mitigation |
| :--- | :---: | :---: | :--- |
| Excel users paste invalid values bypassing `v0.3.1` alerts | High | High | Stage 3–10 backend validation independently enforces every rule |
| SQLite write contention during concurrent faculty uploads | Medium | Medium | WAL mode, `busy_timeout`, `BEGIN IMMEDIATE`, short write-only transactions; migrate to PostgreSQL when multi-user load grows |
| Accidental PII leakage in uploads, notes, or logs | Medium | Critical | Strict header blacklist, regex free-text scan, pseudonym-only canonical tables, log redaction |
| Post-cutoff marks/outcomes leaking into early snapshots | Medium | Critical | Mandatory separation of event date vs availability date, `missing_graded_at_policy = "exclude_from_cutoff_snapshot"`, target-sheet isolation |
| Missing RBAC allowing cross-tenant / cross-dept access | High (until built) | Critical | Require authenticated tenant/role binding before exposing live institutional ingestion endpoints |
| Unverified institutional `v0.3.1` Excel rendering in Microsoft Excel | Low–Medium | Low | Run manual spot-check in Microsoft Excel before distributing to external faculty |
| `draft` regulation config mistakenly used for `active` data | Medium | High | Hard gate via `result.require_valid_active()` in Stage 5 |

---

## 5. Unresolved Questions for Stakeholder / Architecture Sign-Off

1. **Authentication provider:** Will faculty auth use local session JWTs, college SSO (SAML/OIDC), or an institutional API key during the first pilot?
2. **Name-lookup directory:** Does the pilot college want strictly `anonymous_student_id`-only entry (simplest, zero PII stored), or an isolated encrypted student-lookup directory for Channel B/C?
3. **`previous_offering_code` policy:** Should an unmatched `previous_offering_code` be a `warning` (allowing partial historical backfill order) or a blocking `error`?
4. **Raw Excel file retention duration:** Exact number of days (`institutions.data_retention_days`) to retain uploaded `.xlsx` files vs retaining only `file_sha256` and redacted batch logs.
5. **v0.3.0 upload compatibility:** Should ingestion accept deprecated `v0.3` templates alongside `v0.3.1`, or strictly require `v0.3.1+`?
6. **Examination Office RBAC split:** Should `Final_Outcomes_TargetOnly` and `Final_Semester_Outcomes` require a separate exam-cell role distinct from regular course faculty?
7. **Pilot institution onboarding:** Final approved active JSON configuration (Vignan or first pilot college) signed off with lowercase `config_checksum_sha256`.

---

## 6. Minimum Authorization & RBAC Permission Matrix

The engineering database and validation engine may be developed independently, **but no functional ingestion endpoint may be exposed without server-side authentication, faculty identity binding, and authorization enforcement**. Every permission check derives `institution_id` and role scope from the authenticated server session — never trusting client-supplied IDs alone.

| Permission | Scope Enforced | Minimum Required Operations |
| :--- | :--- | :--- |
| `institution:access` | `institution_id` | View institution metadata, active regulation configs, and own tenant batches |
| `department:access` | `(institution_id, department_code)` | Access department offerings, rosters, and batch summaries within assigned department(s) |
| `offering:access` | `(institution_id, offering_id)` | Enter/review attendance, assessment components, and marks for assigned offerings only |
| `roster:read` | `(institution_id, offering_id / semester_id)` | Read authorized pseudonymized student roster (`anonymous_student_id` tokens; never cross-dept leakage) |
| `academic_record:create` | `(institution_id, offering_id / semester_id)` | Validate, stage, and submit new initial records (`attempt_seq = 1`, attendance snapshots, status events) |
| `academic_record:revise` | `(institution_id, offering_id / semester_id)` | Append immutable retakes (`attempt_seq >= 2`) or corrections; never overwrite immutable prior rows |
| `exam_outcomes:manage` | `(institution_id, regulation/term)` | Separate Examination-Office privilege to stage/approve `Final_Outcomes_TargetOnly` and `Final_Semester_Outcomes` (including revaluation/supplementary revisions) |

---

## 7. Recommended Phased Implementation Sequence

1. **Task 9 — Engineering SQLite Schema & Migrations (`engineering_college.db`):**
   Pin `jsonschema` in `backend/requirements.txt`; add `ENGINEERING_DB_PATH` to `backend/app/config.py`; create versioned migrations for the `20` MVP tables + `2` ephemeral staging tables (`ingestion_staging_batches`, `ingestion_staging_rows`); write FK/constraint/composite-key & immutability unit tests (leaving `academic_risk.db` untouched).
2. **Task 10 — Canonical DTOs, Validation Engine & Repository Layer:**
   Implement Stages 3–10 (schema, Stage 5 config validator integration, composite FKs, academic rules, dedup/revision classifier, PII scanner, temporal leakage checks) and the shared `ValidationIssue` contract, completely decoupled from HTTP/Excel.
3. **Task 11 — Foundational Auth, Faculty Identity & RBAC Enforcement (Mandatory Gate Before Any Live Ingestion Endpoint):**
   Implement authenticated faculty sessions, server-side `institution_id` binding, and the 7 minimum permissions above (`institution:access` through `exam_outcomes:manage`). **No functional ingestion endpoint may be exposed prior to this step passing authorization tests.**
4. **Task 12 — Channel A: Excel Upload Ingestion Service & API:**
   Implement `.xlsx` parser (`defusedxml` + `openpyxl`), RBAC-protected staging/approval endpoints under `/api/engineering/ingestion/*`, error-report exporter, and full adversarial upload tests.
5. **Task 13 — Channel B: Manual Entry Backend API & Dynamic Form Descriptor:**
   Implement RBAC-protected `/api/engineering/ingestion/manual/form-descriptor` and `/validate` feeding the exact same Stages 3–15 pipeline; add single & bulk parity tests against Excel uploads.
6. **Task 14 — Frontend Excel Upload & Manual Entry UI:**
   Replace disabled placeholders with clean upload/review/error-report and dynamic form/grid UIs while keeping `/api/engineering/*/predict` gated at HTTP `503 MODEL_NOT_VALIDATED`.
7. **Future (Post-Pilot) — Channel C (AI-Assisted Entry) & PostgreSQL Migration:**
   Only after Channels A/B + RBAC are validated in pilot, an isolated read-only identity-resolution service exists, and DPDP/ethics approvals favor local/on-premise or safeguarded extraction.

---

## 8. Verification Checklist (Task 8.1 Updated)

- [x] All three channels (Excel, Manual, Future AI) converge into one 15-stage canonical ingestion pipeline.
- [x] Manual entry enforces the exact same validation rules as Excel upload.
- [x] Future AI cannot guess identities, bypass validation, skip faculty confirmation, or write directly to DB.
- [x] SQLite (`engineering_college.db`) is documented as the approved initial DB with explicit PostgreSQL migration path.
- [x] Existing OULAD system and `backend/data/academic_risk.db` remain completely isolated and untouched.
- [x] Immutable multi-attempt and multi-revision semantics from schema `v0.3.0-draft` are preserved.
- [x] Temporal leakage prevention (event date vs availability date) is explicitly documented.
- [x] Zero code, DB, migration, API, frontend, ML, OULAD, or Git commit/push changes performed.

