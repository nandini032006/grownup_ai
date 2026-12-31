"""Premium public homepage and personalised logged-in home."""
from __future__ import annotations

import streamlit as st

import config
from modules import analytics, authentication, credits, dialogs, exchange, growth_prediction, seed, ui


def _start_demo(email: str = config.DEMO_MAIN_EMAIL, page: str = "home") -> None:
    from pages.auth import demo_login
    demo_login(email, page)


def _hero_product() -> dict:
    items = exchange.list_all_products(status="Available", category="T-Shirt", limit=1)
    if items:
        return items[0]
    return {"title": "Little Explorer Tee", "size_label": "6-7Y", "credit_cost": 10,
            "image_path": "assets/product_images/fallback.svg", "match_percentage": 96}


def _section_head(eyebrow: str, title: str, lead: str, tone: str = "", anchor: str = "") -> None:
    anchor_attr = f' id="{anchor}"' if anchor else ""
    st.markdown(
        f'<div class="ga-section ga-section-head"{anchor_attr}><span class="ga-eyebrow {tone}">{ui.esc(eyebrow)}</span>'
        f'<h2 class="ga-section-title">{title}</h2><p class="ga-section-lead">{ui.esc(lead)}</p></div>',
        unsafe_allow_html=True,
    )


def _render_landing() -> None:
    summary = analytics.get_impact_summary()
    product = _hero_product()
    img_uri = ui.image_data_uri(product.get("image_path"))

    # ---- Public top bar -----------------------------------------------------
    with st.container(key="ga_topbar"):
        c_logo, c_demo, c_signin, c_join = st.columns([5.2, 1.15, 0.9, 1.05], vertical_alignment="center")
        with c_logo:
            st.markdown(f'<div class="ga-topbar-logo">{ui.logo_inline()}</div>', unsafe_allow_html=True)
        with c_demo:
            if st.button("Try live demo", key="top_demo", type="primary", width="stretch"):
                _start_demo()
        with c_signin:
            if st.button("Sign in", key="top_signin", width="stretch"):
                st.session_state["page"] = "auth"
                st.session_state["auth_tab"] = "login"
                st.rerun()
        with c_join:
            if st.button("Join free", key="top_join", width="stretch"):
                st.session_state["page"] = "auth"
                st.session_state["auth_tab"] = "register"
                st.rerun()

    # ---- Hero ----------------------------------------------------------------
    st.markdown(
        f"""
        <div class="ga-hero">
          <div class="ga-hero-grid">
            <div>
              <span class="ga-eyebrow">Agentic AI × Circular children's retail</span>
              <h1>Small Clothes.<br/><em>Big Impact.</em></h1>
              <p class="ga-hero-sub">{ui.esc(config.SUBTITLE)} GrowBuddy understands your child's growth, finds the right fit from real inventory and guides every exchange — from first request to Growth Credits.</p>
              <div class="ga-hero-points">
                <span><i class="ga-tick">✓</i> Free demo, no signup</span>
                <span><i class="ga-tick">✓</i> Runs locally, no API keys</span>
                <span><i class="ga-tick">✓</i> Explainable AI scores</span>
              </div>
              <div class="ga-hero-note">Built with Python, Streamlit, SQLite and scikit-learn · synthetic demo data</div>
            </div>
            <div class="ga-hero-art" aria-hidden="true">
              <div class="ga-hero-blob"></div>
              <div class="ga-float ga-float-top">
                <div class="ga-float-icon">↗</div>
                <div>+10 credits<small>unlocked on confirmed exchange</small></div>
              </div>
              <div class="ga-mock-card">
                <div class="ga-mock-head">
                  <span class="ga-mock-label">GrowBuddy match</span>
                  <span class="ga-mock-score">96% match</span>
                </div>
                <div class="ga-mock-img"><img src="{img_uri}" alt="Local SVG illustration of a children's T-shirt"/></div>
                <div class="ga-mock-body">
                  <div class="ga-mock-title">{ui.esc(product.get("title", "Little Explorer Tee"))}</div>
                  <div class="ga-mock-meta">
                    <span class="ga-chip green">Size {ui.esc(product.get("size_label", "6-7Y"))}</span>
                    <span class="ga-chip gold">{int(product.get("credit_cost") or 10)} credits</span>
                    <span class="ga-chip grey">Gachibowli</span>
                  </div>
                  <div class="ga-mock-reason">“Measurements fit Aarav's profile, the tee is in great condition and it fits your credits.”</div>
                </div>
              </div>
              <div class="ga-float ga-float-bottom">
                <div class="ga-float-icon">↗</div>
                <div>6-month outlook<small>118 cm → ~121.7 cm · experimental</small></div>
              </div>
            </div>
          </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    # Hero CTA buttons
    b1, b2, _ = st.columns([1.15, 1.4, 2.65])
    with b1:
        if st.button("Try the live demo  →", key="hero_demo", type="primary", width="stretch"):
            _start_demo()
    with b2:
        if st.button("Create account", key="hero_join", width="stretch"):
            st.session_state["page"] = "auth"
            st.session_state["auth_tab"] = "register"
            st.rerun()

    # ---- Live workspace stats -------------------------------------------------
    st.markdown(
        f"""
        <div class="ga-section" id="impact">
          <div class="ga-section-head">
            <span class="ga-eyebrow">Sustainable retail, measured honestly</span>
            <h2 class="ga-section-title">A live impact ledger — not a vanity metric.</h2>
            <p class="ga-section-lead">These numbers come straight from this demo workspace. Actual exchanges and credit flows are counted from database rows; environmental savings are clearly labelled estimates.</p>
          </div>
          <div class="ga-stats-band">
            <div class="ga-stat-tile"><span class="ga-est-chip ga-actual-chip">Actual</span><div class="ga-stat-value">{summary['successful_exchanges']}</div><div class="ga-stat-label">Successful exchanges</div><div class="ga-stat-note">Completed handovers with credits and status updated atomically.</div></div>
            <div class="ga-stat-tile"><span class="ga-est-chip ga-actual-chip">Actual</span><div class="ga-stat-value">{summary['available_items']}</div><div class="ga-stat-label">Items available now</div><div class="ga-stat-note">From {summary['total_contributed_items']} accepted contributions across {summary['total_parents']} demo parents.</div></div>
            <div class="ga-stat-tile"><span class="ga-est-chip">Estimate</span><div class="ga-stat-value">{summary['estimated_waste_avoided_kg']:g} kg</div><div class="ga-stat-label">Textile waste avoided</div><div class="ga-stat-note">Illustrative per-category weights applied to completed exchanges.</div></div>
            <div class="ga-stat-tile"><span class="ga-est-chip ga-actual-chip">Actual</span><div class="ga-stat-value">{summary['credits_circulated']}</div><div class="ga-stat-label">Growth Credits circulated</div><div class="ga-stat-note">Moved from receivers to contributors on confirmed exchanges.</div></div>
          </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    # ---- Problem / solution ---------------------------------------------------
    _section_head("Why we built GrowAgain", "Kids grow. <em>Closets don't keep up.</em>".replace("<em>", "<span style='color:var(--green);font-style:italic'>").replace("</em>", "</span>"),
                  "Between ages 3 and 10, clothing and footwear are outgrown again and again. GrowAgain treats that constant change as a matching problem — not just a donation bin.")
    st.markdown(
        """
        <div class="ga-grid-3">
          <div class="ga-feature">
            <div class="ga-feature-icon">↗</div>
            <h3>Outgrown in months</h3>
            <p>Small feet become bigger feet, sleeves get short and shoes pinch. Good-quality items are set aside while they still have plenty of wear left.</p>
          </div>
          <div class="ga-feature">
            <div class="ga-feature-icon peach">⌕</div>
            <h3>Manual search is exhausting</h3>
            <p>Resale and donation platforms make parents scroll, guess sizes and message strangers. Growth stage, measurements and budget rarely shape the results.</p>
          </div>
          <div class="ga-feature">
            <div class="ga-feature-icon gold">◉</div>
            <h3>Affordability meets waste</h3>
            <p>Families overspend on short-lived essentials while other families need affordable options. Growth Credits turn outgrown value into buying power.</p>
          </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    # ---- How it works ----------------------------------------------------------
    _section_head("How it works", "Four steps from <span style='color:var(--green);font-style:italic'>“they grew again”</span> to a circular wardrobe.",
                  "Every step is a working feature in this prototype — not a mocked-up button.", anchor="how-it-works")
    st.markdown(
        """
        <div class="ga-grid-4">
          <div class="ga-step"><div class="ga-step-num">1</div><h3>Tell GrowBuddy</h3><p>Ask in everyday words: “My child is 6 and needs a T-shirt.” The local parser extracts age, size, category, budget and location.</p></div>
          <div class="ga-step"><div class="ga-step-num">2</div><h3>Get ranked matches</h3><p>The recommender scores measurements (45%), category (25%), condition (15%) and affordability (15%) — then explains each pick.</p></div>
          <div class="ga-step"><div class="ga-step-num">3</div><h3>Exchange with confidence</h3><p>Request an item, let the contributor accept, then confirm the handover. Only one live request can exist per item.</p></div>
          <div class="ga-step"><div class="ga-step-num">4</div><h3>Earn & measure impact</h3><p>Growth Credits move atomically from receiver to contributor. The impact dashboard and ledger refresh instantly.</p></div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    # ---- AI features -------------------------------------------------------------
    _section_head("AI under the hood", "Useful intelligence, <span style='color:var(--green);font-style:italic'>honestly explained.</span>",
                  "GrowAgain combines a rule-based agent, scikit-learn preprocessing, regression forecasting and a transactional credit economy. We show our workings instead of hiding behind a black box.", anchor="ai")
    st.markdown(
        """
        <div class="ga-grid-3">
          <div class="ga-feature"><div class="ga-feature-icon">◈</div><h3>GrowBuddy Agent</h3><p>Conversational interface with real actions: profile checks, inventory search, ranking, credit reads, growth forecasts and exchange guidance. A local regex parser drives it — not an LLM.</p><span class="ga-feature-tag">Visible action trace</span></div>
          <div class="ga-feature"><div class="ga-feature-icon gold">◎</div><h3>Hybrid Recommender</h3><p>MinMaxScaler normalizes measurements, condition and affordability. OneHotEncoder + cosine similarity handles category fit. Incompatible categories are filtered before ranking.</p><span class="ga-feature-tag">Explainable match %</span></div>
          <div class="ga-feature"><div class="ga-feature-icon sky">↗</div><h3>Growth Forecasting</h3><p>LinearRegression estimates growth velocity from logged height measurements, with transparent 3–8 cm/year guardrails. Outputs a 3-month and 6-month height and size outlook.</p><span class="ga-feature-tag">Experimental estimates</span></div>
          <div class="ga-feature"><div class="ga-feature-icon peach">◉</div><h3>Smart Credit Wallet</h3><p>Pending contribution credits stay separate from spendable balance. Credits release only on confirmed exchanges, inside the same SQLite transaction as the status update.</p><span class="ga-feature-tag">Atomic ledger</span></div>
          <div class="ga-feature"><div class="ga-feature-icon lilac">⇄</div><h3>Exchange State Machine</h3><p>Available → Requested → Accepted → Exchanged. A partial unique index and guarded updates prevent duplicate requests and double spending.</p><span class="ga-feature-tag">Validated workflow</span></div>
          <div class="ga-feature"><div class="ga-feature-icon">▤</div><h3>Impact Analytics</h3><p>Plotly charts track category exchanges and monthly trends. Actual counts are separated from estimated money saved and textile waste avoided.</p><span class="ga-feature-tag">Actuals vs estimates</span></div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    # ---- Impact band ---------------------------------------------------------------
    st.markdown(
        f"""
        <div class="ga-impact-band">
          <div class="ga-impact-grid">
            <div>
              <span class="ga-eyebrow light">Circular economy, with receipts</span>
              <h2>Every confirmed exchange moves credits and updates the ledger.</h2>
              <p>GrowAgain is designed for the five minutes a parent actually has: ask, match, request, confirm, done. The impact dashboard records what happened and estimates what it likely kept out of waste.</p>
              <div class="ga-impact-points">
                <div class="ga-impact-point"><i class="ga-tick">✓</i><span><b>{summary['successful_exchanges']} recorded exchanges</b> across {summary['total_contributed_items']} accepted contributions.</span></div>
                <div class="ga-impact-point"><i class="ga-tick">✓</i><span><b>{summary['credits_circulated']} credits circulated</b> through completed exchanges — donations stay free.</span></div>
                <div class="ga-impact-point"><i class="ga-tick">✓</i><span><b>{ui.inr(summary['estimated_money_saved_inr'])} estimated value kept in use</b> from original listing prices (estimate).</span></div>
                <div class="ga-impact-point"><i class="ga-tick">✓</i><span><b>{summary['estimated_waste_avoided_kg']:g} kg estimated textile waste avoided</b> using illustrative category weights.</span></div>
              </div>
            </div>
            <div class="ga-impact-visual">
              <div class="ga-impact-mini"><b>{summary['donations_completed']}</b><span>Free donations completed</span></div>
              <div class="ga-impact-mini"><b>{summary['credit_exchanges']}</b><span>Credit-based exchanges</span></div>
              <div class="ga-impact-mini"><b>{len(config.CATEGORIES)}</b><span>Children's categories supported</span></div>
              <div class="ga-impact-mini"><b>0</b><span>External APIs or keys required</span></div>
            </div>
          </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    # ---- CTA -------------------------------------------------------------------------
    st.markdown(
        """
        <div class="ga-cta-band">
          <span class="ga-eyebrow">Your five-minute judge tour</span>
          <h2>See GrowBuddy turn a sentence into a circular exchange.</h2>
          <p>One click signs you in as Priya, parent of 6-year-old Aarav. Ask for a T-shirt, request a match, accept it as the contributor, confirm handover, then watch the wallet and impact dashboard update.</p>
        </div>
        """,
        unsafe_allow_html=True,
    )
    c1, c2, _ = st.columns([1.2, 1.15, 3.2])
    with c1:
        if st.button("Start the 5-minute demo  →", key="cta_demo", type="primary", width="stretch"):
            _start_demo()
    with c2:
        if st.button("Sign in with an account", key="cta_signin", width="stretch"):
            st.session_state["page"] = "auth"
            st.session_state["auth_tab"] = "login"
            st.rerun()

    st.markdown(
        f'<div class="ga-footer"><div><b>GrowAgain AI</b> · Small Clothes. Big Impact. · Built for a hackathon prototype.</div>'
        f'<div>Synthetic demo listings · experimental growth estimates (not medical advice) · estimates labelled clearly.</div></div>',
        unsafe_allow_html=True,
    )


def _render_logged_in(user: dict) -> None:
    uid = int(user["id"])
    if user["role"] == "admin":
        _render_admin_home(user)
        return

    child = authentication.get_child_profile(uid)
    wallet = credits.get_wallet_summary(uid)
    own = exchange.list_my_products(uid)
    active_count = sum(1 for p in own if p["status"] in ("Pending Approval", "Available", "Requested", "Accepted"))
    sold = sum(1 for p in own if p["status"] == "Exchanged")
    pending_requests = exchange.count_incoming_pending(uid)
    activities = analytics.get_recent_activities(uid, limit=5)

    if child:
        child_size = growth_prediction.size_for_height(float(child["height_cm"]))["code"]
        child_line = f"{child['name']} is {child['age_years']:g} years old, {child['height_cm']:g} cm tall and currently in size band <b>{child_size}</b>."
        child_name = child["name"]
    else:
        child_line = "Add your child's profile so GrowBuddy can personalise fit and growth estimates."
        child_name = "your child"

    st.markdown(
        f"""
        <div class="ga-card dark" style="margin-bottom:14px;">
          <div class="ga-welcome-grid" style="display:grid;grid-template-columns:1.2fr .8fr;gap:26px;align-items:center;">
            <div>
              <span class="ga-eyebrow light">Welcome back · {ui.esc(ui.fmt_date(authentication.get_user(uid)["created_at"]))} member</span>
              <h2 style="font-size:clamp(2rem,3.2vw,3rem);line-height:1.06;margin:14px 0 10px;">Hi {ui.esc(user['name'].split()[0])} — let's keep good clothes in motion.</h2>
              <p style="color:#D5E4D5;font-size:.96rem;line-height:1.65;max-width:620px;">{child_line}</p>
              <div class="ga-guide-card">
                <h4>Your 5-minute judge tour</h4>
                <div class="ga-checklist">
                  <div class="ga-check-item"><span class="ga-check-num">1</span><span>Open <b>GrowBuddy AI</b> and ask: “My child is 6 years old and needs a T-shirt.”</span></div>
                  <div class="ga-check-item"><span class="ga-check-num">2</span><span>Tap <b>Request</b> on a shortlisted match, then open <b>Exchange Hub</b> → My requests.</span></div>
                  <div class="ga-check-item"><span class="ga-check-num">3</span><span>To play contributor: log out and enter as <b>Rohan Mehta</b> (or the item's owner), accept the request and confirm the exchange.</span></div>
                  <div class="ga-check-item"><span class="ga-check-num">4</span><span>Return as Priya to see <b>Growth Credits</b> deducted, then check <b>Growth Tracker</b> and <b>Impact Dashboard</b>.</span></div>
                </div>
              </div>
            </div>
            <div style="background:rgba(255,255,255,.08);border:1px solid rgba(255,255,255,.14);border-radius:22px;padding:20px;">
              <div style="font-size:.68rem;letter-spacing:.14em;text-transform:uppercase;font-weight:800;color:#EEDFAF;">Demo controls</div>
              <div style="font-family:Georgia,serif;font-size:1.45rem;color:#FBF6E9;margin:8px 0 6px;">Everything is live and resettable.</div>
              <p style="font-size:.82rem;color:#CFE0D2;line-height:1.55;margin:0;">One click signs in as Priya. Reset restores the seeded accounts, listings, credits and exchange history, and clears uploaded product photos.</p>
              <div style="display:flex;gap:8px;flex-wrap:wrap;margin-top:14px;">
                <span class="ga-chip gold">Demo password: Demo@123</span>
                <span class="ga-chip green">Contributor: Rohan</span>
                <span class="ga-chip sky">Admin: admin@growagain.demo</span>
              </div>
            </div>
          </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    b1, b2, b3, b4, _ = st.columns([1.3, 1.15, 1.05, 1.15, 0.9])
    with b1:
        if st.button("Start with GrowBuddy  →", key="home_gb", type="primary", width="stretch"):
            st.session_state["page"] = "growbuddy"
            st.rerun()
    with b2:
        if st.button("Browse Marketplace", key="home_market", width="stretch"):
            st.session_state["page"] = "marketplace"
            st.session_state["marketplace_page"] = 1
            st.rerun()
    with b3:
        label = f"Exchange Hub ({pending_requests})" if pending_requests else "Open Exchange Hub"
        if st.button(label, key="home_exchanges", width="stretch"):
            st.session_state["page"] = "exchanges"
            st.rerun()
    with b4:
        if st.button("Reset demo data", key="home_reset", width="stretch"):
            dialogs.reset_dialog()

    ui.metrics_grid([
        {"label": "Current balance", "value": f"{wallet['balance']} <small style='font-size:.85rem;font-family:Segoe UI,sans-serif;font-weight:700;color:#C8DCCB'>cr</small>", "sub": "Spendable Growth Credits", "icon": "◉", "tone": "dark"},
        {"label": "Pending contribution credits", "value": str(wallet["pending_credits"]), "sub": f"Locked in {wallet['pending_item_count']} active listing(s)", "icon": "◌", "tone": "gold"},
        {"label": "Active listings", "value": str(active_count), "sub": f"{sold} item(s) already exchanged", "icon": "▦", "tone": ""},
        {"label": "Completed exchanges", "value": str(wallet["completed_exchanges"]), "sub": f"{pending_requests} incoming request(s) need a reply", "icon": "⇄", "tone": "peach"},
    ])

    left, right = st.columns([1.25, 1.0], gap="large")
    with left:
        if child:
            growth_bits = ""
            try:
                p = growth_prediction.predict_growth(int(child["id"]))
                growth_bits = (
                    f'<div class="ga-breakdown-row" style="grid-template-columns:150px 1fr;"><span class="lbl">3-month estimate</span><span style="font-weight:700;color:#173D2C">{p["three_month"]["height_cm"]:g} cm · {p["three_month"]["size_code"]}</span></div>'
                    f'<div class="ga-breakdown-row" style="grid-template-columns:150px 1fr;"><span class="lbl">6-month estimate</span><span style="font-weight:700;color:#173D2C">{p["six_month"]["height_cm"]:g} cm · {p["six_month"]["size_code"]}</span></div>'
                )
            except Exception:
                growth_bits = ""
            st.markdown(
                f"""
                <div class="ga-card">
                  <span class="ga-eyebrow">Child snapshot</span>
                  <h3 style="font-size:1.55rem;margin:12px 0 4px;">{ui.esc(child['name'])}</h3>
                  <p class="ga-muted" style="font-size:.86rem;margin:0 0 14px;">{child['age_years']:g} years · {child['height_cm']:g} cm · current size <b>{child_size}</b></p>
                  <div class="ga-breakdown" style="margin-top:0;">
                    <div class="ga-breakdown-row" style="grid-template-columns:150px 1fr;"><span class="lbl">Height</span><span>{child['height_cm']:g} cm</span></div>
                    <div class="ga-breakdown-row" style="grid-template-columns:150px 1fr;"><span class="lbl">Chest</span><span>{f"{child['chest_cm']:g} cm" if child.get('chest_cm') else 'Not added'}</span></div>
                    <div class="ga-breakdown-row" style="grid-template-columns:150px 1fr;"><span class="lbl">Waist</span><span>{f"{child['waist_cm']:g} cm" if child.get('waist_cm') else 'Not added'}</span></div>
                    <div class="ga-breakdown-row" style="grid-template-columns:150px 1fr;"><span class="lbl">Foot length</span><span>{f"{child['foot_length_cm']:g} cm" if child.get('foot_length_cm') else 'Not added'}</span></div>
                    {growth_bits}
                  </div>
                  <p class="ga-caption" style="margin-top:12px;">Growth figures are experimental estimates from LinearRegression with guardrails — not medical advice.</p>
                </div>
                """,
                unsafe_allow_html=True,
            )
        else:
            st.markdown('<div class="ga-card"><span class="ga-eyebrow">Child snapshot</span><h3 style="margin:12px 0 6px;">Add a child profile</h3><p class="ga-muted" style="font-size:.88rem;">GrowBuddy needs at least an age and height to rank fit.</p></div>', unsafe_allow_html=True)
        q1, q2 = st.columns(2)
        with q1:
            if st.button("Open Child Profile", key="home_profile", width="stretch"):
                st.session_state["page"] = "profile"
                st.rerun()
        with q2:
            if st.button("Open Growth Tracker", key="home_growth", width="stretch"):
                st.session_state["page"] = "growth"
                st.rerun()
    with right:
        rows = ""
        for act in activities:
            rows += (
                f'<div class="ga-activity-item"><b>{ui.esc(act["detail"])}</b>'
                f'<div class="ga-activity-time">{ui.esc(ui.time_ago(act["created_at"]))}</div></div>'
            )
        if not rows:
            rows = '<p class="ga-muted" style="font-size:.86rem;">Your contributions, requests and exchanges will show up here.</p>'
        st.markdown(
            f'<div class="ga-card"><span class="ga-eyebrow">Recent activity</span>'
            f'<h3 style="font-size:1.4rem;margin:12px 0 6px;">What you have been up to</h3>{rows}</div>',
            unsafe_allow_html=True,
        )
        s1, s2 = st.columns(2)
        with s1:
            if st.button("Credit Wallet", key="home_wallet", width="stretch"):
                st.session_state["page"] = "wallet"
                st.rerun()
        with s2:
            if st.button("Impact Dashboard", key="home_impact", width="stretch"):
                st.session_state["page"] = "dashboard"
                st.rerun()


def _render_admin_home(user: dict) -> None:
    metrics = analytics.get_admin_metrics()
    st.markdown(
        f"""
        <div class="ga-card dark" style="margin-bottom:14px;">
          <span class="ga-eyebrow light">Administrator workspace</span>
          <h2 style="font-size:clamp(2rem,3.2vw,3rem);line-height:1.08;margin:14px 0 10px;">Welcome, {ui.esc(user['name'])}.</h2>
          <p style="color:#D5E4D5;max-width:680px;font-size:.96rem;line-height:1.65;">Review new contributions, monitor exchange requests, audit the Growth Credit ledger and watch the sustainability metrics update as the demo runs.</p>
          <div style="display:flex;gap:8px;flex-wrap:wrap;margin-top:14px;">
            <span class="ga-chip gold">{metrics['pending_approvals']} contribution(s) awaiting approval</span>
            <span class="ga-chip green">{metrics['active_requests']} active request(s)</span>
            <span class="ga-chip sky">{metrics['completed_exchanges']} completed exchange(s)</span>
          </div>
        </div>
        """,
        unsafe_allow_html=True,
    )
    ui.metrics_grid([
        {"label": "Pending approvals", "value": str(metrics["pending_approvals"]), "sub": "Contributions waiting for review", "icon": "✓", "tone": "gold"},
        {"label": "Total users", "value": str(metrics["total_users"]), "sub": f"{metrics['parents']} parent accounts + admin", "icon": "◉", "tone": ""},
        {"label": "Active requests", "value": str(metrics["active_requests"]), "sub": "Pending or accepted, not yet completed", "icon": "⇄", "tone": "peach"},
        {"label": "Credits in wallets", "value": str(metrics["credits_in_wallets"]), "sub": "Sum of current spendable balances", "icon": "◈", "tone": "dark"},
    ])
    c1, c2, c3, _ = st.columns([1.2, 1.1, 1.1, 2.6])
    with c1:
        if st.button("Open Admin Panel  →", key="ah_admin", type="primary", width="stretch"):
            st.session_state["page"] = "admin"
            st.rerun()
    with c2:
        if st.button("Impact Dashboard", key="ah_impact", width="stretch"):
            st.session_state["page"] = "dashboard"
            st.rerun()
    with c3:
        if st.button("Reset demo data", key="ah_reset", width="stretch"):
            dialogs.reset_dialog()
    st.markdown(
        '<div class="ga-callout" style="margin-top:16px;"><span>ℹ</span><div><strong>Demo admin login:</strong> admin@growagain.demo / Admin@123. In the Admin Panel, open <em>Contribution queue</em> to approve or reject uploaded items, then check <em>Credit ledger</em> and <em>Sustainability</em>.</div></div>',
        unsafe_allow_html=True,
    )


def render(user: dict | None) -> None:
    if user is None:
        _render_landing()
    else:
        _render_logged_in(user)
