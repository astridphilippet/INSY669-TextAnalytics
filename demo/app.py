"""SAM - Student Agenda Maker (demo).

Run from this folder with:  streamlit run app.py
Loads every course file in courses/ (falls back to sample_data/), or drop your own
JSON files in the sidebar (same format as gold/_template.json)."""
import calendar as cal
import html
import json
from datetime import date, timedelta
from pathlib import Path

import altair as alt
import pandas as pd
import streamlit as st

import sam_core as core

HERE = Path(__file__).resolve().parent
st.set_page_config(page_title="SAM - Student Agenda Maker", page_icon="📅", layout="wide")

# Validated categorical palette (dataviz reference palette, light mode), assigned in fixed order.
PALETTE = ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17", "#6a4ce2", "#ec4647"]
OVERFLOW = "#9c9c9c"  # 9th course onwards: neutral, never a generated hue
TYPE_ICON = {"assignment": "📝", "exam": "📘", "quiz": "✏️", "presentation": "🎤",
             "participation": "🙋", "project": "🧩", "other": "📌"}
# Status (icon + label, never colour alone)
STATUS = {"good": ("#0aac23", "✅"), "warning": ("#fbb315", "⚠️"),
          "serious": ("#f18a59", "🔶"), "critical": ("#dc3c3d", "⛔")}

st.markdown("""
<style>
.block-container {padding-top: 2rem; max-width: 1200px;}
.sam-sub {color:#666666; margin-top:-0.6rem; margin-bottom:1.2rem;}
.sam-tiles {display:grid; grid-template-columns:repeat(4,1fr); gap:12px; margin-bottom:1rem;}
.sam-tile {background:#fff; border:1px solid rgba(11,11,11,0.10); border-radius:12px; padding:14px 16px;}
.sam-tile .lbl {color:#666666; font-size:0.8rem;}
.sam-tile .val {color:#191919; font-size:1.6rem; font-weight:650; line-height:1.2;}
.sam-tile .sm {color:#666666; font-size:0.85rem;}
.sam-week {color:#666666; font-weight:600; font-size:0.85rem; text-transform:uppercase;
           letter-spacing:0.04em; margin:1.1rem 0 0.4rem;}
.sam-card {display:flex; align-items:center; gap:12px; background:#fff; border:1px solid rgba(11,11,11,0.10);
           border-radius:12px; padding:10px 14px; margin-bottom:8px;}
.sam-bar {width:5px; align-self:stretch; border-radius:4px;}
.sam-main {flex:1; min-width:0;}
.sam-title {color:#191919; font-weight:600;}
.sam-meta {color:#666666; font-size:0.85rem;}
.sam-right {text-align:right; white-space:nowrap;}
.sam-when {color:#191919; font-weight:600; font-size:0.9rem;}
.sam-rel {color:#666666; font-size:0.8rem;}
.sam-badge {display:inline-block; border:1px solid rgba(11,11,11,0.15); border-radius:999px;
            padding:0 8px; font-size:0.75rem; color:#191919; margin-left:6px;}
.sam-chip {display:inline-flex; align-items:center; gap:6px; font-size:0.8rem; color:#191919; margin-right:12px;}
.sam-dot {width:10px; height:10px; border-radius:50%; display:inline-block;}
.sam-cal {display:grid; grid-template-columns:repeat(7, minmax(0,1fr)); gap:6px;}
.sam-cal .hd {color:#666666; font-weight:600; font-size:0.8rem; padding:0 4px;}
.sam-cal .cell {background:#fff; border:1px solid rgba(11,11,11,0.10); border-radius:8px; min-height:104px; padding:4px 6px;}
.sam-cal .cell.out {background:transparent; border-color:transparent;}
.sam-cal .cell.today {border:2px solid #257de0;}
.sam-cal .cell.wk {min-height:320px;}
.sam-cal .cell.wk .sam-pill {-webkit-line-clamp:4;}
.sam-cal .d {color:#666666; font-size:0.8rem;}
.sam-pill {display:-webkit-box; -webkit-line-clamp:2; -webkit-box-orient:vertical; overflow:hidden;
           font-size:0.72rem; line-height:1.25; color:#191919; background:#f3f3f3; border-radius:4px;
           border-left:4px solid; padding:2px 5px; margin-top:4px;}
.sam-pill.cls {background:transparent; color:#666666;}
.ev {position:relative; display:block; outline:none; cursor:pointer;}
.ev:hover .sam-pill {background:#e9f2fc;}
.ev:focus .sam-pill {outline:2px solid #257de0; outline-offset:1px;}
.ev .pop {display:none; position:absolute; z-index:1000; top:calc(100% + 6px); left:0; width:270px;
          background:#fff; border:1px solid rgba(11,11,11,0.15); border-radius:10px;
          box-shadow:0 10px 28px rgba(0,0,0,0.14); padding:10px 12px; font-size:0.8rem; line-height:1.45;
          color:#191919; white-space:normal; cursor:default;}
.ev.right .pop {left:auto; right:0;}
.ev:focus .pop, .ev:focus-within .pop {display:block;}
.pop .pt {font-weight:700; font-size:0.85rem; margin-bottom:2px;}
.pop .ps {color:#666666; margin-bottom:6px;}
.pop .row {display:flex; gap:8px;} .pop .k {color:#666666; min-width:64px;}
.sam-hint {color:#666666; font-size:0.8rem; margin:-4px 0 8px;}
.sam-course {background:#fff; border:1px solid rgba(11,11,11,0.10); border-radius:12px; padding:14px 16px; margin-bottom:12px;}
.sam-course h4 {margin:0 0 2px 0; font-size:1.1rem; padding:0;}
.sam-status {display:inline-block; border-radius:8px; padding:6px 10px; font-weight:600; color:#191919;
             border:1px solid rgba(11,11,11,0.10); background:#fff;}
</style>
""", unsafe_allow_html=True)

e = html.escape


# ---------------- data ----------------
REPO = HERE.parent
PRED_DIR = REPO / "outputs" / "predictions"     # Alek's saved runs (one folder per approach)
GOLD_DIR = REPO / "gold" / "final"              # answer keys for the test syllabi
EXTRACT_DIR = HERE / "extracted"                # PDFs run through SAM from this page
APPROACHES = {"A3": "✨ SAM (full pipeline, needs the API key)",
              "A1": "📏 Rules only (no AI, works offline)",
              "A2": "💬 Generic chatbot prompt (baseline)"}


