"""
SAM - Part D: extraction pipeline (Alek)
========================================

Follows docs/pipeline_contract.md:
  * one function:   extract(pdf_path, approach="A3") -> dict in the gold format (never raises)
  * outputs:        outputs/predictions/<approach>/<syllabus_id>.json
  * check:          python src/validate_output.py outputs/predictions/<approach>
  * score:          evaluate.ipynb -> main(["extract", "--pred", "A1=outputs/predictions/A1", ...])

Approaches (each A3 step adds ONE component to the previous one: the ablation)
  A1           rules: regex for dates, %, emails + grading-section headers. No AI.
  A2           generic LLM: one plain prompt, like a student pasting the syllabus into a chatbot
  A3_schema    same LLM + the gold JSON format and its rules
  A3_sections  + only the relevant blocks (Alex's classifier if saved, else a keyword stand-in)
  A3_fewshot   + worked examples from gold/dev (training syllabi only)
  A3_full      + automatic checks (src/validate_output.py) with one repair retry.  "A3" = A3_full

Shared by every approach, so the comparison stays fair:
  * PDF -> blocks with Astrid's parser (parse_syllabi.page_blocks), tables kept as "a | b | c" rows.
    The PDF is read directly (not blocks.csv) because blocks.csv masks emails, which the gold records need.
  * Dates resolved with the team's src/dates.py (rules 2 and 3), not by the LLM's arithmetic.
  * course.university from file_map.csv.

Also: LLM pre-labels for training syllabi (labels/prelabels/<ID>.csv), from data/processed/blocks.csv.

Usage (from the repo root):
  python src/extract.py --approaches A1                          # every PDF in data/raw, no API
  python src/extract.py --approaches A2 A3_schema --ids K38 A21 --dry-run
  python src/extract.py --approaches all --split test            # the real experiment (run once, at the end)
  python src/extract.py --prelabel --ids A1 A2 A3                # LLM label suggestions for training syllabi
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import re
import sys
from datetime import date, datetime
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

from src.dates import parse_date, resolve_deliverable_dates, week_numbers  # noqa: E402  (team helpers)
from src.validate_output import check as check_record                     # noqa: E402  (team checker)

# ---------------------------------------------------------------------------
# SETTINGS: choose once with the team, then keep fixed for the whole experiment
# ---------------------------------------------------------------------------
LLM_PROVIDER = os.environ.get("LLM_PROVIDER", "anthropic")   # "anthropic" or "openai"
LLM_MODEL = os.environ.get("LLM_MODEL", "claude-haiku-5-5")  # SAME model for A2 and every A3 step
TEMPERATURE = 0.0
MAX_TOKENS = 8000
N_FEWSHOT = 1                                                # experiment: 0 / 1 / 2 examples
FEWSHOT_EXCLUDE = {"K38"}       # gold/dev/K38.json has the wrong year (2026; syllabus says 2025): remove once fixed

RAW_DIR = REPO / "data" / "raw"
BLOCKS_CSV = REPO / "data" / "processed" / "blocks.csv"     # Astrid (download from Drive > Data)
# Astrid's newest split is data/processed/split.csv (19 test, matches gold/final); the root copy is older.
SPLIT_CSV = next((p for p in (REPO / "data" / "processed" / "split.csv", REPO / "split.csv") if p.exists()),
                 REPO / "data" / "processed" / "split.csv")
FILE_MAP_CSV = REPO / "file_map.csv"
GOLD_DEV = REPO / "gold" / "dev"                            # the ONLY gold records allowed in prompts
PRED_DIR = REPO / "outputs" / "predictions"
RUNS_DIR = REPO / "outputs" / "runs"                        # raw answers, warnings, model: for the report
CACHE_DIR = REPO / "outputs" / "cache"                      # every LLM call; re-running is free
PRELABEL_DIR = REPO / "labels" / "prelabels"
CLASSIFIER_PATH = REPO / "models" / "block_classifier.joblib"   # Alex's model, when ready
TERM_STARTS_CSV = REPO / "src" / "term_starts.csv"          # optional ID,start_date: lets A1 resolve "Week 7"

DELIVERABLE_TYPES = ["assignment", "exam", "presentation", "participation", "project", "other"]
FLAGS = [None, "optional", "tentative", "recurring"]
ROLES = ["instructor", "TA", "coordinator"]
MEETING_TYPES = ["lecture", "lab", "tutorial", "seminar"]
DAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
BLOCK_LABELS = ["assignment", "exam", "presentation", "participation", "contact information",
                "course schedule", "reading", "policy", "other"]          # docs/annotation_guide.md
RELEVANT_BLOCKS = {"assignment", "exam", "presentation", "participation", "contact information",
                   "course schedule"}

TEMPLATE = json.loads((REPO / "gold" / "_template.json").read_text(encoding="utf-8")) \
    if (REPO / "gold" / "_template.json").exists() else None


def syllabus_id(pdf: Path) -> str:
    """'K29-Queens-LAW171.pdf' -> 'K29'; 'P22 - Maastricht University - EUS1010.pdf' -> 'P22'."""
    return re.split(r"\s*-\s*", Path(pdf).stem, maxsplit=1)[0].strip()


def read_csv(path: Path) -> list[dict]:
    if not path.exists():
        return []
    with path.open(encoding="utf-8-sig", newline="") as f:
        return [{(k or "").strip(): (v or "").strip() for k, v in r.items()} for r in csv.DictReader(f)]


UNIVERSITY = {r["syllabus_id"]: r["university"] for r in read_csv(FILE_MAP_CSV)}
TERM_STARTS = {r["ID"]: r["start_date"] for r in read_csv(TERM_STARTS_CSV) if r.get("start_date")}


def ids_in_split(split: str) -> list[str]:
    return sorted(r["syllabus_id"] for r in read_csv(SPLIT_CSV) if r.get("split", "").lower() == split.lower())


def warn_if_splits_differ() -> None:
    a, b = REPO / "data" / "processed" / "split.csv", REPO / "split.csv"
    if a.exists() and b.exists() and read_csv(a) != read_csv(b):
        print(f"WARNING: {a.relative_to(REPO)} and {b.relative_to(REPO)} disagree on the test set; "
              f"using {SPLIT_CSV.relative_to(REPO)}. Ask Astrid which is final.")


def load_api_key() -> str | None:
    env = REPO / ".env"
    if env.exists():
        for line in env.read_text().splitlines():
            if line.strip().startswith("LLM_API_KEY="):
                return line.split("=", 1)[1].strip().strip('"').strip("'")
    return os.environ.get("LLM_API_KEY")


# ---------------------------------------------------------------------------
# PDF -> blocks (Astrid's parser, without the email masking)
# ---------------------------------------------------------------------------
def pdf_blocks(pdf: Path) -> list[dict]:
    sid = syllabus_id(pdf)
    cached = CACHE_DIR / "blocks" / f"{sid}.json"
    if cached.exists():
        return json.loads(cached.read_text(encoding="utf-8"))
    import pdfplumber
    from parse_syllabi import page_blocks
    blocks, seen = [], set()
    with pdfplumber.open(pdf) as doc:
        for pno, page in enumerate(doc.pages, 1):
            for text, in_table in page_blocks(page):
                if text not in seen:          # repeated headers/footers once
                    seen.add(text)
                    blocks.append({"text": text, "page": pno, "in_table": in_table})
    cached.parent.mkdir(parents=True, exist_ok=True)
    cached.write_text(json.dumps(blocks, ensure_ascii=False), encoding="utf-8")
    return blocks


def blocks_text(blocks: list[dict]) -> str:
    return "\n".join(b["text"] for b in blocks)


# ---------------------------------------------------------------------------
# Patterns used by the rules and the keyword stand-in
# ---------------------------------------------------------------------------
MONTHS = r"jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|june?|july?|aug(?:ust)?|sep(?:t(?:ember)?)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?"
DATE_RE = re.compile(rf"\b(?:(?:{MONTHS})\.?\s+\d{{1,2}}|\d{{1,2}}(?:st|nd|rd|th)?\s+(?:{MONTHS})|\d{{4}}-\d{{2}}-\d{{2}}"
                     rf"|\d{{1,2}}/\d{{1,2}}/\d{{2,4}}|week\s+\d{{1,2}})\b", re.IGNORECASE)
TIME_RE = re.compile(r"\b(\d{1,2})(?::(\d{2}))?\s*(am|pm|a\.m\.|p\.m\.)", re.IGNORECASE)
WEIGHT_LINE_RE = re.compile(
    r"^\W*(?P<name>[A-Za-z][^%\n|]{1,80}?)[\s:\-\u2013\u2014.(|]*(?P<w>\d{1,3}(?:\.\d+)?)\s*%", re.IGNORECASE)
EMAIL_RE = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
COURSE_RE = re.compile(r"\b([A-Z]{2,5})\s?-?(\d{3}[A-Z]?)\b")
YEAR_RE = re.compile(r"\b(20[12]\d)\b")
TERM_NAME_RE = re.compile(r"\b((?:Fall|Autumn|Winter|Spring|Summer)(?:\s*/\s*Winter)?\s*(?:term|semester)?\s*20[12]\d)\b", re.I)
GRADING_HEADER_RE = re.compile(
    r"^\W*(?:[IVX]+\.|\d+\.)?\s*(grading|evaluation|assessment|grade (?:distribution|breakdown)|"
    r"course (?:evaluation|assessment)|marking|method of evaluation)", re.IGNORECASE)
SECTION_HEADER_RE = re.compile(r"^\s*(?:[IVX]+\s?\.|\d{1,2}\.)\s+[A-Z]")
DELIVERABLE_WORDS = re.compile(
    r"\b(exam|midterm|mid-term|final|quiz|test|assignment|project|paper|report|essay|presentation|"
    r"participation|attendance|due|deadline|submit|lab|homework|case)\b", re.IGNORECASE)


def detect_date_format(text: str) -> str:
    """'dmy' if numeric dates look day-first (23/10/2026), else 'mdy'."""
    pairs = re.findall(r"\b(\d{1,2})[/.](\d{1,2})[/.]\d{2,4}\b", text)
    if any(int(a) > 12 for a, b in pairs) and not any(int(b) > 12 for a, b in pairs):
        return "dmy"
    return "mdy"


def guess_type(name: str) -> str:
    n = (name or "").lower()
    for words, t in [(("exam", "midterm", "mid-term", "final", "test", "quiz"), "exam"),
                     (("presentation", "pitch"), "presentation"), (("participation", "attendance"), "participation"),
                     (("project",), "project"),
                     (("assignment", "homework", "paper", "report", "essay", "lab", "case"), "assignment")]:
        if any(w in n for w in words):
            return t
    return "other"


def to_number(w):
    if w is None or w == "" or isinstance(w, bool):
        return None
    try:
        x = float(str(w).replace("%", "").strip())
    except ValueError:
        return None
    return int(x) if x.is_integer() else round(x, 1)


def norm_time(raw) -> str | None:
    if not raw:
        return None
    raw = str(raw).strip()
    # "14:35", or the start of a 24-hour range such as "14:35-15:55" / "14:35 to 15:55"
    m = re.match(r"(\d{1,2}):(\d{2})\s*(?:$|[-–—�]|to\b)", raw, re.IGNORECASE)
    if m:
        h, mi = int(m.group(1)), int(m.group(2))
        return f"{h:02d}:{mi:02d}" if h < 24 and mi < 60 else None
    t = TIME_RE.search(raw)
    if not t:
        return None
    h, mi = int(t.group(1)), int(t.group(2) or 0)
    if t.group(3).lower().startswith("p") and h != 12:
        h += 12
    if t.group(3).lower().startswith("a") and h == 12:
        h = 0
    return f"{h:02d}:{mi:02d}" if h < 24 and mi < 60 else None


# "Mar. 24 - 31", "Mar 24 to Apr 2", "Oct. 3rd - 7th" (the dash sometimes comes out of the PDF as U+FFFD)
DATE_RANGE_RE = re.compile(
    rf"\b({MONTHS})\.?\s+(\d{{1,2}})(?:st|nd|rd|th)?\s*(?:[-–—�]|to|until)\s*"
    rf"(?:({MONTHS})\.?\s+)?(\d{{1,2}})(?:st|nd|rd|th)?\b(?!\s*[:.]\d)", re.IGNORECASE)


def date_range(wording: str, term: dict) -> tuple[str, str] | None:
    """A written day range -> (first day, last day), or None. src/dates.py only reads the first
    date of such wording, so ranges are handled here (gold rule 3: a stated window is a range)."""
    m = DATE_RANGE_RE.search(wording or "")
    if not m:
        return None
    mon1, d1, mon2, d2 = m.group(1), m.group(2), m.group(3) or m.group(1), m.group(4)
    args = (term.get("date_format") or "mdy", term.get("year"), term.get("start_date"))
    start, end = parse_date(f"{mon1} {d1}", *args), parse_date(f"{mon2} {d2}", *args)
    if not start or not end or not start < end:
        return None
    if (date.fromisoformat(end) - date.fromisoformat(start)).days > 31:   # not a plausible window
        return None
    return start, end


def iso(x) -> str | None:
    return x if isinstance(x, str) and re.fullmatch(r"\d{4}-\d{2}-\d{2}", x) and parse_date(x) == x else None


# ---------------------------------------------------------------------------
# Clean-up into the gold format (identical for every approach)
# ---------------------------------------------------------------------------
def empty_record(sid: str) -> dict:
    return {"syllabus_id": sid,
            "course": {"code": None, "title": None, "credits": None, "university": UNIVERSITY.get(sid)},
            "term": {"name": None, "year": None, "year_inferred": False, "start_date": None, "end_date": None,
                     "date_format": "mdy"},
            "meetings": [], "people": [], "deliverables": [], "notes": None}


def _role(r) -> str:
    r = str(r or "").strip().lower()
    if r in ("ta", "teaching assistant", "t.a.", "grader"):
        return "TA"
    if "coordinat" in r:
        return "coordinator"
    return "instructor"


def finish(rec: dict, sid: str, fallback_term: dict | None = None) -> dict:
    """Coerce any approach's output into exactly the gold format. Never guesses a value.
    Each deliverable may carry a temporary 'date_text' (the syllabus wording of its date):
    src/dates.py resolves it; vague wording ("Week 7", "TBD") is kept in 'note'."""
    out = empty_record(sid)
    rec = rec if isinstance(rec, dict) else {}
    for key in ("course", "term"):
        if isinstance(rec.get(key), dict):
            out[key].update({k: v for k, v in rec[key].items() if k in out[key] and v not in (None, "")})
    for k, v in (fallback_term or {}).items():
        if out["term"].get(k) in (None, False, "") and v not in (None, ""):
            out["term"][k] = v
    c, t = out["course"], out["term"]
    c["university"] = UNIVERSITY.get(sid) or c["university"]
    c["credits"] = to_number(c["credits"])
    t["start_date"], t["end_date"] = iso(t["start_date"]), iso(t["end_date"])
    t["year"] = int(t["year"]) if str(t["year"]).isdigit() else (int(t["start_date"][:4]) if t["start_date"] else None)
    t["year_inferred"] = bool(t["year_inferred"]) if isinstance(t["year_inferred"], bool) else False
    t["date_format"] = t["date_format"] if t["date_format"] in ("mdy", "dmy") else "mdy"

    for m in rec.get("meetings") or []:
        if not isinstance(m, dict):
            continue
        days = [d[:3].title() for d in (m.get("days") or []) if isinstance(d, str) and d[:3].title() in DAYS]
        mt = str(m.get("type") or "").lower()
        out["meetings"].append({"type": mt if mt in MEETING_TYPES else None, "days": days,
                                "start_time": norm_time(m.get("start_time")), "end_time": norm_time(m.get("end_time")),
                                "location": m.get("location")})
    for p in rec.get("people") or []:
        if not isinstance(p, dict) or not any(p.get(k) for k in ("name", "email", "office", "office_hours")):
            continue
        email = p.get("email") if isinstance(p.get("email"), str) and EMAIL_RE.fullmatch(p["email"].strip()) else None
        out["people"].append({"role": _role(p.get("role")), "name": p.get("name"), "email": email,
                              "office": p.get("office"), "office_hours": p.get("office_hours")})
    out["notes"] = rec.get("notes") if isinstance(rec.get("notes"), str) else None

    for d in rec.get("deliverables") or []:
        if not isinstance(d, dict) or not d.get("name"):
            continue
        wording = d.get("date_text")
        note = d.get("note") if isinstance(d.get("note"), str) and d.get("note").strip() else None
        start, end = None, None
        if isinstance(wording, str) and wording.strip():
            rng = date_range(wording, t)
            if rng:                                                     # "Mar. 24 - 31": a window
                start, end = rng
                note = note or wording.strip()
            else:
                start, end = resolve_deliverable_dates(wording, t)      # code beats LLM arithmetic
                explicit = parse_date(wording, t["date_format"], t["year"], t["start_date"])
                if explicit is None and not note:                       # "Week 7", "TBD": keep the wording
                    note = wording.strip()
        if start is None:                                             # fall back on the LLM's own ISO dates
            start, end = iso(d.get("date_start")), iso(d.get("date_end"))
            start, end = start or end, end or start
        if start and end and end < start:
            start, end = end, start
        out["deliverables"].append({
            "name": str(d["name"]).strip(),
            "type": d.get("type") if d.get("type") in DELIVERABLE_TYPES else guess_type(d.get("name")),
            "date_start": start, "date_end": end,
            "time": norm_time(d.get("time")) or (norm_time(wording) if isinstance(wording, str) else None),
            "weight": to_number(d.get("weight")),
            "flag": d.get("flag") if d.get("flag") in FLAGS else None,
            "note": note,
        })
    return out


# ---------------------------------------------------------------------------
# A1: rules
# ---------------------------------------------------------------------------
def rules_term(text: str, sid: str) -> dict:
    head = text[:3000]
    year = YEAR_RE.search(head)
    name = TERM_NAME_RE.search(head)
    return {"name": name.group(1) if name else None, "year": int(year.group(1)) if year else None,
            "start_date": TERM_STARTS.get(sid), "date_format": detect_date_format(text)}


def header_fields(text: str) -> dict:
    code = COURSE_RE.search(text[:500])
    emails = list(dict.fromkeys(EMAIL_RE.findall(text[:2000])))
    return {"course": {"code": "".join(code.groups()) if code else None},
            "people": [{"role": "instructor", "name": None, "email": e, "office": None, "office_hours": None}
                       for e in emails[:1]]}


def find_date_line(name: str, lines: list[str]) -> str | None:
    key = [k for k in re.sub(r"[^a-z0-9 ]", " ", name.lower()).split() if len(k) > 2 or k.isdigit()][:2]
    for line in lines if key else []:
        if all(k in line.lower() for k in key) and DATE_RE.search(line):
            return line.strip()
    return None


def weight_lines(lines: list[str], context: list[str]) -> list[dict]:
    out = []
    for line in lines:
        m = WEIGHT_LINE_RE.search(line)
        if not m:
            continue
        name = m.group("name").strip(" :-\u2013\u2014.(|")
        if re.match(r"total\b", name, re.IGNORECASE):
            continue
        wording = line.strip() if DATE_RE.search(line) else find_date_line(name, context)
        out.append({"name": name, "type": guess_type(name), "date_text": wording, "weight": m.group("w")})
    return out


def grading_section(lines: list[str]) -> list[str]:
    for i, line in enumerate(lines):
        if GRADING_HEADER_RE.match(line):
            section = []
            for nxt in lines[i + 1:i + 40]:
                if SECTION_HEADER_RE.match(nxt) and section:
                    break
                section.append(nxt)
                if re.match(r"\s*total\b", nxt, re.IGNORECASE):
                    break
            return section
    return [l for l in lines if "%" in l]


def approach_rules(blocks: list[dict], sid: str) -> tuple[dict, dict]:
    text = blocks_text(blocks)
    lines = text.splitlines()
    rec = header_fields(text)
    rec["deliverables"] = weight_lines(grading_section(lines), lines)
    return finish(rec, sid, rules_term(text, sid)), {}


# ---------------------------------------------------------------------------
# LLM call (cached; the cache is also the record of every prompt the pipeline sent)
# ---------------------------------------------------------------------------
DRY_RUN = False


def call_llm(prompt: str, system: str = "") -> str:
    key = hashlib.sha256(json.dumps([LLM_PROVIDER, LLM_MODEL, TEMPERATURE, system, prompt]).encode()).hexdigest()[:16]
    path = CACHE_DIR / "llm" / f"{key}.json"
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8"))["response"]
    if DRY_RUN:
        p = CACHE_DIR / "dry_run_prompts" / f"{key}.txt"
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(f"SYSTEM:\n{system}\n\nPROMPT:\n{prompt}", encoding="utf-8")
        return ""
    api_key = load_api_key()
    if not api_key:
        raise RuntimeError("No LLM_API_KEY in .env")
    if LLM_PROVIDER == "anthropic":
        import anthropic
        kwargs = {"model": LLM_MODEL, "max_tokens": MAX_TOKENS, "messages": [{"role": "user", "content": prompt}]}
        if system:
            kwargs["system"] = system
        if TEMPERATURE is not None:
            kwargs["temperature"] = TEMPERATURE
        client = anthropic.Anthropic(api_key=api_key)
        try:
            msg = client.messages.create(**kwargs)
        except TypeError as exc:
            # newer SDK/model versions don't accept 'temperature': drop it and rely on the cache for repeatability
            if "temperature" not in str(exc):
                raise
            kwargs.pop("temperature")
            msg = client.messages.create(**kwargs)
        response = "".join(getattr(b, "text", "") for b in msg.content)
    elif LLM_PROVIDER == "openai":
        from openai import OpenAI
        msgs = ([{"role": "system", "content": system}] if system else []) + [{"role": "user", "content": prompt}]
        response = OpenAI(api_key=api_key).chat.completions.create(
            model=LLM_MODEL, temperature=TEMPERATURE, messages=msgs).choices[0].message.content
    else:
        raise ValueError(f"Unknown LLM_PROVIDER {LLM_PROVIDER}")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"model": LLM_MODEL, "system": system, "prompt": prompt, "response": response,
                                "at": datetime.now().isoformat()}, indent=2), encoding="utf-8")
    return response


def parse_json(answer: str):
    cleaned = re.sub(r"^```(?:json)?|```$", "", (answer or "").strip(), flags=re.MULTILINE).strip()
    for opener, closer in (("{", "}"), ("[", "]")):
        s, e = cleaned.find(opener), cleaned.rfind(closer)
        if s != -1 and e > s:
            try:
                return json.loads(cleaned[s:e + 1])
            except json.JSONDecodeError:
                continue
    return None


# ---------------------------------------------------------------------------
# A2: generic LLM (kept deliberately plain)
# ---------------------------------------------------------------------------
GENERIC_PROMPT = "List all deadlines and their weights from this syllabus.\n\n{text}"


def approach_generic(blocks: list[dict], sid: str) -> tuple[dict, dict]:
    text = blocks_text(blocks)
    answer = call_llm(GENERIC_PROMPT.format(text=text))
    rec = header_fields(text)
    lines = answer.splitlines()
    # the free-text answer is read with the SAME line parser as A1: no extra intelligence is added
    rec["deliverables"] = weight_lines(lines, lines)
    return finish(rec, sid, rules_term(text, sid)), {"raw_answer": answer}


# ---------------------------------------------------------------------------
# A3: structured LLM pipeline
# ---------------------------------------------------------------------------
SYSTEM_STRUCTURED = ("You extract structured information from university course syllabi. "
                     "Only report what the syllabus states. Never guess.")

SCHEMA_PROMPT = """Extract this course's information from the syllabus below.

