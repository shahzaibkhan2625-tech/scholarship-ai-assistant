# Operations & Hardening Runbook

For whoever operates the Oracle VM (T237, feature 002, NFR-HARDEN-1..8, SC-007..010).
Design reasoning lives in [ADR-0011](../adr/0011-us8-production-hardening.md); VM-specific
gotchas (wrong branch, root vs user podman, container reuse) live in
[vm-deployment-notes.md](vm-deployment-notes.md). Read both before touching the VM.

> **Not demonstrated by the build.** Everything marked **[OWNER]** is an action only the VM
> owner can perform or verify (firewall, Neon console, public-internet checks). The build
> ships the config and the instructions, not the proof.

## 1. Topology

```
Internet ──80/443──▶ Caddy (host network) ──127.0.0.1:8000──▶ uvicorn/FastAPI (host network)
                       tls internal                              in-process APScheduler
                       /metrics → 404                            Neon pooled Postgres (outbound)
                                                                 STORAGE_ROOT=/data/storage (named volume)
```

- One backend container, one uvicorn worker, one in-process scheduler (monitoring every
  `MONITORING_INTERVAL_MINUTES`, retention daily at 03:00 UTC).
- Both containers use `network_mode: host` (podman does not reliably forward ports on this
  VM). Therefore the **backend must bind loopback** (`--host 127.0.0.1`), otherwise plain HTTP
  on :8000 stays public next to Caddy. The compose `command:` enforces it and
  `backend/tests/infra/test_deploy_config.py` asserts it.
- Config files: `Caddyfile`, `docker-compose.podman.yml`, `.env` (never committed).
- Compose must be run with **rootful** podman (`sudo`), both because Caddy binds 80/443 and
  because the existing store is root's (vm-deployment-notes §2).

## 2. Deploy and redeploy

Follow the "Verified deployment procedure" in [vm-deployment-notes.md](vm-deployment-notes.md),
with these B4 differences:

1. **Branch:** the VM tracks `main` (feature 002 was merged on 2026-10-19, `7b3f4cb`). Confirm with
   `git branch --show-current` and `git log -1 --oneline` before building. The example branch name
   in the older notes (`001-scholarship-mvp`) is historical.
2. **First cutover to Caddy only:** after this change, `http://<ip>:8000` stops working from
   outside (by design). Anything that called the API on :8000 directly must move to
   `https://<ip>/`.
3. **Validate the Caddyfile before starting** (needs no running stack):
   ```
   sudo podman run --rm -v ./Caddyfile:/etc/caddy/Caddyfile:ro,z \
     -e SITE_ADDRESS=130.61.159.24 docker.io/library/caddy:2-alpine \
     caddy validate --config /etc/caddy/Caddyfile
   ```
4. **Start:** `sudo /usr/local/bin/podman-compose -f docker-compose.podman.yml up -d --build`,
   removing the old container first as the notes describe.
5. **Migrations.** For release 010 use the two-database-URL migration in "Deploy 010" (§15), not the `podman exec ... alembic upgrade head` below. Earlier releases (`sudo podman exec scholarship-ai-assistant_backend_1 uv run alembic current`, then `upgrade head` if behind).
   The expected head is `f2b8d4a6c1e3` (composite index `ix_source_fetch_log_source_started`, added in
   US8 B2). It was generated without being applied by the build; as of the B4 verification it
   was found already applied to the development Neon database, so on the VM just confirm
   `alembic current` reports it. If you ever need to apply it, use Neon's **direct (non-pooled)**
   endpoint, passing a direct `DATABASE_URL` for that one command
   (`podman exec -e DATABASE_URL=… scholarship-ai-assistant_backend_1 uv run alembic upgrade head`). The app is correct
   without the index, only slower on large fetch logs.
6. **Prove the new code is serving**, from the VM:
   ```
   curl -s http://127.0.0.1:8000/openapi.json | grep -o '"/[a-z/{}_-]*"' | sort -u
   ss -tlnp | grep -E ':(80|443|8000)\b'   # 8000 must show 127.0.0.1, never 0.0.0.0 or *
   ```

**Container names.** On the Oracle VM podman-compose names the containers
`scholarship-ai-assistant_backend_1` and `scholarship-ai-assistant_caddy_1` (project directory + service + index), not `backend` / `caddy`.
All commands in this runbook use those names. Confirm with
`sudo podman ps -a --format '{{.Names}} {{.ID}}'` if the repo directory is ever renamed.
Run compose by full path: `sudo /usr/local/bin/podman-compose …` (plain `sudo podman-compose` fails: sudo's PATH
does not include `/usr/local/bin`).

### Environment

`.env` on the VM carries the real values (see `.env.example` for names). Relevant to this
runbook: `SITE_ADDRESS` (defaults to `130.61.159.24` in compose), `RATE_LIMIT_PER_MINUTE`,
`FETCH_LOG_RETENTION_DAYS`, `HEALTH_WINDOW_N`, `MONITORING_INTERVAL_MINUTES`, SMTP_*.
`STORAGE_ROOT` is **forced** to `/data/storage` by compose and overrides `.env`.

## 3. VM firewall **[OWNER]**

Two layers must both allow 80/443 and neither may allow 8000.

**Oracle Cloud security list / NSG** (console → Networking → VCN → Security Lists): ingress
rules for TCP **80** and **443** from `0.0.0.0/0`; **no** rule for 8000. Port 22 only from
your own address range if you can.

> **This step cannot be done from the VM and is easy to get wrong.** With firewalld open and Caddy
> listening, 80/443 still timed out from the internet on the first deploy: a packet capture on the VM
> (`sudo tcpdump -ni enp0s6 'tcp and (port 80 or port 443)'` while connecting from outside) showed
> **zero packets arriving**, which means the drop is in Oracle's network layer, not the VM. Check in the
> console: (1) the rule is in the security list attached to the **VM's subnet** (VM private address
> `10.0.0.206`, subnet `10.0.0.0/24`), (2) **Stateful**, protocol **TCP**, source `0.0.0.0/0`, (3) the
> ports are in **Destination Port Range** (`80` and `443`, one rule each or `80,443`), not Source Port
> Range, (4) no network security group on the VM's VNIC overrides it. After the rules were corrected
> everything worked immediately; no VM change was needed.

**OS firewall (Oracle Linux, firewalld):**
```
sudo firewall-cmd --permanent --add-service=http --add-service=https
sudo firewall-cmd --reload
sudo firewall-cmd --list-all            # services: ssh http https ; ports: (no 8000)
```
If 8000 was ever opened by hand: `sudo firewall-cmd --permanent --remove-port=8000/tcp && sudo firewall-cmd --reload`.

**SELinux** stays enforcing. The Caddyfile mount carries `:z`; named volumes need no label.
If something is denied: `getenforce`, then `sudo ausearch -m avc -ts recent`. Do not
`setenforce 0` as a fix.

**Verify from a machine outside the VM** (not from the VM itself):
```
curl -kI https://130.61.159.24/health        # 200
curl -I  http://130.61.159.24/health         # 308 → https://…
curl -m 5 http://130.61.159.24:8000/health   # must time out / refuse
```

## 4. HTTPS and the `tls internal` trade-off

There is no domain yet, so Caddy issues the certificate from its own internal CA
(`tls internal`, [ADR-0011 Q2](../adr/0011-us8-production-hardening.md)).

- **Consequence:** browsers and `curl` show a certificate warning. Fine for a personal or
  demo deployment; **not production-grade** for real users.
- **Workaround for you:** use `curl -k`, or trust Caddy's root CA on your own machine:
  ```
  sudo podman cp scholarship-ai-assistant_caddy_1:/data/caddy/pki/authorities/local/root.crt ./caddy-root.crt
  ```
  and import that file into the OS/browser trust store. The root lives in the `caddy_data`
  volume, so it survives redeploys; deleting the volume mints a new CA and breaks that trust.
- **Moving to a real domain (the proper fix):** point an A record at the VM, set
  `SITE_ADDRESS=your.domain` in `.env`, and **remove the `tls internal` line** from the
  `Caddyfile` (and update `test_deploy_config.py`, which currently requires it). Caddy then
  obtains and renews a public certificate automatically; ports 80/443 must be reachable.
  `default_sni` in the global block then becomes unnecessary but harmless.
- **Certificate renewal needs no action.** Caddy's internal CA issues short-lived leaf certificates
  (about 12 hours). Caddy renews them automatically well before expiry and swaps them in without a
  restart (observed in the Caddy log on the first deploy: "certificate expires soon; queuing for renewal" →
  "certificate renewed successfully" → "replaced certificate in cache"). A certificate that expires "today"
  in `openssl s_client` output is normal. Alarm only if the Caddy log shows repeated renewal errors, or if the
  `caddy_data` volume was deleted (new CA, clients must re-trust the root).
- HTTPS reachability from the public internet was verified on 2026-10-19 (see §13).

## 5. Rate limiting

- Per-client-IP token bucket, in memory, capacity `RATE_LIMIT_PER_MINUTE` (default 120);
  excess requests get `429` with `Retry-After`. Only `/health` is exempt. One global limit:
  `/auth/login` has no stricter bucket (ADR-0011 Q6).
