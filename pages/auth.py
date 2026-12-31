"""Sign in, registration and one-click demo logins."""
from __future__ import annotations

import streamlit as st

import config
from modules import analytics, authentication, credits, ui
from modules.errors import GrowAgainError


def demo_login(email: str, page: str = "home") -> None:
    """Sign in a seeded demo account directly (used by 'Try live demo' CTAs)."""
    user = authentication.get_user_by_email(email)
    if user is None:
        ui.flash("error", "Demo account not found. Reset the demo data and try again.")
        st.rerun()
        return
    for key in list(st.session_state.keys()):
        if key not in ("page", "auth_tab"):
            del st.session_state[key]
    st.session_state["user_id"] = int(user["id"])
    st.session_state["page"] = page
    st.session_state["marketplace_page"] = 1
    st.session_state["selected_product_id"] = None
    st.session_state["gb_pending"] = None
    if user["role"] == "admin":
        ui.flash("success", f"Signed in as {user['name']} (demo administrator).")
    else:
        ui.flash("success", f"Signed in as {user['name']}. Welcome to your GrowAgain workspace!")
        if page == "home":
            st.session_state["page"] = "home"
    st.rerun()


def _go_home() -> None:
    st.session_state["page"] = "home"
    st.rerun()


def _render_login() -> None:
    st.markdown('<div class="ga-callout" style="margin-bottom:10px;"><span>✦</span><div><strong>One-click demo accounts</strong> — pick a role below or use the credentials. Everything runs locally with seeded synthetic data.</div></div>', unsafe_allow_html=True)
    d1, d2, d3 = st.columns(3)
    with d1:
        if st.button("Priya · Parent  →", key="demo_priya", type="primary", width="stretch", help="Parent of Aarav (6). Main demo account."):
            demo_login(config.DEMO_MAIN_EMAIL, page="home")
    with d2:
        if st.button("Rohan · Contributor", key="demo_rohan", width="stretch", help="Parent of Anaya (7). Use to accept and confirm requests."):
            demo_login(config.DEMO_CONTRIBUTOR_EMAIL, page="exchanges")
    with d3:
        if st.button("Admin console", key="demo_admin", width="stretch", help="Review contributions and inspect the ledger."):
            demo_login(config.DEMO_ADMIN_EMAIL, page="admin")

    st.markdown(
        """
        <div class="ga-demo-box">
          <h4>Demo credentials</h4>
          <p>All parent demo accounts use password <code>Demo@123</code>.</p>
          <div class="ga-cred-row"><span>Priya Sharma <small>· main parent</small></span><code>priya@growagain.demo</code></div>
          <div class="ga-cred-row"><span>Rohan Mehta <small>· contributor</small></span><code>rohan@growagain.demo</code></div>
          <div class="ga-cred-row"><span>Sneha Reddy / Arjun Nair</span><code>sneha@… / arjun@…</code></div>
          <div class="ga-cred-row"><span>GrowAgain Admin <small>· password <code>Admin@123</code></small></span><code>admin@growagain.demo</code></div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    with st.form("login_form", clear_on_submit=False):
        st.markdown("#### Sign in to your account")
        email = st.text_input("Email address", placeholder="priya@growagain.demo", key="login_email", autocomplete="email")
        password = st.text_input("Password", type="password", placeholder="Your password", key="login_password", autocomplete="current-password")
        remember_col, forgot_col = st.columns([1.2, 1])
        with remember_col:
            st.caption("Demo hint: Demo@123 for parents, Admin@123 for admin.")
        submitted = st.form_submit_button("Sign in  →", type="primary", width="stretch")
    if submitted:
        try:
            user = authentication.authenticate_user(email, password)
            if user is None:
                ui.flash("error", "That email and password don't match an account. Try a demo login above.")
                st.rerun()
            else:
                for key in list(st.session_state.keys()):
                    if key not in ("page", "auth_tab"):
                        del st.session_state[key]
                st.session_state["user_id"] = int(user["id"])
                st.session_state["page"] = "home"
                st.session_state["marketplace_page"] = 1
                ui.flash("success", f"Welcome back, {user['name']}!")
                st.rerun()
        except GrowAgainError as exc:
            ui.flash("error", str(exc))
            st.rerun()


def _render_register() -> None:
    st.markdown(
        f"""
        <div class="ga-callout" style="margin-bottom:10px;">
          <span>🎁</span><div><strong>New parent welcome gift:</strong> {config.WELCOME_CREDITS} Growth Credits are added to your wallet when you create an account — enough to request your first items right away.</div>
        </div>
        """,
        unsafe_allow_html=True,
    )
    with st.form("register_form", clear_on_submit=False):
        st.markdown("#### Create your parent account")
        c1, c2 = st.columns(2)
        with c1:
            name = st.text_input("Full name *", placeholder="e.g. Kavya Rao", key="reg_name")
            email = st.text_input("Email address *", placeholder="you@example.com", key="reg_email", autocomplete="email")
            location = st.selectbox("Your area in Hyderabad *", config.HYDERABAD_LOCATIONS, key="reg_location")
        with c2:
            password = st.text_input("Password *", type="password", placeholder="At least 8 characters", key="reg_password", autocomplete="new-password")
            confirm = st.text_input("Confirm password *", type="password", placeholder="Repeat your password", key="reg_confirm", autocomplete="new-password")
            st.caption("Use at least 8 characters with a mix of letters, numbers and a symbol.")

        st.markdown("#### Your child's profile")
        st.caption("Age and height are required. Chest, waist and foot length are optional but help GrowBuddy check fit more precisely.")
        d1, d2, d3 = st.columns(3)
        with d1:
            child_name = st.text_input("Child's name *", placeholder="e.g. Myra", key="reg_child_name")
            child_age = st.number_input("Age (years) *", min_value=1.0, max_value=16.0, value=6.0, step=0.5, key="reg_child_age")
        with d2:
            child_height = st.number_input("Height (cm) *", min_value=50.0, max_value=200.0, value=116.0, step=0.5, key="reg_child_height")
            child_chest = st.number_input("Chest (cm)", min_value=25.0, max_value=140.0, value=58.0, step=0.5, key="reg_child_chest")
        with d3:
            child_waist = st.number_input("Waist (cm)", min_value=25.0, max_value=140.0, value=55.0, step=0.5, key="reg_child_waist")
            child_foot = st.number_input("Foot length (cm)", min_value=8.0, max_value=32.0, value=18.0, step=0.1, key="reg_child_foot")

        submitted = st.form_submit_button("Create account & claim 50 credits  →", type="primary", width="stretch")
    if submitted:
        try:
            user_id = authentication.register_parent(
                name=name, email=email, password=password, confirm_password=confirm, location=location,
                child_name=child_name, child_age=child_age, child_height=child_height,
                child_chest=child_chest, child_waist=child_waist, child_foot=child_foot,
            )
            for key in list(st.session_state.keys()):
                if key not in ("page", "auth_tab"):
                    del st.session_state[key]
            st.session_state["user_id"] = int(user_id)
            st.session_state["page"] = "home"
            st.session_state["marketplace_page"] = 1
            wallet = credits.get_wallet_summary(user_id)
            ui.flash("success", f"Account created! {wallet['welcome_credits']} welcome Growth Credits are in your wallet. Let's find a great first fit.")
            st.rerun()
        except GrowAgainError as exc:
            ui.flash("error", str(exc))
            st.rerun()


def render(user: dict | None) -> None:
    # ---- Public header ------------------------------------------------------
    top_l, top_r = st.columns([5, 1.2], vertical_alignment="center")
    with top_l:
        st.markdown(f'<div class="ga-topbar-logo">{ui.logo_inline()}</div>', unsafe_allow_html=True)
    with top_r:
        if st.button("← Back to home", key="auth_back_home", type="tertiary", width="stretch"):
            _go_home()

    st.markdown("<div style='height:10px'></div>", unsafe_allow_html=True)
    left, right = st.columns([1.02, 0.98], gap="large")
    with left:
        st.markdown(
            f"""
            <div class="ga-auth-side">
              <div>
                <span class="ga-eyebrow light">GrowAgain AI · Parent access</span>
                <h2>Good clothes deserve a second childhood.</h2>
                <p>Join a parents' circle where outgrown tees, dresses, jackets and shoes move quickly to the next child who needs them — guided by an AI assistant that actually checks fit, budget and live inventory.</p>
                <div class="ga-auth-feature"><i class="ga-tick">✓</i><span><b>GrowBuddy</b> searches real listings, explains every match and forecasts future sizes.</span></div>
                <div class="ga-auth-feature"><i class="ga-tick">✓</i><span><b>Growth Credits</b> reward every confirmed exchange. Donations stay free.</span></div>
                <div class="ga-auth-feature"><i class="ga-tick">✓</i><span><b>Impact dashboard</b> separates counted facts from clearly labelled estimates.</span></div>
                <div class="ga-auth-feature"><i class="ga-tick">✓</i><span><b>Local-first:</b> Python, SQLite and scikit-learn. No API keys required.</span></div>
              </div>
              <div class="ga-auth-quote">“I asked for a T-shirt for my 6-year-old, got three fit-ranked options in seconds, and passed on his outgrown jacket in the same visit.” — Priya, demo parent</div>
            </div>
            """,
            unsafe_allow_html=True,
        )
    with right:
        tab_login, tab_register = st.tabs(["Sign in", "Create account"])
        with tab_login:
            _render_login()
        with tab_register:
            _render_register()
