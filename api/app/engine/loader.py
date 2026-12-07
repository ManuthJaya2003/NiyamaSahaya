"""Load rule packs from disk. Only approved rules are ever returned.

Demo rules live in rules/demo/<pack>/ and load only when DEMO_RULES=1 (or when
include_demo=True is passed). They exist so the prototype can show a full flow
before real rules are verified. They are labelled "DEMO" in their citation and
are not law.
"""

import json
import logging
import os
from pathlib import Path

from app.schemas import Rule, RulePack

RULES_DIR = Path(__file__).resolve().parents[3] / "rules"
logger = logging.getLogger(__name__)
_warned = False


def demo_rules_enabled() -> bool:
    return os.getenv("DEMO_RULES", "").strip().lower() in {"1", "true", "yes"}


def _read_approved(directory: Path) -> list[Rule]:
    rules: list[Rule] = []
    for path in sorted(directory.glob("*.json")):
        data = RulePack.model_validate(json.loads(path.read_text(encoding="utf-8")))
        rules.extend(r for r in data.rules if r.status == "approved")
    return rules


def load_pack(
    pack: str, rules_dir: Path = RULES_DIR, include_demo: bool | None = None
) -> list[Rule]:
    global _warned
    rules = _read_approved(rules_dir / "packs" / pack)
    if include_demo is None:
        include_demo = demo_rules_enabled()
    if include_demo:
        demo_dir = rules_dir / "demo" / pack
        if demo_dir.is_dir():
            if not _warned:
                logger.warning("DEMO_RULES is on: loading demo rules that are NOT the law")
                _warned = True
            rules.extend(_read_approved(demo_dir))
    return rules


def load_drafts(pack: str, rules_dir: Path = RULES_DIR) -> RulePack:
    path = rules_dir / "drafts" / f"{pack}.json"
    return RulePack.model_validate(json.loads(path.read_text(encoding="utf-8")))
