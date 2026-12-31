"""Growth Credit Wallet — balance, pending credits, reward rules and ledger."""
from __future__ import annotations

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

import config
from modules import analytics, credits, exchange, ui


def _flow_chart(wallet: dict) -> go.Figure:
    labels = ["Welcome bonus", "Earned", "Redeemed", "Pending (locked)", "Spendable"]
    values = [wallet["welcome_credits"], wallet["earned_credits"], wallet["redeemed_credits"], wallet["pending_credits"], wallet["balance"]]
    colors = ["#6DA7DE", "#2E7D5B", "#E58770", "#E8B54B", "#143D2B"]
    fig = go.Figure(go.Bar(
        x=values, y=labels, orientation="h", marker=dict(color=colors, cornerradius=8),
        text=[str(v) for v in values],
        textposition="outside", cliponaxis=False,
        customdata=["added", "added", "spent", "pending (not spendable yet)", "spendable"],
        hovertemplate="%{y}: %{x} credits (%{customdata})<extra></extra>",
    ))
    fig.update_layout(
        paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
        font=dict(family="Segoe UI, sans-serif", color="#3D5345", size=12),
        margin=dict(l=112, r=46, t=10, b=40), height=278, showlegend=False,
        xaxis=dict(gridcolor="#EFE8D9", zeroline=False, title="Credits", automargin=True),
        yaxis=dict(autorange="reversed", automargin=True),
    )
    return fig


