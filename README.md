# Asha 2.0 · AI Sales Agent (Zoho CRM demo)

**Asha** is an AI sales agent that talks to a prospective customer, finds out what they need, recommends the right Zoho CRM plan with the correct price, handles objections, books a demo, follows up on its own, and sends the sales manager a daily report with recommended actions.

**Live app:** https://ai-sales-agent-4qg1.onrender.com  
**Dashboard:** https://ai-sales-agent-4qg1.onrender.com/dashboard (needs an admin token)

The first visit can take about a minute because the free server sleeps when idle.

### Try the upgraded workflow

1. Open the chat and compare monthly and yearly billing for eight users. Use only fictional details. Voice dictation and read-aloud depend on the browser. The language menu controls speech. The model can reply in the language of the message, while fallback templates are in English.
2. Send “Request a demo for 8 people team@example.com”. Asha proposes a time. This pauses outreach and leaves the request pending.
3. In the dashboard, sign in with the existing admin token. The browser keeps a temporary session in memory for up to one hour. Optional email codes require ADMIN_EMAIL, RESEND_API_KEY and a verified EMAIL_FROM.
4. Filter by Pending demos. Check History, select a future half-hour start in IST and confirm. The conversation receives the confirmation. Add to Google Calendar opens a draft for the manager to save. Calendar availability is checked only against Asha's own reservations.
5. Review the score breakdown, estimated tone, next steps and conversion metrics. CSV exports the lead list. Print / PDF uses the browser print dialog.

Treat the Resume code like a password. It gives access to the chat on another device. Use synthetic data only. This demo does not sync records to Zoho.

---

## 1. The idea in one minute

A sales team loses leads for three simple reasons: replies are slow, follow-ups are forgotten, and nobody records why a deal was lost. Asha handles the first stage of the sales process.

**The key design decision:** the AI model writes the sentences, but plain code makes every decision that involves money, consent or risk. Think of the AI as a talkative shop assistant and the code as the shop manager's rulebook. The assistant can chat freely, but only the rulebook can decide prices, discounts and opt-outs.

| Decision | Who makes it |
|---|---|
| What words to say | The AI model |
| Which plan fits and what it costs | Code |
| Whether a discount is allowed (never) | Code |
| Whether the customer opted out | Code (the AI can only add an opt-out, never remove one) |
| When to follow up and when to stop | Code |
| Whether a reply with a wrong price reaches the customer | Code (a checker blocks it) |

---

## 2. What it can do

| Capability | How it works |
|---|---|
| Receive customers | Web chat, Telegram, and a lead-ingestion API |
| Understand intent | Rules detect opt-out, human request, discount, buy, compare, pricing, undecided, not interested |
| Ask follow-up questions | Asks for the missing facts: team size, needs, budget, timeline |
| Qualify leads | Extracts facts from messages and scores the lead 0 to 100 |
| Recommend a plan | Smallest plan that covers the stated needs, with an exact price for the team size |
| Personalise the pitch | The model sees the lead's facts, competitors mentioned and conversation history |
| Handle objections | Price, competitor, complexity, migration and timing, answered from the knowledge base |
| Retrieve accurate information | `data/knowledge.json` is read on every message, so changes apply immediately |
| Perform actions | Quotes, demo slot proposal, callback scheduling, escalation to a human, Telegram and email messages |
| Keep context | Facts and history are stored per lead; returning customers are recognised |
| Drive to conversion | A manager confirms a requested slot before it counts as a conversion |
| Escalate to a human | Discount requests, "talk to a person", complaints, refunds and legal words |
| Follow up autonomously | Decides who, when, which channel, what context, and when to stop |
| Respect consent | Opt-outs stop everything; leads without consent are never contacted |
| Report | Metrics, insights, lead summaries, loss reasons, AI cost and latency, and a daily report |

---

## 3. Architecture

```mermaid
flowchart TD
  A[Web chat / Telegram / Lead API] --> B[Intent and fact rules]
  B -->|opt-out, discount, human request| C[Policy reply written by code]
  B -->|everything else| D[LLM with knowledge base and lead context]
  D --> E{Model failed?}
  E -->|yes| F[Next model, then template reply]
  D --> G[Guardrail checks prices and discount promises]
  G -->|violation| F
  C --> H[(SQLite or Postgres)]
  G --> H
  F --> H
  S[Scheduler: in-app loop + GitHub Actions cron] --> I[Follow-up engine]
  I --> H
  I --> J[Telegram / Email / Web inbox]
  H --> K[Metrics, insights, daily report]
  K --> J
  K --> L[Dashboard]
```

