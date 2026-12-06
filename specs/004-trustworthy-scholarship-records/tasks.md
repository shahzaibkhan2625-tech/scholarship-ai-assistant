# Tasks: Trustworthy Scholarship Records

**Input**: `specs/004-trustworthy-scholarship-records/` — plan.md, spec.md, research.md, data-model.md, contracts/api-delta.md; `adr/0013-verified-means-confirmed-on-the-official-page-listed-is-weaker.md`, `adr/0017-official-page-confirmation-and-evidence-policy.md`, `adr/0009-lifecycle-confirmation-and-gap-closure.md` (amended 2026-12-04)
**Prerequisites**: plan.md and spec.md (approved 2026-12-04, with manager decisions OQ-1 to OQ-9, R-3 and R-4 and deviation D-2). Continues the T-id sequence: the highest id in `specs/*/tasks.md` is T478 (`specs/003-quota-governance/tasks.md`), so the **first id here is T479 and the last is T586 (108 tasks)**.
**Tests**: MANDATORY (constitution Principle V). Every implementation task is preceded by a test task that MUST be written first and MUST fail before the implementation task starts. No test makes a live provider call; the provider, fetch and Qdrant are always fakes, and the existing `-m smoke` tests stay deselected.
**Migrations**: Tasks below only *generate* the single Alembic revision file (`<rev>_trustworthy_records`). **No task runs `alembic upgrade`**: the owner applies it **as the owner role over the direct URL, then re-runs the role script** (runbook sections 14 and 18; `deploy.ps1` does both). DB-backed tests fail until `<rev>_trustworthy_records` is applied; CI runs the whole suite as `scholarship_app` after migrating as the owner and re-running the role script.
**Batches**: the work is grouped into five implementation batches; the owner checks CI once per batch. Each batch heading states what is green at its end.

| Batch | Contents | Tasks | Count |
|---|---|---|---|
| 1 | Deploy automation (R-3) and the `www.` / sub-domain fix | T479-T493 | 15 |
| 2 | `listed`, reversible migration, lifecycle consistency, every consumer | T494-T517 | 24 |
| 3 | Official-page confirmation step | T518-T540, T587 | 24 |
| 4 | Country (R-4), funding, closed/expired, duplicates, conflict policy, ingestion back-off, alert gaps | T541-T567 | 27 |
| 5 | Index, post-deploy checks, eval, audit, close-out | T568-T586, T588-T589 | 21 |

## Format: `- [ ] T### [P?] [US?] Description — path (NEW|EXTENDED) — Depends: … — Satisfies: …`

- **[P]**: different file, no dependency on an incomplete task.
- **[USn]**: user-story phases only (the deploy-automation phase carries no story label). US1 verified semantics and confirmation; US2 consumers of `listed`; US3 clean, current, unique records; US4 index; US5 `www.` de-duplication; US6 conflict, evidence, back-off and alerts.
- **NEW / EXTENDED**: whether the file is created by this feature or gains additive code in an existing file.
- All paths are relative to the repo root `scholarship-ai-assistant/`.
- Steps marked **[OWNER]** are performed or approved by the owner; Claude stops and waits there.

## Hard rules baked into every task (from plan.md, ADR-0013, ADR-0017 and the constitution)

- A fact becomes `known` only with a verbatim quote that `ground_check` re-finds in the fetched page at threshold 1.0; the model's own `confidence` is ignored (constitution Principle I).
- `verified` is set in **one** function, `promote_to_verified`; `mark_confirmed_by_monitoring` sets `listed`.
- A record's own page is found only from listing anchors inside the registry host and path prefixes; never by the model, never guessed. A record without a found page stays `listed` and is not indexed.
- Every LLM call added or changed declares a priority class through 003's gate (the confirmation step and its embeddings: `backfill`); no call bypasses the gate.
- A failure of any kind leaves the record unchanged: it never closes, expires, empties or downgrades a record, and never moves source health.
- `scholarships.country` is the host / study country (decision R-4); legacy country values are copied to `country_raw` and never mapped; group names stay raw and `conditional`.
- The maintenance commands (`merge_duplicates`, `reindex_chunks`) are dry-run by default; `reindex_chunks` and `merge_duplicates` make no LLM request.
- `listing_complete` is set for no source in 004; production is never re-seeded.
- Nothing under `specs/001-*`, `specs/002-*`, `specs/003-*` or `specs/010-*` is modified except by the new contract file in this feature's folder; the Blueprint and PRD are edited by the manager only.
- No secret, credential, page content or `str(exception)` of a provider error is written to a log, a metric label or a recorded reason; deploy scripts never print or pass a secret on a command line.

## Phase order

Batches run in order 1 to 5. Inside a batch, test tasks come first. Batch 1 is independent and ships the faster deploy first. Batch 2 must be applied (T499) before DB-backed tests of Batches 3 to 5 can pass. Batch 3 supplies the confirmation workflow that Batches 4 (conflict, closing signal, country at confirmation) and 5 (indexing) extend, so tasks touching `record_confirmation.py` are sequential: T533, T535, T548, T554, T560, T562, T574, T575, T576.

---

# BATCH 1: deploy automation (R-3) and the `www.` / sub-domain fix (FR-SRC-1/2)

**Green at the end of Batch 1**: the new host helper and candidate de-duplication tests; the deploy-script tests (dry-run, stop-on-first-failure, static safety checks, stubbed `PATH`); the new CI `shellcheck` and PowerShell parse steps; the whole existing suite. **Nothing here touches the database schema**, so no owner step is needed. After this batch the owner has the one-command deploy (`deploy.ps1`) for every later deploy, including Batches 2 to 5.

## Phase 1A: `www.` and sub-domain de-duplication (User Story 5, P2)

**Goal**: a `www.` link is one candidate, a link back to a registered `www.` source is not proposed, a sub-domain of the page's own host is not a different site.
**Independent test**: the same `www.` link on three consecutive fetches creates one pending row, bumped on the second and third sighting.

### Tests first

- [X] T479 [P] [US5] Write failing tests for `normalize_host`: lower-cases, drops user-info and port, drops exactly one leading `www.`, leaves `www2.` and `awww.` alone, handles an empty or malformed netloc without raising, and `is_same_or_subdomain(host, own)` is true for the host itself and for `x.own` and false for a parent, a sibling and a look-alike such as `notown.org` — `backend/tests/core/test_hosts.py` (NEW) — Depends: none — Satisfies: FR-SRC-1, FR-SRC-2, research R-15 **Done 2026-12-04**
- [X] T480 [P] [US5] Write failing detector tests: `known_domains` built from raw registry domains that keep `www.` (`www.hec.gov.pk`, `www.eacea.ec.europa.eu`) now suppress a link back to those sources; a link to a sub-domain of the page's own host is not a candidate; a link to the parent domain or a sibling sub-domain still is; the denylist behaviour and the per-fetch cap are unchanged — `backend/tests/tools/test_detect_candidate_links_hosts.py` (NEW) — Depends: none — Satisfies: FR-SRC-1, FR-SRC-2 (audit P4-DL-2) **Done 2026-12-04**
- [X] T481 [P] [US5] Write failing repository tests (rollback fixture) for `record_or_bump_candidate_source`: the same `www.` link recorded three times creates one pending row and bumps `signals.seen_count` on the 2nd and 3rd call (today 1, 1, 1 rows); a non-`www.` link behaves as today; an approved or rejected row is never resurrected; the stored `url` keeps its original spelling — `backend/tests/data/test_candidate_source_www.py` (NEW) — Depends: none — Satisfies: FR-SRC-1 (audit P4-SR-4) **Done 2026-12-04**
- [X] T482 [P] [US5] Write failing entry-point tests: as operator, `POST /monitoring/runs` with a fake fetch returning a listing that links to the same `www.` candidate on three consecutive runs gives exactly one pending row in `GET /sources/candidates` with `seen_count` 3; `POST /discovery` called twice behaves the same; a listing that links back to HEC or EACEA proposes nothing; the tick function gives the same result — `backend/tests/api/test_candidate_www_entry_points.py` (NEW) — Depends: none — Satisfies: FR-SRC-1/2, FR-PROC-1, SC-010 **Done 2026-12-04**

### Implementations

- [X] T483 [US5] Implement `normalize_host` and `is_same_or_subdomain` as pure functions with no database import — `backend/app/core/hosts.py` (NEW) — Depends: T479 — Satisfies: FR-SRC-1/2 **Done 2026-12-04**
- [X] T484 [US5] Use the helper in the detector (own host, link host, sub-domain rule) and when the connector builds `known_domains` from registry domains — `backend/app/tools/detect_candidate_links.py` (EXTENDED), `backend/app/sources/connectors/official_fetch.py` (EXTENDED, `_detect_and_record_candidate_sources`) — Depends: T480, T483 — Satisfies: FR-SRC-1/2 **Done 2026-12-04**
- [X] T485 [US5] Use the helper in `record_or_bump_candidate_source` (registry check and candidate comparison); `domain_from_url` keeps returning the netloc for display callers — `backend/app/data/repositories/source_repo.py` (EXTENDED) — Depends: T481, T483 — Satisfies: FR-SRC-1 **Done 2026-12-04**

**Checkpoint**: Phase 1A complete. T482 is green from the routes and the tick.

---

## Phase 1B: one-command deploy (decision R-3)

**Goal**: the production deploy is one command from the owner's machine, performs runbook section 16's procedure unchanged, and stops at the first failed step.
**Independent test**: the script run against stub commands passes all ten steps in order, and failing any one step stops the run with no later step executed and the rollback command printed.

### Tests first