Return ONLY valid JSON in exactly this format, with no other text:
{template}

Rules (from our annotation guide):
- Not stated in the syllabus -> leave the default (null, [] or false). Never guess. Never delete a field.
- Dates YYYY-MM-DD, times 24-hour HH:MM, days Mon..Sun.
- term: "name" and "year" as written; "start_date" = first day of classes if stated or clearly shown by the schedule;
  "date_format" = "dmy" if the syllabus writes numeric dates day-first (23/10), else "mdy";
  "year_inferred" = true only if no year is written anywhere and you worked it out from weekdays.
- people: course staff only (instructor, TA, coordinator). Not accessibility services or help desks.
- deliverables: one record per graded item that counts toward the FINAL course grade, however many times it is mentioned.
  Weights come from the grading section, dates from the schedule or due-date list.
  * "name": copy the item's name EXACTLY as the grading list or table writes it, including any number or
    subtitle there (e.g. "Assignment 1", "Blog Post #1 (How-to)"). Do not add words of your own (options,
    topics, descriptions); put those in "note".
  Ignore marking rubrics inside one assignment (e.g. "content 80%, presentation 10%, report 10%").
  * "type": one of {types} (quizzes are "exam").
  * "date_text": copy the syllabus wording of its date EXACTLY as written (e.g. "Oct. 14", "Week 7, in class",
    "TBD (exam period)"), or null. If the syllabus gives both a window for the item (e.g. "Mar. 24 - 31") and
    a stated due date (e.g. the schedule says "Assignment 2 due" on Mar. 24), copy the due date wording.
    Also fill date_start/date_end if you can: same day twice for one date, first and last day for a range,
    both null if there is no usable date.
  * "weight": percent as a number (20, not "20%"); fractions converted (2/3 -> 66.7); null if not stated, rule-based or shared.
  * Groups: "3 Case Quizzes 6%" -> one record per quiz, weight null, the total in "note".
    "Best N of M" with no separate dates -> one record with the total weight.
  * Participation: one record, no dates, weight as stated.
  * Multi-stage work (proposal, draft, final): one record per dated milestone, weight only where stated.
  * "flag": null, "optional", "tentative" or "recurring". Anything else about the item goes in "note".
