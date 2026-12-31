"""Exchange Hub — incoming requests, my requests, and my listings."""
from __future__ import annotations

import streamlit as st

import config
from modules import analytics, authentication, exchange, product_ui, ui
from modules.errors import GrowAgainError


@st.dialog("Decline this request?")
def _decline_dialog(request_id: int, owner_id: int, requester_name: str, title: str) -> None:
    st.markdown(
        f"Declining returns **{ui.esc(title)}** to the marketplace so another family can request it. "
        f"**{ui.esc(requester_name)}** will see the request was declined."
    )
    reason = st.text_area("Reason (optional, shared with the requester)", key=f"decline_reason_{request_id}", max_chars=280,
                          placeholder="e.g. Sorry, it's already promised to another parent.")
    c1, c2 = st.columns(2)
    with c1:
        if st.button("Decline request", key=f"decline_confirm_{request_id}", type="primary", width="stretch"):
            try:
                exchange.respond_to_request(request_id, owner_id, accept=False, rejection_reason=reason)
                ui.flash("info", f"Declined the request for '{title}'. The item is available again.")
                st.rerun()
            except GrowAgainError as exc:
                ui.flash("error", str(exc))
                st.rerun()
    with c2:
        if st.button("Keep it pending", key=f"decline_cancel_{request_id}", width="stretch"):
            st.rerun()


def _request_media(req: dict) -> str:
    uri = ui.image_data_uri(req.get("image_path"))
    return f'<div class="ga-req-thumb"><img src="{uri}" alt="{ui.esc(req.get("title", "Item"))} illustration"/></div>'


