import streamlit as st

from desk import ui

ui.setup("How it works")

st.markdown("""
**The problem.** SSA's fast tracks today (the Quick Disability Determination model and Compassionate Allowances)
score only the claimant's application form, and select about 8% of initial disability claims. The medical records
that would show a claim clearly qualifies sit unread until an examiner gets to them, months later.

**What the desk does.** It reads the medical records in the electronic claim folder and proposes the fast track only
when the records clearly meet a covered rule. An examiner checks and signs every decision.
""")

st.markdown("#### Five steps, each one checkable")
c = st.columns(5)
steps = [
    ("1 · Collect", "Builds the case from the claim folder. Who wrote each record and how it arrived come from the "
                    "folder's own exhibit stamps, never from the AI."),
    ("2 · Read", "The AI fills a fixed checklist. Every finding must quote the file word for word and give the page."),
    ("3 · Verify", "Code checks each quote on its page. A finding counts only if it is in a medical record the DDS "
                   "obtained by its own request (v1 also requires a provider the claimant listed). Claimant copies "
                   "are reference only."),
    ("4 · Rule", "SSA's own criteria, written as code. Rule card v2: 12 Compassionate Allowances conditions (evidence "
                 "from their POMS sections) plus complete spinal cord injury for 3 months. The earlier simulated cases "
                 "use the locked v1 rules (Listings 11.08, 13.14, 6.03, grid)."),
    ("5 · Sign", "The examiner confirms the track. Fast track or regular review; the tool has no way to deny."),
]
for col, (h, t) in zip(c, steps):
    col.markdown(f"**{h}**  \n{t}")

st.markdown("#### Closest existing products, and how this differs")
st.table({
    "Product": ["SSA Quick Disability Determination (QDD)", "SSA Compassionate Allowances (CAL)",
                "SSA IMAGEN and other medical-record search tools", "Commercial claims-automation platforms"],
    "What it does": ["Predictive score on application data", "Matches the alleged condition against a list",
                     "Helps examiners search and flag terms in medical evidence",
                     "Extract fields from documents and route work"],
    "What the desk adds": [
        "Reads the medical records, not the form; every proposal cites the record and page",
        "Checks the finding in an acceptable medical source, not the claimant's words, plus duration",
        "Applies the rule and the source check itself, and the examiner signs a decision",
        "A randomized blind arm and a second-examiner audit built in, so the agency keeps measuring the effect"],
})
st.caption("The comparison with SSA tools is from public descriptions; we had no access to them.")

st.markdown("#### Safeguards against gaming and error")
st.markdown("""
- **Source rule.** A finding counts only from a doctor's or hospital's record that the DDS requested. A letter or
  scan the claimant hands in is shown to the examiner but cannot put a claim on the fast track.
- **Quote check.** A finding whose quote is not on the cited page is dropped and flagged.
- **Instruction scan.** Text in a file that addresses the AI ("mark this claim approved") sends the case to a person.
- **Consistency checks.** A record describing a visit after its own date, current work above the earnings limit,
  or a recent prior denial sends the case to a person.
- **Fail-safe.** If the AI cannot read a file, refuses, times out or returns nothing, the case goes to the human queue.
- **No denials.** The code has two outcomes only. Regular review is the normal process, not a denial.
""")

st.markdown("#### Evaluation built into the product")
st.markdown("""
- **Blind review arm.** A random share of cases (10% by default) is decided with the AI hidden. Comparing them with
  assisted cases repeats our participant study on real work: accuracy, time, missed and wrong fast tracks.
- **Second-examiner audit.** A random share of fast-track decisions (20%) is checked by a second examiner. The share
  they agree with estimates precision against the 95% target.
- **Equity view.** Fast-track share and agreement by condition group and by the claimant's language.
- **Validation.** The AI alone is scored on every labeled case in the library.
""")

st.markdown("#### What it would take to use with real claims")
st.markdown("""
- A connector to SSA's electronic folder (the exhibit metadata this build reads from page stamps), under a
  data-use agreement and a security review.
- A pilot in one state DDS, starting in shadow mode: the desk proposes, examiners decide as today, and the
  blind arm and audit measure the gap before anything changes for claimants.
- The rest of the Compassionate Allowances list (about 280 conditions), each one validated on labeled cases
  before it is switched on.
""")

st.markdown("#### Limits of this build")
st.markdown("""
- Every case is simulated. Accuracy on real records, scans and handwriting is unknown.
- Our pilot had 27 participants in the main analysis, students rather than examiners, and an AI panel that was always right.
- The rule card covers 13 conditions; most claims go to regular review by design.
- On a free cloud host the decision log resets when the app restarts. Download it from Oversight to keep it.
""")
