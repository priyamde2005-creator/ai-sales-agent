"""Decides who to follow up, when, on which channel, with what context, and when to stop."""
import time
from . import db, channels
from .config import env, knowledge
from . import policy

MAX_FOLLOWUPS = 3

def delay_hours(score, what, attempt):
    base = 4 if score >= 60 else 24 if score >= 30 else 72
    if what == "undecided":
        base = max(base, 48)
    return base * (2 ** attempt)     # back off each time the lead stays silent

def plan(lead, what):
    stop = (not lead["consent"] or lead["stage"] in ("demo_requested", "demo_booked", "lost")
            or lead["disposition"] == "needs_human" or lead["followups_sent"] >= MAX_FOLLOWUPS)
    if stop:
        lead["next_followup"] = None
        return
    # TIME_SCALE shrinks hours for demos: 3600 = real time, 2 = one "hour" lasts 2 seconds.
    lead["next_followup"] = time.time() + delay_hours(lead["score"], what, lead["followups_sent"]) * float(env("TIME_SCALE", "3600"))
    lead["followup_note"] = what

def message(lead):
    f, n = lead["facts"], lead["followups_sent"]
    name = f" {lead['name']}" if lead["name"] else ""
    if n >= MAX_FOLLOWUPS - 1:
        return f"Hi{name}, last note from me so I don't crowd your inbox. Reply any time and we'll pick up where we left off. Reply STOP to opt out."
    if not lead["plan"] and n:
        return f"Hi{name}, which CRM feature would help your team most? Reply STOP to opt out."
    if not lead["plan"]:
        return f"Hi{name}, to suggest the right plan I just need your team size. How many people would use the CRM? Reply STOP to opt out."
    q = policy.quote(lead["plan"], f["team_size"], knowledge())
    hook = f" You mentioned {f['competitors'][0]}; I can compare the two on your needs." if f.get("competitors") else ""
    if n:
        return f"Hi{name}, would a 20-minute demo help you decide on {lead['plan']}? Send your email to request it.{hook} Reply STOP to opt out."
    return (f"Hi{name}, a quick recap: {lead['plan']} for {q['users']} users is ₹{q['team_per_month_annual_billing']:,} a month "
            f"billed yearly, GST extra.{hook} Any questions? Reply STOP to opt out.")

def run_due(now=None):
    now = now or time.time()
    sent = []
    for row in db.rows("SELECT id,next_followup FROM leads WHERE next_followup IS NOT NULL AND next_followup<=? AND consent=1", (now,)):
        lead = db.get_lead(row["id"])
        if not lead or lead["next_followup"] != row["next_followup"]:
            continue
        # Both the background loop and the external tick may see the same row.
        # Only one worker can claim this scheduled attempt.
        claimed = db.rows("""UPDATE leads SET next_followup=NULL
            WHERE id=? AND next_followup=? AND updated=? AND consent=1
            AND stage NOT IN ('demo_requested','demo_booked','lost')
            AND disposition!='needs_human' AND followups_sent<?
            RETURNING id""", (lead["id"], row["next_followup"], lead["updated"], MAX_FOLLOWUPS))
        if not claimed:
            continue
        text = message(lead)
        channel, status = channels.send(lead, "Following up on your CRM enquiry", text)
        if status == "failed":
            lead["next_followup"] = now + float(env("TIME_SCALE", "3600"))
            db.event(lead["id"], "delivery_failure", channel=channel)
        else:
            db.add_message(lead["id"], "agent", text)
            lead["followups_sent"] += 1
            db.event(lead["id"], "followup", attempt=lead["followups_sent"], channel=channel, status=status)
            plan(lead, lead["followup_note"])
            sent.append({"lead_id": lead["id"], "channel": channel, "status": status, "text": text})
        # Never overwrite a newer customer reply or opt-out during delivery.
        db.run("""UPDATE leads SET followups_sent=?,next_followup=?,updated=?
                  WHERE id=? AND updated=? AND consent=1 AND next_followup IS NULL""",
               (lead["followups_sent"], lead["next_followup"], time.time(), lead["id"], lead["updated"]))
    return sent
