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
    if token and _sessions.get(token, 0) > time.time():
        return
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
    language: str = Field(default="auto", pattern="^(auto|en|hi|bn)$")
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
    return agent.handle(c.lead_id, c.text, c.name, language=c.language)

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
    update = await request.json()
    msg = update.get("message") or {}
    text, chat_id = msg.get("text"), str((msg.get("chat") or {}).get("id", ""))
    if not text or not chat_id:
        return {"ok": True}
    if isinstance(update.get("update_id"), int):
        db.run("CREATE TABLE IF NOT EXISTS telegram_updates(update_id BIGINT PRIMARY KEY)")
        if not db.rows("INSERT INTO telegram_updates VALUES(?) ON CONFLICT DO NOTHING RETURNING update_id", (update["update_id"],)):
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
    snapshot = reporting.load_leads()
    m = reporting.metrics(snapshot=snapshot)
    return {"metrics": m, "insights": reporting.insights(m), "leads": reporting.leads(snapshot),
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

# Short-lived admin sessions for the browser. The scheduler still uses ADMIN_TOKEN.
import secrets
from datetime import datetime, timedelta
from .config import knowledge

_sessions = {}
_codes = {}
from threading import Lock
_code_lock = Lock()

class Login(BaseModel):
    token: str = Field(default="", max_length=512)
    code: str = Field(default="", max_length=12)

@app.post("/api/session")
def login(data: Login, request: Request):
    throttle("login-" + request.client.host, 8)
    if data.code:
        throttle("manager-verify", 8)
        with _code_lock:
            deadline, code = _codes.get("manager", (0, ""))
            if deadline < time.time() or not secrets.compare_digest(data.code.encode(), code.encode()):
                raise HTTPException(401, "Invalid or expired code")
            _codes.clear()
    else:
        admin(data.token)
    now = time.time()
    for old in list(_sessions):
        if _sessions.get(old, 0) < now:
            _sessions.pop(old, None)
    token = secrets.token_urlsafe()
    _sessions[token] = now + 3600
    return {"session": token}

@app.post("/api/access-code")
def access_code(request: Request):
    import httpx
    recipient = env("ADMIN_EMAIL")
    key = env("ADMIN_RESEND_API_KEY") or env("RESEND_API_KEY")
    if not recipient or not key:
        raise HTTPException(503, "Email sign-in is unavailable. Use the admin token.")
    with _code_lock:
        throttle("manager-code", 1)
    code = str(secrets.randbelow(90000000) + 10000000)
    try:
        response = httpx.post("https://api.resend.com/emails", timeout=12,
            headers={"Authorization": "Bearer " + key},
            json={"from": env("ADMIN_EMAIL_FROM") or env("EMAIL_FROM") or "Asha <onboarding@resend.dev>",
                  "to": [recipient], "subject": "Asha manager sign-in",
                  "text": f"Your one-time Asha sign-in code is {code}. It expires in 10 minutes. If you did not request this, ignore the email."})
        response.raise_for_status()
    except httpx.HTTPError:
        raise HTTPException(502, "Email delivery failed. Use the admin token or retry in a minute.")
    with _code_lock:
        _codes["manager"] = (time.time() + 600, code)
    return {"ok": True}

@app.delete("/api/session")
def logout(x_admin_token: str | None = Header(None)):
    _sessions.pop(x_admin_token, None)
    return {"ok": True}

@app.get("/api/catalog")
def catalog():
    kb = knowledge()
    return {key: kb[key] for key in ("plans", "checked_on", "source", "tax_note")}

@app.get("/api/leads/{lead_id}/conversation")
def conversation(lead_id: str, x_admin_token: str | None = Header(None)):
    admin(x_admin_token)
    return db.history(lead_id, 100)

class Slot(BaseModel):
    start: datetime

@app.post("/api/leads/{lead_id}/confirm")
def confirm(lead_id: str, slot: Slot, x_admin_token: str | None = Header(None)):
    admin(x_admin_token)
    start = slot.start
    if start.tzinfo is not None:
        start = start.astimezone(agent.IST)
    else:
        start = start.replace(tzinfo=agent.IST)
    if start.timestamp() <= time.time() or start.minute % 30 or start.second or start.microsecond:
        raise HTTPException(422, "Select a future half-hour slot")
    lead = db.get_lead(lead_id)
    old_stage = lead and lead["stage"]
    if not lead or not lead["consent"] or reporting.normalized(lead)["stage"] != "demo_requested":
        raise HTTPException(409, "No pending request")
    label = start.strftime("%Y-%m-%d %H:%M IST")
    db.run("CREATE TABLE IF NOT EXISTS demo_slots(start_at TEXT PRIMARY KEY, lead_id TEXT UNIQUE)")
    if not db.rows("INSERT INTO demo_slots VALUES(?,?) ON CONFLICT DO NOTHING RETURNING lead_id", (label, lead_id)):
        raise HTTPException(409, "Slot or lead already booked")
    import json
    facts = dict(lead["facts"], slot=label, confirmed=True)
    if not db.rows("""UPDATE leads SET stage='demo_booked', disposition='converted',
            facts=?, next_followup=NULL, updated=? WHERE id=? AND stage=?
            AND updated=? AND consent=1 RETURNING id""", (json.dumps(facts), time.time(), lead_id, old_stage, lead["updated"])):
        db.run("DELETE FROM demo_slots WHERE start_at=? AND lead_id=?", (label, lead_id))
        raise HTTPException(409, "Lead changed. Refresh before confirming.")
    message = "Your 20-minute CRM demo is confirmed for " + label + "."
    db.add_message(lead_id, "agent", message)
    db.event(lead_id, "conversion", demo_slot=label, plan=lead["plan"])
    if lead["channel"] == "telegram" and env("TELEGRAM_BOT_TOKEN"):
        channels.send(lead, "CRM demo confirmed", message)
    return {"slot": label}

@app.post("/api/dictate")
async def dictate(request: Request, language: str = "en"):
    """Transcribe a short user-approved recording without saving it in the lead history."""
    import httpx
    if language not in ("en", "hi", "bn"):
        raise HTTPException(400, "Unknown language")
    mime = request.headers.get("content-type", "").split(";")[0]
    ext = {"audio/webm":"webm","audio/mp4":"mp4","audio/ogg":"ogg"}.get(mime)
    if not ext or request.headers.get("x-voice-consent") != "yes":
        raise HTTPException(400, "Recording approval or audio format missing")
    key = env("GROQ_API_KEY")
    if not key:
        raise HTTPException(503, "Voice transcription is not configured")
    throttle("voice:"+request.client.host, 6)
    body = bytearray()
    async for chunk in request.stream():
        if len(body) + len(chunk) > 1500000:
            raise HTTPException(413, "Try a shorter recording")
        body.extend(chunk)
    if len(body)<100:
        raise HTTPException(400, "No sound recorded")
    try:
        async with httpx.AsyncClient(timeout=20) as client:
            r = await client.post("https://api.groq.com/openai/v1/audio/transcriptions",
                headers={"Authorization": "Bearer " + key},
                data={"model":"whisper-large-v3-turbo","language":language},
                files={"file":("voice."+ext,bytes(body),mime)})
            r.raise_for_status()
            result = r.json().get("text","").strip()
    except (httpx.HTTPError, ValueError):
        raise HTTPException(502, "Transcription unavailable. Try keyboard dictation.")
    if not result:
        raise HTTPException(422, "No speech detected. Try again.")
    return {"text":result[:1500]}

# Browser speech synthesis may list a language but silently fail to speak.
# Run the native engine outside the API process so requests cannot share voice state.
class SpeechRequest(BaseModel):
    text: str = Field(min_length=1, max_length=2000)
    language: str = Field(pattern="^(hi|bn|en)$")

_speech_slots = asyncio.Semaphore(2)

@app.post("/api/read-aloud")
async def read_aloud(data: SpeechRequest, request: Request):
    import sys
    from fastapi.responses import Response
    throttle("speech:" + request.client.host, 20)
    text = " ".join(data.text.split()).replace("[[", "").replace("]]", "")
    if not text:
        raise HTTPException(422, "Empty reply")
    if _speech_slots.locked():
        raise HTTPException(429, "Audio busy. Please retry.")
    async with _speech_slots:
        proc = await asyncio.create_subprocess_exec(
            sys.executable, "-m", "app.main", "--speech", data.language,
            stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.DEVNULL)
        try:
            content, _ = await asyncio.wait_for(proc.communicate(text.encode()), timeout=10)
        except asyncio.TimeoutError:
            raise HTTPException(503, "Speech timed out")
        finally:
            if proc.returncode is None:
                proc.kill()
                await proc.wait()
        if proc.returncode or not content.startswith(b"RIFF") or len(content)>6000000:
            raise HTTPException(503, "Speech unavailable")
        return Response(content, media_type="audio/wav", headers={"Cache-Control":"no-store"})

def synthesize(text, language):
    """Render PCM with eSpeak NG in synchronous mode, inside a short-lived worker."""
    import ctypes as c
    import io
    import wave
    import espeakng_loader as loader

    lib = loader.load_library()
    rate = lib.espeak_Initialize(2, 0, loader.get_data_path().encode(), 0)
    if rate <= 0 or lib.espeak_SetVoiceByName(language.encode()) != 0:
        raise RuntimeError("Speech engine unavailable")
    output = io.BytesIO()
    with wave.open(output, "wb") as audio:
        audio.setparams((1, 2, rate, 0, "NONE", "PCM"))

        @c.CFUNCTYPE(c.c_int, c.c_void_p, c.c_int, c.c_void_p)
        def receive(samples, count, events):
            if samples and count > 0:
                audio.writeframesraw(c.string_at(samples, count * 2))
            return int(output.tell() > 6000000)

        lib.espeak_SetSynthCallback(receive)
        lib.espeak_SetParameter(1, 148, 0)
        data = text.encode("utf-8")
        if lib.espeak_Synth(data, c.c_size_t(len(data)+1), 0, 1, 0, 1, None, None):
            raise RuntimeError("Speech synthesis failed")
    if output.tell() < 1000:
        raise RuntimeError("Empty speech")
    return output.getvalue()

if __name__ == "__main__":
    import sys
    if sys.argv[1:2] == ["--speech"]:
        lang = sys.argv[2]
        phrase = sys.stdin.buffer.read().decode()
        if lang in ("hi", "bn"):
            import re
            phrase = phrase.translate(str.maketrans("०१२३४५६७८९০১২৩৪৫৬৭৮৯", "01234567890123456789"))
            phrase = re.sub(r"(?<=\d),(?=\d)", "", phrase)
            phrase = re.sub(r"₹\s*([\d.]+)", r"\1 रुपये" if lang == "hi" else r"\1 টাকা", phrase)
        sys.stdout.buffer.write(synthesize(phrase, lang))
