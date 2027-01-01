"""Turns interactions into metrics, patterns, actions and a daily management report."""
import json, time
from collections import Counter
from datetime import datetime, timedelta, timezone
from . import db, llm, channels
from .config import env

IST = timezone(timedelta(hours=5, minutes=30))
FUNNEL = ["new", "engaged", "qualified", "proposed", "demo_requested", "demo_booked"]

def _events(kind, since):
    return [dict(json.loads(e["data"]), lead_id=e["lead_id"]) for e in db.rows("SELECT * FROM events WHERE kind=? AND ts>=?", (kind, since))]

def _pct(a, b):
    return round(100 * a / b, 1) if b else 0.0

def summary(lead):
    f = lead["facts"]
    bits = [f"{f['team_size']} users" if f.get("team_size") else "team size unknown",
            "needs " + ", ".join(f["needs"]).replace("_", " ") if f.get("needs") else "needs unknown",
            f"budget ₹{f['budget']:,}" if f.get("budget") else "no budget given"]
    if f.get("competitors"):
        bits.append("comparing " + ", ".join(f["competitors"]))
    return "; ".join(bits)

def next_step(lead):
    if not lead["consent"]:
        return "Do not contact."
    if lead["disposition"] == "needs_human":
        return "Sales manager to reply today."
    if lead["stage"] == "demo_requested":
        return "Review requested time: " + lead["facts"].get("slot", "pending")
    if lead["stage"] == "demo_booked":
        return "Prepare for the confirmed demo."
    if lead["stage"] == "lost":
        return "No action. Review the loss reason."
    if not lead["facts"].get("team_size"):
        return "Find out the team size."
    if lead["followups_sent"] >= 3:
        return "Stop automated follow-ups."
    return "Automated follow-up scheduled." if lead["next_followup"] else "Await reply."

def normalized(lead):
    # Old versions used demo_booked for unconfirmed requests.
    if lead["stage"] == "demo_booked" and not lead["facts"].get("confirmed"):
        lead.update(stage="demo_requested", disposition="open")
    return lead

def load_leads(since=0):
    rows = db.rows("SELECT * FROM leads WHERE updated>=? ORDER BY score DESC, updated DESC", (since,))
    for row in rows:
        row["facts"] = json.loads(row["facts"] or "{}")
        normalized(row)
    return rows

def leads(snapshot=None):
    out = []
    for l in (load_leads() if snapshot is None else snapshot):
        out.append({**{k: l[k] for k in ("id", "name", "channel", "stage", "disposition", "plan", "score", "consent", "lost_reason", "followups_sent", "next_followup")},
                    "points": l["facts"].get("points", {}), "tone": l["facts"].get("tone", "unknown"),
                    "slot": l["facts"].get("slot"), "summary": summary(l), "next_step": next_step(l)})
    return out

