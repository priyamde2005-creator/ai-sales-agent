# Deploy (about 20 minutes)

1. **Push to GitHub** (from the unzipped folder, which already has commits):
   `git remote add origin https://github.com/priyamde2005-creator/ai-sales-agent.git`
   `git push -u origin main`
2. **Database (recommended):** create a free project at neon.tech and copy the connection string. Without it, data is lost whenever the host restarts.
3. **Render:** New → Blueprint → choose the repo. Enter `GROQ_API_KEY` and `DATABASE_URL`. `ADMIN_TOKEN` is generated; copy it from the Environment tab.
4. **Check:** open `/health` (models listed), `/` (chat) and `/dashboard` (paste the token).
5. **Scheduler:** GitHub repo → Settings → Secrets → Actions: add `APP_URL` and `ADMIN_TOKEN`. Then run "scheduler-tick" once from the Actions tab.
6. **Telegram (recommended):** create a bot with @BotFather. In Render add `TELEGRAM_BOT_TOKEN`. To register the webhook, run locally with your values:
   `TELEGRAM_BOT_TOKEN=... TELEGRAM_SECRET=... APP_URL=https://... python scripts/set_telegram_webhook.py`
   For the report on Telegram, message your bot, then set `MANAGER_CHAT_ID` (your chat id, from `https://api.telegram.org/bot<token>/getUpdates` **before** setting the webhook).
7. **Email (optional):** a resend.com key as `RESEND_API_KEY`, plus `MANAGER_EMAIL`. The default sender only delivers to your own account's email.
8. **Benchmark:** `GROQ_API_KEY=... python evals/benchmark.py`, then commit `docs/BENCHMARK.md`.

## Run locally
`pip install -r requirements.txt`
`ADMIN_TOKEN=dev GROQ_API_KEY=... uvicorn app.main:app --reload` → http://localhost:8000

Never commit keys.
