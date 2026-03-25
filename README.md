# Crypto Trader Control Center

[![Python](https://img.shields.io/badge/python-3.9%2B-3776AB)](https://www.python.org/)
[![License: MIT](https://img.shields.io/badge/license-MIT-green.svg)](LICENSE)
[![Repo](https://img.shields.io/badge/github-crypto--trader--control--center-181717?logo=github)](https://github.com/jcalle04/crypto-trader-control-center)

AB testing lab for automated crypto trading strategies:
- `paper` module (hybrid: technical + news + copy signals)
- `copy_paper` module (copy-only)
- Live visual dashboard with mobile-friendly layout
- Persistent local storage (`SQLite`) for auditability

## Why this project
This repo is built to run realistic **dry-run trading experiments** and compare strategy modules side-by-side before going live.

## Core features
- Automated market ingestion with `ccxt`
- Real-time news context (RSS + Fear & Greed)
- Copy-trading signal layer (public top-trader ratio)
- Risk controls (drawdown, exposure, open positions, kill switch)
- AB runner (`paper-vs-copy`) for performance comparison
- Streamlit dashboard with:
  - desktop and mobile layouts
  - equity curves (per module + head-to-head)
  - fills/positions/news/copy signals

## Tech stack
- Python 3.9+
- `ccxt`, `pandas`, `plotly`, `streamlit`, `typer`
- Storage: SQLite (`state/trading.db`)

## Quick start (local)
```bash
cd /Users/mac-m4/Github/crypto-trader-bot
cp .env.example .env
make install

# Run AB test (7 days)
ctb paper-vs-copy --days 7 --poll-seconds 30

# Run dashboard
streamlit run streamlit_app.py --server.port 8510
```

Open:
- `http://127.0.0.1:8510`

## Main commands
```bash
ctb backtest
ctb walk-forward
ctb paper
ctb copy-paper
ctb paper-vs-copy --days 7 --poll-seconds 30
ctb news
ctb copy
```

## Cloud hosting (no Mac needed)
This project is prepared for Docker deployment with a public URL.

Key files:
- `Dockerfile`
- `scripts/start_cloud.sh`
- `deploy/render.yaml`
- `deploy/free-hosting.md`

### Render flow
1. Push this repo to GitHub.
2. In Render: **New Web Service**.
3. Select this repo and use Docker.
4. Environment variables:
   - `APP_MODE=combined`
   - `POLL_SECONDS=30`
   - `AB_DAYS=3650`
5. Deploy and open the generated URL.

## Data model
`state/trading.db` tables include:
- `fills`
- `equity_snapshots`
- `current_positions`
- `news_items`
- `news_asset_impacts`
- `copy_signals`

## Safety notice
This is an experimental system. It can lose money in live trading.
Always validate in paper mode first.

## License
MIT — see `LICENSE`.
