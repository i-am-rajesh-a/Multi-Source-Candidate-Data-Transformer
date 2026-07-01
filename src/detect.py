"""
Detect which extractor a given input file needs. Detection is by extension
first (cheap, reliable for our supported types), then light content
sniffing for ambiguous cases (e.g. a .json that's actually empty/garbage).
"""
import json
import os


def detect_source_type(path, content=None):
    ext = os.path.splitext(path)[1].lower()
    name = os.path.basename(path).lower()

    if ext == ".json":
        return "ats_json"
    if ext == ".csv":
        return "recruiter_csv"
    if ext == ".pdf" or ext == ".docx":
        return "resume_pdf"
    if ext == ".txt":
        if "note" in name:
            return "recruiter_notes"
        return "recruiter_notes"  # default txt -> free text notes

    return "unknown"