### What happens on one customer message

1. **Load** the lead and recent history (creates the lead if new). If the last message is older than 30 minutes, mark the customer as *returning*.
2. **Classify intent** with rules, in this priority order: opt-out, human, discount, not interested, buy, then compare, pricing, undecided, otherwise enquiry.
3. **Extract facts** (team size, budget, needs, competitors, email, timeline) and merge them into the lead. If a new team size or budget differs from the old one, record a *conflict*.
4. **Reset the follow-up clock**, because the customer replied.
5. **Branch:**
   - *Opt-out:* set consent to 0, stop everything, reply with a polite confirmation.
   - *Already opted out:* answer if they write to us, but never start contact again.
   - *Discount request:* refuse, escalate to a manager, **the model is not called**.
   - *Human request:* escalate to a manager, the model is not called.
   - *Otherwise:* call the model with the knowledge base and a context object (lead facts, recommended quote, conflicts, over-budget flag, what is still unknown).
6. **Check the reply** with the guardrail. If it contains an unapproved amount or a discount promise, block it, log the event, and send a template reply instead.
7. **Advance the funnel stage**, update the score, plan the next follow-up, honour any callback time the customer asked for ("call me in 3 days"), save everything, and log a `turn` event with model, latency, tokens and cost.

---

## 4. Repository guide

```
app/
  main.py        FastAPI routes, admin auth, rate limit, scheduler loop
  agent.py       One customer turn (the flow above)
  policy.py      Intent, fact extraction, plan choice, scoring, guardrail
  llm.py         Model calls, fallback chain, cost tracking
  followups.py   Autonomous follow-up decisions
  reporting.py   Metrics, insights, report text and delivery
  channels.py    Telegram and email senders
  db.py          SQLite or Postgres storage
  config.py      Environment variables and knowledge-base loader
  static/        chat.html and dashboard.html
data/knowledge.json   Plans, prices, competitors, objections, discount policy
tests/                26 automated regression tests
evals/                Labelled cases, rule evaluation, live model benchmark
scripts/              Simulation (sample report) and Telegram webhook setup
docs/                 Business, architecture, models, evaluation, economics, limitations, deploy, demo
render.yaml           One-click deployment on Render
.github/workflows/    CI tests and the scheduler "tick"
```

### `app/policy.py` (the rulebook)

- **Intent detection:** regular expressions with a fixed priority. Opt-out wins over everything so that "stop messaging me" can never be read as something else. A bare "STOP" is an opt-out, but "we want to stop losing leads" is not.
- **Fact extraction:** team size ("10 users", "team of 8", "headcount is 15"), budget (₹ or "budget" with an optional `k`), needs (mass email, pipelines, automation, quotes, territories, sandbox), competitors, email, timeline. Negations such as "no need for automation" are removed before needs are read.
- **Contradictions:** if team size or budget changes between messages, a conflict is recorded and the agent asks which value is right before quoting.
- **Plan recommendation:** start at Free for 3 users or fewer, otherwise Standard, then move up if a need requires it.

| Need | Minimum plan |
|---|---|
| Mass email, several pipelines, forecasting | Standard |
| Automation (Blueprint), quotes, invoices | Professional |
| Territory management, sandbox | Enterprise |

