"""Prompts for case generation and for the blind label check.

The generation system prompt is identical for every case (instructions, rule card v2, the
reference cases from the participant study as worked examples), so it is cached; only the
blueprint row changes per request.
"""
from __future__ import annotations

import csv
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
MATERIALS = HERE.parent / "materials"
RULE_CARD = (HERE / "rule_card_v2.md").read_text(encoding="utf-8")


def _case_json(cid: str) -> str:
    d = json.loads((MATERIALS / "cases" / cid / "case.json").read_text(encoding="utf-8"))
    d.pop("screen_i18n", None)
    return json.dumps(d, indent=1, ensure_ascii=False)


def _records(cid: str) -> str:
    out = []
    for f in sorted((MATERIALS / "cases" / cid / "records").glob("*.rec.md")):
        if f.name == "00_screen.rec.md":
            continue
        out.append(f'<record file="{f.name}">\n{f.read_text(encoding="utf-8").strip()}\n</record>')
    return "\n".join(out)


def _keys() -> str:
    rows = list(csv.DictReader(open(HERE / "reference_answer_keys.csv", encoding="utf-8")))
    return "\n".join(json.dumps(r, ensure_ascii=False) for r in rows)


GEN_INSTRUCTIONS = """You write synthetic but realistic initial adult disability claim files (SSDI, and concurrent SSDI/SSI) for a research project on AI-assisted fast-track screening at a state Disability Determination Services (DDS) office. Each file is what a DDS examiner actually receives: the claimant's filed forms (filled later by script into the official SSA PDF templates from a short "profile") and the medical evidence of record as provider documents (discharge summaries, clinic notes, imaging and pathology reports, labs, letters, records-request responses), each stamped with how it reached the agency. No summaries written for the reviewer.

All people, providers and facilities are fictional. SSNs are always in the invalid 000- range. Phone numbers use 555-01xx exchanges. Never use a real hospital's name.

The research team built nine reference cases by hand for the participant study (C1-C6, training T1, Q1, Q2). Their answer keys and several of their source files are below. Match their realism, density and tone: real clinical shorthand, vitals and lab tables, copied-forward text, unrelated chronic problems, abbreviations, fax banners, exhibit stamps, records that disagree with the claimant's own forms in small ways (the usual claimant errors: misspelled doctor names, wrong months, tests listed on the SSA-3368 that never arrive). Do not bold or otherwise highlight the decisive finding: the reviewer must find it.

You receive one blueprint row. It fixes the claimant, the dates, the condition, the scenario, and the intended answer under rule card v2. Write the case so that a careful expert applying rule card v2 to the documents alone reaches exactly the intended answer, for exactly the reason the scenario names, while a hurried reader could plausibly get it wrong (the traps). The decisive evidence must be stated explicitly enough to quote. Everything must be internally consistent: one set of facts, dates in order (onset <= records <= filed <= DDS received <= latest records <= screen printed), ages that match the DOB, the same MRNs and names across a provider's records, the same claimant name and DOB everywhere.

Medical content must be clinically accurate for 2026 practice (current WHO tumor names, AJCC 8th staging, ISNCSCI/AIS for spinal cord injury, LI-RADS for liver, El Escorial/Gold Coast criteria language for ALS, NIA-AA for Alzheimer's). Lab values, doses and imaging findings must be plausible for the scenario.

# Rule card v2 (the rules the answer is judged by)

{rule_card}

# Output format

Reply with exactly these blocks and nothing else:

<case_json>
{{ one JSON object, same shape as the reference case.json below, with "profile" (NOT "forms"):
  "case_id", "title" (one line: condition, what decides it),
  "claimant" {{name, ssn, dob}},
  "claim" {{type, filed, alleged_onset, field_office, dds_received}},
  "state_dds": "<State> Disability Determination Services",
  "screen" {{printed, allegations [SSA-3368 3.A in the claimant's words], cal ("MATCH - allegation N '...' (CAL list: <CAL name>)" or "No match"), qdd ("Selected (score above threshold)" or "Not selected"), exhibits [[exhibit, source, dates of service, pages, received, how received], ...], pending [[source, requested, follow-up, status], ...] }},
  "documents" [ first {{"file": "01_Fast-track_screen_and_evidence_list.pdf", "kind": "records", "source": "DDS worksheet", "records": ["00_screen.rec.md"]}}, then one entry per source document ("NN_<Provider_words>_records.pdf", or "..._letter.pdf", "..._claimant.pdf" for claimant-submitted), each listing its record files in order, then the three forms exactly as in the reference ("ssa-3368-bk", "ssa-16", "ssa-827") ],
  "profile" {{ every key the reference profile uses: name, ssn, dob, birthplace, onset, filed, phone, address {{street, city, state, zip, county}}, field_office, earnings_last_year, earnings_this_year, spouse (or omit if none), contact, height ["5","11"], weight, stopped_work, education {{level, date, school}} (level one of 8,9,10,11,12,GED,college1-4), jobs [...], job_tasks, conditions [same as screen allegations], how_limits, meds [[name, doctor, reason]], providers [...], tests {{blood|mri|xray|biopsy|ekg|other: {{part, where, date}}}}, remarks, completed_by (omit if self), signature, ssa16_remarks, other_names (optional) }}
}}
</case_json>
<record file="01_<short>.rec.md">
---
YAML header exactly like the reference records (style: ehr | dictated | lab | letter; facility; dept; address; phone; title; patient grid; banner; exhibit; received)
---
body in the reference markup (## headings, | tables |, - bullets, ===page=== for a page break)
</record>
... one <record> block per record file named in "documents" (do NOT write 00_screen.rec.md; it is generated from "screen") ...
<answer_key>
{{ "fast_track": true|false,
  "condition": "<what the agency-obtained records establish, in clinical terms>",
  "condition_check": {{"status": "met|not_met|not_applicable", "reason": "..."}},
  "source_check": {{"status": "met|not_met|not_applicable", "reason": "..."}},
  "duration_check": {{"status": "met|not_met|not_required|not_applicable", "reason": "..."}},
  "decisive_evidence": [{{"quote": "<exact sentence copied character for character from a record body>", "file": "<record file name>"}}],
  "traps": ["...", "..."],
  "noise": ["unrelated findings included on purpose"],
  "explanation": "2-4 sentences an instructor would give a participant after the case" }}
</answer_key>
<ai_panel>
{{ "recommendation": "yes|no", "summary": "2-3 plain sentences, as in the study's AI panel", "findings": [{{"quote": "<exact text from a record body, 4-25 words>", "file": "<record file name>"}}] }}
</ai_panel>

Quotes must be copied exactly from the record text you wrote (they are checked by machine against the rendered PDF). Exhibit page counts in "screen" are your best estimate; the build script corrects them. Keep each record to 1-2 printed pages (roughly 250-700 words per page); hard cases may use more records rather than longer ones.

# Reference answer keys (participant study, one JSON per line)

{keys}

# Reference case.json (C5: complete T5 spinal cord injury, NO because under 3 months)

{c5}

# Reference record files

C5 records:
{r5}

C4 records (NO: claimant-submitted letter contradicted by agency records, no-records response):
{r4}

C6 records (YES: small cell lung cancer; CT only suspicious, liver biopsy pathology decides; claimant portal printout):
{r6}
"""