- Anything about the course that fits nowhere else goes in "notes".
{examples}
SYLLABUS:
{text}"""


def prompt_template() -> str:
    t = json.loads(json.dumps(TEMPLATE)) if TEMPLATE else empty_record("")
    t["deliverables"] = [dict(t["deliverables"][0] if t.get("deliverables") else {}, date_text=None)]
    return json.dumps(t, indent=1)


def select_blocks(blocks: list[dict]) -> list[dict]:
    """Section detection. Alex's classifier if saved (sklearn Pipeline on block text, trained on
    masked text, so we mask emails the same way before predicting); otherwise a keyword stand-in."""
    if CLASSIFIER_PATH.exists():
        import joblib
        model = joblib.load(CLASSIFIER_PATH)
        texts = [EMAIL_RE.sub("[EMAIL]", b["text"]) for b in blocks]
        preds = model.predict(texts)
        return [b for b, p in zip(blocks, preds) if p in RELEVANT_BLOCKS]
    keep = set(range(min(15, len(blocks))))       # header: course code, staff, term
    for i, b in enumerate(blocks):
        t = b["text"]
        if "%" in t or DATE_RE.search(t) or EMAIL_RE.search(t) or DELIVERABLE_WORDS.search(t) or b.get("in_table"):
            keep.update({i - 1, i, i + 1})
    return [blocks[i] for i in sorted(keep) if 0 <= i < len(blocks)]


def fewshot_block(exclude: str) -> str:
    """Worked examples from gold/dev ONLY (training syllabi). Uses the cached blocks of that syllabus,
    keeping just the blocks most likely to matter so the prompt stays short."""
    if N_FEWSHOT <= 0 or not GOLD_DEV.exists():
        return ""
    parts = []
    for gold_path in sorted(GOLD_DEV.glob("*.json")):
        sid = gold_path.stem
        if sid == exclude or sid.startswith("_") or sid in FEWSHOT_EXCLUDE:
            continue
        pdf = next((p for p in RAW_DIR.rglob("*.pdf") if syllabus_id(p) == sid), None)
        if pdf is None:
            continue
        excerpt = blocks_text(select_blocks(pdf_blocks(pdf)))[:6000]
        gold = json.loads(gold_path.read_text(encoding="utf-8"))
        parts.append(f"Syllabus:\n{excerpt}\n\nCorrect output:\n{json.dumps(gold, ensure_ascii=False)}\n")
        if len(parts) >= N_FEWSHOT:
            break
    return ("\nWORKED EXAMPLE(S) from other syllabi:\n" + "\n---\n".join(parts) + "\n") if parts else ""


def problems_to_fix(rec: dict) -> list[str]:
    """The team checker's errors plus the warnings worth a second look."""
    errors, warnings = check_record(rec, rec.get("syllabus_id"))
    # not "no date and no note": undated items are legitimate, and pushing on them invites invented dates
    keep = [w for w in warnings if "weights sum" in w or "outside the term" in w]
    return errors + keep


