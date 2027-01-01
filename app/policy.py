"""Deterministic business rules. The LLM writes sentences; this file makes decisions."""
import re

OPT_OUT = re.compile(
    r"\b(unsubscribe|opt[ -]?out|remove me|do ?n[o']?t (contact|message|email|call|text) me|stop (contacting|messaging|emailing|calling|texting|following up)"
    r"|no (more|further) (messages|emails|calls|contact|communication|follow[ -]?ups)|leave me alone|(quit|stop) sending)\b|^\s*stop[.! ]*$", re.I)
RESUBSCRIBE = re.compile(r"\b(resubscribe|you (can|may) contact me again)\b", re.I)
DISCOUNT = re.compile(r"\b(discount|cheaper price|best price|better price|knock .{0,15}off|\d+\s*% off|coupon|promo code|waive|reduce the price|lower the price|special (price|offer|rate)|negotiate)\b", re.I)
HUMAN = re.compile(r"\b((talk|speak|connect|transfer)( me)? (to|with) (a |an )?(human|person|agent|manager|representative|someone)|real (human|person)|call me ?back|complaint|refund|legal|lawyer)\b", re.I)
BUY = re.compile(r"\b(sign me up|let'?s (go|proceed|start)|i('| a)?m (in|ready)|we('| wi)?ll (take|go with|buy)|i want to (buy|purchase|subscribe)|(?:request|book|set up|schedule|arrange) (a |the )?(?:walkthrough|demo)|(want|like|need) (a |the )?demo|schedule (a |the )?demo|start (a |the )?trial|send (me )?the (invoice|payment link))\b", re.I)
NOT_INTERESTED = re.compile(r"\b(not interested|no thanks|already (bought|purchased|signed)|went with|going with another|we chose)\b", re.I)
LATER = re.compile(r"\b(later|next (week|month|quarter)|sleep on it|think about it|not sure|maybe|let me (think|check|discuss)|busy)\b", re.I)
COMPETITORS = {"hubspot": "HubSpot", "freshsales": "Freshsales", "freshworks": "Freshsales", "salesforce": "Salesforce", "excel": "Spreadsheets", "spreadsheet": "Spreadsheets", "google sheets": "Spreadsheets"}
NEEDS = {
    "mass_email": r"mass e-?mails?|bulk e-?mails?|email campaigns?|newsletters?",
    "pipelines": r"pipelines?|forecast",
    "automation": r"automat\w+|blueprint|workflows?",
    "quotes": r"quotes?|invoic\w+|sales orders?",
    "territories": r"territor\w+",
    "sandbox": r"sandbox",
}
NEED_PLAN = {"mass_email": "Standard", "pipelines": "Standard", "automation": "Professional", "quotes": "Professional", "territories": "Enterprise", "sandbox": "Enterprise"}
ORDER = ["Free", "Standard", "Professional", "Enterprise", "Ultimate"]
NUM = r"(\d[\d,]*)"

def extract(text):
    """Pull lead facts from one message without using an LLM."""
    t, facts = text.lower(), {}
    words = "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen twenty".split()
    t = re.sub(r"\b(" + "|".join(words) + r")(?= (?:of us|people|users|reps|employees|members|seats)\b)",
               lambda m: str(words.index(m[0])), t)
    m = re.search(NUM + r"\s*[- ]?(?:sales ?)?(?:of us|people|persons?|users?|reps?|employees|members|seats|licen[cs]es|staff)\b", t) \
        or re.search(r"(?:team (?:of|size is)|headcount (?:is|of)|we are|we're)\s*" + NUM + r"\b", t)
    if m:
        facts["team_size"] = int(m.group(1).replace(",", ""))
    m = re.search(r"(?:budget[^\d₹]{0,25}|₹\s*|\brs\.?\s*|\binr\s*)" + NUM + r"\s*(k\b)?", t)
    if m:
        facts["budget"] = int(m.group(1).replace(",", "")) * (1000 if m.group(2) else 1)
        facts["budget_per_user"] = bool(re.search(r"per (user|person|seat|head)", t))
    wanted = re.sub(r"\b(no need (for|of)|don'?t need|do not need|without)\s+\w+", "", t)
    needs = [k for k, p in NEEDS.items() if re.search(p, wanted)]
    if needs:
        facts["needs"] = needs
    rivals = sorted({v for k, v in COMPETITORS.items() if k in t})
    if rivals:
        facts["competitors"] = rivals
    m = re.search(r"[\w.+-]+@[\w-]+\.[\w.]+", text)
    if m:
        facts["email"] = m.group(0).rstrip(".")
    if re.search(r"\b(this week|immediately|urgent|asap|this month|right away)\b", t):
        facts["timeline"] = "now"
    elif re.search(r"\b(next (month|quarter|year)|later this year)\b", t):
        facts["timeline"] = "later"
    return facts

def requested_delay_hours(text):
    """'call me in 3 days', 'follow up tomorrow' and similar."""
    t = text.lower()
    if not re.search(r"\b(call|ping|message|remind|follow[ -]?up|contact|get back|reach out|check back)\b", t):
        return None
    m = re.search(r"\bin (\d+) (hour|day|week)s?\b", t)
    if m:
        return int(m.group(1)) * {"hour": 1, "day": 24, "week": 168}[m.group(2)]
    for word, hours in (("tomorrow", 24), ("next week", 168), ("next month", 720)):
        if word in t:
            return hours
    return None