- [X] T486 [P] Write failing tests that run `vm_deploy.sh --dry-run` with stub `git`, `podman`, `podman-compose`, `sudo`, `curl`, `psql`, `python3` first on `PATH`: it prints the ten numbered steps and their commands with every secret masked, and **no stub is executed** (the stub log is empty) — `backend/tests/infra/test_vm_deploy_script.py` (NEW), `backend/tests/infra/stubs/` (NEW) — Depends: none — Satisfies: R-3, SC-015 **Done 2026-12-04**
- [X] T487 [P] Write failing tests, parametrised over steps 1 to 10: the stub for step N fails, the run exits non-zero, prints `FAIL` for step N, prints the rollback command (restore `.env.pre-004`, retag `:pre-004` to `:latest`, recreate containers in the section 10 step 3 order), and the stub log shows no command of any later step; an all-pass run prints `PASS` ten times and the 004 migration-then-recreate steps run back to back — `backend/tests/infra/test_vm_deploy_script.py` (EXTENDED) — Depends: T486 — Satisfies: R-3, SC-015 **Done 2026-12-04**
- [X] T488 [P] Write failing static tests on the script text: starts with `set -euo pipefail`; contains no `down -v` anywhere; no `--build` after the build step; the owner URL never appears on any logged command line (the stub log is searched for the test URL after a full run); no step echoes a variable that holds a secret; `bash -n` passes — `backend/tests/infra/test_vm_deploy_script.py` (EXTENDED) — Depends: T486 — Satisfies: R-3, NFR-SEC, runbook sections 14 and 16 **Done 2026-12-04**
- [X] T489 [P] Write failing static tests on `deploy.ps1`: the owner URL is read by `Read-Host -MaskInput` on a line of its own, only its length is shown, no `Write-Host` or `Write-Output` receives a secret variable, `export` lines and `vm_deploy.sh` are piped over `ssh` stdin, `post_deploy_check.py` runs afterwards with its secrets as environment variables, the variables are cleared at the end; a PowerShell parse check runs when `pwsh` is present and is skipped otherwise — `backend/tests/infra/test_deploy_ps1.py` (NEW) — Depends: none — Satisfies: R-3, SC-015 **Done 2026-12-04**

### Implementations

