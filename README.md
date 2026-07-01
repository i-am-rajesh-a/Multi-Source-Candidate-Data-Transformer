# Multi-Source Candidate Data Transformer

Eightfold Engineering Internship (Jul–Dec 2026) — Stage 2 implementation.

Turns messy candidate data from multiple structured and unstructured
sources into one clean, canonical, trustworthy profile per candidate —
with provenance and confidence on every field, and a config-driven
projection layer for reshaping the output without touching the engine.

## Sources implemented

| Group | Source | File type |
|---|---|---|
| Structured | Recruiter CSV export | `.csv` |
| Structured | ATS JSON blob (own field names) | `.json` |
| Unstructured | Resume | `.pdf` / `.docx` |
| Unstructured | Recruiter notes | `.txt` |

(GitHub/LinkedIn API sources were deliberately descoped under time
pressure — see "What I'd add next" below.)

## Pipeline

```
detect → extract → normalize → merge → confidence → project → validate
```

- **detect** (`src/detect.py`) — picks the extractor by file extension
  (+ light filename sniffing for `.txt`).
- **extract** (`src/extract.py`) — one function per source type. Converts
  source-native field names/shapes into our canonical field *names*, but
  values are still source-native (e.g. phone as typed, dates as typed).
  Tags every value with `{source, method}` for provenance.
- **normalize** (`src/normalize.py`, `src/normalize_record.py`) — converts
  source-native values into canonical types: emails lowercased + validated,
  phones to E.164 (assumes India/+91 when no country code present —
  reasonable given the sample data, called out explicitly here), dates to
  `YYYY-MM`, skills mapped to a canonical vocabulary
  (`schema.SKILL_CANONICAL_MAP`). **A value that can't be confidently
  normalized becomes `None`/dropped, never guessed** — this is the
  "honestly-empty over wrong-but-confident" principle from the brief.
- **merge** (`src/merge.py`) — matches records across sources into one
  candidate via union-find on shared email → phone → normalized name (in
  that priority order), then merges fields:
  - List fields (`emails`, `phones`, `skills`, `experience`, `education`,
    `links`) → **union + dedupe** across all matched sources.
  - Scalar fields (`full_name`, `headline`, `years_experience`,
    `location`) → **highest-source-trust wins**, conflicts are resolved,
    not averaged or concatenated.
- **confidence** (`src/confidence.py`) — per-field confidence = source
  trust, boosted if 2+ independent sources agree. `overall_confidence` is
  the mean of populated-field confidences.
- **project** (`src/project.py`) — applies the runtime config: field
  subset, renaming/remapping (`from` path, including `field[0]` and
  `field[].subfield` syntax), and the `on_missing` policy (`null` /
  `omit` / `error`). The canonical engine above never changes for this —
  this is purely a reshaping layer.
- **validate** (`src/validate.py`) — checks the projected output's types
  match the requested config before returning it.

## Source trust priors

```
ats_json:        0.90   (internal system of record, curated)
recruiter_csv:    0.85   (human-entered, structured)
resume_pdf:        0.60   (self-reported, free text, parsing risk)
recruiter_notes:   0.40   (free text, informal, highest noise)
```
Used both to pick a winner on scalar-field conflicts and as the base for
confidence scoring.

## Edge cases handled

1. **Missing file** — skipped with a warning, run continues.
2. **Garbage / all-null source record** (see `sample_inputs/ats_export.json`,
   third record) — produces a sparse, low-confidence profile instead of
   crashing or fabricating fields.
3. **Same candidate across 4 sources with conflicting job titles** —
   `Rajesh Kumar`'s CSV row says "Web Developer", ATS says "Full-Stack
   Developer" — ATS wins (higher trust), both are still visible in
   `provenance` for audit.
4. **PDF text extraction with collapsed blank lines** — naive
   blank-line-delimited section parsing breaks when PDF extraction drops
   blank lines between resume sections; the skills-section heuristic
   instead detects the next ALL-CAPS section header as the boundary.
5. **Skill spelling variance** (`JS` / `React.js` / `node` vs `JavaScript`
   / `React` / `Node.js`) — canonicalized via `SKILL_CANONICAL_MAP` so the
   same skill from two sources doesn't appear twice.
6. **Required-but-missing field under different `on_missing` policies** —
   tested for `null`, `omit`, and (code-path present, not exercised in
   sample data) `error`.

## What I'd deliberately leave out under time pressure

- GitHub/LinkedIn API sources (would need live API calls + auth; the
  brief only requires "at least one" unstructured source, and I prioritized
  getting two unstructured sources working robustly over breadth).
- A real phone-number library (e.g. `phonenumbers`) — the hand-rolled
  E.164 normalizer assumes Indian numbers by default, which is a
  documented assumption, not a hidden one.
- A UI — CLI only, per the brief's explicit lower-priority note on I/O
  surface.
- Real fuzzy name-matching (e.g. Levenshtein) for cross-source matching
  when no email/phone is shared — current matching falls back to exact
  normalized name, which is the weakest of the three match keys and is
  called out in `merge.py`.

## How to run

First, install the required packages (or use a virtual environment):
```bash
pip install -r requirements.txt
```

### Option 1: Web UI Dashboard (Recommended)
We built an interactive, dark-themed dashboard to view canonical profiles, adjust config on-the-fly, inspect field-level provenance, and upload files.

1. Start the zero-dependency local API server:
   ```bash
   python src/server.py
   ```
2. Open your web browser and navigate to:
   [http://localhost:8000](http://localhost:8000)

**Web UI Features:**
* **Interactive Source Picker**: Check/uncheck sample files or drag-and-drop your own resume/structured data.
* **On-the-fly Projection Config**: Real-time validation and loading of custom projection JSONs.
* **Visual Profile Cards**: Renders candidate information, timelines, and color-coded confidence levels.
* **Audit Logs / Provenance**: Expandable logs detailing exactly where every field value originated and which regex/rule was used to extract it.

---

### Option 2: Command-Line Tool (CLI)
You can run the pipeline from the command line and write the results to a JSON file.

From the workspace root:
```bash
cd src

# 1. Default canonical schema (all four sample sources):
python cli.py \
  --inputs ../sample_inputs/recruiter_export.csv \
           ../sample_inputs/ats_export.json \
           ../sample_inputs/resume_rajesh.pdf \
           ../sample_inputs/recruiter_notes.txt \
  --out ../output/default_output.json

# 2. Custom projected config (field subset, renamed fields, confidence on):
python cli.py \
  --inputs ../sample_inputs/recruiter_export.csv \
           ../sample_inputs/ats_export.json \
           ../sample_inputs/resume_rajesh.pdf \
           ../sample_inputs/recruiter_notes.txt \
  --config ../config/example_config.json \
  --out ../output/custom_output.json
```

## Tests

```bash
python -m pytest tests/ -v
```
10 tests covering normalization, end-to-end cross-source merge, the
garbage-record edge case, missing-file handling, both `on_missing`
policies, and conflict resolution.

## Sample inputs

`sample_inputs/` contains two candidates (`Rajesh Kumar`, `Ananya Iyer`)
spread across all four source files with deliberately conflicting values
(different job titles for Rajesh between CSV and ATS) to exercise the
merge/conflict-resolution logic, plus one deliberately garbage ATS record
to exercise graceful degradation.