- **It depends on `--proxy-headers --forwarded-allow-ips=127.0.0.1`** in the compose
  `command:`. Without them every caller appears as 127.0.0.1 and everyone shares one bucket
  (symptom: 429s for all users at once). Caddy overwrites client-supplied `X-Forwarded-For`,
  so the header cannot be spoofed past it.
- **Per-process state:** limits reset on restart and multiply by the worker count. We run one
  worker; do not add `--workers N` without re-reading this. Users behind one NAT share a
  bucket.
- **Tuning:** change `RATE_LIMIT_PER_MINUTE` in `.env`, then recreate the container (env is
  read at start). Raise it if legitimate clients see 429s; lower it under abuse.

## 6. Metrics, logs and request IDs

- `/metrics` (Prometheus text) is protected twice: Caddy answers **404** publicly, and the app
  requires a bearer token. **Access is therefore VM-internal only** (ADR-0011 Q5 amended —
  a net security improvement over "any account holder via the public URL"):
  ```
  TOKEN=$(curl -s -X POST http://127.0.0.1:8000/auth/login -d '…' | jq -r .access_token)
  curl -s -H "Authorization: Bearer $TOKEN" http://127.0.0.1:8000/metrics
  ```
  Tokens last 60 minutes. No Prometheus is deployed; this is manual. Registration is open, so
  any account could read it *from the VM*, which only you can reach.
- Logs are single-line JSON on stderr: `sudo podman logs scholarship-ai-assistant_backend_1`. Fields: `timestamp`,
  `level`, `logger`, `message`, plus `request_id`, `run_id`, `source_id` when bound. Every
  response carries `X-Request-ID`; quote it when investigating. Access lines never contain
  headers, bodies or query strings. Caddy's own log is separate (`sudo podman logs scholarship-ai-assistant_caddy_1`).

## 7. Fetch-log retention

**Policy.** The daily 03:00 UTC job deletes `source_fetch_log` rows older than
`FETCH_LOG_RETENTION_DAYS` (default 90), **except** three floors that keep the history behind
a source's current state:

| Floor | Keeps | Why |
|---|---|---|
| (a) | every row of each source's last `HEALTH_WINDOW_N` monitoring **runs** | one check writes 2–3 rows, so a row-count floor could erase the evidence behind a `failing` flag (ADR-0008) |
| (b) | each source's single latest row of any kind | a source flagged `failing` by discovery may have only one old row; deleting it would read as "never checked" |
| (c) | each source's latest `OK` row with `items_found` | it is the extraction-cache entry and the shrink-guard baseline; pruning it silently loses both |

The same daily job (003) also deletes `llm_budget_ledger` rows older than `LLM_LEDGER_RETENTION_DAYS`
(default 90); the pause table (`llm_budget_state`) is never pruned. A failure of one prune does not stop the other.

`monitoring_runs`, `alerts`, `alert_preferences` and `candidate_source_validations` are never
pruned. Retention is coupled to monitoring: `MONITORING_INTERVAL_MINUTES <= 0` means no
scheduler and no retention.

**First production run (large one-time delete).** Always count first:
```
sudo podman exec scholarship-ai-assistant_backend_1 uv run python -m app.services.retention --dry-run
sudo podman exec scholarship-ai-assistant_backend_1 uv run python -m app.services.retention            # then for real
# scope to one source while testing:  --source-id <uuid>
```
Deletion is batched (1000 rows, one short transaction per batch, no locks), so it is safe on
the transaction-mode pooler and can be interrupted and re-run.

## 8. Neon backups and restore drill **[OWNER]**

Backup recovery is demonstrated by you, not by the build (SC-009).

1. **Check PITR is on:** Neon console → your project → *Settings* → history/restore window.
   Note the retention window (it depends on the plan) and record it in the verification log.
2. **Restore drill (never against production):**
   1. Console → *Branches* → *Create branch* → choose **a past point in time** inside the
      window (or "Restore" preview, if offered).
   2. Copy that branch's connection string into a scratch shell only
      (`DATABASE_URL=… uv run python -c "…SELECT count(*) FROM scholarships…"`), never into
      the VM's `.env`.
   3. Compare row counts (`scholarships`, `source_fetch_log`, `alerts`) with production at
      that time; confirm they plausibly match.
   4. Delete the scratch branch. Record date, timestamp restored to, and result.
3. Repeat after any schema migration and at least quarterly.

## 9. Secrets

- Secrets live only in `.env` on the VM (gitignored; `.env.example` holds placeholders).
  Compose reads them through `env_file`; the compose file and Caddyfile contain none.
- Guards: `backend/tests/test_no_secrets_in_repo.py` scans the repo for key/DSN/`password=`
  shapes and runs in CI; `pip-audit --strict` runs in CI (`.github/workflows/ci.yml`) with
  two documented ignores (python-jose CVE-2026-85394, ecdsa PYSEC-2026-1325). Both have no
  upstream fix; re-check them whenever python-jose or ecdsa release, and drop the ignore then.
  Since 2026-12-14 it also ignores four orjson 3.12.0 advisories (PYSEC-2026-4403, -4404, -4405,
  -4406): orjson is only a transitive dependency (langgraph-sdk, langsmith); app code never imports
  it, the LangGraph SDK client is not used and LangSmith tracing is not configured; no fixed
  release exists on 2026-12-14 (PyPI latest, 3.13.0, is still affected). Remove these ignores and
  bump orjson as soon as a fixed release appears.
- **Rotating `JWT_SECRET_KEY` invalidates every session** (users must log in again). Rotate
  on suspected leak. Rotate SMTP/Qdrant/Gemini/Neon credentials at the provider, edit `.env`,
  recreate the backend container.
- **After rotating the Neon password:** update `DATABASE_URL` in `.env` on both the laptop and
  the VM, then recreate the containers in the same dependency order as §10 step 3 — remove
  `scholarship-ai-assistant_caddy_1` first, then `scholarship-ai-assistant_backend_1` (Caddy
  depends on the backend), then `podman-compose up -d` (no `--build`). Done 2026-10-24.
- `.env` file mode on the VM should be `600`, owned by the deploying user.
- **Gmail App Password rotation** (alert mail, feature 010). Create a new App Password in the Google account (2-Step Verification must be on), put it in `SMTP_PASSWORD` in `.env`, recreate the containers in the same order as §10 step 3 (the environment is read at start), then revoke the old App Password in the Google account. Google revokes every App Password when the account password changes, and App Passwords are unavailable with Advanced Protection or work/school accounts; alert mail then stops, the in-app alert is still recorded, and the log carries a short reason code (never the password). Keep the App Password in `.env` only.

## 10. Persistent-volume redeploy check

Proves uploaded documents survive a redeploy (NFR-HARDEN-6, quickstart US8 step 5). Procedure as
actually run on 2026-10-22 (the API has **no document download or delete endpoint**, so retrieval is
verified at the storage layer plus the database checksum):

1. Sign up / log in a throwaway user, `POST /applications`, then `POST /applications/{id}/documents`
   (multipart: `type=unclassified`, `file=@x.pdf`). Record the SHA-256 of the local file.
2. From the DB (`application_documents`: `file_ref`, `checksum`) and inside the container
   (`sudo podman exec scholarship-ai-assistant_backend_1 sha256sum /data/storage/documents/*/*.pdf`) confirm all three hashes agree.
3. **Recreate both containers, in this order** (Caddy was created with a dependency on the backend, so
   `podman rm` of the backend fails with "has dependent containers" while Caddy exists):
   ```
   sudo podman stop scholarship-ai-assistant_caddy_1 && sudo podman rm scholarship-ai-assistant_caddy_1
   sudo podman stop scholarship-ai-assistant_backend_1 && sudo podman rm scholarship-ai-assistant_backend_1
   sudo /usr/local/bin/podman-compose -f docker-compose.podman.yml up -d      # no --build
   ```
   Confirm the backend container ID changed. **Not** `podman-compose down -v` (deletes the volumes).
4. Re-check: same SHA-256 and size inside the new container, same `application_documents` row, and the
   app's own storage code reads it (`get_storage().exists(ref)` / `.get(ref)` via `podman exec ... uv run python -c`).
5. `sudo podman volume ls` shows `...backend_storage`, `...caddy_data`, `...caddy_config`.
6. Clean up: delete the test rows (`application_documents`, `applications`, `profiles`, `users`) and the
   file (`get_storage().delete(ref)`), scoped to the test user id only.

Never run `podman volume rm` / `down -v` on these without a backup: `backend_storage` holds
the only copy of uploaded documents and `caddy_data` holds the CA the clients trust. Document
storage has no backup in this setup; copy the volume (`podman volume export`) before risky
changes.

## 11. Known limitations and accepted risks