@st.cache_resource(show_spinner=False)
def pipeline():
    """Alek's extractor (src/extract.py), imported once."""
    import sys
    if str(REPO) not in sys.path:
        sys.path.insert(0, str(REPO))
    from src import extract as X
    return X


def pdf_id(name, data):
    """Keep a team ID (K29-Queens-LAW171.pdf -> K29); otherwise a short ID from the file's content."""
    import hashlib
    import re
    m = re.match(r"^([A-Z]{1,2}\d+)(?:\s*-|$)", Path(name).stem)
    return m.group(1) if m else "U" + hashlib.sha1(data).hexdigest()[:6]


def run_pipeline(files, approach):
    """PDF -> gold-format JSON with src/extract.py; saves the PDF (for the viewer) and the result."""
    import time
    X = pipeline()
    (HERE / "pdfs").mkdir(exist_ok=True)
    EXTRACT_DIR.mkdir(exist_ok=True)
    log = []
    for f in files:
        data = f.getvalue()
        sid = pdf_id(f.name, data)
        pdf = HERE / "pdfs" / f"{sid}.pdf"
        pdf.write_bytes(data)
        (X.CACHE_DIR / "blocks" / f"{sid}.json").unlink(missing_ok=True)   # always re-read this PDF
        t0 = time.time()
        rec, meta = X.extract_with_meta(str(pdf), approach)
        secs = time.time() - t0
        if meta.get("error"):
            log.append(("error", f"{f.name}: {meta['error']}"))
            continue
        rec["syllabus_id"] = sid
        core.save_course(rec, EXTRACT_DIR / f"{sid}.json")
        fixed = " · fixed itself after the checks" if meta.get("repaired") else ""
        log.append(("ok", f"{f.name} → {sid}: {len(rec['deliverables'])} graded items, "
                          f"{len(rec['meetings'])} class slots in {secs:.0f}s ({approach}){fixed}"))
    st.session_state["run_log"] = log


with st.sidebar:
    st.markdown("### 📥 Your syllabi")
    source = st.radio("Courses from", ["Demo courses", "Run SAM on PDFs", "Pipeline test results", "Upload JSON"],
                      key="source", label_visibility="collapsed")
    uploads, pred_pick = None, None
    if source == "Run SAM on PDFs":
        files = st.file_uploader("Drop syllabus PDFs", type="pdf", accept_multiple_files=True,
                                 help="Saved in demo/pdfs/ on this computer only (PDFs are never pushed to GitHub).")
        approach = st.selectbox("Extractor", list(APPROACHES), format_func=APPROACHES.get)
        try:
            has_key = bool(pipeline().load_api_key())
        except Exception as exc:  # pipeline can't be imported (missing package, etc.)
            has_key = False
            st.error(f"Can't load the pipeline: {type(exc).__name__}: {exc}")
        if approach != "A1" and not has_key:
            st.warning("No LLM_API_KEY in the .env file at the repo root, so this extractor can't run. "
                       "Rules only (A1) works without it.")
        if st.button("Extract", type="primary", disabled=not files):
            with st.spinner("Reading the syllabi… (about 20–60 s per PDF with the LLM)"):
                run_pipeline(files, approach)
        for kind, msg in st.session_state.get("run_log", []):
            (st.success if kind == "ok" else st.error)(msg)
        done = sorted(p.stem for p in EXTRACT_DIR.glob("*.json")) if EXTRACT_DIR.exists() else []
        if done and st.button(f"🗑️ Clear {len(done)} extracted course(s)"):
            for p in EXTRACT_DIR.glob("*.json"):
                p.unlink()
            st.session_state.pop("run_log", None)
            st.rerun()
    elif source == "Pipeline test results":
        folders = sorted(p.name for p in PRED_DIR.iterdir() if p.is_dir()) if PRED_DIR.exists() else []
        if folders:
            run = st.selectbox("Approach", folders, index=folders.index("A3_full") if "A3_full" in folders else 0,
                               help="Saved predictions in outputs/predictions/ (read-only here).")
            ids = sorted((p.stem for p in (PRED_DIR / run).glob("*.json")),
                         key=lambda x: (x[0], int(x[1:]) if x[1:].isdigit() else 0))
            keyed = [i for i in ids if (GOLD_DIR / f"{i}.json").exists()]
            pred_pick = (run, st.multiselect("Syllabi", ids, default=keyed[:4],
                                             help=f"{len(keyed)} of these have an answer key in gold/final."))
    elif source == "Upload JSON":
        uploads = st.file_uploader("Drop course JSON files here", type="json", accept_multiple_files=True,
                                   help="One file per course, in the SAM format (see gold/_template.json).")

if source == "Run SAM on PDFs":
    courses = core.load_folder(EXTRACT_DIR) if EXTRACT_DIR.exists() else []
elif pred_pick:
    run, picked = pred_pick
    courses = [core.load_course((PRED_DIR / run / f"{i}.json").read_text(encoding="utf-8"), fallback_code=i)
               for i in picked]   # loaded as text: edits are downloaded, never written over the predictions
elif uploads:
    courses = [core.load_course(f.getvalue().decode("utf-8"), fallback_code=Path(f.name).stem) for f in uploads]
elif source == "Demo courses":
    courses = core.load_folder(HERE / "courses") or core.load_folder(HERE / "sample_data")
else:
    courses = []

seen_codes = {}
for c in courses:   # two syllabi can share a course code: keep them apart
    k = core.code(c)
    seen_codes[k] = seen_codes.get(k, 0) + 1
    if seen_codes[k] > 1:
        c["course"]["code"] = f"{k} ({c.get('syllabus_id')})"

courses = sorted(courses, key=core.code)
COLOR = {core.code(c): (PALETTE[i] if i < len(PALETTE) else OVERFLOW) for i, c in enumerate(courses)}

with st.sidebar:
    if courses and source != "Demo courses":
        n_dl = sum(len(c["deliverables"]) for c in courses)
        n_cls = sum(len(m.get("days") or []) for c in courses for m in c["meetings"])
        st.caption(f"{len(courses)} syllabi: {n_dl} graded items, {n_cls} weekly class slots.")
    elif source == "Demo courses":
        st.caption(f"Showing {len(courses)} demo course(s).")
    shown = st.multiselect("Courses", [core.code(c) for c in courses], default=[core.code(c) for c in courses])
    try:  # optional ?today=YYYY-MM-DD in the URL, handy for presenting
        start_day = date.fromisoformat(st.query_params.get("today"))
    except Exception:
        start_day = date.today()
    today = st.date_input("Today is", value=start_day,
                          help="Change this to replay the semester from any day during the demo.")
    st.markdown("&nbsp;", unsafe_allow_html=True)
    show_classes = st.toggle("Show classes on the calendar", value=True)

