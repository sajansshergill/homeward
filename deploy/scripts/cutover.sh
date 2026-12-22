#!/usr/bin/env bash
# Cutover gate for the Homeward migration.
#
# Refuses to run unless every domain (travelers, bookings, payments, feedback)
# is SIGNED_OFF by a named approver in homeward.recon.migration_signoff.
#
# Usage:
#   deploy/scripts/cutover.sh                 # check the gate and perform cutover
#   deploy/scripts/cutover.sh --check         # only check the gate
#   deploy/scripts/cutover.sh --rollback      # point consumers back to legacy systems
#
# Status source, in order:
#   1. SIGNOFF_FILE: a JSON Lines export of migration_signoff (local runs use
#      warehouse/recon/migration_signoff/data.jsonl)
#   2. Databricks SQL warehouse, using DATABRICKS_HOST, DATABRICKS_TOKEN and
#      DATABRICKS_WAREHOUSE_ID
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "$ROOT"

if [[ -f .env ]]; then
  set -a
  # shellcheck disable=SC1091
  source .env
  set +a
fi

CATALOG="${HOMEWARD_CATALOG:-${DATABRICKS_CATALOG:-homeward}}"
DOMAINS=(travelers bookings payments feedback)
STATE_FILE="${CUTOVER_STATE_FILE:-$ROOT/.cutover-state}"
MODE="cutover"

for arg in "$@"; do
  case "$arg" in
    --check) MODE="check" ;;
    --rollback) MODE="rollback" ;;
    -h|--help) sed -n '2,17p' "$0"; exit 0 ;;
    *) echo "Unknown argument: $arg" >&2; exit 2 ;;
  esac
done

log() { printf '%s %s\n' "$(date -u +%Y-%m-%dT%H:%M:%SZ)" "$*"; }

fetch_status_from_file() {
  local file="$1"
  python3 - "$file" <<'PY'
import json, sys
rows = {}
with open(sys.argv[1], encoding="utf-8") as fh:
    text = fh.read().strip()
if text.startswith("["):
    data = json.loads(text)
else:
    data = [json.loads(line) for line in text.splitlines() if line.strip()]
for row in data:
    rows[row.get("domain")] = row
for domain, row in sorted(rows.items()):
    print("\t".join([str(domain), str(row.get("status") or ""), str(row.get("approved_by") or "")]))
PY
}

fetch_status_from_databricks() {
  : "${DATABRICKS_HOST:?DATABRICKS_HOST is required}"
  : "${DATABRICKS_TOKEN:?DATABRICKS_TOKEN is required}"
  : "${DATABRICKS_WAREHOUSE_ID:?DATABRICKS_WAREHOUSE_ID is required}"
  local host="${DATABRICKS_HOST%/}"
  local statement="SELECT domain, status, coalesce(approved_by, '') FROM ${CATALOG}.recon.migration_signoff"
  local payload
  payload=$(python3 -c 'import json,sys; print(json.dumps({"warehouse_id": sys.argv[1], "statement": sys.argv[2], "wait_timeout": "50s", "format": "JSON_ARRAY", "disposition": "INLINE"}))' "$DATABRICKS_WAREHOUSE_ID" "$statement")
  curl -fsS -X POST "$host/api/2.0/sql/statements" \
    -H "Authorization: Bearer ${DATABRICKS_TOKEN}" \
    -H "Content-Type: application/json" \
    -d "$payload" |
  python3 -c '
import json, sys
body = json.load(sys.stdin)
state = body.get("status", {}).get("state")
if state != "SUCCEEDED":
    sys.stderr.write(f"Sign-off query did not succeed: {state}\n")
    sys.exit(1)
for domain, status, approver in body.get("result", {}).get("data_array", []) or []:
    print("\t".join([domain or "", status or "", approver or ""]))
'
}

load_status() {
  local file="${SIGNOFF_FILE:-}"
  if [[ -z "$file" && -f "$ROOT/warehouse/recon/migration_signoff/data.jsonl" && -z "${DATABRICKS_TOKEN:-}" ]]; then
    file="$ROOT/warehouse/recon/migration_signoff/data.jsonl"
  fi
  if [[ -n "$file" ]]; then
    if [[ ! -f "$file" ]]; then
      echo "Sign-off file not found: $file" >&2
      return 1
    fi
    fetch_status_from_file "$file"
  else
    fetch_status_from_databricks
  fi
}

if [[ "$MODE" == "rollback" ]]; then
  log "ROLLBACK: routing consumers back to the legacy Oracle, SQL Server and PostgreSQL systems"
  printf 'legacy\t%s\n' "$(date -u +%Y-%m-%dT%H:%M:%SZ)" > "$STATE_FILE"
  log "Rollback recorded in $STATE_FILE. Legacy systems remain the system of record."
  exit 0
fi

log "Checking migration sign-off in ${CATALOG}.recon.migration_signoff"
if ! STATUS="$(load_status)"; then
  log "CUTOVER BLOCKED: could not read the sign-off status"
  exit 1
fi

blocked=0
printf '%-12s %-14s %s\n' "DOMAIN" "STATUS" "APPROVED BY"
for domain in "${DOMAINS[@]}"; do
  line="$(printf '%s\n' "$STATUS" | awk -F'\t' -v d="$domain" '$1 == d { print; exit }')"
  status="$(printf '%s' "$line" | awk -F'\t' '{ print $2 }')"
  approver="$(printf '%s' "$line" | awk -F'\t' '{ print $3 }')"
  printf '%-12s %-14s %s\n' "$domain" "${status:-MISSING}" "${approver:--}"
  if [[ "$status" != "SIGNED_OFF" || -z "${approver// /}" ]]; then
    blocked=1
  fi
done

if [[ "$blocked" -ne 0 ]]; then
  log "CUTOVER BLOCKED: every domain must be SIGNED_OFF by a named approver."
  exit 1
fi

log "All domains are SIGNED_OFF."
if [[ "$MODE" == "check" ]]; then
  exit 0
fi

log "CUTOVER: switching consumers to the ${CATALOG} lakehouse and freezing writes to legacy systems"
printf 'lakehouse\t%s\n' "$(date -u +%Y-%m-%dT%H:%M:%SZ)" > "$STATE_FILE"
log "Cutover recorded in $STATE_FILE. Follow docs/cutover-runbook.md for post-cutover checks."
