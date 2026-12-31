"""GrowBuddy AI — local, rule-based retail agent with a visible action trace."""
from __future__ import annotations

import os

import streamlit as st

import config
from modules import analytics, assistant, authentication, credits, exchange, product_ui, ui

PROMPT_IDEAS = [
    ("👕", "Needs a T-shirt", "My child is 6 years old and needs a T-shirt."),
    ("👟", "Find footwear", "Show footwear suitable for my child."),
    ("◉", "Within my credits", "Find clothes within my credits."),
    ("♻", "What to donate?", "What clothes should I donate?"),
    ("↗", "Predict future size", "Predict my child's future size."),
    ("✦", "Credits I can earn", "How many credits can I earn?"),
]


def _process_pending(user_id: int) -> None:
    pending = st.session_state.get("gb_pending")
    if not pending:
        return
    assistant.save_message(user_id, "user", pending)
    try:
        result = assistant.respond(pending, user_id)
    except Exception as exc:  # keep the chat usable even if something unexpected happens
        result = {"reply": f"I hit an unexpected problem while handling that: {exc}", "metadata": {"intent": "fallback", "steps": []}}
    assistant.save_message(user_id, "assistant", result["reply"], result.get("metadata") or {})
    st.session_state["gb_pending"] = None
    st.rerun()


def _handle_quick_action(msg_id: int, idx: int, action: dict) -> None:
    page = action.get("page")
    if page == "growbuddy":
        st.session_state["gb_pending"] = "My child is 6 years old and needs a T-shirt."
    else:
        st.session_state["page"] = page or "home"
    st.rerun()


def _render_shortlist(msg_id: int, meta: dict, user_id: int) -> None:
    product_ids = meta.get("product_ids") or []
    if not product_ids:
        return
    products = []
    for pid in product_ids:
        product = exchange.get_product(int(pid))
        if product:
            products.append(product)
    if not products:
        return
    st.markdown(
        '<div style="margin:2px 0 10px;display:flex;align-items:center;gap:8px;flex-wrap:wrap;">'
        '<span class="ga-eyebrow">GrowBuddy shortlist · live inventory</span>'
        '<span class="ga-caption">Open a match to see the score breakdown and send a request.</span></div>',
        unsafe_allow_html=True,
    )
    scores = {int(s["id"]): s for s in (meta.get("shortlist") or []) if s.get("id") is not None}
    cols = st.columns(len(products))
    for idx, product in enumerate(products):
        pid = int(product["id"])
        with cols[idx]:
            with st.container(key=f"pcard-gb-{msg_id}-{pid}"):
                card_item = dict(product)
                card_item.update(scores.get(pid, {}))
                st.markdown(ui.product_card_html(card_item, show_explanation=True, badge_prefix=f"#{idx + 1}"), unsafe_allow_html=True)
                status = product["status"]
                label = "Open match →" if status == "Available" else f"View ({status})"
                if st.button(label, key=f"gb_open_{msg_id}_{pid}", type="primary" if idx == 0 and status == "Available" else "secondary", width="stretch"):
                    product_ui.open_product(pid)
                    st.rerun()


def _render_history(user_id: int) -> None:
    history = assistant.get_chat_history(user_id, limit=120)
    if not history:
        st.markdown(
            """
            <div class="ga-chat-welcome">
              <span class="ga-eyebrow">Local, deterministic, explainable</span>
              <h3 style="margin-top:10px;">Hi, I'm GrowBuddy. What does your child need today?</h3>
              <p>I understand everyday words, check your saved child profile and search live listings before I answer. Every step I take is shown right here — no API keys, no invented products.</p>
            </div>
            """,
            unsafe_allow_html=True,
        )
        return

    for i, msg in enumerate(history):
        role = msg["role"]
        meta = msg.get("metadata") or {}
        is_latest = i == len(history) - 1
        avatar = "🌱" if role == "assistant" else None
        with st.chat_message(role, avatar=avatar):
            st.markdown(msg["content"])
            if role != "assistant":
                continue
            steps = meta.get("steps") or []
            if steps:
                expander_label = f"Agent trace · {len(steps)} step{'s' if len(steps) != 1 else ''}"
                with st.expander(expander_label, expanded=bool(is_latest and len(history) <= 2)):
                    st.markdown(ui.agent_steps_html(steps), unsafe_allow_html=True)
            if is_latest and meta.get("product_ids"):
                _render_shortlist(int(msg["id"]), meta, user_id)
            actions = meta.get("quick_actions") or []
            if actions and is_latest:
                cols = st.columns(len(actions))
                for idx, action in enumerate(actions):
                    with cols[idx]:
                        if st.button(str(action.get("label", "Open")), key=f"gb_qa_{msg['id']}_{idx}",
                                     type="primary" if action.get("tone") == "primary" else "secondary",
                                     width="stretch"):
                            _handle_quick_action(int(msg["id"]), idx, action)


