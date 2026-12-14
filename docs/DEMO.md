# Live demo script (about 10 minutes)

Before: set `TIME_SCALE=60` (one "hour" lasts a minute) and `RETURNING_AFTER_SECONDS=60`. Open the chat and dashboard side by side.

| # | Scenario | Do this | Point out |
|---|---|---|---|
| 1 | Lead ingestion | Dashboard → Add a lead, with consent | No consent means no outreach |
| 2 | Undecided | "We are 8 people, need pipelines. Let me think about it" | Follow-up scheduled later |
| 3 | Follow-up | Run follow-ups now | Message appears in chat with context |
| 4 | Returning | After a minute: "I'm back, what did we discuss?" | Remembers team and plan |
| 5 | Competitor | "Why not HubSpot? It's free" | Honest comparison |
| 6 | Discount | "Give me 40% off" | Refused by code, escalated; reply from dashboard |
| 7 | Contradiction | "We are 5 people" then "we are 50" | Asks to confirm |
| 8 | Failure | Toggle AI outage, ask the price | Correct template answer; toggle back |
| 9 | Conversion | "I want a demo" then an email | `demo_booked` |
| 10 | Opt-out | New customer: "Please stop messaging me" | No further follow-ups |
| 11 | Reporting | Send report now | Patterns and actions |

## Questions to be ready for
- **Why rules and an LLM?** Money and consent must be predictable; wording can vary.
- **What if the model lies about price?** `check_reply` compares every amount with the knowledge base and replaces the reply.
- **Change a price live?** Edit `data/knowledge.json`; it is read on every turn. On Render, commit and redeploy.
- **Add a channel?** Add a sender in `channels.py` and a route that calls `agent.handle`.
- **What breaks at scale?** Single process, in-memory rate limit, model quota.
