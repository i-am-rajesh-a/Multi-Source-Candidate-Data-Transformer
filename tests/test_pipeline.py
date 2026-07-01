"""
Minimal but real test coverage. Run with: pytest tests/ -v
(from repo root, with src/ on PYTHONPATH -- see README).
"""
import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from pipeline import run_pipeline
from normalize import normalize_phone_e164, normalize_email, normalize_date_ym, normalize_skill

SAMPLE_DIR = os.path.join(os.path.dirname(__file__), "..", "sample_inputs")


def test_phone_normalization():
    assert normalize_phone_e164("9876543210") == "+919876543210"
    assert normalize_phone_e164("+91-9876543210") == "+919876543210"
    assert normalize_phone_e164("abc") is None
    assert normalize_phone_e164("") is None


def test_email_normalization():
    assert normalize_email("  Foo@Bar.COM ") == "foo@bar.com"
    assert normalize_email("not-an-email") is None


def test_date_normalization():
    assert normalize_date_ym("Jan 2025") == "2025-01"
    assert normalize_date_ym("2025") == "2025-01"
    assert normalize_date_ym("present") == "present"
    assert normalize_date_ym("garbage") is None


def test_skill_canonicalization():
    assert normalize_skill("js") == "JavaScript"
    assert normalize_skill("ReactJS") == "React"


def test_end_to_end_default_schema_merges_cross_source():
    """Alex Carter appears in CSV + JSON + PDF + notes; should merge into
    ONE candidate with a unioned skill set and full provenance."""
    inputs = [
        os.path.join(SAMPLE_DIR, "recruiter_export.csv"),
        os.path.join(SAMPLE_DIR, "ats_export.json"),
        os.path.join(SAMPLE_DIR, "resume_rajesh.pdf"),
        os.path.join(SAMPLE_DIR, "recruiter_notes.txt"),
    ]
    result = run_pipeline(inputs, {})
    profiles = result["profiles"]
    alex = next(p for p in profiles if p["full_name"] == "Alex Carter")

    assert "alex.carter.dev@gmail.com" in alex["emails"]
    assert "+919123456789" in alex["phones"]
    skill_names = {s["name"] for s in alex["skills"]}
    assert {"JavaScript", "React", "Python"}.issubset(skill_names)
    assert alex["overall_confidence"] > 0
    # provenance must trace every populated field
    fields_with_provenance = {p["field"] for p in alex["provenance"]}
    assert "emails" in fields_with_provenance
    assert "skills" in fields_with_provenance


def test_garbage_ats_record_degrades_gracefully():
    """The ATS sample includes a record with all-null fields. It must not
    crash the pipeline and must surface as a low-information, not a
    fabricated, profile."""
    import tempfile
    garbage_data = [
        {
            "candidate_name": "Garbage Record",
            "contact_email": None,
            "contact_numbers": None,
            "skills": None,
            "work_history": None,
            "edu_history": None
        }
    ]
    with tempfile.NamedTemporaryFile(suffix=".json", mode="w", delete=False) as f:
        json.dump(garbage_data, f)
        temp_path = f.name
    
    try:
        result = run_pipeline([temp_path], {})
        garbage = next(p for p in result["profiles"] if p["full_name"] == "Garbage Record")
        assert garbage["emails"] == []
        assert garbage["skills"] == []
    finally:
        if os.path.exists(temp_path):
            os.remove(temp_path)


def test_missing_file_does_not_crash_pipeline():
    result = run_pipeline(["/nonexistent/path/file.csv"], {})
    assert result["profiles"] == []
    assert any("missing file" in w for w in result["warnings"])


def test_custom_config_projection_and_on_missing_null():
    config = {
        "fields": [
            {"path": "full_name", "type": "string", "required": True},
            {"path": "primary_email", "from": "emails[0]", "type": "string", "required": True},
            {"path": "linkedin", "from": "nonexistent_field", "type": "string"},
        ],
        "include_confidence": True,
        "on_missing": "null",
    }
    inputs = [os.path.join(SAMPLE_DIR, "recruiter_export.csv")]
    result = run_pipeline(inputs, config)
    for profile in result["profiles"]:
        assert "linkedin" in profile
        assert profile["linkedin"] is None
        assert set(profile.keys()) <= {
            "full_name", "primary_email", "linkedin",
            "overall_confidence", "field_confidence", "provenance",
        }


def test_custom_config_on_missing_omit():
    config = {
        "fields": [
            {"path": "full_name", "type": "string"},
            {"path": "linkedin", "from": "nonexistent_field", "type": "string"},
        ],
        "on_missing": "omit",
    }
    inputs = [os.path.join(SAMPLE_DIR, "recruiter_export.csv")]
    result = run_pipeline(inputs, config)
    for profile in result["profiles"]:
        assert "linkedin" not in profile


def test_conflicting_titles_resolved_by_source_trust():
    """ATS json and recruiter CSV disagree on Alex's title/company. ATS
    is higher-trust, so headline should come from ATS (Senior Software
    Architect), not the CSV's 'Lead Developer'."""
    inputs = [
        os.path.join(SAMPLE_DIR, "recruiter_export.csv"),
        os.path.join(SAMPLE_DIR, "ats_export.json"),
    ]
    result = run_pipeline(inputs, {})
    alex = next(p for p in result["profiles"] if p["full_name"] == "Alex Carter")
    assert alex["headline"] == "Senior Software Architect"
