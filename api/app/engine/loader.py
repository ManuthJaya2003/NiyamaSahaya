"""Load rule packs from disk. Only approved rules are ever returned."""

import json
from pathlib import Path

from app.schemas import Rule, RulePack

RULES_DIR = Path(__file__).resolve().parents[3] / "rules"


def load_pack(pack: str, rules_dir: Path = RULES_DIR) -> list[Rule]:
    pack_dir = rules_dir / "packs" / pack
    rules: list[Rule] = []
    for path in sorted(pack_dir.glob("*.json")):
        data = RulePack.model_validate(json.loads(path.read_text(encoding="utf-8")))
        rules.extend(r for r in data.rules if r.status == "approved")
    return rules


def load_drafts(pack: str, rules_dir: Path = RULES_DIR) -> RulePack:
    path = rules_dir / "drafts" / f"{pack}.json"
    return RulePack.model_validate(json.loads(path.read_text(encoding="utf-8")))
