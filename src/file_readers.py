"""
Thin file-reading layer. Converts each supported file type into raw text
(or raw string content for CSV/JSON, which are handled as text and parsed
downstream by the extractor itself).
"""
import os


def read_text_file(path):
    with open(path, "r", encoding="utf-8", errors="ignore") as f:
        return f.read()


def read_pdf_text(path):
    try:
        from pypdf import PdfReader
    except ImportError:
        raise RuntimeError("pypdf is required to read PDF resumes (pip install pypdf)")
    reader = PdfReader(path)
    return "\n".join(page.extract_text() or "" for page in reader.pages)


def read_docx_text(path):
    try:
        import docx
    except ImportError:
        raise RuntimeError("python-docx is required to read DOCX resumes (pip install python-docx)")
    d = docx.Document(path)
    return "\n".join(p.text for p in d.paragraphs)


def read_source_file(path):
    """
    Dispatch by extension. Returns raw text content.
    Raises exceptions on read failures (e.g. missing dependencies) so they can be
    reported as detailed warnings by the pipeline orchestrator.
    """
    ext = os.path.splitext(path)[1].lower()
    if ext == ".pdf":
        return read_pdf_text(path)
    elif ext == ".docx":
        return read_docx_text(path)
    elif ext in (".csv", ".json", ".txt"):
        return read_text_file(path)
    else:
        return ""
