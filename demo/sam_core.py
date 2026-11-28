"""SAM demo core: load course JSON, validate it, merge courses, find clash weeks,
compute grades, and export an .ics calendar. Plain Python + pandas only."""
import json
from datetime import date, datetime, timedelta
from pathlib import Path

import pandas as pd

DELIVERABLE_TYPES = {"assignment", "exam", "quiz", "presentation",
                     "participation", "project", "other"}


def load_course(path_or_text):
    """Load one course record from a file path or a JSON string."""
    p = Path(str(path_or_text))
    if len(str(path_or_text)) < 500 and p.exists():
        return json.loads(p.read_text(encoding="utf-8"))
    return json.loads(path_or_text)


def validate(course):
    """Return a list of human-readable warnings (empty list = looks fine)."""
    warnings = []
    items = course.get("deliverables", [])
    total = sum(float(d.get("weight") or 0) for d in items)
    if abs(total - 100) > 0.5:
        warnings.append(f"Weights sum to {total:g}%, not 100%.")
    for d in items:
        if d.get("type") not in DELIVERABLE_TYPES:
            warnings.append(f"'{d.get('name')}': unknown type '{d.get('type')}'.")
        if not d.get("due_date"):
            warnings.append(f"'{d.get('name')}': no exact date (syllabus says '{d.get('due_raw')}').")
        else:
            try:
                date.fromisoformat(d["due_date"])
            except ValueError:
                warnings.append(f"'{d.get('name')}': bad date '{d['due_date']}'.")
    return warnings


def merge(courses):
    """One row per deliverable across all courses."""
    rows = []
    for c in courses:
        for d in c.get("deliverables", []):
            rows.append({
                "course": c["course_code"],
                "deliverable": d["name"],
                "type": d.get("type"),
                "due_date": pd.to_datetime(d.get("due_date")) if d.get("due_date") else pd.NaT,
                "due_raw": d.get("due_raw"),
                "weight": float(d.get("weight") or 0),
            })
    df = pd.DataFrame(rows)
    return df.sort_values("due_date", na_position="last").reset_index(drop=True)


def clash_weeks(df, min_items=3, min_weight=40):
    """Weekly workload across courses. A week is flagged as a 'crunch week' when
    it has at least min_items deliverables OR at least min_weight total % at stake.
    Thresholds are arbitrary defaults; tune and justify them."""
    dated = df.dropna(subset=["due_date"]).copy()
    if dated.empty:
        return pd.DataFrame()
    dated["week_start"] = dated["due_date"] - pd.to_timedelta(dated["due_date"].dt.weekday, unit="D")
    weekly = (dated.groupby("week_start")
              .agg(n_items=("deliverable", "count"),
                   total_weight=("weight", "sum"),
                   n_courses=("course", "nunique"),
                   items=("deliverable", lambda s: "; ".join(
                       f"{c}: {d}" for c, d in zip(dated.loc[s.index, "course"], s))))
              .reset_index())
    weekly["crunch"] = (weekly["n_items"] >= min_items) | (weekly["total_weight"] >= min_weight)
    return weekly


def current_grade(course, scores):
    """scores: {deliverable name: score out of 100}. Returns (points earned so far,
    weight completed, current average on completed work)."""
    earned, done = 0.0, 0.0
    for d in course.get("deliverables", []):
        s = scores.get(d["name"])
        if s is not None:
            w = float(d.get("weight") or 0)
            earned += w * s / 100
            done += w
    avg = earned / done * 100 if done else None
    return earned, done, avg


def needed_on_remaining(course, scores, target):
    """Average score needed on the not-yet-graded items to reach `target` %."""
    earned, done, _ = current_grade(course, scores)
    remaining = 100 - done
    if remaining <= 0:
        return None
    return (target - earned) / remaining * 100


def _ics_escape(text):
    return (str(text).replace("\\", "\\\\").replace(";", "\\;")
            .replace(",", "\\,").replace("\n", "\\n"))


def to_ics(df):
    """All-day events for every dated deliverable (iCalendar, RFC 5545)."""
    stamp = datetime.utcnow().strftime("%Y%m%dT%H%M%SZ")
    lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//SAM Student Agenda Maker//EN"]
    for i, r in df.dropna(subset=["due_date"]).iterrows():
        day = r["due_date"].date()
        lines += [
            "BEGIN:VEVENT",
            f"UID:sam-{r['course']}-{i}@sam.local",
            f"DTSTAMP:{stamp}",
            f"DTSTART;VALUE=DATE:{day.strftime('%Y%m%d')}",
            f"DTEND;VALUE=DATE:{(day + timedelta(days=1)).strftime('%Y%m%d')}",
            f"SUMMARY:{_ics_escape(r['course'] + ' - ' + r['deliverable'] + ' (' + format(r['weight'], 'g') + '%)')}",
            f"DESCRIPTION:{_ics_escape('Syllabus wording: ' + str(r['due_raw']))}",
            "END:VEVENT",
        ]
    lines.append("END:VCALENDAR")
    return "\r\n".join(lines) + "\r\n"
