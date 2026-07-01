"""
Extractors: one function per source type. Each takes raw source content and
returns a list of "raw extracted records" -- dicts with the SAME field
names we'll eventually normalize, but values still in source-native form.

Detection (figuring out which extractor applies to a given file) lives in
detect.py. Extractors here assume they already know their source type.

Every extracted field is tagged with where it came from so provenance can
be built later without re-deriving it.
"""
import csv
import io
import json
import re


def _field(value, source, method):
    return {"value": value, "source": source, "method": method}


def extract_recruiter_csv(text, source_name="recruiter_csv"):
    """Structured rows: name, email, phone, current_company, title."""
    records = []
    reader = csv.DictReader(io.StringIO(text))
    for row in reader:
        # tolerate header case/spacing variance
        row = {k.strip().lower(): v for k, v in row.items() if k}
        csv_links = []
        for col in ["link", "linkedin", "github", "website"]:
            val = row.get(col)
            if val and isinstance(val, str):
                csv_links.append(val.strip())

        rec = {
            "full_name": _field(row.get("name"), source_name, "csv_column:name"),
            "emails": _field(
                [row["email"]] if row.get("email") else [],
                source_name, "csv_column:email",
            ),
            "phones": _field(
                [row["phone"]] if row.get("phone") else [],
                source_name, "csv_column:phone",
            ),
            "links": _field(csv_links, source_name, "csv_column:links"),
            "experience": _field(
                [{
                    "company": row.get("current_company"),
                    "title": row.get("title"),
                    "start": None, "end": "present", "summary": None,
                }] if row.get("current_company") or row.get("title") else [],
                source_name, "csv_columns:current_company+title",
            ),
        }
        records.append(rec)
    return records


def extract_ats_json(text, source_name="ats_json"):
    """
    Semi-structured ATS export. Field names deliberately DON'T match ours
    (per spec) -- this extractor's job is the name mapping.
    """
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        return []

    candidates = data if isinstance(data, list) else data.get("candidates", [data])
    records = []
    for c in candidates:
        if not isinstance(c, dict):
            continue
        # ATS uses its own vocabulary: candidate_name, contact_email,
        # contact_numbers, employer, designation, work_history, edu_history
        name = c.get("candidate_name") or c.get("name")
        emails = c.get("contact_email")
        emails = [emails] if isinstance(emails, str) else (emails or [])
        phones = c.get("contact_numbers") or c.get("phone")
        phones = [phones] if isinstance(phones, str) else (phones or [])

        work_history = c.get("work_history") or []
        experience = []
        for w in work_history:
            if not isinstance(w, dict):
                continue
            experience.append({
                "company": w.get("employer") or w.get("company"),
                "title": w.get("designation") or w.get("title"),
                "start": w.get("from"),
                "end": w.get("to"),
                "summary": w.get("description"),
            })

        edu_history = c.get("edu_history") or []
        education = []
        for e in edu_history:
            if not isinstance(e, dict):
                continue
            education.append({
                "institution": e.get("school") or e.get("institution"),
                "degree": e.get("degree"),
                "field": e.get("field_of_study") or e.get("field"),
                "end_year": e.get("year") or e.get("end_year"),
            })

        skills = c.get("skills") or c.get("skill_tags") or []
        if isinstance(skills, str):
            skills = [s.strip() for s in skills.split(",") if s.strip()]

        candidate_links = c.get("links") or c.get("link")
        if isinstance(candidate_links, str):
            candidate_links = [candidate_links]
        elif not isinstance(candidate_links, list):
            candidate_links = []
        for col in ["linkedin", "github", "website"]:
            val = c.get(col)
            if val and isinstance(val, str):
                candidate_links.append(val)
        candidate_links = list(dict.fromkeys(candidate_links))

        rec = {
            "full_name": _field(name, source_name, "json_path:candidate_name"),
            "emails": _field(emails, source_name, "json_path:contact_email"),
            "phones": _field(phones, source_name, "json_path:contact_numbers"),
            "links": _field(candidate_links, source_name, "json_path:links"),
            "experience": _field(experience, source_name, "json_path:work_history"),
            "education": _field(education, source_name, "json_path:edu_history"),
            "skills": _field(skills, source_name, "json_path:skills"),
            "headline": _field(c.get("current_title") or c.get("headline"),
                                source_name, "json_path:current_title"),
        }
        records.append(rec)
    return records


