"""SAM demo core: load course JSON (gold format), validate it, merge courses,
find crunch weeks, compute grades, and export an .ics calendar.

Every field may be missing or null: functions use .get() and never fail on gaps.
Plain Python + pandas only."""
import json
from datetime import date, datetime, timedelta
from pathlib import Path

import pandas as pd

DELIVERABLE_TYPES = {"assignment", "exam", "quiz", "presentation",
                     "participation", "project", "other"}
FLAGS = {"optional", "tentative", "recurring"}
DAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
ICS_DAYS = ["MO", "TU", "WE", "TH", "FR", "SA", "SU"]


# ---------- loading ----------

def load_course(source, fallback_code=None):
    """Load one course from a file path or a JSON string.
    The course code falls back to syllabus_id, then to fallback_code (e.g. the file name)."""
    p = Path(str(source))
    path = None
    if len(str(source)) < 500 and p.exists():
        data = json.loads(p.read_text(encoding="utf-8"))
        fallback_code = fallback_code or p.stem
        path = str(p)
    else:
        data = json.loads(source)
    data["course"] = data.get("course") or {}
    if not data["course"].get("code"):
        data["course"]["code"] = data.get("syllabus_id") or fallback_code or "UNKNOWN"
    for key in ("meetings", "people", "deliverables"):
        data[key] = data.get(key) or []
    data["term"] = data.get("term") or {}
    data["_path"] = path  # where to save edits (None for uploads); never written to the file
    return data


def save_course(course, path=None):
    """Write a course back to JSON in the gold layout (one line per meeting, person and deliverable)."""
    d = {k: v for k, v in course.items() if not k.startswith("_")}
    j = lambda v: json.dumps(v, ensure_ascii=False)
    out = ["{"]
    keys = [k for k in d if k not in ("meetings", "people", "deliverables", "notes")]
    for k in keys:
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
    if path:
        Path(path).write_text(text, encoding="utf-8")
    return text


def load_folder(folder):
    """All course files in a folder, skipping files whose name starts with '_'."""
    return [load_course(p) for p in sorted(Path(folder).glob("*.json")) if not p.name.startswith("_")]


def code(course):
    return course["course"]["code"]


# ---------- lenient input parsing (for the editor) ----------

_DAY_NAMES = {"mo": "Mon", "tu": "Tue", "we": "Wed", "th": "Thu", "fr": "Fri", "sa": "Sat", "su": "Sun"}


def parse_days(text):
    """'Fri', 'friday', 'FRI', 'Mon/Wed', 'Mon & Wed', 'Monday and Wednesday', 'Tues, Thurs'
    -> (['Mon', 'Wed'], [words it could not read]). Single letters are not guessed (T could be Tue or Thu)."""
    if text is None:
        return [], []
    if isinstance(text, (list, tuple)):
        text = ", ".join(str(t) for t in text)
    words = [w for w in __import__("re").split(r"[\s,;/&+]+|\band\b", str(text), flags=2) if w and w.strip()]
    days, unknown = [], []
    for w in words:
        key = w.strip().lower()[:2]
        day = _DAY_NAMES.get(key) if len(w.strip()) >= 2 else None
        if day:
            if day not in days:
                days.append(day)
        else:
            unknown.append(w.strip())
    return days, unknown


def parse_time(text):
    """'14:35', '2:35pm', '2:35 PM', '2.35 p.m.', '2pm', '08:05', '8h05' -> 'HH:MM' (24h), else None."""
    if text is None:
        return None
    t = str(text).strip().lower().replace(".", ":").replace("h", ":").replace(" ", "")
    t = t.replace("a:m:", "am").replace("p:m:", "pm").replace("a:m", "am").replace("p:m", "pm")
    m = __import__("re").fullmatch(r"(\d{1,2})(?::(\d{2}))?(am|pm)?", t)
    if not m:
        return None
    h, mins, ampm = int(m.group(1)), int(m.group(2) or 0), m.group(3)
    if ampm == "pm" and h < 12:
        h += 12
    if ampm == "am" and h == 12:
        h = 0
    if not m.group(2) and not ampm:
        return None  # a bare number like "2" is too ambiguous
    if h > 23 or mins > 59:
        return None
    return f"{h:02d}:{mins:02d}"


