# System architecture

```mermaid
flowchart LR
  C[Web chat / Telegram / Lead API] --> R[Intent and fact rules]
  R -->|opt-out, discount, human| P[Policy replies]
  R -->|everything else| L[LLM with knowledge base]
  L --> F{Fails?}
  F -->|yes| B[Next model, then template]
  L --> G[Guardrail: prices and discounts]
  P --> D[(SQLite or Postgres)]
  G --> D
  B --> D
  S[Scheduler or cron tick] --> D
  S --> N[Telegram / Email / Web inbox]
  D --> RP[Metrics, insights, daily report]
  RP --> N
```

| File | Job |
|---|---|
| `app/agent.py` | One turn: understand, decide, write, check, record |
| `app/policy.py` | Intent, fact extraction, plan choice, guardrail |
| `app/llm.py` | Model fallback chain, timeouts, cost tracking |
| `app/followups.py` | Who, when, which channel, when to stop |
| `app/reporting.py` | Metrics, insights, report delivery |
| `data/knowledge.json` | Products, prices, competitors, policy (edit to change the business) |

## Key decision
The model writes sentences; code makes decisions. Price, plan, discounts, consent and funnel stage never depend on model output alone. The model can only add an opt-out or a missing team size, and both are conservative.

## Tools the agent performs
Price quote, plan recommendation, demo slot proposal, follow-up and callback scheduling, escalation, Telegram and email messages. These are chosen by code from intent and the model's `action`, not through native function calling, which keeps one model call per turn.

## Follow-up logic
- **Who:** consenting leads that are not converted, lost or waiting for a person.
- **When:** 4 h (hot), 24 h (warm), 72 h (cold), doubling each time; "let me think" waits at least 48 h; a requested time wins.
- **Channel:** Telegram if the lead came from it, else email if known, else the web chat inbox.
- **Stop:** 3 unanswered messages, opt-out, demo booked, lost.

## Data model
`leads` (facts, stage, consent, next follow-up), `messages`, `events` (every decision, failure and block), `reports`.
