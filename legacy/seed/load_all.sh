#!/usr/bin/env bash
# Creates the legacy schemas and loads deterministic synthetic data.
# Usage: bash legacy/seed/load_all.sh   (reads settings from .env)
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "$ROOT"

echo "==> Waiting for databases"
python legacy/seed/apply_ddl.py --wait

echo "==> Applying DDL (drops and recreates every legacy object)"
python legacy/seed/apply_ddl.py

echo "==> Generating and loading synthetic data (SEED_SCALE=${SEED_SCALE:-0.02})"
python legacy/seed/generate_synthetic_data.py --scale "${SEED_SCALE:-0.02}" --partner-out landing/partner

echo "==> Done"