# ---------- syllabus PDFs ----------

def find_pdf(course, folders):
    """The syllabus PDF for a course: <id>.pdf, or a Drive-style name '<id>-University-COURSE.pdf'."""
    import re as _re
    sid = course.get("syllabus_id") or ""
    for folder in folders:
        folder = Path(folder)
        if not folder.is_dir() or not sid:
            continue
        for p in sorted(folder.glob("*.pdf")):
            if p.stem == sid or _re.match(rf"^{_re.escape(sid)}\s*-", p.name):
                return p
    return None


def pdf_page_count(path):
    import pypdfium2 as pdfium
    pdf = pdfium.PdfDocument(str(path))
    try:
        return len(pdf)
    finally:
        pdf.close()


def render_pdf_page(path, page_number, scale=1.6):
    """One page (1-based) as a PIL image."""
    import pypdfium2 as pdfium
    pdf = pdfium.PdfDocument(str(path))
    try:
        page = pdf[page_number - 1]
        return page.render(scale=scale).to_pil()
    finally:
        pdf.close()


def _date(s):
    try:
        return date.fromisoformat(s) if s else None
    except (TypeError, ValueError):
        return None


def _time(s):
    try:
        return datetime.strptime(s, "%H:%M").time() if s else None
    except (TypeError, ValueError):
        return None


def _num(x):
    return isinstance(x, (int, float)) and not isinstance(x, bool)


def dates_of(d):
    """(start, end) for a deliverable. A single date fills both; a missing end copies the start."""
    start, end = _date(d.get("date_start")), _date(d.get("date_end"))
    if start and not end:
        end = start
    if end and not start:
        start = end
    return start, end


def when_label(d):
    """Human-readable date: 'Mon Oct 19, 23:59', 'Oct 12 - Oct 18', or 'No date'."""
    start, end = dates_of(d)
    if not start:
        return "No date"
    if start == end:
        out = start.strftime("%a %b %d")
        return out + (f", {d['time']}" if _time(d.get("time")) else "")
    return f"{start:%b %d} - {end:%b %d}"


# ---------- validation (warnings only, never errors) ----------

def validate(course):
    w = []
    items = course["deliverables"]
    if not items:
        w.append("No deliverables found.")
    weights = [d.get("weight") for d in items if _num(d.get("weight"))]
    if items and len(weights) < len(items):
        w.append(f"{len(items) - len(weights)} deliverable(s) have no weight.")
    if weights and abs(sum(weights) - 100) > 0.5:
        w.append(f"Weights sum to {sum(weights):g}%, not 100%.")
    for d in items:
        n = d.get("name") or "(unnamed)"
        if d.get("type") and d["type"] not in DELIVERABLE_TYPES:
            w.append(f"'{n}': unknown type '{d['type']}'.")
        if d.get("flag") and d["flag"] not in FLAGS:
            w.append(f"'{n}': unknown flag '{d['flag']}'.")
        for k in ("date_start", "date_end"):
            if d.get(k) and not _date(d[k]):
                w.append(f"'{n}': bad {k} '{d[k]}' (use YYYY-MM-DD).")
        start, end = dates_of(d)
        if start and end and end < start:
            w.append(f"'{n}': date_end is before date_start.")
        if not start and d.get("type") != "participation":
            w.append(f"'{n}': no usable date" + (f" ({d['note']})." if d.get("note") else "."))
    t = course["term"]
    if not (_date(t.get("start_date")) and _date(t.get("end_date"))):
        w.append("Term start/end date missing: weekly classes can't be put on the calendar.")
    return w


