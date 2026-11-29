"""Convert gold records from the OLD format (due_date / due_time / due_raw) to the current
gold format in gold/README.md.

Usage (from the repo root):
    python src/convert_gold.py gold/final/A7.json gold/final/K24.json      # convert in place
    python src/convert_gold.py --dry-run gold/final/A7.json                # show the result only
    python src/validate_output.py gold/final                               # then check

Files already in the new format are left alone. No backup copy is written (a copy inside
gold/ would be read as an extra syllabus by the evaluation): Git keeps the original, so
`git restore <file>` undoes a conversion that hasn't been committed yet.

What it does automatically:
  - adds syllabus_id from the file name
  - due_date -> date_start and date_end, due_time -> time, due_raw -> note
  - term.year from the term name or dates, year_inferred false, date_format "mdy"
  - flag "optional" when the item name says optional
  - removes people entries where every field is null
  - university -> the short name in file_map.csv (e.g. "Bishop's University" -> Bishops)
  - type "quiz" -> "exam" (quizzes are exams in the current rules)
What a person still has to check against the PDF (listed per file):
  - year_inferred, date_format "dmy", other flags, "Week N" date ranges
"""
import csv
import json
import re
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
UNI_ALIASES = {
    "bishop's university": "Bishops", "bishops university": "Bishops", "bishop's": "Bishops",
    "mcgill university": "McGill", "university of toronto": "UofT", "u of t": "UofT",
    "queen's university": "Queens", "queens university": "Queens", "queen's": "Queens",
    "university of british columbia": "UBC", "maastricht university": "Maastricht",
}
SHORT = {"McGill", "Bishops", "UofT", "Queens", "UBC", "Maastricht"}


def file_map_universities():
    try:
        with open(REPO / "file_map.csv", encoding="utf-8-sig") as f:
            return {r["syllabus_id"].strip(): r["university"].strip() for r in csv.DictReader(f)}
    except Exception:
        return {}


def dump(d):
    """Same layout as the other gold files: one line per meeting, person and deliverable."""
    j = lambda v: json.dumps(v, ensure_ascii=False)
    out = ["{"]
    for k in [k for k in d if k not in ("meetings", "people", "deliverables", "notes")]:
        out += [f'  "{k}": {j(d[k])},', ""]
    for key in ("meetings", "people", "deliverables"):
        items = d.get(key) or []
        if not items:
            out += [f'  "{key}": [],', ""]
            continue
        out.append(f'  "{key}": [')
        out += [f"    {j(i)}" + ("," if n < len(items) - 1 else "") for n, i in enumerate(items)]
        out += ["  ],", ""]
    out += [f'  "notes": {j(d.get("notes"))}', "}"]
    text = "\n".join(out) + "\n"
    json.loads(text)  # never write invalid JSON
    return text


def is_old_format(d):
    items = d.get("deliverables") or []
    return any(k in x for x in items for k in ("due_date", "due_time", "due_raw")) or \
        "syllabus_id" not in d or "date_format" not in (d.get("term") or {})


def convert(old, sid, unis):
    checks = []
    t = old.get("term") or {}
    m = re.search(r"(19|20)\d{2}", t.get("name") or "")
    if m:
        year, src = int(m.group(0)), "term name"
    elif isinstance(t.get("year"), (int, str)) and str(t.get("year")).strip()[:4].isdigit():
        year, src = int(str(t["year"]).strip()[:4]), "existing year field"
    elif t.get("start_date"):
        year, src = int(t["start_date"][:4]), "term start date"
    else:
        dates = sorted(x.get("due_date") or x.get("date_start") for x in old.get("deliverables") or []
                       if x.get("due_date") or x.get("date_start"))
        year, src = (int(dates[0][:4]), "earliest deliverable date") if dates else (None, None)
    checks.append(f"year = {year} (from {src}); set year_inferred true if the syllabus never states it"
                  if year else "year unknown: fill term.year if the syllabus states it")

    course = dict(old.get("course") or {})
    uni = course.get("university")
    if sid in unis:
        course["university"] = unis[sid]
    elif uni and uni not in SHORT:
        course["university"] = UNI_ALIASES.get(str(uni).lower().strip(), uni)
    if course.get("university") != uni:
        checks.append(f"university {uni!r} -> {course.get('university')!r}")

    new = {
        "syllabus_id": sid,
        "course": {k: course.get(k) for k in ("code", "title", "credits", "university")},
        "term": {"name": t.get("name"), "year": year, "year_inferred": bool(t.get("year_inferred", False)),
                 "start_date": t.get("start_date"), "end_date": t.get("end_date"),
                 "date_format": t.get("date_format") or "mdy"},
        "meetings": [{k: mt.get(k) for k in ("type", "days", "start_time", "end_time", "location")}
                     for mt in old.get("meetings") or []],
        "people": [],
        "deliverables": [],
        "notes": old.get("notes"),
    }
    if not t.get("date_format"):
        checks.append('date_format set to "mdy": change to "dmy" if numeric dates are day-first')
    for p in old.get("people") or []:
        if all(p.get(k) is None for k in ("name", "email", "office", "office_hours")):
            checks.append(f"removed empty {p.get('role') or 'person'} entry")
            continue
        new["people"].append({k: p.get(k) for k in ("role", "name", "email", "office", "office_hours")})

    for x in old.get("deliverables") or []:
        start = x.get("date_start", x.get("due_date"))
        end = x.get("date_end") or start
        note = x.get("note", x.get("due_raw"))
        typ = x.get("type")
        if typ == "quiz":
            typ = "exam"
            checks.append(f"'{x.get('name')}': type quiz -> exam")
        flag = x.get("flag")
        if flag is None and "optional" in (x.get("name") or "").lower():
            flag = "optional"
            checks.append(f"'{x.get('name')}': flag set to optional")
        if start is None and note and re.search(r"\bweek\s*\d+", note, re.I):
            checks.append(f"'{x.get('name')}': note mentions a week; rule 3 says use that week's Mon-Sun range")
        new["deliverables"].append({
            "name": x.get("name"), "type": typ,
            "date_start": start, "date_end": end, "time": x.get("time", x.get("due_time")),
            "weight": x.get("weight"), "flag": flag, "note": note,
        })
    return new, checks


def main(argv):
    dry = "--dry-run" in argv
    paths = [Path(a) for a in argv if a != "--dry-run"]
    if not paths:
        print(__doc__)
        return 2
    unis = file_map_universities()
    for p in paths:
        try:
            old = json.loads(p.read_text(encoding="utf-8"))
        except Exception as e:
            print(f"✗ {p}: not valid JSON ({e}); fix it first")
            continue
        if not is_old_format(old):
            print(f"= {p}: already in the new format, left alone")
            continue
        new, checks = convert(old, p.stem, unis)
        text = dump(new)
        if dry:
            print(f"--- {p} (dry run, not written) ---\n{text}")
        else:
            p.write_text(text, encoding="utf-8")
            print(f"✓ {p}: converted (undo with: git restore {p.as_posix()})")
        for c in checks:
            print(f"    check: {c}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
