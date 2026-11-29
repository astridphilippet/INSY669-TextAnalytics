"""Check extraction outputs (or gold records) against the gold format in gold/README.md.

Usage (from the repo root):
    python src/validate_output.py outputs/predictions/A3          # a folder of JSON files
    python src/validate_output.py gold/final gold/dev             # several folders
    python src/validate_output.py outputs/predictions/A3/K29.json # one file

ERRORS   break the format: the evaluation or the demo may not read the file correctly.
WARNINGS are allowed by the format but worth a look (weights not summing to 100, no date, ...).
Exit code 1 if any file has errors, so it can be used as a check before committing.
Files whose name starts with "_" (templates, examples) are skipped.
"""
import json
import re
import sys
from pathlib import Path

# Allowed values, from gold/README.md (keep in sync if the team changes the rules)
DELIVERABLE_TYPES = {"assignment", "exam", "presentation", "participation", "project", "other"}
FLAGS = {None, "optional", "tentative", "recurring"}
ROLES = {"instructor", "TA", "coordinator"}
MEETING_TYPES = {None, "lecture", "lab", "tutorial", "seminar"}
DAYS = {"Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"}
DATE_FORMATS = {"mdy", "dmy"}
UNIVERSITIES = {"McGill", "Bishops", "UofT", "Queens", "UBC", "Maastricht"}

TOP_KEYS = ["syllabus_id", "course", "term", "meetings", "people", "deliverables", "notes"]
COURSE_KEYS = ["code", "title", "credits", "university"]
TERM_KEYS = ["name", "year", "year_inferred", "start_date", "end_date", "date_format"]
MEETING_KEYS = ["type", "days", "start_time", "end_time", "location"]
PERSON_KEYS = ["role", "name", "email", "office", "office_hours"]
DELIVERABLE_KEYS = ["name", "type", "date_start", "date_end", "time", "weight", "flag", "note"]

DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
TIME_RE = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def _is_num(x):
    return isinstance(x, (int, float)) and not isinstance(x, bool)


def _date_ok(s):
    if not isinstance(s, str) or not DATE_RE.match(s):
        return False
    from datetime import date
    try:
        date.fromisoformat(s)
        return True
    except ValueError:
        return False


