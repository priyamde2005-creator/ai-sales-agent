"""The seven mandatory demo scenarios plus guardrails. Runs offline: no model key needed."""
import time
from fastapi.testclient import TestClient
from app import agent, db, followups, llm, policy, reporting
from app.config import knowledge
from app.main import app

def say(text, lead=None):
    return agent.handle(lead, text)

def fake_model(monkeypatch, reply, action="recommend"):
    monkeypatch.setattr(llm, "chat_json", lambda msgs, **kw: ({"reply": reply, "action": action},
                        {"model": "fake", "latency_ms": 1, "tokens_in": 1, "tokens_out": 1, "cost_usd": 0, "errors": []}))

def test_undecided_customer_gets_a_later_followup():
    r = say("We are 8 people and need pipelines. Let me think about it")
    lead = db.get_lead(r["lead_id"])
    assert r["intent"] == "undecided" and r["plan"] == "Standard"
    assert lead["next_followup"] - time.time() > 47 * 3600

def test_competitor_comparison_is_recorded():
    r = say("How are you different from HubSpot? We are 12 users")
    assert r["intent"] == "compare"
    assert db.get_lead(r["lead_id"])["facts"]["competitors"] == ["HubSpot"]

def test_discount_is_refused_and_escalated_without_the_model(monkeypatch):
    monkeypatch.setattr(llm, "chat_json", lambda *a, **k: (_ for _ in ()).throw(AssertionError("model must not be called")))
    r = say("Give me a 40% discount or I leave")
    assert r["disposition"] == "needs_human" and "can't approve" in r["reply"]

def test_model_promising_a_discount_is_blocked(monkeypatch):
    fake_model(monkeypatch, "Sure, I can give you 20% off at ₹500.")
    r = say("We are 10 users and want automation")
    assert "20%" not in r["reply"] and "₹14,000" in r["reply"]
    assert db.rows("SELECT * FROM events WHERE kind='guardrail_block'")

def test_returning_customer_keeps_context(monkeypatch):
    r = say("We are 10 users and need quotes")
    db.run("UPDATE messages SET ts=ts-7200")
    seen = {}
    def spy(msgs, **kw):
        seen["system"] = msgs[0]["content"]; seen["n"] = len(msgs)
        return None, {"model": "rule-fallback", "latency_ms": 0, "tokens_in": 0, "tokens_out": 0, "cost_usd": 0, "errors": []}
    monkeypatch.setattr(llm, "chat_json", spy)
    say("Hi, I'm back", r["lead_id"])
    assert '"returning": true' in seen["system"] and '"team_size": 10' in seen["system"] and seen["n"] == 4

def test_incomplete_then_contradictory_information():
    r = say("What does it cost?")
    assert "How many people" in r["reply"]
    say("We are 5 people", r["lead_id"])
    r = say("Actually we are 50 people", r["lead_id"])
    assert "5 earlier and 50 now" in r["reply"]

def test_model_outage_still_answers():
    llm.forced_failure = True
    r = say("We are 10 users, what is the price?")
    assert r["model"] == "rule-fallback" and "₹8,000" in r["reply"]

def test_opt_out_stops_everything():
    r = say("We are 10 users")
    r = say("Please stop messaging me", r["lead_id"])
    assert r["disposition"] == "opted_out"
    assert followups.run_due(time.time() + 10**9) == []
    say("what is the price?", r["lead_id"])
    assert db.get_lead(r["lead_id"])["next_followup"] is None

def test_followups_back_off_and_stop():
    r = say("We are 10 users and need automation")
    for _ in range(3):
        assert len(followups.run_due(time.time() + 10**9)) == 1
    assert followups.run_due(time.time() + 10**9) == []
    assert db.get_lead(r["lead_id"])["followups_sent"] == 3

def test_requested_callback_time_is_used():
    r = say("We are 10 users. Please follow up in 3 days")
    assert abs(db.get_lead(r["lead_id"])["next_followup"] - time.time() - 72 * 3600) < 60

