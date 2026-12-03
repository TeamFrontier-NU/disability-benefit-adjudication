import html
import time

import streamlit as st

from fasttrack.models import RULE_SOURCES
from desk import library, store, ui

ui.setup("Case review")

es = ui.entries()
ids = [e.case_id for e in es]
if not ids:
    st.info("No cases yet. Add a claim folder first.")
    st.stop()
cur = st.session_state.get("case_id", ids[0])
cid = st.selectbox("Case", ids, index=ids.index(cur) if cur in ids else 0,
                   format_func=lambda i: f"{i} · {ui.entry(i).title}")
st.session_state["case_id"] = cid
e = ui.entry(cid)
b = ui.built(cid)
case, screen = b.case, b.screen
arm = ui.arm(cid)
last = store.last_decision(cid)

opened = st.session_state.setdefault("opened", {})
if cid not in opened:
    opened[cid] = time.time()

# ------------------------------------------------------------------ header
h1, h2, h3, h4 = st.columns(4)
h1.markdown(f"**Claimant**  \n{html.escape(case.title)}")
h2.markdown(f"**Claim**  \n{case.claim_type}, filed "
            + (case.filing_date if library.filing_known(b) else "(date not on the forms)"))
h3.markdown(f"**Alleged onset**  \n{screen.alleged_onset if screen and screen.alleged_onset else 'see forms'}")
h4.markdown("**Review type**  \n" + ("Independent review (AI shown after you sign)" if arm == "blind"
                                     else "Assisted review"))
if screen and screen.allegations:
    st.markdown("**Alleged conditions (claimant's words, SSA-3368 3.A):** " + "; ".join(screen.allegations))

mode = ui.run_mode_for(cid)
with st.spinner("The AI is reading the claim folder now (live, 20 to 60 seconds)..." if mode != "replay"
                else "Loading the reading..."):
    r = ui.get_run(cid, mode)
if mode != "replay":
    if r.reader_ok:
        st.success(f"**Read live just now** by {r.run.read.reader or mode}: {r.run.seconds:.0f} s, about ${r.cost_usd:.3f}. "
                   "Every quote below was checked word for word against the page it cites, and the route comes from "
                   "the rule code, not from the AI.")
    else:
        st.warning("The live reading did not complete, so this case goes to an examiner unaided. "
                   + "; ".join(r.reasons[:1]))
else:
    lm = ui.live_mode_for(cid)
    fresh = e is not None and e.source == "imported"
    if not r.reader_ok or fresh:
        with st.container(border=True):
            st.markdown("**Read this claim folder live.** " + (
                "No AI reading exists for this folder yet. " if not r.reader_ok else
                "Shown: the recorded reading. ") +
                "The live reader reads the records now, every quote is checked against the cited page, and the "
                "rules route the case (about 2 to 6 cents).")
            if lm and ui.live_unlocked():
                if st.button("Read it live now", type="primary", key=f"live_{cid}"):
                    ui.request_live(cid)
                    st.rerun()
            elif lm:
                ui.passcode_widget("review")
            else:
                st.caption("No live reader for this case on this server (needs an API key; cases on rule card v2 need "
                           "the Claude key). Review it from the documents.")

hide_ai = arm == "blind" and last is None
items = r.run.read.items

# quotes to mark in the documents
marks: dict[int, list[tuple[str, str]]] = {}
if not hide_ai:
    for it in items:
        if it.verified:
            d = case.doc_for_page(it.page)
            cls = {"ok": "m-ok", "claimant": "m-cl", "bad": "m-tp"}[ui.doc_kind_class(d)]
            marks.setdefault(it.page, []).append((it.quote, cls))

left, right = st.columns([1.25, 1], gap="large")

# ------------------------------------------------------------------ documents
with left:
    st.subheader("Claim folder")
    docs = case.documents
    def dlabel(d):
        tag = ui.SOURCE_LABEL.get(d.source_type, d.source_type)
        via = ui.VIA_LABEL.get(d.received_via, d.received_via)
        return f"{d.title} · {tag}, {via} · p.{min(d.pages)}-{max(d.pages)}" if d.pages else d.title
    first_rec = next((i for i, d in enumerate(docs) if d.source_type in RULE_SOURCES), 0)
    jump = st.session_state.pop("jump_page", None)
    if jump is not None:
        first_rec = next((i for i, d in enumerate(docs) if jump in d.pages), first_rec)
    di = st.selectbox("Document", range(len(docs)), index=first_rec, format_func=lambda i: dlabel(docs[i]))
    d = docs[di]
    chips = ui.chip(ui.SOURCE_LABEL.get(d.source_type, d.source_type)) + ui.chip(
        ui.VIA_LABEL.get(d.received_via, d.received_via),
        "ok" if d.received_via == "dds_request" else ("warn" if d.received_via == "claimant" else ""))
    if d.provider:
        chips += ui.chip(d.provider)
    if d.doc_date:
        chips += ui.chip(f"latest date of service {d.doc_date}")
    st.markdown(chips, unsafe_allow_html=True)
    if not hide_ai:
        st.markdown('<div class="legend"><span><mark class="m-ok">medical record requested by the DDS</mark></span>'
                    '<span><mark class="m-cl">form filled by the claimant</mark></span>'
                    '<span><mark class="m-tp">handed in by the claimant / third party</mark></span></div>',
                    unsafe_allow_html=True)
    body = "".join(f'<span class="pg">Page {p}</span>{ui.highlight_page(t, marks.get(p, []))}'
                   for p, t in sorted(d.pages.items()))
    st.markdown(f'<div class="doc">{body}</div>', unsafe_allow_html=True)

