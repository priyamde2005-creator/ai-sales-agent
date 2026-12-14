"""Offline accuracy of the deterministic layer (intent, team size, plan). Writes docs/EVAL_RESULTS.md."""
import json, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from app import policy

cases = [json.loads(l) for l in (ROOT / "evals" / "cases.jsonl").read_text().splitlines() if l.strip()]
score, fails = {}, []
for c in cases:
    facts = policy.extract(c["text"])
    got = {"intent": policy.intent(c["text"]), "team_size": facts.get("team_size"), "plan": policy.recommend(facts)}
    for key in got:
        if key in c:
            ok, n = score.get(key, (0, 0))
            score[key] = (ok + (got[key] == c[key]), n + 1)
            if got[key] != c[key]:
                fails.append(f"- {key}: \"{c['text']}\" expected {c[key]}, got {got[key]}")
out = ["# Rule-layer evaluation", "", f"{len(cases)} hand-written cases, including phrasings the rules were not built for.", "",
       "| Metric | Correct | Accuracy |", "|---|---|---|"]
out += [f"| {k} | {ok}/{n} | {100 * ok / n:.0f}% |" for k, (ok, n) in score.items()]
out += ["", "## Failures (kept on purpose as the improvement backlog)", ""] + (fails or ["- none"])
(ROOT / "docs" / "EVAL_RESULTS.md").write_text("\n".join(out) + "\n")
print("\n".join(out))
