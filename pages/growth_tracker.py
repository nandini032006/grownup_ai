"""Growth Tracker — LinearRegression height outlook with transparent guardrails."""
from __future__ import annotations

from datetime import date

import plotly.graph_objects as go
import streamlit as st

import config
from modules import authentication, growth_prediction, ui
from modules.errors import GrowAgainError


def _growth_chart(pred: dict) -> go.Figure:
    fig = go.Figure()
    records = pred["records"]
    ages = [float(r["age_years"]) for r in records]
    heights = [float(r["height_cm"]) for r in records]
    trend = pred["trend"]

    # Trend line (guardrailed velocity anchored on latest measurement)
    fig.add_trace(go.Scatter(
        x=[t["age_years"] for t in trend], y=[t["height_cm"] for t in trend],
        mode="lines", name="Trend used (guardrailed)",
        line=dict(color="#E8B54B", width=4),
        hovertemplate="Age %{x:.2f} yrs<br>Trend %{y:.1f} cm<extra></extra>",
    ))
    # Recorded measurements
    fig.add_trace(go.Scatter(
        x=ages, y=heights, mode="markers+lines", name="Logged measurements",
        marker=dict(size=11, color="#1D513A", line=dict(color="#FFFFFF", width=2)),
        line=dict(color="#9DBFA9", width=2, dash="dot"),
        hovertemplate="Age %{x:.2f} yrs<br>Height %{y:.1f} cm<extra></extra>",
    ))
    # Current anchor
    fig.add_trace(go.Scatter(
        x=[pred["anchor_age_years"]], y=[pred["anchor_height_cm"]], mode="markers", name="Latest measurement",
        marker=dict(size=15, color="#2E7D5B", symbol="circle", line=dict(color="#FFFFFF", width=3)),
        hovertemplate="Latest: age %{x:.2f}, %{y:.1f} cm<extra></extra>",
    ))
    # Forecast points
    fc = pred["predictions"]
    fig.add_trace(go.Scatter(
        x=[p["age_years"] for p in fc], y=[p["height_cm"] for p in fc], mode="markers+lines",
        name="Estimated (experimental)",
        marker=dict(size=13, color="#D99A32", symbol="diamond", line=dict(color="#FFFFFF", width=2)),
        line=dict(color="#D99A32", width=3, dash="dash"),
        text=[f"{p['label']}: {p['height_cm']:.1f} cm · {p['size_code']}" for p in fc],
        hovertemplate="%{text}<extra></extra>",
    ))
    # Annotation for each forecast, offset away from each other so the two cards never collide
    for idx, p in enumerate(fc):
        if idx == 0:
            ax, ay = -34, -32
        else:
            ax, ay = 36, -26
        fig.add_annotation(
            x=p["age_years"], y=p["height_cm"], text=f"<b>{p['height_cm']:.1f} cm</b><br>{p['size_code']}",
            showarrow=True, arrowhead=0, arrowwidth=1, arrowcolor="#D9C28A", ax=ax, ay=ay,
            xanchor="center", yanchor="bottom",
            font=dict(size=11, color="#7A5B12"),
            bgcolor="#FBF0D2", bordercolor="#EEDDA9", borderwidth=1, borderpad=4,
        )

    trend_ages = [float(t["age_years"]) for t in trend]
    trend_heights = [float(t["height_cm"]) for t in trend]
    all_ages = ages + trend_ages + [p["age_years"] for p in fc]
    all_heights = heights + trend_heights + [p["height_cm"] for p in fc]
    x_min, x_max = min(all_ages), max(all_ages)
    y_min, y_max = min(all_heights), max(all_heights)
    y_span = max(8.0, y_max - y_min)
    x_pad = max(0.2, (x_max - x_min) * 0.05)

    fig.update_layout(
        paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
        font=dict(family="Segoe UI, sans-serif", color="#3D5345", size=12),
        margin=dict(l=58, r=22, t=48, b=46), height=430,
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="left", x=0, font=dict(size=11)),
        hovermode="closest",
        xaxis=dict(title="Age (years)", gridcolor="#EFE8D9", zeroline=False, tickformat=".1f", automargin=True,
                   range=[x_min - x_pad, x_max + max(0.5, x_pad * 2.6)]),
        yaxis=dict(title="Height (cm)", gridcolor="#EFE8D9", zeroline=False, automargin=True,
                   range=[y_min - y_span * 0.08, y_max + y_span * 0.26]),
    )
    return fig