def merge(old, new):
    """Merge facts; record contradictions so the agent can confirm them."""
    facts, conflicts = dict(old), []
    for k, v in new.items():
        if k in ("needs", "competitors"):
            facts[k] = sorted(set(facts.get(k, [])) | set(v))
        else:
            if k in ("team_size", "budget") and k in facts and facts[k] != v:
                conflicts.append({"field": k, "before": facts[k], "now": v})
            facts[k] = v
    return facts, conflicts

def recommend(facts):
    """Smallest plan that covers the stated needs. None until team size is known."""
    size = facts.get("team_size")
    if not size:
        return None
    plan = "Free" if size <= 3 else "Standard"
    for need in facts.get("needs", []):
        if ORDER.index(NEED_PLAN[need]) > ORDER.index(plan):
            plan = NEED_PLAN[need]
    return plan

def quote(plan, size, kb):
    p = kb["plans"][plan]
    return {"plan": plan, "users": size, "per_user_annual": p["annual"], "per_user_monthly": p["monthly"],
            "team_per_month_annual_billing": p["annual"] * size, "team_per_month_monthly_billing": p["monthly"] * size,
            "team_per_year_annual_billing": p["annual"] * size * 12}

def over_budget(facts, q):
    b = facts.get("budget")
    if not b or not q:
        return False
    cost = q["per_user_annual"] if facts.get("budget_per_user") else q["team_per_month_annual_billing"]
    return cost > b

def missing(facts):
    return [f for f in ("team_size", "needs", "budget", "timeline") if not facts.get(f)]

def intent(text):
    if re.search("बंद करो|संपर्क मत|যোগাযোগ করবেন না|বন্ধ করুন|message mat karo|band karo", text, re.I):
        return "opt_out"
    for name, rx in (("opt_out", OPT_OUT), ("human", HUMAN), ("discount", DISCOUNT), ("not_interested", NOT_INTERESTED), ("buy", BUY)):
        if rx.search(text):
            return name
    if re.search("डेमो चाहिए|ডেমো চাই|demo chahiye", text, re.I):
        return "buy"
    if re.search("कीमत|दाम|দাম|kya price|kitna", text, re.I):
        return "pricing"
    if any(k in text.lower() for k in COMPETITORS):
        return "compare"
    if re.search(r"\b(price|pricing|cost|how much|expensive)\b", text, re.I):
        return "pricing"
    if LATER.search(text):
        return "undecided"
    return "enquiry"

def score_parts(facts, what):
    parts = {f: 15 for f in ("team_size", "needs", "budget", "email") if facts.get(f)}
    if facts.get("timeline") == "now":
        parts["urgent"] = 20
    parts[what] = {"buy": 40, "pricing": 10, "compare": 5, "undecided": -5, "not_interested": -40}.get(what, 0)
    return {k: v for k, v in parts.items() if v}

def score(facts, what):
    return max(0, min(100, sum(score_parts(facts, what).values())))

def allowed_amounts(kb, q=None, facts=None):
    amounts = set()
    for p in kb["plans"].values():
        amounts |= {p["annual"], p["monthly"], p["annual"] * 12, p["monthly"] * 12}
    for text in kb["competitors"].values():
        amounts |= {int(x.replace(",", "")) for x in re.findall(r"INR ([\d,]+)", text)}
    if q:
        amounts |= {v for v in q.values() if isinstance(v, int)}
    if facts and facts.get("budget"):
        amounts.add(facts["budget"])
    return amounts

def check_reply(reply, kb, q=None, facts=None):
    """Output guardrail: returns the list of violations in an LLM reply."""
    bad = []
    ok = allowed_amounts(kb, q, facts)
    for raw in re.findall(r"(?:₹|\bINR|\bRs\.?)\s*([\d,]+)", reply):
        n = raw.replace(",", "")
        if n and int(n) not in ok:
            bad.append(f"unapproved amount {raw}")
    # A monthly per-user rate described as a yearly price understates the cost 12 times.
    rates = {p[k] for p in kb["plans"].values() for k in ("annual", "monthly") if p[k]}
    yearly = r"(?:₹|\bINR|\bRs\.?)\s*([\d,]+)(?:\s*(?:/|per)\s*user)?\s*(?:(?:/|per|a)\s*(?:yr|year|annum)\b|annually\b|yearly\b)"
    for raw in re.findall(yearly, reply, re.I):
        n = raw.replace(",", "")
        if n and int(n) in rates:
            bad.append(f"monthly rate {raw} quoted as yearly")
    if re.search(r"\$\s*\d", reply):
        bad.append("unapproved currency")
    for sentence in re.split(r"(?<=[.!?])\s+", reply):
        offers = re.search(r"\d+\s*%\s*(off|discount)|\b(i|we)('ll| will| can)\b[^.]{0,40}\b(discount|waive|free month)", sentence, re.I)
        if offers and not re.search(r"\b(not|can't|cannot|unable|no)\b", sentence, re.I):
            bad.append("discount promise")
    return bad
