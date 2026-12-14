"""Delivery. Order of preference: Telegram, email, web inbox."""
import httpx
from .config import env

def telegram(chat_id, text):
    r = httpx.post(f"https://api.telegram.org/bot{env('TELEGRAM_BOT_TOKEN')}/sendMessage",
                   json={"chat_id": chat_id, "text": text}, timeout=10)
    r.raise_for_status()

def email(to, subject, text):
    # HTTPS email API, because many free hosts block SMTP ports.
    r = httpx.post("https://api.resend.com/emails", timeout=10,
                   headers={"Authorization": f"Bearer {env('RESEND_API_KEY')}"},
                   json={"from": env("EMAIL_FROM", "onboarding@resend.dev"), "to": [to], "subject": subject, "text": text})
    r.raise_for_status()

def send(lead, subject, text):
    """Return (channel, status). 'stored' means it waits in the web chat."""
    try:
        if lead["channel"] == "telegram" and env("TELEGRAM_BOT_TOKEN"):
            telegram(lead["address"], text)
            return "telegram", "sent"
        if lead["email"] and env("RESEND_API_KEY"):
            email(lead["email"], subject, text)
            return "email", "sent"
    except Exception:
        return lead["channel"], "failed"
    return "web", "stored"