def _render_add_form(uid: int, child: dict) -> None:
    last_age = float(child["age_years"])
    last_height = float(child["height_cm"])
    with st.form("add_growth_form"):
        st.markdown("#### Log a new measurement")
        st.caption("Enter the child's age at the measurement and their height in centimetres. Logging the same age again updates that entry.")
        c1, c2, c3 = st.columns(3)
        with c1:
            age = st.number_input("Age (years)", min_value=1.0, max_value=16.0, value=min(16.0, round(last_age + 0.5, 1)), step=0.1, key="gr_age")
        with c2:
            height = st.number_input("Height (cm)", min_value=50.0, max_value=200.0, value=round(min(200.0, last_height + 2.5), 1), step=0.1, key="gr_height")
        with c3:
            measured_on = st.date_input("Date measured", value=date.today(), max_value=date.today(), key="gr_date")
        submitted = st.form_submit_button("Save measurement", type="primary", width="stretch")
    if submitted:
        try:
            growth_prediction.add_growth_record(uid, age, height, measured_on)
            ui.flash("success", f"Saved {height:g} cm at age {age:g}. The forecast and profile height are updated.")
            st.rerun()
        except GrowAgainError as exc:
            ui.flash("error", str(exc))
            st.rerun()


def render(user: dict | None) -> None:
    if user is None:
        st.session_state["page"] = "auth"
        st.rerun()
        return
    uid = int(user["id"])
    ui.page_header(
        "Growth tracker",
        "Plan the next size, not just the next week.",
        "Log height measurements over time. A LinearRegression trend with transparent 3–8 cm/year guardrails estimates height and clothing size 3 and 6 months ahead.",
    )
    if user["role"] != "parent":
        st.markdown('<div class="ga-callout warn"><span>⚙</span><div>Growth Tracker works on a parent\'s child profile. Sign in with a parent demo account to explore it.</div></div>', unsafe_allow_html=True)
        return

    child = authentication.get_child_profile(uid)
    if child is None:
        st.markdown('<div class="ga-callout warn"><span>☺</span><div><strong>No child profile yet.</strong> Add your child\'s age and height to unlock the growth forecast.</div></div>', unsafe_allow_html=True)
        if st.button("Open Child Profile  →", key="growth_go_profile", type="primary"):
            st.session_state["page"] = "profile"
            st.rerun()
        return

    try:
        pred = growth_prediction.predict_growth(int(child["id"]))
    except GrowAgainError as exc:
        ui.flash("error", str(exc))
        return

    three, six = pred["three_month"], pred["six_month"]
    ui.metrics_grid([
        {"label": "Latest height", "value": f"{pred['current_height_cm']:g} <small style='font-size:.8rem;font-family:Segoe UI,sans-serif;font-weight:700;color:#C8DCCB'>cm</small>", "sub": f"Age {pred['anchor_age_years']:g} · size band {pred['current_size']['code']}", "icon": "↗", "tone": "dark"},
        {"label": "In 3 months", "value": f"{three['height_cm']:g} <small style='font-size:.8rem;font-family:Segoe UI,sans-serif;font-weight:700;color:#C8DCCB'>cm</small>", "sub": f"+{three['delta_cm']:g} cm · est. size {three['size_code']}", "icon": "3", "tone": "green"},
        {"label": "In 6 months", "value": f"{six['height_cm']:g} <small style='font-size:.8rem;font-family:Segoe UI,sans-serif;font-weight:700;color:#C8DCCB'>cm</small>", "sub": f"+{six['delta_cm']:g} cm · est. size {six['size_code']}", "icon": "6", "tone": "gold"},
        {"label": "Growth velocity used", "value": f"{pred['slope_used_cm_per_year']:g} <small style='font-size:.8rem;font-family:Segoe UI,sans-serif;font-weight:700;color:#C8DCCB'>cm/yr</small>", "sub": ("LinearRegression estimate" if pred["method"] == "linear_regression" else "Reference fallback (fewer than 2 ages)") + (" · guardrail applied" if pred["slope_was_clamped"] else ""), "icon": "β", "tone": "peach"},
    ])

    st.markdown(
        f'<div class="ga-callout"><span>↗</span><div><strong>Estimated size path:</strong> {ui.esc(pred["size_range_text"])} — '
        f'about <b>{pred["current_size"]["code"]}</b> now, <b>{three["size_code"]}</b> around {ui.esc(ui.fmt_date(three["date"]))} and <b>{six["size_code"]}</b> around {ui.esc(ui.fmt_date(six["date"]))}.</div></div>',
        unsafe_allow_html=True,
    )

    left, right = st.columns([1.45, 0.85], gap="large")
    with left:
        with st.container(key="ga_card_growth_chart"):
            st.markdown("#### How the trend looks")
            st.caption("Logged heights (dots) and the LinearRegression trend, extended to the 3-month and 6-month forecast anchors.")
            st.plotly_chart(_growth_chart(pred), width="stretch", theme=None, config={"displayModeBar": False, "responsive": True})
    with right:
        clamp_text = "Yes — raw slope was outside the guardrail and clamped." if pred["slope_was_clamped"] else "No — within guardrails."
        raw_slope = f"{pred['slope_raw_cm_per_year']:g} cm/year" if pred["slope_raw_cm_per_year"] is not None else "Not fitted (fallback)"
        st.markdown(
            f"""
            <div class="ga-card" style="padding:20px;">
              <span class="ga-eyebrow">Model card</span>
              <h3 style="font-size:1.4rem;margin:12px 0 8px;">What the forecast actually did</h3>
              <div style="display:flex;justify-content:space-between;gap:10px;padding:7px 0;border-bottom:1px solid #EFE8D9;font-size:.84rem;"><span class="ga-muted">Method</span><b>{'LinearRegression (scikit-learn)' if pred['method'] == 'linear_regression' else 'Reference fallback'}</b></div>
              <div style="display:flex;justify-content:space-between;gap:10px;padding:7px 0;border-bottom:1px solid #EFE8D9;font-size:.84rem;"><span class="ga-muted">Distinct ages used</span><b>{pred['records_used']}</b></div>
              <div style="display:flex;justify-content:space-between;gap:10px;padding:7px 0;border-bottom:1px solid #EFE8D9;font-size:.84rem;"><span class="ga-muted">Raw fitted slope</span><b>{ui.esc(raw_slope)}</b></div>
              <div style="display:flex;justify-content:space-between;gap:10px;padding:7px 0;border-bottom:1px solid #EFE8D9;font-size:.84rem;"><span class="ga-muted">Slope used</span><b>{pred['slope_used_cm_per_year']:g} cm/year</b></div>
              <div style="display:flex;justify-content:space-between;gap:10px;padding:7px 0;border-bottom:1px solid #EFE8D9;font-size:.84rem;"><span class="ga-muted">Guardrails</span><b>3.0 – 8.0 cm/year</b></div>
              <div style="display:flex;justify-content:space-between;gap:10px;padding:7px 0;border-bottom:1px solid #EFE8D9;font-size:.84rem;"><span class="ga-muted">Clamped?</span><b>{ui.esc(clamp_text)}</b></div>
              <div style="display:flex;justify-content:space-between;gap:10px;padding:7px 0;font-size:.84rem;"><span class="ga-muted">Anchor</span><b>{pred['anchor_height_cm']:g} cm at age {pred['anchor_age_years']:g}</b></div>
              <p class="ga-caption" style="margin-top:10px;">{ui.esc(pred['method_note'])}</p>
            </div>
            """,
            unsafe_allow_html=True,
        )

    st.markdown(f'<div class="ga-disclaimer"><b>Important — experimental estimate, not medical advice.</b> {ui.esc(pred["disclaimer"])} Real growth varies with nutrition, sleep, genetics and health; clothing fit also depends on body shape and brand. Use this only as a planning prompt and talk to a paediatrician about growth concerns.</div>', unsafe_allow_html=True)

    st.markdown("<div style='height:16px'></div>", unsafe_allow_html=True)
    form_col, hist_col = st.columns([0.9, 1.1], gap="large")
    with form_col:
        with st.container(key="ga_card_growth_form"):
            _render_add_form(uid, child)
        st.caption(f"Assumed date for this forecast: {ui.fmt_date(pred['as_of'])}. Age and height are required; duplicate ages update the existing entry.")
    with hist_col:
        records = list(reversed(growth_prediction.get_growth_records(int(child["id"]))))
        with st.container(key="ga_card_growth_history"):
            st.markdown(
                f'<div style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap;"><h4 class="ga-serif" style="margin:0;color:#143D2B;">Measurement history</h4><span class="ga-chip grey">{len(records)} record(s)</span></div>'
                f'<p class="ga-caption" style="margin:6px 0 8px;">Saved in SQLite for {ui.esc(child["name"])}. Newer ages appear first.</p>',
                unsafe_allow_html=True,
            )
            if not records:
                st.caption("No measurements logged yet — the forecast currently falls back to the profile height. Add the first measurement on the left to start a trend.")
            for rec in records:
                c1, c2, c3, c4 = st.columns([0.85, 0.95, 1.05, 0.8], vertical_alignment="center")
                with c1:
                    st.markdown(f'<div style="font-size:.86rem;"><b style="color:#143D2B;">Age {rec["age_years"]:g}</b></div>', unsafe_allow_html=True)
                with c2:
                    st.markdown(f'<div style="font-size:.86rem;"><b style="color:#143D2B;">{rec["height_cm"]:g} cm</b></div>', unsafe_allow_html=True)
                with c3:
                    st.markdown(f'<div style="font-size:.8rem;" class="ga-muted">{ui.esc(rec.get("size_label") or growth_prediction.size_for_height(float(rec["height_cm"]))["code"])} · {ui.esc(ui.fmt_date(rec.get("recorded_at")))}</div>', unsafe_allow_html=True)
                with c4:
                    if st.button("Delete", key=f"gr_del_{rec['id']}", width="stretch", help="Delete this measurement from the history."):
                        try:
                            growth_prediction.delete_growth_record(uid, int(rec["id"]))
                            ui.flash("info", "Measurement deleted. The forecast was recalculated.")
                            st.rerun()
                        except GrowAgainError as exc:
                            ui.flash("error", str(exc))
                            st.rerun()
