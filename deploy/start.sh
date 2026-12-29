#!/usr/bin/env bash
set -euo pipefail

# Run the migrations once before either process can use the database.
alembic upgrade head

# One small web service hosts both processes on the free plan.
celery -A app.core.celery_app:celery_app worker \
  --pool=solo --concurrency=1 --without-gossip --without-mingle --loglevel=INFO &
worker=$!
uvicorn app.main:app --host 0.0.0.0 --port "${PORT:-8000}" --no-access-log &
api=$!

shutdown() {
  trap - TERM INT
  kill -TERM "$api" "$worker" 2>/dev/null || true
  wait "$api" || true
  wait "$worker" || true
}
trap 'shutdown; exit 0' TERM INT

# If either process exits, stop its sibling so the host can restart both.
status=0
wait -n "$api" "$worker" || status=$?
shutdown
if (( status == 0 )); then status=1; fi
exit "$status"