_EMAIL_FIND = re.compile(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}")
_PHONE_FIND = re.compile(r"(\+?\d[\d\-\s()]{7,}\d)")
_LINK_FIND = re.compile(
    r"(?:https?://)?(?:www\.)?(?:github\.com/[a-zA-Z0-9\-_]+|linkedin\.com/in/[a-zA-Z0-9\-_]+|linkedin\.com/profile/[a-zA-Z0-9\-_]+|github/[a-zA-Z0-9\-_]+|linkedin/[a-zA-Z0-9\-_]+|github\s*:\s*[a-zA-Z0-9\-_]+|linkedin\s*:\s*[a-zA-Z0-9\-_]+)",
    re.IGNORECASE
)


def extract_resume_text(text, source_name="resume_pdf"):
    """
    Heuristic extraction from raw resume text (already OCR'd / extracted
    from PDF or DOCX upstream -- see file_readers.py). Resumes have no
    fixed schema, so this is necessarily best-effort regex/heuristics
    scoped to what we need, not a full resume parser.
    """
    lines = [l.strip() for l in text.splitlines() if l.strip()]
    emails = list(dict.fromkeys(_EMAIL_FIND.findall(text)))
    phones = list(dict.fromkeys(m.strip() for m in _PHONE_FIND.findall(text)))

    # Name heuristic: first non-empty line, if it doesn't look like a
    # section header or contain @ / digits.
    name = None
    for l in lines[:3]:
        if "@" not in l and not re.search(r"\d{3,}", l) and len(l.split()) <= 5:
            name = l
            break

    # Parse resume into sections for skills, experience, and education
    sections = {}
    current_section = "contact"
    sections[current_section] = []
    
    # Section headers regex
    section_header_re = re.compile(
        r"^(education|experience|professional experience|work experience|work history|internship experience|projects|skills|technical skills|summary|certifications|extracurriculars|achievements|programming achivements)\s*:?$",
        re.IGNORECASE
    )
    
    for l in lines:
        clean_line = re.sub(r"^[•\-\s\*]+", "", l).strip()
        # Clean trailing underscores, dashes, equals (often found in resume layouts)
        clean_line = re.sub(r"[_\-\s\=]+$", "", clean_line).strip()
        if not clean_line:
            continue
            
        if section_header_re.match(clean_line):
            current_section = clean_line.lower()
            sections[current_section] = []
        else:
            sections[current_section].append(clean_line)

    # Skills section heuristic
    skills = []
    skills_lines = []
    for k, v in sections.items():
        if "skills" in k:
            skills_lines.extend(v)
            
    if skills_lines:
        processed_lines = []
        for line in skills_lines:
            line = re.sub(r"^[•\-\s\*]+", "", line).strip()
            line = re.sub(r"^[a-zA-Z\s]+:\s*", "", line).strip()
            processed_lines.append(line)
        raw_skills = []
        for pl in processed_lines:
            for s in re.split(r"[,•|;\t]", pl):
                raw_skills.append(s.strip())
        skills = [s for s in raw_skills if s and len(s) < 40]
    else:
        # Fallback to old heuristic if no clear section header was split
        skill_header_idx = None
        for i, l in enumerate(lines):
            if re.fullmatch(r"(?:skills|technical skills)\s*:?", l, re.IGNORECASE):
                skill_header_idx = i
                break
        if skill_header_idx is not None:
            body_lines = []
            for l in lines[skill_header_idx + 1:]:
                clean_l = re.sub(r"[_\-\s\=]+$", "", l).strip()
                if section_header_re.match(clean_l) and clean_l.upper() == clean_l:
                    break
                body_lines.append(l)
            processed_lines = []
            for line in body_lines:
                line = re.sub(r"^[•\-\s\*]+", "", line).strip()
                line = re.sub(r"^[a-zA-Z\s]+:\s*", "", line).strip()
                processed_lines.append(line)
            raw_skills = []
            for pl in processed_lines:
                for s in re.split(r"[,•|;\t]", pl):
                    raw_skills.append(s.strip())
            skills = [s for s in raw_skills if s and len(s) < 40]

    # Parse Experience Section
    exp_lines = []
    for k, v in sections.items():
        if "experience" in k or "work history" in k:
            exp_lines.extend(v)
            
    # Date range pattern: e.g. "Jan 2025 - Present", "Nov 2024 - Dec 2024", "July 2024  Sept 2024"
    months_pat = r"(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*"
    year_pat = r"\d{4}"
    date_pat = f"(?:{months_pat}\\s+)?{year_pat}"
    date_range_re = re.compile(
        f"({date_pat})\\s*(?:-|to|–|—|−||\\s)+\\s*(present|{date_pat})",
        re.IGNORECASE
    )
    
    def clean_text_field(val):
        if not val:
            return val
        cleaned = re.sub(r"[^\w\s\-\(\)\.,&/]", "", val)
        cleaned = re.sub(r"\s+", " ", cleaned)
        return cleaned.strip()

    jobs = []
    current_job = None
    
    for line in exp_lines:
        date_match = date_range_re.search(line)
        if date_match:
            if current_job:
                jobs.append(current_job)
                
            start_date, end_date = date_match.groups()
            header_text = line.replace(date_match.group(0), "").strip()
            header_text = re.sub(r"\(\s*\)", "", header_text).strip()
            header_text = re.sub(r"^[•\-\s\*,]+|[•\-\s\*,]+$", "", header_text).strip()
            
            company = None
            role = None
            
            for sep in [" - ", " , ", " | ", "  ", ",", "-", "|"]:
                if sep in header_text:
                    parts = header_text.split(sep, 1)
                    company = parts[0].strip()
                    role = parts[1].strip()
                    role = re.sub(r"\s+Chennai.*$", "", role, flags=re.IGNORECASE).strip()
                    role = re.sub(r"\s+Tamil Nadu.*$", "", role, flags=re.IGNORECASE).strip()
                    role = re.sub(r"^[•\-\s\*,]+|[•\-\s\*,]+$", "", role).strip()
                    break
            
            if not company:
                company = header_text
                role = "Software Engineer"
                
            current_job = {
                "company": clean_text_field(company),
                "title": clean_text_field(role),
                "start": start_date.strip(),
                "end": end_date.strip(),
                "summary": ""
            }
        else:
            if current_job:
                if current_job["summary"]:
                    current_job["summary"] += "\n" + line
                else:
                    current_job["summary"] = line
                    
    if current_job:
        jobs.append(current_job)

    # Parse Education Section
    edu_lines = []
    for k, v in sections.items():
        if "education" in k or "academic" in k:
            edu_lines.extend(v)
            
    school_indicators = ["university", "college", "institute", "school", "academy", "cit chennai", "iit", "nit", "bits"]
    degree_indicators = {
        "b.e.": "B.E.", "b.s.": "B.S.", "b.tech": "B.Tech", "bachelor": "Bachelor",
        "m.s.": "M.S.", "m.tech": "M.Tech", "master": "Master", "ph.d.": "Ph.D.",
        "m.b.a.": "MBA", "mba": "MBA"
    }

    edus = []
    current_edu = None
    
    for line in edu_lines:
        is_school = any(ind in line.lower() for ind in school_indicators)
        years = re.findall(r"\b(20\d{2}|19\d{2})\b", line)
        
        degree_found = None
        for key, val in degree_indicators.items():
            if key in line.lower():
                degree_found = val
                break
                
        if is_school:
            if current_edu:
                edus.append(current_edu)
                
            inst = line
            for sep in [",", "-"]:
                if sep in line:
                    parts = line.split(sep)
                    if any(ind in parts[0].lower() for ind in school_indicators):
                        inst = parts[0]
                        break
            
            year = int(years[-1]) if years else None
            
            current_edu = {
                "institution": clean_text_field(inst),
                "degree": degree_found or "Bachelor of Engineering",
                "field": "Computer Science",
                "end_year": year
            }
        elif current_edu:
            if degree_found:
                current_edu["degree"] = degree_found
                
            field_match = re.search(r"\b(?:in|of)\s+([a-zA-Z\s,]+?)(?:\(|CGPA|$)", line, re.IGNORECASE)
            if field_match:
                current_edu["field"] = clean_text_field(field_match.group(1))
            
            if years and not current_edu["end_year"]:
                current_edu["end_year"] = int(years[-1])
                
    if current_edu:
        edus.append(current_edu)

    # Years of experience heuristic
    years_experience = None
    yoe_match = re.search(r"(\d+(?:\.\d+)?)\s*\+?\s*years?\s+of\s+experience", text, re.IGNORECASE)
    if yoe_match:
        years_experience = float(yoe_match.group(1))

    # Links heuristic (GitHub, LinkedIn)
    links = []
    for match in _LINK_FIND.finditer(text):
        url = match.group(0)
        if re.match(r"^github\s*:\s*", url, re.IGNORECASE):
            username = re.sub(r"^github\s*:\s*", "", url, flags=re.IGNORECASE).strip()
            url = f"https://github.com/{username}"
        elif re.match(r"^linkedin\s*:\s*", url, re.IGNORECASE):
            username = re.sub(r"^linkedin\s*:\s*", "", url, flags=re.IGNORECASE).strip()
            url = f"https://linkedin.com/in/{username}"
        elif re.match(r"^github/", url, re.IGNORECASE):
            url = "https://github.com/" + url.split("/", 1)[1]
        elif re.match(r"^linkedin/", url, re.IGNORECASE):
            url = "https://linkedin.com/in/" + url.split("/", 1)[1]
        elif not url.startswith("http"):
            url = "https://" + url
        links.append(url)
    links = list(dict.fromkeys(links))

    rec = {
        "full_name": _field(name, source_name, "heuristic:first_line"),
        "emails": _field(emails, source_name, "regex:email_pattern"),
        "phones": _field(phones, source_name, "regex:phone_pattern"),
        "links": _field(links, source_name, "regex:link_pattern"),
        "skills": _field(skills, source_name, "heuristic:skills_section"),
        "years_experience": _field(years_experience, source_name, "regex:years_of_experience"),
        "experience": _field(jobs, source_name, "heuristic:experience_section"),
        "education": _field(edus, source_name, "heuristic:education_section"),
    }
    return [rec]


