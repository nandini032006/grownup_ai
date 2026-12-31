"""Shared product detail dialog and request controls.

Used by the GrowBuddy shortlist, Marketplace, and Exchange Hub so that a
product looks and behaves the same wherever it is opened.
"""
from __future__ import annotations

from typing import Optional

import streamlit as st

import config
from modules import authentication, exchange, recommendations, ui
from modules.errors import GrowAgainError


def open_product(product_id: int) -> None:
    st.session_state["selected_product_id"] = int(product_id)


def close_product() -> None:
    st.session_state["selected_product_id"] = None


def _score_for(product: dict, user_id: int) -> Optional[dict]:
    """Recompute the explainable hybrid score for this product via the recommender."""
    try:
        ranked = recommendations.recommend_products(
            user_id, category=product["category"], include_adjacent=True, top_n=None
        )
    except Exception:
        return None
    for item in ranked:
        if int(item["id"]) == int(product["id"]):
            return item
    return None


def _detail_row(label: str, value: str) -> str:
    return (
        f'<div style="display:flex;justify-content:space-between;gap:14px;padding:7px 0;border-bottom:1px solid #EFE8D9;font-size:.85rem;">'
        f'<span style="color:#6B7C71;">{ui.esc(label)}</span><span style="font-weight:650;color:#233D2E;text-align:right;">{ui.esc(value)}</span></div>'
    )


def _range_text(prod: dict, prefix: str) -> str:
    low, high = prod.get(f"{prefix}_min_cm"), prod.get(f"{prefix}_max_cm")
    if low is None or high is None:
        return "Not specified"
    return f"{float(low):g} – {float(high):g} cm"


