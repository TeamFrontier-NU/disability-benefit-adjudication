import streamlit as st

from desk import store, ui

ui.setup("Study settings", section="evaluation",
         lead="Random draws for the built-in experiment and the audit. Past decisions keep the arm they had.")
S = ui.settings()
c1, c2 = st.columns(2)
bs = c1.slider("Blind review share", 0.0, 0.5, S["blind_share"], 0.05)
au = c2.slider("Second-examiner audit share of fast tracks", 0.0, 1.0, S["audit_share"], 0.05)
st.markdown(f"**Blind draw now:** {S['blind_share']:.0%} of new claim folders and of the 200 synthetic claims. "
            + ("Demonstration, training and earlier simulated claims are also in the draw."
               if store.get_setting("draw_reference") else
               "Demonstration, training and earlier simulated claims are **excluded** (always assisted)."))
ref = st.checkbox("Include the reference cases (study, training and simulated library) in the blind draw",
                  value=bool(store.get_setting("draw_reference")),
                  help="Off by default: those cases are used for training and validation, so they are always "
                       "shown with the AI. New claim folders and the expanded case set are always in the draw. "
                       "Turn it on, or raise the blind share, to see a blind review during a demonstration.")
if st.button("Save settings"):
    store.set_setting("blind_share", bs); store.set_setting("audit_share", au)
    store.set_setting("draw_reference", ref); st.success("Saved.")
st.subheader("Demo records")
nd = store.count_demo()
st.markdown(f"**{nd} demo decision records** are in the log. They are seeded demonstration data, not study data, "
            "and are labeled Demo on every page. They load automatically on a fresh server.")
d1, d2 = st.columns(2)
if d1.button("Remove demo records", disabled=not nd):
    store.clear_demo(); st.rerun()
if d2.button("Reload demo records", disabled=bool(nd)):
    from desk import demo_seed
    demo_seed.load(); st.rerun()
with st.expander("Clear the decision log (demo only)"):
    st.caption("Deletes every decision and audit on this server. A real deployment would not offer this.")
    if st.checkbox("I understand") and st.button("Clear"):
        store.reset_all(); st.rerun()
