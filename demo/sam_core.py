"""SAM demo core: load course JSON (gold/ format), validate it, merge courses,
find crunch weeks, compute grades, and export an .ics calendar.

Every field may be missing or null: functions use .get() and never fail on gaps.
Plain Python + pandas only."""
import json
from datetime import date, datetime, timedelta
from pathlib import Path

import pandas as pd

DELIVERABLE_TYPES = {"assignment", "exam", "quiz", "presentation",
                     "participation", "project", "other"}
DAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
ICS_DAYS = ["MO", "TU", "WE", "TH", "FR", "SA", "SU"]


# ---------- loading ----------

def load_course(source, fallback_code=None):
    """Load one course from a file path or a JSON string.
    fallback_code is used when course.code is missing (e.g. the file name)."""
    p = Path(str(source))
    if len(str(source)) < 500 and p.exists():
        data = json.loads(p.read_text(encoding="utf-8"))
        fallback_code = fallback_code or p.stem
    else:
        data = json.loads(source)
    data["course"] = data.get("course") or {}
    if not data["course"].get("code"):
        data["course"]["code"] = fallback_code or "UNKNOWN"
    for key in ("meetings", "people", "deliverables"):
        data[key] = data.get(key) or []
    data["term"] = data.get("term") or {}
    return data


def code(course):
    return course["course"]["code"]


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
        if d.get("due_date") and not _date(d["due_date"]):
            w.append(f"'{n}': bad date '{d['due_date']}' (use YYYY-MM-DD).")
        if not d.get("due_date"):
            w.append(f"'{n}': no exact date (syllabus says '{d.get('due_raw') or 'nothing'}').")
    t = course["term"]
    if not (_date(t.get("start_date")) and _date(t.get("end_date"))):
        w.append("Term start/end date missing: weekly classes can't be put on the calendar.")
    return w


# ---------- merged views ----------

def merge(courses):
    """One row per deliverable across all courses."""
    cols = ["course", "deliverable", "type", "due_date", "due_time", "due_raw", "weight"]
    rows = []
    for c in courses:
        for d in c["deliverables"]:
            rows.append([code(c), d.get("name") or "(unnamed)", d.get("type"),
                         _date(d.get("due_date")), d.get("due_time"), d.get("due_raw"),
                         float(d["weight"]) if _num(d.get("weight")) else 0.0])
    df = pd.DataFrame(rows, columns=cols)
    df["due_date"] = pd.to_datetime(df["due_date"])
    return df.sort_values("due_date", na_position="last").reset_index(drop=True)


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
    """Weekly workload across courses. A week is a 'crunch week' when it has at least
    min_items deliverables OR at least min_weight % at stake (arbitrary defaults: tune them)."""
    dated = df.dropna(subset=["due_date"]).copy()
    if dated.empty:
        return pd.DataFrame()
    dated["week_start"] = dated["due_date"] - pd.to_timedelta(dated["due_date"].dt.weekday, unit="D")
    dated["label"] = dated["course"] + ": " + dated["deliverable"]
    weekly = (dated.groupby("week_start")
              .agg(n_items=("deliverable", "count"), total_weight=("weight", "sum"),
                   n_courses=("course", "nunique"), items=("label", "; ".join))
              .reset_index())
    weekly["crunch"] = (weekly["n_items"] >= min_items) | (weekly["total_weight"] >= min_weight)
    return weekly


# ---------- grades ----------

def current_grade(course, scores):
    """scores: {deliverable name: score out of 100}. Returns (points earned,
    weight graded so far, average on graded work or None)."""
    earned = done = 0.0
    for d in course["deliverables"]:
        s, w = scores.get(d.get("name")), d.get("weight")
        if s is not None and _num(w):
            earned += w * s / 100
            done += w
    return earned, done, (earned / done * 100 if done else None)


def needed_on_remaining(course, scores, target):
    """Average score needed on ungraded items to reach `target` (None if nothing left)."""
    earned, done, _ = current_grade(course, scores)
    total = sum(d["weight"] for d in course["deliverables"] if _num(d.get("weight")))
    remaining = total - done
    return (target - earned) / remaining * 100 if remaining > 0 else None


# ---------- .ics export ----------

def _esc(text):
    return (str(text).replace("\\", "\\\\").replace(";", "\\;")
            .replace(",", "\\,").replace("\n", "\\n"))


def to_ics(courses, include_classes=True):
    """Deadlines (timed if due_time is known, else all-day) and, optionally, weekly
    classes repeating from term start to term end. Times are 'floating': calendar
    apps show them in the student's own time zone."""
    stamp = datetime.utcnow().strftime("%Y%m%dT%H%M%SZ")
    out = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//SAM Student Agenda Maker//EN"]
    n = 0
    for c in courses:
        cc = code(c)
        for d in c["deliverables"]:
            day = _date(d.get("due_date"))
            if not day:
                continue
            n += 1
            w = d.get("weight")
            title = f"{cc} - {d.get('name') or 'Deliverable'}" + (f" ({w:g}%)" if _num(w) else "")
            t = _time(d.get("due_time"))
            out += ["BEGIN:VEVENT", f"UID:sam-{cc}-d{n}@sam.local", f"DTSTAMP:{stamp}"]
            if t:
                start = datetime.combine(day, t)
                out += [f"DTSTART:{start:%Y%m%dT%H%M%S}",
                        f"DTEND:{start + timedelta(minutes=30):%Y%m%dT%H%M%S}"]
            else:
                out += [f"DTSTART;VALUE=DATE:{day:%Y%m%d}",
                        f"DTEND;VALUE=DATE:{day + timedelta(days=1):%Y%m%d}"]
            out += [f"SUMMARY:{_esc(title)}",
                    f"DESCRIPTION:{_esc('Syllabus wording: ' + str(d.get('due_raw')))}", "END:VEVENT"]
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
