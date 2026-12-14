# AI Sales Agent (Zoho CRM demo)

Qualifies leads, recommends a plan, handles objections, follows up on its own and reports to management. Student project; not affiliated with Zoho; synthetic data only.

**Live URL:** _add after deployment_

```
pip install -r requirements.txt
pytest -q
ADMIN_TOKEN=dev uvicorn app.main:app
```
Without `GROQ_API_KEY` it runs on rules and templates.

| Deliverable | Where |
|---|---|
| Business problem and solution | docs/BUSINESS.md |
| Architecture | docs/ARCHITECTURE.md |
| Model selection and benchmarks | docs/MODELS.md, docs/BENCHMARK.md (generated) |
| Evaluation framework and results | docs/EVALUATION.md, docs/EVAL_RESULTS.md |
| Dashboard | `/dashboard` |
| Sample report | docs/SAMPLE_REPORT.md |
| Unit economics | docs/UNIT_ECONOMICS.md |
| Limitations | docs/LIMITATIONS.md |
| Deployment and demo | docs/DEPLOY.md, docs/DEMO.md |

Built with help from AI tools.
