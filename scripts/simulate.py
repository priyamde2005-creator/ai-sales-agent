"""Creates synthetic customers and a sample management report, without any model key."""
import os, sys, tempfile
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
for k in ("GROQ_API_KEY", "BACKUP_API_KEY", "DATABASE_URL", "TELEGRAM_BOT_TOKEN", "RESEND_API_KEY"):
    os.environ.pop(k, None)
os.environ["DB_PATH"] = str(Path(tempfile.mkdtemp()) / "sim.db")
from app import agent, reporting

PEOPLE = {
    "Ravi (synthetic)": ["We are 10 users and need automation", "I want a demo", "ravi@example.com"],
    "Meera (synthetic)": ["We are 6 people using Excel", "Let me think about it"],
    "Arjun (synthetic)": ["HubSpot is free, why you? We are 2 users"],
    "Sana (synthetic)": ["We are 25 users and need territory management", "Give me a discount"],
    "Karan (synthetic)": ["What does it cost?", "We are 5 people", "Actually 40 people", "Please stop messaging me"],
    "Divya (synthetic)": ["We are 8 users, need bulk email", "I'm not interested, we chose Freshsales"],
}
for name, turns in PEOPLE.items():
    lead = None
    for text in turns:
        lead = agent.handle(lead, text, name)["lead_id"]
body = reporting.build(commentary=False)
note = "> Sample from 6 synthetic customers, run without a model (template replies, so AI metrics show fallback).\n\n"
(ROOT / "docs" / "SAMPLE_REPORT.md").write_text(note + body + "\n")
print(body)
