# Human spot check (expanded case set)

Blind human review of 30 of the 200 expanded cases, two reviewers per case, rule card v2 only.
Packets were made by `study/casegen/analyze.py spotcheck`; the case PDFs stay in the shared folder.

| File | What it is |
|---|---|
| `<Reviewer>/decisions.csv` | The filled decisions (6 reviewers x 10 cases) |
| `reference.csv` | Intended label, blind label and recorded desk AI route for the 30 cases |
| `analyze_spotcheck.py` | Checks the files and computes the agreement figures |
| `results.md` | Output of the script |

Run: `python study/spot-check/analyze_spotcheck.py` (add `--rebuild-reference` to re-read index.csv and the desk recordings).
