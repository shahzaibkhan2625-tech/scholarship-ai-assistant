#!/usr/bin/env bash
# shellcheck disable=SC2317,SC2329  # the step functions are called by name ("step_$1"); after the final exit, shellcheck 0.9/0.10 report SC2317 and 0.11 reports SC2329 for them
# One-shot production deploy of feature 004 (decision R-3). Runs ON THE VM, from the repository root, normally started
# from the owner's machine by scripts/deploy/deploy.ps1 (which pipes this file to `bash -s` over ssh).
#
# It performs docs/operations-hardening.md section 16 ("Deploy 003", the same procedure as sections 10, 14 and 15) as
# ten numbered steps and changes none of it: pull, back up, tag the previous image, build without swapping, migrate as
# the owner in a throwaway container, re-run the role script, recreate the containers (Caddy, then the backend, never
# with a rebuild and never with `down` plus a volume flag), wait for /health, read the start-up log. It stops at the
# FIRST failed step, prints FAIL for it and the rollback instructions, and never continues.
#
# Secrets: the owner direct database URL arrives only in the environment variable OWNER_DATABASE_URL (deploy.ps1
# exports it on stdin ahead of this file). It is never an argument, never echoed, and never written to a file. The
# migration container gets it by NAME (`-e MIGRATION_DATABASE_URL`, runbook section 15 step 3); psql gets its parts as
# PG* variables, so no URL appears on any command line.
#
# Usage:   OWNER_DATABASE_URL=... bash vm_deploy.sh        deploy
#          bash vm_deploy.sh --dry-run                      print the ten steps, execute nothing, need no secret
# Test and CI overrides (all optional): REPO_DIR, COMPOSE_BIN, PYTHON_BIN, OLD_HEAD, MIGRATION_ROLE, HEALTH_TRIES,
# HEALTH_SLEEP.
set -euo pipefail

TOTAL=10
IMAGE="localhost/scholarship-ai-assistant_backend"
BACKEND="scholarship-ai-assistant_backend_1"
CADDY="scholarship-ai-assistant_caddy_1"
COMPOSE_FILE="docker-compose.podman.yml"
WORK=""

usage() {
  echo "usage: OWNER_DATABASE_URL=... bash vm_deploy.sh [--dry-run]"
}

redact() {
  sed -E 's#(postgres(ql)?(\+[A-Za-z0-9]+)?://)[^[:space:]]+#\1<redacted>#g'
}

# The migration container receives the owner URL by name only (runbook section 15 step 3).
alembic_in_image() {
  local tag="$1"
  shift
  MIGRATION_DATABASE_URL="$OWNER_DATABASE_URL" sudo --preserve-env=MIGRATION_DATABASE_URL \
    podman run --rm --env-file .env -e MIGRATION_DATABASE_URL "${IMAGE}:${tag}" uv run alembic "$@"
}

rollback_instructions() {
  local failed="$1"
  echo
  echo "ROLLBACK (on the VM, from the repository root; runbook section 16 Rollback and section 18):"
  if [ "$failed" -le 4 ]; then
    echo "  The database was not changed (the migration is step 5) and the running containers are untouched"
    echo "  (they are replaced in step 8), so there is normally nothing to undo. Only if you want the files back:"
  else
    echo "  Step 5 has run. The previous code cannot read the new 'listed' status, so a rollback to the previous"
    echo "  image needs the database migrated back FIRST:"
  fi
  echo "  1. If step 5 passed, downgrade as the owner (the URL is typed at the prompt, never on a command line):"
  echo "       read -rs MIGRATION_DATABASE_URL; export MIGRATION_DATABASE_URL"
  echo "       sudo --preserve-env=MIGRATION_DATABASE_URL podman run --rm --env-file .env -e MIGRATION_DATABASE_URL ${IMAGE}:latest uv run alembic downgrade -1"
  echo "       unset MIGRATION_DATABASE_URL"
  echo "  2. cp .env.pre-004 .env"
  echo "  3. sudo podman tag ${IMAGE}:pre-004 ${IMAGE}:latest"
  echo "  4. sudo podman stop ${CADDY}; sudo podman rm ${CADDY}"
  echo "     sudo podman stop ${BACKEND}; sudo podman rm ${BACKEND}"
  echo "     sudo ${COMPOSE_BIN:-/usr/local/bin/podman-compose} -f ${COMPOSE_FILE} up -d    (no rebuild; never down with a volume flag)"
  echo "  Then record the failing step and its cause in the runbook section 13."
}

# ---- the ten steps -------------------------------------------------------------------------------------------------------
# Each step runs in a subshell with `set -e`, so the first failing command fails the step.

step_1() {
  git fetch origin
  git switch main
  git pull --ff-only
  local branch
  branch=$(git branch --show-current)
  if [ "$branch" != "main" ]; then
    echo "the branch is '$branch', not main"
    return 1
  fi
  git log -1 --oneline
}

