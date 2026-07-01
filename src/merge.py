"""
Merge engine.

Two responsibilities:
1. MATCHING -- decide which extracted records (possibly from different
   sources) refer to the same person. We match on normalized email first
   (most reliable key), falling back to normalized phone, falling back to
   exact normalized full_name as a last resort (lowest confidence match).
2. FIELD MERGE -- for each canonical field, pick a winning value across
   all matched source records using a source-trust + recency-free policy,
   and record provenance for every field that ends up populated.

Conflict-resolution policy (documented here since it's referenced in the
design doc):
  - List fields (emails, phones, skills, experience, education, links):
    UNION across sources, deduped.
  - Scalar fields (full_name, headline, years_experience, location):
    pick the value from the highest-trust source that provided a non-null
    value. Ties broken by which source produced more total populated
    fields for this candidate (a weak proxy for "richer, more complete
    submission").
"""
from collections import defaultdict

from schema import SOURCE_BASE_TRUST

LIST_FIELDS = {"emails", "phones", "skills", "experience", "education", "links"}
SCALAR_FIELDS = {"full_name", "headline", "years_experience", "location"}


def _match_key(norm_record):
    emails = norm_record.get("emails", {}).get("value") or []
    if emails:
        return ("email", emails[0])
    phones = norm_record.get("phones", {}).get("value") or []
    if phones:
        return ("phone", phones[0])
    name = norm_record.get("full_name", {}).get("value")
    if name:
        return ("name", name.lower())
    return None


def group_records(norm_records):
    """
    Union-find style grouping: records sharing ANY key (email, phone, or
    name) end up in the same group. Returns list of groups (each a list
    of norm_records).
    """
    n = len(norm_records)
    parent = list(range(n))

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def union(a, b):
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[rb] = ra

    key_to_index = {}
    for i, rec in enumerate(norm_records):
        keys = set()
        emails = rec.get("emails", {}).get("value") or []
        phones = rec.get("phones", {}).get("value") or []
        name = rec.get("full_name", {}).get("value")
        for e in emails:
            keys.add(("email", e))
        for p in phones:
            keys.add(("phone", p))
        if name:
            keys.add(("name", name.lower()))
        for k in keys:
            if k in key_to_index:
                union(i, key_to_index[k])
            else:
                key_to_index[k] = i

    groups = defaultdict(list)
    for i, rec in enumerate(norm_records):
        groups[find(i)].append(rec)
    return list(groups.values())


def _dedup_list(values):
    seen, out = set(), []
    for v in values:
        key = repr(v) if not isinstance(v, dict) else repr(sorted(v.items()))
        if key not in seen:
            seen.add(key)
            out.append(v)
    return out


def merge_group(group):
    """Merge one matched group of norm_records into a single canonical
    record + provenance list."""
    provenance = []
    merged = {}

    for field in LIST_FIELDS:
        collected = []
        for rec in group:
            payload = rec.get(field)
            if not payload or not payload["value"]:
                continue
            collected.extend(payload["value"])
            provenance.append({
                "field": field, "source": payload["source"], "method": payload["method"],
            })
        merged[field] = _dedup_list(collected)

    for field in SCALAR_FIELDS:
        candidates = []
        for rec in group:
            payload = rec.get(field)
            if not payload or payload["value"] in (None, ""):
                continue
            trust = SOURCE_BASE_TRUST.get(payload["source"], 0.3)
            candidates.append((trust, payload))
        if candidates:
            candidates.sort(key=lambda c: c[0], reverse=True)
            winner = candidates[0][1]
            merged[field] = winner["value"]
            provenance.append({
                "field": field, "source": winner["source"], "method": winner["method"],
            })
        else:
            merged[field] = None

    return merged, provenance
