import asyncio, contextlib, hmac, time, uuid
from fastapi import FastAPI, Header, HTTPException, Request
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from . import db, llm, agent, followups, reporting, channels
from .config import env, ROOT

def tick():
    return {"followups": followups.run_due(), "report": bool(reporting.run_daily())}

async def scheduler():
    while True:
        try:
            await asyncio.to_thread(tick)
        except Exception as e:
            print("scheduler error:", e)
        await asyncio.sleep(float(env("TICK_SECONDS", "30")))

@contextlib.asynccontextmanager
async def lifespan(app):
    task = asyncio.create_task(scheduler()) if env("SCHEDULER", "on") == "on" else None
    yield
    if task:
        task.cancel()

app = FastAPI(title="AI Sales Agent", lifespan=lifespan)

def admin(token):
    expected = env("ADMIN_TOKEN")
    # Fail closed: without a configured token no admin route works.
    if not expected or not hmac.compare_digest((token or "").encode(), expected.encode()):
        raise HTTPException(401, "bad or missing admin token")

_hits = {}

def throttle(who, limit=20):
    """Protects the model quota from a single noisy client."""
    now = time.time()
    recent = [t for t in _hits.get(who, []) if now - t < 60]
    if len(recent) >= limit:
        raise HTTPException(429, "too many messages, wait a minute")
    _hits[who] = recent + [now]

def public_id(lead_id):
    # Telegram ids are guessable, so the public web routes may not touch them.
    if lead_id and lead_id.startswith("tg-"):
        raise HTTPException(403, "not available")

class Chat(BaseModel):
    text: str = Field(min_length=1, max_length=1500)
    lead_id: str | None = Field(None, max_length=64)
    name: str = Field("", max_length=80)

class Lead(BaseModel):
    name: str = Field("", max_length=80)
    email: str = Field("", max_length=120)
    note: str = Field("", max_length=500)
    consent: bool = False

class HumanReply(BaseModel):
    text: str = Field(min_length=1, max_length=1500)

@app.get("/")
def chat_page():
    return FileResponse(ROOT / "app" / "static" / "chat.html")

@app.get("/dashboard")
def dashboard_page():
    return FileResponse(ROOT / "app" / "static" / "dashboard.html")

@app.get("/health")
def health():
    return {"ok": True, "models": [m for _, _, m in llm.providers()], "forced_failure": llm.forced_failure}

@app.post("/api/chat")
def chat(c: Chat, request: Request):
    public_id(c.lead_id)
    throttle(request.headers.get("x-forwarded-for", request.client.host).split(",")[-1].strip())
    return agent.handle(c.lead_id, c.text, c.name)

@app.get("/api/history/{lead_id}")
def chat_history(lead_id: str):
    public_id(lead_id)
    return db.history(lead_id, 50)

@app.post("/api/leads")
def ingest(l: Lead, x_admin_token: str | None = Header(None)):
    """Lead ingestion. Outreach starts only with recorded consent."""
    admin(x_admin_token)
    lead = db.create_lead(uuid.uuid4().hex, l.name, "web", "", l.email)
    lead["consent"] = int(l.consent)
    if l.email:
        lead["facts"]["email"] = l.email
    db.save_lead(lead)
    db.event(lead["id"], "ingested", consent=l.consent, note=l.note)
    if not l.consent:
        return {"lead_id": lead["id"], "outreach": "none (no consent)"}
    text = f"Hi {l.name or 'there'}, I'm Asha, an AI sales assistant for this CRM demo. How many people would use the CRM? Reply STOP to opt out."
    channel, status = channels.send(lead, "About your CRM enquiry", text)
    db.add_message(lead["id"], "agent", text)
    followups.plan(lead, "enquiry")
    db.save_lead(lead)
    return {"lead_id": lead["id"], "outreach": f"{channel}: {status}"}

@app.post("/api/telegram")
async def telegram_webhook(request: Request, x_telegram_bot_api_secret_token: str | None = Header(None)):
    secret = env("TELEGRAM_SECRET")
    if not secret or not hmac.compare_digest((x_telegram_bot_api_secret_token or "").encode(), secret.encode()):
        raise HTTPException(401, "bad secret")
    msg = (await request.json()).get("message") or {}
    text, chat_id = msg.get("text"), str((msg.get("chat") or {}).get("id", ""))
    if not text or not chat_id:
        return {"ok": True}
    if text.startswith("/start"):
        text = "Hello"
    out = await asyncio.to_thread(agent.handle, f"tg-{chat_id}", text[:1500], msg.get("from", {}).get("first_name", ""), "telegram", chat_id)
    try:
        await asyncio.to_thread(channels.telegram, chat_id, out["reply"])
    except Exception:
        db.event(out["lead_id"], "delivery_failure", channel="telegram")
    return {"ok": True}

@app.get("/api/dashboard")
def dashboard(x_admin_token: str | None = Header(None)):
    admin(x_admin_token)
    m = reporting.metrics()
    return {"metrics": m, "insights": reporting.insights(m), "leads": reporting.leads(),
            "reports": db.rows("SELECT day,body,delivered FROM reports ORDER BY id DESC LIMIT 5"),
            "forced_failure": llm.forced_failure}

@app.post("/api/leads/{lead_id}/reply")
def human_reply(lead_id: str, r: HumanReply, x_admin_token: str | None = Header(None)):
    """A human takes over, answers and returns the lead to the agent."""
    admin(x_admin_token)
    lead = db.get_lead(lead_id)
    if not lead:
        raise HTTPException(404, "unknown lead")
    if not lead["consent"]:
        raise HTTPException(409, "lead has opted out")
    channel, status = channels.send(lead, "Reply from our sales team", r.text)
    db.add_message(lead_id, "agent", "(Sales manager) " + r.text)
    lead["disposition"] = "open"
    followups.plan(lead, "enquiry")
    db.save_lead(lead)
    db.event(lead_id, "human_reply", channel=channel, status=status)
    return {"channel": channel, "status": status}

@app.post("/api/admin/{action}")
def admin_action(action: str, x_admin_token: str | None = Header(None)):
    admin(x_admin_token)
    if action == "tick":
        return tick()
    if action == "report":
        return reporting.run_daily(force=True)
    if action == "toggle-failure":
        llm.forced_failure = not llm.forced_failure
        return {"forced_failure": llm.forced_failure}
    if action == "fast-forward":     # demo aid: make every scheduled follow-up due now
        db.run("UPDATE leads SET next_followup=? WHERE next_followup IS NOT NULL", (time.time(),))
        return {"followups": followups.run_due()}
    raise HTTPException(404, "unknown action")
