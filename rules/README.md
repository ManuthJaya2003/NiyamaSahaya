# Rule packs

- `sources/` source PDFs and links the rules are drawn from; see [`sources/README.md`](sources/README.md) for the source ID index.
- `drafts/` rules drafted by a person or by `scripts/compile_rules.py`. Never loaded by the engine.
- `packs/<pack>/` reviewed rules only. The engine loads from here when demo mode is off.
- When demo mode is on, the engine loads `demo/<pack>/` instead; it never combines demo and reviewed rules.

## Approving a rule
1. Find the clause in the source Act or circular.
2. Fill `citation.clause` and `citation.page`, replacing `TO_VERIFY`.
3. Replace every `TO_TRANSLATE` with a checked Sinhala and Tamil question.
4. For overtime, confirm `calculation.hours_divisor` against the Act.
5. Set `status` to `approved` and `reviewed_by` to your name.
6. Move the rule into `packs/<pack>/<pack>.json`.

The loader and the schema both reject an approved rule that still has a placeholder.