def render(user: dict | None) -> None:
    if user is None:
        st.session_state["page"] = "auth"
        st.rerun()
        return
    if user["role"] != "parent":
        st.markdown('<div class="ga-callout warn"><span>⚙</span><div>The Credit Wallet belongs to parent accounts. Sign in with a parent demo account, or view all ledger entries in the Admin Panel.</div></div>', unsafe_allow_html=True)
        return

    uid = int(user["id"])
    wallet = credits.get_wallet_summary(uid)
    transactions = credits.get_transactions(uid)
    own = exchange.list_my_products(uid)
    pending_items = [p for p in own if p["status"] in ("Pending Approval", "Available", "Requested", "Accepted") and int(p["credit_cost"]) > 0]

    ui.page_header(
        "Credit wallet",
        "Kindness, accounted for.",
        "Growth Credits are the platform's internal reward unit. They have no cash value — they simply let you thank the parent who passed an item on.",
    )

    st.markdown(
        f"""
        <div class="ga-wallet-hero" style="margin-bottom:14px;">
          <div>
            <span class="ga-eyebrow light">Spendable balance</span>
            <div class="ga-wallet-balance" style="margin-top:12px;">{wallet['balance']}<span>Growth Credits</span></div>
            <div class="ga-wallet-sub">You can request any available item priced at or below <b>{wallet['balance']} credits</b>. Credits are deducted only when you confirm a handover.</div>
          </div>
          <div class="ga-wallet-side">
            <div class="ga-wallet-mini"><div class="k">Pending contributions</div><div class="v">{wallet['pending_credits']}</div><div class="s">Locked in {wallet['pending_item_count']} active listing(s)</div></div>
            <div class="ga-wallet-mini"><div class="k">Earned · confirmed</div><div class="v">{wallet['earned_credits']}</div><div class="s">Credits received from exchanges</div></div>
            <div class="ga-wallet-mini"><div class="k">Redeemed</div><div class="v">{wallet['redeemed_credits']}</div><div class="s">Credits spent on items received</div></div>
            <div class="ga-wallet-mini"><div class="k">Completed exchanges</div><div class="v">{wallet['completed_exchanges']}</div><div class="s">As receiver or contributor</div></div>
          </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    if wallet["pending_credits"] > 0:
        st.markdown(
            f'<div class="ga-callout" style="margin-bottom:12px;"><span>◌</span><div><strong>{wallet["pending_credits"]} credits are pending, not yet spendable.</strong> '
            f'They come from {wallet["pending_item_count"]} active listing(s). If a request is accepted and the handover is confirmed, those credits move from the receiver to you. '
            'If a listing is declined or never exchanged, nothing is added.</div></div>',
            unsafe_allow_html=True,
        )

    left, right = st.columns([1.05, 1.0], gap="large")
    with left:
        with st.container(key="ga_insight_wallet_flow"):
            st.markdown(
                '<div class="ga-insight-head"><h4>Where your credits come from</h4>'
                '<p>Welcome bonus + earned − redeemed = spendable balance. Pending credits sit outside the balance until a handover is confirmed.</p></div>',
                unsafe_allow_html=True,
            )
            st.plotly_chart(_flow_chart(wallet), width="stretch", theme=None, config={"displayModeBar": False})
    with right:
        st.markdown('<span class="ga-eyebrow">Reward chart · set by the platform</span><h3 style="font-size:1.35rem;margin:10px 0 10px;">What each contribution earns</h3>', unsafe_allow_html=True)
        st.markdown(ui.reward_grid(), unsafe_allow_html=True)
        st.markdown(
            f'<div class="ga-disclaimer" style="margin-top:12px;"><b>Rules:</b> Donations cost and earn 0 credits. New parents receive a {config.WELCOME_CREDITS}-credit welcome bonus; seeded demo parents start with {config.DEMO_STARTER_CREDITS + 25} or similar history-adjusted balances. '
            'Credits are non-cash, non-transferable between users, and every change is written to an append-only ledger inside the same transaction as the exchange status update.</div>',
            unsafe_allow_html=True,
        )

    st.markdown("<div style='height:14px'></div>", unsafe_allow_html=True)
    tab_ledger, tab_pending, tab_rules = st.tabs(["Transaction ledger", "Pending contributions", "How the economy works"])

    with tab_ledger:
        if not transactions:
            ui.empty_state("No transactions yet", "Your welcome bonus and exchange activity will appear in this ledger.", tone="sage")
        else:
            df = pd.DataFrame([
                {
                    "Date": ui.fmt_date(t["created_at"], with_time=True),
                    "Type": t.get("type_label", t["tx_type"]),
                    "Description": t["description"],
                    "Item": t.get("product_title") or "—",
                    "Credits": int(t["amount"]),
                }
                for t in transactions
            ])
            st.dataframe(
                df, hide_index=True, width="stretch",
                column_config={
                    "Date": st.column_config.TextColumn(width="medium"),
                    "Description": st.column_config.TextColumn(width="large"),
                    "Credits": st.column_config.NumberColumn(format="%+d"),
                },
            )
            csv_bytes = df.to_csv(index=False).encode("utf-8")
            d1, d2, _ = st.columns([1.1, 1.1, 2.8])
            with d1:
                st.download_button("Download ledger (CSV)", data=csv_bytes, file_name="growagain_credit_ledger.csv", mime="text/csv", width="stretch")
            with d2:
                st.caption(f"{len(transactions)} ledger entr{'y' if len(transactions) == 1 else 'ies'} · newest first")

    with tab_pending:
        if not pending_items:
            ui.empty_state("Nothing pending", "Active Exchange listings with a credit value will show here until they are exchanged.", tone="sage")
        else:
            rows = "".join(
                f'<tr><td><b>{ui.esc(p["title"])}</b><br/><span class="ga-caption">{ui.esc(p["product_code"])} · {ui.esc(p["category"])} · size {ui.esc(p["size_label"])}</span></td>'
                f'<td>{ui.status_chip(p["status"])}</td><td class="num">{int(p["credit_cost"])}</td></tr>'
                for p in pending_items
            )
            st.markdown(
                f'<div class="ga-table-wrap"><table class="ga-table"><thead><tr><th>Listing</th><th>Status</th><th style="text-align:right;">Credits if exchanged</th></tr></thead><tbody>{rows}</tbody></table></div>',
                unsafe_allow_html=True,
            )
            st.caption(f"Total pending: {sum(int(p['credit_cost']) for p in pending_items)} credits across {len(pending_items)} listing(s). Pending Approval items only unlock after admin approval AND a confirmed handover.")

    with tab_rules:
        st.markdown(
            f"""
            <div class="ga-grid-2">
              <div class="ga-feature"><div class="ga-feature-icon gold">◉</div><h3>1 · Earn from confirmed exchanges</h3><p>When you list an item in Exchange mode, the platform assigns a fixed reward by category. It becomes spendable only after the contributor accepts a request and either parent confirms the handover.</p></div>
              <div class="ga-feature"><div class="ga-feature-icon">⇄</div><h3>2 · Spend at confirmation, not before</h3><p>Requesting is free. If you cancel while a request is pending, nothing changes. At the moment the exchange is confirmed, the receiver's credits are debited and the contributor is credited in one atomic transaction.</p></div>
              <div class="ga-feature"><div class="ga-feature-icon peach">♻</div><h3>3 · Donations are always free</h3><p>Items marked Donate cost 0 credits and earn 0 credits. They let any parent request an item regardless of balance, and they still count as a successful exchange on the impact dashboard.</p></div>
              <div class="ga-feature"><div class="ga-feature-icon sky">✓</div><h3>4 · No cash, no top-ups</h3><p>Credits cannot be bought or withdrawn. Two parents never share a balance. A database CHECK keeps balances non-negative, and a separate ledger records every movement for audit.</p></div>
            </div>
            """,
            unsafe_allow_html=True,
        )

    b1, b2, _ = st.columns([1.2, 1.2, 2.6])
    with b1:
        if st.button("Find items within my credits  →", key="wallet_find", type="primary", width="stretch"):
            st.session_state["page"] = "marketplace"
            st.rerun()
    with b2:
        if st.button("Upload an item to earn", key="wallet_upload", width="stretch"):
            st.session_state["page"] = "upload"
            st.rerun()
