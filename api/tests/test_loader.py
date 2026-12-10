import json

from app.engine.evaluator import evaluate
from app.engine.loader import load_drafts, load_pack


def test_seed_drafts_parse_and_are_all_drafts():
    pack = load_drafts("labour")
    assert len(pack.rules) == 4
    assert all(r.status == "draft" for r in pack.rules)


def test_engine_ignores_unapproved_drafts(tmp_path):
    rules = load_pack("labour", rules_dir=tmp_path)
    assert rules == []
    v = evaluate("unpaid_overtime", {"sector": "office", "weekly_hours": 60}, rules)
    assert v.result == "needs_officer"


def test_loader_drops_draft_rules_in_pack_dir(tmp_path):
    pack_dir = tmp_path / "packs" / "demo"
    pack_dir.mkdir(parents=True)
    draft = load_drafts("labour").rules[0].model_dump(mode="json")
    (pack_dir / "demo.json").write_text(
        json.dumps({"pack": "demo", "rules": [draft]}), encoding="utf-8"
    )
    assert load_pack("demo", rules_dir=tmp_path) == []


def test_demo_mode_selects_demo_rules_without_combining_approved_rules(tmp_path):
    production_dir = tmp_path / "packs" / "labour"
    demo_dir = tmp_path / "demo" / "labour"
    production_dir.mkdir(parents=True)
    demo_dir.mkdir(parents=True)

    approved = load_drafts("labour").rules[0].model_dump(mode="json")
    approved.update(
        status="approved",
        reviewed_by="test reviewer",
        question={"fact": "weekly_hours", "en": "q", "si": "ප්‍රශ්නය", "ta": "கேள்வி"},
    )
    (production_dir / "labour.json").write_text(
        json.dumps({"pack": "labour", "rules": [approved]}), encoding="utf-8"
    )
    demo = {**approved, "id": "demo.overtime", "citation": {
        "source_id": "DEMO RULE", "clause": "DEMO ONLY", "page": None
    }}
    (demo_dir / "demo.json").write_text(
        json.dumps({"pack": "labour", "rules": [demo]}), encoding="utf-8"
    )

    rules = load_pack("labour", rules_dir=tmp_path, include_demo=True)

    assert [rule.id for rule in rules] == ["demo.overtime"]
