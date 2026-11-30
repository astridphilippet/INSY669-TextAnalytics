# Extraction pipeline: contract

What the extraction pipeline (A1 / A2 / A3) should take in and give back, so that its output plugs straight into **Aleks's evaluation** and **Eglantine's demo** with no conversion. Alek owns the pipeline; this page only fixes the edges.

## 1. One function per approach

```python
# src/extract.py (Alek)
def extract(pdf_path: str, approach: str = "A3") -> dict:
    """Read one syllabus PDF and return one course record in the gold format."""
```

- `approach` is `"A1"` (rules), `"A2"` (generic LLM) or `"A3"` (structured pipeline). Ablation steps can be extra values, e.g. `"A3_schema"`, `"A3_sections"`, `"A3_fewshot"`, `"A3_full"`.
- It **always returns a dict**, never raises on a bad syllabus. If something can't be extracted, the field is `null` (or `[]` for lists), as in the gold rules.
- Internally it uses `parse_syllabi.py` to cut the PDF into blocks. Alex's classifier was meant to pick the relevant blocks but was not connected in the final run (A3_sections uses a keyword stand-in). The demo only needs this one function.

## 2. Output format = the gold format

Exactly the structure of `gold/_template.json`, following every rule in `gold/README.md`. In short:

- `syllabus_id` = the ID from the file name (`K29-Queens-LAW171.pdf` → `"K29"`)
- dates `YYYY-MM-DD`, times 24-hour `HH:MM`, days `Mon`..`Sun`
- `deliverables[].type` ∈ assignment, exam, presentation, participation, project, other (quizzes are `exam`)
- `flag` ∈ null, optional, tentative, recurring
- `weight` is a number (20, not "20%"), `null` if not stated or rule-based
- `date_start` and `date_end` both set (same day for a single date, a range for "Week 7") or both `null`
- vague wording ("Week 7", "TBD") goes in `note`

## 3. Where to save outputs

```
outputs/predictions/<approach>/<syllabus_id>.json
e.g. outputs/predictions/A3/K29.json
```

One file per test syllabus per approach. Aleks's evaluation compares `outputs/predictions/<approach>/` with `gold/final/` file by file, and the demo can load any of these files directly.

## 4. Check outputs before handing them over

```bash
python src/validate_output.py outputs/predictions/A3
```

Lists every format error (bad date, unknown type, weight as text, ...) and warnings (weights not summing to 100, an item with no date and no note). **Errors** must be fixed; **warnings** are worth a look. The same script works on gold records: `python src/validate_output.py gold/final gold/dev`.

## 5. Date helpers (optional, rules 2 and 3)

`src/dates.py` handles the date rules with plain code, which is more reliable than asking the LLM to do date arithmetic:

```python
from src.dates import parse_date, week_range, resolve_deliverable_dates

parse_date("Oct 19", term_year=2026)                 # '2026-10-19'
parse_date("03/04/2026", date_format="dmy")          # '2026-04-03' (Maastricht: day first)
parse_date("Jan 23", term_year=2026, term_start="2026-09-08")   # '2027-01-23' (Fall/Winter course)
week_range(7, "2026-09-02")                          # ('2026-10-12', '2026-10-18')
resolve_deliverable_dates("~WEEK 13", term)          # ('2024-04-01', '2024-04-07')
```

A good split of work: the LLM copies the date wording into `note` and finds the term start; `resolve_deliverable_dates(note, term)` turns it into `date_start` / `date_end`. Anything it can't resolve stays `null`.

Limits: `week_range` doesn't skip reading weeks, so check it against any dated week in the syllabus. Inferring a year from weekdays alone is ambiguous across many years, so `infer_year*` returns `None` unless the candidate years are narrowed (e.g. `range(2022, 2028)`).

## 6. Which gold records the pipeline may use

| Use | Allowed | Why |
|---|---|---|
| Few-shot examples in prompts, prompt tuning, debugging | `gold/dev/` only (e.g. `K38`; Alex's `A21`, `D2` once pushed) | These are training syllabi |
| Final scores | `gold/final/` (the test set in `split.csv`) | Used **once**, for the reported results |
| Anything else from `gold/final/` | ❌ Never in prompts, never for tuning | Otherwise the test scores are inflated |

Tune on `gold/dev/`, then run the final setup once on the test set.