def check(d, file_id=None):
    """Return (errors, warnings) for one parsed record."""
    E, W = [], []

    if not isinstance(d, dict):
        return ["top level is not a JSON object"], W
    for k in TOP_KEYS:
        if k not in d:
            E.append(f"missing top-level field '{k}'")
    for k in d:
        if k not in TOP_KEYS:
            W.append(f"extra top-level field '{k}' (not in the gold format)")
    if file_id and d.get("syllabus_id") not in (None, "", file_id):
        E.append(f"syllabus_id '{d.get('syllabus_id')}' does not match the file name '{file_id}'")

    course = d.get("course") or {}
    for k in COURSE_KEYS:
        if k not in course:
            E.append(f"course: missing '{k}'")
    if course.get("credits") is not None and not _is_num(course["credits"]):
        E.append(f"course.credits must be a number, got {course['credits']!r}")
    if course.get("university") is not None and course["university"] not in UNIVERSITIES:
        W.append(f"course.university {course['university']!r} is not one of {sorted(UNIVERSITIES)}")

    term = d.get("term") or {}
    for k in TERM_KEYS:
        if k not in term:
            E.append(f"term: missing '{k}'")
    if term.get("year") is not None and not isinstance(term["year"], int):
        E.append(f"term.year must be a whole number, got {term['year']!r}")
    if not isinstance(term.get("year_inferred", False), bool):
        E.append("term.year_inferred must be true or false")
    for k in ("start_date", "end_date"):
        if term.get(k) is not None and not _date_ok(term[k]):
            E.append(f"term.{k} must be YYYY-MM-DD, got {term[k]!r}")
    if term.get("date_format") not in DATE_FORMATS:
        E.append(f"term.date_format must be 'mdy' or 'dmy', got {term.get('date_format')!r}")
    if _date_ok(term.get("start_date")) and _date_ok(term.get("end_date")):
        if term["end_date"] < term["start_date"]:
            E.append("term ends before it starts")
        elif int(term["end_date"][:4]) - int(term["start_date"][:4]) > 1:
            W.append(f"term spans {term['start_date']} to {term['end_date']}: typo in a year?")

    for i, m in enumerate(d.get("meetings") or []):
        tag = f"meetings[{i}]"
        for k in MEETING_KEYS:
            if k not in m:
                E.append(f"{tag}: missing '{k}'")
        if m.get("type") not in MEETING_TYPES:
            W.append(f"{tag}.type {m.get('type')!r} is not lecture/lab/tutorial")
        days = m.get("days")
        if not isinstance(days, list):
            E.append(f"{tag}.days must be a list like [\"Mon\", \"Wed\"]")
        else:
            for x in days:
                if x not in DAYS:
                    E.append(f"{tag}.days: {x!r} must be one of Mon..Sun")
        for k in ("start_time", "end_time"):
            if m.get(k) is not None and not TIME_RE.match(str(m[k])):
                E.append(f"{tag}.{k} must be 24-hour HH:MM, got {m[k]!r}")

    for i, p in enumerate(d.get("people") or []):
        tag = f"people[{i}]"
        for k in PERSON_KEYS:
            if k not in p:
                E.append(f"{tag}: missing '{k}'")
        if p.get("role") not in ROLES:
            E.append(f"{tag}.role must be instructor/TA/coordinator, got {p.get('role')!r}")
        if all(p.get(k) is None for k in ("name", "email", "office", "office_hours")):
            E.append(f"{tag}: every field is null (remove the entry instead)")
        if p.get("email") and not EMAIL_RE.match(p["email"]):
            W.append(f"{tag}.email {p['email']!r} does not look like an email")

    items = d.get("deliverables") or []
    if not items:
        W.append("no deliverables")
    weights = []
    for i, x in enumerate(items):
        tag = f"deliverables[{i}] '{x.get('name')}'"
        for k in DELIVERABLE_KEYS:
            if k not in x:
                E.append(f"{tag}: missing '{k}'")
        if not x.get("name"):
            E.append(f"{tag}: name is empty")
        if x.get("type") not in DELIVERABLE_TYPES:
            E.append(f"{tag}: type {x.get('type')!r} must be one of {sorted(DELIVERABLE_TYPES)}")
        if x.get("flag") not in FLAGS:
            E.append(f"{tag}: flag {x.get('flag')!r} must be null/optional/tentative/recurring")
        ds, de = x.get("date_start"), x.get("date_end")
        for k, v in (("date_start", ds), ("date_end", de)):
            if v is not None and not _date_ok(v):
                E.append(f"{tag}: {k} must be YYYY-MM-DD, got {v!r}")
        if (ds is None) != (de is None):
            E.append(f"{tag}: date_start and date_end must both be set or both null")
        if _date_ok(ds) and _date_ok(de) and de < ds:
            E.append(f"{tag}: date_end is before date_start")
        if x.get("time") is not None and not TIME_RE.match(str(x["time"])):
            E.append(f"{tag}: time must be 24-hour HH:MM, got {x['time']!r}")
        w = x.get("weight")
        if w is not None:
            if not _is_num(w):
                E.append(f"{tag}: weight must be a number like 20, got {w!r}")
            elif not 0 <= w <= 100:
                E.append(f"{tag}: weight {w} is outside 0-100")
            elif 0 < w < 1:
                W.append(f"{tag}: weight {w} looks like a fraction; percent is expected (20, not 0.2)")
            else:
                weights.append(w)
        if ds is None and x.get("type") != "participation" and not x.get("note"):
            W.append(f"{tag}: no date and no note explaining why")
        if _date_ok(ds) and _date_ok(term.get("start_date")) and _date_ok(term.get("end_date")):
            from datetime import date, timedelta
            lo = date.fromisoformat(term["start_date"]) - timedelta(days=14)
            hi = date.fromisoformat(term["end_date"]) + timedelta(days=30)
            if not lo <= date.fromisoformat(ds) <= hi:
                W.append(f"{tag}: {ds} is far outside the term ({term['start_date']} to {term['end_date']})")
    if weights and abs(sum(weights) - 100) > 0.5:
        W.append(f"weights sum to {sum(weights):g}%, not 100% (fine if explained in a note)")
    return E, W


def files_from(args):
    for a in args:
        p = Path(a)
        if p.is_dir():
            yield from sorted(f for f in p.glob("*.json") if not f.name.startswith("_"))
        elif p.suffix == ".json":
            yield p
        else:
            print(f"skipping {a}: not a folder or .json file")


def main(argv):
    if not argv:
        print(__doc__)
        return 2
    n_files = n_bad = n_warn = 0
    for f in files_from(argv):
        n_files += 1
        try:
            d = json.loads(f.read_text(encoding="utf-8"))
        except Exception as e:
            print(f"✗ {f}: not valid JSON ({e})")
            n_bad += 1
            continue
        errors, warnings = check(d, f.stem)
        if errors:
            n_bad += 1
        if warnings:
            n_warn += 1
        mark = "✗" if errors else ("!" if warnings else "✓")
        print(f"{mark} {f}" + ("" if errors or warnings else "  OK"))
        for e in errors:
            print(f"    ERROR   {e}")
        for w in warnings:
            print(f"    warning {w}")
    print(f"\n{n_files} file(s): {n_files - n_bad} without errors, {n_bad} with errors, {n_warn} with warnings")
    return 1 if n_bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