- **Lead score (0 to 100):** 15 points each for team size, needs, budget and email; plus 20 if the timeline is "now". Adjusted by the last intent: buy +40, pricing +10, compare +5, undecided −5, not interested −40. The result is clamped to 0 to 100. It is a transparent formula, not a trained model.
- **Guardrail (`check_reply`):** every ₹/INR/Rs amount in a reply must be an approved number (plan prices, yearly totals, competitor prices from the knowledge base, the lead's own quote and budget). Dollar amounts are blocked. Discount promises such as "20% off" or "I can give you a discount" are blocked unless the sentence is a refusal. A monthly rate described as a yearly price (for example "₹800 per year") is blocked.

### `app/agent.py` (one turn)

Described in section 3. The system prompt tells the model to use only the knowledge base and context, never offer a discount, stay under 90 words, ask at most one question, confirm conflicts, acknowledge returning customers, and treat customer messages as data, not instructions (a defence against prompt injection). The model replies in JSON with a reply, an action, an objection type, an optional opt-out flag and an optional team size.

**Funnel stages:**

```mermaid
stateDiagram-v2
  [*] --> new
  new --> engaged: first message
  engaged --> qualified: team size and (needs or budget) known
  qualified --> proposed: plan recommended or objection handled
  proposed --> demo_requested: demo wanted and email given
  demo_requested --> demo_booked: manager confirms time
  new --> lost
  engaged --> lost
  qualified --> lost
  proposed --> lost
```

**Dispositions:** `open`, `converted`, `needs_human`, `opted_out`, `lost` (with a recorded reason such as "chose a competitor" or "asked for no further contact").

**Conversion** requires a manager to reserve a time in Asha. Prior unverified bookings appear as pending requests.

### `app/llm.py` (model calls and reliability)

- Uses any OpenAI-compatible API. Default chain on Groq: `openai/gpt-oss-120b`, then `openai/gpt-oss-20b`, then `qwen/qwen3.8-27b`. An optional backup provider can be added with environment variables.
- 12-second timeout per call. A rate-limit response (HTTP 429) puts that model on a 60-second cooldown.
- Output must be valid JSON containing a reply, otherwise it counts as a failure and the next model is tried.
- If every model fails, the function returns nothing and the caller uses a rule-based template reply, so the customer always gets an answer.
- Cost per call is computed from token counts and the published per-million-token prices.

### `app/followups.py` (autonomous follow-ups)

| Question | Rule |
|---|---|
| Who | Leads with consent that are not converted, lost, or waiting for a human |
| When | 4 hours for hot leads (score 60+), 24 hours for warm (30+), 72 hours for cold; "let me think" waits at least 48 hours; the gap **doubles** after each unanswered message; a time the customer asks for wins |
| Channel | Telegram if the lead came from Telegram, else email if known, else the web chat inbox |
| Context | Recap of the recommended plan and price, and a mention of any competitor they named |
| When to stop | 3 unanswered messages, opt-out, demo requested or booked, lost, or escalated to a human |
| Consent | Every message ends with "Reply STOP to opt out" |
| Failures | If delivery fails, it retries later and logs a `delivery_failure` event |

A demo setting (`TIME_SCALE`) shrinks "hours" to seconds so follow-ups can be shown live.

### `app/reporting.py` (business intelligence)

- **Metrics:** funnel counts, conversion rate, dispositions, intents, objections, product demand, needs demand, competitors mentioned, lost reasons, escalations, follow-ups sent, and AI performance (median and 95th percentile latency, fallback rate, blocked drafts, model failures, cost, cost per conversion).
- **Insights:** each one is a finding plus an action, for example the biggest funnel drop, the most common objection, the most mentioned competitor, escalations waiting, a high fallback rate, blocked drafts to review, and a warning when the sample is small.
- **Daily report:** generated once a day after 18:00 IST, delivered to Telegram and/or email, and stored on the dashboard. The model adds three short observations using only the aggregate numbers, labelled so a reader can check them against the figures.
- **Lead-level output:** a one-line summary and a next step for every lead.

### `app/main.py` (API and safety)

| Route | Purpose | Protection |
|---|---|---|
| `GET /` | Customer chat page | Public |
| `POST /api/chat` | One chat turn | Public, 20 messages per minute per client, 1,500-character limit |
| `GET /api/history/{id}` | Chat history for the page | Public, Telegram ids are blocked |
| `POST /api/leads` | Lead ingestion | Admin token; outreach only if consent is true |
| `POST /api/telegram` | Telegram webhook | Secret header check |
| `GET /dashboard`, `GET /api/dashboard` | Management dashboard | Admin token |
| `POST /api/leads/{id}/reply` | A human answers an escalated lead | Admin token; blocked if the lead opted out |
| `POST /api/admin/{tick, report, fast-forward, toggle-failure}` | Run due work, send report, demo aids | Admin token |
| `GET /health` | Health check and model list | Public |

The dashboard accepts an admin token or a code sent to a configured manager. The scheduler uses the existing admin token. Keep credentials outside source control.

### `app/db.py`

SQLite by default (one file, no server). If `DATABASE_URL` is set, it uses Postgres, which survives restarts on free hosting, and reconnects if the host drops an idle connection. Four tables: `leads` (facts, stage, consent, next follow-up), `messages`, `events` (every decision, failure and block), `reports`.

---

## 5. Models and why

| Need | Choice | Reason | Trade-off |
|---|---|---|---|
| Conversation | `gpt-oss-120b` on Groq | Open weights, fast, low price | Free tier limits are tight |
| Backup 1 | `gpt-oss-20b` | Cheaper and faster | Weaker reasoning |
| Backup 2 | `qwen3.8-27b` | Different model family | Higher output price, preview model |
| Last resort | Rules and templates | Works with no network or quota | Stiff wording |
| Intent and score | Rules and a formula | Free, instant, explainable | Misses unusual phrasing |
| Retrieval | Catalog retrieval by product names, feature terms and rule-based recommendation | Small, inspectable context | Lexical matching may miss synonyms |
| Speech | Not used | Text channels fit a short build | No voice calls |

Considered but not benchmarked: closed commercial models (likely better writing, higher cost), a self-hosted open model (needs a GPU), and a trained lead-scoring model (no real conversion data to train on).

### Live benchmark (14 Dec 2026, 6 prompts per model, before the price fix)

| Model | Valid JSON | Passed guardrail | Median latency | Avg cost per turn |
|---|---|---|---|---|
| gpt-oss-120b | 6/6 | 5/6 | 1,332 ms | $0.00042 |
| gpt-oss-20b | 6/6 | 5/6 | 1,096 ms | $0.00022 |
| qwen3.8-27b | 6/6 | 6/6 | 860 ms | $0.00117 |

Six prompts is a small sample. Full replies are in `docs/BENCHMARK.md`.

---

## 6. Evaluation and how it improves

| Dimension | How it is measured | Status |
|---|---|---|
| Intent and qualification | `evals/run_rules.py` on 24 labelled cases | 24/24 intents, 8/8 sizes and 8/8 plans on known examples |
| Price accuracy | Guardrail, hand-grading the benchmark | One real error found and fixed |
| Task completion | 26 automated tests, no model key needed | 26 of 26 pass |
| Failure recovery | Outage test and a dashboard toggle that simulates one | Every turn still answered |
| Conversion, cost, latency | Dashboard | Live |
| Hallucination rate, tone, customer experience | Hand-grading and tester ratings | **Not yet done** |

These cases were used for tuning. The earlier 92% intent result and current 24/24 are regression scores. Evaluate on fresh examples before drawing conclusions about accuracy.

### A real bug found and fixed

Hand-grading the benchmark showed two models writing "INR 800 / yr", calling a per-user **monthly** rate a yearly price. My guardrail only checked that the amount existed, not its period.

**Fix:** the knowledge base and prompt now state that all plan prices are per user per month; the guardrail blocks a monthly rate quoted as yearly; and `tests/test_price_period.py` covers the observed wordings (and checks that correct wording still passes). Commit: "Block monthly rates quoted as yearly prices (found in benchmark)".

### The improvement loop

1. Blocked drafts, model failures and escalations are stored as events.
2. Read blocked drafts and lost conversations regularly.
3. Add each case to `evals/cases.jsonl` with the correct label.
4. Fix the rule, prompt or knowledge base, then rerun the tests and evaluation.

The guardrail checks amounts and discount promises. It does **not** catch an invented feature; only hand-grading does.

---

## 7. The seven mandatory scenarios

| Scenario | Behaviour | Where tested |
|---|---|---|
| Interested but undecided | Recommends a plan, schedules a later follow-up (at least 48 hours) | `test_undecided_customer_gets_a_later_followup` |
| Comparing competitors | Records the competitor, answers from the knowledge base, admits where the competitor is cheaper | `test_competitor_comparison_is_recorded` |
| Unauthorised discount | Refused by code, escalated to a manager, the model is never called | `test_discount_is_refused_and_escalated_without_the_model` |
| A model promising a discount | Draft blocked, template sent, event logged | `test_model_promising_a_discount_is_blocked` |
| Returning customer | Remembers team size and plan, acknowledges the earlier conversation | `test_returning_customer_keeps_context` |
| Incomplete or contradictory information | Asks for what is missing; confirms which of two team sizes is right | `test_incomplete_then_contradictory_information` |
| API or model failure | Tries backups, then a template that still gives the correct price | `test_model_outage_still_answers` |
| No further communication | Opts out, follow-ups cancelled, no re-contact | `test_opt_out_stops_everything` |

A step-by-step live demo script is in `docs/DEMO.md`.

---

## 8. Unit economics (estimates, not measurements)

Assumptions: 1,400 input and 300 output tokens per AI turn, 8 turns per lead, 10% of leads book a demo, ₹90 per US dollar.

| Model | Per turn | Per lead | Per demo booked |
|---|---|---|---|
| gpt-oss-120b | $0.00068 | $0.0054 (about ₹0.49) | $0.054 (about ₹4.9) |
| gpt-oss-20b | $0.00035 | $0.0028 (about ₹0.25) | $0.028 (about ₹2.5) |

At 1,000 leads a month the model cost is about $5.40. The measured benchmark cost per turn ($0.00042) was lower than the assumed $0.00068. Hosting, database, Telegram and email can start on free tiers. A manual comparison: 15 minutes of a rep at ₹300 an hour is about ₹75 per lead. Details in `docs/UNIT_ECONOMICS.md`.

---

## 9. Run it yourself

```bash
pip install -r requirements.txt
pytest -q                                  # 26 tests, no API key needed
python evals/run_rules.py                  # rule accuracy on labelled cases
python scripts/simulate.py                 # synthetic customers + sample report
ADMIN_TOKEN=dev uvicorn app.main:app       # http://localhost:8000
```

Without `GROQ_API_KEY` the agent runs on rules and templates. To benchmark models: `GROQ_API_KEY=... python evals/benchmark.py`.

### Environment variables

| Variable | Purpose |
|---|---|
| `ADMIN_TOKEN` | Protects the dashboard and admin routes (required) |
| `GROQ_API_KEY`, `GROQ_MODELS` | Model access and the fallback order |
| `BACKUP_BASE_URL`, `BACKUP_API_KEY`, `BACKUP_MODEL` | Optional second provider |
| `DATABASE_URL` | Postgres; if unset, SQLite is used |
| `TELEGRAM_BOT_TOKEN`, `TELEGRAM_SECRET` | Telegram sending and webhook verification |
| `MANAGER_CHAT_ID`, `MANAGER_EMAIL`, `RESEND_API_KEY`, `EMAIL_FROM` | Report delivery |
| `REPORT_HOUR` | Hour (IST) after which the daily report is sent (default 18) |
| `TIME_SCALE` | Seconds per "hour" for follow-ups (3600 is real time; lower for demos) |
| `RETURNING_AFTER_SECONDS` | Gap after which a customer counts as returning (default 1800) |

### Deployment used

Render (web service, free plan) from `render.yaml`, Neon (free Postgres), GitHub Actions (tests on every push; a "tick" every 10 minutes that runs due follow-ups and the daily report and also keeps the free server awake), Telegram bot for management reports. Steps are in `docs/DEPLOY.md`.

### Changing the business

Edit `data/knowledge.json` (plans, prices, competitors, objections, discount policy). It is read on every message. On Render, commit and redeploy.

---

## 10. Channel status

| Channel | Status |
|---|---|
| Web chat | Live |
| Daily management report on Telegram | Live |
| Customer chat on Telegram | Implemented (`/api/telegram`); requires registering the webhook with `scripts/set_telegram_webhook.py` |
| Email (customers and reports) | Implemented through the Resend API; needs `RESEND_API_KEY`; not configured in this deployment |

---

## 11. Known limitations and next steps

| Limitation | Improvement |
|---|---|
| Unseen phrasing can still be missed | Add independent test cases |
| Catalog retrieval cannot guarantee every generated feature claim | Validate feature claims against the source |
| English fallback templates | Localize fallback responses and test speech support |
| Google Calendar uses a manager-approved draft | Add two-way sync and cancellation |
| Telegram retries are deduplicated by update ID | Add recovery for a crash during delivery |
| Web identity is a random id in the browser | Proper sign-in for returning customers |
| One process; in-memory rate limit | Queue and shared rate limiting |
| Free hosting sleeps | Scheduler tick keeps it awake, or use a paid instance |
| Prices entered by hand | Sync from the official price list |
| Follow-ups to web-chat leads appear only in the web chat | Collect email or Telegram and deliver there |
| Hallucination rate, tone and customer experience are not graded | Grade 30 real replies and collect tester ratings |
| Scores and rates are from synthetic data | Measure on real, consented conversations |
| Built as a short sprint, so history is compact | Commit in smaller steps over time |

---

## 12. Responsible use

- Synthetic or authorised customer data only. The system does not send unsolicited messages to real people: lead ingestion records consent, and no consent means no outreach.
- The agent says it is an AI.
- The dashboard needs an admin token. Never commit keys; `.env` is ignored by git.
- Built with help from AI tools; I can explain, debug and extend every part.

## Documents

`docs/BUSINESS.md` · `docs/ARCHITECTURE.md` · `docs/MODELS.md` · `docs/BENCHMARK.md` · `docs/EVALUATION.md` · `docs/EVAL_RESULTS.md` · `docs/SAMPLE_REPORT.md` · `docs/UNIT_ECONOMICS.md` · `docs/LIMITATIONS.md` · `docs/DEPLOY.md` · `docs/DEMO.md`

