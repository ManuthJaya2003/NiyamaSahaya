"""Draft rules from a source PDF.

Usage (repo root):
  python scripts/compile_rules.py rules/sources/epf-act.pdf --source-id epf-act --pack labour

Writes rules/drafts/<pack>.<source-id>.json. Every rule is a draft until a person
checks it against the clause (see rules/README.md).
"""

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "api"))

from app.agents.gemini_client import gemini_generate  # noqa: E402
from app.agents.rule_compiler import compile_rules  # noqa: E402

MIME = {".pdf": "application/pdf", ".txt": "text/plain"}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("source", type=Path)
    parser.add_argument("--source-id", required=True)
    parser.add_argument("--pack", default="labour")
    args = parser.parse_args()

    mime = MIME.get(args.source.suffix.lower())
    if mime is None:
        print(f"Unsupported file type: {args.source.suffix} (use .pdf or .txt)")
        return 1

    result = compile_rules(args.source.read_bytes(), mime, args.source_id, gemini_generate())
    for error in result.errors:
        print(f"skipped: {error}")
    if not result.rules:
        print("No valid rules produced.")
        return 1

    out = ROOT / "rules" / "drafts" / f"{args.pack}.{args.source_id}.json"
    payload = {"pack": args.pack, "rules": [r.model_dump(mode="json") for r in result.rules]}
    out.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"Wrote {len(result.rules)} draft rule(s) to {out.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