def approach_structured(blocks: list[dict], sid: str, sections: bool, fewshot: bool, repair: bool) -> tuple[dict, dict]:
    body = blocks_text(select_blocks(blocks) if sections else blocks)
    prompt = SCHEMA_PROMPT.format(template=prompt_template(), types=", ".join(DELIVERABLE_TYPES),
                                  examples=fewshot_block(sid) if fewshot else "", text=body)
    answer = call_llm(prompt, SYSTEM_STRUCTURED)
    raw = parse_json(answer)
    rec = finish(raw, sid)
    meta = {"raw_answer": answer, "json_ok": isinstance(raw, dict)}
    if repair:
        problems = problems_to_fix(rec)
        meta["problems_before_repair"] = problems
        if problems:
            fix = (prompt + "\n\nYour previous answer was:\n" + answer +
                   "\n\nAutomatic checks found these problems:\n- " + "\n- ".join(problems) +
                   "\nRe-read the syllabus and return the corrected JSON only (same format, keep date_text). "
                   "If the syllabus itself explains a problem (e.g. weights shared or rule-based), keep what it says. "
                   "Do not invent values to pass the checks.")
            answer2 = call_llm(fix, SYSTEM_STRUCTURED)
            raw2 = parse_json(answer2)
            if isinstance(raw2, dict):
                rec = finish(raw2, sid)
            meta.update({"repaired": True, "repair_answer": answer2, "problems_after_repair": problems_to_fix(rec)})
    return rec, meta