def _request_card(req: dict, role: str, user_id: int) -> None:
    rid = int(req["id"])
    status = req["status"]
    cost = int(req.get("credits_amount") or 0)
    other_name = req.get("requester_name") if role == "owner" else req.get("owner_name")
    other_email = req.get("requester_email") if role == "owner" else req.get("owner_email")
    status_line = ""
    if status == "Accepted":
        status_line = (
            f'<div class="ga-callout" style="margin-top:10px;"><span>✦</span><div><strong>Handover accepted — confirmation pending.</strong> '
            + (f"When you confirm, <b>{cost} credits</b> move from {ui.esc(req['requester_name'])} to you and the item is marked Exchanged." if role == "owner" and cost > 0 else
               f"Confirm delivery and <b>{cost} credits</b> will transfer to {ui.esc(req['owner_name'])}." if role == "requester" and cost > 0 else
               "This is a free donation — confirming marks the item Exchanged with no credit transfer.")
            + " Either parent can confirm.</div></div>"
        )
    elif status == "Completed":
        paid = f"{cost} credits transferred · " if cost > 0 else "Free donation · "
        status_line = f'<div class="ga-callout" style="margin-top:10px;"><span>✓</span><div><strong>Completed {ui.esc(ui.fmt_date(req.get("completed_at")))}.</strong> {paid}request closed.</div></div>'
    elif status == "Rejected":
        reason = req.get("rejection_reason") or "No reason provided."
        status_line = f'<div class="ga-callout peach" style="margin-top:10px;"><span>✕</span><div><strong>Declined by the contributor.</strong> “{ui.esc(reason)}”</div></div>'
    elif status == "Cancelled":
        status_line = '<div class="ga-callout" style="margin-top:10px;"><span>↩</span><div><strong>Cancelled.</strong> This request was withdrawn and the item returned to the marketplace.</div></div>'

    with st.container(key=f"reqcard-{role}-{rid}"):
        left, right = st.columns([0.72, 0.28], gap="medium", vertical_alignment="center")
        with left:
            who_label = f"From {ui.esc(other_name)} · {ui.esc(req.get('requester_location') or '')}" if role == "owner" else f"From {ui.esc(other_name)} · pickup {ui.esc(req.get('product_location') or '—')}"
            msg_html = f'<div class="ga-req-msg">“{ui.esc(req["message"])}”</div>' if req.get("message") else ""
            st.markdown(
                f'<div class="ga-req-head">{_request_media(req)}<div>'
                f'<div style="display:flex;gap:6px;flex-wrap:wrap;">{ui.status_chip(status)}{ui.chip(str(req.get("product_code", "")) + " · " + str(req.get("size_label", "")), "grey")}</div>'
                f'<div class="ga-req-title">{ui.esc(req.get("title", "Item"))}</div>'
                f'<div class="ga-req-meta">{ui.esc(req.get("category", ""))} · {ui.esc(req.get("condition", ""))} · <b>{cost} credits</b> {"(donation)" if cost == 0 else ""}<br/>{who_label}<br/>Requested {ui.esc(ui.fmt_date(req.get("created_at"), with_time=True))}</div>'
                f'{msg_html}</div></div>',
                unsafe_allow_html=True,
            )
        with right:
            if role == "owner":
                if status == "Pending":
                    if st.button("Accept request", key=f"req_accept_{rid}", type="primary", width="stretch"):
                        try:
                            exchange.respond_to_request(rid, user_id, accept=True)
                            ui.flash("success", f"Accepted! '{req['title']}' is now reserved for {req['requester_name']}. Confirm the handover once they have the item.")
                            st.rerun()
                        except GrowAgainError as exc:
                            ui.flash("error", str(exc))
                            st.rerun()
                    if st.button("Decline", key=f"req_decline_{rid}", width="stretch"):
                        _decline_dialog(rid, user_id, req.get("requester_name", "the requester"), req.get("title", "this item"))
                elif status == "Accepted":
                    if st.button("Confirm handover", key=f"req_confirm_owner_{rid}", type="primary", width="stretch"):
                        try:
                            result = exchange.confirm_exchange(rid, user_id)
                            ui.flash("success", f"Exchange completed! {result.get('credits_amount', cost)} credits added to your wallet for '{req['title']}'." if cost > 0 else f"Donation completed for '{req['title']}'. Thank you for passing it on!")
                            st.rerun()
                        except GrowAgainError as exc:
                            ui.flash("error", str(exc))
                            st.rerun()
                else:
                    st.markdown(f'<div class="ga-caption" style="text-align:right;">No action needed</div>', unsafe_allow_html=True)
            else:
                if status == "Pending":
                    if st.button("Cancel request", key=f"req_cancel_{rid}", width="stretch"):
                        try:
                            exchange.cancel_request(rid, user_id)
                            ui.flash("info", f"Request for '{req['title']}' cancelled. The item is available again.")
                            st.rerun()
                        except GrowAgainError as exc:
                            ui.flash("error", str(exc))
                            st.rerun()
                elif status == "Accepted":
                    if st.button(f"Confirm receipt{' · pay ' + str(cost) + ' cr' if cost else ' · free'}", key=f"req_confirm_req_{rid}", type="primary", width="stretch"):
                        try:
                            result = exchange.confirm_exchange(rid, user_id)
                            ui.flash("success", f"Handover confirmed! {result.get('credits_amount', cost)} credits sent to {req['owner_name']} for '{req['title']}'." if cost > 0 else f"Handover confirmed! '{req['title']}' was a free donation.")
                            st.rerun()
                        except GrowAgainError as exc:
                            ui.flash("error", str(exc))
                            st.rerun()
                else:
                    st.markdown(f'<div class="ga-caption" style="text-align:right;">Closed</div>', unsafe_allow_html=True)
        st.markdown(status_line, unsafe_allow_html=True)


