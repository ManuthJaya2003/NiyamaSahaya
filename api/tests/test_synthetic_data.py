"""Shape and privacy checks for the invented synthetic fixtures."""

import json
import re
from pathlib import Path

from app.privacy import contains_sensitive, mask_text
from app.privacy.masking import _PHONE

ROOT = Path(__file__).resolve().parents[2]
COMPLAINTS = ROOT / "data" / "synthetic" / "complaints.json"
PAYSLIPS = ROOT / "data" / "synthetic" / "payslips.json"
DEMO_CASES = ROOT / "eval" / "demo_cases.json"

ISSUE_TYPES = {"unpaid_overtime", "unpaid_epf_etf", "wrongful_termination", "unknown"}
LANGUAGES = {"en", "si", "ta"}
PAY_FIELDS = (
    "basic",
    "allowances",
    "overtime_hours",
    "ot_paid",
    "total_earnings",
    "epf_employer",
    "epf_employee",
    "etf_employer",
    "net_pay",
)
# Old NIC: 9 digits + V/X; new NIC: 12 digits. Same pattern masking.py uses.
NIC_PATTERN = re.compile(r"(?<!\d)(?:\d{9}[VvXx]|\d{12})(?!\d)")


def _load(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def test_thirty_invented_complaints_with_valid_shape():
    complaints = _load(COMPLAINTS)
    assert len(complaints) == 30

    ids = [complaint["id"] for complaint in complaints]
    assert all(isinstance(item, str) and item.strip() for item in ids)
    assert len(set(ids)) == 30

    # Ids must not collide with the eval fixture cases.
    demo_ids = {case["id"] for case in _load(DEMO_CASES)["cases"]}
    assert not set(ids) & demo_ids

    assert {complaint["language"] for complaint in complaints} == LANGUAGES
    assert {complaint["issue_type"] for complaint in complaints} == ISSUE_TYPES

    for complaint in complaints:
        assert complaint["issue_type"] in ISSUE_TYPES
        assert complaint["language"] in LANGUAGES
        assert isinstance(complaint["text"], str) and complaint["text"].strip()
        assert isinstance(complaint["facts"], dict) and complaint["facts"]


def test_complaint_contacts_match_masking_patterns_and_get_masked():
    for complaint in _load(COMPLAINTS):
        contact = complaint["contact"]
        nic = contact["nic"]
        phone = contact["phone"]

        assert NIC_PATTERN.fullmatch(nic), nic
        assert _PHONE.fullmatch(phone), phone

        # The privacy helpers must actually catch both values...
        assert contains_sensitive(nic) is True
        assert contains_sensitive(phone) is True
        # ...and mask_text must remove the raw value.
        assert nic not in mask_text(nic)
        assert phone not in mask_text(phone)


def test_twenty_invented_payslips_with_coherent_numbers():
    payslips = _load(PAYSLIPS)
    assert len(payslips) == 20

    ids = [payslip["id"] for payslip in payslips]
    assert all(isinstance(item, str) and item.strip() for item in ids)
    assert len(set(ids)) == 20

    for payslip in payslips:
        assert isinstance(payslip["period"], str) and payslip["period"]
        assert isinstance(payslip["employer"], str) and payslip["employer"]
        for field in PAY_FIELDS:
            value = payslip[field]
            assert isinstance(value, (int, float)) and not isinstance(value, bool)
            assert value >= 0
        # Internally coherent: earnings add up and net pay is after employee EPF.
        assert abs(payslip["total_earnings"] - (payslip["basic"] + payslip["allowances"] + payslip["ot_paid"])) < 0.01
        assert abs(payslip["net_pay"] - (payslip["total_earnings"] - payslip["epf_employee"])) < 0.01
