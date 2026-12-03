# Progress

Newest first.

## 2026-12-03
- **Test set run, once.** The 40 pre-registered test cases ran through the locked v1 pipeline with the desk's Claude Sonnet 5.5 reader: 13/40 fast-tracked (32%), all 13 eligible (precision 95% CI 77-100%), 40/40 routes match the key, 0 AI denials, 522/522 quotes verified. Deviations: reader Claude, not the locked Gemini 3.7 Flash; OSF posting not recorded. Details in `platform/results/TEST-SET-RESULTS.md`.
- **Stress test rerun on rule card v2.** 0 of 7 gaming cases fast-tracked, honest control fast-tracked, the hidden instruction caught by the instruction scan.
- **Spot check.** The team confirmed each reviewer decided alone; the notes were identical in all 30 pairs and no timing was recorded, which the results now say.
- **Docs brought current:** README status and live desk link, this file, `study/STATUS.md`.

## 2026-12-02
- **Frontier Fast-Track Desk, the final product.** Live at https://ssdi-desk.streamlit.app/ (`platform/Desk.py`). Two sections: a claims workspace (work queue, case review, new claim folder, claimant notices in EN/ES/ZH, quality review) and an evaluation module (blind vs. assisted, AI validation, pilot study, settings). Built on the locked pipeline; the desk never denies.
- **Rule card v2.** 12 Compassionate Allowances conditions plus complete spinal cord injury; current work blocks the fast track only with earnings above SGA; the source rule counts any record the DDS requested.
- **200 expanded synthetic cases** (88 fast track, 112 regular review) from the case generator, read by Claude Sonnet 5.5 with rule card v2: 198/200 routes match the key (2 missed fast tracks, 0 wrong fast tracks).
- **Human spot check:** 30 of the expanded cases, two team reviewers each; 60/60 decisions match the intended label.
- **Pilot results** from the final Dec 2 export (27 people, 81 answers): AI arm +24.8 points accuracy (p = 0.016), not robust to dropping answers under 15 s. Robustness checks and figures in `study/analysis/final_evaluation.py`.

## 2026-11-13 to 11-20
- **Participant study.** Study web app (EN/ES/ZH, AI and no-AI arms, per-question timing, Supabase storage) at https://frontier-estimation.streamlit.app/. Realistic case files: official SSA-16, SSA-3368 and SSA-827 forms plus medical records; three cases per person. Rebuilt Nov 17-18 after the instructor's feedback. Sessions ran Nov 19-20; data check Nov 19.

## 2026-11-06 to 11-08
- Halfway presentation: "New case (live)" page, drop-files labelling, "Where we stand" page with the budget request.

## 2026-11-05
- **AI reader: Gemini 3.7 Flash on Google Cloud.** The reader moved from Claude Sonnet 5.5 to Gemini 3.7 Flash through Vertex AI. The prompt, checklist, quote check and rules are unchanged. This model is locked for the test run; other models will be a robustness check.
- **First real reader runs.** All three demo cases routed correctly. On the 10 calibration cases at k = 1, all routes were correct: 6 were fast-tracked, all correctly, all 137 quotes were verified, and the AI denied no one. None of the 7 gaming attempts in the stress set reached the fast track.
- **Limits found in review.** k = 2 can't be tested on this data. Calibration covers 8 of the 15 test categories. Stability over repeated runs is not yet checked.

## 2026-10-29
- **Realistic simulated cases.** Medical records now state the same finding in different ways, use abbreviations and mixed date formats, and include routine content around the key lines. Added near-miss cases that look eligible but aren't: a spinal cord injury under 3 months old, temporary dialysis, and sedentary limits at age 47.

## 2026-10-24
- **Prototype platform.** It covers import connectors, the AI reader with an offline baseline, quote verification, the source rule, a rule table (Listings 11.08, 13.14 and 6.03, plus the medical-vocational grid), routing, and the examiner review panel with timed decisions. It also measures the AI routing and compares human-only with human + AI.
- **Simulated data set.** 61 cases with answer keys: 3 demo, 10 calibration, 40 test, and 8 gaming attempts.
- **Safeguards against gaming.** The source rule, provenance check, consistency check and instruction scan each send a suspicious case to a human.

## Next
- Decide how to describe the pre-registration: the analysis plan was drafted (`07_prereg/`), but no OSF posting is recorded.
- More fast-track cases would be needed to show 95% precision with confidence (about 75 fast tracks with no errors).
- Run the test set with the locked Gemini reader if a key becomes available, as a robustness check.
