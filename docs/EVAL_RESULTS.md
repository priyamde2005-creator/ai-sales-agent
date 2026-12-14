# Rule-layer evaluation

24 hand-written cases, including phrasings the rules were not built for.

| Metric | Correct | Accuracy |
|---|---|---|
| intent | 22/24 | 92% |
| team_size | 7/8 | 88% |
| plan | 7/8 | 88% |

## Failures (kept on purpose as the improvement backlog)

- intent: "Could you set up a walkthrough for us?" expected buy, got enquiry
- intent: "Hmm, I'll have to sleep on it" expected undecided, got enquiry
- team_size: "There are twenty of us and we need automation" expected 20, got None
- plan: "There are twenty of us and we need automation" expected Professional, got None

## Improvement history

| Run | Intent | Team size | Plan |
|---|---|---|---|
| First run | 19/24 (79%) | 6/8 (75%) | 5/8 (62%) |
| After rule fixes | see table above | | |

The fixes were made after seeing these cases, so the second score is not an independent measure. Add new unseen messages before claiming accuracy.
