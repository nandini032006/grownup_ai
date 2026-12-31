"""Sustainability Impact Dashboard — actual counts vs clearly labelled estimates."""
from __future__ import annotations

import plotly.graph_objects as go
import streamlit as st

import config
from modules import analytics, credits, exchange, ui

CHART_FONT = dict(family="Segoe UI, sans-serif", color="#3D5345", size=12)


def _category_chart(rows: list[dict]) -> go.Figure:
    categories = [r["category"] for r in rows]
    values = [r["exchanges"] for r in rows]
    order = sorted(range(len(values)), key=lambda i: values[i])  # ascending for horizontal bar (bottom-up)
    fig = go.Figure(go.Bar(
        x=[values[i] for i in order], y=[categories[i] for i in order], orientation="h",
        marker=dict(
            color=[values[i] for i in order],
            colorscale=[[0, "#DDEBDD"], [1, "#2E7D5B"]], showscale=False,
            cornerradius=8,
        ),
        text=[values[i] for i in order], textposition="outside", cliponaxis=False,
        hovertemplate="%{y}: %{x} completed exchange(s)<extra></extra>",
    ))
    fig.update_layout(
        paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)", font=CHART_FONT,
        margin=dict(l=96, r=30, t=12, b=44), height=340, showlegend=False,
        xaxis=dict(gridcolor="#EFE8D9", zeroline=False, title="Completed exchanges", dtick=1 if max(values or [1]) <= 6 else None),
        yaxis=dict(tickfont=dict(size=12), automargin=True),
    )
    return fig


def _trend_chart(rows: list[dict]) -> go.Figure:
    labels = [r["short_label"] for r in rows]
    values = [r["exchanges"] for r in rows]
    full_labels = [r["label"] for r in rows]
    fig = go.Figure()
    fig.add_trace(go.Scatter(
        x=labels, y=values, mode="lines+markers+text", text=[str(v) for v in values], textposition="top center",
        textfont=dict(color="#143D2B", size=12, family="Segoe UI"), cliponaxis=False,
        line=dict(color="#2E7D5B", width=4, shape="spline"), marker=dict(size=11, color="#E8B54B", line=dict(color="#143D2B", width=2)),
        fill="tozeroy", fillcolor="rgba(46, 125, 91, 0.10)", name="Completed exchanges",
        customdata=full_labels, hovertemplate="%{customdata}: %{y} completed exchange(s)<extra></extra>",
    ))
    fig.update_layout(
        paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)", font=CHART_FONT,
        margin=dict(l=80, r=34, t=34, b=36), height=340, showlegend=False,
        xaxis=dict(showgrid=False, tickfont=dict(size=12), automargin=True),
        yaxis=dict(gridcolor="#EFE8D9", zeroline=False, rangemode="tozero", title="Completed exchanges", dtick=1 if max(values or [1]) <= 5 else None, automargin=True),
    )
    return fig


