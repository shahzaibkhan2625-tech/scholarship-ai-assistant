#!/usr/bin/env bash
# Generic command stub for the deploy-script tests (004 T486-T488). The test copies this file under the name of every
# command the script calls (git, podman, sudo, curl, psql, ...) into one directory that comes first on PATH.
# It records the command line, never a secret: only the NAMES and presence of secret-bearing environment variables.
#
# Controls (environment):
#   STUB_LOG          file the command lines are appended to
#   STUB_FAIL         extended regex; a command line that matches it exits 1
#   STUB_OLD_HEAD     alembic revision printed by `alembic current` on the pre-004 image (default b4e7a91c3d52)
#   STUB_NEW_HEAD     revision printed by `alembic heads` and by `alembic current` on the new image
#   STUB_CURRENT_NEW  overrides what `alembic current` prints on the new image (to simulate a head mismatch)
#   STUB_PSQL_OUT     text printed by psql (the role script's verification rows)
#   STUB_LOGS_OUT     text printed by `podman logs`
name=$(basename "$0")
name=${name%.sh}
line="$name $*"
printf '%s\n' "$line" >> "$STUB_LOG"

if [[ -n "${STUB_FAIL:-}" && "$line" =~ $STUB_FAIL ]]; then
  echo "stub failure: $name" >&2
  exit 1
fi

yesno() { if [[ -n "${!1:-}" ]]; then echo yes; else echo no; fi; }

case "$name" in
  sudo)
    while [[ "${1:-}" == --* ]]; do shift; done
    exec "$@"
    ;;
  git)
    case "$*" in
      "branch --show-current") echo main ;;
      "log -1 --oneline") echo "abc1234 stub commit" ;;
    esac
    ;;
  podman)
    case "$*" in
      images*) echo "0123456789ab" ;;
      "run "*)
        printf 'env MIGRATION_DATABASE_URL set=%s\n' "$(yesno MIGRATION_DATABASE_URL)" >> "$STUB_LOG"
        case "$*" in
          *"alembic current"*)
            if [[ "$*" == *pre-004* ]]; then
              echo "${STUB_OLD_HEAD:-b4e7a91c3d52} (head)"
            else
              echo "${STUB_CURRENT_NEW:-${STUB_NEW_HEAD:-c0ffee004004}} (head)"
            fi
            ;;
          *"alembic heads"*) echo "${STUB_NEW_HEAD:-c0ffee004004} (head)" ;;
        esac
        ;;
      logs*) printf '%s\n' "${STUB_LOGS_OUT:-INFO scheduler configuration tick=360}" ;;
    esac
    ;;
  curl) echo '{"status":"ok"}' ;;
  psql)
    printf 'env PGPASSWORD set=%s PGHOST=%s\n' "$(yesno PGPASSWORD)" "${PGHOST:-}" >> "$STUB_LOG"
    printf '%s\n' "${STUB_PSQL_OUT:-}"
    ;;
esac
exit 0
