# Gold records

One JSON file per **test** syllabus, named after its ID: `K8.json`, `A7.json`, `P10.json`.
Copy `_template.json` to start. Files starting with `_` are not syllabi and are skipped by the scripts.
The full rules and a worked example are in the SAM Syllabus Annotation Guide.

Never guess and never delete a field: if something is not in the syllabus, leave the template default
(`null`, `[]` or `false`). Copy the blank entry for each extra meeting, person or deliverable.

## Fields

| Field | What goes in it |
| --- | --- |
| `syllabus_id` | The file's ID, such as `K8` |
| `course` | `code`, `title`, `credits` (number), `university` (as in `file_map.csv`) |
| `term.name`, `term.year` | As written (`"Fall 2026"`), and the year |
| `term.year_inferred` | `true` only if the year is never stated and was worked out from weekdays |
| `term.start_date`, `end_date` | `YYYY-MM-DD`, or `null`. The start date resolves "Week 7". |
| `term.date_format` | `"mdy"` or `"dmy"`, whichever the syllabus uses |
| `meetings[]` | One per kind of class. `type` is `lecture`, `lab` or `tutorial`; `days` are `Mon`..`Sun`; times are 24-hour `HH:MM` |
| `people[]` | Course staff only. `role` is `instructor`, `TA` or `coordinator`; name, email, office, office hours as written |
| `deliverables[].name` | The syllabus's wording for the item |
| `deliverables[].type` | `assignment`, `exam`, `quiz`, `presentation`, `participation`, `project` or `other` |
| `date_start`, `date_end` | `YYYY-MM-DD`. Same day twice for a single date, first and last day for a range, both `null` if no usable date |
| `time` | 24-hour `HH:MM`, or `null` |
| `weight` | Percent as a number (`20`, not `"20%"`). Fractions converted (2/3 = `66.7`). `null` if not stated, rule-based or shared |
| `flag` | `null`, `"optional"`, `"tentative"` or `"recurring"`. Pick one; put the rest in `note` |
| `note` | What the other fields cannot hold: vague date wording ("Week 7"), a weight rule, a group ("one of 3 quizzes, 6% in total") |
| `notes` | Anything about the course that does not fit elsewhere |

## Rules

1. **One record per deliverable**, however many times it appears. Weights come from the grading section, dates from the due-date list.
2. **Dates:** read day-first or month-first as the syllabus does. If the year is missing, use the term year; if neither is stated, infer from weekdays and set `year_inferred` to `true`.
3. **Vague dates:** "Week 7" is Monday to Sunday of that week (week 1 = week of the term start). A stated window is a range. Copy the wording into `note`.
4. **Groups:** "3 Case Quizzes 6%" is one record per quiz, `weight` null, with the total in `note`. "Best N of M" with no separate dates is one record with the total weight.
5. **Participation:** one record, no dates, weight as stated.
6. **Multi-stage items** (proposal, draft, final): one record per dated milestone, weight only where stated.
7. Check the file is valid JSON before committing.
