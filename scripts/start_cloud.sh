#!/usr/bin/env bash
set -euo pipefail

cd /app

APP_MODE="${APP_MODE:-combined}"
POLL_SECONDS="${POLL_SECONDS:-30}"
AB_DAYS="${AB_DAYS:-3650}"
PORT="${PORT:-8501}"

mkdir -p /app/state

# Normalize common typo variants from env setup UIs.
MODE_NORMALIZED="$(echo "$APP_MODE" | tr '[:upper:]' '[:lower:]')"
case "$MODE_NORMALIZED" in
  combiend|combiend)
    MODE_NORMALIZED="combined"
    ;;
esac

if [[ "$MODE_NORMALIZED" == "combined" ]]; then
  echo "[start_cloud] starting AB worker in background..."
  ctb paper-vs-copy --days "$AB_DAYS" --poll-seconds "$POLL_SECONDS" > /app/state/paper_vs_copy.log 2>&1 &
  echo "[start_cloud] starting dashboard on port $PORT..."
  exec streamlit run streamlit_app.py --server.port "$PORT" --server.address 0.0.0.0 --server.headless true --browser.gatherUsageStats false
elif [[ "$MODE_NORMALIZED" == "worker" ]]; then
  echo "[start_cloud] worker-only mode"
  exec ctb paper-vs-copy --days "$AB_DAYS" --poll-seconds "$POLL_SECONDS"
elif [[ "$MODE_NORMALIZED" == "dashboard" ]]; then
  echo "[start_cloud] dashboard-only mode"
  exec streamlit run streamlit_app.py --server.port "$PORT" --server.address 0.0.0.0 --server.headless true --browser.gatherUsageStats false
else
  echo "Unknown APP_MODE=$APP_MODE (accepted: combined, worker, dashboard)"
  exit 1
fi
