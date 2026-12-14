"""Regression test for errors found by hand-grading the live benchmark."""
import pytest
from app import policy
from app.config import knowledge

@pytest.mark.parametrize("reply", [
    "The Standard plan is just INR 800 / yr (GST extra).",
    "Standard is ₹1,300 per month or ₹800 per year, GST extra.",
    "It costs INR 2,100 per user per month or INR 1,400 per user per year.",
    "The Standard plan is ₹800\u202fper user per year.",
])
def test_monthly_rate_quoted_as_yearly_is_blocked(reply):
    assert policy.check_reply(reply, knowledge())

@pytest.mark.parametrize("reply", [
    "Standard is ₹800 per user per month, billed annually.",
    "For 10 users that is ₹14,000 per month (₹168,000 per year).",
    "₹800 per user per month on annual billing, or ₹1,300 monthly.",
])
def test_correct_price_wording_passes(reply):
    kb = knowledge()
    q = policy.quote("Professional", 10, kb)  # the live path always passes the lead's quote
    assert not policy.check_reply(reply, kb, q)