def _render_listings(uid: int, user: dict) -> None:
    own = exchange.list_my_products(uid)
    if not own:
        ui.empty_state("You haven't listed anything yet", "Upload an outgrown item with a photo and measurements. After a quick admin approval it becomes visible to other parents.", tone="sage")
        if st.button("Upload your first item  →", key="ex_go_upload", type="primary"):
            st.session_state["page"] = "upload"
            st.rerun()
        return
    st.markdown(
        f'<div class="ga-callout" style="margin-bottom:12px;"><span>ℹ</span><div>Contribution credits are <b>pending</b> while a listing is active and are added to your spendable balance only when an exchange is confirmed. '
        f'Items marked <b>Pending Approval</b> are waiting for an admin review.</div></div>',
        unsafe_allow_html=True,
    )
    cols = st.columns(3)
    for idx, item in enumerate(own):
        with cols[idx % 3]:
            with st.container(key=f"pcard-own-{item['id']}"):
                uri = ui.image_data_uri(item.get("image_path"))
                cost = int(item.get("credit_cost") or 0)
                st.markdown(
                    f'<div class="ga-product-media"><img src="{uri}" alt="{ui.esc(item["title"])} illustration" style="width:100%;height:100%;object-fit:cover;display:block;"/>'
                    f'<div class="ga-product-badges"><div>{ui.status_chip(item["status"])}</div><div>{ui.chip("Donation" if cost == 0 else f"{cost} credits", "gold" if cost else "green")}</div></div></div>'
                    f'<div class="ga-product-title">{ui.esc(item["title"])}</div>'
                    f'<div class="ga-product-meta">{ui.esc(item["category"])} · size {ui.esc(item["size_label"])} · {ui.esc(item["location"])}</div>'
                    + (f'<p class="ga-explanation">Rejected: {ui.esc(item.get("rejection_reason") or "Not approved.")}</p>' if item["status"] == "Rejected" else
                       '<p class="ga-explanation">Waiting for admin approval before parents can see it.</p>' if item["status"] == "Pending Approval" else
                       f'<p class="ga-explanation">{ui.esc(item["condition"])} condition · {ui.esc(item["subcategory"])}. {"Visible to other parents now." if item["status"] == "Available" else "Reserved or completed through an exchange."}</p>'),
                    unsafe_allow_html=True,
                )
                if st.button("View listing", key=f"own_view_{item['id']}", width="stretch"):
                    product_ui.open_product(int(item["id"]))
                    st.rerun()


def _render_incoming(uid: int) -> None:
    requests = exchange.get_requests_for_owner(uid)
    if not requests:
        ui.empty_state("No incoming requests yet", "When another parent requests one of your listings, it will appear here for you to accept or decline.", tone="sage")
        if st.button("See what parents are looking for  →", key="inc_browse"):
            st.session_state["page"] = "marketplace"
            st.rerun()
        return
    pending = [r for r in requests if r["status"] == "Pending"]
    if pending:
        st.markdown(f'<div class="ga-callout warn" style="margin-bottom:12px;"><span>!</span><div><strong>{len(pending)} request(s) need your reply.</strong> Accepting reserves the item for that parent; credits arrive when the handover is confirmed.</div></div>', unsafe_allow_html=True)
    for req in requests:
        _request_card(req, "owner", uid)


def _render_outgoing(uid: int) -> None:
    requests = exchange.get_requests_for_requester(uid)
    if not requests:
        ui.empty_state("You haven't requested anything yet", "Ask GrowBuddy for a recommendation or browse the marketplace, then send a request. It takes one click and costs nothing until you confirm the handover.", tone="peach")
        c1, c2 = st.columns(2)
        with c1:
            if st.button("Ask GrowBuddy  →", key="out_go_gb", type="primary", width="stretch"):
                st.session_state["page"] = "growbuddy"
                st.rerun()
        with c2:
            if st.button("Browse Marketplace", key="out_go_market", width="stretch"):
                st.session_state["page"] = "marketplace"
                st.rerun()
        return
    accepted = [r for r in requests if r["status"] == "Accepted"]
    if accepted:
        st.markdown(f'<div class="ga-callout warn" style="margin-bottom:12px;"><span>✦</span><div><strong>{len(accepted)} accepted request(s) are waiting for handover confirmation.</strong> Confirm only once you have received the item — credits transfer at that moment.</div></div>', unsafe_allow_html=True)
    for req in requests:
        _request_card(req, "requester", uid)


