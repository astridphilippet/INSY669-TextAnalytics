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
| A3 | Structured LLM | Same LLM + JSON schema + section detection + few-shot + validation, added one at a time (section detection used a keyword stand-in; the classifier was not connected in the final run) |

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

- 138 syllabi from McGill, Bishop's, UofT, Queen's, UBC and Maastricht. The PDFs are not in this repo (they contain instructor contact details) and `*.pdf` is gitignored.
- Split: 19 test syllabi and 119 training syllabi (was 18 test, 40 training, 3 demo, rest unlabeled). Training syllabi have LLM pre-labels in `labels/prelabels/`, corrected by hand into `labels/train/`.
- Test set: 7 syllabi come from schools never seen in training: Queen's (K26, K27, K28, K29, K30) and UBC (K24, K25). The other 12 are A7, A13, A16, B5, B10, B17, K5, K12, K36, P4, P12, P29.
- Test syllabi are labeled by hand with no LLM help, because the LLM approaches are evaluated against them.
- Demo: the demo uses courses D5, D7 and D16 (in demo/courses/). D5 and D7 are training syllabi in the current split. D16 is not in the 138 syllabi and was added for the demo.

## Repo layout

```
data/raw/          syllabus PDFs: local only, gitignored
data/processed/    blocks.csv, split.csv (Astrid)
labels/
  prelabels/       LLM suggestions for the 119 training syllabi (Alek)
  train/           corrected training labels, one CSV per syllabus
  test/            hand labels, one CSV per syllabus
  kappa/           second labels for the kappa check
gold/
  final/           test gold records, one JSON per syllabus (19 files)
  kappa/           second labels for the kappa check (KK24 so far)
notebooks/         EDA.ipynb (Astrid), 4_llm_pipeline_alek.ipynb (Alek)
src/               extract.py, validate_output.py, dates.py, convert_gold.py, term_starts.csv
demo/              Streamlit demo app (Eglantine): app.py, sam_core.py, sample data
docs/              pipeline_contract.md, annotation_guide.md, design_roadmap.md
```

More folders (`src/`, `outputs/`, `docs/`) are added when there is something to put in them.

### File naming

- Labels: `labels/<split>/<ID>.csv`, e.g. `labels/test/K24.csv`, with columns `block_id, text, llm_label, label, notes`
- Gold records: `gold/<ID>.json`, e.g. `gold/K24.json`, in the shared course JSON format
- Notebooks: `notebooks/<N>_<topic>_<name>.ipynb`, e.g. `notebooks/3_classifier_alex.ipynb`
- Syllabus IDs come from the Drive file names (`K29-Queens-LAW171.pdf` -> `K29`).

### Course JSON format (gold records, pipeline output, demo input)

One format for everything: gold records, Alek's pipeline output, and the demo input. The file name is the syllabus ID (`gold/K29.json`). Start from `gold/_template.json`; see `gold/_example.json` for a filled one and `gold/README.md` for the full rules.

```json
{
  "course": {"code": "LAW171", "title": "Introduction to Law", "credits": 3, "university": "Queens"},
  "term": {"name": "Fall 2026", "start_date": "2026-09-02", "end_date": "2026-12-03"},
  "meetings": [
    {"type": "lecture", "days": ["Mon", "Wed"], "start_time": "10:05", "end_time": "11:25", "location": "Room 151"}
  ],
  "people": [
    {"role": "instructor", "name": "Prof. X", "email": "x@uni.ca", "office": "Goodes 402", "office_hours": "Tue 14:00-16:00"},
    {"role": "TA", "name": "Y", "email": "y@uni.ca", "office": null, "office_hours": "By appointment"}
  ],
  "deliverables": [
    {"name": "Midterm", "type": "exam", "due_date": "2026-10-21", "due_time": "10:05", "due_raw": "Week 7, in class", "weight": 25}
  ],
  "notes": "Quizzes: best 3 of 4 count."
}
```

- **Not in the syllabus -> `null`; no entries -> `[]`.** Never guess, never delete a field. Code treats every field as optional.
- Dates `YYYY-MM-DD`, times 24h `HH:MM`, days `Mon`-`Sun`, weight as a number (25, not "25%" or 0.25).
- `type`: assignment, exam, quiz, presentation, participation, project, other
- `due_raw`: the syllabus wording, exactly as written (fill it even when `due_date` is null)
- Anything that does not fit goes in `notes`.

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