@st.dialog("Item details", width="large")
def _product_dialog(product_id: int, user_id: int) -> None:
    user = authentication.get_user(user_id)
    product = exchange.get_product(product_id)
    if product is None or user is None:
        close_product()
        st.rerun()
        return

    owner_id = product.get("owner_id")
    is_owner = owner_id is not None and int(owner_id) == int(user_id)
    is_parent = user["role"] == "parent"
    cost = int(product.get("credit_cost") or 0)
    balance = int(user.get("credit_balance") or 0)
    status = product["status"]

    scored = None
    if is_parent and not is_owner and status == "Available":
        scored = _score_for(product, user_id)

    left, right = st.columns([0.95, 1.05], gap="large")
    with left:
        uri = ui.image_data_uri(product.get("image_path"))
        st.markdown(
            f'<div class="ga-dialog-media"><img src="{uri}" alt="{ui.esc(product["title"])} illustration" style="width:100%;height:100%;object-fit:cover;display:block;"/></div>',
            unsafe_allow_html=True,
        )
        st.markdown("<div style='height:10px'></div>", unsafe_allow_html=True)
        chips = [ui.status_chip(status), ui.condition_chip(product["condition"])]
        if cost == 0:
            chips.append('<span class="ga-chip gold">Free donation</span>')
        chips.append(ui.chip(product["category"], "green"))
        st.markdown(f'<div style="display:flex;flex-wrap:wrap;gap:6px;">{"".join(chips)}</div>', unsafe_allow_html=True)

    with right:
        st.markdown(
            f'<div style="font-size:.72rem;font-weight:800;letter-spacing:.12em;text-transform:uppercase;color:#2E7D5B;">{ui.esc(product.get("product_code", ""))} · {ui.esc(product["subcategory"])}</div>'
            f'<div class="ga-dialog-title">{ui.esc(product["title"])}</div>'
            f'<div class="ga-dialog-price">{("Free donation <small>· 0 credits</small>" if cost == 0 else f"{cost} <small>credits</small>")}</div>',
            unsafe_allow_html=True,
        )
        if scored is not None:
            st.markdown(
                f'<div style="margin-top:10px;"><span class="ga-match-badge" style="font-size:.82rem;">{scored["match_percentage"]}% match · {ui.esc(scored["match_label"])}</span></div>'
                + (ui.breakdown_html(scored["components"], scored["weights"], scored["match_percentage"]))
                + f'<p class="ga-explanation" style="margin-top:6px;">{ui.esc(scored["explanation"])}</p>'
                + f'<div class="ga-weight-note">Fit: {ui.esc(scored["fit_summary"])}. Match % is the hybrid fit score (45% measurements · 25% category · 15% condition · 15% affordability), not a probability.</div>',
                unsafe_allow_html=True,
            )
        elif is_parent and not is_owner and status != "Available":
            st.markdown(
                f'<div class="ga-callout warn" style="margin-top:12px;"><span>⏳</span><div>This item is currently <strong>{ui.esc(status)}</strong>, so it cannot be requested right now. It becomes available again only if a pending request is withdrawn or declined.</div></div>',
                unsafe_allow_html=True,
            )

        stars = "★" * max(1, int(round(config.CONDITION_SCORE.get(product["condition"], 3.0))))
        details = "".join([
            _detail_row("Publisher / contributor", f"{product.get('owner_name') or 'GrowAgain'} · {product.get('owner_location') or product.get('location') or 'Hyderabad'}"),
            _detail_row("Pickup area", product.get("location") or "—"),
            _detail_row("Size band", product["size_label"]),
            _detail_row("Age range", f"{float(product['age_min']):g} – {float(product['age_max']):g} years"),
            _detail_row("Height fit", _range_text(product, "height")),
            _detail_row("Chest fit", _range_text(product, "chest") if product["category"] != "Footwear" else "Not applicable"),
            _detail_row("Waist fit", _range_text(product, "waist") if product["category"] != "Footwear" else "Not applicable"),
            _detail_row("Foot length fit", _range_text(product, "foot") if product["category"] == "Footwear" else "Not applicable"),
            _detail_row("Condition (self-declared)", f"{stars} {product['condition']}"),
            _detail_row("Original price (synthetic)", ui.inr(product.get("original_price") or 0)),
            _detail_row("Contribution mode", "Donate — free for the receiver" if product.get("preference") == "Donate" else "Exchange — receiver pays credits to contributor"),
        ])
        st.markdown(f'<div style="margin-top:12px;">{details}</div>', unsafe_allow_html=True)
        if product.get("description"):
            st.caption(f"Contributor's note: {product['description']}")

    st.markdown("<div style='height:6px'></div>", unsafe_allow_html=True)

    # ---- Contextual actions ---------------------------------------------------
    if not is_parent:
        st.caption("Signed in as admin. Parent accounts request and confirm exchanges; use the Admin Panel to approve or reject contributions.")
        if st.button("Close", key="pd_close_admin", width="stretch"):
            close_product()
            st.rerun()
        return

    if is_owner:
        st.markdown(
            '<div class="ga-callout"><span>ℹ</span><div>This is your listing. Manage incoming requests and confirm handovers from <strong>Exchange Hub</strong>.</div></div>',
            unsafe_allow_html=True,
        )
        c1, c2 = st.columns(2)
        with c1:
            if st.button("Open Exchange Hub", key="pd_owner_ex", type="primary", width="stretch"):
                close_product()
                st.session_state["page"] = "exchanges"
                st.session_state["exchange_nav"] = "incoming"
                st.rerun()
        with c2:
            if st.button("Close", key="pd_owner_close", width="stretch"):
                close_product()
                st.rerun()
        return

    if status != "Available":
        # Find a live request this user may have made for this product.
        my_requests = exchange.get_requests_for_requester(user_id)
        live = next((r for r in my_requests if int(r["product_id"]) == int(product_id) and r["status"] in ("Pending", "Accepted", "Rejected")), None)
        if live:
            st.markdown(
                f'<div class="ga-callout"><span>⇄</span><div><strong>Your request is {ui.esc(live["status"].lower())}.</strong> '
                f'{("Wait for the contributor to accept, then confirm the handover." if live["status"] == "Pending" else "Confirm the handover to release credits." if live["status"] == "Accepted" else "The contributor could not accept this request this time.")}'
                f'</div></div>',
                unsafe_allow_html=True,
            )
        c1, c2 = st.columns(2)
        with c1:
            if st.button("Open Exchange Hub", key="pd_ex", type="primary", width="stretch"):
                close_product()
                st.session_state["page"] = "exchanges"
                st.session_state["exchange_nav"] = "outgoing"
                st.rerun()
        with c2:
            if st.button("Close", key="pd_close_na", width="stretch"):
                close_product()
                st.rerun()
        return

    # Available and requestable.
    if cost > balance:
        st.markdown(
            f'<div class="ga-callout warn"><span>◉</span><div><strong>Not enough spendable credits yet.</strong> This item needs {cost} credits; your balance is {balance} '
            f'({cost - balance} short). List an outgrown item in Exchange mode, or choose a free donation item.</div></div>',
            unsafe_allow_html=True,
        )
        c1, c2 = st.columns(2)
        with c1:
            if st.button("Upload an item to earn credits", key="pd_upload", type="primary", width="stretch"):
                close_product()
                st.session_state["page"] = "upload"
                st.rerun()
        with c2:
            if st.button("Close", key="pd_close_short", width="stretch"):
                close_product()
                st.rerun()
        return

    credits_line = (
        "This is a **free donation** — no credits will be deducted."
        if cost == 0 else
        f"Your balance is **{balance} credits**. If accepted and you confirm the handover, **{cost} credits** move to {product.get('owner_name') or 'the contributor'}; your new balance will be {balance - cost}."
    )
    st.markdown(
        f'<div class="ga-callout"><span>✓</span><div><strong>Requesting is free and reversible while pending.</strong> {credits_line} '
        'Credits are only transferred at confirmation, and only one parent can hold a live request on an item at a time.</div></div>',
        unsafe_allow_html=True,
    )
    note = st.text_area(
        "Add a short note for the contributor (optional)",
        key=f"pd_note_{product_id}",
        max_chars=280,
        placeholder="e.g. Hi! This would fit my son perfectly. I can pick up from Madhapur this weekend.",
    )
    c1, c2 = st.columns([1.25, 0.8])
    with c1:
        if st.button("Send request for this item  →", key=f"pd_request_{product_id}", type="primary", width="stretch"):
            try:
                exchange.request_exchange(product_id, user_id, note)
                close_product()
                st.session_state["page"] = "exchanges"
                st.session_state["exchange_nav"] = "outgoing"
                ui.flash("success", f"Request sent for '{product['title']}'. It is now pending with {product.get('owner_name') or 'the contributor'}. Track it in Exchange Hub → My requests.")
                st.rerun()
            except GrowAgainError as exc:
                ui.flash("error", str(exc))
                st.rerun()
    with c2:
        if st.button("Keep browsing", key="pd_close", width="stretch"):
            close_product()
            st.rerun()


def maybe_show_product_dialog(user: dict) -> None:
    """Open the shared detail modal when a product has been selected."""
    if not user:
        return
    pid = st.session_state.get("selected_product_id")
    if pid is not None:
        _product_dialog(int(pid), int(user["id"]))
