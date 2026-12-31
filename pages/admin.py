"""Admin Panel — contribution review, requests, users, ledger audit and demo controls."""
from __future__ import annotations

import pandas as pd
import streamlit as st

import config
import database
from modules import analytics, dialogs, exchange, ui
from modules.errors import GrowAgainError


@st.dialog("Reject this contribution?")
def _reject_dialog(admin_id: int, product_id: int, title: str) -> None:
    st.markdown(f"Rejecting **{ui.esc(title)}** keeps it out of the marketplace. The contributor will see your reason in their listings and notifications.")
    reason = st.text_area("Reason (required)", key=f"admin_reject_reason_{product_id}", max_chars=300,
                          placeholder="e.g. Measurements don't match the size band; please re-check and re-upload.")
    c1, c2 = st.columns(2)
    with c1:
        if st.button("Reject contribution", key=f"admin_reject_confirm_{product_id}", type="primary", width="stretch"):
            try:
                exchange.review_contribution(admin_id, product_id, approve=False, reason=reason)
                ui.flash("info", f"Rejected '{title}'. The contributor was notified with your reason.")
                st.rerun()
            except GrowAgainError as exc:
                ui.flash("error", str(exc))
                st.rerun()
    with c2:
        if st.button("Keep in queue", key=f"admin_reject_cancel_{product_id}", width="stretch"):
            st.rerun()


def _measure_line(product: dict) -> str:
    if product["category"] == "Footwear":
        return f"Height {product.get('height_min_cm') or '—'}–{product.get('height_max_cm') or '—'} cm · Foot {product.get('foot_min_cm') or '—'}–{product.get('foot_max_cm') or '—'} cm"
    return (
        f"Height {product.get('height_min_cm') or '—'}–{product.get('height_max_cm') or '—'} cm · "
        f"Chest {product.get('chest_min_cm') or '—'}–{product.get('chest_max_cm') or '—'} cm · "
        f"Waist {product.get('waist_min_cm') or '—'}–{product.get('waist_max_cm') or '—'} cm"
    )


def _render_queue(admin: dict) -> None:
    pending = exchange.list_all_products(status="Pending Approval")
    st.markdown(
        f'<div class="ga-callout" style="margin-bottom:12px;"><span>✓</span><div><strong>Review queue: {len(pending)} contribution(s) awaiting a decision.</strong> '
        'Approving makes an item <b>Available</b> to all parents; rejecting keeps it hidden and shares your reason with the contributor. '
        'No credits are awarded during review — they unlock only after a confirmed exchange.</div></div>',
        unsafe_allow_html=True,
    )
    if not pending:
        ui.empty_state("The approval queue is clear", "New contributions from parents will appear here. Check back after someone uploads an item.", tone="sage")
    for item in pending:
        pid = int(item["id"])
        with st.container(key=f"admin-queue-{pid}"):
            with st.container(border=True):
                c_img, c_body, c_act = st.columns([0.2, 0.56, 0.24], gap="medium")
                with c_img:
                    uri = ui.image_data_uri(item.get("image_path"))
                    st.markdown(
                        f'<div style="border-radius:18px;overflow:hidden;background:#F3EEE2;aspect-ratio:4/3;"><img src="{uri}" alt="{ui.esc(item["title"])}" style="width:100%;height:100%;object-fit:cover;display:block;"/></div>',
                        unsafe_allow_html=True,
                    )
                with c_body:
                    st.markdown(
                        f'<div style="display:flex;gap:6px;flex-wrap:wrap;margin-bottom:6px;">{ui.chip(item["product_code"], "grey")}{ui.chip(item["category"], "green")}{ui.condition_chip(item["condition"])}{ui.chip("Donate" if item["preference"] == "Donate" else f"Exchange · {int(item["credit_cost"])} credits", "gold")}</div>'
                        f'<div class="ga-req-title" style="margin-top:0;">{ui.esc(item["title"])}</div>'
                        f'<div class="ga-req-meta">By <b>{ui.esc(item.get("owner_name") or "Unknown")}</b> · {ui.esc(item.get("owner_email") or "")} · {ui.esc(item["location"])} · size {ui.esc(item["size_label"])}<br/>'
                        f'{ui.esc(item["subcategory"])} · {ui.esc(item["color"])} · original price {ui.inr(item.get("original_price") or 0)}<br/>{ui.esc(_measure_line(item))}</div>'
                        + (f'<div class="ga-req-msg">{ui.esc(item["description"])}</div>' if item.get("description") else ""),
                        unsafe_allow_html=True,
                    )
                with c_act:
                    if st.button("Approve & list", key=f"admin_approve_{pid}", type="primary", width="stretch"):
                        try:
                            exchange.review_contribution(int(admin["id"]), pid, approve=True)
                            ui.flash("success", f"Approved '{item['title']}'. It is now Available in the marketplace for other parents.")
                            st.rerun()
                        except GrowAgainError as exc:
                            ui.flash("error", str(exc))
                            st.rerun()
                    if st.button("Reject with reason", key=f"admin_reject_{pid}", width="stretch"):
                        _reject_dialog(int(admin["id"]), pid, item["title"])

    reviewed = [p for p in exchange.list_all_products() if p["status"] in ("Available", "Rejected", "Requested", "Accepted", "Exchanged")]
    if reviewed:
        with st.expander(f"All listings by status ({len(reviewed)} total)"):
            recent = reviewed[:30]
            rows = "".join(
                f'<tr><td><b>{ui.esc(p["product_code"])}</b></td><td>{ui.esc(p["title"])}</td><td>{ui.esc(p["category"])}</td><td>{ui.esc(p["owner_name"] or "—")}</td><td>{ui.status_chip(p["status"])}</td><td class="num">{int(p["credit_cost"])}</td><td>{ui.esc(p["created_at"][:10])}</td></tr>'
                for p in recent
            )
            st.markdown(
                f'<div class="ga-table-wrap"><table class="ga-table"><thead><tr><th>Code</th><th>Item</th><th>Category</th><th>Contributor</th><th>Status</th><th style="text-align:right;">Credits</th><th>Created</th></tr></thead><tbody>{rows}</tbody></table></div>'
                '<p class="ga-caption" style="margin-top:6px;">Showing the 30 most recent listings across all statuses.</p>',
                unsafe_allow_html=True,
            )


