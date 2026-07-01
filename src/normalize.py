"""
Normalization utilities.

Each function is pure (input -> normalized output, or None if it can't be
confidently normalized). Returning None on failure -- rather than guessing
-- is core to the "wrong-but-confident is worse than honestly-empty"
principle in the assignment brief.
"""
import re
from datetime import datetime

from schema import SKILL_CANONICAL_MAP

_EMAIL_RE = re.compile(r"^[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}$")


def normalize_email(raw):
    if not raw or not isinstance(raw, str):
        return None
    candidate = raw.strip().lower()
    if _EMAIL_RE.match(candidate):
        return candidate
    return None


def normalize_phone_e164(raw, default_country="IN"):
    """
    Best-effort E.164 normalization without a heavyweight phone-number
    library (keeps the assignment dependency-free). Assumes Indian mobile
    numbers (10 digits) when no country code is present, since the sample
    data is India-centric -- this assumption is called out in the README.
    """
    if not raw or not isinstance(raw, str):
        return None
    digits = re.sub(r"[^\d+]", "", raw)
    if not digits:
        return None
    if digits.startswith("+"):
        # already has a country code, just sanity check length
        if 8 <= len(digits) - 1 <= 15:
            return digits
        return None
    digits = digits.lstrip("0")
    if len(digits) == 10:
        return f"+91{digits}"
    if len(digits) == 12 and digits.startswith("91"):
        return f"+{digits}"
    return None


def normalize_date_ym(raw):
    """Normalize a wide range of date spellings to YYYY-MM, or None."""
    if not raw or not isinstance(raw, str):
        return None
    raw = raw.strip()
    if raw.lower() in ("present", "current", "ongoing", "now"):
        return "present"

    # Normalize spelling variations (e.g. Sept -> Sep)
    raw = re.sub(r"\bsept\b", "Sep", raw, flags=re.IGNORECASE)

    formats = [
        "%Y-%m-%d", "%Y/%m/%d", "%Y-%m", "%Y/%m",
        "%b %Y", "%B %Y", "%m/%Y", "%m-%Y",
    ]
    for fmt in formats:
        try:
            dt = datetime.strptime(raw, fmt)
            return dt.strftime("%Y-%m")
        except ValueError:
            continue

    # Bare year e.g. "2022"
    if re.fullmatch(r"\d{4}", raw):
        return f"{raw}-01"

    return None


def normalize_skill(raw):
    if not raw or not isinstance(raw, str):
        return None
    key = raw.strip().lower()
    return SKILL_CANONICAL_MAP.get(key, raw.strip().title())


def normalize_country_alpha2(raw):
    if not raw or not isinstance(raw, str):
        return None
    mapping = {
        "india": "IN", "in": "IN",
        "united states": "US", "usa": "US", "us": "US",
        "united kingdom": "GB", "uk": "GB",
    }
    return mapping.get(raw.strip().lower(), raw.strip().upper()[:2] or None)


def normalize_name(raw):
    if not raw or not isinstance(raw, str):
        return None
    cleaned = re.sub(r"\s+", " ", raw.strip())
    return cleaned.title() if cleaned else None
