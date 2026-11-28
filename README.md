# SAM: Student Agenda Maker

INSY 669 Text Analytics, Group 2. Instructor: Dr Taha Havakhor.

SAM turns course syllabi (PDFs with very different layouts) into one structured record per course, then merges the records into a multi-course calendar, a grade calculator and a "crunch weeks" view of when deadlines pile up across courses.

The research question: **does a structured pipeline (schema, section detection, few-shot examples, validation) close the reliability gap with a plain chatbot prompt, and which component helps most?**

## Pipeline

```
PDF -> blocks (lines, paragraphs, table rows) -> block classifier (section type)
    -> field extraction (dates, weights, emails, names) -> normalize + validate
    -> course JSON -> calendar, .ics export, grade calculator, crunch weeks
```

Three extraction approaches are compared on a held-out test set:

| | Approach | What it is |
|---|---|---|
| A1 | Rules | Regex for dates, %, emails, plus section-header keywords |
| A2 | Generic LLM | One plain prompt, like a student pasting the syllabus into a chatbot |
| A3 | Structured LLM | Same LLM + JSON schema + section detection (our classifier) + few-shot + validation, added one at a time |

Headline metric: **deadline recall** (a missed deadline hurts more than an extra one), paired with false deadlines per syllabus.

## Team

| Role | Person | Owns |
|---|---|---|
| A - Data & EDA | Astrid | Parser, `blocks.csv`, splits, EDA, prompt log, final deck |
| B - Annotation & evaluation | Aleks | Annotation guide, labeling sheet, kappa, evaluation script |
| C - Classifier | Alex | Block classifier: models, tuning, learning curve |
| D - LLM pipeline | Alek | LLM pre-labels, A1 / A2 / A3, ablation |
| E - Demo & next-step design | Eglantine | Demo app, crunch-week analysis, roadmap, final notebook |

The full task list, syllabus assignments and status are in `SAM_Project_Tracker.xlsx` (shared separately).

## Data

- **143 syllabi** from McGill, Bishop's, UofT, Queen's, UBC and Maastricht, in Google Drive. **The PDFs are not in this repo** (they contain instructor contact details) and `*.pdf` is gitignored.
- **Split:** 18 test syllabi (10 from schools never used in training: Queen's, UBC, 3 Maastricht; 8 from McGill, Bishop's and UofT), 40 training syllabi, 3 for the demo, and the rest unlabeled.
- Test syllabi are labeled **by hand with no LLM help**, because the LLM approaches are evaluated against them.

## Repo layout

```
data/raw/          syllabus PDFs: local only, gitignored
data/processed/    blocks.csv, split.csv (Astrid)
labels/
  prelabels/       LLM suggestions for the training syllabi (Alek)
  train/           corrected training labels, one CSV per syllabus
  test/            hand labels, one CSV per syllabus
  kappa/           second labels for K25, K27, K28, K29
gold/              test gold records, one JSON per syllabus
notebooks/         one notebook per person (see naming below)
demo/              Streamlit demo app (Eglantine)
```

More folders (`src/`, `outputs/`, `docs/`) are added when there is something to put in them.

### File naming

- Labels: `labels/<split>/<ID>.csv`, e.g. `labels/test/K24.csv`, with columns `block_id, text, llm_label, label, notes`
- Gold records: `gold/<ID>.json`, e.g. `gold/K24.json`, in the shared course JSON format
- Notebooks: `notebooks/<N>_<topic>_<name>.ipynb`, e.g. `notebooks/3_classifier_alex.ipynb`
- Syllabus IDs come from the Drive file names (`K29-Queens-LAW171.pdf` -> `K29`).

### Course JSON format (gold records, pipeline output, demo input)

See `demo/sample_data/DEMO101.json` for a full example.

```json
{
  "course_code": "INSY669", "course_title": "...", "university": "McGill",
  "term": "Fall 2026", "term_start": "2026-09-02",
  "contacts": [{"name": "...", "role": "instructor | TA", "email": "...", "office_hours": "..."}],
  "deliverables": [
    {"name": "Midterm", "type": "exam", "due_date": "2026-10-21", "due_raw": "Week 7", "weight": 25}
  ]
}
```

- `type`: assignment, exam, quiz, presentation, participation, project, other
- `due_date`: `YYYY-MM-DD`, or `null` if the syllabus gives no exact date
- `due_raw`: the syllabus wording, exactly as written
- `weight`: a percentage number (25, not 0.25)

## Setup

```bash
git clone https://github.com/astridphilippet/INSY669-TextAnalytics.git
cd INSY669-TextAnalytics
pip install -r requirements.txt
```

For the LLM API key, create a file called `.env` in the repo root containing `LLM_API_KEY=your-key`. It is gitignored. **Never paste a key into a notebook.**

Run the demo:

```bash
cd demo
streamlit run app.py
```

## Rules for working in this repo

1. **`git pull` before you start and before every push.**
2. **Edit only your own notebook and files.** To change someone else's, tell them first. Notebooks merge badly.
3. **No PDFs, no API keys, no personal contact details** in commits.
4. Clear big notebook outputs before committing.
5. Log every AI prompt you use (prompt, what it gave you, how it helped). The prompt log is a graded deliverable.
6. Use `random_state=669` wherever there is randomness, so results are reproducible.

## Deliverables checklist

- [ ] Data files + data description
- [ ] Prompt log
- [ ] Code notebook (parsing, preprocessing, analysis, visualization, interpretation)
- [ ] Slides (8-10, 10 minutes max)
- [ ] Report (later)