def _render_requests() -> None:
    status = st.selectbox("Filter by status", ["All", "Pending", "Accepted", "Completed", "Rejected", "Cancelled"], key="admin_req_status")
    requests = exchange.get_all_requests(status=None if status == "All" else status)
    st.caption(f"{len(requests)} request(s) · newest first · read-only view. Parent accounts accept requests and confirm handovers in Exchange Hub.")
    if not requests:
        ui.empty_state("No requests in this view", "Try another status filter.", tone="sage")
        return
    rows = []
    for r in requests[:60]:
        rows.append(
            f'<tr><td><b>#{int(r["id"])}</b></td><td>{ui.esc(r["title"])}<br/><span class="ga-caption">{ui.esc(r.get("product_code") or "")} · {ui.esc(r.get("category") or "")}</span></td>'
            f'<td>{ui.esc(r["requester_name"])}</td><td>{ui.esc(r["owner_name"])}</td><td>{ui.status_chip(r["status"])}</td>'
            f'<td class="num">{int(r.get("credits_amount") or 0)}</td><td>{ui.esc(ui.fmt_date(r.get("created_at"), with_time=True))}</td><td>{ui.esc(ui.fmt_date(r.get("completed_at"), with_time=True)) if r.get("completed_at") else "—"}</td></tr>'
        )
    st.markdown(
        '<div class="ga-table-wrap"><table class="ga-table"><thead><tr><th>ID</th><th>Item</th><th>Requester</th><th>Contributor</th><th>Status</th><th style="text-align:right;">Credits</th><th>Requested</th><th>Completed</th></tr></thead><tbody>'
        + "".join(rows) + "</tbody></table></div>"
        + (f'<p class="ga-caption" style="margin-top:6px;">Showing the 60 most recent of {len(requests)} requests.</p>' if len(requests) > 60 else ""),
        unsafe_allow_html=True,
    )


