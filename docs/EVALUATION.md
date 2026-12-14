# AI evaluation framework

| Dimension | How it is measured | Target | Status |
|---|---|---|---|
| Intent and qualification accuracy | `evals/run_rules.py` on labelled cases | ≥90% on unseen cases | see EVAL_RESULTS.md (tuned set) |
| Product and price accuracy | guardrail check, hand grading of BENCHMARK.md | 0 wrong prices | monthly-as-yearly error found and fixed |
| Hallucination rate | hand-grade 30 real replies | <3% | to do |
| Objection handling, tone | 1-5 rubric: acknowledges, answers, next step | ≥4 | to do |
| Task completion | scenario tests | all pass | 22/22 tests pass offline |
| Conversion rate | `demo_booked` / leads | baseline first | synthetic only |
| Cost per turn and conversion | dashboard | see UNIT_ECONOMICS.md | live once deployed |
| Failure recovery | outage test and dashboard toggle | every turn answered | tested |
| Customer experience | 1-5 rating from testers | ≥4 | to do |

## Finding wrong behaviour and improving
1. Blocked drafts, model failures and escalations are stored as events.
2. Each week, read blocked drafts and lost conversations.
3. Add the message to `evals/cases.jsonl` with the correct label.
4. Fix the rule, prompt or knowledge base; rerun tests and evals.

## Limits of the guardrail
It checks rupee and dollar amounts and discount promises. It does **not** catch invented features; only hand grading does.

## Failure found in the live benchmark (14 Dec 2026)
Hand-grading `docs/BENCHMARK.md` showed replies from `gpt-oss-120b` and `gpt-oss-20b` calling a per-user **monthly** rate a yearly price (for example "INR 800 / yr"). The guardrail only checked that the amount existed, not its period.

Fix: the knowledge base and system prompt now state the price period, the guardrail blocks a monthly rate quoted as yearly, and `tests/test_price_period.py` covers the observed replies. `BENCHMARK.md` shows results from before the fix.
