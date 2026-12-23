from app.llm_client import MockLLM
from app.models import AllegationType, ComplaintSubmission


def ext(text, allegation=None, location=None):
    sub = ComplaintSubmission(
        customer_id="CUST-1024", transaction_id="TXN-98765",
        complaint_text=text, allegation_type=allegation,
        reported_location=location)
    return MockLLM().extract_complaint(sub)


def test_unauthorized_detection():
    e = ext("I did not authorize this charge at all.")
    assert e.allegation_type == AllegationType.UNAUTHORIZED


def test_duplicate_detection():
    e = ext("I was charged twice for the same purchase.")
    assert e.allegation_type == AllegationType.DUPLICATE


def test_suspicious_default_when_no_keywords():
    e = ext("There is a charge I do not recognize on my statement.")
    assert e.allegation_type == AllegationType.SUSPICIOUS


def test_amount_and_location_extraction():
    e = ext("A payment of ₹45,000 appeared; I was in Bengaluru.")
    assert e.amount == 45000.0
    assert e.claimed_location == "Bengaluru"


def test_unknown_fields_flagged():
    e = ext("Something is wrong.")
    assert "amount" in e.unknown_fields
    assert "claimed_location" in e.unknown_fields


def test_explicit_allegation_overrides_keywords():
    e = ext("charged twice", allegation=AllegationType.UNAUTHORIZED)
    assert e.allegation_type == AllegationType.UNAUTHORIZED
