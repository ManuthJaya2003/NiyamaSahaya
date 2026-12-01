import json

from app.agents.rule_compiler import compile_rules

GOOD = {
    "id": "etf.employer.rate",
    "scope": [],
    "applies_if": [{"fact": "etf_paid_by_employer", "op": "eq", "value": False}],
    "calculation": {"type": "etf_employer", "rate": 0.03},
    "required_documents": ["payslip"],
    "citation": {"clause": "s.5(1)", "page": 4},
    "question": {"fact": "etf_paid_by_employer", "en": "Does your employer pay ETF?"},
}


def fake(items):
    return lambda prompt, doc, mime: json.dumps(items)


def run(items, source_id="etf-act"):
    return compile_rules(b"pdf", "application/pdf", source_id, fake(items))


def test_valid_rule_becomes_draft_with_source_id():
    result = run([GOOD])
    assert result.errors == []
    rule = result.rules[0]
    assert rule.status == "draft"
    assert rule.citation.source_id == "etf-act"
    assert rule.citation.clause == "s.5(1)"


def test_model_cannot_approve_a_rule():
    sneaky = {**GOOD, "status": "approved", "reviewed_by": "gemini"}
    rule = run([sneaky]).rules[0]
    assert rule.status == "draft"
    assert rule.reviewed_by is None


def test_translations_are_reset_to_placeholders():
    item = {**GOOD, "question": {**GOOD["question"], "si": "machine text", "ta": "machine text"}}
    q = run([item]).rules[0].question
    assert (q.si, q.ta) == ("TO_TRANSLATE", "TO_TRANSLATE")


def test_missing_clause_stays_a_placeholder():
    item = {**GOOD, "citation": {"page": None}}
    assert run([item]).rules[0].citation.clause == "TO_VERIFY"


def test_invalid_rule_is_reported_and_skipped():
    bad = {**GOOD, "calculation": {"type": "overtime"}}
    result = run([bad, GOOD])
    assert len(result.rules) == 1
    assert len(result.errors) == 1


def test_duplicate_ids_are_skipped():
    result = run([GOOD, GOOD])
    assert len(result.rules) == 1
    assert "duplicate" in result.errors[0]


def test_non_json_output_reports_error():
    result = compile_rules(b"x", "text/plain", "s", lambda p, d, m: "sorry, no")
    assert result.rules == []
    assert "valid JSON" in result.errors[0]


def test_fenced_json_is_accepted():
    text = "```json\n" + json.dumps([GOOD]) + "\n```"
    result = compile_rules(b"x", "text/plain", "s", lambda p, d, m: text)
    assert len(result.rules) == 1


def test_non_list_output_reports_error():
    result = compile_rules(b"x", "text/plain", "s", lambda p, d, m: "{}")
    assert result.rules == []
