# SAM Syllabus Annotation Guide

Student Agenda Maker (SAM), INSY 669 Group 2.

## 1. What you are labeling

Each syllabus is split into blocks (a line, paragraph, list item, or table row). Each block is one row in the labeling sheet. Give every block exactly one class from the list below. Label by what the block is about, not where it sits on the page. Never skip a block: if nothing fits, use other.

Save one CSV per syllabus in labels/<split>/, where <split> is train, test or kappa, named by syllabus ID (for example labels/test/K24.csv). The columns are block_id, text, llm_label, label and notes. Do not change block_id or text. llm_label holds the LLM's suggestion for training syllabi and stays empty for test syllabi. Write your class in label and use notes for anything you are unsure about.

## 2. The nine classes

| Class               | Use when the block is about                                                                    | Example                                   |
|---------------------|------------------------------------------------------------------------------------------------|-------------------------------------------|
| assignment          | Graded take-home work: homework, case write-ups, projects, reports                             | "Case analysis 2: 15%, due Oct 20"        |
| exam                | Timed assessments: midterm, final, in-class quiz, test                                         | "Midterm exam: 30%, Oct 14"               |
| presentation        | Graded oral presentations, pitches, demos                                                      | "Group presentation, week 12"             |
| participation       | Class participation, attendance as a grade component, peer evaluation                          | "Participation: 10%"                      |
| contact information | Course staff only (instructor, TA, coordinator): names, emails, office hours, office locations | "Office hours: Tue 2-4pm, email prof@..." |
| course schedule     | Session-by-session calendar: topics, dates, themes                                             | "Week 3: Text classification"             |
| reading             | Textbooks, articles, required or optional readings                                             | "Required: Jurafsky & Martin, ch. 4"      |
| policy              | Late penalties, academic integrity, accommodations, absence rules, grading scale               | "Late work loses 10% per day"             |
| other               | Course description, objectives, headings, boilerplate, anything else                           | "Course description"                      |

## 3. Edge-case rules 

- **Mixed blocks:** if a block fits more than one class, use this priority: assignment / exam / presentation / participation > contact information > course schedule > reading > policy > other. A missed deliverable is the worst error, so graded items win. Schedule rows are the exception (next rule).

- **Schedule rows with a deadline:** label the row by its main content, usually course schedule. A topic-and-readings row that also mentions one dated quiz stays course schedule, not exam.

- **Grading tables:** one row is one block. The header row is other.

- **Rows the parser split across several lines:** label each fragment with the class of the full row.

- **Attendance:** attendance counted toward the grade is participation. Rules about absences are policy.

- **Quizzes:** always exam, even if short, online or optional. (This is the block class. In the gold record, a quiz deliverable has type quiz.)

- **Contact information is for course staff only.** Emails for Accessibility Services, help desks or teamwork support are other, so they never become the instructor's mailto link.

- **Uncertain:** pick the best class using these rules and write "?" in the notes column. Do not leave it blank.

## 4. Gold deliverable record (test syllabi only)

One record per test syllabus, saved as one JSON file in the gold/ folder and named by syllabus ID (for example K8.json). It covers the course, the term, class meetings, course staff and every graded deliverable.

- **Course:** code, title, credits, university

- **Term:** name, year, start and end dates, and the date format the syllabus uses (month-first or day-first)

- **Meetings:** one entry per kind of class (lecture, lab, tutorial) with days, times and location

- **People:** instructor, TA and coordinator, each with name, email, office and office hours as written

- **Deliverables:** every graded item, with type, dates, weight, one flag and a note

- **Notes:** anything about the course that does not fit elsewhere

Blank template to copy for each syllabus:

```json
{
  "syllabus_id": "",
  "course": {
    "code": null,
    "title": null,
    "credits": null,
    "university": null
  },
  "term": {
    "name": null,
    "year": null,
    "year_inferred": false,
    "start_date": null,
    "end_date": null,
    "date_format": "mdy"
  },
  "meetings": [
    {
      "type": null,
      "days": [],
      "start_time": null,
      "end_time": null,
      "location": null
    }
  ],
  "people": [
    {
      "role": "instructor",
      "name": null,
      "email": null,
      "office": null,
      "office_hours": null
    }
  ],
  "deliverables": [
    {
      "name": null,
      "type": null,
      "date_start": null,
      "date_end": null,
      "time": null,
      "weight": null,
      "flag": null,
      "note": null
    }
  ],
  "notes": null
}
```

