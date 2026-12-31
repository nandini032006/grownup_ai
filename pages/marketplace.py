"""Marketplace — AI-ranked recommendations and full browseable inventory."""
from __future__ import annotations

import streamlit as st

import config
from modules import analytics, authentication, exchange, product_ui, recommendations, ui
from modules.errors import GrowAgainError

PAGE_SIZE = 9
SORTS = ["Newest first", "Credits: low to high", "Credits: high to low", "Best condition"]


def _reset_page() -> None:
    st.session_state["marketplace_page"] = 1


def _card(item: dict, user: dict, widget_key: str, show_score: bool = True) -> None:
    pid = int(item["id"])
    is_owner = int(item.get("owner_id") or 0) == int(user["id"])
    with st.container(key=f"pcard-mp-{widget_key}-{pid}"):
        st.markdown(ui.product_card_html(item, show_explanation=show_score), unsafe_allow_html=True)
        if is_owner:
            if st.button("Your listing · manage", key=f"mp_open_{widget_key}_{pid}", width="stretch"):
                st.session_state["page"] = "exchanges"
                st.session_state["exchange_nav"] = "incoming"
                st.rerun()
        else:
            label = "View & request →" if item.get("status") == "Available" else "View details"
            if st.button(label, key=f"mp_open_{widget_key}_{pid}", type="primary" if item.get("status") == "Available" else "secondary", width="stretch"):
                product_ui.open_product(pid)
                st.rerun()


def _render_recommended(user: dict, child: dict) -> None:
    uid = int(user["id"])
    balance = int(user.get("credit_balance") or 0)
    st.markdown(
        f'<div class="ga-callout" style="margin-bottom:12px;"><span>◈</span><div><strong>Ranked for {ui.esc(child["name"])}</strong> '
        f'({child["age_years"]:g} yrs · {child["height_cm"]:g} cm). The hybrid recommender scores every compatible, available listing owned by another parent: '
        '<b>45% measurements · 25% category · 15% condition · 15% affordability</b>. Scores are explainable match percentages, not probabilities.</div></div>',
        unsafe_allow_html=True,
    )

    with st.expander("Filters for recommendations", expanded=True):
        f1, f2, f3, f4 = st.columns([1.15, 0.9, 1.0, 1.0])
        with f1:
            cat_options = ["All categories", "Clothing"] + config.CATEGORIES
            rec_category = st.selectbox("What do you need?", cat_options, key="rec_category")
        with f2:
            size_options = ["Any size"] + config.SIZE_CODES
            rec_size = st.selectbox("Size band", size_options, key="rec_size")
        with f3:
            loc_options = ["Any location"] + config.HYDERABAD_LOCATIONS
            rec_location = st.selectbox("Pickup area", loc_options, key="rec_location")
        with f4:
            cond_options = ["Any condition"] + config.CONDITIONS
            rec_condition = st.selectbox("Minimum condition", cond_options, key="rec_condition")

        g1, g2, g3 = st.columns([1.0, 0.7, 1.6], vertical_alignment="bottom")
        with g1:
            rec_max = st.number_input("Maximum credits per item", min_value=0, max_value=500, value=min(balance, 50), step=5, key="rec_max_credits")
        with g2:
            use_balance = st.toggle("Cap at my balance", value=True, key="rec_cap_balance", help=f"Your spendable balance is {balance} credits.")
        with g3:
            st.caption(
                "Incompatible categories are excluded before ranking. Close alternatives (T-Shirt ↔ Shirt and Dress ↔ Ethnic Wear) get a 60% category score and are labelled. "
                "Condition is the contributor's self-declaration."
            )

    category = None if rec_category == "All categories" else rec_category
    size_label = None if rec_size == "Any size" else rec_size
    location = None if rec_location == "Any location" else rec_location
    min_condition = None if rec_condition == "Any condition" else rec_condition
    max_credits = int(rec_max) if rec_max is not None else None
    if use_balance:
        max_credits = min(max_credits, balance) if max_credits is not None else balance

    try:
        results = recommendations.recommend_products(
            uid, category=category, size_label=size_label, max_credits=max_credits,
            location=location, min_condition=min_condition, include_adjacent=True, top_n=12,
        )
    except GrowAgainError as exc:
        ui.flash("error", str(exc))
        return

    filter_bits = [f"category: {rec_category}", f"size: {rec_size}", f"area: {rec_location}", f"condition: {rec_condition}"]
    if max_credits is not None:
        filter_bits.append(f"≤ {max_credits} credits")
    st.markdown(
        f'<div style="display:flex;justify-content:space-between;align-items:center;gap:10px;flex-wrap:wrap;margin:14px 0 10px;">'
        f'<span class="ga-eyebrow">{len(results)} recommended match{"es" if len(results) != 1 else ""}</span>'
        f'<span class="ga-caption">{" · ".join(ui.esc(b) for b in filter_bits)}</span></div>',
        unsafe_allow_html=True,
    )

    if not results:
        ui.empty_state(
            "No matches under these filters",
            "Try widening the category, removing the size or condition filter, or raising the credit limit. You can also browse every available listing in the next tab.",
            tone="peach",
        )
        return

    cols = st.columns(3)
    for idx, item in enumerate(results):
        with cols[idx % 3]:
            _card(item, user, widget_key=f"rec-{idx}")

    if results:
        top = results[0]
        st.markdown(
            f'<div class="ga-card" style="margin-top:14px;padding:18px 20px;">'
            f'<div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:8px;margin-bottom:4px;">'
            f'<span class="ga-eyebrow">Top match explained · {ui.esc(top["title"])}</span><span class="ga-chip green">{top["match_percentage"]}% match</span></div>'
            f'{ui.breakdown_html(top["components"], top["weights"], top["match_percentage"])}'
            f'<div class="ga-weight-note">Each bar shows the normalized component (0–100). Weighted: measurements {top["weighted_contributions"]["measurement"]} + category {top["weighted_contributions"]["category"]} '
            f'+ condition {top["weighted_contributions"]["condition"]} + affordability {top["weighted_contributions"]["affordability"]} = {top["match_percentage"]}%. '
            f'Measurement basis: {ui.esc(top.get("fit_basis", "profile"))}.</div></div>',
            unsafe_allow_html=True,
        )


