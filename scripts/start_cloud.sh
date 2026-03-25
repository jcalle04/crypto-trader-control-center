#!/usr/bin/env bash
set -euo pipefail

cd /app

APP_MODE="${APP_MODE:-combined}"
POLL_SECONDS="${POLL_SECONDS:-30}"
AB_DAYS="${AB_DAYS:-3650}"
PORT="${PORT:-8501}"

if [[ "$APP_MODE" == "combined" ]]; then
  echo "[start_cloud] starting AB worker in background..."
  ctb paper-vs-copy --days "$AB_DAYS" --poll-seconds "$POLL_SECONDS" > /app/state/paper_vs_copy.log 2>&1 &
  echo "[start_cloud] starting dashboard on port $PORT..."
  exec streamlit run streamlit_app.py --server.port "$PORT" --server.address 0.0.0.0 --server.headless true --browser.gatherUsageStats false
elif [[ "$APP_MODE" == "worker" ]]; then
  echo "[start_cloud] worker-only mode"
  exec ctb paper-vs-copy --days "$AB_DAYS" --poll-seconds "$POLL_SECONDS"
elif [[ "$APP_MODE" == "dashboard" ]]; then
  echo "[start_cloud] dashboard-only mode"
  exec streamlit run streamlit_app.py --server.port "$PORT" --server.address 0.0.0.0 --server.headless true --browser.gatherUsageStats false
else
  echo "Unknown APP_MODE=$APP_MODE"
  exit 1
fi