| Item | Status | Source |
|---|---|---|
| **Fetched response size is not capped.** The safe fetch pins the checked address and checks every redirect hop (feature 010), but the size of a fetched page is not limited. | Accepted, deferred | ADR-0016 |
| **Single operator, single point of failure.** One operator (the owner), granted only from the server command. If the owner loses access, recovery needs server access. Revocation is logged but not audited. There is no route to read `audit_log`; read it as the database owner. | Accepted | ADR-0016 |
| `tls internal` certificate is not publicly trusted | Accepted until a domain exists | ADR-0011 Q2, §4 |
| Rate-limit state is per process and lost on restart | Accepted (one worker) | ADR-0011, §5 |
| `/metrics` has no role gate (any account can read it, from the VM only) | Accepted | ADR-0011 Q5 |
| API-access sources are never re-checked by monitoring, so a `failing` API source does not auto-recover | Deferred | ADR-0008 |
| `api_connector.py` calls `mark_source_failing` unconditionally; monitoring cannot reach it, discovery-side caller not traced | Low priority, deferred | ADR-0008 |
| `expired` is not time-driven by monitoring | Deferred | ADR-0009 |
| Alert idempotency is an application check, not a DB unique constraint; not safe if alert generation ever runs concurrently | Accepted | ADR-0007 D6 |
| Alert email is not retried and carries no link | Out of scope | ADR-0007 |
| The monitoring scheduler runs in every uvicorn worker (guarded by advisory locks and `has_running_run`); do not add workers casually | Accepted | scheduler.py |
| Candidate validation selection order falls back to id-order (no `created_at` on the table) | Deferred | tasks.md US7 note |
| `app/core/metrics.py` imports `get_current_user` from `app.api` (layering inversion) | Cleanup candidate | tasks.md US7 note |
| `created_at.desc()` same-transaction ties | **Closed** in US8 B2 (id tiebreakers at 7 sites) | commit 5603428 |
| Document storage has no off-VM backup | Open | §10 |
| **Document upload no longer returns a 500 when the LLM provider errors** (fixed on branch `fix/upload-llm-provider-errors`, found 2026-10-22 when a Gemini 429 escaped the pipeline). A genai API error (429, 5xx) or an unconfigured key during field extraction now keeps the file and row and flags the row `extraction_unavailable` (201, retry-able note); `parsed_meta` stays empty and nothing is marked satisfied. There is no re-extract endpoint, so the user re-uploads once the service is back. Unrelated exceptions still return 500. | **Fixed, deployed 2026-10-24** | `app/workflows/doc_pipeline/graph.py` |
| **Other LLM-backed endpoints (Q&A, URL matching, generation) no longer return a bare 500 when the provider errors** (feature 003, FR-ERR-6): any provider failure on one of the eight LLM routes (quota, outage, unparseable reply, key not configured, daily allowance spent) is a `503` with a `Retry-After` header and a JSON body `{code, retry_after_seconds, retry_at, reason}`. Document upload keeps its `201` with `extraction_unavailable`. An exception that is not an `LlmError` is still a 500 (a code bug is never reported as "the AI is unavailable"). Calls that swallow a failure by design (`classify`, queued for a later attempt) are listed in `tests/api/test_llm_failure_kinds.py`. | **Closed by 003** (on deploy) | `app/main.py` handler, `app/core/llm_gate.py` |
| **Discovery swallows a provider error into an empty result, not a 500.** A Gemini/provider error (or a malformed-response parse error) raised during listing extraction is caught by `agents/discovery/agent.py`'s broad per-step exception handler, which only appended to an in-memory `fetch_errors` list that `app.api.discovery` never logs or returns — so the failure was previously invisible end-to-end (0 candidates, no log, no `source_fetch_log` row). This is a gap, now logged by exception type only (`logger.error`, source id/domain/dimension + `type(exc).__name__`, never `str(exc)` or page content) since `fix/discovery-log-swallowed-errors` (2026-10-24). The 2026-10-24 live smoke-test failure (0 candidates) produced **no logged exception** under this new logging, so its actual cause is **not yet determined** — it was not necessarily this swallow path; see `docs/t-002-verification-log.md` open item 1. | Logging gap fixed; live failure cause still open | `app/agents/discovery/agent.py`, `tests/agents/test_discovery_agent.py` |
| **A corrupt PDF in the CV-import path returns a bare 500.** `POST /profile/import-cv` (`app/api/profile.py`, `_extract_text_from_upload`) reads PDFs with `pypdf`; a corrupt or truncated file raises `PdfStreamError`, which is not caught. Pre-existing (unchanged by the 2026-10-23 pypdf bump) and not fixed. No test uploads a PDF on this path. | Open, not fixed | `app/api/profile.py` |
| **Gemini free-tier quota is tiny** (20 requests/day for `gemini-2.5-flash` observed). Once used up, every LLM-backed endpoint (document parsing, Q&A, URL matching, generation) fails until the quota resets (about a 24h window); the LLM smoke tests also cannot pass. | Operational constraint; consider a paid key | observed 2026-10-22 |
| **Qdrant Cloud endpoint resets TLS connections** from both this laptop and the VM (2026-10-22): `test_qdrant_reachable` and `test_qdrant_collection_query_works` fail with a connection reset. Likely a suspended or removed free-tier cluster (the T130 failure mode) but not confirmed; needs the Qdrant console. | **Open, owner action** | `tests/smoke/test_live_services.py` |
| **Smoke-test coverage unverified.** Could not confirm the live listing smoke test covers all three re-enabled sources (DAAD, Stipendium Hungaricum, KAUST); it appears to target a single source. Verify and expand in a future slice. | Open | `backend/tests/smoke/test_discovery_listing_extraction_live.py`, verification log |
| Caddy `2-alpine` is a major-version pin and moves with minor releases | Review periodically (at least quarterly) and after each Caddy security notice | compose |

## 12. Troubleshooting

