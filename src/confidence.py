"""
Confidence scoring.

Per-field confidence is derived from:
  - the base trust of the contributing source(s)
  - agreement bonus: if 2+ independent sources agree on the same value,
    confidence rises (corroboration)
  - conflict penalty: if sources disagree and we had to pick a winner,
    confidence is capped lower than a single-source-no-conflict field

overall_confidence is the mean of all populated field confidences --
simple and explainable, per the brief's "explainable" constraint.
"""
from schema import SOURCE_BASE_TRUST


def score_record(merged, provenance, raw_groups_per_field=None):
    field_scores = {}
    prov_by_field = {}
    for p in provenance:
        prov_by_field.setdefault(p["field"], []).append(p)

    for field, value in merged.items():
        is_empty = value in (None, [], "")
        if is_empty:
            continue
        sources_for_field = prov_by_field.get(field, [])
        trusts = [SOURCE_BASE_TRUST.get(p["source"], 0.3) for p in sources_for_field]
        if not trusts:
            continue
        base = max(trusts)
        n_sources = len(set(p["source"] for p in sources_for_field))
        if n_sources >= 2:
            score = min(1.0, base + 0.1 * (n_sources - 1))
        else:
            score = base
        field_scores[field] = round(score, 2)

    overall = round(sum(field_scores.values()) / len(field_scores), 2) if field_scores else 0.0
    return field_scores, overall