APPROACHES = {
    "A1":          lambda b, sid: approach_rules(b, sid),
    "A2":          lambda b, sid: approach_generic(b, sid),
    "A3_schema":   lambda b, sid: approach_structured(b, sid, sections=False, fewshot=False, repair=False),
    "A3_sections": lambda b, sid: approach_structured(b, sid, sections=True,  fewshot=False, repair=False),
    "A3_fewshot":  lambda b, sid: approach_structured(b, sid, sections=True,  fewshot=True,  repair=False),
    "A3_full":     lambda b, sid: approach_structured(b, sid, sections=True,  fewshot=True,  repair=True),
}
APPROACHES["A3"] = APPROACHES["A3_full"]


def extract(pdf_path: str, approach: str = "A3") -> dict:
    """Contract function (docs/pipeline_contract.md): one PDF -> one gold-format record. Never raises."""
    rec, _ = extract_with_meta(pdf_path, approach)
    return rec


def extract_with_meta(pdf_path, approach: str = "A3") -> tuple[dict, dict]:
    sid = syllabus_id(Path(pdf_path))
    try:
        return APPROACHES[approach](pdf_blocks(Path(pdf_path)), sid)
    except Exception as exc:  # contract: always return a record
        return empty_record(sid), {"error": f"{type(exc).__name__}: {exc}"}


