# Expanded case set (Claude API generator)

Generates 300 (up to 500) synthetic initial adult disability claim files in the same format as the participant-study cases (C1-C6, T1, Q1, Q2): official SSA forms filled from a claimant profile, provider records with how each reached the agency, the DDS fast-track screen sheet, an answer key and an AI-panel suggestion. The nine study cases are the worked examples in the prompt.

| File | What it does |
|---|---|
| `rule_card_v2.md` | The rules every case is labeled by: the study's three checks (condition, source, duration), widened to 13 conditions (12 SSA Compassionate Allowances conditions, with confirming evidence from their POMS sections, plus the study's spinal cord injury rule). |
| `conditions.py` | Per condition: what confirms it, look-alikes, lay wording, age range. The 13 scenarios (6 fast-track, 7 regular-review) and the mix per condition. |
| `blueprint.py` | Seeded plan of the set: one row per case with condition, scenario, intended answer, claimant, dates, state, claim type, difficulty. 300 cases by default (13 conditions x 21: 10 yes, 11 no; + 27 non-listed); `--n 400` gives 13 x 28 + 36. |
| `prompts.py` | Generation prompt (cached system prompt with rule card v2 and the reference cases) and the blind-check prompt and JSON schema. |
| `postprocess.py` | Parses a reply into `cases/<ID>/`, writes the screen sheet, renders the PDFs with `study/materials/build_case.py`, corrects exhibit page counts, finds every quoted sentence in the PDFs (and its page), and exports the product's format to `platform-format/<id>/`. |
| `generate.py` | `pilot`, `run` (Message Batches, half price, 50 cases per batch), `collect`, `blind`, `study`, `redo`, `process`, `report`. Stops before the budget (default $38). |
| `analyze.py` | `spotcheck` (human blind review packets, 30 cases x 2 reviewers) and `report` (label agreement and kappa, AI-only accuracy, missed and wrong fast tracks, CAL/QDD screen baseline, study cases C1-C6). No API calls. |

## Label validation
Each case is labeled twice, independently:
1. **Intended label** from the blueprint, written into the case by the generator (`answer_key.json`).
2. **Blind label**: a separate Claude call sees only the rendered records and rule card v2, never the blueprint or the answer key, and decides the case (`blind_check.json`).

A case is `validated` only when the machine checks pass and the blind label agrees. Disagreements are `needs review` for a person to resolve; they are kept out of the validated set, not relabeled automatically.

## Run
```bash
pip install anthropic pymupdf pypdf reportlab pyyaml
export ANTHROPIC_API_KEY=...        # never commit it
OUT=/mnt/project-files/05-expanded-cases
python study/casegen/blueprint.py --out $OUT/blueprint.csv
python study/casegen/generate.py pilot   --out $OUT --n 10
python study/casegen/generate.py blind   --out $OUT
python study/casegen/generate.py run     --out $OUT          # remaining cases, Message Batches, stops before $38
python study/casegen/generate.py redo    --out $OUT          # cases whose machine checks failed
python study/casegen/generate.py blind   --out $OUT --batch  # blind decision on every written case
python study/casegen/generate.py study   --out $OUT          # AI-only decision on study cases C1-C6
python study/casegen/analyze.py spotcheck --out $OUT         # human review packets
python study/casegen/analyze.py report    --out $OUT         # analysis/report.md
```
## The $40 plan
| Step | Model | Estimate |
|---|---|---|
| Pilot, 10 cases (direct calls) | Claude Sonnet 5.5, effort medium | ~$1.50 |
| 290 cases, Message Batches | Claude Sonnet 5.5, effort medium | ~$20 |
| Rewrite the ~10% that fail machine checks | Claude Sonnet 5.5 | ~$2 |
| Blind decision on all cases + C1-C6 | Claude Opus 5.5, effort high | ~$12 |

Every call's tokens and cost go to `$OUT/usage.jsonl`. Before each call or batch chunk the script estimates the cost from what it has measured so far (plus 25%) and sends only what fits under `--budget`. The writer and the judge are different models, which keeps the blind label more independent of the generator.

## Limits to state in the write-up
- English only. The study's Spanish and Chinese versions are not generated (about 3x the cost).
- Concurrent SSDI/SSI cases include the SSA-16, SSA-3368-BK and SSA-827, not the SSI application (SSA-8000), as in the study.
- Rule card v2 asks for the preferred evidence of each CAL condition so every case has one clear answer; real adjudication allows more evidence routes.
- The blind check is a second model, not a human expert. Agreement shows the case is decidable from its documents under the rules; it does not replace the expert key used for the study cases.