step_2() {
  (umask 077 && cp .env .env.pre-004)
  chmod 600 .env.pre-004
  local image_id
  image_id=$(sudo podman images -q "${IMAGE}:latest" | head -n 1)
  if [ -z "$image_id" ]; then
    echo "no running backend image found to tag"
    return 1
  fi
  sudo podman tag "$image_id" "${IMAGE}:pre-004"
  echo "tagged ${IMAGE}:pre-004"
}

step_3() {
  local out
  out=$(alembic_in_image pre-004 current)
  echo "$out"
  if ! printf '%s\n' "$out" | grep -q "^${OLD_HEAD}"; then
    echo "the database is not at the expected 003 head ${OLD_HEAD}; stop and tell the manager"
    return 1
  fi
}

step_4() {
  sudo "$COMPOSE_BIN" -f "$COMPOSE_FILE" build backend
}

step_5() {
  alembic_in_image latest upgrade head
}

step_6() {
  local current heads current_id head_id
  current=$(alembic_in_image latest current)
  heads=$(alembic_in_image latest heads)
  current_id=$(printf '%s\n' "$current" | grep -Eo '^[0-9a-f]{8,}' | tail -n 1 || true)
  head_id=$(printf '%s\n' "$heads" | grep -Eo '^[0-9a-f]{8,}' | tail -n 1 || true)
  echo "current: ${current_id:-none}  head: ${head_id:-none}"
  if [ -z "$current_id" ] || [ "$current_id" != "$head_id" ]; then
    echo "the database is not at the head of the new image"
    return 1
  fi
}

# Split the owner URL into libpq variables so psql needs no connection string on its command line.
owner_pg_env() {
  "$PYTHON_BIN" -c '
import os
import shlex
from urllib.parse import parse_qs, unquote, urlparse

url = urlparse(os.environ["OWNER_DATABASE_URL"])
query = parse_qs(url.query)
pairs = {
    "PGHOST": url.hostname or "",
    "PGPORT": str(url.port or 5432),
    "PGUSER": unquote(url.username or ""),
    "PGPASSWORD": unquote(url.password or ""),
    "PGDATABASE": url.path.lstrip("/"),
}
if "sslmode" in query:
    pairs["PGSSLMODE"] = query["sslmode"][0]
if "channel_binding" in query:
    pairs["PGCHANNELBINDING"] = query["channel_binding"][0]
for name, value in pairs.items():
    print("export %s=%s" % (name, shlex.quote(value)))
'
}

step_7() {
  local exports out
  exports=$(owner_pg_env)
  eval "$exports"
  out=$(psql -X -v ON_ERROR_STOP=1 -v "migration_role=${MIGRATION_ROLE}" -v skip_password=1 -f backend/scripts/db/create_app_role.sql)
  echo "$out"
  if ! printf '%s\n' "$out" | grep -Eq '^ *t *\| *f *\| *f *\| *f *\| *f *$'; then
    echo "the printed role flags are not login=t and every other flag f"
    return 1
  fi
  local can_create
  can_create=$(printf '%s\n' "$out" | awk '/can_create_in_public/ {seen=1; next} seen && /^ *[tf] *$/ {print $1; exit}')
  if [ "$can_create" != "f" ]; then
    echo "can_create_in_public is '${can_create:-unknown}', expected f"
    return 1
  fi
}

step_8() {
  sudo podman stop "$CADDY"
  sudo podman rm "$CADDY"
  sudo podman stop "$BACKEND"
  sudo podman rm "$BACKEND"
  sudo "$COMPOSE_BIN" -f "$COMPOSE_FILE" up -d
}