# ---------------------------------------------------------------------------
# LLM pre-labels for TRAINING syllabi (blocks.csv block_ids, so the label files line up)
# ---------------------------------------------------------------------------
PRELABEL_PROMPT = """Below are numbered text blocks from one university course syllabus.
Give each block exactly one class:

- assignment: graded take-home work (homework, case write-ups, projects, reports)
- exam: timed assessments (midterm, final, in-class quiz, test). Quizzes are always exam.
- presentation: graded oral presentations, pitches, demos
- participation: class participation, attendance counted toward the grade, peer evaluation
- contact information: course staff only (instructor, TA, coordinator): names, emails, office hours, offices.
  Emails for accessibility services, help desks etc. are "other".
- course schedule: session-by-session calendar (topics, dates, themes). A schedule row that also mentions one dated quiz stays course schedule.
- reading: textbooks, articles, required or optional readings
- policy: late penalties, academic integrity, accommodations, absence rules, grading scale
- other: course description, objectives, headings, boilerplate, anything else. A grading-table header row is other.

If a block fits several, use this priority: assignment/exam/presentation/participation > contact information > course schedule > reading > policy > other.
A fragment of a row the parser split keeps the class of the full row.

Return ONLY a JSON list like [{{"block_id": "...", "label": "..."}}] with one entry per block, in order.

BLOCKS:
{blocks}"""


