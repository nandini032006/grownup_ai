"""GrowAgain AI — application shell and custom router.

Run with:  streamlit run app.py

The ``pages/`` directory here is a regular Python package containing render
functions. Native Streamlit multipage navigation is disabled in
``.streamlit/config.toml`` (showSidebarNavigation = false) so the app can use
its own branded sidebar without page-name conflicts.
"""
from __future__ import annotations

import streamlit as st

import config
from modules import analytics, authentication, ui
import database
from modules import seed


st.set_page_config(
    page_title="GrowAgain AI — Small Clothes. Big Impact.",
    page_icon=str(config.FAVICON_PATH) if config.FAVICON_PATH.exists() else "🌱",
    layout="wide",
    # "auto" keeps the sidebar open on desktop and collapsed on phones so the
    # mobile bottom tab bar and content are immediately visible.
    initial_sidebar_state="auto",
)


@st.cache_resource(show_spinner=False)
def _bootstrap() -> bool:
    """Create and seed the demo database once per server process."""
    seed.bootstrap_database()
    return True


def _init_state() -> None:
    defaults = {
        "page": "home",
        "user_id": None,
        "auth_tab": "login",
        "selected_product_id": None,
        "marketplace_page": 1,
        "marketplace_category": "All categories",
        "marketplace_size": "Any size",
        "marketplace_location": "Any location",
        "marketplace_max_credits": "Any credits",
        "marketplace_condition": "Any condition",
        "marketplace_sort": "Best match",
        "gb_pending": None,
        "exchange_tab": 0,
    }
    for key, value in defaults.items():
        if key not in st.session_state:
            st.session_state[key] = value


NAV_ITEMS = [
    ("home", "Home", "✦"),
    ("growbuddy", "GrowBuddy AI", "◈"),
    ("marketplace", "Marketplace", "▦"),
    ("exchanges", "Exchange Hub", "⇄"),
    ("upload", "Upload Item", "＋"),
    ("growth", "Growth Tracker", "↗"),
    ("wallet", "Credit Wallet", "◉"),
    ("dashboard", "Impact Dashboard", "▤"),
    ("profile", "Child Profile", "☺"),
]
ADMIN_NAV_ITEMS = [
    ("home", "Home", "✦"),
    ("admin", "Admin Panel", "⚙"),
    ("dashboard", "Impact Dashboard", "▤"),
]


def _go(page: str, *, reset_product: bool = True) -> None:
    st.session_state["page"] = page
    if reset_product:
        st.session_state["selected_product_id"] = None


def _logout() -> None:
    for key in list(st.session_state.keys()):
        del st.session_state[key]
    st.session_state["page"] = "home"
    st.session_state["user_id"] = None
    ui.flash("info", "You have been signed out. See you soon!")
    st.rerun()


def _render_sidebar(user: dict) -> None:
    uid = int(user["id"])
    with st.sidebar:
        st.markdown(
            f'<div class="ga-side-brand"><div class="ga-side-mark">{ui.brand_mark_svg()}</div>'
            f'<div><div class="ga-side-name">GrowAgain <span>AI</span></div>'
            f'<div class="ga-side-tag">Circular retail copilot</div></div></div>',
            unsafe_allow_html=True,
        )
        child = authentication.get_child_profile(uid) if user["role"] == "parent" else None
        if child:
            meta = f"Parent · {child['name']} ({child['age_years']:g}y)"
        elif user["role"] == "admin":
            meta = "Administrator · Demo console"
        else:
            meta = "Parent · Complete child profile"
        st.markdown(
            f'<div class="ga-side-user"><div class="ga-avatar">{ui.esc(ui.initials(user["name"]))}</div>'
            f'<div><div class="ga-side-user-name">{ui.esc(user["name"])}</div>'
            f'<div class="ga-side-user-meta">{ui.esc(meta)}</div></div></div>',
            unsafe_allow_html=True,
        )
        if user["role"] == "parent":
            st.markdown(
                f'<div class="ga-side-balance"><span>Growth Credits</span><b>{int(user["credit_balance"])}</b></div>',
                unsafe_allow_html=True,
            )

        st.markdown('<div class="ga-side-label">Workspace</div>', unsafe_allow_html=True)
        nav_items = NAV_ITEMS if user["role"] == "parent" else ADMIN_NAV_ITEMS
        pending_incoming = analytics_incoming_pending(uid) if user["role"] == "parent" else 0
        for key, label, glyph in nav_items:
            active = st.session_state.get("page") == key
            text = f"{glyph}  {label}"
            if key == "exchanges" and pending_incoming:
                text = f"{glyph}  {label} · {pending_incoming}"
            if st.button(text, key=f"nav_{key}", type="primary" if active else "secondary", width="stretch"):
                if st.session_state.get("page") != key:
                    _go(key)
                    st.rerun()

        st.markdown('<div class="ga-side-divider"></div>', unsafe_allow_html=True)
        unread = analytics.unread_notification_count(uid)
        with st.popover(f"Notifications · {unread} unread", width="stretch"):
            notes = analytics.get_notifications(uid, limit=8)
            if not notes:
                st.caption("No notifications yet. Exchange updates will appear here.")
            else:
                for note in notes:
                    marker = "● " if not note["is_read"] else ""
                    st.markdown(
                        f'<div class="ga-note-item"><div class="ga-note-title">{marker}{ui.esc(note["title"])}</div>'
                        f'<div>{ui.esc(note["message"])}</div><div class="ga-note-time">{ui.esc(ui.time_ago(note["created_at"]))}</div></div>',
                        unsafe_allow_html=True,
                    )
                if unread:
                    if st.button("Mark all as read", key="side_mark_read", width="stretch"):
                        analytics.mark_notifications_read(uid)
                        ui.flash("success", "All notifications marked as read.")
                        st.rerun()
        if st.button("Log out", key="side_logout", icon=":material/logout:", width="stretch"):
            _logout()


