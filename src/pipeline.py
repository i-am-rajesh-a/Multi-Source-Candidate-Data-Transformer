"""
Pipeline orchestrator: detect -> extract -> normalize -> merge -> confidence
-> project -> validate.

Usage (see cli.py for the actual CLI entrypoint):
    profiles = run_pipeline(["sample_inputs/recruiter.csv", ...], config)
"""
import os
import uuid

from detect import detect_source_type
from file_readers import read_source_file
from extract import (
    extract_recruiter_csv, extract_ats_json, extract_resume_text,
    extract_recruiter_notes,
)
from normalize_record import normalize_record
from merge import group_records, merge_group
from confidence import score_record
from project import project
from validate import validate_output

EXTRACTORS = {
    "recruiter_csv": extract_recruiter_csv,
    "ats_json": extract_ats_json,
    "resume_pdf": extract_resume_text,
    "recruiter_notes": extract_recruiter_notes,
}


def extract_all(paths):
    """detect + extract for every input path. Returns (norm_records, run_warnings).
    A missing/unreadable/garbage file produces a warning and is skipped --
    never crashes the run."""
    norm_records = []
    warnings = []

    for path in paths:
        if not os.path.exists(path):
            warnings.append(f"SKIPPED missing file: {path}")
            continue

        try:
            content = read_source_file(path)
        except Exception as e:
            warnings.append(f"SKIPPED {path} -- file read error: {e}")
            continue

        if not content.strip():
            warnings.append(f"SKIPPED empty/unreadable file: {path}")
            continue

        source_type = detect_source_type(path, content)
        extractor = EXTRACTORS.get(source_type)
        if not extractor:
            warnings.append(f"SKIPPED unsupported file type: {path}")
            continue

        try:
            raw_records = extractor(content)
        except Exception as e:
            warnings.append(f"SKIPPED {path} -- extractor error: {e}")
            continue

        for raw in raw_records:
            norm_records.append(normalize_record(raw))

    return norm_records, warnings


def build_profiles(norm_records):
    """group -> merge -> confidence. Returns list of (canonical_record,
    field_confidence, overall_confidence, provenance)."""
    groups = group_records(norm_records)
    profiles = []
    for group in groups:
        merged, provenance = merge_group(group)
        field_conf, overall_conf = score_record(merged, provenance)

        canonical = {
            "candidate_id": str(uuid.uuid4()),
            "full_name": merged.get("full_name"),
            "emails": merged.get("emails", []),
            "phones": merged.get("phones", []),
            "location": merged.get("location"),
            "links": merged.get("links", []),
            "headline": merged.get("headline"),
            "years_experience": merged.get("years_experience"),
            "skills": [{"name": s, "confidence": field_conf.get("skills", 0.5),
                        "sources": list({p["source"] for p in provenance if p["field"] == "skills"})}
                       for s in merged.get("skills", [])],
            "experience": merged.get("experience", []),
            "education": merged.get("education", []),
            "provenance": provenance,
            "overall_confidence": overall_conf,
        }
        profiles.append((canonical, field_conf, overall_conf, provenance))
    return profiles


def run_pipeline(paths, config=None):
    """Full end-to-end run. Returns dict with 'profiles' (projected output)
    and 'warnings' (degraded-source notices)."""
    config = config or {}
    norm_records, warnings = extract_all(paths)
    profiles = build_profiles(norm_records)

    results = []
    for canonical, field_conf, overall_conf, provenance in profiles:
        output = project(canonical, field_conf, overall_conf, provenance, config)
        ok, issues = validate_output(output, config)
        if not ok:
            warnings.extend(f"VALIDATION: {i}" for i in issues)
        results.append(output)

    return {"profiles": results, "warnings": warnings}
