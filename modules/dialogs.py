"""Shared confirmation dialogs."""
from __future__ import annotations

import streamlit as st

from modules import seed, ui


@st.dialog("Reset the demo workspace?")
def reset_dialog() -> None:
    st.markdown(
        "This restores the **seeded demo database**: the five demo accounts, child profiles, growth history, "
        "168 synthetic listings, credits, notifications and exchange history.\n\n"
        "- Any accounts you registered will be removed.\n"
        "- Uploaded product photos and generated placeholders in `uploads/products/` will be deleted.\n"
        "- Chat history, requests and exchanges you made will be cleared.\n\n"
        "**This cannot be undone.**"
    )
    st.markdown(
        '<div class="ga-callout warn"><span>!</span><div>Use this between judging sessions to get a clean five-minute demo.</div></div>',
        unsafe_allow_html=True,
    )
    c1, c2 = st.columns(2)
    with c1:
        if st.button("Yes, reset everything", key="dlg_reset_confirm", type="primary", width="stretch"):
            seed.reset_demo_database()
            st.session_state["selected_product_id"] = None
            st.session_state["gb_pending"] = None
            st.session_state["marketplace_page"] = 1
            st.session_state["exchange_nav"] = "incoming"
            st.session_state["page"] = "home"
            ui.flash("success", "Demo data reset. Seeded accounts, listings, credits and exchange history are back.")
            st.rerun()
    with c2:
        if st.button("Cancel", key="dlg_reset_cancel", width="stretch"):
            st.rerun()