def analytics_incoming_pending(uid: int) -> int:
    from modules import exchange
    return exchange.count_incoming_pending(uid)


MOBILE_NAV_ITEMS = [
    ("home", "✦", "Home"),
    ("growbuddy", "◈", "Buddy"),
    ("marketplace", "▦", "Market"),
    ("exchanges", "⇄", "Swaps"),
    ("wallet", "◉", "Wallet"),
]
MOBILE_ADMIN_ITEMS = [
    ("home", "✦", "Home"),
    ("admin", "⚙", "Admin"),
    ("dashboard", "▤", "Impact"),
]


def _render_mobile_nav(user: dict) -> None:
    """App-style bottom tab bar, shown by CSS only on small screens (<= 768px)."""
    items = MOBILE_ADMIN_ITEMS if user["role"] == "admin" else MOBILE_NAV_ITEMS
    current = st.session_state.get("page", "home")
    with st.container(key="ga_mobile_nav"):
        cols = st.columns(len(items), gap="small")
        for col, (key, glyph, label) in zip(cols, items):
            with col:
                if st.button(
                    f"{glyph} {label}",
                    key=f"mnav_{key}",
                    type="primary" if current == key else "secondary",
                    width="stretch",
                ):
                    if current != key:
                        _go(key)
                        st.rerun()


def main() -> None:
    _bootstrap()
    _init_state()

    uid = st.session_state.get("user_id")
    user = authentication.get_user(int(uid)) if uid is not None else None
    if user is None:
        st.session_state["user_id"] = None
        if uid is not None:
            ui.flash("warning", "Your session expired. Please sign in again.")
        if st.session_state.get("page") not in ("home", "auth"):
            st.session_state["page"] = "auth"

    page = st.session_state.get("page", "home")
    if user is not None and page == "auth":
        page = "home"
        st.session_state["page"] = "home"
    if user is None and page not in ("home", "auth"):
        page = "home"
        st.session_state["page"] = "home"

    ui.inject_css(show_sidebar=user is not None)
    ui.inject_pwa()

    if user is not None:
        _render_sidebar(user)

    ui.render_flash()

    from pages import admin, auth, dashboard, exchanges, growbuddy, growth_tracker, home, marketplace, profile, upload, wallet

    routes = {
        "home": home.render,
        "auth": auth.render,
        "profile": profile.render,
        "upload": upload.render,
        "marketplace": marketplace.render,
        "exchanges": exchanges.render,
        "growbuddy": growbuddy.render,
        "growth": growth_tracker.render,
        "wallet": wallet.render,
        "dashboard": dashboard.render,
        "admin": admin.render,
    }
    route = routes.get(page, home.render)
    route(user)
    if user is None:
        return
    _render_mobile_nav(user)


if __name__ == "__main__":
    main()