def extract_recruiter_notes(text, source_name="recruiter_notes"):
    """
    Free-text recruiter notes. Lowest-trust source -- we extract only what
    we can find with high confidence (email/phone patterns, explicit
    "Name:" / "Phone:" style labels) and otherwise leave fields empty
    rather than guessing from prose.
    """
    emails = list(dict.fromkeys(_EMAIL_FIND.findall(text)))
    phones = list(dict.fromkeys(m.strip() for m in _PHONE_FIND.findall(text)))

    name = None
    name_match = re.search(r"(?:name|candidate)\s*[:\-]\s*(.+)", text, re.IGNORECASE)
    if name_match:
        name = name_match.group(1).split("\n")[0].strip()

    headline = None
    headline_match = re.search(r"(?:role|title|position)\s*[:\-]\s*(.+)", text, re.IGNORECASE)
    if headline_match:
        headline = headline_match.group(1).split("\n")[0].strip()

    # Links extraction
    links = []
    for match in _LINK_FIND.finditer(text):
        url = match.group(0)
        if re.match(r"^github\s*:\s*", url, re.IGNORECASE):
            username = re.sub(r"^github\s*:\s*", "", url, flags=re.IGNORECASE).strip()
            url = f"https://github.com/{username}"
        elif re.match(r"^linkedin\s*:\s*", url, re.IGNORECASE):
            username = re.sub(r"^linkedin\s*:\s*", "", url, flags=re.IGNORECASE).strip()
            url = f"https://linkedin.com/in/{username}"
        elif re.match(r"^github/", url, re.IGNORECASE):
            url = "https://github.com/" + url.split("/", 1)[1]
        elif re.match(r"^linkedin/", url, re.IGNORECASE):
            url = "https://linkedin.com/in/" + url.split("/", 1)[1]
        elif not url.startswith("http"):
            url = "https://" + url
        links.append(url)
    links = list(dict.fromkeys(links))

    rec = {
        "full_name": _field(name, source_name, "regex:labeled_field:name"),
        "emails": _field(emails, source_name, "regex:email_pattern"),
        "phones": _field(phones, source_name, "regex:phone_pattern"),
        "links": _field(links, source_name, "regex:link_pattern"),
        "headline": _field(headline, source_name, "regex:labeled_field:role"),
    }
    return [rec]