step_9() {
  local tries="${HEALTH_TRIES:-30}" attempt=0 out
  while [ "$attempt" -lt "$tries" ]; do
    if out=$(curl -fsS http://127.0.0.1:8000/health) && printf '%s\n' "$out" | grep -q '"status": *"ok"'; then
      echo "$out"
      return 0
    fi
    attempt=$((attempt + 1))
    sleep "${HEALTH_SLEEP:-3}"
  done
  echo "/health did not return ok after ${tries} tries"
  return 1
}

step_10() {
  local logs
  logs=$(sudo podman logs "$BACKEND" 2>&1)
  if ! printf '%s\n' "$logs" | grep -q 'scheduler configuration'; then
    echo "the start-up log has no 'scheduler configuration' line"
    return 1
  fi
  if printf '%s\n' "$logs" | grep -q 'owner-level rights'; then
    echo "the start-up log warns 'database credentials have owner-level rights': the backend is connected as an owner-level role"
    return 1
  fi
  printf '%s\n' "$logs" | grep 'scheduler configuration' | tail -n 1
}

STEP_NAMES=(
  "Pre-flight: pull main"
  "Back up .env and tag the running image"
  "Check the database is at the 003 head"
  "Build the new image (no swap)"
  "Migrate as the owner"
  "Check the database is at the new head"
  "Re-run the role script"
  "Recreate the containers (Caddy, then backend)"
  "Wait for /health"
  "Read the start-up log"
)

print_dry_run_commands() {
  case "$1" in
    1) echo "    git fetch origin; git switch main; git pull --ff-only; git branch --show-current (must print main); git log -1 --oneline" ;;
    2) echo "    cp .env .env.pre-004 (mode 600); sudo podman tag <running backend image id> ${IMAGE}:pre-004" ;;
    3) echo "    sudo --preserve-env=MIGRATION_DATABASE_URL podman run --rm --env-file .env -e MIGRATION_DATABASE_URL ${IMAGE}:pre-004 uv run alembic current   (must print ${OLD_HEAD}; owner URL hidden)" ;;
    4) echo "    sudo ${COMPOSE_BIN} -f ${COMPOSE_FILE} build backend   (the running containers are untouched)" ;;
    5) echo "    sudo --preserve-env=MIGRATION_DATABASE_URL podman run --rm --env-file .env -e MIGRATION_DATABASE_URL ${IMAGE}:latest uv run alembic upgrade head   (as the owner; owner URL hidden)" ;;
    6) echo "    the same container: alembic current must equal alembic heads" ;;
    7) echo "    psql -X -v ON_ERROR_STOP=1 -v migration_role=${MIGRATION_ROLE} -v skip_password=1 -f backend/scripts/db/create_app_role.sql   (connection from PG* variables; flags must be login=t, all others f)" ;;
    8) echo "    sudo podman stop/rm ${CADDY}; sudo podman stop/rm ${BACKEND}; sudo ${COMPOSE_BIN} -f ${COMPOSE_FILE} up -d   (no rebuild, never down with a volume flag)" ;;
    9) echo "    curl -fsS http://127.0.0.1:8000/health until it returns ok (at most ${HEALTH_TRIES:-30} tries)" ;;
    10) echo "    sudo podman logs ${BACKEND}: must contain 'scheduler configuration' and must not contain 'owner-level rights'" ;;
  esac
}

run_step() {
  local number="$1" name="$2" fn="step_$1" result="PASS" status=0
  set +e
  (
    set -e
    "$fn"
  ) >"$WORK/step.log" 2>&1
  status=$?
  set -e
  if [ "$status" -ne 0 ]; then
    result="FAIL"
  fi
  printf '[%d/%d] %s ... %s\n' "$number" "$TOTAL" "$name" "$result"
  if [ "$result" = "PASS" ]; then
    redact <"$WORK/step.log" | tail -n 8 | sed 's/^/    /'
    return 0
  fi
  echo "    exit status ${status}; last output of the step (secrets redacted):"
  redact <"$WORK/step.log" | tail -n 15 | sed 's/^/    /'
  echo
  echo "STOPPED at step ${number}: no later step was run."
  rollback_instructions "$number"
  return 1
}

main() {
  local dry_run=0 arg number
  for arg in "$@"; do
    case "$arg" in
      --dry-run) dry_run=1 ;;
      -h | --help)
        usage
        return 0
        ;;
      *)
        echo "unknown argument: $arg" >&2
        usage >&2
        return 2
        ;;
    esac
  done

  cd "${REPO_DIR:-.}"
  COMPOSE_BIN="${COMPOSE_BIN:-/usr/local/bin/podman-compose}"
  PYTHON_BIN="${PYTHON_BIN:-python3}"
  OLD_HEAD="${OLD_HEAD:-b4e7a91c3d52}"
  MIGRATION_ROLE="${MIGRATION_ROLE:-neondb_owner}"

  if [ "$dry_run" -eq 1 ]; then
    echo "DRY RUN: the ten steps of the 004 deploy; nothing is executed and no secret is read."
    for number in 1 2 3 4 5 6 7 8 9 10; do
      printf '[%d/%d] %s\n' "$number" "$TOTAL" "${STEP_NAMES[$((number - 1))]}"
      print_dry_run_commands "$number"
    done
    echo "DRY RUN: nothing was executed."
    return 0
  fi

  if [ -z "${OWNER_DATABASE_URL:-}" ]; then
    echo "OWNER_DATABASE_URL is not set: deploy.ps1 exports it on stdin; nothing was run." >&2
    return 2
  fi
  export OWNER_DATABASE_URL

  WORK=$(mktemp -d)
  trap 'rm -rf "$WORK"; unset OWNER_DATABASE_URL' EXIT

  for number in 1 2 3 4 5 6 7 8 9 10; do
    # Not `run_step ... || return 1`: inside an `||` list bash ignores `set -e` in every step, so a failing command
    # would no longer fail its step. A plain call lets run_step's `return 1` stop the whole run (errexit).
    run_step "$number" "${STEP_NAMES[$((number - 1))]}"
  done
  echo
  echo "ALL ${TOTAL} STEPS PASSED. Next: post_deploy_check.py (deploy.ps1 runs it), then record the deployment in runbook section 13."
}

# Exit here: deploy.ps1 pipes this script from Windows PowerShell, which appends "\r\n" after the last line;
# without this exit, bash -s would run that stray "\r" as a command and fail with status 127 after a good run.
main "$@" </dev/null; exit $?
