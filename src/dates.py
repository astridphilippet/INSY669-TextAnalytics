"""Date helpers for syllabus extraction, following the gold rules (gold/README.md):

  Rule 2  Read day-first or month-first as the syllabus does. If the year is missing,
          use the term year; if neither is stated, infer it from weekdays.
  Rule 3  "Week 7" is Monday to Sunday of that week (week 1 = the week of the term start).

Standard library only. Every function returns None instead of raising when it can't decide,
so an unclear date stays null rather than becoming a wrong date.

Examples:
    >>> parse_date("Oct 19", term_year=2026)
    '2026-10-19'
    >>> parse_date("5th Oct 2026")
    '2026-10-05'
    >>> parse_date("03/04/2026", date_format="dmy")
    '2026-04-03'
    >>> week_range(7, "2026-09-02")
    ('2026-10-12', '2026-10-18')
"""
import re
from datetime import date, timedelta

MONTHS = {m: i for i, m in enumerate(
    ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"], start=1)}
WEEKDAYS = {d: i for i, d in enumerate(["mon", "tue", "wed", "thu", "fri", "sat", "sun"])}

_MONTH = r"(jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec)[a-z]*\.?"
_DAY = r"(\d{1,2})(?:st|nd|rd|th)?"
_YEAR = r"(?:,?\s*(\d{4}|'\d{2}))?"

# "October 19, 2026" / "Oct. 19" / "Sept 3rd"
_MONTH_FIRST = re.compile(rf"\b{_MONTH}\s+{_DAY}\b{_YEAR}", re.I)
# "19 October 2026" / "5th Oct" / "22 December"
_DAY_FIRST = re.compile(rf"\b{_DAY}\s+(?:of\s+)?{_MONTH}{_YEAR}", re.I)
# "02-Sep-26" / "14-Oct-2026"
_DAY_MON_YY = re.compile(rf"\b(\d{{1,2}})-{_MONTH}-(\d{{2}}|\d{{4}})\b", re.I)
# "2026-10-19"
_ISO = re.compile(r"\b(\d{4})-(\d{1,2})-(\d{1,2})\b")
# "03/04/2026", "22/12", "3.4.26"
_NUMERIC = re.compile(r"\b(\d{1,2})[/.](\d{1,2})(?:[/.](\d{2}|\d{4}))?\b")
# "Week 7", "week 13", "Wk 3", "W3"
_WEEK = re.compile(r"\b(?:week|wk|w)\.?\s*(\d{1,2})\b", re.I)


def _to_iso(y, m, d):
    try:
        return date(y, m, d).isoformat()
    except (TypeError, ValueError):
        return None


def _year(text_year, term_year, month=None, term_start=None):
    """A 4-digit year as written, else the term year. For a term that crosses New Year
    (e.g. starts in September), months before the start month belong to the next year."""
    if text_year:
        y = text_year.lstrip("'")
        return int(y) + (2000 if len(y) == 2 else 0)
    if term_year is None:
        return None
    if month and term_start:
        try:
            start = date.fromisoformat(term_start)
            if start.month >= 8 and month < start.month - 2:
                return start.year + 1
            return start.year
        except ValueError:
            pass
    return term_year


def parse_date(text, date_format="mdy", term_year=None, term_start=None):
    """First date found in `text`, as 'YYYY-MM-DD', or None.

    date_format: how the syllabus writes numeric dates: "mdy" (03/04 = March 4) or
                 "dmy" (03/04 = 3 April). Only matters for all-numeric dates.
    term_year / term_start: used when the date has no year (rule 2).
    """
    if not text:
        return None
    t = str(text)

    m = _ISO.search(t)
    if m:
        return _to_iso(int(m.group(1)), int(m.group(2)), int(m.group(3)))

    m = _DAY_MON_YY.search(t)
    if m:
        mon = MONTHS[m.group(2)[:3].lower()]
        return _to_iso(_year(m.group(3), term_year), mon, int(m.group(1)))

    # Pick whichever written-month pattern appears first in the text.
    cands = []
    for rx, order in ((_MONTH_FIRST, "md"), (_DAY_FIRST, "dm")):
        m = rx.search(t)
        if m:
            cands.append((m.start(), m, order))
    if cands:
        _, m, order = min(cands, key=lambda c: c[0])
        if order == "md":
            mon, day, yr = MONTHS[m.group(1)[:3].lower()], int(m.group(2)), m.group(3)
        else:
            day, mon, yr = int(m.group(1)), MONTHS[m.group(2)[:3].lower()], m.group(3)
        return _to_iso(_year(yr, term_year, mon, term_start), mon, day)

    m = _NUMERIC.search(t)
    if m:
        a, b = int(m.group(1)), int(m.group(2))
        if date_format == "dmy":
            day, mon = a, b
        else:
            mon, day = a, b
        if mon > 12 and day <= 12:  # obviously the other way round, e.g. 22/12 in an mdy syllabus
            day, mon = mon, day
        return _to_iso(_year(m.group(3), term_year, mon, term_start), mon, day)
    return None


def week_numbers(text):
    """All week numbers mentioned, e.g. 'Week 3 or Week 4' -> [3, 4]."""
    return [int(n) for n in _WEEK.findall(str(text or ""))]


def week_range(week, term_start):
    """Rule 3: week N runs Monday to Sunday, week 1 = the week containing the term start.
    Returns ('YYYY-MM-DD', 'YYYY-MM-DD') or None.
    Note: this does not skip reading weeks. If the syllabus numbers weeks around a break,
    check the result against any dated week in the syllabus."""
    try:
        start = date.fromisoformat(term_start)
        week = int(week)
    except (TypeError, ValueError):
        return None
    if week < 1:
        return None
    monday = start - timedelta(days=start.weekday()) + timedelta(weeks=week - 1)
    return monday.isoformat(), (monday + timedelta(days=6)).isoformat()


def infer_year(month, day, weekday, candidates=range(2015, 2031)):
    """Rule 2 fallback: the year in which month/day falls on `weekday` ('Mon'..'Sun').
    Returns the year only if exactly one candidate matches, else None (ambiguous)."""
    wd = WEEKDAYS.get(str(weekday)[:3].lower())
    if wd is None:
        return None
    hits = [y for y in candidates if _to_iso(y, month, day) and date(y, month, day).weekday() == wd]
    return hits[0] if len(hits) == 1 else None


def infer_year_from_dated_weekdays(pairs, candidates=range(2015, 2031)):
    """Several (month, day, weekday) clues from one syllabus -> the one year that fits all
    of them, or None. More clues make the answer unambiguous."""
    years = set(candidates)
    for month, day, weekday in pairs:
        wd = WEEKDAYS.get(str(weekday)[:3].lower())
        years = {y for y in years if wd is not None and _to_iso(y, month, day)
                 and date(y, month, day).weekday() == wd}
    return years.pop() if len(years) == 1 else None


def resolve_deliverable_dates(text, term, date_format=None):
    """Convenience for one deliverable: syllabus wording -> (date_start, date_end).
    - an explicit date -> same day twice
    - only 'Week N'    -> that week's Monday-Sunday range (needs term start_date)
    - nothing usable   -> (None, None)
    `term` is the gold 'term' dict (name, year, start_date, date_format, ...)."""
    term = term or {}
    fmt = date_format or term.get("date_format") or "mdy"
    d = parse_date(text, fmt, term.get("year"), term.get("start_date"))
    if d:
        return d, d
    weeks = week_numbers(text)
    if len(weeks) == 1 and term.get("start_date"):
        rng = week_range(weeks[0], term["start_date"])
        if rng:
            return rng
    return None, None


if __name__ == "__main__":
    import doctest
    doctest.testmod(verbose=False)
    print("dates.py examples OK")