def _render_admin_view(user: dict) -> None:
    metrics = analytics.get_admin_metrics()
    st.markdown(f'<div class="ga-callout" style="margin-bottom:12px;"><span>⚙</span><div>Admin read-only view of the exchange workflow. Use a parent account to accept requests or confirm handovers. There are currently <b>{metrics["active_requests"]}</b> active request(s).</div></div>', unsafe_allow_html=True)
    requests = exchange.get_all_requests()
    tabs = st.tabs(["All", "Active (Pending + Accepted)", "Completed", "Closed (Rejected + Cancelled)"])
    buckets = [
        requests,
        [r for r in requests if r["status"] in ("Pending", "Accepted")],
        [r for r in requests if r["status"] == "Completed"],
        [r for r in requests if r["status"] in ("Rejected", "Cancelled")],
    ]
    for tab, bucket in zip(tabs, buckets):
        with tab:
            if not bucket:
                st.caption("No requests in this bucket.")
                continue
            for req in bucket[:25]:
                st.markdown(
                    f'<div class="ga-note-item"><span class="ga-note-title">{ui.esc(req["title"])}</span> · {ui.status_chip(req["status"])} · '
                    f'{ui.esc(req["requester_name"])} → {ui.esc(req["owner_name"])} · {int(req.get("credits_amount") or 0)} credits · '
                    f'<span class="ga-note-time">created {ui.esc(ui.fmt_date(req.get("created_at"), with_time=True))}</span></div>',
                    unsafe_allow_html=True,
                )


def render(user: dict | None) -> None:
    if user is None:
        st.session_state["page"] = "auth"
        st.rerun()
        return
    uid = int(user["id"])
    ui.page_header(
        "Exchange Hub",
        "Requests, handovers and a clean credit trail.",
        "Request → contributor accepts → confirm handover. Credits move only at confirmation, in the same database transaction that closes the exchange.",
    )

    if user["role"] != "parent":
        _render_admin_view(user)
        return

    incoming = exchange.get_requests_for_owner(uid)
    outgoing = exchange.get_requests_for_requester(uid)
    in_pending = sum(1 for r in incoming if r["status"] == "Pending")
    in_accept = sum(1 for r in incoming if r["status"] == "Accepted")
    out_pending = sum(1 for r in outgoing if r["status"] == "Pending")
    out_accept = sum(1 for r in outgoing if r["status"] == "Accepted")
    completed_as_owner = sum(1 for r in incoming if r["status"] == "Completed")
    completed_as_req = sum(1 for r in outgoing if r["status"] == "Completed")

    ui.metrics_grid([
        {"label": "Needs your reply", "value": str(in_pending), "sub": "Incoming requests waiting for accept / decline", "icon": "!", "tone": "gold" if in_pending else ""},
        {"label": "Awaiting handover", "value": str(in_accept + out_accept), "sub": f"{in_accept} as contributor · {out_accept} as receiver", "icon": "✦", "tone": "peach" if (in_accept + out_accept) else ""},
        {"label": "My pending requests", "value": str(out_pending), "sub": "Waiting for contributors to respond", "icon": "⇄", "tone": ""},
        {"label": "My completed exchanges", "value": str(completed_as_owner + completed_as_req), "sub": f"{completed_as_req} received · {completed_as_owner} passed on", "icon": "✓", "tone": "green"},
    ])

    labels = {
        "incoming": f"◄ Incoming requests ({len(incoming)})",
        "outgoing": f"► My requests ({len(outgoing)})",
        "listings": f"▦ My listings ({len(exchange.list_my_products(uid))})",
    }
    if st.session_state.get("exchange_nav") not in labels:
        st.session_state["exchange_nav"] = "incoming"
    section = st.segmented_control(
        "Exchange Hub section", options=list(labels.keys()), key="exchange_nav",
        format_func=lambda key: labels[key], label_visibility="collapsed",
    ) or "incoming"
    st.markdown("<div style='height:8px'></div>", unsafe_allow_html=True)
    if section == "incoming":
        _render_incoming(uid)
    elif section == "outgoing":
        _render_outgoing(uid)
    else:
        _render_listings(uid, user)

    product_ui.maybe_show_product_dialog(user)
