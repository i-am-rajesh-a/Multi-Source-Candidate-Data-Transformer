"""
Takes the raw extracted records (extract.py output -- field name correct,
value still source-native) and normalizes each value into its canonical
type. Fields that fail normalization become None rather than being passed
through unguessed.
"""
from normalize import (
    normalize_email, normalize_phone_e164, normalize_date_ym,
    normalize_skill, normalize_name,
)


def normalize_record(raw_record):
    """raw_record: dict of field -> {value, source, method}. Returns same
    shape with `value` replaced by the normalized value (or None)."""
    out = {}
    for field, payload in raw_record.items():
        value = payload["value"]
        norm = _NORMALIZERS.get(field, lambda v: v)(value)
        out[field] = {**payload, "value": norm}
    return out


def _norm_emails(values):
    if not values:
        return []
    return [e for e in (normalize_email(v) for v in values) if e]


def _norm_phones(values):
    if not values:
        return []
    return [p for p in (normalize_phone_e164(v) for v in values) if p]


def _norm_skills(values):
    if not values:
        return []
    seen, out = set(), []
    for v in values:
        s = normalize_skill(v)
        if s and s.lower() not in seen:
            seen.add(s.lower())
            out.append(s)
    return out


def _norm_experience(items):
    if not items:
        return []
    out = []
    for item in items:
        if not isinstance(item, dict):
            continue
        company = item.get("company")
        title = item.get("title")
        if not company and not title:
            continue
        out.append({
            "company": company,
            "title": title,
            "start": normalize_date_ym(item.get("start")) if item.get("start") else None,
            "end": ("present" if item.get("end") in ("present", None) else normalize_date_ym(item.get("end"))),
            "summary": item.get("summary"),
        })
    return out


def _norm_education(items):
    if not items:
        return []
    out = []
    for item in items:
        if not isinstance(item, dict):
            continue
        if not item.get("institution") and not item.get("degree"):
            continue
        out.append({
            "institution": item.get("institution"),
            "degree": item.get("degree"),
            "field": item.get("field"),
            "end_year": item.get("end_year"),
        })
    return out


def _norm_years_experience(v):
    if v is None:
        return None
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


_NORMALIZERS = {
    "full_name": normalize_name,
    "emails": _norm_emails,
    "phones": _norm_phones,
    "skills": _norm_skills,
    "experience": _norm_experience,
    "education": _norm_education,
    "years_experience": _norm_years_experience,
    "headline": lambda v: v.strip() if isinstance(v, str) and v.strip() else None,
}