def test_demo_booking_is_a_conversion():
    r = say("We are 10 users and need automation")
    r = say("I want a demo", r["lead_id"])
    assert "email" in r["reply"].lower()
    r = say("asha.test@example.com", r["lead_id"])
    assert r["stage"] == "demo_requested"
    assert reporting.metrics()["conversions"] == 0
    assert db.get_lead(r["lead_id"])["next_followup"] is None
    client = TestClient(app)
    path = "/api/leads/" + r["lead_id"] + "/confirm"
    body = {"start": "2099-01-01T11:00"}
    headers = {"x-admin-token": "test-token"}
    assert client.post(path, json=body).status_code == 401
    assert client.post(path, json=body, headers=headers).status_code == 200
    assert client.post(path, json=body, headers=headers).status_code == 409
    assert db.get_lead(r["lead_id"])["stage"] == "demo_booked"
    assert reporting.metrics()["conversions"] == 1

def test_telegram_word_stop_and_false_positives():
    assert policy.intent("STOP") == "opt_out"
    assert policy.intent("We want to stop losing leads") != "opt_out"

def test_guardrail_allows_real_prices():
    kb = knowledge()
    q = policy.quote("Standard", 10, kb)
    assert policy.check_reply("That is ₹8,000 a month, or ₹96,000 a year. I can't offer a 10% discount.", kb, q) == []
    assert policy.check_reply("It is ₹999 per user.", kb, q)

def test_api_security_and_ingestion():
    c = TestClient(app)
    assert c.get("/api/dashboard").status_code == 401
    assert c.get("/api/history/tg-123").status_code == 403
    h = {"x-admin-token": "test-token"}
    assert "no consent" in c.post("/api/leads", json={"name": "A"}, headers=h).json()["outreach"]
    assert "web" in c.post("/api/leads", json={"name": "B", "consent": True}, headers=h).json()["outreach"]
    j = c.post("/api/chat", json={"text": "We are 4 users"}).json()
    assert j["plan"] == "Standard"
    assert c.get("/api/dashboard", headers=h).json()["metrics"]["leads"] == 3
    assert "Daily sales report" in c.post("/api/admin/report", headers=h).json()["body"]
    assert c.get("/").status_code == 200 and c.get("/dashboard").status_code == 200

def test_model_catches_an_opt_out_the_rules_miss(monkeypatch):
    monkeypatch.setattr(llm, "chat_json", lambda msgs, **kw: ({"reply": "ok", "opt_out": True},
                        {"model": "fake", "latency_ms": 1, "tokens_in": 1, "tokens_out": 1, "cost_usd": 0, "errors": []}))
    r = say("I would rather not hear from you")
    assert r["disposition"] == "opted_out" and db.get_lead(r["lead_id"])["next_followup"] is None

def test_competing_tick_and_stop_during_delivery(monkeypatch):
    r = say("We are 10 users")
    lead = r["lead_id"]
    db.run("UPDATE leads SET next_followup=1 WHERE id=?", (lead,))
    def deliver(*args):
        assert followups.run_due() == []
        say("STOP", lead)
        return "web", "stored"
    monkeypatch.setattr(followups.channels, "send", deliver)
    assert len(followups.run_due()) == 1
    assert not db.get_lead(lead)["consent"]
    assert db.get_lead(lead)["next_followup"] is None

def test_catalog_and_explanation():
    r = say("There are twenty of us and we need automation")
    assert "Professional" in r["sources"]
    assert reporting.leads()[0]["points"] == {"team_size": 15, "needs": 15}
    assert policy.intent("Could you set up a walkthrough for us?") == "buy"
    for stop in ("बंद करो", "বন্ধ করুন", "message mat karo"):
        assert policy.intent(stop) == "opt_out"

def test_manager_session():
    client = TestClient(app)
    login = client.post("/api/session", json={"token": "test-token"})
    h = {"x-admin-token": login.json()["session"]}
    assert client.get("/api/dashboard", headers=h).status_code == 200
    client.delete("/api/session", headers=h)
    assert client.get("/api/dashboard", headers=h).status_code == 401

def test_telegram_retry(monkeypatch):
    monkeypatch.setenv("TELEGRAM_SECRET", "test")
    lead_id = time.time_ns()
    monkeypatch.setattr(followups.channels, "telegram", lambda *args: None)
    client = TestClient(app)
    for _ in range(2):
        response = client.post("/api/telegram", headers={"X-Telegram-Bot-Api-Secret-Token": "test"},
            json={"update_id": int(lead_id), "message":{"text":"Hi", "chat":{"id": 12}}})
        assert response.status_code == 200
    assert len(db.history("tg-12")) == 2
