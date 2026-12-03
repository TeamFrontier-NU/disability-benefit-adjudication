# Frontier Fast-Track Desk (final product)

An examiner desk for the first screen of initial adult SSI/SSDI disability claims, built on the same locked
pipeline (`fasttrack/`) that the evaluation tested. Team 06 · Frontier · SEL_POL 425 · Fall 2026.
**Every case in this build is simulated.**

```
Claim folder ─► Collect ─► AI reads ─► Code verifies ─► SSA rules ─► Examiner signs ─► Claimant notice
(SSA-16, 3368,  exhibit     checklist,   quote on page,   11.08, 13.14,  fast track or     EN / ES / ZH
 827, records)  stamps      quote+page   who wrote it     CAL x12, SCI   regular review
                                         and how it came                 (never a denial)
                       ▲ blind arm (10%): AI hidden until the examiner decides ── Evaluation module: experiment,
                         second-examiner audit (20% of fast tracks)              audit, equity, validation
```

## Two sections

The concept and illustrations are in the presentation slides; the product only holds what users do.

**Claims workspace** (real use, navy header)

| User | Page | What they do |
| --- | --- | --- |
| DDS examiner | **Work queue**, **Case review** | Open a claim, check the AI's quotes against the highlighted records, sign fast track or regular review |
| Intake staff | **New claim folder** | Upload PDFs or a zip, or type a document in; check who wrote each record and how it arrived |
| Claimant | **Claimant notices** | Plain-language letter in English, Spanish or Chinese, issued after the examiner signs |
| Supervisor / quality staff | **Quality review** | Second-examiner audit of fast tracks, fairness check by group, decision log and CSV export |

**Evaluation module** (testing, gray header)

| Page | What it shows |
| --- | --- |
| **Blind vs. assisted** | The built-in randomized experiment on live decisions (accuracy and time, 95% CIs) |
| **AI validation** | The AI alone on every case with a reference answer |
| **Pilot study** | The pre-launch randomized study: results, robustness, limits |
| **Study settings** | Blind share, audit share, whether reference cases enter the draw, reset |

## Run it

```bash
cd platform
pip install -r requirements.txt
streamlit run Desk.py            # http://localhost:8501
```

The old presentation app (`Frontier.py`) and examiner panel (`app.py`) still work and are unchanged.

### Demo-day changes (Dec 3)

- **Live reading is one click away.** The passcode box sits in the sidebar (no expander). A new claim folder is read
  live as soon as it is created, and Case review shows a **Read it live now** button for any uploaded folder, even in
  recorded mode. Only that case is read live, so opening other cases costs nothing. New folders use rule card v2
  (spinal cord injury and 12 CAL conditions; chronic dialysis is not on it). See Case C in `REHEARSAL-CASES.txt`.
- **Demo records.** `desk/data/demo_seed.json` (built by `scripts/build_demo_seed.py`) holds 200 decisions on the
  synthetic claims: real AI proposals and answer keys, simulated examiner decisions, times and audits. They load
  automatically on a fresh server, carry `demo=1`, are labeled DEMO on every page, never mark a case as decided,
  and can be removed or reloaded under Study settings. They are not study data.
- **Blind arm.** The work queue states the draw plainly and has an **Open a blind-review case** button (a synthetic
  claim the hash draw sent to blind review).
- **AI validation** leads with the expanded-v2 set (198/200); the study, training, calibration, stress and demo
  cases are in separate collapsed sections.
- **Queue** shows mock claimant names, the SSA filing date and, separately, when a folder was added to the desk.
- **Runnable evaluation prototype** label on every page: the log is a local database that a cloud restart resets;
  production needs a persistent database.

### AI reader

- **Recorded reading** (default): replays what the model returned earlier, through the same checks and rules.
  No key, no cost, works with Wi-Fi off. The demo, calibration and stress cases are recorded already (Gemini 3.7 Flash, Nov 5).
- **Live reading**: appears in the sidebar when a key is set (`GOOGLE_API_KEY` for Gemini 3.7 Flash, the locked
  reader of the evaluation; `ANTHROPIC_API_KEY` for Claude). If `LIVE_PASSCODE` is also set, live reading needs the passcode.
- Anything that goes wrong (no recording, no key, network down, a refusal, an unreadable file) sends the case to the
  human queue with the reason shown. The desk never shows an error page instead of a case.

### Record the study cases once (needs a key, about 10 to 30 cents)

```bash
cd platform
export GOOGLE_API_KEY=...                         # or ANTHROPIC_API_KEY=... with --reader claude
python scripts/record_desk_readings.py --reader gemini
git add results/desk_cache && git commit -m "Record desk readings"
```

It reads C1-C6, T1, Q1, Q2 (and the expanded cases if present), prints whether each route matches the expert key,
and refuses the simulated test set.

## Deploy (Streamlit Community Cloud)

New app from this repository and branch, main file **`platform/Desk.py`**, Python 3.12. Secrets (optional):
`GOOGLE_API_KEY` and/or `ANTHROPIC_API_KEY`, and `LIVE_PASSCODE`. Set a budget alert first. Open the link about
10 minutes before presenting; a free app sleeps when unused. On a free host the decision log resets when the app
restarts: download it from Quality review → Decision log.

## The built-in evaluation

- **Blind arm.** A hash of the case id and a secret salt sends 10% of new claims to blind review: the examiner
  decides with the AI hidden, then sees it. Blind vs. assisted is a running randomized experiment on accuracy
  (against a reference key where one exists), time, and fast-track share, with 95% CIs (Wilson, Newcombe, Welch on log time).
  Reference cases (study, training, simulated) are always assisted unless Settings says otherwise.
- **Audit.** 20% of signed fast tracks are drawn for a second examiner; their agreement rate estimates precision
  against the 95% target. The auditor must be a different examiner.
- **Equity.** Fast-track share and AI-examiner agreement by condition group and by the claimant's language.
- **Validation.** The AI alone on every labeled case in the library (calibration and stress cases were used to set
  the tool up, so they are not an independent test).
- **Pilot.** The participant study (sessions Nov 19-20, final export Dec 2: 27 people, 81 answers in the main analysis), from `desk/data/pilot_summary.json`, written by
  the evaluation analysis in `04-evaluation/12-final-analysis/`.

## Files

| Path | What |
| --- | --- |
| `Desk.py` | Entry point and sidebar |
| `desk_views/` | The six pages |
| `desk/efolder.py` | Builds a case from a claim folder; reads exhibit stamps and the exhibit list |
| `desk/library.py` | Case sources: study folders, simulated library, expanded set, uploads |
| `data/expanded/` | The 200 expanded synthetic claims (88 fast track, 112 regular review), copied from project files `05-expanded-cases/platform-format`. The desk shows the claimant's name, not the generator's title, and shows the reference answer only after a signed decision. Claude (claude-sonnet-5-5, rule card v2) readings for all 200 are recorded in `results/desk_cache/`; in replay mode the routes match the answer key on 198 of 200 (missed fast tracks x185 and x208, no wrong fast tracks). |
| `desk/engine.py` | Reader modes, the locked pipeline, the desk's extra checks, fail-safe routing |
| `desk/audit.py` | Random draws and the statistics |
| `desk/store.py` | SQLite decision and audit log (`data/desk.db`, not committed) |
| `desk/notice.py` | Claimant notice templates (EN / ES / ZH) |
| `scripts/record_desk_readings.py` | Record AI readings for replay |