How to fill it in:

| Field                                   | What goes in it                                                                                                                                                                                                                                                  |
|-----------------------------------------|------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| syllabus_id                             | The file's ID, such as K8                                                                                                                                                                                                                                        |
| course.code, title, credits, university | Copy from the syllabus. credits is a number. university is the school name as in file_map.csv (for example UofT, Queens).                                                                                                                                        |
| term.name                               | As written, such as "Fall 2026"                                                                                                                                                                                                                                  |
| term.year                               | The year of the term                                                                                                                                                                                                                                             |
| term.year_inferred                      | true only if the syllabus never states a year and you worked it out from the weekdays. Otherwise false.                                                                                                                                                          |
| term.start_date, end_date               | YYYY-MM-DD. The start date is needed to resolve "Week 7". null if not stated.                                                                                                                                                                                    |
| term.date_format                        | "mdy" or "dmy", whichever the syllabus uses                                                                                                                                                                                                                      |
| meetings[].type                       | lecture, lab or tutorial. One entry per kind of class.                                                                                                                                                                                                           |
| meetings[].days, start_time, end_time | Days are Mon to Sun, times are 24-hour HH:MM. [] or null if not stated.                                                                                                                                                                                        |
| meetings[].location                   | As written, or null                                                                                                                                                                                                                                              |
| people[].role                         | instructor, TA or coordinator. One entry per person.                                                                                                                                                                                                             |
| people[].name, email                  | As written in the syllabus, or null                                                                                                                                                                                                                              |
| people[].office, office_hours         | As written in the syllabus, or null if not given. office is usually null for TAs.                                                                                                                                                                                |
| deliverables[].name                   | The syllabus's wording for the item, such as "Midterm" or "Case Quiz 1"                                                                                                                                                                                          |
| type                                    | assignment, exam, quiz, presentation, participation, project or other                                                                                                                                                                                            |
| date_start, date_end                    | YYYY-MM-DD. The same day twice for a single date, first and last day for a range, null for both if there is no usable date. For a range or vague date ("Week 7"), copy the syllabus wording into note.                                                           |
| time                                    | A 24-hour time like "23:59", or null                                                                                                                                                                                                                             |
| weight                                  | A number as a percent (20, not "20%"). Convert fractions: 2/3 is 66.7. null if not stated, if it depends on a rule, or if it is shared with other items. Explain those cases in note.                                                                            |
| flag                                    | null, "optional", "tentative" or "recurring". If more than one applies, pick the most important and put the rest in note.                                                                                                                                        |
| note                                    | Anything about this deliverable that the other fields cannot hold, such as a vague date's wording, a weight rule ("65% if the optional quiz counts, otherwise 90%"), a group ("one of 3 case quizzes, 6% in total") or "bonus" for bonus marks. null if nothing. |
| notes (top level)                       | Anything about the course that does not fit elsewhere, or null                                                                                                                                                                                                   |

Copy the blank entry for each extra meeting, person or deliverable. If a field does not apply, leave it at the template default (null, [] or false). Never guess and never delete a field: the evaluation script expects every key to be there.

Rules for deliverables:

- **Dates:** a single date has the same day in date_start and date_end. A range has the first and last day. No usable date (TBD, not stated) has both null. Read dates day-first or month-first as the syllabus does (Maastricht's 07/03/2024 is 7 March). If the year is missing, use the term year. If neither is stated, infer it from the weekdays, set term.year_inferred to true and say so in notes.

- **Vague dates:** "Week 7" or "Week of Nov 24" is Monday to Sunday of that week (week 1 is the week of the term start date). "April 1st-5th" is those days. If the syllabus gives a window (debates assigned by lottery between Nov 18 and Dec 2), use it as a range. Copy the wording into note.

- **Weights:** a percent number. Convert fractions (2/3 = 66.7). Not stated means null, never a guess. A weight that depends on a rule ("65% or 90%") is null, with the rule in note.

- **Flag:** "optional" for items that do not have to be done (Queen's review quiz), "tentative" for a date the syllabus calls tentative, "recurring" for something that repeats (weekly responses). A recurring item is one record, from the first to the last occurrence.

- **Groups:** "3 Case Quizzes 6%" with three dates is one record per quiz, weight null, and a note such as "one of 3 case quizzes, 6% in total". This also applies when only one of several dated items is graded (Maastricht's assignments). "Best N of M" with no separate dates is one record with the total weight and a note such as "best 4 of 6".

- **Participation and attendance:** one record, no dates, weight as stated. A 5% + 5% split is one 10% record with a note.

- **Multi-stage items (proposal, draft, final):** one record per dated milestone, with the weight only on the milestone it is stated for.

- **Types:** quizzes are quiz, larger multi-stage work is project, other graded take-home work is assignment, and other is for anything else. (In section 3 a quiz block is labeled exam, because block labels use the nine classes. The gold deliverable still has type quiz.)

- **People:** course staff only. Service and help-desk contacts are left out.

- **Duplicates:** one record per deliverable, however many times it appears. Weights come from the grading section, dates from the due-date list or table. A combined weight in a schedule cell (McGill's 23%) is not a deliverable weight.

**Worked example: K30 (Queen's, LAW 183)**

The optional quiz is flagged "optional", the tentative exam date is flagged "tentative", and the exam's weight of 65% or 90% is left null with the rule in note. Participation has no dates. The instructor's name and email are replaced with placeholders in this guide.

```json
{
  "syllabus_id": "K30",
  "course": {
    "code": "LAW 183",
    "title": "Property",
    "credits": null,
    "university": "Queens"
  },
  "term": {
    "name": "Fall 2026",
    "year": 2026,
    "year_inferred": false,
    "start_date": null,
    "end_date": null,
    "date_format": "mdy"
  },
  "meetings": [
    {
      "type": "lecture",
      "days": [
        "Tue"
      ],
      "start_time": "11:30",
      "end_time": "13:00",
      "location": "Law Building 201"
    },
    {
      "type": "lecture",
      "days": [
        "Thu"
      ],
      "start_time": "11:30",
      "end_time": "13:00",
      "location": "Mac-Corry B201"
    }
  ],
  "people": [
    {
      "role": "instructor",
      "name": "Prof. Example",
      "email": "prof@example.com",
      "office": "Mac-Corry C529",
      "office_hours": "Mondays 10:00–11:00 a.m. (virtual only—Zoom link here); Wednesdays 1:00–2:00 p.m. (in office); or by appointment"
    }
  ],
  "deliverables": [
    {
      "name": "Optional Failsafe Review Quiz",
      "type": "quiz",
      "date_start": "2026-11-23",
      "date_end": "2026-11-23",
      "time": null,
      "weight": 25,
      "flag": "optional",
      "note": "Open all day. Counts only if it raises the final grade."
    },
    {
      "name": "Final Examination",
      "type": "exam",
      "date_start": "2026-12-14",
      "date_end": "2026-12-14",
      "time": "13:00",
      "weight": null,
      "flag": "tentative",
      "note": "65% if the quiz counts, otherwise 90%. Three hours."
    },
    {
      "name": "Participation",
      "type": "participation",
      "date_start": null,
      "date_end": null,
      "time": null,
      "weight": 10,
      "flag": null,
      "note": "Students sign in each class."
    }
  ],
  "notes": "Late assessments are not graded unless academic consideration is requested."
}
```

## 5. Process rules

- **Test syllabi:** label fully by hand, with no AI pre-labels.

- **Training syllabi:** AI pre-label then human correction is allowed.

- **Kappa overlap syllabi:** two people label the same syllabi independently and do not discuss until both are finished. The second labeler saves their file in labels/kappa/.

- Log every AI prompt you use in the shared prompt log.

## 6. How the date types are scored

Headline deadline recall counts only deliverables with a single date: a prediction matches when the name and date agree. Deliverables with a date range are scored separately, and a predicted date or range is correct if it falls inside or overlaps the gold range. Deliverables with no date are left out of recall, and we report how many were left out. A syllabus with no dated deliverables (Bishop's BAC121) has no recall, but it still counts for false deadlines.