# ---------- merged views ----------

COLS = ["course", "deliverable", "type", "when", "date_start", "date_end", "time",
        "weight", "flag", "note"]


def merge(courses):
    """One row per deliverable across all courses, sorted by date (undated last)."""
    rows = []
    for c in courses:
        for d in c["deliverables"]:
            start, end = dates_of(d)
            rows.append([code(c), d.get("name") or "(unnamed)", d.get("type"), when_label(d),
                         start, end, d.get("time"),
                         float(d["weight"]) if _num(d.get("weight")) else None,
                         d.get("flag"), d.get("note")])
    df = pd.DataFrame(rows, columns=COLS)
    df["date_start"] = pd.to_datetime(df["date_start"])
    df["date_end"] = pd.to_datetime(df["date_end"])
    return df.sort_values(["date_start", "time"], na_position="last").reset_index(drop=True)


def schedule(courses):
    """Weekly class schedule: one row per meeting per day."""
    rows = []
    for c in courses:
        for m in c["meetings"]:
            for day in m.get("days") or []:
                rows.append([day, m.get("start_time"), m.get("end_time"),
                             code(c), m.get("type"), m.get("location")])
    df = pd.DataFrame(rows, columns=["day", "start", "end", "course", "type", "location"])
    df["_d"] = df["day"].map({d: i for i, d in enumerate(DAYS)})
    return df.sort_values(["_d", "start"]).drop(columns="_d").reset_index(drop=True)


def clash_weeks(df, min_items=3, min_weight=40):
    """Weekly workload across courses, by the week each item starts in. A week is a
    'crunch week' when it has at least min_items deliverables OR at least min_weight %
    at stake (arbitrary defaults: tune them)."""
    cols = ["week_start", "n_items", "total_weight", "n_courses", "items", "crunch"]
    dated = df.dropna(subset=["date_start"]).copy()
    if dated.empty:
        return pd.DataFrame(columns=cols)
    dated["weight"] = dated["weight"].fillna(0)
    dated["week_start"] = dated["date_start"] - pd.to_timedelta(dated["date_start"].dt.weekday, unit="D")
    dated["label"] = dated["course"] + ": " + dated["deliverable"]
    weekly = (dated.groupby("week_start")
              .agg(n_items=("deliverable", "count"), total_weight=("weight", "sum"),
                   n_courses=("course", "nunique"), items=("label", "; ".join))
              .reset_index())
    weekly["crunch"] = (weekly["n_items"] >= min_items) | (weekly["total_weight"] >= min_weight)
    return weekly[cols]


# ---------- grades ----------

def parse_score(text, weight=None):
    """Turn what a student types into a percentage.
    Returns (percent or None, how it was read, or an error message).
      '25/25', '18.5/20', '18,5 / 20', '18.5 out of 20' -> points out of a total
      '92%'                                              -> a percentage
      a bare number n:  n <= item weight -> points out of the weight (25 on a 25% quiz = full marks)
                        otherwise        -> a percentage (100 = full marks)
    """
    if text is None or (isinstance(text, float) and text != text):
        return None, ""
    t = str(text).strip().lower().replace(",", ".").replace("out of", "/").replace(" ", "")
    if not t:
        return None, ""
    try:
        if "/" in t:
            a, b = t.split("/", 1)
            a, b = float(a.rstrip("%")), float(b.rstrip("%"))
            if b <= 0:
                return None, "can't divide by 0"
            pct = a / b * 100
            read = f"{a:g}/{b:g} = {pct:.1f}%"
        elif t.endswith("%"):
            pct = float(t[:-1])
            read = f"{pct:g}%"
        else:
            n = float(t)
            if _num(weight) and 0 < weight < 100 and n <= weight:
                pct = n / weight * 100
                read = f"{n:g}/{weight:g} = {pct:.1f}%"
            else:
                pct = n
                read = f"{pct:g}%"
    except ValueError:
        return None, "not understood: try 18/20 or 90%"
    if pct < 0 or pct > 110:
        return None, f"{pct:.0f}% looks wrong: try 18/20 or 90%"
    return pct, read


