import json

from app.engine.evaluator import evaluate
from app.engine.loader import load_drafts, load_pack


def test_seed_drafts_parse_and_are_all_drafts():
    pack = load_drafts("labour")
    assert len(pack.rules) == 4
    assert all(r.status == "draft" for r in pack.rules)


def test_engine_ignores_unapproved_drafts():
    assert load_pack("labour") == []
    v = evaluate("unpaid_overtime", {"sector": "office", "weekly_hours": 60}, load_pack("labour"))
    assert v.result == "needs_officer"


def test_loader_drops_draft_rules_in_pack_dir(tmp_path):
    pack_dir = tmp_path / "packs" / "demo"
    pack_dir.mkdir(parents=True)
    draft = load_drafts("labour").rules[0].model_dump(mode="json")
    (pack_dir / "demo.json").write_text(
        json.dumps({"pack": "demo", "rules": [draft]}), encoding="utf-8"
    )
    assert load_pack("demo", rules_dir=tmp_path) == []