active = [c for c in courses if core.code(c) in shown]
BY_CODE = {core.code(c): c for c in courses}
PDF_DIRS = [HERE / "pdfs", HERE.parent / "data" / "raw"]
df = core.merge(active)
dated = df.dropna(subset=["date_start"]).copy()
dated["d0"] = dated["date_start"].dt.date
dated["d1"] = dated["date_end"].dt.date


def chip(code_):
    return f'<span class="sam-chip"><span class="sam-dot" style="background:{COLOR.get(code_, OVERFLOW)}"></span>{e(code_)}</span>'


def relative(d0, d1):
    if d1 < today:
        return "past"
    if d0 <= today <= d1:
        return "today" if d0 == d1 else "this week"
    n = (d0 - today).days
    return "tomorrow" if n == 1 else f"in {n} days"


def week_label(d):
    monday = d - timedelta(days=d.weekday())
    this_monday = today - timedelta(days=today.weekday())
    if monday == this_monday:
        return "This week"
    if monday == this_monday + timedelta(days=7):
        return "Next week"
    return f"Week of {monday:%b %d}"


def card(row):
    flag = f'<span class="sam-badge">{e(row["flag"])}</span>' if isinstance(row["flag"], str) else ""
    weight = f'<span class="sam-badge">{row["weight"]:g}%</span>' if pd.notna(row["weight"]) else ""
    note = f' · {e(row["note"])}' if isinstance(row["note"], str) else ""
    icon = TYPE_ICON.get(row["type"], "📌")
    has_date = pd.notna(row.get("d0"))
    when = row["when"] if has_date else "No date yet"
    rel = relative(row["d0"], row["d1"]) if has_date else ""
    return f"""<div class="sam-card"><div class="sam-bar" style="background:{COLOR.get(row['course'], OVERFLOW)}"></div>
      <div class="sam-main"><div class="sam-title">{icon} {e(row['deliverable'])}{weight}{flag}</div>
      <div class="sam-meta">{e(row['course'])} · {e(row['type'] or 'item')}{note}</div></div>
      <div class="sam-right"><div class="sam-when">{e(when)}</div><div class="sam-rel">{e(rel)}</div></div></div>"""


# ---------------- saved grades ----------------
GRADES_FILE = HERE / "my_grades.json"  # {course code: {"target": 85, "items": {item name: {...}}}}


def load_grades():
    try:
        return json.loads(GRADES_FILE.read_text(encoding="utf-8"))
    except Exception:
        return {}


def save_grades(data):
    try:
        GRADES_FILE.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
        return True
    except Exception:
        return False


# ---------------- review & fix (human in the loop) ----------------
FLAG_OPTIONS = ["", "optional", "tentative", "recurring"]
MEETING_TYPES = ["", "lecture", "lab", "tutorial", "seminar"]


def _blank(v):
    return v is None or (isinstance(v, float) and pd.isna(v)) or (isinstance(v, str) and not v.strip())


def _clean(v):
    return None if _blank(v) else (v.strip() if isinstance(v, str) else v)


def _iso(v):
    if _blank(v):
        return None
    if hasattr(v, "isoformat"):
        return v.isoformat()[:10]
    return str(v)[:10]


ROLES = ["instructor", "TA", "coordinator"]
TIMES = [f"{h:02d}:{m:02d}" for h in range(7, 23) for m in range(0, 60, 5)] + ["23:00", "23:30", "23:59"]
DAY_COMBOS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun", "Mon, Wed", "Tue, Thu", "Mon, Wed, Fri",
              "Mon, Thu", "Tue, Fri", "Wed, Fri", "Mon, Tue, Wed, Thu", "Mon, Tue, Wed, Thu, Fri"]
HAS_MULTI = hasattr(st.column_config, "MultiselectColumn")   # newer Streamlit: pick several days in one cell


def time_options(*values):
    """The 5-minute list, plus any time already in the data (so nothing disappears)."""
    extra = {core.parse_time(v) or str(v) for v in values if not _blank(v)}
    return sorted(set(TIMES) | extra)


def time_column(values, help_):
    return st.column_config.SelectboxColumn(options=time_options(*values), help=help_)


@st.cache_data(show_spinner=False)
def _pdf_page(path, mtime, page):
    """One page as JPEG bytes, sharp enough to zoom in but light enough to show every page."""
    import io
    buf = io.BytesIO()
    core.render_pdf_page(path, page, scale=2.2).convert("RGB").save(buf, format="JPEG", quality=85)
    return buf.getvalue()


def show_pdf(c, key):
    """Show the syllabus PDF next to the data, or let the student attach it."""
    import base64
    sid = c.get("syllabus_id") or core.code(c)
    path = core.find_pdf({"syllabus_id": sid}, PDF_DIRS)
    if path:
        n = core.pdf_page_count(path)
        b, d = st.columns([1, 1])
        zoom = b.selectbox("Zoom", [100, 150, 200, 250], index=0, key=key + "-zoom", format_func=lambda z: f"{z}%")
        d.download_button("⬇️ Open PDF", path.read_bytes(), file_name=path.name, mime="application/pdf",
                          key=key + "-dl")
        d.caption(f"{n} page(s) · scroll to read")
        mtime = path.stat().st_mtime
        pages = "".join(
            f'<img src="data:image/jpeg;base64,{base64.b64encode(_pdf_page(str(path), mtime, i)).decode()}" '
            f'style="width:{zoom}%; max-width:none; display:block; margin:0 auto 10px; box-shadow:0 1px 4px #0002">'
            for i in range(1, n + 1))
        # One scrollable frame with every page: scroll down to read, zoom in and scroll sideways if needed.
        st.markdown(f'''<div style="height:760px; overflow:auto; border:1px solid #e7e7e7; border-radius:8px;
                    background:#f3f3f3; padding:10px">{pages}</div>''', unsafe_allow_html=True)
    else:
        up = st.file_uploader("Attach the syllabus PDF to view it here", type="pdf", key=key + "-up",
                              help="Saved in demo/pdfs/ on this computer only (PDFs are never pushed to GitHub).")
        if up is not None:
            folder = HERE / "pdfs"
            folder.mkdir(exist_ok=True)
            (folder / f"{sid}.pdf").write_bytes(up.getvalue())
            st.rerun()


