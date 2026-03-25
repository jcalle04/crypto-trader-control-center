# Free Hosting + Public URL (No Mac Needed)

## What this gives you
- Public URL to the Streamlit dashboard.
- AB test worker running without your Mac being on.

## Important reality of free tiers
- Most free tiers can sleep, restart, or have limited CPU hours.
- For a strict 24/7 week with guaranteed persistence, free-only is hard.
- This setup is the closest free practical option for testing.

## Option A: Render (easy)
1. Push this project to GitHub.
2. In Render, choose **Blueprint** and connect the repo.
3. Select file `deploy/render.yaml`.
4. Deploy services.
5. Open the generated public URL of `crypto-trader-bot-dashboard`.

Notes:
- `APP_MODE=combined` runs worker + dashboard in one web service.
- If your free plan sleeps, the bot pauses while sleeping.

## Option B: Koyeb (single service)
1. Push project to GitHub.
2. Create Koyeb Web Service from repo.
3. Build with Dockerfile at project root.
4. Set env vars:
   - `APP_MODE=combined`
   - `POLL_SECONDS=30`
   - `AB_DAYS=3650`
5. Deploy and open the public URL.

## Recommended persistence upgrade (still low-cost)
- Move from SQLite local file to managed Postgres (Neon/Supabase free tier).
- That avoids losing data if container is recreated.
