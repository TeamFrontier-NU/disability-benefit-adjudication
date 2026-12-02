import streamlit as st

from desk import notice, store, ui

ui.setup("Claimant notices", lead="Plain-language letter sent after the screening decision.")

ids = [e.case_id for e in ui.entries()]
cur = st.session_state.get("case_id", ids[0] if ids else None)
if not ids:
    st.stop()
cid = st.selectbox("Case", ids, index=ids.index(cur) if cur in ids else 0,
                   format_func=lambda i: f"{i} · {ui.entry(i).title}")
last = store.last_decision(cid)
lang = st.radio("Language", list(notice.LANGS), horizontal=True, format_func=notice.LANGS.get,
                index=list(notice.LANGS).index(st.session_state.get("notice_lang", last["notice_lang"] if last else "en")))
b = ui.built(cid)
n = notice.build(b.case, b.screen, b.received, last["decision"] if last else None, lang)
if not last:
    st.warning("Draft: no decision has been signed for this case.")
with st.container(border=True):
    st.markdown(notice.to_markdown(n))
st.download_button("Download the notice (text)", notice.to_markdown(n).encode("utf-8"),
                   file_name=f"notice_{cid}_{lang}.md", mime="text/markdown")
