"""SAM demo app. Run from this folder with:  streamlit run app.py
Upload one JSON per course (same format as gold/_example.json), or leave empty to use sample_data/."""
from pathlib import Path

import pandas as pd
import streamlit as st

import sam_core as core

st.set_page_config(page_title="SAM - Student Agenda Maker", layout="wide")
st.title("SAM - Student Agenda Maker")

uploads = st.sidebar.file_uploader("Course JSON files", type="json", accept_multiple_files=True)
if uploads:
    courses = [core.load_course(f.getvalue().decode("utf-8"), fallback_code=Path(f.name).stem) for f in uploads]
else:
    courses = [core.load_course(p) for p in sorted(Path(__file__).parent.glob("sample_data/*.json"))]
    st.sidebar.info("Showing placeholder sample data. Upload course JSON files to replace it.")

df = core.merge(courses)

tab_cal, tab_week, tab_clash, tab_courses, tab_grade = st.tabs(
    ["Deadlines", "Weekly classes", "Crunch weeks", "Courses", "Grade calculator"])

with tab_cal:
    st.subheader("All deadlines, all courses")
    show = df.assign(due_date=df["due_date"].dt.strftime("%a %Y-%m-%d").fillna("No exact date"))
    st.dataframe(show, hide_index=True)
    with_classes = st.checkbox("Include weekly classes in the calendar file", value=True)
    st.download_button("Download .ics (import into Google / Apple / Outlook calendar)",
                       core.to_ics(courses, include_classes=with_classes),
                       file_name="sam_calendar.ics", mime="text/calendar")

with tab_week:
    st.subheader("Weekly class schedule")
    sched = core.schedule(courses)
    if sched.empty:
        st.write("No class times found in these syllabi.")
    else:
        st.dataframe(sched, hide_index=True)

with tab_clash:
    st.subheader("Weekly workload across courses")
    c1, c2 = st.columns(2)
    min_items = c1.slider("Flag weeks with at least N deliverables", 1, 6, 3)
    min_weight = c2.slider("...or at least this much % at stake", 10, 100, 40, step=5)
    weekly = core.clash_weeks(df, min_items, min_weight)
    if weekly.empty:
        st.write("No dated deliverables yet.")
    else:
        st.bar_chart(weekly.set_index("week_start")["total_weight"])
        st.dataframe(weekly[weekly["crunch"]], hide_index=True)

with tab_courses:
    for c in courses:
        info = c["course"]
        credits = f" - {info['credits']} credits" if info.get("credits") is not None else ""
        term = c["term"].get("name") or "term unknown"
        with st.expander(f"{core.code(c)} - {info.get('title') or ''} ({info.get('university') or '?'}, {term}{credits})"):
            for p in c["people"]:
                email = p.get("email")
                mail = f"[{email}](mailto:{email})" if email else "no email"
                office = f" - office: {p['office']}" if p.get("office") else ""
                st.markdown(f"**{p.get('role') or 'contact'}**: {p.get('name') or '?'} - {mail}{office}"
                            f" - office hours: {p.get('office_hours') or 'n/a'}")
            if c["deliverables"]:
                st.dataframe(pd.DataFrame(c["deliverables"]).reindex(
                    columns=["name", "type", "weight", "due_date", "due_time", "due_raw"]), hide_index=True)
            if c.get("notes"):
                st.caption(c["notes"])
            for w in core.validate(c):
                st.warning(w)

with tab_grade:
    pick = st.selectbox("Course", [core.code(c) for c in courses])
    course = next(c for c in courses if core.code(c) == pick)
    scores = {}
    for i, d in enumerate(course["deliverables"]):
        weight = d.get("weight") if d.get("weight") is not None else "?"
        if st.checkbox(f"{d.get('name') or 'Item'} ({weight}%) graded?", key=f"{pick}-{i}-done"):
            scores[d.get("name")] = st.number_input("Score /100", 0.0, 100.0, 80.0, key=f"{pick}-{i}-score")
    earned, done, avg = core.current_grade(course, scores)
    target = st.number_input("Target final grade (%)", 0.0, 100.0, 85.0)
    st.metric("Points earned so far", f"{earned:.1f} / {done:g}")
    if avg is not None:
        st.metric("Average on graded work", f"{avg:.1f}%")
    need = core.needed_on_remaining(course, scores, target)
    if need is not None:
        st.metric("Average needed on remaining work", f"{need:.1f}%")
