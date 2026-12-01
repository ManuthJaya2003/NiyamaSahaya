import json

from app.agents.payslip_extractor import (
    ALL_FIELDS,
    extract_payslip,
    parse_payslip,
    to_evidence,
)


def entry(value, confidence=0.95):
    return {"value": value, "confidence": confidence}


GOOD = {
    "basic": entry(45000),
    "total_earnings": entry("45,000.00"),
    "ot_paid": entry(0),
    "epf_employee": entry(3600),
    "epf_employer": entry(5400),
    "etf_employer": entry(1350),
    "net_pay": entry("Rs. 41,400"),
    "pay_period": entry("2026-11"),
}


def by_name(extraction):
    return {f.name: f for f in extraction.fields}


def test_all_fields_present_and_clean():
    ex = parse_payslip(json.dumps(GOOD))
    assert [f.name for f in ex.fields] == list(ALL_FIELDS)
    assert not any(f.needs_review for f in ex.fields)


def test_numbers_are_coerced_from_text():
    f = by_name(parse_payslip(json.dumps(GOOD)))
    assert f["total_earnings"].value == 45000.0
    assert f["net_pay"].value == 41400.0


def test_zero_overtime_is_kept_not_treated_as_missing():
    f = by_name(parse_payslip(json.dumps(GOOD)))
    assert f["ot_paid"].value == 0.0
    assert f["ot_paid"].needs_review is False


def test_low_confidence_needs_review():
    f = by_name(parse_payslip(json.dumps({**GOOD, "basic": entry(45000, 0.5)})))
    assert f["basic"].needs_review is True


def test_missing_field_is_null_and_flagged():
    data = {k: v for k, v in GOOD.items() if k != "epf_employer"}
    f = by_name(parse_payslip(json.dumps(data)))
    assert f["epf_employer"].value is None
    assert f["epf_employer"].needs_review is True
    assert f["epf_employer"].confidence == 0.0


def test_ambiguous_number_text_is_not_guessed():
    f = by_name(parse_payslip(json.dumps({**GOOD, "basic": entry("45,000 or 54,000")})))
    assert f["basic"].value is None
    assert f["basic"].needs_review is True


def test_currency_prefix_and_decimals():
    f = by_name(parse_payslip(json.dumps({**GOOD, "basic": entry("LKR 1,234.50")})))
    assert f["basic"].value == 1234.5


def test_unparseable_number_is_flagged():
    f = by_name(parse_payslip(json.dumps({**GOOD, "basic": entry("n/a")})))
    assert f["basic"].value is None
    assert f["basic"].needs_review is True


def test_confidence_is_clamped():
    f = by_name(parse_payslip(json.dumps({**GOOD, "basic": entry(1, 7)})))
    assert f["basic"].confidence == 1.0


def test_unknown_keys_and_pii_are_dropped():
    data = {**GOOD, "nic": entry("199012345678"), "phone": entry("0771234567")}
    names = {f.name for f in parse_payslip(json.dumps(data)).fields}
    assert names == set(ALL_FIELDS)


def test_garbage_output_yields_all_fields_flagged():
    ex = parse_payslip("sorry I cannot read this")
    assert len(ex.fields) == len(ALL_FIELDS)
    assert all(f.needs_review for f in ex.fields)


def test_fenced_json_is_accepted():
    ex = parse_payslip("```json\n" + json.dumps(GOOD) + "\n```")
    assert by_name(ex)["basic"].value == 45000.0


def test_extract_uses_generate_and_image():
    seen = {}

    def fake(prompt, data, mime):
        seen["mime"] = mime
        seen["data"] = data
        return json.dumps(GOOD)

    ex = extract_payslip(b"img", "image/jpeg", fake)
    assert seen == {"mime": "image/jpeg", "data": b"img"}
    assert ex.document_type == "payslip"


def test_corrections_override_and_mark_confirmed():
    ex = parse_payslip(json.dumps({**GOOD, "basic": entry(None)}))
    evidence = to_evidence(ex, {"basic": 46000, "nic": "should be ignored"})
    assert evidence.fields["basic"] == 46000
    assert "nic" not in evidence.fields
    assert evidence.confirmed_by_user is True
