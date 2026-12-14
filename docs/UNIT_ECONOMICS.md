# Estimated unit economics

Estimates, not measurements. Replace with dashboard numbers after real test conversations.

**Assumptions:** 1,400 input and 300 output tokens per AI turn; 8 AI turns per lead; 10% of leads book a demo; ₹90 per USD.

| Model | Per turn | Per lead | Per demo booked |
|---|---|---|---|
| gpt-oss-120b | $0.00068 | $0.0054 (₹0.49) | $0.054 (₹4.9) |
| gpt-oss-20b | $0.00035 | $0.0028 (₹0.25) | $0.028 (₹2.5) |

At 1,000 leads a month, model cost is about $5.4 (₹490). Hosting, database, Telegram and email can start on free tiers. A production setup would add paid hosting, and a person's time for escalations.

**Comparison (assumed):** 15 minutes of a rep at ₹300 an hour is ₹75 per lead.

**Free-tier capacity:** reports in Dec 2026 put Groq's free tier at about 200,000 tokens a day per model (roughly 115 turns), and one source says requests are being cut to 100 a day. Check your Groq console before the demo.