def _condition_rank(condition: str) -> int:
    order = ["New", "Like New", "Excellent", "Good", "Fair"]
    return order.index(condition) if condition in order else len(order)


def _render_browse(user: dict) -> None:
    uid = int(user["id"])
    f1, f2, f3, f4, f5 = st.columns([1.0, 0.8, 0.95, 0.95, 0.95])
    with f1:
        category = st.selectbox("Category", ["All categories"] + config.CATEGORIES, key="marketplace_category", on_change=_reset_page)
    with f2:
        size_label = st.selectbox("Size", ["Any size"] + config.SIZE_CODES, key="marketplace_size", on_change=_reset_page)
    with f3:
        location = st.selectbox("Pickup area", ["Any location"] + config.HYDERABAD_LOCATIONS, key="marketplace_location", on_change=_reset_page)
    with f4:
        credit_band = st.selectbox("Credit range", ["Any credits", "Free only", "Under 15", "15–25 credits", "Above 25"], key="marketplace_max_credits", on_change=_reset_page)
    with f5:
        cond_choice = st.selectbox("Condition", ["Any condition"] + config.CONDITIONS, key="marketplace_condition", on_change=_reset_page)

    s1, s2, s3 = st.columns([2.2, 1.05, 0.8], vertical_alignment="bottom")
    with s1:
        query = st.text_input("Search listings", placeholder="Try “jacket”, “sneakers”, “blue”, “Madhapur”…", key="mp_search", on_change=_reset_page)
    with s2:
        sort_by = st.selectbox("Sort by", SORTS, key="marketplace_sort", on_change=_reset_page)
    with s3:
        if st.button("Reset filters", key="mp_reset", width="stretch"):
            st.session_state["marketplace_category"] = "All categories"
            st.session_state["marketplace_size"] = "Any size"
            st.session_state["marketplace_location"] = "Any location"
            st.session_state["marketplace_max_credits"] = "Any credits"
            st.session_state["marketplace_condition"] = "Any condition"
            st.session_state["marketplace_sort"] = "Newest first"
            st.session_state["mp_search"] = ""
            st.session_state["marketplace_page"] = 1
            st.rerun()

    items = exchange.list_all_products(status="Available")
    filtered = []
    tokens = [t for t in query.lower().split() if t]
    for item in items:
        if category != "All categories" and item["category"] != category:
            continue
        if size_label != "Any size" and item["size_label"] != size_label:
            continue
        if location != "Any location" and item["location"] != location:
            continue
        cost = int(item.get("credit_cost") or 0)
        if credit_band == "Free only" and cost != 0:
            continue
        if credit_band == "Under 15" and not (0 < cost < 15):
            continue
        if credit_band == "15–25 credits" and not (15 <= cost <= 25):
            continue
        if credit_band == "Above 25" and not (cost > 25):
            continue
        if cond_choice != "Any condition":
            allowed = config.CONDITIONS[config.CONDITIONS.index(cond_choice):]
            if item["condition"] not in allowed:
                continue
        if tokens:
            haystack = " ".join(str(item.get(k) or "") for k in ("title", "category", "subcategory", "color", "description", "location")).lower()
            if not all(tok in haystack for tok in tokens):
                continue
        filtered.append(item)

    if sort_by == "Credits: low to high":
        filtered.sort(key=lambda x: (int(x["credit_cost"]), x["id"]))
    elif sort_by == "Credits: high to low":
        filtered.sort(key=lambda x: (-int(x["credit_cost"]), x["id"]))
    elif sort_by == "Best condition":
        filtered.sort(key=lambda x: (_condition_rank(x["condition"]), int(x["credit_cost"]), x["id"]))
    else:
        filtered.sort(key=lambda x: -int(x["id"]))

    total = len(filtered)
    pages = max(1, (total + PAGE_SIZE - 1) // PAGE_SIZE)
    page = min(max(1, int(st.session_state.get("marketplace_page", 1))), pages)
    st.session_state["marketplace_page"] = page
    start = (page - 1) * PAGE_SIZE
    page_items = filtered[start:start + PAGE_SIZE]

    st.markdown(
        f'<div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:8px;margin:12px 0 12px;">'
        f'<span class="ga-eyebrow">{total} available listing{"s" if total != 1 else ""}</span>'
        f'<span class="ga-caption">Showing {start + 1 if total else 0}–{min(start + PAGE_SIZE, total)} of {total} · Page {page} of {pages} · Only <b>Available</b> items appear here</span></div>',
        unsafe_allow_html=True,
    )

    if not page_items:
        ui.empty_state("No listings match those filters", "Try clearing one or two filters, or reset the filters to see all available items.", tone="sage")
        return

    cols = st.columns(3)
    for idx, item in enumerate(page_items):
        with cols[idx % 3]:
            _card(item, user, widget_key=f"all-{page}-{idx}", show_score=False)

    if pages > 1:
        p1, p2, p3 = st.columns([1, 2, 1])
        with p1:
            if st.button("← Previous", key="mp_prev", disabled=page <= 1, width="stretch"):
                st.session_state["marketplace_page"] = page - 1
                st.rerun()
        with p2:
            st.markdown(f'<div style="text-align:center;padding-top:9px;" class="ga-caption">Page {page} of {pages}</div>', unsafe_allow_html=True)
        with p3:
            if st.button("Next →", key="mp_next", disabled=page >= pages, width="stretch"):
                st.session_state["marketplace_page"] = page + 1
                st.rerun()


def render(user: dict | None) -> None:
    if user is None:
        st.session_state["page"] = "auth"
        st.rerun()
        return
    ui.page_header(
        "Marketplace",
        "Second childhoods, first-class matches.",
        "Every listing here belongs to another parent. Use AI-ranked recommendations for your child, or browse the full available inventory.",
    )

    if user["role"] != "parent":
        st.warning("Admin accounts cannot request items. Sign in as a parent to use recommendations and requests.")
        _render_browse(user)
        product_ui.maybe_show_product_dialog(user)
        return

    child = authentication.get_child_profile(int(user["id"]))
    tab_rec, tab_all = st.tabs(["✦ Recommended for my child", "▦ Browse all listings"])
    with tab_rec:
        if child is None:
            st.markdown(
                '<div class="ga-callout warn"><span>☺</span><div><strong>Add your child\'s profile first.</strong> Recommendations need at least an age and height to check fit against each listing\'s measurements.</div></div>',
                unsafe_allow_html=True,
            )
            if st.button("Open Child Profile  →", key="mp_go_profile", type="primary"):
                st.session_state["page"] = "profile"
                st.rerun()
        else:
            _render_recommended(user, child)
    with tab_all:
        _render_browse(user)

    product_ui.maybe_show_product_dialog(user)
