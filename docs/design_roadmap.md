# SAM: next steps (design only)

These extensions are **not built**. This document explains what each one would do, how we would build it, and why it is worth it. Effort and impact are the team's judgement, not measurements.

![Where each extension plugs into SAM](figures/roadmap_pipeline.png)

## Summary

| Extension | What it gives students | Plugs in at | Course link | Impact | Effort |
|---|---|---|---|---|---|
| Confidence-based review | Check only the few items the system is unsure of | Validate & normalize → Review & fix | Evaluation (recall-first) | High | Low |
| "Ask your syllabus" Q&A | Answers to policy questions, quoted from the syllabus | Parsed blocks → app | Module 7: RAG | High | Medium |
| Layout-aware parsing | Correct extraction from tables and multi-column PDFs | Parse into blocks | Beyond the course | High | High |
| Workload planner | When to start each deliverable, not just when it is due | SAM app (crunch weeks) | Builds on the crunch analysis | Medium | Low |
| LoRA fine-tuned extractor | Cheaper, local, more consistent extraction | Field extraction (replaces/assists A3) | Module 7: fine-tuning | Medium | High |

![Impact vs effort](figures/roadmap_grid.png)

---

## 1. Confidence-based review (quick win)

**Problem.** A missed deadline is the costliest error, so students currently have to double-check every extracted item. That cancels much of the time SAM saves.

**How we would build it.** Give every extracted field a confidence score from signals we already produce:
- the block classifier's predicted probability for the block the field came from;
- validation results (date not in the term, weights not summing to 100%, a "Week N" that could not be resolved);
- agreement between approaches (e.g. A1 rules and A3 LLM find the same date → high confidence; they disagree → low).

Low-confidence fields are highlighted in the existing **Review & fix** screen, so the student checks 3 items instead of 30.

**How we would measure it.** Of the items flagged, how many were actually wrong (precision), and how many of the real errors were flagged (recall). The goal is a short list that still catches nearly every missed deadline.

**Why it is a quick win.** The Review & fix screen and the validation rules already exist in the demo; this adds the scoring and the highlighting.

## 2. "Ask your syllabus" Q&A (big bet)

**Problem.** Students constantly ask questions the syllabus already answers ("Can I miss a tutorial?", "Is the late penalty per day?"), but finding the passage in a 20-page PDF is slow.

**How we would build it.** Retrieval-augmented generation (Module 7):
1. Index the parsed blocks of each syllabus (TF-IDF, or sentence embeddings in a FAISS index).
2. For a question, retrieve the top few blocks.
3. An LLM answers **only from those blocks** and quotes the passage, so students can check it.

**How we would measure it.** On a set of question–answer pairs written from our gold syllabi: answer accuracy, and whether the cited passage actually supports the answer. Refusing to answer when the syllabus is silent counts as correct.

**Why it matters.** It turns SAM from a calendar into an assistant for the whole syllabus, and it reuses the parsing and blocks we already build.

## 3. Layout-aware parsing (big bet)

**Problem.** Tables and multi-column layouts are our main error source: text extraction reads them in the wrong order. INSY684's grading table, for example, comes out jumbled, and its weights had to be matched by hand.

**How we would build it.** Detect tables before extracting text, and keep each table row together as one block with its cells in order. For complex pages, use a layout-aware document model that reads text together with its position on the page (beyond the course material).

**How we would measure it.** Field-level F1 and deadline recall on table-heavy syllabi, before vs after, using the error breakdown by format from our evaluation.

**Why it is a big bet.** It fixes the root cause of many errors, but document-layout models are a substantial piece of work.

## 4. Workload planner (easy add-on)

**Problem.** The crunch-week view shows *when* work piles up (e.g. the week of Nov 30: 4 deadlines, 140% of course weight across 3 courses), but not what to do about it.

**How we would build it.** Work backwards from each deadline, using its weight as a rough proxy for effort, and suggest start dates that spread work into quieter weeks: "Start the INSY684 project by Nov 16." Students could adjust the effort estimates, and the plan would update.

**How we would measure it.** A small user test: does the plan reduce the peak weekly load students plan for, and do they find the suggested start dates reasonable?

**Why it is easy.** It only uses data SAM already has (dates and weights) and logic on top of the crunch-week analysis.

## 5. LoRA fine-tuned extractor (long-term play)

**Problem.** Our best approach (A3) depends on a large, general-purpose LLM: every syllabus costs an API call, depends on an outside service, and sends the syllabus text to that provider.

**How we would build it.** Fine-tune a small open model with LoRA (Module 7) to output our course JSON directly, trained on:
- our gold records, and
- every correction students make in **Review & fix**, which become new training examples.

The more SAM is used, the more training data it collects, and the better the model gets.

**How we would measure it.** Deadline recall and field-level F1 against A3 on the same held-out test set, plus cost and time per syllabus.

**Why it is long-term.** With about 20 gold records today, a fine-tuned model would probably not beat prompting yet. It becomes worthwhile once corrections accumulate. It is an improvement on the pipeline we built, not a replacement for it.

---

## Suggested order

1. **Confidence-based review**: biggest benefit for the least work, and it starts collecting corrections.
2. **Workload planner**: small, and makes the crunch-week finding actionable.
3. **"Ask your syllabus" Q&A**: reuses our blocks; strongest link to Module 7.
4. **Layout-aware parsing**: tackles the main error source once the rest is in place.
5. **LoRA**: when enough corrections have been collected to train on.
