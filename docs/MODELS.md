# Model selection

| Need | Choice | Why | Trade-off |
|---|---|---|---|
| Conversation | `openai/gpt-oss-120b` on Groq | Open-weight, fast hosting, low price | Free tier limits are tight |
| Backup 1 | `openai/gpt-oss-20b` | Cheaper and faster | Weaker reasoning |
| Backup 2 | `qwen/qwen3.8-27b` | Different model family | Much higher output price; preview |
| Last resort | Rules and templates | Works with no network or quota | Stiff wording |
| Intent and lead score | Regex rules plus a score formula | Free, instant, explainable | Misses unusual phrasing |
| Retrieval | Whole knowledge base in the prompt | It is under 1,000 tokens | Needs retrieval if the catalogue grows |
| Speech | Not used | Text channels suit a 5-day build | No voice calls |

A second provider can be added with `BACKUP_BASE_URL`, `BACKUP_API_KEY`, `BACKUP_MODEL`; without it a Groq outage drops to templates.

## Alternatives considered (from published information, not benchmarked here)
- Closed models (OpenAI, Anthropic, Google): likely stronger writing, higher cost or different limits.
- Self-hosted open model: full control, but needs a GPU.
- Trained lead-scoring model: no real conversion data exists to train it.

## Prices used (USD per million tokens, input/output, checked 14 Dec 2026)
gpt-oss-120b 0.33/0.71 · gpt-oss-20b 0.17/0.36 · qwen3.8-27b 0.80/4.00

## Benchmark
Run `GROQ_API_KEY=... python evals/benchmark.py`; results are written to `docs/BENCHMARK.md`.