def _render_users() -> None:
    users = analytics.list_users_with_details()
    rows = []
    for u in users:
        child = f"{u['child_name']} · {float(u['child_age']):g}y · {float(u['child_height']):g} cm" if u.get("child_name") else "—"
        rows.append(
            f'<tr><td><b>{ui.esc(u["name"])}</b><br/><span class="ga-caption">{ui.esc(u["email"])}</span></td>'
            f'<td>{ui.chip(u["role"].title(), "green" if u["role"] == "parent" else "gold")}</td><td>{ui.esc(u["location"])}</td>'
            f'<td>{ui.esc(child)}</td><td class="num">{int(u["credit_balance"])}</td><td class="num">{int(u["completed_exchanges"])}</td><td class="num">{int(u["listings"])}</td>'
            f'<td>{ui.esc(ui.fmt_date(u["created_at"]))}</td></tr>'
        )
    st.markdown(
        '<div class="ga-table-wrap"><table class="ga-table"><thead><tr><th>Account</th><th>Role</th><th>Location</th><th>Child profile</th><th style="text-align:right;">Balance</th><th style="text-align:right;">Completed</th><th style="text-align:right;">Listings</th><th>Joined</th></tr></thead><tbody>'
        + "".join(rows) + "</tbody></table></div>"
        '<p class="ga-caption" style="margin-top:6px;">Password hashes and child measurements are intentionally not shown in this admin view.</p>',
        unsafe_allow_html=True,
    )


def _render_ledger() -> None:
    with database.connection() as conn:
        ledger_total = int(conn.execute("SELECT COALESCE(SUM(amount), 0) FROM credit_transactions").fetchone()[0])
        wallet_total = int(conn.execute("SELECT COALESCE(SUM(credit_balance), 0) FROM users").fetchone()[0])
        tx_count = int(conn.execute("SELECT COUNT(*) FROM credit_transactions").fetchone()[0])
        negatives = int(conn.execute("SELECT COUNT(*) FROM users WHERE credit_balance < 0").fetchone()[0])
    reconciled = ledger_total == wallet_total and negatives == 0
    st.markdown(
        f'<div class="ga-callout" style="margin-bottom:12px;"><span>{"✓" if reconciled else "!"}</span><div>'
        f'<strong>Ledger reconciliation: {"balanced" if reconciled else "MISMATCH"}.</strong> Sum of all ledger entries = <b>{ledger_total} credits</b> · '
        f'sum of all user wallet balances = <b>{wallet_total} credits</b> · {tx_count} ledger entries · {negatives} negative balances. '
        f'Every exchange posts the receiver debit and contributor credit in the same transaction as the status updates.</div></div>',
        unsafe_allow_html=True,
    )
    transactions = analytics.list_all_transactions(limit=150)
    if not transactions:
        ui.empty_state("No ledger entries yet", "Credit activity will appear once accounts or exchanges exist.", tone="sage")
        return
    df = pd.DataFrame([
        {"Date": ui.fmt_date(t["created_at"], with_time=True), "User": t["user_name"], "Type": t["tx_type"],
         "Description": t["description"], "Item": t.get("product_title") or "—", "Credits": int(t["amount"])}
        for t in transactions
    ])
    st.dataframe(df, hide_index=True, width="stretch", column_config={"Credits": st.column_config.NumberColumn(format="%+d")})
    st.download_button("Download full ledger extract (CSV)", data=df.to_csv(index=False).encode("utf-8"),
                       file_name="growagain_all_transactions.csv", mime="text/csv")


