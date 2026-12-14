import os, sys, pytest
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
from app import db, llm, main

@pytest.fixture(autouse=True)
def clean(tmp_path, monkeypatch):
    for k in ("GROQ_API_KEY", "BACKUP_API_KEY", "TELEGRAM_BOT_TOKEN", "RESEND_API_KEY", "TIME_SCALE", "RETURNING_AFTER_SECONDS"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setenv("DB_PATH", str(tmp_path / "t.db"))
    monkeypatch.setenv("ADMIN_TOKEN", "test-token")
    monkeypatch.setenv("SCHEDULER", "off")
    if os.environ.get("TEST_DATABASE_URL"):
        monkeypatch.setenv("DATABASE_URL", os.environ["TEST_DATABASE_URL"])
        db.reset()
        for t in ("leads", "messages", "events", "reports"):
            db.run(f"DELETE FROM {t}")
    else:
        monkeypatch.delenv("DATABASE_URL", raising=False)
        db.reset()
    llm._down_until.clear()
    llm.forced_failure = False
    main._hits.clear()
    yield
    db.reset()