def prelabel_syllabus(sid: str, rows: list[dict], chunk: int = 80) -> Path | None:
    labels = {}
    for i in range(0, len(rows), chunk):
        part = rows[i:i + chunk]
        listing = "\n".join(f"[{r['block_id']}] {r['text'][:400]}" for r in part)
        answer = parse_json(call_llm(PRELABEL_PROMPT.format(blocks=listing)))
        for item in answer if isinstance(answer, list) else []:
            if isinstance(item, dict) and str(item.get("label", "")).lower() in BLOCK_LABELS:
                labels[str(item.get("block_id"))] = str(item["label"]).lower()
    if DRY_RUN:
        return None
    out = PRELABEL_DIR / f"{sid}.csv"
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["block_id", "text", "llm_label", "label", "notes"])   # docs/annotation_guide.md
        for r in rows:
            w.writerow([r["block_id"], r["text"], labels.get(r["block_id"], ""), "", ""])  # 'label' is for the human
    return out


# ---------------------------------------------------------------------------
def main():
    global DRY_RUN
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--approaches", nargs="+", default=["A1"], help=f"{[a for a in APPROACHES if a != 'A3']} or all")
    ap.add_argument("--ids", nargs="+", help="syllabus IDs, e.g. K38 A21")
    ap.add_argument("--split", help="every ID with this split in split.csv (test / train)")
    ap.add_argument("--prelabel", action="store_true", help="write LLM pre-labels (needs data/processed/blocks.csv)")
    ap.add_argument("--dry-run", action="store_true", help="save prompts to outputs/cache/dry_run_prompts; no API calls")
    ap.add_argument("--n-fewshot", type=int, help="experiment: number of worked examples; outputs go to <approach>_n<N>/")
    args = ap.parse_args()
    DRY_RUN = args.dry_run
    global N_FEWSHOT
    suffix = ""
    if args.n_fewshot is not None:
        N_FEWSHOT, suffix = args.n_fewshot, f"_n{args.n_fewshot}"

    warn_if_splits_differ()
    ids = sorted(set(args.ids or []) | set(ids_in_split(args.split) if args.split else []))

    if args.prelabel:
        rows = read_csv(BLOCKS_CSV)
        if not rows:
            sys.exit(f"{BLOCKS_CSV} not found: download blocks.csv from Drive > Final project > Data")
        test = set(ids_in_split("test"))
        for sid in ids or ids_in_split("train"):
            if sid in test:
                print(f"skip {sid}: test syllabi are labeled by hand, with no LLM help")
                continue
            path = prelabel_syllabus(sid, [r for r in rows if r["syllabus_id"] == sid])
            print(f"prelabels {sid}: {path.relative_to(REPO) if path else 'dry run'}")
        return

    pdfs = {syllabus_id(p): p for p in sorted(RAW_DIR.rglob("*.pdf"))}
    ids = ids or sorted(pdfs)
    missing = [i for i in ids if i not in pdfs]
    if missing:
        print(f"No PDF in {RAW_DIR} for: {' '.join(missing)}")
    approaches = [a for a in APPROACHES if a != "A3"] if args.approaches == ["all"] else args.approaches
    for approach in approaches:
        for sid in [i for i in ids if i in pdfs]:
            rec, meta = extract_with_meta(pdfs[sid], approach)
            meta.update({"syllabus_id": sid, "approach": approach, "model": None if approach == "A1" else LLM_MODEL,
                         "dry_run": DRY_RUN, "at": datetime.now().isoformat()})
            if DRY_RUN:   # prompts are saved; don't overwrite real outputs with empty records
                print(f"{approach:12s} {sid:6s} dry run (prompt saved, nothing written to outputs/predictions)")
                continue
            for folder, data in ((PRED_DIR, rec), (RUNS_DIR, meta)):
                path = folder / (approach + suffix) / f"{sid}.json"
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
            errors, _ = check_record(rec, sid)
            status = "ERROR " + meta["error"] if "error" in meta else (f"{len(errors)} format errors" if errors else "ok")
            print(f"{approach:12s} {sid:6s} {len(rec['deliverables']):3d} deliverables  {status}")


if __name__ == "__main__":
    main()