def edit_course(c):
    """Edit everything about a course (info, term, people, classes, graded items) and save it."""
    k = f"edit-{c.get('_path') or core.code(c)}"
    info, term = c["course"], c["term"]
    st.caption("Fix anything the extraction got wrong, or update it (e.g. a new TA). Add rows at the bottom of a "
               "table. To delete rows, tick them on the left edge (Shift-click for several) and press Delete or the bin icon.")
    with st.expander("📄 Compare with the syllabus PDF"):
        show_pdf(c, k + "-pdf")

    st.markdown("**Course & term**")
    ct = st.data_editor(pd.DataFrame([{
        "Code": info.get("code") or "", "Title": info.get("title") or "",
        "Credits": float(info["credits"]) if core._num(info.get("credits")) else None,
        "University": info.get("university") or "", "Term": term.get("name") or "",
        "Starts": core._date(term.get("start_date")), "Ends": core._date(term.get("end_date")),
    }]), hide_index=True, key=k + "-course", column_config={
        "Title": st.column_config.TextColumn(width="large"),
        "Credits": st.column_config.NumberColumn(min_value=0, max_value=20, format="%g"),
        "Starts": st.column_config.DateColumn(format="YYYY-MM-DD"),
        "Ends": st.column_config.DateColumn(format="YYYY-MM-DD")})

    st.markdown("**People**")
    pe = st.data_editor(pd.DataFrame([{
        "Role": p.get("role") or "", "Name": p.get("name") or "", "Email": p.get("email") or "",
        "Office": p.get("office") or "", "Office hours": p.get("office_hours") or "",
    } for p in c["people"]], columns=["Role", "Name", "Email", "Office", "Office hours"]),
        hide_index=True, num_rows="dynamic", key=k + "-people", column_config={
            "Role": st.column_config.SelectboxColumn(options=ROLES),
            "Office hours": st.column_config.TextColumn(width="medium")})

    st.markdown("**Classes**")
    ms = c["meetings"]
    if HAS_MULTI:
        days_col = st.column_config.MultiselectColumn(options=core.DAYS, help="Pick one or more days")
        days_val = lambda m: list(m.get("days") or [])
    else:
        combos = DAY_COMBOS + sorted({", ".join(m.get("days") or []) for m in ms} - set(DAY_COMBOS) - {""})
        days_col = st.column_config.SelectboxColumn(options=combos, help="Pick the class days")
        days_val = lambda m: ", ".join(m.get("days") or [])
    meet_df = st.data_editor(pd.DataFrame([{
        "Type": m.get("type") or "",
        "Days": days_val(m),
        "Start": core.parse_time(m.get("start_time")) or m.get("start_time") or "",
        "End": core.parse_time(m.get("end_time")) or m.get("end_time") or "",
        "Location": m.get("location") or "",
    } for m in ms], columns=["Type", "Days", "Start", "End", "Location"]),
        hide_index=True, num_rows="dynamic", key=k + "-meet", column_config={
            "Type": st.column_config.SelectboxColumn(options=MEETING_TYPES),
            "Days": days_col,
            "Start": time_column([m.get("start_time") for m in ms], "Pick a time (type to jump, e.g. 14:3)"),
            "End": time_column([m.get("end_time") for m in ms], "Pick a time (type to jump, e.g. 15:5)")})

    st.markdown("**Graded items**")
    del_df = st.data_editor(pd.DataFrame([{
        "Name": d.get("name") or "",
        "Type": d.get("type") or "",
        "Date": core._date(d.get("date_start")),
        "Until": core._date(d.get("date_end")),
        "Time": core.parse_time(d.get("time")) or d.get("time") or "",
        "Weight %": float(d["weight"]) if core._num(d.get("weight")) else None,
        "Flag": d.get("flag") or "",
        "Note": d.get("note") or "",
    } for d in c["deliverables"]], columns=["Name", "Type", "Date", "Until", "Time", "Weight %", "Flag", "Note"]),
        hide_index=True, num_rows="dynamic", key=k + "-del", column_config={
            "Type": st.column_config.SelectboxColumn(options=sorted(core.DELIVERABLE_TYPES)),
            "Date": st.column_config.DateColumn(format="YYYY-MM-DD"),
            "Until": st.column_config.DateColumn(format="YYYY-MM-DD", help="Last day, for ranges like 'Week 7'. Leave empty for a single date."),
            "Time": time_column([d.get("time") for d in c["deliverables"]], "Pick a time (23:59 is at the end)"),
            "Weight %": st.column_config.NumberColumn(min_value=0, max_value=100, format="%g"),
            "Flag": st.column_config.SelectboxColumn(options=FLAG_OPTIONS)})
    total = pd.to_numeric(del_df["Weight %"], errors="coerce").fillna(0).sum()
    st.caption(f"Weights add up to {total:g}%" + (" ✅" if abs(total - 100) < 0.5 else " ⚠️ (not 100%)"))

    problems = []

    def time_or_raw(v, where):
        if _blank(v):
            return None
        t = core.parse_time(v)
        if t is None:
            problems.append(f"{where}: couldn't read the time '{v}' (try 14:35 or 2:35pm)")
            return str(v).strip()
        return t

    new = dict(c)
    r0 = ct.iloc[0]
    new["course"] = {**info, "code": _clean(r0["Code"]) or info.get("code"), "title": _clean(r0["Title"]),
                     "credits": None if _blank(r0["Credits"]) else (int(r0["Credits"]) if float(r0["Credits"]).is_integer() else float(r0["Credits"])),
                     "university": _clean(r0["University"])}
    new["term"] = {**term, "name": _clean(r0["Term"]), "start_date": _iso(r0["Starts"]), "end_date": _iso(r0["Ends"])}
    new["people"] = [{"role": _clean(r["Role"]), "name": _clean(r["Name"]), "email": _clean(r["Email"]),
                      "office": _clean(r["Office"]), "office_hours": _clean(r["Office hours"])}
                     for _, r in pe.iterrows() if not all(_blank(r[x]) for x in pe.columns)]
    meetings = []
    for i, r in meet_df.iterrows():
        if all(_blank(r[x]) for x in meet_df.columns):
            continue
        days, unknown = core.parse_days(r["Days"])
        if unknown:
            problems.append(f"Class {i + 1}: couldn't read the day(s) {', '.join(repr(u) for u in unknown)} "
                            f"(try Mon, Wed or Monday and Wednesday)")
        meetings.append({"type": _clean(r["Type"]), "days": days,
                         "start_time": time_or_raw(r["Start"], f"Class {i + 1} start"),
                         "end_time": time_or_raw(r["End"], f"Class {i + 1} end"),
                         "location": _clean(r["Location"])})
    new["meetings"] = meetings
    deliverables = []
    for _, r in del_df.iterrows():
        if all(_blank(r[x]) for x in del_df.columns):
            continue
        start = _iso(r["Date"])
        deliverables.append({
            "name": _clean(r["Name"]), "type": _clean(r["Type"]),
            "date_start": start, "date_end": _iso(r["Until"]) or start,
            "time": time_or_raw(r["Time"], f"'{_clean(r['Name']) or 'item'}'"),
            "weight": None if _blank(r["Weight %"]) else (int(r["Weight %"]) if float(r["Weight %"]).is_integer() else float(r["Weight %"])),
            "flag": _clean(r["Flag"]), "note": _clean(r["Note"]),
        })
    new["deliverables"] = deliverables
    for msg in problems:
        st.warning(msg)

    if c.get("_path"):
        if st.button("💾 Save changes", key=k + "-save", type="primary"):
            core.save_course(new, c["_path"])
            st.success(f"Saved to {Path(c['_path']).name}. Refreshing…")
            st.rerun()
    else:
        st.download_button("⬇️ Download corrected JSON", core.save_course(new),
                           file_name=f"{new.get('syllabus_id') or core.code(c)}.json", mime="application/json", key=k + "-dl")