def render(user: dict | None) -> None:
    if user is None:
        st.session_state["page"] = "auth"
        st.rerun()
        return
    summary = analytics.get_impact_summary()
    cat_rows = analytics.get_category_exchange_counts()
    months = analytics.get_monthly_exchange_trend(6)

    ui.page_header(
        "Impact dashboard",
        "Measure what moved. Label what's estimated.",
        "A transparent ledger of circular activity in this demo workspace. Counted facts and illustrative estimates are shown separately — no inflated claims.",
    )

    st.markdown(
        f'<div class="ga-callout" style="margin-bottom:12px;"><span>▤</span><div><strong>Data vintage:</strong> {ui.esc(ui.fmt_date(summary["as_of"]))} · '
        f'{summary["total_parents"]} demo parents + 1 admin · {summary["total_contributed_items"]} accepted or reviewable contributions, of which {summary["pending_review_items"]} still await admin review. '
        'All listings are synthetic demo data.</div></div>',
        unsafe_allow_html=True,
    )

    # ---- Actuals ------------------------------------------------------------
    st.markdown('<span class="ga-eyebrow">Actual · counted from database rows</span>', unsafe_allow_html=True)
    ui.metrics_grid([
        {"label": "Successful exchanges", "value": str(summary["successful_exchanges"]), "sub": f"{summary['credit_exchanges']} credit exchanges · {summary['donations_completed']} free donations", "icon": "⇄", "tone": "dark"},
        {"label": "Items contributed", "value": str(summary["total_contributed_items"]), "sub": f"{summary['available_items']} available now · {summary['pending_review_items']} pending review", "icon": "▦", "tone": "green"},
        {"label": "Credits circulated", "value": str(summary["credits_circulated"]), "sub": "Moved from receivers to contributors on confirmed exchanges", "icon": "◉", "tone": "gold"},
        {"label": "Community size", "value": str(summary["total_parents"]), "sub": f"Demo parent accounts (+ 1 admin) across {len(config.HYDERABAD_LOCATIONS) - 1} Hyderabad areas", "icon": "☺", "tone": ""},
    ])

    # ---- Estimates ----------------------------------------------------------
    st.markdown('<span class="ga-eyebrow gold">Estimate · derived from documented assumptions</span>', unsafe_allow_html=True)
    ui.metrics_grid([
        {"label": "Estimated value kept in use", "value": ui.inr(summary["estimated_money_saved_inr"]), "sub": "Sum of original prices of exchanged items from synthetic data — a proxy, not a verified saving", "icon": "₹", "tone": "peach"},
        {"label": "Estimated textile waste avoided", "value": f"{summary['estimated_waste_avoided_kg']:g} kg", "sub": "Completed exchanges × illustrative per-category weights (0.18–0.60 kg per item)", "icon": "♻", "tone": "peach"},
    ])

    st.markdown("<div style='height:12px'></div>", unsafe_allow_html=True)
    left, right = st.columns([1.1, 0.9], gap="large")
    with left:
        with st.container(key="ga_insight_dash_category"):
            st.markdown(
                '<div class="ga-insight-head"><h4>Completed exchanges by category</h4>'
                '<p>Actual counts from completed exchange requests. Categories with zero exchanges are shown at the bottom.</p></div>',
                unsafe_allow_html=True,
            )
            st.plotly_chart(_category_chart(cat_rows), width="stretch", theme=None, config={"displayModeBar": False})
    with right:
        with st.container(key="ga_insight_dash_trend"):
            st.markdown(
                '<div class="ga-insight-head"><h4>Monthly exchange trend · last 6 months</h4>'
                '<p>When completed exchanges happened. The six calendar months ending with the latest exchange month are shown, including months with zero completed exchanges.</p></div>',
                unsafe_allow_html=True,
            )
            st.plotly_chart(_trend_chart(months), width="stretch", theme=None, config={"displayModeBar": False})

    # ---- Personal snapshot for parents --------------------------------------
    if user["role"] == "parent":
        uid = int(user["id"])
        wallet = credits.get_wallet_summary(uid)
        own = exchange.list_my_products(uid)
        passed_on = sum(1 for p in own if p["status"] == "Exchanged")
        incoming = exchange.get_requests_for_owner(uid, statuses=("Completed",))
        received = len(exchange.get_requests_for_requester(uid, statuses=("Completed",)))
        st.markdown(
            f"""
            <div class="ga-card" style="margin-top:16px;">
              <span class="ga-eyebrow">Your contribution</span>
              <h3 style="font-size:1.45rem;margin:12px 0 10px;">{ui.esc(user['name'].split()[0])}'s circular wardrobe so far</h3>
              <div class="ga-grid-4">
                <div class="ga-stat-tile"><div class="ga-stat-value">{passed_on}</div><div class="ga-stat-label">Items passed on</div><div class="ga-stat-note">Exchanged listings you contributed</div></div>
                <div class="ga-stat-tile"><div class="ga-stat-value">{received}</div><div class="ga-stat-label">Items received</div><div class="ga-stat-note">Completed requests where you were the receiver</div></div>
                <div class="ga-stat-tile"><div class="ga-stat-value">{wallet['earned_credits']}</div><div class="ga-stat-label">Credits earned</div><div class="ga-stat-note">From confirmed exchanges</div></div>
                <div class="ga-stat-tile"><div class="ga-stat-value">{len(own)}</div><div class="ga-stat-label">Total contributions</div><div class="ga-stat-note">All statuses, including pending review</div></div>
              </div>
            </div>
            """,
            unsafe_allow_html=True,
        )
        c1, c2 = st.columns([1.25, 1.05])
        with c1:
            if st.button("Open my Credit Wallet  →", key="dash_wallet", type="primary", width="stretch"):
                st.session_state["page"] = "wallet"
                st.rerun()
        with c2:
            if st.button("Contribute an item  →", key="dash_upload", width="stretch"):
                st.session_state["page"] = "upload"
                st.rerun()
    else:
        c1, c2 = st.columns([1.25, 1.05])
        with c1:
            if st.button("Open Admin Panel  →", key="dash_admin", type="primary", width="stretch"):
                st.session_state["page"] = "admin"
                st.rerun()

    # ---- Methodology ---------------------------------------------------------
    with st.expander("Methodology, assumptions and limitations — how these numbers are produced", expanded=False):
        factor_rows = "".join(
            f'<tr><td>{ui.esc(cat)}</td><td class="num">{kg:g} kg</td></tr>'
            for cat, kg in summary["waste_factors_kg"].items()
        )
        st.markdown(
            f"""
            <div class="ga-callout" style="margin-bottom:12px;"><span>ℹ</span><div><strong>Actuals:</strong> {ui.esc(summary['actuals_note'])}<br/><strong>Estimates:</strong> {ui.esc(summary['estimates_note'])}</div></div>
            <p style="font-size:.88rem;color:#4C6154;"><b>Money saved proxy:</b> {ui.esc(config.IMPACT_ASSUMPTIONS)}</p>
            <p style="font-size:.88rem;color:#4C6154;"><b>How monthly trend is bucketed:</b> completed exchanges are grouped by the month of <code>completed_at</code> and displayed for the six calendar months ending in the current month. Months with no exchanges show zero.</p>
            <div class="ga-table-wrap" style="max-width:420px;"><table class="ga-table"><thead><tr><th>Category</th><th style="text-align:right;">Illustrative kg avoided per item</th></tr></thead><tbody>{factor_rows}</tbody></table></div>
            <p class="ga-caption" style="margin-top:10px;">These are hand-set, illustrative assumptions for a hackathon prototype. They are not life-cycle-assessment measurements, and the original listing prices are synthetic estimates. Exchange counts, user counts, contribution counts and credit flows are read directly from SQLite rows at page load.</p>
            """,
            unsafe_allow_html=True,
        )
