"""
Canonical candidate profile schema for the Eightfold Multi-Source Candidate
Data Transformer.

This is the INTERNAL canonical record. The runtime projection config (see
project.py) reshapes this into whatever output schema the caller asks for.
Keeping these separate means the merge/normalize engine never has to know
about output-shaping concerns.
"""

CANONICAL_FIELDS = [
    "candidate_id",
    "full_name",
    "emails",
    "phones",
    "location",
    "links",
    "headline",
    "years_experience",
    "skills",
    "experience",
    "education",
    "provenance",
    "overall_confidence",
]

# Canonical skill vocabulary used to normalize free-text / source-specific
# skill spellings into one consistent name. Deliberately small for the
# assignment's scope -- in production this would be a much larger taxonomy
# or an embedding-based matcher.
SKILL_CANONICAL_MAP = {
    "js": "JavaScript",
    "javascript": "JavaScript",
    "node": "Node.js",
    "nodejs": "Node.js",
    "node.js": "Node.js",
    "react": "React",
    "reactjs": "React",
    "react.js": "React",
    "py": "Python",
    "python": "Python",
    "py3": "Python",
    "mongo": "MongoDB",
    "mongodb": "MongoDB",
    "sql": "SQL",
    "mysql": "MySQL",
    "postgres": "PostgreSQL",
    "postgresql": "PostgreSQL",
    "aws": "AWS",
    "amazon web services": "AWS",
    "c++": "C++",
    "cpp": "C++",
    "ml": "Machine Learning",
    "machine learning": "Machine Learning",
    "dl": "Deep Learning",
    "deep learning": "Deep Learning",
    "html": "HTML",
    "css": "CSS",
    "git": "Git",
    "docker": "Docker",
    "kubernetes": "Kubernetes",
    "k8s": "Kubernetes",
}

# Source reliability priors used as the starting point for confidence
# scoring before we adjust based on per-field agreement/conflict.
SOURCE_BASE_TRUST = {
    "ats_json": 0.9,       # internal system of record, usually curated
    "recruiter_csv": 0.85, # human-entered but structured
    "resume_pdf": 0.6,     # self-reported, free text, parsing risk
    "recruiter_notes": 0.4,  # free text, informal, highest noise
}