# ------------------------------------------------------------------ AI panel
FIELDS_FOR = {
    "11.08": ["sci_complete_loss_of_function", "sci_disorganized_motor_two_extremities",
              "extreme_limitation_standing_balance_or_arms", "injury_or_onset_date"],
    "13.14": ["lung_cancer_histology", "lung_cancer_extent"],
    "6.03": ["chronic_dialysis"],
    "grid": ["age_at_filing", "rfc_exertional_level", "education_level", "past_work_skill", "expected_duration_months"],
    "12.x": ["mental_disorder"],
}


def quote_html(it):
    d = case.doc_for_page(it.page)
    cls = "ok" if it.counts_for_rules else ("claimant" if it.verified else "bad")
    status = ("counts" if it.counts_for_rules else (it.drop_reason or "does not count")) if it.verified \
        else "quote not found on that page: dropped"
    return (f'<div class="quote {cls}">“{html.escape(it.quote[:240])}”<br>'
            f'<small>p.{it.page} · {html.escape(d.title if d else "?")} · <b>{html.escape(status)}</b></small></div>')


with right:
    st.subheader("AI reading")
    if hide_ai:
        st.info("**Independent review.** This case was drawn at random for review without the AI. "
                "The AI reading appears after you sign.")
    else:
        sub = "; ".join(r.reasons[:3])
        ui.route_box(r.route, sub)
        if not r.reader_ok:
            st.caption("No AI findings. Decide from the documents.")
        relevant = [] if not r.reader_ok else [x for x in r.run.routing.rule_results
                    if x.met or any(c["met"] for c in x.criteria) or x.path == r.run.routing.path]
        others = [] if not r.reader_ok else [x for x in r.run.routing.rule_results if x not in relevant]
        for rr in relevant:
            with st.container(border=True):
                st.markdown(f"**{rr.label}** " + (ui.chip("met", "ok") if rr.met else ui.chip("not met", "no")),
                            unsafe_allow_html=True)
                st.caption(ui.RULE_PLAIN.get(rr.path, "") if rr.path in ui.RULE_PLAIN else "")
                for c in rr.criteria:
                    st.markdown(f'<div class="crit">{"✅" if c["met"] else "⬜"} {html.escape(c["name"])}</div>',
                                unsafe_allow_html=True)
                its = [i for i in items if i.field in FIELDS_FOR.get(rr.path, []) or i.field.startswith(rr.path + ".")
                       or (i.field in {"lookalike", "contradiction"} and i.value.lower().startswith(rr.path))]
                if its:
                    with st.expander(f"Quotes behind this rule ({len(its)})", expanded=rr.met):
                        st.markdown("".join(quote_html(i) for i in its), unsafe_allow_html=True)
                if rr.note:
                    st.caption(rr.note)
        if others:
            st.caption("Rules with no supporting finding: " + ", ".join(x.label for x in others))
        if r.reader_ok and not relevant:
            st.caption("No finding for any condition on the rule card.")

        cannot = [i for i in items if i.verified and not i.counts_for_rules and i.field not in
                  {"visit_date", "diagnosis", "alleged_onset_date"}]
        if cannot:
            with st.expander(f"Findings that cannot count ({len(cannot)}): claimant statements and unconfirmed records"):
                st.markdown("".join(quote_html(i) for i in cannot), unsafe_allow_html=True)
        dropped = [i for i in items if not i.verified]
        ver = sum(i.verified for i in items)
        if items:
            st.caption(f"Quote check: {ver} of {len(items)} quotes found word for word on the cited page"
                       + (f"; {len(dropped)} dropped." if dropped else "."))
        if dropped:
            with st.expander("Dropped quotes"):
                st.markdown("".join(quote_html(i) for i in dropped), unsafe_allow_html=True)

        if r.timeline:
            with st.expander("Timeline (for the duration rule)", expanded=r.run.routing.path in {"11.08", "sci"}):
                for t in r.timeline:
                    st.markdown(f"- **{t['date']:%m/%d/%Y}** · {html.escape(t['label'])}"
                                + (f" (p.{t['page']})" if t.get("page") else ""))

        flags = r.run.routing.flags
        if flags or r.notes:
            st.markdown("**Checks and flags**")
            for f in flags:
                lvl = "block" if f["type"] in {"step1", "instruction", "consistency", "repeat_filing"} else "warn"
                ui.note_box(type("N", (), dict(level=lvl, title=f["type"].replace("_", " ").capitalize(),
                                               detail=f["detail"] + (f" (p.{f['page']})" if f.get("page") else "")))())
            for n in r.notes:
                ui.note_box(n)
        ev = r.run.read.evidence_for_approval
        if ev:
            with st.expander(f"Evidence that supports the claimant ({len(ev)})"):
                for x in ev:
                    st.markdown(f'<div class="quote {"ok" if x.get("verified") else "bad"}">“{html.escape(x["quote"][:240])}”'
                                f'<br><small>p.{x["page"]} · {html.escape(x.get("why", ""))}</small></div>',
                                unsafe_allow_html=True)
        miss = [m for m in r.run.read.missing_evidence if not m.startswith("Reader failed")]
        if miss:
            with st.expander(f"Records an examiner may request ({len(miss)})"):
                for m in miss:
                    st.markdown(f"- {m}")
        st.caption(f"Reader: {r.run.read.reader or 'none'}")

