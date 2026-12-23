import os
import sys
import tempfile

import pytest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

os.environ["LLM_MODE"] = "mock"
os.environ["EMBED_MODE"] = "mock"
os.environ["AUDIT_LOG_FILE"] = os.path.join(
    tempfile.mkdtemp(prefix="fintrust-audit-"), "audit_log.jsonl")

from app.models import ComplaintSubmission  # noqa: E402
from app.runtime_interface import reset_runtimes  # noqa: E402
from app.store import reset_stores  # noqa: E402


@pytest.fixture(autouse=True)
def clean_stores():
    reset_stores()
    reset_runtimes()
    yield
    reset_stores()
    reset_runtimes()


@pytest.fixture
def reference_submission() -> ComplaintSubmission:
    """The synthetic reference case BFS-FRD-1001 / CUST-1024 / TXN-98765."""
    return ComplaintSubmission(
        case_id="BFS-FRD-1001",
        customer_id="CUST-1024",
        transaction_id="TXN-98765",
        complaint_text=(
            "I did not authorize this ₹45,000 online card payment. "
            "I was in Bengaluru at the time and do not recognize the merchant."
        ),
        allegation_type=None,
        reported_location="Bengaluru",
    )
