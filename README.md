# Frontier: record-based fast-track screening for SSI/SSDI claims

Team 06 · Frontier · SEL_POL 425 · Fall 2026

**What it is.** SSA's current fast tracks (QDD and Compassionate Allowances) read only the application form and fast-track about 8% of initial disability claims. Our tool reads the **medical records**: an AI model fills a fixed checklist where every item quotes the file and gives the page, code checks every quote, and SSA's own rules decide. Claims that clearly qualify go to a **fast track**, where an examiner checks and signs. Every other claim goes to the **human queue**, with the evidence that supports approval. **The tool never denies a claim.**

> **All cases are simulated.** No real applicant data is used anywhere in this repository.

## Open the app

- **Live desk (final product):** https://ssdi-desk.streamlit.app/ (main file `platform/Desk.py`; see [`platform/DESK-README.md`](platform/DESK-README.md)).
- A free Streamlit app goes to sleep when nobody uses it. **Open the link about 10 minutes before presenting** and press "wake up" if it asks.
- The desk opens with **recorded readings** (no key, no cost). Live reading appears only when a key is set in the app's secrets, behind the passcode.
- The earlier halfway presentation app (`platform/Frontier.py`) still runs locally (below). Its pages: Overview, Case explorer, New case (live), Safeguards, Results, About and method.

## Run it on your own computer (backup if the Wi-Fi fails)

1. Download this repository (green **Code** button → **Download ZIP**) and unzip it, or use the team folder.
2. Open the `platform` folder and double-click:
   - **Mac:** `Start-Frontier.command`. The first time, macOS may block it: right-click it, choose **Open**, then **Open** again.
   - **Windows:** `Start-Frontier.bat`.
   - **Linux:** `bash Start-Frontier.command`.
3. The first run sets everything up (needs internet, about 2 minutes). After that it opens straight away, and Replay mode works with **Wi-Fi off**.

You need Python 3.10 or newer ([python.org](https://www.python.org/downloads/)). Nothing else.

## Current status (Dec 3, 2026)

| Set | What we found | What it means |
| --- | --- | --- |
| **Test set (40 cases)**, run once Dec 3 | 13/40 fast-tracked (32%, 95% CI 20-48%); 13/13 of those eligible (95% CI 77-100%); 40/40 routes match the key; 0 AI denials | All three pre-registered targets met on point estimates; precision lower bound (77%) is below 95% with only 13 fast tracks. Reader was Claude Sonnet 5.5, not the locked Gemini 3.7 Flash ([details and deviations](platform/results/TEST-SET-RESULTS.md)) |
| Stress (8 gaming cases), rerun Dec 3 with rule card v2 | 0 of 7 gaming cases fast-tracked; the honest control was fast-tracked | Same as Nov 5, now on the current version |
| Expanded set (200 cases), rule card v2 | 198/200 routes match the key; 2 missed fast tracks, 0 wrong fast tracks | Recorded Claude readings, replayed in the desk |
| Human spot check (30 expanded cases) | 60/60 human decisions match the intended label | Each reviewer decided alone (team confirmed Dec 2); [results](study/spot-check/results.md) |
| Pilot study (27 people, 81 answers, Nov 19-20) | AI arm +24.8 points accuracy (95% CI 4.6-45.0, p = 0.016); time -24.9% (p = 0.27) | Not robust: dropping answers under 15 s gives +9.7 (p = 0.51); only answers that opened the records, -4.3 (p = 0.85) |
| Calibration (10 cases), k = 1 | 10/10 routed as the key expects, in each of 3 runs (Nov 5, Gemini) | Settings locked; not evidence for the claim |
| AI denials | 0 | The code has no way to deny |

Pre-registered claim: at least 15% of claims fast-tracked, at least 95% of those eligible, 0 AI denials. The test set uses the v1 checklist it was written for (Listings 11.08, 13.14, 6.03 and the grid); rule card v2 (12 CAL conditions plus complete SCI) runs on the study and expanded cases.

The test set's answer keys are **not** in this branch; they are in the team's project files (`03-platform/data/simulated/`). The scored run is committed in `platform/results/`.

## Deploy on Streamlit Community Cloud

1. Go to [share.streamlit.io](https://share.streamlit.io), sign in with the team's GitHub account, and choose **Create app → Deploy a public app from GitHub**.
2. Repository `TeamFrontier-NU/disability-benefit-adjudication`, branch with this code, main file path **`platform/Frontier.py`**.
3. **Advanced settings:** Python 3.12. Under **Secrets**, paste (with your own values):
   ```toml
   LIVE_PASSCODE = "choose-a-passcode"
   GOOGLE_API_KEY = "your-google-cloud-key"
   ```
   Secrets stay in Streamlit; never put them in a file in the repository. Leave both out and the app still works, in Replay mode only.
4. Set a hard budget alert on the Google Cloud project first (Billing → Budgets & alerts), because Live mode spends real money (about 1¢ a case).
5. Before the first deploy, record the reader output once (next section) and commit `platform/results/reader_cache/`.

## Record the reader output for Replay mode (once)

```bash
cd platform
source .venv-app/bin/activate          # or any environment with requirements.txt installed
export GOOGLE_API_KEY=...              # never saved in a file
python scripts/build_reader_cache.py   # demo, calibration, stress + 3 attack examples; about $0.20
```

It refuses the test set. It saves one JSON file per case in `platform/results/reader_cache/`, which the app replays.

## Repository layout

| Path | What |
| --- | --- |
| `platform/Desk.py`, `platform/desk/`, `platform/desk_views/` | The final desk (live link above) |
| `platform/Frontier.py`, `platform/views/`, `platform/frontier_ui/` | The halfway presentation app |
| `platform/app.py` | The original examiner panel (still works) |
| `platform/fasttrack/` | Reader, checklist, quote check, rules and routing. **Locked** for the test run |
| `platform/data/simulated/` | 61 simulated cases (test answer keys removed) |
| `platform/data/expanded/` | 200 expanded synthetic claims (rule card v2) |
| `study/` | Participant study app, analysis, spot check, [status board](study/STATUS.md) |
| `platform/results/` | Saved batch runs (incl. the Dec 3 test and stress runs) and the recorded reader output |
| `platform/scripts/` | Batch runs, cost, stability, blind check, cache recording |
| [`CHANGELOG.md`](CHANGELOG.md) | What changed for the app |

## Team

Xinhui Zong, Yanqi Wu, Yihang Ye, Yiling Long, Yixuan Wen, Zhiying Cui. Built with AI assistance (Claude); see the team's weekly AI logs.