| Symptom | Likely cause | Check / fix |
|---|---|---|
| 429 for everyone at once | `--proxy-headers` / `--forwarded-allow-ips` missing, all callers look like 127.0.0.1 | `sudo podman inspect backend` → command; recreate container |
| `http://<ip>:8000` works from outside | backend bound `0.0.0.0` or firewall open | `ss -tlnp \| grep 8000` must show 127.0.0.1; §3 |
| `podman rm scholarship-ai-assistant_backend_1` says "has dependent containers" | Caddy was created depending on the backend | Stop and remove `scholarship-ai-assistant_caddy_1` first, then the backend (section 10 step 3) |
| SSH to the VM times out intermittently (port 22 only; 80/443 stay up) while a series of connections is being made | Observed three times for 2-5 minutes on 2026-10-22, each time self-recovering; cause unknown (network path or an upstream rate limit; not the VM's firewalld) | Wait a few minutes; batch commands into one SSH session; if it persists check the Oracle security list rule for 22 and the instance console |
| Caddy exits immediately | cannot bind 80/443 (rootless podman, or port taken) or Caddyfile invalid | `sudo podman logs scholarship-ai-assistant_caddy_1`; §2 step 3 |
| Start-up log: `database credentials have owner-level rights` | `DATABASE_URL` is an owner-level role | Use `scholarship_app` on the pooled host; §14 |
| Browser certificate warning | expected with `tls internal` | §4 |
| Browser warning *reappeared* after a redeploy | `caddy_data` volume was deleted, new CA | re-trust the root CA |
| `/metrics` is 404 from outside | expected | read it from the VM, §6 |
| Uploaded files vanish after redeploy | volume not mounted / `down -v` | `podman volume ls`; §10 |
| Old behaviour after redeploy | container reuse by name | vm-deployment-notes §3 |
| Permission denied reading the Caddyfile | SELinux label | keep `:z` on the mount; `ausearch -m avc` |
| Logs show 5xx with a `request_id` | app error | grep that id in `sudo podman logs scholarship-ai-assistant_backend_1` |
| A source reads `failing` with fewer failures than `HEALTH_WINDOW_N` | discovery flips on first failure; monitoring recovers it next run | ADR-0008 |
| `pytest -k qdrant` (or any `-k` filter) on the smoke tests silently selects nothing | `pyproject.toml`'s `addopts = "-m 'not smoke'"` deselects them by default; `-k` doesn't override a marker exclusion | add `-m smoke`, e.g. `pytest -m smoke -k qdrant tests/smoke/` |
| `psql`: `channel binding required but not supported by server's authentication request`, then `Endpoint ID is not specified ... upgrade the postgres client library (libpq) for SNI support` | The VM's psql 13 is too old for Neon | `sudo dnf module switch-to postgresql:16/client -y` (Oracle Linux 9); psql 14+ is required |
| `ERROR: Received HTTP code 400 from control plane: ... "Neon only supports being given plaintext passwords"` | psql's `\password` sends a SCRAM hash; Neon rejects it | Set the password with `ALTER ROLE scholarship_app WITH PASSWORD '<pw>';` piped into psql on stdin (§14) |
| Gmail login fails although the App Password looks right; the stripped password is 19 characters instead of 16 | The copy from Google's page contains non-breaking spaces (U+00A0), not only normal spaces | Fixed in code (all whitespace is removed before login). Older images: retype the password by hand without spaces |
| On the VM `podman ps` shows nothing, `podman inspect` says "no such object", `docker compose` is not found, plain `python` in the container lacks the dependencies, or every podman command prints `retrieving lock 0 for pod ...: file exists` | The containers are **rootful**: every podman command needs `sudo`. There is no `docker compose`; use `sudo /usr/local/bin/podman-compose`. In the backend container the dependency Python is `/app/.venv/bin/python`. The lock message comes from an orphaned empty pod in `opc`'s rootless store | Prefix with `sudo`; use the full podman-compose path and `/app/.venv/bin/python` (or `uv run`); for the lock message, as `opc`: `podman pod ps`, then `podman pod rm -f <pod id>` (it has 0 containers) |
| `/metrics` through Caddy returns 200 instead of the expected 404 | Tested with `Host: 127.0.0.1` (e.g. `curl https://127.0.0.1/metrics`), which doesn't match the Caddyfile's site block (keyed on `$SITE_ADDRESS`, the public IP); the request falls through to Caddy's unmatched default instead of hitting the `@metrics` guard | use the public IP as the Host, e.g. `curl https://<public-ip>/metrics`, or pass `-H "Host: <public-ip>"` |
| In PowerShell, a `Read-Host` line pasted together with the next line (or a multi-line paste) runs, and `Read-Host` takes the **next pasted line** as its input (happened three times on 2026-11-29; nothing reached the VM) | `Read-Host` reads whatever follows in the paste buffer | Paste a `Read-Host` line **alone** and type the secret by hand |

## 13. Deployment record

| | |
|---|---|
| Deployed | 2026-10-18 (containers started 18:48 UTC); public-internet checks passed 2026-10-19 |
| Branch / commit | `002-source-monitoring-hardening` @ `e7b3c24` (VM was on `001-scholarship-mvp` @ `68f8569`) |
| Host | Oracle Linux 9.8, aarch64, SELinux enforcing, firewalld; public IP `130.61.159.24` |
| Containers | `scholarship-ai-assistant_backend_1`, `scholarship-ai-assistant_caddy_1` (image `caddy:2-alpine`); volumes `…_backend_storage`, `…_caddy_data`, `…_caddy_config` |
| Database | Same Neon pooled database as development (host/db/user hashes matched); already at Alembic head `f2b8d4a6c1e3`, no migration was needed |
| Method | Caddyfile validated with `caddy validate` (podman) → new image built while the old container still served → old container removed → `up -d` → verified on loopback → verified from outside |
| Rollback kept | previous image `e66ea19b3a8d` (now untagged); restore with `sudo podman tag e66ea19b3a8d localhost/scholarship-ai-assistant_backend:latest`, check out `68f8569`, compose up, and re-add `8000/tcp` in firewalld |
| Also changed | VM `.env` set to mode 600; firewalld `http`+`https` added, `8000/tcp` removed |

Outcome (all verified): `https://130.61.159.24/health` 200 (self-signed certificate); `http://…/` 308 → HTTPS;
`/metrics` 404 through Caddy (404 for `/Metrics` and `//metrics` too) and 401 direct on loopback without a token;
`openapi.json` 34 paths (was 23); backend bound to `127.0.0.1:8000` only; plain `:8000` unreachable from outside.

Not done in this deployment: Neon point-in-time-recovery check and restore drill (§8), the live smoke tests,
the document-persistence redeploy check (§10), and the first production retention run (§7).

### Post-deployment checks, 2026-10-22

- **Document persistence across a real recreate: PASS** (section 10 procedure). Same SHA-256 and size, same DB row, readable
  through the app's storage layer in the new container. Test data removed afterwards.
- **First production retention run: PASS.** Dry run on the VM: 0 rows; real run: `deleted 0 row(s)`. The fetch log held 650
  rows, the oldest 44 days old (inside the 90-day window), so 0 is correct. 92 monitoring runs show the scheduler working.
  The first run that deletes anything is expected around 2026-12-07.
- **Smoke tests:** Qdrant pair run and **failed** (connection reset, see section 11); Gemini and discovery smoke tests not run (daily quota
  exhausted). Neon PITR still open (section 8). **Updated 2026-10-24:** Gemini test PASSED (quota reset); discovery test
  FAILED again, but on a real bug, not quota — see the 2026-10-24 section below and §11. Neon PITR **CLOSED** — restore
  drill passed, see the 2026-10-24 section below and §8.
- **Defect found and fixed in code:** upload returned 500 when Gemini errors (section 11); not yet deployed to the VM.
  **Updated 2026-10-24: deployed.** The containers were recreated 2026-10-24 for the Neon password rotation; the running
  image includes this fix.

### Post-deployment checks, 2026-10-24

- **Neon password rotated.** Role `neondb_owner` password rotated on the Neon console (production branch, pooled
  endpoint). Laptop and VM `.env` updated; VM containers recreated (`scholarship-ai-assistant_caddy_1` then
  `scholarship-ai-assistant_backend_1`, no `--build`; see §9). Verified via loopback + HTTPS `/health` 200, scheduler
  restarted with no DB errors, and a SHA-256 hash match (not the value) between the container's and the laptop's
  `DATABASE_URL`. No password or connection string is recorded here or elsewhere in the repo.
- **Neon PITR restore drill: PASS.** Full record in `docs/t-002-verification-log.md` (open item 2, now closed):
  branch from ~10:00 AM PKT on 2026-10-24, `scholarships` 34 = 34, `source_fetch_log` 798 vs 818, `monitoring_runs`
  129 vs 134, Alembic head matched, verified read-only, branch deleted afterward. Proves a restore window of at
  least ~5 hours on the Free plan.
- **Live smoke tests after the Gemini quota reset:** `test_gemini_generation_reachable` **PASS**. The discovery
  live-extraction test **FAILED again**, but on substance (0 candidates, expected ≥2), not quota/429 — a real
  regression or environment issue, still open (see `docs/t-002-verification-log.md` open item 1).

### 010 deployment record

| | |
|---|---|
| Deployed | 2026-11-20, about 21:25 UTC (container start); finished 2026-11-21 |
| Branch / commit | `main` @ `33eeabd` |
| Previous image id (rollback) | `2f3928ac078d`, also tagged `localhost/scholarship-ai-assistant_backend:pre-010` before the build |
| New image id | `3381b6011c53` |
| `.env` backup | `.env.backup.20261101210339` on the VM (taken during pre-flight; plays the role of `.env.pre-010`) |
| Alembic | `f2b8d4a6c1e3` -> `a807daf8460e` (head) |
| App role flags verified | yes: login/super/createdb/createrole/bypassrls = t/f/f/f/f; `can_create_in_public` f; `audit_log` insert t, update f, delete f |
| Start-up log without the owner-level warning | yes |

| Post-deploy check | Result | Notes |
|---|---|---|
| 1. `/health` 200 | PASS | |
| 2. Password rules; fixed check account | PASS | |
| 3. Operator boundary (check account 403, owner 202, lists 200) | PASS | Owner signed up (201) and was granted operator with the CLI. |
| 4. match-url metadata address 422 `blocked` | PASS | |
| 5. App role cannot `CREATE TABLE` | PASS | Also checked by hand: `permission denied for schema public`. |
| 6. `/metrics` 404 | PASS | |
| 7. Alert e-mail within 5 minutes (manual) | PASS | Run on 2026-11-21, the session after the deploy: `EmailChannel` sent a test alert and the owner confirmed it reached the inbox. |
| 8. Exactly one operator | PASS | |
| Live sources still fetch (manual run detail) | PASS | Three scheduled runs after the deploy each processed 2 sources with 0 failures. |

Defects found in production: Neon rejects `\password` (§12, §14, spec deviation D-5), fixed on `fix/010-post-deploy`; Google's App Password can contain non-breaking spaces (§12), caught during the deploy before it caused a failure and fixed in code on this branch.

### 003 deployment record

| | |
|---|---|
| Deployed | 2026-11-29, container start 16:19:58 UTC (from the "scheduler configuration" log line) |
| Branch / commit | `main` @ `50ff75e` (the VM pull went `33eeabd` -> `50ff75e`, so the `fix/010-post-deploy` commits are live too: alerts whitespace fix, role script without `\password`, dnspython 2.9.2 / soupsieve 4.1.3) |
| Previous image id (rollback) | `3381b6011c53`, tagged `localhost/scholarship-ai-assistant_backend:pre-003` before the build |
| New image id | `006c15f430de` |
| `.env` backup | `.env.pre-003` on the VM, mode 600. No `.env` change was needed. |
| Alembic | Pre-flight `alembic current` (pre-003 image, owner URL): `a807daf8460e`. Migration with the new image: `a807daf8460e` -> `b4e7a91c3d52` (head) |
| Role script re-run (`migration_role=neondb_owner`, `skip_password=1`) | flags login/super/createdb/createrole/bypassrls = t/f/f/f/f; `can_create_in_public` f; `scholarship_app` SELECT/INSERT/UPDATE/DELETE on `llm_budget_ledger`, `llm_budget_state`, `source_check_state`, `classify_pending` all t; `audit_log` insert t, update f, delete f; `llm_budget_ledger` rows 0 |
| Containers | Recreated in the §10 step 3 order; both Up; `/health` `{"status":"ok"}` |
| Start-up log | "scheduler configuration": tick 360; cadence weekly 1440 / monthly 10080 / quarterly 10080 / annual 10080 / undeclared 1440; `source_overrides` []; `forced_full_recheck_days` 7; generation allowance 20; embedding allowance null; user-facing reserve 8; ladder offsets backfill 0 / monitoring 2 / validation 4; backfill share 6; timezone America/Los_Angeles. No `owner-level rights` warning, no Traceback (the two "error" matches were INFO lines from the logger named `uvicorn.error`). |

| Post-deploy check | Result | Notes |
|---|---|---|
| 1-6 | PASS | `post_deploy_check.py` |
| 7. Alert e-mail within 5 minutes (manual) | MANUAL, not re-run | Last PASS 2026-11-21 under 010. This deploy also shipped the SMTP app-password whitespace strip (covered by `tests/services/test_alerts_email.py`). |
| 8-12 | PASS | `post_deploy_check.py` |
| 13. Start-up line (manual) | MANUAL, confirmed by hand | The "scheduler configuration" log line above. |

`post_deploy_check.py` ended with "RESULT: no failures (checks 7 and 13 are manual)".

Operational event: the owner had lost both account passwords (the owner operator account and the fixed check account). Both were reset on 2026-11-29 with the procedure in "Account password reset (owner procedure)" after §14. Not written to `audit_log`.

Open: the `MONITORING_INTERVAL_MINUTES` decision and the SC-001 / SC-007 results (T326, due about 2026-12-06), and T319-T321 (HEC snapshot and rule set).

### 004 deployment record

Deployed by the owner with `scripts/deploy/deploy.ps1` on 2026-12-06 (2026-12-07 in Pakistan). Section 18 is the procedure.

| | |
|---|---|
| Deployed | 2026-12-06 21:19 UTC (2026-12-07 02:19 PKT): the container start from the "scheduler configuration" line, `2026-12-06T21:19:14.472+00:00` |
| Branch / commit | `main`, fast-forwarded by the owner `8533f08..56394ec`; deployed `56394ec` |
| Previous image id (rollback) | `006c15f430de`, tagged `localhost/scholarship-ai-assistant_backend:pre-004` before the build |
| New image id | `2698367a1ed6` (`:latest`) |
| `.env` backup | `.env.pre-004` on the VM, mode 600; `.env` unchanged |
| Alembic | pre-flight `b4e7a91c3d52 (head)` with the owner URL; `b4e7a91c3d52 -> d7f3a1b8c906`; after: current = head = `d7f3a1b8c906` |
| Role script re-run (`migration_role=neondb_owner`, `skip_password=1`) | login `t`, superuser/createdb/createrole/bypassrls `f`; `can_create_in_public` `f`; the app role's use of the three 004 tables confirmed by check 15 |
| Containers | recreated in the section 10 step 3 order; both Up; `/health` returned `{"status":"ok"}` after 4 connection-refused tries during start-up |
| Start-up log | the "scheduler configuration" line is present: `tick_interval_minutes` 360, `llm_generation_allowance` 20, unchanged from 003; no "owner-level rights" line |
| Confirmation `dry-run` counts | `status`: listed records 56, every state 0 (rows are created when the scheduler first takes a record); `dry-run`: `www.hec.gov.pk` found=28, no_detail_link=14; `www.eacea.ec.europa.eu` no_detail_link=3, off_domain_link=11 (total 56) |

| Post-deploy check | Result | Notes |
|---|---|---|
| 1-6 | PASS | `post_deploy_check.py` |
| 7. Alert e-mail within 5 minutes (manual) | MANUAL | Open: confirm the next alert e-mail arrives within 5 minutes. |
| 8-12 | PASS | `post_deploy_check.py` |
| 13. Start-up line (manual) | MANUAL | Met by deploy step 10, which printed the line. |
| 14. Alembic head is the 004 revision | PASS | |
| 15. App role uses the three new tables; CREATE TABLE still refused | PASS | |
| 16. No verified record lacks a promotion row | PASS | |
| 17. `GET /coverage` reports listed and verified counts separately | PASS | |
| 18. A listed record reads listed; Q&A never labels it verified | PASS | |
| 19. Start-up line (manual) | MANUAL | Met by deploy step 10: interval and budget unchanged. |

`post_deploy_check.py` ended with "RESULT: no failures (checks 7, 13 and 19 are manual; 18 is manual when no listed record exists)".

**Maintenance commands, 2026-12-07**

- `merge_duplicates` dry-run: groups 0, nothing to merge; `--apply` not run (nothing to do).
- `reindex_chunks` dry-run: points 28, pages 2, older 14, without generation 28, without metadata 28. `--apply`: points deleted 14, points updated 14. Dry-run after: points 14, older 0, without generation 0, without metadata 14. Diagnosis (read-only): the 14 points belong to 2 pages whose scholarship rows do not exist (orphans), and real Qdrant does not keep None payload values. Fixed in code by T591; the 14 orphan points stay in production until `reindex_chunks --apply` is run from an image that contains T591 (after the next deploy).

**Operational events, 2026-12-07**

- The first `deploy.ps1 -DryRun` on Windows failed: `ssh` was not on the PowerShell 7 PATH, and the VM key had no `~/.ssh/config` entry (runbook section 18 now lists both); then `bash: line 312: $'\r'` (exit 127) from the CRLF that Windows PowerShell appends when it pipes to ssh (fixed by T590 before the real deploy).
- The post-deploy check inside `deploy.ps1` stopped with `missing environment variables: CHECK_ACCOUNT_PASSWORD, APP_DATABASE_URL` (two prompts received empty input) after all ten VM steps had passed. No rollback was needed: the check was re-run on its own with the variables set in the owner's shell, and every automated check passed. `deploy.ps1` now refuses empty input before ssh (T592).
- Both account passwords (the owner's operator account and the fixed check account) were reset on 2026-12-07 with the procedure "Account password reset (owner procedure)" after section 14. Not written to `audit_log`.

## 14. Database roles

Two database roles, two URLs (feature 010, ADR-0016, FR-DBROLE-1..6). The app never holds owner rights.

| Role | Used by | Where its URL lives |
|---|---|---|
| Owner (the Neon project's owner role, `neondb_owner`) | Alembic migrations, `create_app_role.sql`, the single-operator query in the post-deploy check | **Nowhere on disk.** Read with `read -rs` into one shell variable for one command, then `unset`. Never in `.env`, never in a compose file, never in this repo. |
| `scholarship_app` (LOGIN; no superuser, createdb, createrole, replication or bypassrls; no `CREATE` on `public`) | The running backend and the test suite in CI | `DATABASE_URL` in the VM `.env` (mode 600) |

**Direct vs pooled URLs.** Run the role script and migrations over the owner **direct** (non-pooled) URL. The running app uses the **pooled** (`-pooler`) host with `scholarship_app`. The Neon pooler is not suited to session-level DDL work.

**The owner direct URL.** In the Neon console press **Connect**, switch **Connection pooling** OFF, pick the owner role: the host must have no `-pooler`. Paste it at the `read -rs` prompt below.

**psql 14 or newer is required** (Neon needs channel binding and SNI; psql 13 fails, see §12). On the VM (Oracle Linux 9): `sudo dnf module switch-to postgresql:16/client -y`.

**Create or rotate the app role** (terminal on a machine with `psql` 14+; run from the repo root). Step 1 creates the role and its grants; step 2 sets the password:

```
read -rs OWNER_DIRECT_URL
psql "$OWNER_DIRECT_URL" -v ON_ERROR_STOP=1 -v migration_role='neondb_owner' -f backend/scripts/db/create_app_role.sql

read -rs APP_ROLE_PASSWORD     # letters and digits only, 24+ characters
printf "ALTER ROLE scholarship_app WITH PASSWORD '%s';\n" "$APP_ROLE_PASSWORD" | psql "$OWNER_DIRECT_URL" -v ON_ERROR_STOP=1
unset APP_ROLE_PASSWORD OWNER_DIRECT_URL
```

**From Windows.** From a Windows PowerShell session, pasting into the SSH terminal can corrupt a URL (bracketed paste; characters like `&` and quotes). What worked on 2026-11-20: hold each secret in a PowerShell variable, then send it to the VM over ssh stdin (for example pipe the `ALTER ROLE` statement into `psql`), never typed into the remote shell. Clear the secrets from PSReadLine history afterwards.

- The script creates the role **without a password**; step 2 sets it. `printf` is a shell builtin, so the password is not in the process list; it travels over TLS and Neon hashes it. It is not in a file, in a psql variable or in shell history. Never put it on a command line. Put the password in the VM `.env` (as part of `DATABASE_URL`) and nowhere else. The script no longer sets a password, and `-v skip_password=1` is accepted as a no-op.
- Verify the printed role flags: `rolcanlogin` true, every other flag false, and `can_create_in_public` false.
- **Default privileges** are set `FOR ROLE <migration_role>` (the `migration_role` variable above), so tables the migration role creates later are usable by `scholarship_app` without a manual grant. `alembic_version` is revoked from the app role; `audit_log` is append-only for it (no UPDATE, DELETE or TRUNCATE).
- **Re-run the script after every migration run** (it is idempotent and does not touch the password). CI does the same after `alembic upgrade head`.
- Rotating the password: run only the `ALTER ROLE` step above with a new password, update `DATABASE_URL` in `.env`, recreate the containers in the §10 step 3 order.
- If the start-up log shows `database credentials have owner-level rights`, the backend is connected as an owner-level role: stop and fix `DATABASE_URL`.

### Account password reset (owner procedure)

There is no HTTP password-reset route. If an account password is lost, the owner resets it from the VM:

1. In PowerShell, read the new password with `Read-Host -MaskInput` into a variable (type it by hand; see §12).
2. Pipe a short Python snippet, with the password, over ssh stdin into `sudo podman exec -i scholarship-ai-assistant_backend_1 /app/.venv/bin/python -`.
3. The snippet looks up the account by `<email>`, sets `password_hash = app.core.security.hash_password(<password>)` through `SessionLocal` and commits, then reads the row back and confirms it with `verify_password(<password>, <hash>)` (must print `True`).

Why this is acceptable: it uses the app's own hash function (bcrypt, 8-72 bytes enforced), runs as the least-privilege `scholarship_app` role, and the secret exists only on stdin: never on a command line, in a file or in shell history.

Gap: the reset is **not audited** (nothing is written to `audit_log`). Record each use in §13. A proper operator CLI for password resets (audited, no ad-hoc snippet) is a candidate for a later feature, not built now.

## 15. Deploy 010

Mirrors `specs/010-security-hardening/quickstart.md` section B and tasks T435-T444. **Owner-run.** No secret is typed in a command and none is written into this file; `<placeholders>` are filled in by the owner at the terminal. Run from the repo checkout on the VM unless a step says otherwise.

### Pre-flight (read-only)

1. **Bring the merged code onto the VM, then check branch and commit.** `cd <repo>; git fetch origin; git switch main; git pull --ff-only` (the VM checkout must be on `main` at the merged commit). Then `git -C <repo> branch --show-current` must print `main`, with the merged feature present: `git -C <repo> log -1 --oneline`.
2. **Email-collision query** (FR-CRED-5), with owner credentials: `SELECT lower(email), count(*) FROM users GROUP BY 1 HAVING count(*) > 1;` must return no rows (the production database has 0 users). Any row: stop and tell the manager.
3. **Rollback material.** `cp .env .env.pre-010`, then note the current image id with `sudo podman images` and **tag the running image before building**: `sudo podman tag <current image id> localhost/scholarship-ai-assistant_backend:pre-010` (the build moves `:latest`; Rollback uses this tag).
4. **Signing secret, BEFORE the migration.** The new image's Alembic and CLI refuse to start on a weak secret. Check the length only, never the value: `awk -F= '/^JWT_SECRET_KEY=/{print length($2)}' .env` must print 32 or more, and the value must not be `change-me-to-a-random-secret`. If not, put a new random value in `.env` now (for example `openssl rand -hex 32`). Changing it signs out existing sessions; there are 0 users, so nothing is lost.

### Roll-out

1. **Create the role and set its password** with `ALTER ROLE scholarship_app WITH PASSWORD` over stdin: the commands in §14, using the owner **direct** URL (psql 14+). Check the printed flags.
2. **Build, do not swap:** `sudo /usr/local/bin/podman-compose -f docker-compose.podman.yml build backend`. The running containers are untouched.
3. **Migrate as the owner**, passing the URL by variable name only (it exists only in this shell and the `--rm` container, is never typed into a command and never written to `.env`):
   ```
   read -rs MIGRATION_DATABASE_URL            # owner DIRECT url, not echoed
   export MIGRATION_DATABASE_URL
   sudo --preserve-env=MIGRATION_DATABASE_URL podman run --rm --env-file .env -e MIGRATION_DATABASE_URL <new image> uv run alembic upgrade head
   sudo --preserve-env=MIGRATION_DATABASE_URL podman run --rm --env-file .env -e MIGRATION_DATABASE_URL <new image> uv run alembic current   # the new head
   unset MIGRATION_DATABASE_URL
   ```
   `sudo` resets the environment, hence `--preserve-env` for that one variable; `-e NAME` without a value makes podman copy it from the caller's environment. Then **re-run the role script** (§14) so the new tables are granted and `audit_log` is append-only.
4. **Edit `.env`** (`chmod 600 .env`): `DATABASE_URL` = `scholarship_app` on the **pooled** (`-pooler`) host; keep the `JWT_SECRET_KEY` set in pre-flight step 4; `SMTP_HOST=smtp.gmail.com`, `SMTP_PORT=587`, `SMTP_USERNAME` and `ALERTS_FROM_EMAIL` set to the same Gmail address, `SMTP_PASSWORD` set to a Google App Password (the Google account needs 2-Step Verification). Do **not** add `MIGRATION_DATABASE_URL`.
5. **Caddy and containers.** `request_body { max_size 11MB }` is in the repo `Caddyfile`; validate it with `caddy validate` (§2 step 3), then recreate the containers in the §10 step 3 order (stop and remove Caddy, then the backend, then `sudo /usr/local/bin/podman-compose -f docker-compose.podman.yml up -d`, no `--build`). Confirm the start-up log has no `owner-level rights` warning: `sudo podman logs scholarship-ai-assistant_backend_1`.
6. **The owner signs up** their own account through the API: `POST https://<site>/auth/signup` with the owner's email and a password of 8 to 72 bytes (the database has 0 users, so this is the first account).
7. **Grant operator:** `sudo podman exec scholarship-ai-assistant_backend_1 uv run python -m app.services.operator grant --email <owner>`. Expect `granted operator status to <owner>`; `no such user` means step 6 was skipped.
8. **Post-deploy checks** (below). Any FAIL: roll back.
9. **Record the results** in §13 (the "010 deployment record" tables): deployed commit, the eight check results, rollback material.

### Post-deploy checks

`backend/scripts/post_deploy_check.py` runs checks 1-6 and 8 and prints `PASS` / `FAIL` / `MANUAL` per check (exit code 1 on any FAIL, 2 if a variable is missing). It reads these environment variables and prints none of their values:

| Variable | Value |
|---|---|
| `SITE_URL` | `https://<site>` |
| `OPERATOR_TOKEN` | access token of the owner's account (from `POST /auth/login`) |
| `CHECK_ACCOUNT_EMAIL`, `CHECK_ACCOUNT_PASSWORD` | the ONE fixed non-operator check account: signed up (201) on the first run; on later runs sign-up returns 409 and the script logs in, so no account is created per run |
| `APP_DATABASE_URL` | the `scholarship_app` URL (taken from `DATABASE_URL` in `.env`, see below) |
| `OWNER_DATABASE_URL` | owner URL, used for a read-only query |
| `SITE_VERIFY_TLS` | optional; `0` skips certificate verification (the site uses `tls internal`) |

Run it in a throw-away container of the deployed image, so the Python dependencies are present and the app URL comes from `.env` without being typed:

```
read -rp 'Owner email: ' OWNER_EMAIL; read -rs OWNER_PASSWORD
export SITE_URL='https://<site>' SITE_VERIFY_TLS=0
export OPERATOR_TOKEN=$(printf '{"email":"%s","password":"%s"}' "$OWNER_EMAIL" "$OWNER_PASSWORD" \
  | curl -sk -X POST "$SITE_URL/auth/login" -H 'Content-Type: application/json' --data @- \
  | python3 -c 'import sys,json; print(json.load(sys.stdin)["access_token"])')
unset OWNER_PASSWORD OWNER_EMAIL
read -rp 'Check account email: ' CHECK_ACCOUNT_EMAIL; read -rs CHECK_ACCOUNT_PASSWORD   # 8-72 bytes, not the owner's
read -rs OWNER_DATABASE_URL                                                              # owner URL, not echoed
export CHECK_ACCOUNT_EMAIL CHECK_ACCOUNT_PASSWORD OWNER_DATABASE_URL
sudo --preserve-env=SITE_URL,SITE_VERIFY_TLS,OPERATOR_TOKEN,CHECK_ACCOUNT_EMAIL,CHECK_ACCOUNT_PASSWORD,OWNER_DATABASE_URL \
  podman run --rm --network host --env-file .env \
  -e SITE_URL -e SITE_VERIFY_TLS -e OPERATOR_TOKEN -e CHECK_ACCOUNT_EMAIL -e CHECK_ACCOUNT_PASSWORD -e OWNER_DATABASE_URL \
  <new image> sh -c 'APP_DATABASE_URL="$DATABASE_URL" uv run python scripts/post_deploy_check.py'
unset OPERATOR_TOKEN CHECK_ACCOUNT_EMAIL CHECK_ACCOUNT_PASSWORD OWNER_DATABASE_URL
```

(The login in the snippet breaks if the password contains `"` or `\`; use a password without them.) The eight checks:

1. `GET /health` returns 200.
2. A 7-character password is refused (422); the fixed check account signs up (201) or, after a 409, logs in.
3. The check account (a non-operator) gets 403 on `POST /monitoring/runs` and `GET /monitoring/runs/{id}` and 200 on the list; the owner's account gets 202 on `POST /monitoring/runs` (this starts one real run, so no second run is needed) and 200 on the list.
4. `POST /scholarships/match-url` with the metadata address returns 422 with an error that says `blocked`.
5. As `scholarship_app`, `CREATE TABLE zz_check` is refused (permission denied); nothing is created.
6. `GET /metrics` through Caddy returns 404.
7. **MANUAL:** trigger or wait for one alert for the owner's profile; the e-mail must reach the owner's inbox within 5 minutes (there is no test-alert command). Also confirm the two live monitored sources still fetch: read the owner's manual run from check 3 with `GET /monitoring/runs/{run_id}`.
8. `SELECT email FROM users WHERE is_operator;` returns exactly one row, the owner's. Zero rows (grant skipped) or more than one: FAIL.

### Rollback

Any FAIL, or a start-up problem: restore `.env.pre-010` over `.env`, retag the previous image with `sudo podman tag localhost/scholarship-ai-assistant_backend:pre-010 localhost/scholarship-ai-assistant_backend:latest`, and recreate the containers in the §10 step 3 order (no `--build`). The 010 migration is additive, so the previous code runs against the new schema; no downgrade is needed. Record the failing check and its cause in §13.

## 16. Deploy 003

Feature 003 (LLM quota governance and cheap monitoring), revision `b4e7a91c3d52`. Mirrors §15. **Owner-run.** No secret is typed in a command and none is written into this file; `<placeholders>` are filled in at the terminal. No `.env` change is required: every new setting is optional with a safe default (list in §17).

### Pre-flight (read-only)

1. **Branch and commit.** `cd <repo>; git fetch origin; git switch main; git pull --ff-only`; then `git branch --show-current` must print `main` and `git log -1 --oneline` must show the merged 003 commit.
2. **Rollback material.** `cp .env .env.pre-003`; note the running image id with `sudo podman images` and **tag it before building**: `sudo podman tag <current image id> localhost/scholarship-ai-assistant_backend:pre-003` (the build moves `:latest`; Rollback uses this tag).
3. **Current head.** Over the owner **direct** URL (§14), `alembic current` must print `a807daf8460e` (010's revision). Anything else: stop and tell the manager.
4. **Today's ledger is empty.** The new tables do not exist yet. After the migration (roll-out step 3) `SELECT count(*) FROM llm_budget_ledger;` must return 0.

### Roll-out

1. **Build, do not swap:** `sudo /usr/local/bin/podman-compose -f docker-compose.podman.yml build backend`. The running containers are untouched.
2. **Migrate as the owner**, passing the URL by variable name only (same commands as §15 step 3, with this image): `uv run alembic upgrade head`, then `uv run alembic current` must print `b4e7a91c3d52 (head)`. The revision is additive (four tables, three columns, no change to an existing column); it carries no GRANT.
3. **Re-run the role script** (§14) over the owner direct URL so the new tables are granted to `scholarship_app` (default privileges cover them; the printed flags must be unchanged).
4. **Recreate the containers** in the §10 step 3 order (stop and remove Caddy, then the backend, then `sudo /usr/local/bin/podman-compose -f docker-compose.podman.yml up -d`, no `--build`).
5. **Read the start-up log:** `sudo podman logs scholarship-ai-assistant_backend_1 | grep "scheduler configuration"`. It must show the tick interval, the cadence defaults, the per-source overrides and the budget settings (allowance, reserve, ladder offsets, backfill share, timezone), and the log must have **no** `owner-level rights` warning.
6. **Optional settings** (none required; set in `.env` only if you want to change a default): `LLM_GENERATION_DAILY_ALLOWANCE` (20), `LLM_EMBEDDING_DAILY_ALLOWANCE` (unset: counted, not limited), `LLM_USER_FACING_RESERVE` (8), `LLM_LADDER_OFFSET_BACKFILL` / `_MONITORING` / `_VALIDATION` (0 / 2 / 4), `LLM_BACKFILL_DAILY_SHARE` (6), `LLM_BUDGET_TIMEZONE` (America/Los_Angeles), `LLM_DEFAULT_PAUSE_SECONDS` (900), `LLM_UNAVAILABLE_RETRY_SECONDS` (60), `LLM_LEDGER_RETENTION_DAYS` (90), `LLM_GENERATION_MODEL` / `LLM_EMBEDDING_MODEL` (today's models), `CADENCE_*_MINUTES`, `FORCED_FULL_RECHECK_DAYS` (7), `UNEXTRACTABLE_BACKOFF_BASE_MINUTES` (60), `NOISE_*`, `RULES_ANOMALY_*`. Keep `MONITORING_INTERVAL_MINUTES` at 360 (§17).
7. **Do not re-seed production** (§17: the seed loader would reset EACEA `failing` to `active` and replace `extraction_rules` wholesale).
8. **Post-deploy checks** (below). Any FAIL: roll back.
9. **Record the results** in §13 (a "003 deployment record" next to the 010 one): deployed commit, the check results, rollback material.

### Post-deploy checks

`backend/scripts/post_deploy_check.py` now runs the 010 checks and these 003 checks, with the same environment variables as §15 (it prints none of their values):

1. `GET /health` returns 200.
2. The Alembic head equals the 003 revision `b4e7a91c3d52`.
3. As `scholarship_app`, `SELECT` and `UPDATE` succeed on `llm_budget_ledger`, `llm_budget_state` and `source_check_state` (inside a transaction that is rolled back), and `CREATE TABLE` is refused.
4. `GET /monitoring/budget` is 403 for the check account and 200 for the operator.
5. `GET /metrics` through Caddy is still 404.
6. A manual run as the operator, repeated: the second run must not extract again (it checks nothing, because nothing is due yet, or it reports `sources_skipped` above 0), and the ledger `allowed` total for today is never above the allowance.
7. **MANUAL:** the start-up log line `scheduler configuration` is present (roll-out step 5).

### Rollback

Any FAIL, or a start-up problem: restore `.env.pre-003` over `.env`, retag the previous image with `sudo podman tag localhost/scholarship-ai-assistant_backend:pre-003 localhost/scholarship-ai-assistant_backend:latest`, and recreate the containers in the §10 step 3 order (no `--build`). The 003 migration is additive and **safe to leave applied**: the previous code ignores the new tables and columns, so no downgrade is needed. Record the failing check and its cause in §13.

## 17. LLM budget, cadence and extraction rules (feature 003)

### What the budget does

Every provider request goes through one gate (`core/llm_gate.py`, `services/llm_budget.py`). The daily allowance (default 20 generation requests; embeddings are counted but not limited unless `LLM_EMBEDDING_DAILY_ALLOWANCE` is set) resets at midnight `LLM_BUDGET_TIMEZONE` (America/Los_Angeles, the provider's own day). Priority classes: `user_facing` (students; admitted until the allowance is spent), then `validation`, `monitoring`, `backfill` (background; each needs the remaining allowance to stay above the user-facing reserve plus its offset, so the last requests of the day are for students; backfill is also capped at 6 a day).

- **Refused background work is deferred, never failed:** the check is retried later, health and records are untouched, and the fetch log records `outcome='deferred'`.
- **A refused student request is a 503** with `Retry-After` (reason `daily_allowance_spent`). The same 503 covers a provider quota error, an outage, an unparseable reply and a missing key (§11).
- **Provider pause.** A 429 from the provider pauses every non-user-facing request until the provider's stated time; a daily-quota error pauses until the next budget-day boundary. While paused, students also get the 503 (no provider call is made). The ledger records a `discrepancy` when the provider says exhausted but the local count is below the allowance (another consumer shares the key, e.g. a laptop).
- **A failed budget store never takes the site down:** background work is deferred, and a student request goes through (and is counted).
- **Deferred classification.** When a refused or failed call leaves a new record's dimensions unknown, the record is stored as it is and queued in `classify_pending`; the scheduler tick drains the queue oldest first (10 a tick) under the `backfill` class and fills only dimensions that are still unknown. The queue size is in the budget view and `/metrics`.

### Reading the numbers

- **`GET /monitoring/budget`** (operator only, read only): today's allowance, reserve, used per class, remaining, deferred, denied, provider-exhausted, discrepancy and avoided counts, the pause, the queue size, and per source the interval in force, the last check, the next due time, the noisy flag and the rules-review flag.
- **`/metrics`** (§6; VM-internal): `llm_budget_allowance`, `llm_budget_used`, `llm_budget_remaining`, `llm_budget_reserve`, `llm_budget_events`, `llm_budget_seconds_to_reset`, `llm_provider_paused_until_timestamp`, `source_check_noisy`, `classify_pending_size`. They are read from the database at scrape time, so they survive restarts.
- **Logs.** `scheduler configuration` once at start-up (interval, cadence defaults, per-source overrides, budget settings). `monitoring tick` on every scheduler tick with `due`, `checked`, `skipped`, `deferred` and `idle`: an idle tick (nothing due, no candidate to validate) writes this line and **no** `monitoring_runs` row, so a quiet scheduler is distinguishable from a dead one. `monitoring run finished` now also carries `sources_skipped` and `sources_deferred`.

### Cadence

A source is due at `max(next_attempt_at, last_checked_at + interval)`. The interval is the per-source override (`extraction_rules.check_interval_minutes`, at least 15), else by `update_frequency` (weekly 1 day; monthly, quarterly, annual 7 days; undeclared 1 day), and never above half the freshness window. The tick only selects due sources, stalest first. A page that is unchanged (same normalised text) is recorded as an `unchanged` check with no LLM request; a forced full re-check runs every 7 days (or half the freshness window) so a link-only change is not missed. A provider failure sets `next_attempt_at`, so a changed page is not re-attempted on every tick.

Set a source's interval or rule set **only** with the audited command (it changes nothing else in the registry):
```
sudo podman exec scholarship-ai-assistant_backend_1 uv run python -m app.services.source_rules set \
  --domain <domain> --operator-email <operator email> --interval-minutes <n>
```
Enabling a rule set also needs `--rules-file`, `--fixture` and `--snapshot`, and is refused unless the parity check passes (`docs/SOURCES.md`, HEC section). `parity`, `diff` and `record-snapshot` are described in the command help; `record-snapshot` makes exactly one provider request and needs `--confirm`.

### The seed re-run hazard

**Never re-run the seed loader on production for this feature.** It replaces `extraction_rules` wholesale and would reset EACEA from `failing` to `active`. Use the `set` command above.

### MONITORING_INTERVAL_MINUTES

Cost no longer depends on the tick length: a tick only selects due sources and an idle tick makes no run and no provider request. Keep **360** on the VM until the first week of measurements (below); then decide whether to return it to 60 (T326, owner decision). A shorter tick only makes due sources get picked up sooner.

### Measurement (read-only SQL, run as the owner or `scholarship_app`)

SC-001, background requests a day (the ledger cannot tell an extraction from a classification, so read it next to the number of new candidates ingested that day, SC-014):
```sql
SELECT budget_day,
       sum(count) FILTER (WHERE event = 'allowed' AND priority_class <> 'user_facing') AS background_requests,
       sum(count) FILTER (WHERE event = 'allowed' AND priority_class = 'user_facing')  AS student_requests,
       sum(count) FILTER (WHERE event = 'avoided_unchanged') AS avoided_unchanged,
       sum(count) FILTER (WHERE event = 'avoided_rules')     AS avoided_rules,
       sum(count) FILTER (WHERE event IN ('deferred','denied')) AS refused
FROM llm_budget_ledger
WHERE request_type = 'generate' AND budget_day >= CURRENT_DATE - 7
GROUP BY budget_day ORDER BY budget_day;

SELECT date_trunc('day', retrieved_at) AS day, count(*) AS new_records
FROM scholarships WHERE retrieved_at > now() - interval '7 days' GROUP BY 1 ORDER BY 1;
```
SC-004, checks per source over 14 days, and that nothing went stale because of the schedule:
```sql
SELECT s.domain, s.update_frequency, count(DISTINCT l.monitoring_run_id) AS runs_with_a_check
FROM source_fetch_log l JOIN source_registry s ON s.id = l.source_id
WHERE l.started_at > now() - interval '14 days' AND l.monitoring_run_id IS NOT NULL
GROUP BY 1, 2 ORDER BY 1;

SELECT lifecycle_status, count(*) FROM scholarships GROUP BY 1 ORDER BY 1;
```
Record the results and the SC-007 observation in §13 after the first week; the decision on `MONITORING_INTERVAL_MINUTES` is yours (T326).


## 18. Deploy 004 with the script (decision R-3)

Feature 004 (trustworthy scholarship records). A production deploy is **one command from your Windows machine** instead of about 1.5 hours of manual steps. The script performs the existing section 16 procedure (the same pattern as sections 10, 14 and 15) as ten numbered steps and **changes none of it**. It stops at the **first** failed step, prints FAIL for it and the rollback instructions, and never continues. It makes the same choices the runbook makes: Caddy is removed before the backend, the recreate step has no rebuild, and the volumes are never touched.

Files: `scripts/deploy/deploy.ps1` (your machine) and `scripts/deploy/vm_deploy.sh` (runs on the VM; `deploy.ps1` pipes it to `bash -s` over ssh stdin, the section 16 pattern).

### The command

From the repository root on your machine (PowerShell 7):

```
./scripts/deploy/deploy.ps1 -SshTarget opc@<public ip> -SiteUrl https://<public ip> -InsecureTls
```

- **Rehearsal that changes nothing and asks for no secret:** add `-DryRun`. It prints the ten steps and their commands on the VM and runs none of them.
- The script asks for each secret with a masked prompt **on a line of its own** (so the paste problem in section 12 cannot occur): the owner **direct** database URL (the `-pooler`-free host, section 14), then for the post-deploy check the `scholarship_app` URL, the operator token and the check account e-mail and password. It shows only the **length** of the owner URL. The owner URL goes to the VM on ssh stdin as an `export` line, never in an argument; the VM script gives the migration container the variable **by name** (`-e MIGRATION_DATABASE_URL`) and gives `psql` its connection as `PG*` variables, so no URL is on any command line. Nothing secret is written to a file.
- `-InsecureTls` sets `SITE_VERIFY_TLS=0` for the check (Caddy `tls internal`, section 4). `-RepoDir` changes the directory on the VM (default `scholarship-ai-assistant`). `-NoPostCheck` skips the post-deploy check (not recommended).

**Before the first run on Windows.** `deploy.ps1` calls `ssh <target>` with no `-i` option. (1) `ssh` must resolve in the PowerShell 7 window (`Get-Command ssh`); if it does not, run `$env:Path = "C:\Windows\System32\OpenSSH;" + $env:Path` in that window. (2) The VM key is chosen by a `Host <public ip>` entry in `%USERPROFILE%\.ssh\config` with `User opc`, `IdentityFile "<path of the Oracle private key>"` and `IdentitiesOnly yes`; check it with `ssh opc@<public ip> "echo ssh-ok"`. (3) Run `-DryRun` first: it must end with `DRY RUN: nothing was executed.` and no error.

### The ten steps (each prints PASS or FAIL)

| # | Step | Section 16 |
|---|---|---|
| 1 | `git fetch`, `git switch main`, `git pull --ff-only`; the branch must be `main`; prints the commit | Pre-flight 1 |
| 2 | `cp .env .env.pre-004` (mode 600); tag the running image `localhost/scholarship-ai-assistant_backend:pre-004` **before** the build | Pre-flight 2 |
| 3 | `alembic current` over the owner URL in a throwaway container of the **old** image must print `b4e7a91c3d52` (003's head) | Pre-flight 3 |
| 4 | `podman-compose ... build backend` (no swap: the running containers are untouched) | Roll-out 1 |
| 5 | Migrate as the owner: `alembic upgrade head` in a throwaway container of the new image | Roll-out 2 |
| 6 | `alembic current` must equal `alembic heads` of the new image | Roll-out 2 |
| 7 | Re-run `backend/scripts/db/create_app_role.sql` (`migration_role=neondb_owner`, `skip_password=1`); the printed flags must be login `t` and every other flag `f`, and `can_create_in_public` `f` | Roll-out 3, section 14 |
| 8 | Stop and remove Caddy, then the backend, then `podman-compose ... up -d` (no rebuild; never `down -v`) | Roll-out 4, section 10 step 3 |
| 9 | `curl http://127.0.0.1:8000/health` until it returns ok | Roll-out 4 |
| 10 | The start-up log must contain `scheduler configuration` and must not contain `owner-level rights` | Roll-out 5 |

After the ten steps `deploy.ps1` runs `backend/scripts/post_deploy_check.py` with your secrets as process environment variables and removes them afterwards. Checks 7 (alert e-mail) and 13 (start-up line) are manual, as in section 16. Record the result in section 13.

**Optional settings.** None are required. Section 16 step 6 and section 17 list the optional 003 settings; 004 adds its own only in a later batch and documents them here when it does.

### The one rollback constraint

The 004 migration changes existing rows (every `verified` record becomes `listed`). **The previous code cannot read a `listed` status.** So to roll back after step 5 has passed, run `alembic downgrade -1` as the owner **first** (it restores the old status values from a side table), and only then restore `.env.pre-004`, retag the previous image and recreate the containers. Steps 5 to 8 therefore run back to back; do not leave the system between the migration and the container recreation.

### When a step fails

The script prints, in this order: the failing step with the last lines of its output (any database URL replaced by `<redacted>`), `STOPPED at step N: no later step was run`, and the rollback instructions (they are written for the step that failed: before step 5 nothing in the database changed and the running containers are untouched, so usually there is nothing to undo). Do not re-run the script from the top after a step 5 or later failure without reading the instructions. Record the failing step and its cause in section 13, and tell the manager.

### How the scripts are tested

`shellcheck`, `bash -n` and a PowerShell parse run in CI, and the tests run the VM script against **stub** commands only: the dry run executes nothing, each of the ten steps failing in turn stops the run with no later command executed, and the script text contains no `down -v`, no rebuild after the build step and no secret on a command line. Nothing in CI touches a VM or a database. A regression test also feeds the script the way Windows PowerShell pipes it (the export line, the script, then a trailing CRLF) and requires exit status 0, because the 2026-12-07 owner dry run found that trailing CR (fixed by the explicit `exit` on the script's last line, T590).