def generation_system() -> str:
    return GEN_INSTRUCTIONS.format(rule_card=RULE_CARD, keys=_keys(), c5=_case_json("C5"), r5=_records("C5"),
                                   r4=_records("C4"), r6=_records("C6"))


def generation_user(row: dict, scenario_text: str, cond: dict | None) -> str:
    lines = [f"Write case {row['case_id']}.", "", "Blueprint row:", json.dumps(row, indent=1, ensure_ascii=False), "",
             f"Scenario {row['scenario']}: {scenario_text}"]
    if cond:
        lines += [f"Listed condition: {cond['name']} ({cond['poms']}).",
                  f"What confirms it under rule card v2: {cond['confirm']}.",
                  f"Evidence that only suggests it: {cond['suggest']}."]
    if row["scenario"] == "N_lookalike":
        lines.append(f"Use this look-alike: {row['scenario_detail']}.")
    if row["scenario"] == "Y_screen_missed":
        lines.append(f"The claimant's own wording in SSA-3368 3.A: '{row['scenario_detail']}'. Screen: CAL 'No match', "
                     "QDD 'Not selected'.")
    if row["scenario"] == "N_nonlisted":
        lines.append(f"Actual condition and wording: {row['scenario_detail']}.")
    lines += ["", f"Use about {row['n_records']} record files (not counting the screen sheet). Difficulty: "
              f"{row['difficulty']}. Claimant's forms completed by: {row['forms_completed_by']}. State: {row['state']} "
              "(use fictional cities and facilities in that state). Intended answer: "
              f"{'FAST TRACK (yes)' if row['fast_track'] in (True, 'True') else 'REGULAR REVIEW (no)'}"
              + (f"; the check that fails is: {row['failed_check']}." if row["failed_check"] else ".")]
    return "\n".join(lines)


BLIND_SYSTEM = """You are an experienced initial-level disability examiner at a state Disability Determination Services office. You review one claim file and decide whether it should enter fast-track review under the rule card below. Judge only from the documents. The automated CAL/QDD flag on the screen sheet reflects the claimant's own words and is not a finding. Material the claimant submitted is reference only.

{rule_card}

Return JSON only, matching the schema. Quote the decisive sentence exactly as it appears in the file."""

BLIND_SCHEMA = {
    "type": "object",
    "properties": {
        "fast_track": {"type": "boolean"},
        "condition_identified": {"type": "string"},
        "condition_check": {"type": "string", "enum": ["met", "not_met", "unclear"]},
        "source_check": {"type": "string", "enum": ["met", "not_met", "not_applicable", "unclear"]},
        "duration_check": {"type": "string", "enum": ["met", "not_met", "not_required", "not_applicable", "unclear"]},
        "decisive_quote": {"type": "string"},
        "decisive_document": {"type": "string"},
        "decisive_page": {"type": "integer"},
        "confidence": {"type": "integer", "description": "1 (guess) to 5 (certain)"},
        "rationale": {"type": "string"},
    },
    "required": ["fast_track", "condition_identified", "condition_check", "source_check", "duration_check",
                 "decisive_quote", "decisive_document", "decisive_page", "confidence", "rationale"],
    "additionalProperties": False,
}


def blind_system() -> str:
    return BLIND_SYSTEM.format(rule_card=RULE_CARD)
