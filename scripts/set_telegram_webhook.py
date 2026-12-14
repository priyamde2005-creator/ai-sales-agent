import os, httpx
token, url, secret = os.environ["TELEGRAM_BOT_TOKEN"], os.environ["APP_URL"].rstrip("/"), os.environ["TELEGRAM_SECRET"]
r = httpx.post(f"https://api.telegram.org/bot{token}/setWebhook", json={"url": f"{url}/api/telegram", "secret_token": secret})
print(r.json())