def metrics(since=0, snapshot=None):
    ls = load_leads(since) if snapshot is None else snapshot
    turns = _events("turn", since)
    total = len(ls)
    reached = {s: sum(1 for l in ls if l["stage"] in FUNNEL and FUNNEL.index(l["stage"]) >= i) for i, s in enumerate(FUNNEL)}
    reached["new"] = total
    llm_turns = [t for t in turns if t["model"] not in ("rules", "rule-fallback")]
    lat = sorted(t["total_ms"] for t in llm_turns)
    cost = sum(t["cost_usd"] for t in turns)
    conversions = sum(1 for l in ls if l["stage"] == "demo_booked")
    attempted = len(llm_turns) + sum(1 for t in turns if t["model"] == "rule-fallback")
    return {
        "leads": total, "funnel": reached, "conversions": conversions, "conversion_rate_pct": _pct(conversions, total),
        "dispositions": dict(Counter(l["disposition"] for l in ls)),
        "intents": dict(Counter(t["intent"] for t in turns)),
        "objections": dict(Counter(o["type"] for o in _events("objection", since))),
        "product_demand": dict(Counter(l["plan"] for l in ls if l["plan"])),
        "needs_demand": dict(Counter(n for l in ls for n in l["facts"].get("needs", []))),
        "competitors": dict(Counter(c for l in ls for c in l["facts"].get("competitors", []))),
        "lost_reasons": dict(Counter(l["lost_reason"] for l in ls if l["lost_reason"])),
        "escalations": len(_events("escalation", since)), "followups_sent": len(_events("followup", since)),
        "ai": {"turns": len(turns), "p50_latency_ms": lat[len(lat) // 2] if lat else 0,
               "p95_latency_ms": lat[int(len(lat) * .95)] if lat else 0,
               "fallback_rate_pct": _pct(attempted - len(llm_turns), attempted),
               "guardrail_blocks": len(_events("guardrail_block", since)),
               "model_failures": len(_events("model_failure", since)), "cost_usd": round(cost, 5),
               "cost_per_conversion_usd": round(cost / conversions, 5) if conversions else None},
    }

def insights(m):
    """Each insight is (problem or pattern, recommended action)."""
    out = []
    f = m["funnel"]
    drops = [(a, b, f[a] - f[b]) for a, b in zip(FUNNEL, FUNNEL[1:]) if f[a]]
    if drops:
        a, b, n = max(drops, key=lambda d: d[2])
        if n:
            advice = {"demo_requested": "Review pending requests and confirm available times.", "new": "Improve the opening message.", "engaged": "Ask for team size and needs earlier.",
                      "qualified": "Show a recommendation and price as soon as team size is known.",
                      "proposed": "Offer two demo slots instead of asking openly, and have a manager call high-score leads."}[a]
            out.append((f"Biggest drop: {n} leads stall between {a} and {b}.", advice))
    if m["objections"]:
        top = max(m["objections"], key=m["objections"].get)
        out.append((f"Most common objection: {top} ({m['objections'][top]}).", f"Add a short proof point or case study for '{top}' to the knowledge base."))
    if m["competitors"]:
        top = max(m["competitors"], key=m["competitors"].get)
        out.append((f"{top} is the most mentioned alternative.", f"Prepare a one-page comparison with {top}."))
    if m["escalations"]:
        out.append((f"{m['escalations']} escalation(s) need a person.", "Clear the needs_human queue within the working day."))
    if m["ai"]["fallback_rate_pct"] > 5:
        out.append((f"{m['ai']['fallback_rate_pct']}% of AI turns fell back to templates.", "Check provider quota and configure a backup provider."))
    if m["ai"]["guardrail_blocks"]:
        out.append((f"{m['ai']['guardrail_blocks']} unsafe draft(s) were blocked.", "Review them and add each as an evaluation case."))
    if m["leads"] and m["leads"] < 30:
        out.append((f"Sample is small ({m['leads']} leads).", "Treat rates as directional only."))
    return out

def _table(d):
    return "\n".join(f"- {k}: {v}" for k, v in sorted(d.items(), key=lambda x: str(x[0]))) or "- none"

def build(days=1, commentary=True):
    since = time.time() - days * 86400
    m = metrics(since)
    day = datetime.now(IST).strftime("%d %b %Y")
    lines = [f"# Daily sales report, {day}", f"Window: last {days * 24} hours", "",
             f"**{m['leads']} active leads, {m['conversions']} demo bookings ({m['conversion_rate_pct']}%), {m['escalations']} escalations.**", "",
             "## Patterns and actions"] + [f"- {p} Action: {a}" for p, a in insights(m)]
    for title, key in (("Funnel", "funnel"), ("Dispositions", "dispositions"), ("Product demand", "product_demand"),
                       ("Objections", "objections"), ("Customer intent", "intents"), ("Lost sales", "lost_reasons"), ("AI performance", "ai")):
        lines += ["", f"## {title}", "\n".join(f"- {k}: {v}" for k, v in m[key].items()) or "- none"]
    lines += ["", "## Leads to act on"]
    lines += [f"- {l['name'] or l['id'][:8]} (score {l['score']}, {l['stage']}): {l['summary']}. Next: {l['next_step']}" for l in leads()[:10]] or ["- none"]
    if commentary and m["leads"]:
        data, _ = llm.chat_json([{"role": "system", "content": 'You advise a sales manager. Using only these aggregate numbers, give 3 short observations and actions. Invent no numbers. Reply with JSON only: {"reply": "..."}'},
                                 {"role": "user", "content": json.dumps(m)}])
        if data:
            lines += ["", "## AI commentary (check against the numbers above)", str(data["reply"])]
    return "\n".join(lines)

def deliver(body):
    """Send the report to management. Returns the channels that worked."""
    done = []
    for name, on, fn in (("email", env("RESEND_API_KEY") and env("MANAGER_EMAIL"), lambda: channels.email(env("MANAGER_EMAIL"), "Daily sales report", body)),
                         ("telegram", env("TELEGRAM_BOT_TOKEN") and env("MANAGER_CHAT_ID"), lambda: channels.telegram(env("MANAGER_CHAT_ID"), body[:4000]))):
        if on:
            try:
                fn(); done.append(name)
            except Exception:
                db.event("", "delivery_failure", channel=name)
    return done

def run_daily(force=False):
    now = datetime.now(IST)
    day = now.strftime("%Y-%m-%d")
    if not force:
        if now.hour < int(env("REPORT_HOUR", "18")) or db.rows("SELECT 1 FROM reports WHERE day=?", (day,)):
            return None
    body = build()
    sent = deliver(body) or ["dashboard"]
    db.run("INSERT INTO reports(day,body,delivered,ts) VALUES(?,?,?,?)", (day, body, ",".join(sent), time.time()))
    return {"day": day, "delivered": sent, "body": body}
