# Known limitations and improvements

| Limitation | Improvement |
|---|---|
| Rules miss unusual phrasing ("twenty of us", "walkthrough") | Use a model classifier and more labelled cases |
| Guardrail cannot catch invented features | Retrieval with citations, second-model check |
| English only | Add Hindi and Hinglish tests |
| Demo slot is proposed, not booked in a calendar | Calendar API |
| Telegram messages can be processed twice on retries | Store update ids |
| Web chat identity is a random id in the browser | Proper sign-in for returning customers |
| One process, simple in-memory rate limit | Queue and shared rate limiting |
| Free hosting sleeps | Cron tick (included) or paid instance |
| Prices entered by hand | Sync from the official price list |
| Without email or Telegram, follow-ups and reports stay in the web app | Configure a channel |