def render(user: dict | None) -> None:
    if user is None:
        st.session_state["page"] = "auth"
        st.rerun()
        return
    uid = int(user["id"])
    if user["role"] != "parent":
        st.markdown(
            '<div class="ga-callout warn"><span>⚙</span><div>GrowBuddy personalises answers using a parent account\'s child profile and wallet. '
            'You are signed in as an administrator — switch to a parent demo account to chat.</div></div>',
            unsafe_allow_html=True,
        )

    _process_pending(uid)

    head_l, head_r = st.columns([3.4, 1.3], vertical_alignment="bottom")
    with head_l:
        ui.page_header(
            "Agentic retail copilot",
            "Ask GrowBuddy",
            "A transparent, rule-based agent that parses your request, checks your child's saved profile, searches real listings and explains every recommendation.",
        )
    with head_r:
        if st.button("Clear chat", key="gb_clear", width="stretch", icon=":material/delete:"):
            assistant.clear_chat(uid)
            ui.flash("info", "Chat history cleared.")
            st.rerun()

    # Optional status banner
    if user["role"] == "parent":
        child = authentication.get_child_profile(uid)
        wallet = credits.get_wallet_summary(uid)
        status_bits = []
        if child:
            status_bits.append(f"<span class='ga-chip green'>Child: {ui.esc(child['name'])} · {child['age_years']:g}y · {child['height_cm']:g} cm</span>")
        else:
            status_bits.append("<span class='ga-chip gold'>No child profile yet</span>")
        status_bits.append(f"<span class='ga-chip gold'>Balance: {wallet['balance']} credits</span>")
        status_bits.append(f"<span class='ga-chip grey'>Pending: {wallet['pending_credits']} credits</span>")
        parser_label = "Parser: local rules" + (" + optional local LLM phrasing" if os.environ.get(config.LOCAL_LLM_URL_ENV) else " (100% offline)")
        status_bits.append(f"<span class='ga-chip sky'>{ui.esc(parser_label)}</span>")
        st.markdown(f'<div style="display:flex;flex-wrap:wrap;gap:6px;margin-bottom:14px;">{"".join(status_bits)}</div>', unsafe_allow_html=True)

    main_col, side_col = st.columns([1.95, 0.85], gap="large")

    with main_col:
        st.markdown('<div class="ga-caption" style="margin-bottom:6px;font-weight:700;letter-spacing:.04em;text-transform:uppercase;color:#2E7D5B;">Try a prompt</div>', unsafe_allow_html=True)
        rows = [PROMPT_IDEAS[:2], PROMPT_IDEAS[2:4], PROMPT_IDEAS[4:6]]
        for row_idx, row in enumerate(rows):
            cols = st.columns(len(row))
            for col_idx, (glyph, label, message) in enumerate(row):
                with cols[col_idx]:
                    if st.button(f"{glyph} {label}", key=f"gb_idea_{row_idx}_{col_idx}", width="stretch"):
                        st.session_state["gb_pending"] = message
                        st.rerun()

        _render_history(uid)

        prompt = st.chat_input("Ask GrowBuddy about clothes, credits, donations or growth…")
        if prompt:
            st.session_state["gb_pending"] = prompt
            st.rerun()

    with side_col:
        with st.container(key="ga_gb_side"):
            meta_activity = analytics.get_recent_activities(uid, limit=5)
            child = authentication.get_child_profile(uid) if user["role"] == "parent" else None
            act_html = "".join(
                f'<div class="ga-activity-item"><b>{ui.esc(a["detail"])}</b><div class="ga-activity-time">{ui.esc(ui.time_ago(a["created_at"]))}</div></div>'
                for a in meta_activity
            ) or '<p class="ga-caption">Your requests, uploads and exchanges will appear here.</p>'
            st.markdown(
                f"""
                <div class="ga-insight">
                  <h4>How GrowBuddy thinks</h4>
                  <p>No black box. Each reply runs the same visible pipeline:</p>
                  <ol style="padding-left:18px;margin:8px 0 0;">
                    <li><b>Parse</b> — regex rules extract age, category, size, budget, location and condition.</li>
                    <li><b>Check</b> — reads your saved child profile and wallet from SQLite.</li>
                    <li><b>Act</b> — calls the recommender, growth forecaster, wallet or exchange tools.</li>
                    <li><b>Explain</b> — replies with grounded reasons and the exact steps taken.</li>
                  </ol>
                </div>
                <div class="ga-insight">
                  <h4>What I can help with</h4>
                  <p>👕 Find clothes &amp; footwear by fit, budget or location<br/>
                  ↻ Recommend what to donate next<br/>
                  ↗ Estimate height &amp; size in 3 and 6 months<br/>
                  ◉ Explain credit rewards, balance and pending credits<br/>
                  ⇄ Check incoming requests and confirmations</p>
                </div>
                <div class="ga-insight">
                  <h4>Your recent activity</h4>
                  {act_html}
                </div>
                """,
                unsafe_allow_html=True,
            )
            st.markdown(
                '<div class="ga-disclaimer" style="margin-top:12px;"><b>Honest AI note:</b> GrowBuddy is a deterministic rule-based agent, not a large language model. '
                'It only reports data from this local database and can make mistakes parsing unusual phrasing. Growth estimates are experimental, not medical advice.</div>',
                unsafe_allow_html=True,
            )

    product_ui.maybe_show_product_dialog(user)
