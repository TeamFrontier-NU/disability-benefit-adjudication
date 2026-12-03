import io
import re
import zipfile
from datetime import datetime

import pandas as pd
import streamlit as st

from desk import library, ui
from desk.efolder import FolderFile, _us, build_case

ui.setup("New claim folder", lead="Upload the files of one claim (PDF, text or .zip), or type a document in. "
         "With live reading on, the AI reads the new folder as soon as you create the case.")
if not ui.live_unlocked() and ui.engine.live_modes():
    with st.container(border=True):
        st.markdown("**Live reading is off.** Enter the passcode so the AI reads this new folder when you create it.")
        ui.passcode_widget("intake")

SRC = {"application": "Application (field office)", "claimant_form": "Claimant form (SSA-3368, 3373, 827)",
       "ams_record": "Medical record (doctor, hospital, clinic)", "ce_report": "Consultative exam report",
       "third_party": "Third-party letter (family, friend, advocate)"}
VIA = {"dds_request": "Requested by the DDS from the provider", "claimant": "Handed in by the claimant",
       "field_office": "Taken by the field office"}

files: list[FolderFile] = st.session_state.setdefault("intake_files", [])

tab_up, tab_type = st.tabs(["Upload files", "Type or paste a document"])
with tab_up:
    up = st.file_uploader("Claim folder files", type=["pdf", "txt", "md", "zip"], accept_multiple_files=True)
    if up and st.button("Add these files"):
        n0 = len(files)
        for f in up:
            data = f.getvalue()
            if f.name.lower().endswith(".zip"):
                try:
                    with zipfile.ZipFile(io.BytesIO(data)) as z:
                        for zi in z.infolist():
                            nm = zi.filename.split("/")[-1]
                            if nm and not nm.startswith(".") and nm.lower().endswith((".pdf", ".txt", ".md")) \
                                    and zi.file_size < 30_000_000:
                                files.append(FolderFile(nm, z.read(zi)))
                except zipfile.BadZipFile:
                    st.error(f"{f.name} is not a readable zip file.")
            elif len(data) > 30_000_000:
                st.error(f"{f.name} is larger than 30 MB; split it first.")
            else:
                files.append(FolderFile(f.name, data))
        st.success(f"Added {len(files) - n0} file(s).")
with tab_type:
    with st.form("typed", clear_on_submit=True):
        nm = st.text_input("Document title", placeholder="e.g. Riverside Nephrology clinic note")
        txt = st.text_area("Text", height=180, placeholder="Paste the record, form answers or letter here.")
        if st.form_submit_button("Add document") and txt.strip():
            safe = re.sub(r"[^A-Za-z0-9 _-]+", "", nm or "typed document").strip() or "typed document"
            files.append(FolderFile(f"{len(files) + 1:02d}_{safe}.txt", txt.encode("utf-8")))

if not files:
    st.info("No files yet.")
    st.stop()

c1, c2 = st.columns([3, 1])
c1.markdown("**Files in this folder:** " + ", ".join(f.name for f in files))
if c2.button("Start over"):
    st.session_state["intake_files"] = []
    st.rerun()

cid = "UP-" + datetime.now().strftime("%m%d-%H%M%S")
try:
    built = build_case(cid, files)
except Exception as ex:   # never crash the page on a strange file
    st.error(f"These files could not be turned into a case ({type(ex).__name__}). Remove the last file and try again.")
    st.stop()
case = built.case
for w in built.warnings:
    st.warning(w)

title = st.text_input("Claimant name (as on the application)", value=case.title if case.title != cid else "")
rows = [dict(doc_id=d.doc_id, Document=d.title, Pages=f"{min(d.pages)}-{max(d.pages)}" if d.pages else "",
             **{"Who wrote it": d.source_type, "How it arrived": d.received_via, "Provider": d.provider,
                "Latest date of service": d.doc_date}) for d in case.documents]
st.markdown("**Check the document labels.** Unstamped records default to 'handed in by the claimant'.")
edited = st.data_editor(
    pd.DataFrame(rows), hide_index=True, width="stretch", disabled=["doc_id", "Document", "Pages"],
    column_config={
        "doc_id": None,
        "Who wrote it": st.column_config.SelectboxColumn(options=list(SRC), format_func=SRC.get, required=True),
        "How it arrived": st.column_config.SelectboxColumn(options=list(VIA), format_func=VIA.get, required=True),
        "Latest date of service": st.column_config.TextColumn(help="YYYY-MM-DD"),
    })

parsed = _us(built.screen.filed) if built.screen and built.screen.filed else None
parsed_filed = parsed.isoformat() if parsed else ""
filed_in = st.text_input("Filing date with SSA (YYYY-MM-DD, from the SSA-16 or the application)", value=parsed_filed,
                         help="The protective filing date of the claim, not today's upload date. The desk records the "
                              "upload time separately.")

listed_default = ", ".join(case.listed_providers)
listed = st.text_input("Providers the DDS requested records from (comma-separated)", value=listed_default,
                       help="A record counts only if it came from one of these providers on a DDS request.")

if st.button("Create the case and send it to the AI", type="primary"):
    labels = {}
    for _, row in edited.iterrows():
        dd = str(row["Latest date of service"] or "").strip()
        if dd and not re.fullmatch(r"\d{4}-\d{2}-\d{2}", dd):
            st.error(f"{row['Document']}: write the date as YYYY-MM-DD.")
            st.stop()
        labels[row["doc_id"]] = {"source_type": row["Who wrote it"], "received_via": row["How it arrived"],
                                 "provider": str(row["Provider"] or ""), "doc_date": dd}
    filed_in = filed_in.strip()
    if filed_in and not re.fullmatch(r"\d{4}-\d{2}-\d{2}", filed_in):
        st.error("Write the filing date as YYYY-MM-DD.")
        st.stop()
    providers = [p.strip() for p in listed.split(",") if p.strip()]
    # provenance needs the provider name on the record to match the request list exactly
    for lab in labels.values():
        if lab["received_via"] == "dds_request" and lab["source_type"] in {"ams_record", "ce_report"} \
                and lab["provider"] and lab["provider"] not in providers:
            providers.append(lab["provider"])
    library.save_import(cid, title.strip() or cid, files, labels, providers, filing_date=filed_in)
    st.session_state["intake_files"] = []
    ui.refresh_library()
    if ui.live_unlocked():          # a new folder has no recording: read it live straight away
        ui.request_live(cid)
    st.session_state["case_id"] = cid
    st.switch_page("desk_views/review.py")
