"""SAM demo app. Run with:  streamlit run app.py
Upload one JSON per course (the schema D's pipeline outputs), or leave empty to use sample_data/."""
from pathlib import Path

import pandas as pd
import streamlit as st

import sam_core as core

st.set_page_config(page_title="SAM - Student Agenda Maker", layout="wide")
st.title("SAM - Student Agenda Maker")

uploads = st.sidebar.file_uploader("Course JSON files", type="json", accept_multiple_files=True)
if uploads:
    courses = [core.load_course(f.getvalue().decode("utf-8")) for f in uploads]
else:
    courses = [core.load_course(p) for p in sorted(Path(__file__).parent.glob("sample_data/*.json"))]
    st.sidebar.info("Showing sample data. Upload course JSON files to replace it.")

df = core.merge(courses)

tab_cal, tab_clash, tab_courses, tab_grade = st.tabs(
    ["Calendar", "Crunch weeks", "Courses", "Grade calculator"])

with tab_cal:
    st.subheader("All deadlines, all courses")
    show = df.assign(due_date=df["due_date"].dt.strftime("%a %Y-%m-%d").fillna("No exact date"))
    st.dataframe(show, hide_index=True)
    st.download_button("Download .ics (import into Google/Apple/Outlook calendar)",
                       core.to_ics(df), file_name="sam_deadlines.ics", mime="text/calendar")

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
        with st.expander(f"{c['course_code']} - {c.get('course_title', '')}"):
            for p in c.get("contacts", []):
                st.markdown(f"**{p.get('role', '')}**: {p.get('name', '')} - "
                            f"[{p.get('email', '')}](mailto:{p.get('email', '')}) - "
                            f"office hours: {p.get('office_hours', 'n/a')}")
            st.dataframe(pd.DataFrame(c.get("deliverables", []))[["name", "type", "weight", "due_raw"]],
                         hide_index=True)
            for w in core.validate(c):
                st.warning(w)

with tab_grade:
    code = st.selectbox("Course", [c["course_code"] for c in courses])
    course = next(c for c in courses if c["course_code"] == code)
    scores = {}
    for d in course["deliverables"]:
        if st.checkbox(f"{d['name']} ({d.get('weight')}%) graded?", key=f"{code}-{d['name']}-done"):
            scores[d["name"]] = st.number_input("Score /100", 0.0, 100.0, 80.0,
                                                key=f"{code}-{d['name']}-score")
    earned, done, avg = core.current_grade(course, scores)
    target = st.number_input("Target final grade (%)", 0.0, 100.0, 85.0)
    st.metric("Points earned so far", f"{earned:.1f} / {done:g}")
    if avg is not None:
        st.metric("Average on graded work", f"{avg:.1f}%")
    need = core.needed_on_remaining(course, scores, target)
    if need is not None:
        st.metric("Average needed on remaining work", f"{need:.1f}%")