def grade_summary(course, scores, skip=()):
    """Everything the grade panel shows. scores: {deliverable index: percent}.
    Skipped optional items are left out and their weight is spread over the rest."""
    items = course["deliverables"]
    total = sum(d["weight"] for i, d in enumerate(items) if _num(d.get("weight")) and i not in skip)
    earned = sum(d["weight"] * scores[i] / 100 for i, d in enumerate(items)
                 if i in scores and _num(d.get("weight")) and i not in skip)
    graded = sum(d["weight"] for i, d in enumerate(items)
                 if i in scores and _num(d.get("weight")) and i not in skip)
    remaining = total - graded
    scale = 100 / total if total else 0
    return {
        "total": total, "graded": graded, "remaining": remaining,
        "earned": earned * scale,                     # points banked, out of 100
        "lost": (graded - earned) * scale,            # points already lost, out of 100
        "average": earned / graded * 100 if graded else None,
        "minimum": earned * scale,                    # zero on everything left
        "maximum": (earned + remaining) * scale,      # full marks on everything left
    }


def needed_for(summary, target):
    """Average % needed on the ungraded items to reach `target` (None if nothing left)."""
    if summary["remaining"] <= 0 or not summary["total"]:
        return None
    need_points = target / 100 * summary["total"] - summary["earned"] / (100 / summary["total"])
    return need_points / summary["remaining"] * 100


def current_grade(course, scores):
    """scores: {deliverable index: score out of 100}. Returns (points earned,
    weight graded so far, average on graded work or None)."""
    earned = done = 0.0
    for i, d in enumerate(course["deliverables"]):
        s, w = scores.get(i), d.get("weight")
        if s is not None and _num(w):
            earned += w * s / 100
            done += w
    return earned, done, (earned / done * 100 if done else None)


def needed_on_remaining(course, scores, target, skip=()):
    """Average needed on ungraded items to reach `target` (% of the final grade).
    Items whose index is in `skip` (optional items the student won't do) are left out,
    and their weight is assumed to be spread proportionally over the rest."""
    earned, done, _ = current_grade(course, scores)
    total = sum(d["weight"] for i, d in enumerate(course["deliverables"])
                if _num(d.get("weight")) and i not in skip)
    remaining = total - done
    return (target * total / 100 - earned) / remaining * 100 if remaining > 0 else None


# ---------- .ics export ----------

def _esc(text):
    return (str(text).replace("\\", "\\\\").replace(";", "\\;")
            .replace(",", "\\,").replace("\n", "\\n"))


