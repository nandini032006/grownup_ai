"""Child Profile & parent account settings."""
from __future__ import annotations

import streamlit as st

import config
from modules import authentication, growth_prediction, ui
from modules.errors import GrowAgainError


def _render_size_guide(current_code: str | None) -> None:
    rows = "".join(
        f'<tr style="{"background:#F1F7EF;" if s["code"] == current_code else ""}">'
        f'<td><b>{s["code"]}</b>{" " + ui.chip("current band", "green") if s["code"] == current_code else ""}</td>'
        f'<td>{s["age_min"]}–{s["age_max"]} yrs</td><td>{s["height_min"]}–{s["height_max"]} cm</td>'
        f'<td>{s["chest_min"]}–{s["chest_max"]} cm</td><td>{s["waist_min"]}–{s["waist_max"]} cm</td><td>{s["foot_min"]}–{s["foot_max"]} cm</td></tr>'
        for s in config.SIZE_CHART
    )
    st.markdown(
        f'<div class="ga-table-wrap"><table class="ga-table"><thead><tr><th>Size band</th><th>Age</th><th>Height</th><th>Chest</th><th>Waist</th><th>Foot length</th></tr></thead><tbody>{rows}</tbody></table></div>'
        '<p class="ga-caption" style="margin-top:6px;">Illustrative demo size chart used for fit checks and growth-size labels — not an official or clinical standard.</p>',
        unsafe_allow_html=True,
    )