# ------------------------------------------------------------------ decision
st.divider()
st.subheader("Decision")
if last:
    word = "Fast track" if last["decision"] == "fast_track" else "Regular review"
    st.success(f"Signed by {last['examiner']} on {last['ts'][:16].replace('T', ' ')} UTC: **{word}** "
               f"({last['seconds']:.0f} s, {last['arm']} review).")
    agree = (last["decision"] == "fast_track") == (last["ai_route"] == "fast_track")
    if last["arm"] == "blind":
        st.info(f"The AI proposed **{'fast track' if last['ai_route'] == 'fast_track' else 'regular review'}**: "
                + ("you agreed." if agree else "you decided differently. Both answers are kept for the audit."))
    if e and e.reference and e.source in ("expanded", "simulated"):
        ref_ft = bool(e.reference.get("fast_track"))
        with st.expander("Reference answer for this simulated case", expanded=False):
            st.markdown(f"**{'Fast track' if ref_ft else 'Regular review'}**"
                        + (" (matches your decision)" if ref_ft == (last["decision"] == "fast_track") else " (differs from your decision)"))
            for k in ("basis",):
                if e.reference.get(k):
                    st.markdown(html.escape(str(e.reference[k])))
            summ = library.case_summary(cid) if e.source == "expanded" else ""
            if summ:
                st.caption(f"What this case was built to test: {summ}")
    c1, c2 = st.columns(2)
    if c1.button("Write the claimant notice", type="primary"):
        st.switch_page("desk_views/notice.py")
    if c2.button("Next case"):
        decided = {x["case_id"] for x in store.decisions(include_demo=False)}
        nxt = next((x.case_id for x in es if x.case_id not in decided and x.source == e.source), None)
        if nxt:
            st.session_state["case_id"] = nxt
            st.rerun()
        else:
            st.switch_page("desk_views/queue.py")
    st.stop()

st.caption("Regular review is not a denial.")
ai_ft = r.route == "fast_track"
with st.form("decide"):
    choice = st.radio("Track", ["fast_track", "regular_review"],
                      format_func=lambda x: "Fast track: the records clearly meet a covered rule" if x == "fast_track"
                      else "Regular review: full development by an examiner", horizontal=False, index=None)
    reason = st.text_area("Basis (required when you differ from the AI, optional otherwise)",
                          placeholder="e.g. complete loss of function is in the DDS-requested rehab note, p.9; "
                                      "duration 5 months")
    lang = st.selectbox("Claimant's preferred language for the notice", list(["en", "es", "zh"]),
                        format_func={"en": "English", "es": "Spanish", "zh": "Chinese"}.get)
    go = st.form_submit_button("Sign decision", type="primary")
if go:
    differs = choice is not None and ((choice == "fast_track") != ai_ft) and not hide_ai
    if not ui.examiner():
        st.error("Enter your examiner ID under \"Signed in as\" in the sidebar first.")
    elif choice is None:
        st.error("Choose a track.")
    elif differs and not reason.strip():
        st.error("You differ from the AI's proposal: write the basis in one line.")
    else:
        secs = time.time() - opened.get(cid, time.time())
        ref = e.reference.get("fast_track") if e and e.reference else None
        store.add_decision(case_id=cid, examiner=ui.examiner(), arm=arm, ai_route=r.route if r.reader_ok else "not_read",
                           decision=choice, reason=reason.strip(), seconds=round(secs, 1), ai_mode=r.mode,
                           ref_fast_track=None if ref is None else int(bool(ref)),
                           condition_group=library.condition_group(case, e.reference if e else None, items),
                           notice_lang=lang)
        st.session_state["notice_lang"] = lang
        st.rerun()