- [X] T490 Implement `vm_deploy.sh` with a `step N "name"` wrapper and the ten steps of plan.md (pull; back up `.env` and tag the previous image; `alembic current` must equal `b4e7a91c3d52`; build without swapping; migrate as the owner in a throwaway container via `MIGRATION_DATABASE_URL`; `alembic current` equals the 004 head; role script re-run with `-v migration_role=neondb_owner -v skip_password=1`; recreate Caddy then backend with no `--build` and never `down -v`; health wait; start-up log check). Owner URL read once from stdin, passed as environment to the one container and as `PG*` variables to `psql`; `--dry-run` mode; stops at the first failure and prints the rollback command. **Runs as owner for migrations; role script re-run after (step 7).** No LLM call — `scripts/deploy/vm_deploy.sh` (NEW) — Depends: T486, T487, T488 — Satisfies: R-3, SC-015 **Done 2026-12-04**
- [X] T491 Implement `deploy.ps1`: reads the owner URL and the post-deploy secrets with `Read-Host -MaskInput`, sends `export` lines plus `vm_deploy.sh` over `ssh` stdin, runs `post_deploy_check.py`, prints one PASS or FAIL line per step and the manual checks, clears variables and the PSReadLine entry — `scripts/deploy/deploy.ps1` (NEW) — Depends: T489, T490 — Satisfies: R-3, SC-015 **Done 2026-12-04**
- [X] T492 Add a `shellcheck` step (script and `bash -n`) and a PowerShell parse step to CI — `.github/workflows/ci.yml` (EXTENDED) — Depends: T490, T491 — Satisfies: R-3 **Done 2026-12-04**
- [X] T493 Add runbook **section 18 "Deploy 004 with the script"** (section 17 is already taken by feature 003's budget notes): the one-command form, the ten steps mapped to section 16, the one rollback constraint (run `alembic downgrade -1` before restoring the old image, because the old code cannot read `listed`), and what to do when a step fails — `docs/operations-hardening.md` (EXTENDED) — Depends: T490, T491 — Satisfies: R-3, plan Migration statement **Done 2026-12-04**

**Checkpoint**: Batch 1 complete. **[OWNER]** Run the first deploy of this branch with `deploy.ps1` only after Batch 2 is merged (Batch 1 changes no schema, so it can also be deployed alone with the script as a rehearsal).

---

# BATCH 2: `listed`, the reversible migration, lifecycle consistency, every consumer

**Green at the end of Batch 2**: static model and revision tests; the migration data-step tests on the exact production pair counts (after the owner applies the revision, see T499); the consumer tests (Q&A, matching, readiness, coverage, alerts, discovery, scholarship read); the live-drift contract test; the existing suite. After this batch no record is `verified` in production until Batch 3 promotes one.

**Migration rules for every task in this batch**: the revision is **generated, not run**; it runs **as the owner** over the direct URL and the **role script is re-run after it** (runbook sections 14 and 18). It is **one revision** for the whole feature (it also creates the `record_confirmation` and `scholarship_merges` tables and the evidence, fingerprint and counter columns that Batches 3 to 5 use), so later batches add no migration.

## Phase 2A: schema, revision, data step

### Tests first

- [X] T494 [P] [US1] Write failing static tests: `VerificationStatus` has `verified`, `listed`, `unverified`, `conflicting`; `Base.metadata` contains `verification_reclassification`, `record_confirmation` and `scholarship_merges` with the columns, keys and index names in data-model.md; `requirements.evidence_snippet`, `funding_details.evidence_snippet`, `matches.profile_fingerprint` and `monitoring_runs.alerts_dropped` exist with the stated nullability and defaults — `backend/tests/models/test_trustworthy_records_models.py` (NEW) — Depends: none — Satisfies: FR-VERIFY-2, data-model.md **Done 2026-12-04**
- [X] T495 [P] [US1] Write failing static tests that parse the new revision: it exists; `down_revision` is `b4e7a91c3d52` (confirm with the read-only `alembic heads` first); `upgrade()` creates exactly the three tables, adds exactly the four columns and runs the data steps in the stated order; it contains no GRANT and no column DDL on `scholarships` (SQL 4: VARCHAR(11) and VARCHAR(18), no CHECK); `downgrade()` restores from the side table and drops what it created; the header says "owner; re-run the role script after; deploy back to back" — `backend/tests/migrations/test_trustworthy_records_revision.py` (NEW) — Depends: none — Satisfies: FR-VERIFY-5, plan Migration statement **Done 2026-12-04**
- [X] T496 [P] [US1] Write failing DB-backed tests of the data-step functions (`reclassify`, `copy_country_raw`, `restore`) on a fixture of **exactly the 2026-12-04 production shape**: 57 scholarships whose (verification, lifecycle) pairs are (VERIFIED, VERIFIED) 44, (VERIFIED, UPDATED) 12, (UNVERIFIED, NEWLY_DISCOVERED) 1, and whose country values are NULL 23, "Pakistan" 17, "Afghanistan" 2 and one each of "Azerbaijan", "China", "France", "Hungary", "Bangladesh", "usa", "USA", "Pakistan, UK", "Pakistan, Sri Lanka", "China, Pakistan", "Pakistan, Bangladesh", "USA, Pakistan", "OIC Least Developed Countries", "Commonwealth countries", "Central Asia". Expect after `reclassify`: (LISTED, UNVERIFIED) 44, (LISTED, UPDATED) 12, (UNVERIFIED, NEWLY_DISCOVERED) 1; side table 56 rows; the 12 `updated` rows keep `updated`; a second run changes nothing; a `CONFLICTING` row is untouched. Expect after `copy_country_raw`: 34 `country_raw` rows (57 minus 23 NULL) with the verbatim value, `value_status` `unknown` and the reason text; `scholarships.country` unchanged; a second run adds nothing. `restore` returns the three pair counts and removes the migration's `country_raw` rows — `backend/tests/migrations/test_trustworthy_records_data_step.py` (NEW) — Depends: none — Satisfies: FR-VERIFY-5, FR-VERIFY-7, R-4, SC-001 **Done 2026-12-04**

### Implementations

- [X] T497 [US1] Add `LISTED` to `VerificationStatus`; create the ORM models `VerificationReclassification`, `RecordConfirmation`, `ScholarshipMerge`; add the four columns; register the new modules in Alembic's model imports — `backend/app/models/scholarship.py` (EXTENDED), `backend/app/models/record_confirmation.py` (NEW), `backend/app/models/merges.py` (NEW), `backend/app/models/requirement.py`, `funding.py`, `match.py`, `monitoring.py` (EXTENDED), `backend/migrations/env.py` (EXTENDED) — Depends: T494 — Satisfies: FR-VERIFY-2, data-model.md **Done 2026-12-04**
- [X] T498 [US1] Generate (do **not** run) the single revision with `down_revision = b4e7a91c3d52`: create the three tables, add the four columns, and implement the data steps as importable functions `reclassify`, `copy_country_raw`, `restore` called by `upgrade()` and `downgrade()` (order: side-table copy, status update, lifecycle update for the `VERIFIED` lifecycle rows only, `country_raw` copy; the 12 `updated` rows keep their lifecycle). Header comment: additive except the data step; **runs as the owner; re-run the role script after; deploy back to back with the new image; roll the code back only after `alembic downgrade -1`** — `backend/migrations/versions/<rev>_trustworthy_records.py` (NEW) — Depends: T495, T496, T497 — Satisfies: FR-VERIFY-5, FR-VERIFY-7, R-4, plan Migration statement **Done 2026-12-04**
- [X] T499 **[OWNER]** Apply the revision as the owner over the direct URL (`deploy.ps1` step 5, or the runbook section 18 commands), then re-run the role script; confirm `alembic current` is the new head. DB-backed tests of later tasks fail until this is done. Claude does not run it — (no file) — Depends: T498 — Satisfies: plan Migration statement **Done 2026-12-06 21:19 UTC** (deploy.ps1, `56394ec`; see the 004 deployment record)

**Checkpoint**: Phase 2A complete. The schema exists; nothing reads `listed` yet.

## Phase 2B: `listed` as a status and every consumer (User Stories 1 and 2, P1)

**Goal**: re-sighting sets `listed`; lifecycle and status agree; Q&A, matching, alerts, coverage, readiness and discovery results all treat `listed` as not verified.
**Independent test**: with one `listed` and one `verified` fixture record, Q&A never labels the `listed` record's facts Verified, coverage reports two separate numbers, and a re-sighted record becomes `listed` with lifecycle `unverified`.

### Tests first

- [X] T500 [P] [US1] Write failing tests: `mark_confirmed_by_monitoring` sets `listed` only where the status is `unverified` and returns the changed count; it never touches `conflicting`, `listed` or `verified`; after a re-sighting a `newly_discovered` record exits to lifecycle `unverified` (not `verified`); a (`listed`, `updated`) record stays `updated` on a re-sighting; no lifecycle rule yields `verified` unless `verification_status` is `verified` (property test over the lifecycle table) — `backend/tests/data/test_mark_confirmed_listed.py` (NEW), `backend/tests/services/test_lifecycle_listed.py` (NEW) — Depends: none — Satisfies: FR-VERIFY-2, FR-VERIFY-7, ADR-0009 amendment **Done 2026-12-04**
- [X] T501 [P] [US1] Write failing entry-point tests: the tick function and `POST /monitoring/runs` (operator) re-sight a fixture record twice; then `GET /scholarships/{id}` shows `verification_status` `listed` and lifecycle `unverified`, never `verified`, for both entry points — `backend/tests/api/test_listed_entry_points.py` (NEW) — Depends: none — Satisfies: FR-VERIFY-2, FR-VERIFY-7, FR-PROC-1 **Done 2026-12-04**
- [X] T502 [P] [US2] Write failing tests: `GET /coverage` returns `listed_opportunities_count` and `verified_opportunities_count` as separate integers; closed and expired records are excluded from both; the two are never summed; `claims_complete_coverage` stays false — `backend/tests/api/test_coverage_listed.py` (NEW) — Depends: none — Satisfies: FR-VERIFY-6, SC-004 **Done 2026-12-04**
- [X] T503 [P] [US2] Write failing tests: `DiscoveryResultItem` accepts `listed`; cached refs report the scholarship's own status; `POST /discovery` returns `listed` for a re-sighted record and the route responds 200 — `backend/tests/api/test_discovery_listed.py` (NEW) — Depends: none — Satisfies: FR-VERIFY-6 **Done 2026-12-04**
- [X] T504 [P] [US2] Write failing tests starting at `POST /scholarships/{id}/qa` with fake retrieval and a fake provider: a `verified` record keeps today's labels; a `listed`, `unverified` or `conflicting` record is capped at `inferred` even when the answer is fully grounded; nothing grounded still answers `unknown`; the response carries `record_status` — `backend/tests/api/test_qa_record_status.py` (NEW) — Depends: none — Satisfies: FR-VERIFY-6, SC-004 **Done 2026-12-04**
- [X] T505 [P] [US2] Write failing tests starting at `POST /scholarships/{id}/match`, `GET /matches` and `POST /scholarships/match-url`: the verdict carries `record_status`; for a non-verified record every criterion decided from a stored field of that record is in `unverified_criteria`; the verdict and the hard-constraint outcomes are unchanged (golden comparison with the pre-change result) — `backend/tests/api/test_match_record_status.py` (NEW) — Depends: none — Satisfies: FR-VERIFY-6, constitution Principle II **Done 2026-12-04**
- [X] T506 [P] [US2] Write failing tests starting at the application plan route (`POST /applications/{id}/plan`): for a non-verified record every requirement reads `needs_official_verification` even when the stored requirement says `confidence=verified`; for a `verified` record the decision table is unchanged (audit RD-02) — `backend/tests/api/test_readiness_record_status.py` (NEW) — Depends: none — Satisfies: FR-VERIFY-6 **Done 2026-12-04**
- [X] T507 [P] [US2] Write failing tests: `change_summary` carries `verification_status`; starting at `GET /alerts` after a monitoring run that creates a `listed` record for a matching profile — `backend/tests/api/test_alerts_record_status.py` (NEW) — Depends: none — Satisfies: FR-VERIFY-6 **Done 2026-12-04**
- [X] T508 [P] [US2] Write failing tests for `GET /scholarships/{id}`: `verification_status` can be `listed`; the new optional fields default (`deadline_state` `unknown`, `official_page_url` null, `confirmed_at` null, `evidence` `[]`, `countries` `[]`, `country_groups` `[]`, `country_raw` null); a client that ignores them still parses the response — `backend/tests/api/test_scholarship_view_004.py` (NEW) — Depends: none — Satisfies: FR-VERIFY-6, contracts/api-delta.md section 2 **Done 2026-12-04**

### Implementations

- [X] T509 [US1] Change `mark_confirmed_by_monitoring` to set `listed` (same name and call site, `source_monitor/graph.py:328`); add `count_listed_opportunities`; update the docstrings that cite ADR-0009; confirm `lifecycle.py` needs no rule change — `backend/app/data/repositories/scholarship_repo.py` (EXTENDED), `backend/app/workflows/source_monitor/graph.py` (comment only) — Depends: T500, T501, T499 — Satisfies: FR-VERIFY-2, FR-VERIFY-7 **Done 2026-12-04**
- [X] T510 [US2] Retype `DiscoveryResultItem.verification_status` to the scholarship enum; make cached refs read the scholarship's status; add `listed_opportunities_count`, `record_status` (Q&A and verdict), the optional `ScholarshipLifecycleView` fields and `AlertRead` handling; keep every new field optional with a default — `backend/app/schemas/discovery.py`, `scholarship.py`, `qa.py`, `match.py` (EXTENDED), `backend/app/sources/connectors/official_fetch.py` (EXTENDED, cached refs) — Depends: T503, T508, T499 — Satisfies: FR-VERIFY-6 **Done 2026-12-04**
- [X] T511 [US2] Make the Q&A route load the record and pass its status; cap the label at `inferred` for any status other than `verified` — `backend/app/api/qa.py`, `backend/app/agents/research_qa/agent.py` (EXTENDED) — Depends: T504, T510 — Satisfies: FR-VERIFY-6 **Done 2026-12-04**
- [X] T512 [US2] Add `record_status` and the record-derived `unverified_criteria` to the verdict without changing any outcome; the ranking order is untouched — `backend/app/services/matching.py`, `backend/app/agents/matching/agent.py` (EXTENDED) — Depends: T505, T510 — Satisfies: FR-VERIFY-6 **Done 2026-12-04**
- [X] T513 [US2] Force the readiness input confidence to non-verified when the record is not `verified` — `backend/app/services/readiness.py` (EXTENDED, near line 257) — Depends: T506, T510 — Satisfies: FR-VERIFY-6 **Done 2026-12-04**
- [X] T514 [US2] Report `listed_opportunities_count` beside `verified_opportunities_count` — `backend/app/services/coverage.py`, `backend/app/api/coverage.py` (EXTENDED) — Depends: T502, T509, T510 — Satisfies: FR-VERIFY-6 **Done 2026-12-04**
- [X] T515 [US2] Add `verification_status` to the alert `change_summary` — `backend/app/services/alerts.py` (EXTENDED) — Depends: T507, T510 — Satisfies: FR-VERIFY-6 **Done 2026-12-04**
- [X] T516 [US2] Return the `GET /scholarships/{id}` fields with their defaults (filled by later batches) — `backend/app/api/scholarships.py` (EXTENDED) — Depends: T508, T510 — Satisfies: FR-VERIFY-6 **Done 2026-12-04**
- [X] T517 Create the 004 live-drift contract: copy the 003 `openapi.yaml` as it stands to `specs/004-trustworthy-scholarship-records/contracts/openapi.yaml`, add the new enum value, optional fields, `listed_opportunities_count` and `record_status` fields of this batch, and point `CONTRACT_PATH` of the existing drift test at it (the 003 yaml stays as the historical record); later batches extend this file in their own tasks — `specs/004-trustworthy-scholarship-records/contracts/openapi.yaml` (NEW), the drift test (EXTENDED) — Depends: T510, T516, T514 — Satisfies: contracts/api-delta.md **Done 2026-12-04**

**Checkpoint**: Batch 2 complete. **[OWNER]** T499 done before merge. Deploy with `deploy.ps1`; after it, read-only: no `VERIFIED` row remains (post-deploy checks come in Batch 5).

---

# BATCH 3: the official-page confirmation step

**Green at the end of Batch 3**: the fact-grounding, link-finder, state-table, promotion and workflow tests with a fake gate, fake provider, fake fetch and fake Qdrant; the scheduler-hook and CLI tests; the URL-match grounding test; the evidence read tests; the existing suite. No migration (the Batch 2 revision created everything). **Every LLM call in this batch runs in the `backfill` priority class** (003 gate), except the unchanged user-facing `POST /scholarships/match-url` extraction.

## Phase 3A: settings

### Tests first

- [X] T518 [P] [US1] Write failing tests that `Settings()` loads with none of the new variables set and exposes `CONFIRM_BATCH` 10, `CONFIRM_BACKOFF_BASE_MINUTES` 60, `CONFIRM_BACKOFF_CAP_MINUTES` 1440, `EMBED_BATCH_MAX` 100 and the model input character limit used for truncation detection; invalid values are rejected — `backend/tests/core/test_config_confirmation.py` (NEW) — Depends: none — Satisfies: plan Technical Context, research R-09, R-12 **Done 2026-12-05**

### Implementation

- [X] T519 [US1] Add the settings (all optional, safe defaults, validators) — `backend/app/core/config.py` (EXTENDED) — Depends: T518 — Satisfies: plan Technical Context **Done 2026-12-05**

## Phase 3B: grounding, evidence, extractor additions

### Tests first

- [X] T520 [P] [US1] Write failing tests for `ground_facts(page_text, extracted)`: a fact is `known` only if its evidence quote passes `ground_check` at 1.0 and its value occurs inside the quote; the model's own `confidence` and `value_status` are ignored (a fact labelled `verified` with a quote not on the page becomes `unknown`); the snippet is the grounded quote trimmed to 300 characters; dates: ISO date, ISO datetime (first 10 characters), `D Month YYYY`, `Month D, YYYY` accepted, `D/M/YYYY` rejected as ambiguous, a date whose quote does not contain it rejected; a non-date deadline (`rolling`, `not_applicable`) needs its own grounded sentence; a page longer than the model input limit sets `truncated` — `backend/tests/services/test_fact_grounding.py` (NEW) — Depends: none — Satisfies: FR-VERIFY-1, FR-VERIFY-9, research R-06, audit T-07, P4-EL-1, P4-EL-3 **Done 2026-12-05**
- [X] T521 [P] [US1] Write failing tests that `extract_requirements` accepts the new optional keys (`deadline_kind`, `deadline_evidence`, `closing_evidence`, per-requirement and funding `evidence`) and that an old-shaped response (none of them) still parses; the prompt asks for verbatim quotes — `backend/tests/tools/test_extract_requirements_evidence.py` (NEW) — Depends: none — Satisfies: FR-VERIFY-9 **Done 2026-12-05**

### Implementations

- [X] T522 [US1] Implement `ground_facts`, the deadline parser and the truncation check — `backend/app/services/fact_grounding.py` (NEW) — Depends: T520 — Satisfies: FR-VERIFY-1, FR-VERIFY-9 **Done 2026-12-05**
- [X] T523 [US1] Add the optional evidence and deadline-kind keys to the extraction shape and prompt; keep the old output valid — `backend/app/tools/extract_requirements.py` (EXTENDED) — Depends: T521, T522 — Satisfies: FR-VERIFY-9 **Done 2026-12-05**

## Phase 3C: finding a record's own page

### Tests first

- [X] T524 [P] [US1] Write failing tests for the link finder using the committed HEC listing fixture (`backend/tests/fixtures/hec/listing.html`: cards whose anchor text is generic, the card text holds the name) and a small EACEA-shaped fixture: the anchor or its enclosing card (at most three levels) containing the stored name verbatim is accepted; the URL must be on the source's registered host (after `normalize_host`), inside `allowed_path_prefixes` when set, and different from the listing URL; exactly one distinct URL is `found`; none gives `no_detail_link`, several gives `ambiguous_link`, another host gives `off_domain_link`, a path outside the prefixes gives `outside_prefix`; nothing is guessed — `backend/tests/tools/test_find_detail_link.py` (NEW) — Depends: none — Satisfies: FR-VERIFY-3, FR-VERIFY-1, research R-05, audit P4-EL-2, V-02 **Done 2026-12-05**

### Implementation

- [X] T525 [US1] Implement the finder as a pure function over the listing HTML, the source and the record names (no fetch, no LLM) — `backend/app/tools/find_detail_link.py` (NEW) — Depends: T524, T483 — Satisfies: FR-VERIFY-3 **Done 2026-12-05**

## Phase 3D: state table and the single writer of `verified`

### Tests first

- [X] T526 [P] [US1] Write failing repository tests (rollback fixture) for `record_confirmation_repo`: lazy creation of a row for a `listed` record, `next_attempt_at` selection oldest first, state transitions from data-model.md, `attempts` counted only when the provider was reached, back-off via `cadence.backoff_minutes` with the configured base and cap, reason classes only (no free text accepted) — `backend/tests/data/test_record_confirmation_repo.py` (NEW) — Depends: T499 — Satisfies: FR-VERIFY-3, research R-09 **Done 2026-12-05**
- [X] T527 [P] [US1] Write failing tests for `promote_to_verified`: refuses (and changes nothing) unless the page was fetched from an approved source, the deadline is a known date or a grounded non-date state, `eligibility_grounded_count` is at least 1, the page was not truncated and the record is not `conflicting`; on success sets `verified`, sets `official_scholarship_url` to the found page, `last_verified_at`, and moves lifecycle `unverified` or `newly_discovered` to `verified` while leaving `updated` as it is; a guard test (source scan) fails if any module outside this function, the migration and the tests assigns `VerificationStatus.VERIFIED` — `backend/tests/data/test_promote_to_verified.py` (NEW), `backend/tests/core/test_verified_single_writer.py` (NEW) — Depends: T499 — Satisfies: FR-VERIFY-1, FR-VERIFY-2, FR-VERIFY-7, SC-002, SC-003 **Done 2026-12-05**

### Implementations

- [X] T528 [US1] Implement the repository (SQL only) — `backend/app/data/repositories/record_confirmation_repo.py` (NEW) — Depends: T526, T497 — Satisfies: FR-VERIFY-3 **Done 2026-12-05**
- [X] T529 [US1] Implement `promote_to_verified` (re-checks ADR-0013 decision 1 from stored data) and `store_confirmed_facts` (writes grounded requirements and funding only over unknown or listing-derived values, never a known value with an unknown one) — `backend/app/data/repositories/scholarship_repo.py` (EXTENDED) — Depends: T527, T528 — Satisfies: FR-VERIFY-1, FR-VERIFY-9 **Done 2026-12-05**

## Phase 3E: the confirmation workflow

### Tests first

- [X] T530 [P] [US1] Write failing workflow tests with a fake gate that records the priority class, a fake provider, a fake fetch and a fake Qdrant: a `listed` record with one found page is fetched, extracted once, grounded, stored, indexed and promoted when ADR-0013 holds; **the class seen by the gate is `backfill`**; a record whose page is not found stays `listed`, makes no provider call and no write to the record; a gate refusal sets `deferred` with `next_attempt_at` at the gate's retry time, stops the loop untouched and counts no attempt; quota, outage and unparseable-response failures are recorded as 003's `provider_quota`, `provider_error`, `provider_parse` (quota and outage stop the loop, a parse failure continues); a fetch failure sets `fetch_failed` with back-off and never changes source health; a truncated page, a missing deadline or no grounded eligibility gives `not_qualified` with that reason and the record stays `listed` with its grounded facts stored; any exception leaves the record, `last_verified_at` and lifecycle unchanged; `official_scholarship_url` is replaced only on promotion; the listing page of a source is fetched once per pass — `backend/tests/services/test_record_confirmation.py` (NEW) — Depends: T529, T525, T522, T523 — Satisfies: FR-VERIFY-1, 3, 4, 11, SC-002, SC-006, SC-012 **Done 2026-12-05**
- [X] T531 [P] [US1] Write failing tests starting at `_run_scheduled_monitor()`: the confirmation step runs after the classify drain, runs even when the monitor run failed, never raises (a database error is rolled back), and is skipped without error when nothing is due — `backend/tests/scheduling/test_confirmation_step.py` (NEW) — Depends: none — Satisfies: FR-VERIFY-3, FR-PROC-1 **Done 2026-12-05**
- [X] T532 [P] [US1] Write failing tests starting at `record_confirmation.main([...])`: `status` prints counts per state and reason class only (no names, no URLs, no page text); `dry-run` performs HTTP only, makes **no provider request and no write**, and prints per source `found / no_detail_link / ambiguous_link / off_domain_link / outside_prefix` counts; `run --limit N` uses the same code path as the scheduler step and honours the gate — `backend/tests/services/test_record_confirmation_cli.py` (NEW) — Depends: none — Satisfies: FR-VERIFY-3, FR-PROC-1, OQ-9 **Done 2026-12-05**

### Implementations

- [X] T533 [US1] Implement the workflow in `record_confirmation.py`: select due `listed` records, fetch each source's listing page once through `safe_get`, find the page, fetch it paced by the source's `min_request_delay_seconds`, extract once (`extract_requirements`) inside `llm_priority(Priority.BACKFILL)`, ground, store, index the fetched page through the existing ingest function, promote, record state and reason class; refusal and failure rules as tested — `backend/app/services/record_confirmation.py` (NEW) — Depends: T530, T519 — Satisfies: FR-VERIFY-1, 3, 4, 11, FR-INDEX-1 (D-2) **Done 2026-12-05**
- [X] T534 [US1] Call `drain_record_confirmation` after `_drain_classify_queue` in `_run_scheduled_monitor`, with the same never-raises and rollback pattern — `backend/app/scheduling/scheduler.py` (EXTENDED) — Depends: T531, T533 — Satisfies: FR-VERIFY-3 **Done 2026-12-05**
- [X] T535 [US1] Add the CLI (`status`, `dry-run`, `run --limit N`) to the same module; the CLI runs inside the gate under `backfill` and prints reason classes only — `backend/app/services/record_confirmation.py` (EXTENDED) — Depends: T532, T533 — Satisfies: FR-VERIFY-3, OQ-9 **Done 2026-12-05**

## Phase 3F: URL match and the read side

### Tests first

- [X] T536 [P] [US1] Write failing tests starting at `POST /scholarships/match-url` with a fake fetch and provider: each stored requirement's `confidence` is set by the grounding check (`verified` only when its quote is re-found in the fetched page, else `inferred`; `value_status` `unknown` when no quote); the stored record is `unverified`; the response shape is unchanged — `backend/tests/api/test_match_url_grounding.py` (NEW) — Depends: none — Satisfies: FR-VERIFY-8, audit T-07, RD-02, B-79, SC-003 **Done 2026-12-05**
- [X] T537 [P] [US1] Write failing tests: after a promotion, `GET /scholarships/{id}` returns `deadline_state`, `official_page_url`, `confirmed_at` and `evidence` entries whose snippets are at most 300 characters and are verbatim quotes; `scholarship_fields.evidence_snippet` is written for scalar facts and the new evidence columns for requirements and funding; Q&A for the record returns `evidence_snippet` — `backend/tests/api/test_scholarship_evidence.py` (NEW) — Depends: T499 — Satisfies: FR-VERIFY-9, FR-VERIFY-1 **Done 2026-12-05**

### Implementations

- [X] T538 [US1] Run the grounding function in the URL-match persist node and override the model's labels; nothing else about the workflow changes — `backend/app/workflows/url_match/graph.py` (EXTENDED) — Depends: T536, T522, T523 — Satisfies: FR-VERIFY-8 **Done 2026-12-05**
- [X] T539 [US1] Write the evidence snippets and deadline state when facts are stored; return them from the read route — `backend/app/data/repositories/scholarship_repo.py`, `backend/app/api/scholarships.py`, `backend/app/schemas/scholarship.py` (EXTENDED) — Depends: T537, T529, T516 — Satisfies: FR-VERIFY-9 **Done 2026-12-05**
- [X] T540 Extend the live-drift contract with the evidence, deadline-state and confirmation fields — `specs/004-trustworthy-scholarship-records/contracts/openapi.yaml` (EXTENDED) — Depends: T539, T517 — Satisfies: contracts/api-delta.md section 2 **Done 2026-12-05**
- [X] T587 [US1] Make the single-writer guard exact: it resolves every alias of `VerificationStatus` from the file's imports (`from ... import VerificationStatus as X`, module-attribute access, `X = VerificationStatus`), treats `Alias.VERIFIED` like `VerificationStatus.VERIFIED`, and allows a write only inside `promote_to_verified` or as an argument of a `ScholarshipSource(...)` provenance-row constructor; revert the `SourceVerificationStatus` alias in the ingestion graph — `backend/tests/core/test_verified_single_writer.py` (EXTENDED), `backend/app/workflows/ingestion/graph.py` (REVERTED to its pre-Batch-3 text) — Depends: T527 — Satisfies: FR-VERIFY-1, SC-002, ADR-0017 decision 5 **Done 2026-12-05** (manager decision after the first Linux run)

**Checkpoint**: Batch 3 complete. **[OWNER]** After deploy run `python -m app.services.record_confirmation dry-run` first (no provider request) and read the found / not-found counts, then `run --limit 5`, then let the scheduler drain.

---

# BATCH 4: country, funding, closed and expired, duplicates, conflict policy, ingestion back-off, alert gaps

**Green at the end of Batch 4**: the country, normaliser, lifecycle-sweep, dedup, merge, conflict, retry and alert tests; the existing suite. No migration. **LLM calls added in this batch: none** (country, expiry, dedup, merge, conflict, retry and alert logic are deterministic); the extraction prompt changes reuse existing calls under their existing priority classes.

## Phase 4A: country (decision R-4, User Story 3)

### Tests first

- [X] T541 [P] [US3] Write failing tests for the ISO table and `lookup_alias`: its first entries cover every value in the 2026-12-04 read-only check (Pakistan, Afghanistan, Azerbaijan, China, France, Hungary, Bangladesh, USA and usa, UK, Sri Lanka); matching is case-insensitive and ignores surrounding spaces; `usa` and `USA` give one code; `UK` gives `GB`; the table is importable by other features without storage code — `backend/tests/services/test_country_table.py` (NEW) — Depends: none — Satisfies: FR-DATA-1, R-4 **Done 2026-12-06**
- [X] T542 [P] [US3] Write failing tests for `normalize_country_value(raw)`: split on commas; each part mapped to a code; the list returned with `value_status` (`inferred` from a listing, `known` only when the caller says it was grounded by confirmation); the single column value only when exactly one code results, else None; a group name ("Commonwealth countries", "OIC Least Developed Countries", "Central Asia") goes to `country_groups` with `conditional` and is never expanded; an unrecognised part goes to `country_groups` with `unknown`; "Pakistan, UK" gives codes `PK`, `GB` and a NULL column; legacy values are never passed through this function by the migration — `backend/tests/services/test_country_normalise.py` (NEW) — Depends: none — Satisfies: FR-DATA-1, R-4, SC-011 **Done 2026-12-06**
- [X] T543 [P] [US3] Write failing tests with a fake provider that records the prompt text: the listing-extraction prompt and the requirements-extraction prompt both define `country` as the host / study country and tell the model that eligible nationalities go to requirements with category `nationality`; starting at `POST /scholarships/match-url` and at `POST /discovery` (listing extraction) — `backend/tests/api/test_country_prompts.py` (NEW) — Depends: none — Satisfies: R-4, FR-DATA-1 **Done 2026-12-06**
- [X] T544 [P] [US3] Write failing entry-point tests: through `POST /discovery`, `POST /scholarships/match-url` and the monitoring run, a record stored with "USA, Pakistan" has `scholarship_fields.countries` `[US, PK]` (`inferred`), a NULL `scholarships.country`, and no `country_raw` row; a record stored with "France" has `countries` `[FR]` and `country` `FR`; a group name stays raw and `conditional`; after confirmation grounds the countries, `value_status` is `known`; a pre-004 record keeps its `country` value and its `country_raw` row — `backend/tests/api/test_country_storage.py` (NEW) — Depends: T499 — Satisfies: FR-DATA-1, R-4, SC-011 **Done 2026-12-06**

### Implementations

- [X] T545 [US3] Implement the ISO 3166-1 alpha-2 table with aliases and `lookup_alias` — `backend/app/data/reference/countries.py` (NEW) — Depends: T541 — Satisfies: FR-DATA-1, R-4 **Done 2026-12-06**
- [X] T546 [US3] Implement `normalize_country_value` and its result type — `backend/app/services/country.py` (NEW) — Depends: T542, T545 — Satisfies: FR-DATA-1, R-4 **Done 2026-12-06**
- [X] T547 [US3] Add the host-country definition and the nationality instruction to both prompts — `backend/app/tools/extract_listing.py` (EXTENDED, near line 56), `backend/app/tools/extract_requirements.py` (EXTENDED, near line 18) — Depends: T543 — Satisfies: R-4 **Done 2026-12-06**
- [X] T548 [US3] Apply the country rules in the ingestion store step, the URL-match persist node, `classify_backfill` (only fills an unknown country, never overwrites) and the confirmation store — `backend/app/workflows/ingestion/graph.py` (EXTENDED, near line 520), `backend/app/workflows/url_match/graph.py` (EXTENDED, near line 96), `backend/app/services/classify_backfill.py` (EXTENDED), `backend/app/services/record_confirmation.py` (EXTENDED) — Depends: T544, T546, T533 — Satisfies: FR-DATA-1, R-4 **Done 2026-12-06**

## Phase 4B: funding kept (FR-DATA-2)

### Tests first

- [X] T549 [P] [US3] Write failing tests for `normalize_record`: `funding_status` is normalised (the sample record of audit P4-NZ-1 keeps it); only a key that is the sidecar of another present key is skipped; a contradictory explicit sidecar (value empty with status `known`, value set with status `unknown`) is ignored in favour of the value rule; starting at `POST /discovery` and `POST /scholarships/match-url`, the stored row keeps the funding the page stated and no spurious `funding changed` event arises on the next monitoring run — `backend/tests/services/test_normalize_funding.py` (NEW), `backend/tests/api/test_funding_kept.py` (NEW) — Depends: T499 — Satisfies: FR-DATA-2, audit P4-NZ-1, P4-NZ-2 **Done 2026-12-06**

### Implementation

- [X] T550 [US3] Fix the sidecar skip and the contradictory-sidecar rule; use the normalised value before the classifier fallback in the store step — `backend/app/services/normalize.py` (EXTENDED, lines 36-38, 52, 62), `backend/app/workflows/ingestion/graph.py` (EXTENDED, near lines 517-519) — Depends: T549 — Satisfies: FR-DATA-2 **Done 2026-12-06**

## Phase 4C: closed and expired (FR-DATA-3)

### Tests first

- [X] T551 [P] [US3] Write failing tests starting at the tick function and `POST /monitoring/runs`: a record with a past deadline becomes `expired` (and its lifecycle write goes through `_write_lifecycle`); a record without a deadline is untouched (the sweep is a no-op on today's data); a failed fetch or a provider failure never expires or closes; a terminal state is not overwritten; a deadline moved into the future lifts `expired` as today — `backend/tests/api/test_expiry_entry_points.py` (NEW) — Depends: none — Satisfies: FR-DATA-3, audit SM-02, LF-02, V-10, SC-011 **Done 2026-12-06**
- [X] T552 [P] [US3] Write failing tests: a grounded `closing_evidence` sentence from the confirmation extraction sets `closing_status=closed` and the existing lifecycle rule closes the record; an ungrounded one does not; the D2 absence gate is unchanged and **no seed or code sets `listing_complete` for any source** (a test reads `seed_sources.yaml` and the monitor) — `backend/tests/services/test_closed_signals.py` (NEW) — Depends: none — Satisfies: FR-DATA-3, OQ-5, audit SM-01 **Done 2026-12-06**

### Implementations

- [X] T553 [US3] Add the deterministic `expire_by_deadline` sweep to the monitor tick, using `compute_lifecycle_status` and `_write_lifecycle`; it never runs from a failure path — `backend/app/workflows/source_monitor/graph.py` (EXTENDED), `backend/app/services/lifecycle.py` (EXTENDED if a pure helper is needed) — Depends: T551 — Satisfies: FR-DATA-3 **Done 2026-12-06**
- [X] T554 [US3] Store a grounded closing signal from the confirmation step as `closing_status=closed`; leave the D2 gate and the seeds as they are — `backend/app/services/record_confirmation.py` (EXTENDED), `backend/app/data/repositories/scholarship_repo.py` (EXTENDED) — Depends: T552, T533 — Satisfies: FR-DATA-3 **Done 2026-12-06**

## Phase 4D: one scholarship, one record (FR-DATA-4)

### Tests first

- [X] T555 [P] [US3] Write failing tests: one shared name-key function (casefold, diacritics, punctuation, whitespace) is used by `find_by_name`, the monitor's `_normalized_name` and dedup; when university and intake are absent the key is `(name, provider)` if both are present, else the name within the same source; a vector near-duplicate result `flag_for_review` writes a `_possible_duplicate_of` marker row on the stored record and never merges; ingestion returns `created` and the monitor emits a `new` event only when it is true (audit SM-08); starting at `POST /discovery` called twice with the same scholarship from two query steps, one record results — `backend/tests/services/test_dedup_keys.py` (NEW), `backend/tests/api/test_one_record_entry_points.py` (NEW) — Depends: T499 — Satisfies: FR-DATA-4, audit S-04, SM-08, OQ-7 **Done 2026-12-06**
- [X] T556 [P] [US3] Write failing tests for `merge_duplicates` (fixtures with every dependent table, because production has none): groups = equal normalised key; survivor = most known values, then oldest `retrieved_at`, then smallest id; `requirements` and `scholarship_fields` move unless the survivor already has a known value for the key; `funding_details` (unique per scholarship) keeps the survivor's if known else adopts the loser's; `scholarship_sources`, `matches`, `alerts`, `applications` are re-pointed; the loser's `classify_pending` and `record_confirmation` rows are deleted; `scholarship_merges` gets a row; Qdrant points are re-pointed by `set_payload` through a fake client and `qdrant_repointed` is set, a failure leaves it false and the next run repairs it; **dry-run is the default** and changes nothing; zero groups is a reported no-op; a second `--apply` changes nothing; no known value is replaced by an unknown one; starting at `merge_duplicates.main([...])` — `backend/tests/services/test_merge_duplicates.py` (NEW) — Depends: T499 — Satisfies: FR-DATA-4, FR-PROC-1, research R-08 **Done 2026-12-06**

### Implementations

- [X] T557 [US3] Implement the shared key function and the tightened dedup, write the `_possible_duplicate_of` marker, return `created` from ingestion and use it in the monitor — `backend/app/services/dedup.py`, `backend/app/data/repositories/scholarship_repo.py`, `backend/app/workflows/ingestion/graph.py`, `backend/app/workflows/source_monitor/graph.py` (EXTENDED) — Depends: T555 — Satisfies: FR-DATA-4 **Done 2026-12-06**
- [X] T558 [US3] Implement the `merge_duplicates` operator CLI (dry-run default, `--apply`); counts only in its output, no names — `backend/app/services/merge_duplicates.py` (NEW) — Depends: T556, T557 — Satisfies: FR-DATA-4 **Done 2026-12-06**

## Phase 4E: the conflict policy runs (FR-VERIFY-10, User Story 6)

### Tests first

- [X] T559 [P] [US6] Write failing tests starting at `POST /discovery` and `POST /monitoring/runs` with two disagreeing fixture sources: the ingestion merge branch builds the field snapshot itself and the unchanged policy function decides (official, then recent, then reliable, else `conflicting`); on the confirmation path the grounded official value beats a listing value and a disagreement between equal-rank sources becomes `conflicting`; on the monitoring path a field whose stored value came from an official-page confirmation is not overwritten by a listing value; no LLM call decides any conflict; `conflict_resolution.py` is unchanged — `backend/tests/api/test_conflict_policy_live.py` (NEW) — Depends: T529 — Satisfies: FR-VERIFY-10, audit S-09, SC-002 **Done 2026-12-06**

### Implementation

- [X] T560 [US6] Pass the snapshot in the ingestion merge branch, feed confirmed values to the policy as `official`, and protect confirmed fields on the monitoring update path — `backend/app/workflows/ingestion/graph.py` (EXTENDED, near lines 237 and 461-505), `backend/app/workflows/source_monitor/graph.py` (EXTENDED), `backend/app/services/record_confirmation.py` (EXTENDED) — Depends: T559, T533, T557 — Satisfies: FR-VERIFY-10 **Done 2026-12-06**

## Phase 4F: ingestion back-off (FR-DATA-5)

### Tests first

- [X] T561 [P] [US6] Write failing tests: `run_ingestion(retry_sleep=...)` passes the injected sleep to `run_with_retry`; the user-facing `POST /discovery` path never sleeps (default `None`, today's behaviour); the scheduled callers (monitor, confirmation) pass `time.sleep`, observed through an injected sleep with the policy delays (2 s, 4 s, capped at 8 s); starting at the tick function and the route with a persistently failing fixture page — `backend/tests/workflows/test_ingestion_retry_sleep.py` (NEW), `backend/tests/api/test_ingestion_backoff_entry_points.py` (NEW) — Depends: none — Satisfies: FR-DATA-5, audit W-07, W-11, B-19 **Done 2026-12-06**

### Implementation

- [X] T562 [US6] Add the `retry_sleep` parameter (default `None`) and pass `time.sleep` from the scheduled callers; the per-record back-off reuses `cadence.backoff_minutes` (already in the confirmation repository) — `backend/app/workflows/ingestion/graph.py` (EXTENDED, line 127), `backend/app/workflows/source_monitor/graph.py`, `backend/app/services/record_confirmation.py` (EXTENDED) — Depends: T561 — Satisfies: FR-DATA-5 **Done 2026-12-06**

## Phase 4G: alert gaps (FR-DATA-6, User Story 6)

### Tests first

- [X] T563 [P] [US6] Write failing tests starting at `GET /alerts` after the triggering events: **AL-06** a profile edit between two matches is a new baseline and sends no `eligibility_changed` alert (a NULL fingerprint on a pre-004 prior counts as different once); **AL-07** a new record whose only unknown hard criterion is the deadline (no failed criterion) alerts, with `verification_status` and `deadline_unknown`; **AL-11** an owner x event pair that sends no alert writes no `matches` row and makes no soft-preference provider call unless a hard result is favourable; **AL-13** when the cap is hit the run records `monitoring_runs.alerts_dropped` with the number of pairs not processed and logs once with that count (no retry queue) — `backend/tests/api/test_alert_gaps.py` (NEW) — Depends: T499 — Satisfies: FR-DATA-6, audit AL-06, AL-07, AL-11, AL-13, OQ-3, OQ-4 **Done 2026-12-06**
- [X] T564 [P] [US6] Write failing tests: the listing diff parses an ISO datetime-shaped deadline as its date (audit P4-LD-2); a monitored field change is reported (and alerted) only when the new value is re-found in the page by the deterministic check, an ungrounded one is ignored for events, logged and never overwrites a stored value (audit P4-LD-3); `MONITORED_FIELDS` unchanged — `backend/tests/services/test_listing_diff_grounding.py` (NEW) — Depends: none — Satisfies: FR-DATA-6, audit P4-LD-2, P4-LD-3 **Done 2026-12-06**

### Implementations

- [X] T565 [US6] Add `matches.profile_fingerprint` computation in `match_scholarship`, compare it in `decide_alert`, add the AL-07 rule, the non-persisting evaluation for AL-11 and the dropped-pair counter for AL-13 — `backend/app/services/alerts.py`, `backend/app/services/matching.py`, `backend/app/workflows/source_monitor/graph.py` (EXTENDED), `backend/app/schemas/monitoring.py` (EXTENDED) — Depends: T563 — Satisfies: FR-DATA-6 **Done 2026-12-06**
- [X] T566 [US6] Accept datetime-shaped deadlines and ground monitored field changes against the page text — `backend/app/services/listing_diff.py` (EXTENDED, lines 35-43 and 67-74), `backend/app/workflows/source_monitor/graph.py` (EXTENDED) — Depends: T564, T522 — Satisfies: FR-DATA-6 **Done 2026-12-06**
- [X] T567 Extend the live-drift contract with the country fields, `alerts_dropped` and the alert-summary keys — `specs/004-trustworthy-scholarship-records/contracts/openapi.yaml` (EXTENDED) — Depends: T548, T565, T540 — Satisfies: contracts/api-delta.md sections 2, 5, 8 **Done 2026-12-06**

**Checkpoint**: Batch 4 complete. No owner step except deploy with the script.

---

# BATCH 5: index, post-deploy checks, evals, audit, close-out

**Green at the end of Batch 5**: the generation-replace, payload, section-type, embedding-accounting, indexing-on-confirmation and `reindex_chunks` tests; the post-deploy-check tests; the new scored eval; the entry-point audit; the full suite and the CI score gate. No migration. **LLM calls in this batch: the embedding calls of the confirmation step's indexing run in the `backfill` class; `reindex_chunks` makes none.**

## Phase 5A: the index (User Story 4)

### Tests first

- [X] T568 [P] [US4] Write failing tests with a fake Qdrant client: each ingest writes a fresh `generation` token and `ingested_at` into every payload; order is embed, upsert all new points, then delete `scholarship_id AND source_url AND generation != new`; a failure at embed or upsert deletes nothing and the page keeps its old chunks; a failure at the delete is logged and leaves old and new chunks side by side; a page that shrinks leaves no stale high-index chunk; after N ingests of one page the points for it equal one ingest's worth (BR-04: 2 ingests, not 4 ids); `ensure_collection` adds keyword indexes for `source_url` and `generation` with the existing self-heal; starting at `POST /scholarships/match-url` called twice and `POST /discovery` called twice — `backend/tests/data/test_qdrant_replace.py` (NEW), `backend/tests/api/test_reingest_replaces_chunks.py` (NEW) — Depends: none — Satisfies: FR-INDEX-2, audit R-05, SC-007 **Done 2026-12-07**
- [X] T569 [P] [US4] Write failing tests: every chunk payload carries `section_type`, `degree_level` and `country` (`scholarships.country`, the single code or null) besides `scholarship_id`, `source_url`, `text`, `retrieved_at`; `section_type` comes from the deterministic keyword table of research R-11 (first match wins, default `other`), tested on fixture chunks; starting at `POST /scholarships/match-url` and `POST /discovery`, then a read of a stored payload — `backend/tests/rag/test_chunk_payload_metadata.py` (NEW), `backend/tests/api/test_chunk_payload_entry_points.py` (NEW) — Depends: none — Satisfies: FR-INDEX-3, audit R-01, SC-008 **Done 2026-12-07**
- [X] T570 [P] [US4] Write failing tests that the confirmation step splits a long page's chunk list into batches of at most `EMBED_BATCH_MAX` texts and counts each call under the `backfill` class and request type `embed` (fake gate); a short page is one request — `backend/tests/services/test_confirmation_embedding_accounting.py` (NEW) — Depends: T533 — Satisfies: FR-INDEX-1, SC-006, research R-12 **Done 2026-12-07**
- [X] T571 [P] [US4] Write failing tests starting at the scheduler step `drain_record_confirmation` with a fake gate, provider, fetch and Qdrant and then `POST /scholarships/{id}/qa`: a record whose own page was found and fetched is indexed from **that page** (not the listing, not the homepage) and Q&A can answer from its chunks; a record whose page is never found has no points and Q&A answers Unknown; the same through `record_confirmation run` — `backend/tests/api/test_discovered_records_indexed.py` (NEW) — Depends: T533, T511 — Satisfies: FR-INDEX-1, deviation D-2, SC-009 **Done 2026-12-07**
- [X] T572 [P] [US4] Write failing tests starting at `reindex_chunks.main([...])` with a fake Qdrant holding pre-004 points (random ids, no `generation`, duplicates of one page): **dry-run is the default** and prints point counts and stale-generation counts only; `--apply` keeps the newest `retrieved_at` points per `(scholarship_id, source_url)`, deletes older ones, then `set_payload` adds `degree_level`, `country`, `section_type` and a fresh `generation`; it makes **0 embedding and 0 generation requests** (fake gate asserts); a second run changes nothing — `backend/tests/services/test_reindex_chunks.py` (NEW) — Depends: none — Satisfies: FR-INDEX-4, research R-14, SC-007, SC-008 **Done 2026-12-07**

### Implementations

- [X] T573 [US4] Implement generation-token replace in the upsert and the ingest function, add the `source_url` and `generation` payload indexes to `ensure_collection`, and make `_index_node` log the exception type instead of swallowing it silently — `backend/app/data/vectors/qdrant_client.py`, `backend/app/rag/embed.py`, `backend/app/workflows/ingestion/graph.py` (EXTENDED) — Depends: T568 — Satisfies: FR-INDEX-2 **Done 2026-12-07**
- [X] T574 [US4] Add the payload fields and the keyword table; pass `degree_level` and `country` from the stored record in every caller — `backend/app/rag/chunk.py`, `backend/app/rag/embed.py`, `backend/app/workflows/url_match/graph.py`, `backend/app/services/record_confirmation.py` (EXTENDED) — Depends: T569, T573 — Satisfies: FR-INDEX-3 **Done 2026-12-07**
- [X] T575 [US4] Batch the embedding calls of the confirmation step by `EMBED_BATCH_MAX` and keep the `backfill` class around them — `backend/app/services/record_confirmation.py` (EXTENDED) — Depends: T570, T574 — Satisfies: FR-INDEX-1, SC-006 **Done 2026-12-07**
- [X] T576 [US4] Wire indexing of the fetched official page into the confirmation step after a successful extraction (a record with no found page is skipped) — `backend/app/services/record_confirmation.py` (EXTENDED) — Depends: T571, T575, T533 — Satisfies: FR-INDEX-1, D-2 **Done 2026-12-07**
- [X] T577 [US4] Implement the `reindex_chunks` operator CLI (dry-run default, payload and delete operations only) — `backend/app/services/reindex_chunks.py` (NEW) — Depends: T572, T574 — Satisfies: FR-INDEX-4 **Done 2026-12-07**
- [X] T578 [P] [US4] Confirm FR-INDEX-5 by test: the embedding model default and the 768 dimension still come from `core/config.py:71` and `core/llm.py:22` and no provider or size change was introduced — `backend/tests/core/test_embedding_settings_unchanged.py` (NEW) — Depends: none — Satisfies: FR-INDEX-5, R-1 **Done 2026-12-07**

## Phase 5B: post-deploy checks, eval, contract, regression

### Tests first

- [X] T579 [P] Write failing tests for `post_deploy_check.py` checks **14 to 19** with fake HTTP and SQL clients, behind a `with_004` flag after 003's thirteen: 14 the Alembic head is the 004 revision; 15 the three new tables are usable by `scholarship_app` inside a rolled-back transaction and `CREATE TABLE` is still refused; 16 read-only owner query: no `VERIFIED` row exists that lacks a `promoted` row in `record_confirmation`; 17 `GET /coverage` returns `listed_opportunities_count` and `verified_opportunities_count` as separate integers; 18 as the operator, one existing `listed` record reads `listed` and Q&A never labels it `verified` (MANUAL when none exists); 19 MANUAL start-up line; no new environment variable; nothing secret is printed — `backend/tests/scripts/test_post_deploy_check_004.py` (NEW) — Depends: none — Satisfies: FR-PROC-1, SC-015, plan post_deploy_check section **Done 2026-12-07**
- [X] T580 [P] Write a failing scored eval case `record_trust` (threshold 1.0): fixtures for a record that qualifies for `verified`, one without a deadline, one with an unknown deadline, one with a non-date deadline state, one without grounded eligibility, a listing-only sighting and a model that labels its own output `verified`; the expected status is `verified` only for the first and the fourth — `backend/evals/cases/record_trust.py` (NEW) — Depends: T529, T522 — Satisfies: FR-VERIFY-1, SC-002, constitution Principle V **Done 2026-12-07**

### Implementations

- [X] T581 Add checks 14 to 19 and the `with_004` flag; keep 003's checks and numbering — `backend/scripts/post_deploy_check.py` (EXTENDED) — Depends: T579 — Satisfies: SC-015 **Done 2026-12-07**
- [X] T582 Register the eval case in the CI score gate — `backend/evals/cases/record_trust.py`, `.github/workflows/ci.yml` (EXTENDED) — Depends: T580 — Satisfies: SC-002 **Done 2026-12-07**
- [X] T583 Finalise the live-drift contract so it matches `contracts/api-delta.md` for every route; the drift test passes — `specs/004-trustworthy-scholarship-records/contracts/openapi.yaml` (EXTENDED) — Depends: T573, T567, T576 — Satisfies: contracts/api-delta.md **Done 2026-12-07**
- [X] T584 Run the full suite as `scholarship_app` against a migrated database (as CI does), `pip-audit`, `ruff`, the eval gate and `shellcheck`; record the result and fix only what 004 broke; do not report a partial run as the whole one — (CI and local run) — Depends: T581, T582, T583, T567, T577 — Satisfies: SC-013, Principle V **Done 2026-12-07**

## Phase 5C: close-out


- [X] T585 Add a placeholder "004 deployment record" subsection to runbook section 13 (deployed commit, previous image id, `.env` backup, Alembic revisions, role-script flags, post-deploy results 1 to 19, the confirmation `dry-run` counts); **[OWNER]** fills it after the deploy — `docs/operations-hardening.md` (EXTENDED) — Depends: T493 — Satisfies: R-3, SC-015 **Done 2026-12-07**
- [X] T586 **Entry-point audit (FR-PROC-1, SC-013).** Open every row of the spec's entry-point map, check that a test task above starts at that row's entry point (route, tick function, CLI `main`, migration, script), and fix any row whose test starts at an internal helper by adding a task before the audit closes; record the result in the table at the end of this file — `specs/004-trustworthy-scholarship-records/tasks.md` (EXTENDED) — Depends: T584, T585, T578 — Satisfies: FR-PROC-1, SC-013 **Done 2026-12-07**
- [X] T588 Audit fix: the spec map row for the post-deploy script names the script itself; extend the main-level test so the script's own `main` is shown to print checks 14 to 19 after 003's thirteen (numbers 1 to 19, 14 PASS, 18 and 19 MANUAL with no listed record) — `backend/tests/infra/test_post_deploy_check.py` (EXTENDED) — Depends: T581 — Satisfies: FR-PROC-1, SC-015 **Done 2026-12-07**
- [X] T589 Audit fix: the map row for the conflict policy names `POST /monitoring/runs` and the tick; the monitoring-path rule was only tested at the monitoring run function. Write tests that start at `_run_scheduled_monitor()` and at `POST /monitoring/runs`: a confirmed deadline is not overwritten by a listing value, an unconfirmed one still is — `backend/tests/api/test_conflict_policy_tick.py` (NEW) — Depends: T560 — Satisfies: FR-VERIFY-10, FR-PROC-1 **Done 2026-12-07**
- [X] T590 Deploy fix found by the owner's Windows dry run (2026-12-07): Windows PowerShell appends "\r\n" when it pipes `vm_deploy.sh` to `ssh`, so `bash -s` ran a stray "\r" (exit 127, and in a real deploy after the ten steps had passed, skipping the post-deploy check). The script now ends with `main "$@" </dev/null; exit $?`; regression tests feed the exact Windows stdin; runbook section 18 lists the Windows ssh prerequisites — `scripts/deploy/vm_deploy.sh`, `backend/tests/infra/test_vm_deploy_script.py`, `docs/operations-hardening.md` — Satisfies: R-3, SC-015 **Done 2026-12-07**
- [X] T591 Production finding (2026-12-07): `reindex_chunks` now reports and, on `--apply`, deletes orphan points (their scholarship row does not exist), never writes a None payload value, and does not count a field the record itself leaves null as missing metadata; FakeQdrant drops None values like real Qdrant — `backend/app/services/reindex_chunks.py`, `backend/tests/qdrant_fake.py`, `backend/tests/services/test_reindex_chunks.py` — Satisfies: FR-INDEX-4, SC-007 **Done 2026-12-07**
- [X] T592 Production finding (2026-12-07): `deploy.ps1` refuses an empty answer at any secret prompt before ssh is called — `scripts/deploy/deploy.ps1`, `backend/tests/infra/test_deploy_ps1.py` — Satisfies: R-3, SC-015 **Done 2026-12-07**

**Checkpoint**: Batch 5 complete. **[OWNER]** Deploy with `deploy.ps1`, run checks 1 to 19, run the maintenance commands (`merge_duplicates` dry-run, then `reindex_chunks` dry-run, each reviewed before `--apply`) and the confirmation `dry-run`, record the deployment in section 13. Feature 004 closes when the manager has made the Blueprint and PRD notes listed in the spec's "Notes for manager".

---


## Requirement coverage

| Requirement | Tasks that prove it |
|---|---|
| FR-VERIFY-1 | T520, T527, T530, T580 |
| FR-VERIFY-2 | T500, T501, T527 |
| FR-VERIFY-3 | T524, T530, T531, T532 |
| FR-VERIFY-4 | T530, T570 |
| FR-VERIFY-5 | T495, T496 |
| FR-VERIFY-6 | T502, T503, T504, T505, T506, T507, T508 |
| FR-VERIFY-7 | T500, T501, T496 |
| FR-VERIFY-8 | T536 |
| FR-VERIFY-9 | T520, T521, T537 |
| FR-VERIFY-10 | T559 |
| FR-VERIFY-11 | T530 |
| FR-DATA-1 (R-4) | T541, T542, T543, T544, T496 |
| FR-DATA-2 | T549 |
| FR-DATA-3 | T551, T552 |
| FR-DATA-4 | T555, T556 |
| FR-DATA-5 | T561 |
| FR-DATA-6 | T563, T564, T555 |
| FR-INDEX-1 (D-2) | T571, T570 |
| FR-INDEX-2 | T568 |
| FR-INDEX-3 | T569 |
| FR-INDEX-4 | T572 |
| FR-INDEX-5 | T578 |
| FR-SRC-1, FR-SRC-2 | T479, T480, T481, T482 |
| R-3 / SC-015 | T486, T487, T488, T489, T579 |

---

## Entry-point audit (T586)

For each row of the spec's entry-point map (FR-PROC-1) the named test task starts at the entry point listed. `T586` re-opens each test when it is written and checks its first call; a row whose test starts at an internal helper is fixed before the audit closes. Result column is filled by `T586`.

| Capability (spec map row) | Entry point | Test task(s) | Result |
|---|---|---|---|
| Reclassify existing `verified` rows to `listed` (FR-VERIFY-5) | the Alembic migration | T496 | ok: starts at the migration (`alembic upgrade` / `downgrade`) |
| `listed` assigned on re-sighting, never `verified` (FR-VERIFY-2) | tick; `POST /monitoring/runs` | T501, T500 | ok: T501 starts at the tick and the route; T500 is the unit level |
| Official-page confirmation and promotion (FR-VERIFY-1, 3, 4, 11) | scheduler step; CLI | T530, T531, T532 | ok: T531 starts at `_run_scheduled_monitor()`, T532 at `main([...])`, T530 at the step function |
| URL extraction no longer labels itself verified (FR-VERIFY-8) | `POST /scholarships/match-url` | T536 | ok: starts at `POST /scholarships/match-url` |
| `listed` not verified in Q&A and matching (FR-VERIFY-6) | `/qa`, `/match`, `GET /matches` | T504, T505 | ok: start at the routes |
| `listed` shown in alerts and rankings (FR-VERIFY-6) | `GET /alerts`; `POST /discovery` | T507, T503 | ok: start at `GET /alerts` and `POST /discovery` |
| `verified` and `listed` reported separately | `GET /coverage` | T502 | ok: starts at `GET /coverage` |
| Lifecycle and status agree (FR-VERIFY-7) | tick; route; scholarship read route | T501, T508 | ok: T501 tick and route; T508 the read route |
| Evidence snippet stored and returned (FR-VERIFY-9) | scholarship read route; `/qa` | T537 | ok: starts at the read route and `/qa` |
| Conflict policy runs in the live path (FR-VERIFY-10) | `POST /discovery`; `POST /monitoring/runs` | T559 | fixed: ingestion rule: `POST /discovery`; confirmation: the step; monitoring rule: T589 added (tick and `POST /monitoring/runs`) |
| Country stored by the R-4 rules (FR-DATA-1) | `POST /discovery`; `match-url`; monitoring run | T544 | ok: starts at `POST /discovery`, `match-url`, the monitoring run, the classify drain, the confirmation step and the read route |
| Legacy country values copied to `country_raw` (R-4) | the Alembic migration | T496 | ok: starts at the migration |
| Both extraction prompts define `country` (R-4) | `match-url`; `POST /discovery` | T543 | ok: start at `match-url` and `POST /discovery` |
| Funding kept (FR-DATA-2) | `POST /discovery`; `match-url` | T549 | ok: starts at `POST /discovery` and `match-url`; the monitoring clause at the monitoring run |
| Closed and expired set (FR-DATA-3) | tick; `POST /monitoring/runs` | T551 | ok: start at `POST /monitoring/runs` and the tick; the closing signal at the confirmation step |
| One scholarship, one record; duplicate cleanup (FR-DATA-4) | `POST /discovery`; the merge CLI (the earlier "duplicate-cleanup migration" wording of the spec row is replaced by the CLI; no migration merges rows) | T555, T556 | ok: T555 starts at `POST /discovery`; T556 at `merge_duplicates.main([...])` |
| Ingestion back-off (FR-DATA-5) | tick; `POST /discovery` | T561 | ok: starts at the tick and `POST /discovery` |
| Alert gaps (FR-DATA-6) | `GET /alerts` | T563 | ok: starts at the monitoring run and reads `GET /alerts` and the run route |
| Discovered records indexed when their own page is found (FR-INDEX-1, D-2) | scheduler step; CLI `run` | T571 | ok: T571 starts at the step function and `record_confirmation.main(["run"])`, then `POST /scholarships/{id}/qa` |
| Re-ingest replaces chunks (FR-INDEX-2) | `match-url` twice; `POST /discovery` twice | T568 | ok: T568 starts at `POST /scholarships/match-url` twice and `POST /discovery` twice |
| Chunk payload metadata (FR-INDEX-3) | `POST /discovery`; `match-url` | T569 | ok: T569 starts at `match-url`; `POST /discovery` writes no chunks (D-2), so the confirmation step covers the rest (T571) |
| Existing chunks brought to the new shape (FR-INDEX-4) | operator CLI | T572 | ok: T572 starts at `reindex_chunks.main([...])` |
| `www.` candidate de-duplication (FR-SRC-1, 2) | `POST /discovery`; monitoring run; `GET /sources/candidates` | T482 | ok: starts at `POST /discovery`, the monitoring run and `GET /sources/candidates` |
| Deploy of 004 and its post-deploy checks (R-3) | `vm_deploy.sh` / `deploy.ps1`; `post_deploy_check.py` | T486, T487, T579 | fixed: T486/T487 start at the deploy script; T579 at the check functions, T588 at the script `main` |

Note on the audited map: two rows of the spec's map carry a revised entry point after the 2026-12-04 decisions (the indexing row, deviation D-2, and the duplicate-cleanup row, which is now a CLI because production has 0 duplicate groups and no migration merges rows); both revisions are already recorded in the spec.


**Audit result (2026-12-07): 24 rows checked, 2 rows fixed by an added task (T588, T589), 0 rows without a test.** The wording of two rows was amended: chunk metadata (`POST /discovery` writes no chunks, deviation D-2) and the post-deploy row (the script `main`).

**Full-suite result (manager's independent run, 2026-12-07, commit `39c3e74`):** Postgres 16 (UTC), `create_app_role.sql`, `alembic upgrade head` (`d7f3a1b8c906`), the role script again, then the suite as `scholarship_app`: `2602 passed, 4 skipped, 5 deselected` (skips: `pwsh` x2 and `shellcheck` not installed on that machine, and the 003 T319 `llm_snapshot` item). The same commit passed GitHub Actions run 47698285266 (`REQUIRE_INFRA_TOOLS=1`, which installs `shellcheck` and `pwsh`, so those tests ran there). `pip-audit --strict` with the two documented ignores: no known vulnerabilities. Eval gate: all five cases pass, `record_trust` 1.000 (threshold 1.0). The 12 new Batch 5 test files ran three times: 71 passed each time. `ruff check` (not a CI gate; `ci.yml` has no ruff step): 682 findings at `39c3e74` against 538 on `main` (`8533f08`). The findings new in 004 were reviewed: one real defect, literal backspace bytes in the leak-check regex of `tests/services/test_record_confirmation_cli.py` that made its slug assertion vacuous, fixed in the close-out commit (`\b` word boundaries; the file passes, 11 tests); B023 in `merge_duplicates.py` is a false positive (the closure is called inside the same loop iteration); the rest are style (import order, `timezone.utc` spelling, pytest fixtures re-imported as parameters).

## Success criteria links

| Criterion | Tasks that prove it |
|---|---|
| SC-001 | T496, T495 |
| SC-002 | T520, T527, T559, T580 |
| SC-003 | T536, T500 |
| SC-004 | T504, T502 |
| SC-006 | T530, T570, T572 |
| SC-007 | T568, T572 |
| SC-008 | T569, T572 |
| SC-009 | T571 |
| SC-010 | T482 |
| SC-011 | T544, T551, T549, T555 |
| SC-012 | T530 |
| SC-013 | T586 |
| SC-015 | T487, T579 |

