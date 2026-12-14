# AI evaluation framework

| Dimension | How it is measured | Target | Status |
|---|---|---|---|
| Intent and qualification accuracy | `evals/run_rules.py` on labelled cases | ≥90% on unseen cases | see EVAL_RESULTS.md (tuned set) |
| Product and price accuracy | guardrail check, hand grading of BENCHMARK.md | 0 wrong prices | run benchmark |
| Hallucination rate | hand-grade 30 real replies | <3% | to do |
| Objection handling, tone | 1-5 rubric: acknowledges, answers, next step | ≥4 | to do |
| Task completion | scenario tests | all pass | 15/15 offline |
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
