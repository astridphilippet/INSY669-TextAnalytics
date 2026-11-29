"""SAM - Student Agenda Maker (demo).

Run from this folder with:  streamlit run app.py
Loads every course file in courses/ (falls back to sample_data/), or drop your own
JSON files in the sidebar (same format as gold/_template.json)."""
import calendar as cal
import html
from datetime import date, timedelta
from pathlib import Path

import altair as alt
import pandas as pd
import streamlit as st

import sam_core as core

HERE = Path(__file__).parent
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
.sam-cal .d {color:#666666; font-size:0.8rem;}
.sam-pill {display:-webkit-box; -webkit-line-clamp:2; -webkit-box-orient:vertical; overflow:hidden;
           font-size:0.72rem; line-height:1.25; color:#191919; background:#f3f3f3; border-radius:4px;
           border-left:4px solid; padding:2px 5px; margin-top:4px;}
.sam-pill.cls {background:transparent; color:#666666;}
.sam-course {background:#fff; border:1px solid rgba(11,11,11,0.10); border-radius:12px; padding:14px 16px; margin-bottom:12px;}
.sam-course h4 {margin:0 0 2px 0; font-size:1.1rem; padding:0;}
.sam-status {display:inline-block; border-radius:8px; padding:6px 10px; font-weight:600; color:#191919;
             border:1px solid rgba(11,11,11,0.10); background:#fff;}
</style>
""", unsafe_allow_html=True)

e = html.escape


# ---------------- data ----------------
with st.sidebar:
    st.markdown("### 📥 Your syllabi")
    uploads = st.file_uploader("Drop course JSON files here", type="json", accept_multiple_files=True,
                               help="One file per course, in the SAM format (see gold/_template.json).")

if uploads:
    courses = [core.load_course(f.getvalue().decode("utf-8"), fallback_code=Path(f.name).stem) for f in uploads]
else:
    courses = core.load_folder(HERE / "courses") or core.load_folder(HERE / "sample_data")

courses = sorted(courses, key=core.code)
COLOR = {core.code(c): (PALETTE[i] if i < len(PALETTE) else OVERFLOW) for i, c in enumerate(courses)}

with st.sidebar:
    if uploads:
        n_dl = sum(len(c["deliverables"]) for c in courses)
        n_cls = sum(len(m.get("days") or []) for c in courses for m in c["meetings"])
        st.success(f"Read {len(courses)} syllabi: {n_dl} graded items, {n_cls} weekly class slots.")
    else:
        st.caption(f"Showing {len(courses)} demo course(s). Upload files to use your own.")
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


def edit_course(c):
    """Edit term dates, class times and graded items, then save back to the course file."""
    k = f"edit-{core.code(c)}-{c.get('_path')}"
    term = c["term"]
    st.caption("Fix anything the extraction got wrong. Add rows at the bottom of a table; delete a row by "
               "selecting it (left edge) and pressing Delete or the bin icon.")
    st.markdown("**Term**")
    term_df = st.data_editor(pd.DataFrame([{
        "Term": term.get("name") or "",
        "Starts": core._date(term.get("start_date")),
        "Ends": core._date(term.get("end_date")),
    }]), hide_index=True, key=k + "-term", column_config={
        "Starts": st.column_config.DateColumn(format="YYYY-MM-DD"),
        "Ends": st.column_config.DateColumn(format="YYYY-MM-DD")})

    st.markdown("**Classes**")
    meet_df = st.data_editor(pd.DataFrame([{
        "Type": m.get("type") or "",
        "Days": ", ".join(m.get("days") or []),
        "Start": m.get("start_time") or "",
        "End": m.get("end_time") or "",
        "Location": m.get("location") or "",
    } for m in c["meetings"]], columns=["Type", "Days", "Start", "End", "Location"]),
        hide_index=True, num_rows="dynamic", key=k + "-meet", column_config={
            "Type": st.column_config.SelectboxColumn(options=MEETING_TYPES),
            "Days": st.column_config.TextColumn(help="e.g. Mon, Wed"),
            "Start": st.column_config.TextColumn(help="24h HH:MM, e.g. 14:35"),
            "End": st.column_config.TextColumn(help="24h HH:MM, e.g. 15:55")})

    st.markdown("**Graded items**")
    del_df = st.data_editor(pd.DataFrame([{
        "Name": d.get("name") or "",
        "Type": d.get("type") or "",
        "Date": core._date(d.get("date_start")),
        "Until": core._date(d.get("date_end")),
        "Time": d.get("time") or "",
        "Weight %": float(d["weight"]) if core._num(d.get("weight")) else None,
        "Flag": d.get("flag") or "",
        "Note": d.get("note") or "",
    } for d in c["deliverables"]], columns=["Name", "Type", "Date", "Until", "Time", "Weight %", "Flag", "Note"]),
        hide_index=True, num_rows="dynamic", key=k + "-del", column_config={
            "Type": st.column_config.SelectboxColumn(options=sorted(core.DELIVERABLE_TYPES)),
            "Date": st.column_config.DateColumn(format="YYYY-MM-DD"),
            "Until": st.column_config.DateColumn(format="YYYY-MM-DD", help="Last day, for ranges like 'Week 7'. Leave empty for a single date."),
            "Time": st.column_config.TextColumn(help="24h HH:MM"),
            "Weight %": st.column_config.NumberColumn(min_value=0, max_value=100, format="%g"),
            "Flag": st.column_config.SelectboxColumn(options=FLAG_OPTIONS)})
    total = pd.to_numeric(del_df["Weight %"], errors="coerce").fillna(0).sum()
    st.caption(f"Weights add up to {total:g}%" + (" ✅" if abs(total - 100) < 0.5 else " ⚠️ (not 100%)"))

    new = dict(c)
    t = term_df.iloc[0]
    new["term"] = {**term, "name": _clean(t["Term"]), "start_date": _iso(t["Starts"]), "end_date": _iso(t["Ends"])}
    new["meetings"] = [{
        "type": _clean(r["Type"]),
        "days": [x.strip()[:3].title() for x in str(r["Days"] or "").replace(";", ",").split(",") if x.strip()],
        "start_time": _clean(r["Start"]), "end_time": _clean(r["End"]), "location": _clean(r["Location"]),
    } for _, r in meet_df.iterrows() if not all(_blank(r[x]) for x in meet_df.columns)]
    deliverables = []
    for _, r in del_df.iterrows():
        if all(_blank(r[x]) for x in del_df.columns):
            continue
        start = _iso(r["Date"])
        deliverables.append({
            "name": _clean(r["Name"]), "type": _clean(r["Type"]),
            "date_start": start, "date_end": _iso(r["Until"]) or start,
            "time": _clean(r["Time"]),
            "weight": None if _blank(r["Weight %"]) else (int(r["Weight %"]) if float(r["Weight %"]).is_integer() else float(r["Weight %"])),
            "flag": _clean(r["Flag"]), "note": _clean(r["Note"]),
        })
    new["deliverables"] = deliverables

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
    st.info("Pick at least one course in the sidebar.")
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

t_agenda, t_cal, t_crunch, t_grade, t_courses = st.tabs(
    ["🗒️ Agenda", "🗓️ Calendar", "🔥 Crunch weeks", "🎯 Grades", "📚 Courses"])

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
with t_cal:
    months = sorted({(d.year, d.month) for d in list(dated["d0"]) + list(dated["d1"])} | {(today.year, today.month)})
    labels = [f"{cal.month_name[m]} {y}" for y, m in months]
    default = labels.index(f"{cal.month_name[today.month]} {today.year}")
    pick_month = st.selectbox("Month", labels, index=default, label_visibility="collapsed")
    year, month = months[labels.index(pick_month)]

    by_day = {}
    for _, r in dated.iterrows():
        d = r["d0"]
        while d <= r["d1"]:
            by_day.setdefault(d, []).append(
                f'<span class="sam-pill" style="border-color:{COLOR.get(r["course"], OVERFLOW)}" '
                f'title="{e(r["course"])}: {e(r["deliverable"])}"><b>{e(r["course"])}</b> '
                f'{TYPE_ICON.get(r["type"], "📌")} {e(r["deliverable"])}</span>')
            d += timedelta(days=1)
    classes = {}
    if show_classes:
        for c in active:
            t0, t1 = core._date(c["term"].get("start_date")), core._date(c["term"].get("end_date"))
            for m in c["meetings"]:
                for day in m.get("days") or []:
                    if day in core.DAYS:
                        classes.setdefault(core.DAYS.index(day), []).append((core.code(c), m, t0, t1))

    rows = ['<div class="sam-cal">' + "".join(f'<div class="hd">{d}</div>' for d in core.DAYS)]
    for week in cal.Calendar(firstweekday=0).monthdatescalendar(year, month):
        for d in week:
            if d.month != month:
                rows.append('<div class="cell out"></div>')
                continue
            cls = "cell today" if d == today else "cell"
            cells = list(by_day.get(d, []))
            for code_, m, t0, t1 in classes.get(d.weekday(), []):
                if (t0 is None or d >= t0) and (t1 is None or d <= t1):
                    cells.append(f'<span class="sam-pill cls" style="border-color:{COLOR.get(code_, OVERFLOW)}">'
                                 f'{e(m.get("start_time") or "")} {e(code_)}</span>')
            rows.append(f'<div class="{cls}"><div class="d">{d.day}</div>{"".join(cells)}</div>')
    rows.append("</div>")
    st.markdown("".join(rows), unsafe_allow_html=True)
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
        left, right = st.columns([3, 2], gap="large")
        with left:
            st.caption("Tick what's already graded and enter your score. Optional items can be skipped.")
            optional = [d.get("flag") == "optional" for d in items]
            table = pd.DataFrame([{
                "Item": (d.get("name") or "Item") + (" (optional)" if optional[i] else ""),
                "Weight %": float(d["weight"]) if core._num(d.get("weight")) else None,
                "Graded": False,
                "Score": None,
                "Skip": False,
            } for i, d in enumerate(items)])
            table["Score"] = table["Score"].astype("float")
            edited = st.data_editor(
                table, hide_index=True, key=f"grades-{pick}",
                disabled=["Item", "Weight %"],
                column_config={
                    "Item": st.column_config.TextColumn(width="medium"),
                    "Weight %": st.column_config.NumberColumn(width="small", format="%g"),
                    "Graded": st.column_config.CheckboxColumn(width="small"),
                    "Score": st.column_config.NumberColumn("Score", min_value=0, max_value=100, step=1, width="small"),
                    "Skip": st.column_config.CheckboxColumn(width="small", help="Only for optional items you won't do"),
                })
        scores = {i: float(r["Score"]) for i, r in edited.iterrows() if r["Graded"] and pd.notna(r["Score"])}
        skip = {i for i, r in edited.iterrows() if r["Skip"] and optional[i]}
        earned, done, avg = core.current_grade(course, scores)
        total = sum(d["weight"] for i, d in enumerate(items) if core._num(d.get("weight")) and i not in skip)
        with right:
            target = st.slider("Target final grade (%)", 50, 100, 85)
            need = core.needed_on_remaining(course, scores, target, skip)
            st.progress(min(done / total, 1.0) if total else 0.0, text=f"{done:g}% of {total:g}% graded")
            if avg is not None:
                st.metric("Average so far", f"{avg:.1f}%")
            if need is None:
                st.markdown(f'<span class="sam-status">{STATUS["good"][1]} Everything is graded</span>', unsafe_allow_html=True)
            else:
                key_, label = (("good", "Comfortable") if need <= 70 else ("warning", "Doable") if need <= 90
                               else ("serious", "Tough") if need <= 100 else ("critical", "Out of reach"))
                color, icon = STATUS[key_]
                st.markdown(f'<div class="sam-status" style="border-left:6px solid {color}">{icon} {label}: '
                            f'you need <b>{max(need, 0):.1f}%</b> on average on the rest</div>', unsafe_allow_html=True)
            if skip:
                st.caption("Skipped items are left out and their weight is spread over the rest. Check the syllabus rule.")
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

    st.markdown("---")
    st.subheader("✏️ Review & fix")
    st.caption("Extraction isn't perfect. Check a course against its syllabus and correct it here: "
               "the calendar, crunch weeks and grade calculator update as soon as you save.")
    fix = st.selectbox("Course to review", [core.code(c) for c in active], key="fix-course")
    edit_course(next(c for c in active if core.code(c) == fix))