# ---------------- header ----------------
st.title("📅 SAM")
st.markdown('<div class="sam-sub">Student Agenda Maker: every deadline, class and grade rule from your syllabi, in one place.</div>',
            unsafe_allow_html=True)

if not active:
    st.info("Drop syllabus PDFs in the sidebar and press Extract." if source == "Run SAM on PDFs" and not courses
            else "Pick at least one course in the sidebar.")
    st.stop()

upcoming = dated[dated["d1"] >= today].sort_values("d0")
weekly_default = core.clash_weeks(df)
n_crunch = int(weekly_default["crunch"].sum()) if not weekly_default.empty else 0
nxt = upcoming.iloc[0] if not upcoming.empty else None
next_val = relative(nxt["d0"], nxt["d1"]) if nxt is not None else "nothing left"
next_sm = f'{e(nxt["course"])}: {e(nxt["deliverable"])}' if nxt is not None else "All done 🎉"
st.markdown(f"""<div class="sam-tiles">
  <div class="sam-tile"><div class="lbl">Courses</div><div class="val">{len(active)}</div>
    <div class="sm">{''.join(chip(core.code(c)) for c in active)}</div></div>
  <div class="sam-tile"><div class="lbl">Deadlines still ahead</div><div class="val">{len(upcoming)}</div>
    <div class="sm">{len(df) - len(dated)} without a date yet</div></div>
  <div class="sam-tile"><div class="lbl">Next deadline</div><div class="val">{e(next_val)}</div><div class="sm">{next_sm}</div></div>
  <div class="sam-tile"><div class="lbl">Crunch weeks</div><div class="val">{n_crunch}</div>
    <div class="sm">weeks with 3+ deadlines or 40%+ at stake</div></div>
</div>""", unsafe_allow_html=True)

t_agenda, t_courses, t_cal, t_grade, t_crunch = st.tabs(
    ["🗒️ Agenda", "📚 Courses", "🗓️ Calendar", "🎯 Grades", "🔥 Crunch weeks"])

# ---------------- agenda ----------------
with t_agenda:
    if upcoming.empty:
        st.write("No upcoming dated deadlines.")
    last = None
    for _, r in upcoming.iterrows():
        wl = week_label(r["d0"])
        if wl != last:
            st.markdown(f'<div class="sam-week">{e(wl)}</div>', unsafe_allow_html=True)
            last = wl
        st.markdown(card(r), unsafe_allow_html=True)
    undated = df[df["date_start"].isna()]
    if not undated.empty:
        st.markdown('<div class="sam-week">No date yet</div>', unsafe_allow_html=True)
        for _, r in undated.iterrows():
            st.markdown(card(r), unsafe_allow_html=True)
    past = dated[dated["d1"] < today].sort_values("d0")
    if not past.empty:
        with st.expander(f"Already past ({len(past)})"):
            for _, r in past.iterrows():
                st.markdown(card(r), unsafe_allow_html=True)

# ---------------- calendar ----------------
def _wide_button(slot, label, key, help=None):
    try:  # newer Streamlit
        return slot.button(label, key=key, help=help, width="stretch")
    except TypeError:  # older Streamlit
        return slot.button(label, key=key, help=help, use_container_width=True)