def _render_demo_tab(admin: dict) -> None:
    c1, c2 = st.columns([1.05, 0.95], gap="large")
    with c1:
        st.markdown(
            f"""
            <div class="ga-card">
              <span class="ga-eyebrow">Demo mode</span>
              <h3 style="font-size:1.45rem;margin:12px 0 8px;">Accounts &amp; credentials</h3>
              <p class="ga-caption" style="margin-bottom:10px;">All accounts are seeded locally. Passwords are stored only as bcrypt hashes.</p>
              <div class="ga-table-wrap"><table class="ga-table">
                <thead><tr><th>Role</th><th>Name</th><th>Email</th><th>Password</th></tr></thead>
                <tbody>
                  {''.join(f'<tr><td>{ui.esc(a["role"].title())}</td><td>{ui.esc(a["name"])}</td><td><code>{ui.esc(a["email"])}</code></td><td><code>{ui.esc(a["password"])}</code></td></tr>' for a in config.DEMO_ACCOUNTS)}
                </tbody>
              </table></div>
            </div>
            """,
            unsafe_allow_html=True,
        )
    with c2:
        with database.connection() as conn:
            status_rows = conn.execute("SELECT status, COUNT(*) AS n FROM products GROUP BY status").fetchall()
            status_counts = {r["status"]: int(r["n"]) for r in status_rows}
            total_products = int(conn.execute("SELECT COUNT(*) FROM products").fetchone()[0])
            tx_count = int(conn.execute("SELECT COUNT(*) FROM credit_transactions").fetchone()[0])
            chat_count = int(conn.execute("SELECT COUNT(*) FROM chat_messages").fetchone()[0])
        status_html = "".join(
            f'<div style="display:flex;justify-content:space-between;gap:10px;padding:6px 0;border-bottom:1px solid #EFE8D9;font-size:.84rem;"><span>{ui.status_chip(s)}</span><b>{status_counts.get(s, 0)}</b></div>'
            for s in config.PRODUCT_STATUSES
        )
        st.markdown(
            f"""
            <div class="ga-card">
              <span class="ga-eyebrow gold">Workspace data</span>
              <h3 style="font-size:1.45rem;margin:12px 0 4px;">Synthetic dataset snapshot</h3>
              <p class="ga-caption" style="margin-bottom:10px;">{total_products} product rows (seeded {config.DATASET_SIZE} + any new uploads) · {tx_count} ledger entries · {chat_count} GrowBuddy messages.</p>
              {status_html}
              <p class="ga-caption" style="margin-top:10px;">Product images: 168 seeded local SVGs in <code>assets/product_images/</code>; uploaded photos are resized and stored in <code>uploads/products/</code>.</p>
            </div>
            """,
            unsafe_allow_html=True,
        )

    st.markdown(
        '<div class="ga-callout" style="margin:12px 0;"><span>↺</span><div><strong>Reset before each demo:</strong> restores all seeded users, children, listings, credits, badges and history, clears uploaded photos and chat logs. '
        'Use it between judging sessions for a consistent five-minute flow.</div></div>',
        unsafe_allow_html=True,
    )
    b1, b2, _ = st.columns([1.2, 1.2, 2.6])
    with b1:
        if st.button("Reset demo data…", key="admin_reset_btn", type="primary", width="stretch"):
            dialogs.reset_dialog()
    with b2:
        if st.button("Open Impact Dashboard", key="admin_dash_btn", width="stretch"):
            st.session_state["page"] = "dashboard"
            st.rerun()


def render(user: dict | None) -> None:
    if user is None:
        st.session_state["page"] = "auth"
        st.rerun()
        return
    if user["role"] != "admin":
        st.markdown(
            '<div class="ga-empty"><h3>Administrator access required</h3><p>This area is for the GrowAgain admin account. Sign out and use the demo admin credentials (admin@growagain.demo / Admin@123) to review contributions and audit the ledger.</p></div>',
            unsafe_allow_html=True,
        )
        if st.button("← Back to my home", key="admin_no_access", type="primary"):
            st.session_state["page"] = "home"
            st.rerun()
        return

    metrics = analytics.get_admin_metrics()
    ui.page_header(
        "Admin panel",
        "Keep the circle trustworthy.",
        "Review contributions, watch the exchange workflow, verify that balances reconcile with the ledger, and reset the demo between judging sessions.",
    )
    ui.metrics_grid([
        {"label": "Pending approvals", "value": str(metrics["pending_approvals"]), "sub": "Contributions waiting for review", "icon": "✓", "tone": "gold" if metrics["pending_approvals"] else "green"},
        {"label": "Active requests", "value": str(metrics["active_requests"]), "sub": "Pending or accepted, not yet completed", "icon": "⇄", "tone": ""},
        {"label": "Completed exchanges", "value": str(metrics["completed_exchanges"]), "sub": f"{metrics['available_items']} items available now", "icon": "↺", "tone": "dark"},
        {"label": "Credits in wallets", "value": str(metrics["credits_in_wallets"]), "sub": f"{metrics['parents']} parents + 1 admin · {metrics['total_items']} total listings", "icon": "◉", "tone": "peach"},
    ])

    tab_queue, tab_requests, tab_users, tab_ledger, tab_demo = st.tabs([
        f"Contribution queue ({metrics['pending_approvals']})", "Exchange requests", "Users & wallets", "Credit ledger", "Demo & data",
    ])
    with tab_queue:
        _render_queue(user)
    with tab_requests:
        _render_requests()
    with tab_users:
        _render_users()
    with tab_ledger:
        _render_ledger()
    with tab_demo:
        _render_demo_tab(user)
