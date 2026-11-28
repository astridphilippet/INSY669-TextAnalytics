# Gold records

One JSON file per **test** syllabus, named after its ID: `K29.json`, `A7.json`, `P10.json`.
Start by copying `_template.json`. See `_example.json` for a filled one.
Files starting with `_` are not syllabi and are skipped by the scripts.

## Rules

1. **Not in the syllabus -> `null`.** No entries at all -> `[]`. Never guess, never delete a field.
2. **Formats:** dates `YYYY-MM-DD`, times 24h `HH:MM`, days `Mon` `Tue` `Wed` `Thu` `Fri` `Sat` `Sun`, weight as a number (`25`, not `"25%"` or `0.25`).
3. **One entry per graded item** in `deliverables`, as many as the syllabus has.
4. **`due_raw`** = the syllabus wording, copied as written (`"Week 7, in class"`). Fill it even when `due_date` is `null`.
5. **`type`** is one of: `assignment`, `exam`, `quiz`, `presentation`, `participation`, `project`, `other`.
6. **`role`** is `instructor` or `TA`. Add one entry per person. TAs usually have `office: null`.
7. **`meetings`**: one entry per kind of class (lecture, lab, tutorial).
8. Anything that does not fit (best N of M, group work, dropped lowest) goes in **`notes`**.
9. Check the file is valid JSON before committing (paste it into any JSON validator, or open it in VS Code).