def to_ics(courses, include_classes=True):
    """Deadlines and weekly classes as an iCalendar file.
    - single date + time -> 30-minute event at that time
    - single date, no time -> all-day event
    - date range ("Week 7") -> all-day event spanning the range
    - flag 'tentative' -> marked tentative; 'optional' -> '(optional)' in the title
    Times are 'floating': calendar apps show them in the student's own time zone."""
    stamp = datetime.utcnow().strftime("%Y%m%dT%H%M%SZ")
    out = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//SAM Student Agenda Maker//EN"]
    n = 0
    for c in courses:
        cc = code(c)
        for d in c["deliverables"]:
            start, end = dates_of(d)
            if not start:
                continue
            n += 1
            w = d.get("weight")
            title = f"{cc} - {d.get('name') or 'Deliverable'}" + (f" ({w:g}%)" if _num(w) else "")
            if d.get("flag") == "optional":
                title += " (optional)"
            if d.get("flag") == "tentative":
                title = "[tentative] " + title
            t = _time(d.get("time"))
            out += ["BEGIN:VEVENT", f"UID:sam-{cc}-d{n}@sam.local", f"DTSTAMP:{stamp}"]
            if t and start == end:
                s = datetime.combine(start, t)
                out += [f"DTSTART:{s:%Y%m%dT%H%M%S}", f"DTEND:{s + timedelta(minutes=30):%Y%m%dT%H%M%S}"]
            else:
                out += [f"DTSTART;VALUE=DATE:{start:%Y%m%d}",
                        f"DTEND;VALUE=DATE:{end + timedelta(days=1):%Y%m%d}"]
            if d.get("flag") == "tentative":
                out.append("STATUS:TENTATIVE")
            out.append(f"SUMMARY:{_esc(title)}")
            if d.get("note"):
                out.append(f"DESCRIPTION:{_esc(d['note'])}")
            out.append("END:VEVENT")
        if not include_classes:
            continue
        t0, t1 = _date(c["term"].get("start_date")), _date(c["term"].get("end_date"))
        if not (t0 and t1):
            continue
        for m in c["meetings"]:
            days = [x for x in (m.get("days") or []) if x in DAYS]
            st, en = _time(m.get("start_time")), _time(m.get("end_time"))
            if not (days and st and en):
                continue
            first = min(t0 + timedelta(days=(DAYS.index(x) - t0.weekday()) % 7) for x in days)
            n += 1
            out += ["BEGIN:VEVENT", f"UID:sam-{cc}-m{n}@sam.local", f"DTSTAMP:{stamp}",
                    f"DTSTART:{datetime.combine(first, st):%Y%m%dT%H%M%S}",
                    f"DTEND:{datetime.combine(first, en):%Y%m%dT%H%M%S}",
                    f"RRULE:FREQ=WEEKLY;BYDAY={','.join(ICS_DAYS[DAYS.index(x)] for x in days)};UNTIL={t1:%Y%m%d}T235959",
                    f"SUMMARY:{_esc(cc + ' ' + (m.get('type') or 'class'))}"]
            if m.get("location"):
                out.append(f"LOCATION:{_esc(m['location'])}")
            out.append("END:VEVENT")
    out.append("END:VCALENDAR")
    return "\r\n".join(out) + "\r\n"


# ---------- pipeline check: compare an extraction with its answer key ----------

def _name_key(s):
    import re as _re
    return " ".join(_re.findall(r"[a-z0-9]+", str(s or "").lower()))


def _similar(a, b):
    from difflib import SequenceMatcher
    a, b = _name_key(a), _name_key(b)
    if not a or not b:
        return 0.0
    if a in b or b in a:
        return 1.0
    return SequenceMatcher(None, a, b).ratio()


def compare_to_gold(pred, gold, threshold=0.6):
    """Match each answer-key deliverable to the closest extracted one (by name), then check its date
    and weight. A quick demo check, not the official evaluator (evaluate.ipynb).
    Returns (rows, extra): one row per answer-key item, and the extracted items that matched nothing."""
    preds = list(pred.get("deliverables") or [])
    used, rows = set(), []
    for g in gold.get("deliverables") or []:
        best, score = None, 0.0
        for i, p in enumerate(preds):
            if i in used:
                continue
            s = _similar(g.get("name"), p.get("name"))
            if s > score:
                best, score = i, s
        p = preds[best] if best is not None and score >= threshold else None
        if p is not None:
            used.add(best)
        w = lambda d: float(d["weight"]) if _num(d.get("weight")) else None
        rows.append({
            "Answer key": g.get("name"),
            "Key date": when_label(g),
            "Extracted as": p.get("name") if p else None,
            "Extracted date": when_label(p) if p else None,
            "Found": p is not None,
            "Date right": p is not None and dates_of(g) == dates_of(p),
            "Weight right": p is not None and w(g) == w(p),
        })
    extra = [p for i, p in enumerate(preds) if i not in used]
    return rows, extra