def render(user: dict | None) -> None:
    if user is None:
        st.session_state["page"] = "auth"
        st.rerun()
        return
    if user["role"] != "parent":
        st.markdown('<div class="ga-callout warn"><span>⚙</span><div>Child profiles belong to parent accounts. Sign in as a parent to view or edit this page.</div></div>', unsafe_allow_html=True)
        return

    uid = int(user["id"])
    parent = authentication.get_user(uid)
    child = authentication.get_child_profile(uid)

    ui.page_header(
        "Child profile",
        "Better measurements, better matches.",
        "GrowBuddy and the hybrid recommender read this profile to score height, chest, waist and foot fit. Keeping it current is the single biggest upgrade to recommendation quality.",
    )

    left, right = st.columns([1.08, 0.92], gap="large")
    with left:
        st.markdown("#### Child details")
        if child:
            current_size = growth_prediction.size_for_height(float(child["height_cm"]))["code"]
            st.markdown(
                f'<div class="ga-callout" style="margin-bottom:10px;"><span>☺</span><div><strong>{ui.esc(child["name"])}</strong> · {child["age_years"]:g} years · {child["height_cm"]:g} cm · current size band <b>{current_size}</b>. '
                f'Last updated {ui.esc(ui.fmt_date(child.get("updated_at")))}.</div></div>',
                unsafe_allow_html=True,
            )
            has_extra = any(child.get(k) is not None for k in ("chest_cm", "waist_cm", "foot_length_cm"))
            default_name = child["name"]
            default_age = float(child["age_years"])
            default_height = float(child["height_cm"])
            default_chest = float(child["chest_cm"]) if child.get("chest_cm") is not None else 58.0
            default_waist = float(child["waist_cm"]) if child.get("waist_cm") is not None else 55.0
            default_foot = float(child["foot_length_cm"]) if child.get("foot_length_cm") is not None else 18.0
        else:
            current_size = None
            has_extra = True
            default_name, default_age, default_height = "", 6.0, 116.0
            default_chest, default_waist, default_foot = 58.0, 55.0, 18.0

        c1, c2 = st.columns(2)
        with c1:
            child_name = st.text_input("Child's name *", value=default_name, key="pf_child_name", max_chars=60)
            child_age = st.number_input("Age (years) *", min_value=1.0, max_value=16.0, value=default_age, step=0.1, key="pf_child_age")
        with c2:
            child_height = st.number_input("Height (cm) *", min_value=50.0, max_value=200.0, value=default_height, step=0.1, key="pf_child_height")
            st.markdown("<div style='height:28px'></div>", unsafe_allow_html=True)
            st.caption("Measure height barefoot, standing straight against a wall.")

        include_extra = st.toggle("Include chest, waist and foot measurements", value=has_extra, key="pf_include_extra",
                                  help="Optional, but they let the recommender judge clothing fit beyond height and age.")
        chest = waist = foot = None
        if include_extra:
            e1, e2, e3 = st.columns(3)
            with e1:
                chest = st.number_input("Chest (cm)", min_value=25.0, max_value=140.0, value=default_chest, step=0.5, key="pf_child_chest")
            with e2:
                waist = st.number_input("Waist (cm)", min_value=25.0, max_value=140.0, value=default_waist, step=0.5, key="pf_child_waist")
            with e3:
                foot = st.number_input("Foot length (cm)", min_value=8.0, max_value=32.0, value=default_foot, step=0.1, key="pf_child_foot")
            st.caption("Chest at the fullest point; waist at the natural waistline; foot length from heel to longest toe.")
        else:
            st.caption("Without these, clothing fit relies mostly on height and age ranges, and footwear cannot check foot length precisely.")

        if st.button("Save child profile  →", key="pf_save_child", type="primary", width="stretch"):
            try:
                authentication.save_child_profile(uid, child_name, child_age, child_height, chest, waist, foot)
                ui.flash("success", f"Saved {child_name.strip()}'s profile. GrowBuddy and the recommender will use the new measurements immediately.")
                st.rerun()
            except GrowAgainError as exc:
                ui.flash("error", str(exc))
                st.rerun()

        if child:
            st.caption("Changing height here updates the profile. For a trend-based growth forecast, log measurements over time in Growth Tracker — historical points stay untouched.")

    with right:
        st.markdown("#### Parent account")
        with st.form("parent_profile_form"):
            p_name = st.text_input("Full name", value=parent["name"], key="pf_parent_name", max_chars=80)
            loc_index = config.HYDERABAD_LOCATIONS.index(parent["location"]) if parent.get("location") in config.HYDERABAD_LOCATIONS else len(config.HYDERABAD_LOCATIONS) - 1
            p_location = st.selectbox("Area in Hyderabad", config.HYDERABAD_LOCATIONS, index=loc_index, key="pf_parent_location")
            st.text_input("Email (sign-in ID)", value=parent["email"], disabled=True, key="pf_parent_email")
            saved = st.form_submit_button("Update account", type="primary", width="stretch")
        if saved:
            try:
                authentication.update_parent_profile(uid, p_name, p_location)
                ui.flash("success", "Parent account updated.")
                st.rerun()
            except GrowAgainError as exc:
                ui.flash("error", str(exc))
                st.rerun()

        st.markdown(
            f'<div class="ga-insight"><h4>Profile completeness</h4>'
            f'<p>{"✓ Name, age, height and body measurements are on file." if child and has_extra else "◐ Basic profile on file — add optional measurements for sharper clothing and footwear fit." if child else "○ No child profile yet."}</p>'
            f'<p>Member since {ui.esc(ui.fmt_date(parent.get("created_at")))} · Sign-in ID {ui.esc(parent["email"])}.</p></div>',
            unsafe_allow_html=True,
        )
        b1, b2 = st.columns(2)
        with b1:
            if st.button("Growth Tracker  →", key="pf_go_growth", width="stretch"):
                st.session_state["page"] = "growth"
                st.rerun()
        with b2:
            if st.button("Ask GrowBuddy", key="pf_go_gb", width="stretch"):
                st.session_state["page"] = "growbuddy"
                st.rerun()

    st.markdown("<div style='height:14px'></div>", unsafe_allow_html=True)
    with st.expander("Illustrative size chart used by GrowAgain", expanded=False):
        _render_size_guide(current_size)