def _shift_month(d, n):
    m = d.month - 1 + n
    return date(d.year + m // 12, m % 12 + 1, 1)


with t_cal:
    # Where the calendar is looking. Resets to "today" whenever the sidebar date changes.
    if st.session_state.get("cal_today") != today:
        st.session_state["cal_today"] = today
        st.session_state["cal_anchor"] = today
    anchor = st.session_state["cal_anchor"]

    view = st.radio("View", ["Month", "Week"], horizontal=True, label_visibility="collapsed", key="cal_view")
    step = (lambda d, n: _shift_month(d, n)) if view == "Month" else (lambda d, n: d + timedelta(days=7 * n))
    if view == "Month":
        title = f"{cal.month_name[anchor.month]} {anchor.year}"
    else:
        monday = anchor - timedelta(days=anchor.weekday())
        sunday = monday + timedelta(days=6)
        title = f"{monday:%b %d} – {sunday:%b %d, %Y}"

    b_prev, b_today, b_title, b_next = st.columns([1, 1.4, 6, 1])
    if _wide_button(b_prev, "◀", "cal_prev", "Previous " + view.lower()):
        st.session_state["cal_anchor"] = step(anchor, -1)
        st.rerun()
    if _wide_button(b_today, "Today", "cal_go_today"):
        st.session_state["cal_anchor"] = today
        st.rerun()
    if _wide_button(b_next, "▶", "cal_next", "Next " + view.lower()):
        st.session_state["cal_anchor"] = step(anchor, 1)
        st.rerun()
    b_title.markdown(f'<div style="font-size:1.25rem; font-weight:650; padding-top:2px; text-align:center">{e(title)}</div>',
                     unsafe_allow_html=True)

    # what happens on each day
    by_day = {}
    for _, r in dated.iterrows():
        d = r["d0"]
        while d <= r["d1"]:
            by_day.setdefault(d, []).append(r)
            d += timedelta(days=1)
    classes = {}
    if show_classes:
        for c in active:
            t0, t1 = core._date(c["term"].get("start_date")), core._date(c["term"].get("end_date"))
            for m in c["meetings"]:
                for day in m.get("days") or []:
                    if day in core.DAYS:
                        classes.setdefault(core.DAYS.index(day), []).append((core.code(c), m, t0, t1))

    def classes_on(d):
        return sorted([(code_, m) for code_, m, t0, t1 in classes.get(d.weekday(), [])
                       if (t0 is None or d >= t0) and (t1 is None or d <= t1)],
                      key=lambda x: x[1].get("start_time") or "")

    def _rows(pairs):
        return "".join(f'<div class="row"><span class="k">{e(k)}</span><span>{v}</span></div>' for k, v in pairs if v)

    def _people(code_, role):
        names = [p.get("name") for p in BY_CODE.get(code_, {}).get("people", []) if p.get("role") == role and p.get("name")]
        return e(", ".join(names)) if names else ""

    def deadline_details(r):
        c = BY_CODE.get(r["course"], {})
        title = (c.get("course") or {}).get("title") or ""
        when = e(r["when"]) if isinstance(r["when"], str) else ""
        return (f'<div class="pop"><div class="pt">{TYPE_ICON.get(r["type"], "📌")} {e(r["deliverable"])}</div>'
                f'<div class="ps">{e(r["course"])}{" · " + e(title) if title else ""}</div>'
                + _rows([("When", when),
                         ("Type", e(r["type"] or "")),
                         ("Weight", f'{r["weight"]:g}%' if pd.notna(r["weight"]) else "not stated"),
                         ("Status", e(r["flag"]) if isinstance(r["flag"], str) else ""),
                         ("Syllabus", e(r["note"]) if isinstance(r["note"], str) else ""),
                         ("Instructor", _people(r["course"], "instructor"))]) + "</div>")

    def class_details(code_, m, d):
        c = BY_CODE.get(code_, {})
        title = (c.get("course") or {}).get("title") or ""
        time_ = f'{e(m.get("start_time") or "?")}–{e(m.get("end_time") or "?")}'
        return (f'<div class="pop"><div class="pt">🕒 {e(code_)} {e(m.get("type") or "class")}</div>'
                f'<div class="ps">{e(title)}</div>'
                + _rows([("When", f'{d:%a %b %d}, {time_}'),
                         ("Room", e(m.get("location") or "not stated")),
                         ("Instructor", _people(code_, "instructor")),
                         ("TA", _people(code_, "TA"))]) + "</div>")

    def deadline_pill(r, detailed=False, right=False, d=None):
        icon = TYPE_ICON.get(r["type"], "📌")
        extra = ""
        if detailed:
            bits = [f'{r["weight"]:g}%' if pd.notna(r["weight"]) else None,
                    f'due {r["time"]}' if isinstance(r["time"], str) and r["time"] else None,
                    r["flag"] if isinstance(r["flag"], str) else None]
            bits = [b for b in bits if b]
            extra = f'<br><span style="color:#666666">{e(" · ".join(bits))}</span>' if bits else ""
        return (f'<div class="ev{" right" if right else ""}" tabindex="0">'
                f'<span class="sam-pill" style="border-color:{COLOR.get(r["course"], OVERFLOW)}">'
                f'<b>{e(r["course"])}</b> {icon} {e(r["deliverable"])}{extra}</span>{deadline_details(r)}</div>')

    def class_pill(code_, m, detailed=False, right=False, d=None):
        when = e(m.get("start_time") or "")
        if detailed and m.get("end_time"):
            when += f'–{e(m["end_time"])}'
        where = f'<br>{e(m["location"])}' if detailed and m.get("location") else ""
        kind = f' {e(m["type"])}' if detailed and m.get("type") else ""
        return (f'<div class="ev{" right" if right else ""}" tabindex="0">'
                f'<span class="sam-pill cls" style="border-color:{COLOR.get(code_, OVERFLOW)}">'
                f'{when} <b>{e(code_)}</b>{kind}{where}</span>{class_details(code_, m, d)}</div>')

    if view == "Month":
        out = ['<div class="sam-cal">' + "".join(f'<div class="hd">{d}</div>' for d in core.DAYS)]
        for week in cal.Calendar(firstweekday=0).monthdatescalendar(anchor.year, anchor.month):
            for d in week:
                if d.month != anchor.month:
                    out.append('<div class="cell out"></div>')
                    continue
                cls = "cell today" if d == today else "cell"
                rt = d.weekday() >= 4
                cells = [deadline_pill(r, right=rt, d=d) for r in by_day.get(d, [])]
                cells += [class_pill(code_, m, right=rt, d=d) for code_, m in classes_on(d)]
                out.append(f'<div class="{cls}"><div class="d">{d.day}</div>{"".join(cells)}</div>')
        out.append("</div>")
    else:
        monday = anchor - timedelta(days=anchor.weekday())
        out = ['<div class="sam-cal">']
        for i in range(7):
            d = monday + timedelta(days=i)
            cls = "cell wk today" if d == today else "cell wk"
            deadlines = sorted(by_day.get(d, []), key=lambda r: r["time"] if isinstance(r["time"], str) else "")
            rt = i >= 4
            cells = [deadline_pill(r, detailed=True, right=rt, d=d) for r in deadlines]
            cells += [class_pill(code_, m, detailed=True, right=rt, d=d) for code_, m in classes_on(d)]
            if not cells:
                cells = ['<span class="sam-meta">Nothing scheduled</span>']
            out.append(f'<div class="{cls}"><div class="d"><b>{core.DAYS[i]}</b> {d:%b %d}</div>{"".join(cells)}</div>')
        out.append("</div>")
    st.markdown('<div class="sam-hint">Click any deadline or class for details.</div>', unsafe_allow_html=True)
    st.markdown("".join(out), unsafe_allow_html=True)

    if show_classes and not classes:
        st.caption("No class times in these syllabi, so only deadlines are shown.")
    st.download_button("⬇️ Add everything to my calendar (.ics)", core.to_ics(active, include_classes=show_classes),
                       file_name="sam_calendar.ics", mime="text/calendar",
                       help="Import into Google Calendar, Apple Calendar or Outlook.")

# ---------------- crunch weeks ----------------
with t_crunch:
    with st.expander("What counts as a crunch week?"):
        c1, c2 = st.columns(2)
        min_items = c1.slider("At least N deadlines in the week", 1, 6, 3)
        min_weight = c2.slider("...or at least this much % at stake", 10, 100, 40, step=5)
    weekly = core.clash_weeks(df, min_items, min_weight)
    if weekly.empty:
        st.write("No dated deadlines yet.")
    else:
        bars = dated.assign(weight=dated["weight"].fillna(0),
                            week=pd.to_datetime(dated["d0"].map(lambda d: d - timedelta(days=d.weekday()))))
        bars["week_label"] = bars["week"].dt.strftime("%b %d")
        order = [core.code(c) for c in active]
        chart = (alt.Chart(bars).mark_bar(stroke="#ffffff", strokeWidth=2)
                 .encode(x=alt.X("week_label:O", sort=list(bars.sort_values("week")["week_label"].unique()),
                                 title="Week of", axis=alt.Axis(labelAngle=0)),
                         y=alt.Y("sum(weight):Q", title="% of final grade at stake"),
                         color=alt.Color("course:N", scale=alt.Scale(domain=order, range=[COLOR[c] for c in order]),
                                         legend=alt.Legend(title=None, orient="top")),
                         order=alt.Order("course:N"),
                         tooltip=[alt.Tooltip("course:N", title="Course"), alt.Tooltip("deliverable:N", title="Item"),
                                  alt.Tooltip("weight:Q", title="Weight %"), alt.Tooltip("when:N", title="When")])
                 .properties(height=320))
        rule = alt.Chart(pd.DataFrame({"y": [min_weight]})).mark_rule(strokeDash=[4, 4], color="#666666").encode(y="y:Q")
        full = (chart + rule).configure_view(stroke=None).configure_axis(
            gridColor="#e7e7e7", domainColor="#c2c2c2", labelColor="#666666", titleColor="#666666")
        try:  # newer Streamlit
            st.altair_chart(full, width="stretch")
        except Exception:  # older Streamlit
            st.altair_chart(full, use_container_width=True)
        st.caption(f"Dashed line: {min_weight}% at stake. Hover a bar segment to see the item.")
        crunch = weekly[weekly["crunch"]]
        if crunch.empty:
            st.markdown(f'<span class="sam-status">{STATUS["good"][1]} No crunch weeks with these settings</span>',
                        unsafe_allow_html=True)
        for _, w in crunch.iterrows():
            items = bars[bars["week"] == w["week_start"]].sort_values("d0")
            st.markdown(f'<div class="sam-week">{STATUS["serious"][1]} Crunch week of {w["week_start"]:%b %d}: '
                        f'{w["n_items"]} deadlines · {w["total_weight"]:g}% at stake · {w["n_courses"]} courses</div>',
                        unsafe_allow_html=True)
            for _, r in items.iterrows():
                st.markdown(card(r), unsafe_allow_html=True)

# ---------------- grades ----------------
with t_grade:
    codes = [core.code(c) for c in active]
    pick = st.radio("Course", codes, horizontal=True, label_visibility="collapsed")
    course = next(c for c in active if core.code(c) == pick)
    items = course["deliverables"]
    if not items:
        st.write("No graded items found in this syllabus.")
    else:
        all_saved = load_grades()
        saved = all_saved.get(pick, {})
        saved_items = saved.get("items", {})
        optional = [d.get("flag") == "optional" for d in items]
        names = [d.get("name") or f"Item {i + 1}" for i, d in enumerate(items)]
        weights = [d.get("weight") if core._num(d.get("weight")) else None for d in items]

        def saved_text(name):  # also reads the older {"graded", "score": number} format
            v = saved_items.get(name, {})
            sc = v.get("score")
            if sc is None or (v.get("graded") is False and not isinstance(sc, str)):
                return ""
            return sc if isinstance(sc, str) else f"{sc:g}%"

        left, right = st.columns([11, 8], gap="large")
        with left:
            st.caption("Type your score in any format: 25/25, 18.5/20, 92%, or just 25 on a 25% item. "
                       "Leave it empty if it isn't graded yet.")
            # The table's starting data is built once per session and course, so it never changes
            # underneath the editor while you type (that would drop edits).
            base_key = f"grades-base-{pick}-{len(items)}"
            if base_key not in st.session_state:
                st.session_state[base_key] = pd.DataFrame([{
                    "Item": names[i] + (" (optional)" if optional[i] else ""),
                    "Weight %": weights[i],
                    "Score": saved_text(names[i]),
                    "Skip": bool(saved_items.get(names[i], {}).get("skip", False)),
                } for i in range(len(items))])
            edited = st.data_editor(
                st.session_state[base_key], hide_index=True, key=f"grades-{pick}",
                disabled=["Item", "Weight %"],
                column_order=["Item", "Weight %", "Score"] + (["Skip"] if any(optional) else []),
                column_config={
                    "Item": st.column_config.TextColumn(width="medium"),
                    "Weight %": st.column_config.NumberColumn(width="small", format="%g"),
                    "Score": st.column_config.TextColumn(width="small", help="25/25 · 18.5/20 · 92% · 25"),
                    "Skip": st.column_config.CheckboxColumn(width="small", help="Only for optional items you won't do"),
                })
            with_score = [names[i] for i, r in edited.iterrows() if not _blank(r["Score"])]
            if with_score:
                c1, c2, c3 = st.columns([5, 2, 2])
                to_clear = c1.multiselect("Clear scores", with_score, key=f"clear-{pick}",
                                          placeholder="Pick items to clear")
                clear_all = c3.button("Clear all", key=f"clear-all-{pick}")
                if c2.button("Clear", key=f"clear-sel-{pick}", disabled=not to_clear) or clear_all:
                    gone = set(with_score) if clear_all else set(to_clear)
                    base = edited.copy()
                    for i in range(len(base)):
                        if names[i] in gone:
                            base.at[i, "Score"] = ""
                    st.session_state[base_key] = base          # new starting table…
                    st.session_state.pop(f"grades-{pick}", None)  # …and forget the old edits on top of it
                    st.session_state.pop(f"clear-{pick}", None)
                    st.rerun()
            readings_box = st.empty()

        scores, skip, now, problems, readings = {}, set(), {}, [], []
        for i, r in edited.iterrows():
            text = "" if pd.isna(r["Score"]) else str(r["Score"]).strip()
            pct, read = core.parse_score(text, weights[i])
            if text and pct is None:
                problems.append(f"{names[i]}: {read}")
            elif pct is not None:
                readings.append(f"{e(names[i])}: **{e(read)}**")
            if pct is not None:
                scores[i] = pct
            if bool(r["Skip"]) and optional[i]:
                skip.add(i)
            if text or bool(r["Skip"]):
                now[names[i]] = {"score": text, "skip": bool(r["Skip"])}

        if readings:
            readings_box.markdown("Read as: " + " · ".join(readings))

        with right:
            target = st.slider("Target final grade (%)", 50, 100, int(saved.get("target", 85)), key=f"target-{pick}")
            if now != {n: {"score": v.get("score") if isinstance(v.get("score"), str) else saved_text(n),
                           "skip": bool(v.get("skip", False))} for n, v in saved_items.items()} \
                    or target != saved.get("target", 85):
                all_saved[pick] = {"target": target, "items": now}
                if not save_grades(all_saved):
                    st.caption("⚠️ Couldn't save grades on this computer")

            g = core.grade_summary(course, scores, skip)
            avg = f'{g["average"]:.1f}%' if g["average"] is not None else "No grades yet"
            graded_share = g["graded"] / g["total"] * 100 if g["total"] else 0
            st.markdown(f"""<div class="sam-tile" style="margin-bottom:10px">
              <div class="lbl">Your grade so far</div><div class="val">{avg}</div>
              <div class="sm">on the {graded_share:.0f}% of the course graded so far</div></div>""", unsafe_allow_html=True)
            open_pts = max(100 - g["earned"] - g["lost"], 0)
            st.markdown(f"""<div style="display:flex; height:14px; border-radius:7px; overflow:hidden; gap:2px; background:#f9f9f9">
              <div style="width:{g['earned']:.2f}%; background:#257de0"></div>
              <div style="width:{g['lost']:.2f}%; background:#c2c2c2"></div>
              <div style="width:{open_pts:.2f}%; background:#e7e7e7"></div></div>
              <div class="sam-meta" style="margin:6px 0 12px">
              <span class="sam-chip"><span class="sam-dot" style="background:#257de0"></span>{g['earned']:.1f} points banked</span>
              <span class="sam-chip"><span class="sam-dot" style="background:#c2c2c2"></span>{g['lost']:.1f} lost</span>
              <span class="sam-chip"><span class="sam-dot" style="background:#e7e7e7"></span>{open_pts:.1f} still open</span></div>""",
                        unsafe_allow_html=True)
            st.markdown(f"Your final grade will land between **{g['minimum']:.1f}%** (zero on everything left) "
                        f"and **{g['maximum']:.1f}%** (full marks on everything left).")

            need = core.needed_for(g, target)
            if need is None:
                color, icon = STATUS["good"]
                st.markdown(f'<div class="sam-status" style="border-left:6px solid {color}">{icon} Everything is graded: '
                            f'final grade {g["earned"]:.1f}%</div>', unsafe_allow_html=True)
            elif need <= 0:
                color, icon = STATUS["good"]
                st.markdown(f'<div class="sam-status" style="border-left:6px solid {color}">{icon} {target}% is already secured</div>',
                            unsafe_allow_html=True)
            else:
                key_, label = (("good", "Comfortable") if need <= 70 else ("warning", "Doable") if need <= 90
                               else ("serious", "Tough") if need <= 100 else ("critical", "Out of reach"))
                color, icon = STATUS[key_]
                st.markdown(f'<div class="sam-status" style="border-left:6px solid {color}">{icon} {label}: you need '
                            f'<b>{need:.1f}%</b> on average on what\'s left to reach {target}%</div>', unsafe_allow_html=True)
                left_items = [(names[i], weights[i]) for i in range(len(items))
                              if i not in scores and i not in skip and weights[i]]
                if left_items and need <= 100:
                    st.markdown("**That means, for example:**\n" + "\n".join(
                        f"- {e(n)} ({w:g}%): about **{need / 100 * w:.1f}/{w:g}**" for n, w in left_items))
            for msg in problems:
                st.warning(msg)
            if skip:
                st.caption("Skipped optional items are left out and their weight is spread over the rest. "
                           "Check the syllabus rule.")
            if course.get("notes"):
                with st.expander("Notes from the syllabus"):
                    st.caption(course["notes"])

# ---------------- courses ----------------
with t_courses:
    cols = st.columns(2, gap="medium")
    for i, c in enumerate(active):
        info, term = c["course"], c["term"]
        bits = [info.get("university"), term.get("name") or (str(term["year"]) if term.get("year") else None),
                f"{info['credits']:g} credits" if core._num(info.get("credits")) else None]
        sched = "<br>".join(
            f'{e(", ".join(m.get("days") or []))} {e(m.get("start_time") or "?")}–{e(m.get("end_time") or "?")}'
            f'{" · " + e(m["location"]) if m.get("location") else ""}{" (" + e(m["type"]) + ")" if m.get("type") else ""}'
            for m in c["meetings"]) or "No class times in the syllabus"
        people = "<br>".join(
            f'<b>{e(p.get("role") or "contact")}</b>: {e(p.get("name") or "?")}'
            + (f' · <a href="mailto:{e(p["email"])}">✉️ email</a>' if p.get("email") else "")
            + (f' · office {e(p["office"])}' if p.get("office") else "")
            + (f' · hours: {e(p["office_hours"])}' if p.get("office_hours") else "")
            for p in c["people"]) or "No contacts in the syllabus"
        with cols[i % 2]:
            st.markdown(f"""<div class="sam-course" style="border-top:5px solid {COLOR.get(core.code(c), OVERFLOW)}">
              <h4>{e(core.code(c))} · {e(info.get('title') or '')}</h4>
              <div class="sam-meta">{e(' · '.join(b for b in bits if b))}</div>
              <p style="margin:10px 0 4px"><b>🕒 Classes</b><br>{sched}</p>
              <p style="margin:6px 0 0"><b>👤 People</b><br>{people}</p></div>""", unsafe_allow_html=True)
            warnings = core.validate(c)
            if warnings:
                with st.expander(f"⚠️ {len(warnings)} thing(s) to double-check"):
                    for w in warnings:
                        st.write("• " + w)
            with st.expander("📄 Syllabus PDF"):
                show_pdf(c, f"card-{core.code(c)}")

    st.markdown("---")
    st.subheader("✏️ Review, fix & update")
    st.caption("Extraction isn't perfect. Check a course against its syllabus and correct it here: "
               "the calendar, crunch weeks and grade calculator update as soon as you save.")
    fix = st.selectbox("Course to review", [core.code(c) for c in active], key="fix-course")
    edit_course(next(c for c in active if core.code(c) == fix))
