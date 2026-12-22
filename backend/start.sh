#!/usr/bin/env bash
# Start the Craft Connect backend for local development.
set -euo pipefail
cd "$(dirname "$0")"
exec python -m uvicorn main:app --reload --host 127.0.0.1 --port 8000
