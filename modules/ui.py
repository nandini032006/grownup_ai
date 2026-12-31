"""Reusable visual helpers: custom CSS, HTML cards, images, flashes, formatting."""
from __future__ import annotations

import base64
import html
import mimetypes
from datetime import datetime
from pathlib import Path
from typing import Any, Optional

import streamlit as st

import config
from modules.svg_art import render_empty_state_svg

CONDITION_TONES = {"New": "green", "Like New": "green", "Excellent": "sky", "Good": "gold", "Fair": "peach"}
STATUS_TONES = {
    "Pending Approval": "gold",
    "Available": "green",
    "Requested": "sky",
    "Accepted": "lilac",
    "Exchanged": "grey",
    "Rejected": "red",
    "Pending": "gold",
    "Completed": "green",
    "Cancelled": "grey",
}


def esc(value: Any) -> str:
    return html.escape(str(value if value is not None else ""))


def initials(name: str) -> str:
    parts = [p for p in str(name or "").strip().split() if p]
    if not parts:
        return "GA"
    if len(parts) == 1:
        return parts[0][:2].upper()
    return (parts[0][0] + parts[-1][0]).upper()


def inject_css(show_sidebar: bool = True) -> None:
    """Read style.css once and inject it, hiding the sidebar on public pages."""
    try:
        css = config.STYLE_CSS.read_text(encoding="utf-8")
    except OSError:
        css = ""
    extra = ""
    if not show_sidebar:
        extra = """
        section[data-testid="stSidebar"], [data-testid="stSidebarCollapsedControl"],
        [data-testid="collapsedControl"], [data-testid="stExpandSidebarButton"] { display: none !important; }
        """
    st.markdown(f"<style>{css}\n{extra}</style>", unsafe_allow_html=True)


_PWA_BOOTSTRAP = """
<script>
(function () {
  try {
    var doc = window.parent.document;
    var win = window.parent;
    var base = "/app/static/";
    var head = doc.head || doc.documentElement;

    function addLink(id, attrs) {
      var el = doc.getElementById(id);
      if (!el) {
        el = doc.createElement("link");
        el.id = id;
        head.appendChild(el);
      }
      for (var key in attrs) { el.setAttribute(key, attrs[key]); }
    }
    function addMeta(id, name, content) {
      var el = doc.getElementById(id);
      if (!el) {
        var existing = doc.querySelector('meta[name="' + name + '"]');
        el = existing || doc.createElement("meta");
        el.id = id;
        el.setAttribute("name", name);
        if (!existing) { head.appendChild(el); }
      }
      el.setAttribute("content", content);
    }

    addLink("ga-pwa-manifest", { rel: "manifest", href: base + "manifest.webmanifest" });
    addLink("ga-pwa-apple-icon", { rel: "apple-touch-icon", sizes: "180x180", href: base + "icons/apple-touch-icon.png" });
    addLink("ga-pwa-favicon", { rel: "icon", type: "image/png", sizes: "32x32", href: base + "icons/favicon-32.png" });
    addMeta("ga-pwa-theme", "theme-color", "#143D2B");
    addMeta("ga-pwa-mobile-capable", "mobile-web-app-capable", "yes");
    addMeta("ga-pwa-apple-capable", "apple-mobile-web-app-capable", "yes");
    addMeta("ga-pwa-apple-title", "apple-mobile-web-app-title", "GrowAgain");
    addMeta("ga-pwa-apple-status", "apple-mobile-web-app-status-bar-style", "default");

    var viewport = doc.querySelector('meta[name="viewport"]');
    if (viewport) {
      viewport.setAttribute("content", "width=device-width, initial-scale=1, viewport-fit=cover");
    }

    if ("serviceWorker" in win.navigator) {
      win.navigator.serviceWorker.register(base + "sw.js", { scope: base }).catch(function () {});
    }

    if (!win.__gaInstall) {
      win.__gaInstall = { prompt: null };
      win.addEventListener("beforeinstallprompt", function (event) {
        event.preventDefault();
        win.__gaInstall.prompt = event;
        var button = doc.getElementById("ga-install-chip");
        if (button) { button.style.display = "inline-flex"; }
      });
      win.addEventListener("appinstalled", function () {
        win.__gaInstall.prompt = null;
        var button = doc.getElementById("ga-install-chip");
        if (button) { button.style.display = "none"; }
      });
    }

    var chip = doc.getElementById("ga-install-chip");
    if (!chip) {
      chip = doc.createElement("button");
      chip.id = "ga-install-chip";
      chip.type = "button";
      chip.className = "ga-install-chip";
      chip.setAttribute("aria-label", "Install GrowAgain app on this device");
      chip.innerHTML = '<span aria-hidden="true">\\u2B07</span> Install app';
      chip.style.display = "none";
      chip.addEventListener("click", function () {
        var promptEvent = win.__gaInstall && win.__gaInstall.prompt;
        if (promptEvent && promptEvent.prompt) {
          promptEvent.prompt();
          if (promptEvent.userChoice) {
            promptEvent.userChoice.then(function () {
              win.__gaInstall.prompt = null;
              chip.style.display = "none";
            });
          }
        }
      });
      (doc.body || doc.documentElement).appendChild(chip);
    }
    if (win.__gaInstall && win.__gaInstall.prompt) { chip.style.display = "inline-flex"; }

    var ua = win.navigator.userAgent || "";
    var isIOS = /iphone|ipad|ipod/i.test(ua);
    var standalone = (win.matchMedia && win.matchMedia("(display-mode: standalone)").matches) || win.navigator.standalone === true;
    var dismissed = false;
    try { dismissed = win.localStorage.getItem("ga_ios_install_dismissed") === "1"; } catch (err) {}
    if (isIOS && !standalone && !dismissed && !doc.getElementById("ga-ios-hint")) {
      var hint = doc.createElement("div");
      hint.id = "ga-ios-hint";
      hint.className = "ga-ios-hint";
      hint.innerHTML = '<span>Add GrowAgain to your Home Screen: tap <b>Share</b> then <b>Add to Home Screen</b>.</span><button type="button" aria-label="Dismiss install hint">\\u00D7</button>';
      hint.querySelector("button").addEventListener("click", function () {
        try { win.localStorage.setItem("ga_ios_install_dismissed", "1"); } catch (err) {}
        hint.parentNode.removeChild(hint);
      });
      (doc.body || doc.documentElement).appendChild(hint);
    }
  } catch (err) {}
})();
</script>
"""


def inject_pwa() -> None:
    """Attach the web manifest, icons, theme metadata and install prompt to the page.

    Runs inside Streamlit's same-origin component iframe and edits the parent
    document's <head>. Everything is best-effort: if scripting is blocked the
    app keeps working as a normal web page.
    """
    try:
        if hasattr(st, "iframe"):
            st.iframe(_PWA_BOOTSTRAP, width=1, height=1, tab_index=-1, alt="GrowAgain app bootstrap")
        else:  # pragma: no cover - older Streamlit
            import streamlit.components.v1 as components
            components.html(_PWA_BOOTSTRAP, height=0, width=0)
    except Exception:
        pass


def _mime_for(path: Path) -> str:
    suffix = path.suffix.lower()
    if suffix == ".svg":
        return "image/svg+xml"
    return mimetypes.guess_type(str(path))[0] or "image/jpeg"


def image_data_uri(image_path: Optional[str], fallback: bool = True) -> str:
    """Convert a local image path to a data URI so HTML works offline."""
    candidates: list[Path] = []
    if image_path:
        p = Path(image_path)
        candidates.append(p if p.is_absolute() else config.BASE_DIR / p)
    if fallback:
        candidates.append(config.FALLBACK_PRODUCT_SVG)
    for path in candidates:
        try:
            if path.exists() and path.is_file():
                encoded = base64.b64encode(path.read_bytes()).decode("ascii")
                return f"data:{_mime_for(path)};base64,{encoded}"
        except OSError:
            continue
    return ""


def logo_inline() -> str:
    try:
        return config.LOGO_SVG.read_text(encoding="utf-8")
    except OSError:
        return "<b>GrowAgain AI</b>"


def brand_mark_svg() -> str:
    """Compact leaf-and-tee mark used in the dark sidebar."""
    return """
    <svg width="28" height="28" viewBox="0 0 64 64" xmlns="http://www.w3.org/2000/svg" aria-hidden="true">
      <circle cx="50" cy="14" r="5" fill="#F2C14E"/>
      <path d="M19 30 L27 25 Q32 30 37 25 L45 30 L50 38 L43 42 L41 38 L41 50 Q32 53 23 50 L23 38 L21 42 L14 38 Z" fill="#FBF6E9"/>
      <path d="M32 28 C32 21 36 16 43 14 C43 21 39 26 32 28 Z" fill="#D7E8A8"/>
      <path d="M32 28 C29 23 25 21 21 21 C22 26 26 29 32 28 Z" fill="#9CC7A8"/>
    </svg>"""


# ---------------------------------------------------------------------------
# Session flash messages
# ---------------------------------------------------------------------------
def flash(kind: str, message: str) -> None:
    st.session_state["_ga_flash"] = {"kind": kind, "message": message}


def render_flash() -> None:
    item = st.session_state.pop("_ga_flash", None)
    if not item:
        return
    kind = item.get("kind", "info")
    if kind not in ("success", "error", "warning", "info"):
        kind = "info"
    icon = {"success": "✓", "error": "!", "warning": "!", "info": "i"}[kind]
    st.markdown(
        f'<div class="ga-flash {kind}"><span class="ga-flash-icon">{icon}</span><span>{esc(item.get("message"))}</span></div>',
        unsafe_allow_html=True,
    )


# ---------------------------------------------------------------------------
# Formatting
# ---------------------------------------------------------------------------
def parse_dt(value: Any) -> Optional[datetime]:
    if isinstance(value, datetime):
        return value
    if not value:
        return None
    text = str(value).replace("Z", "")
    for fmt in ("%Y-%m-%dT%H:%M:%S", "%Y-%m-%d %H:%M:%S", "%Y-%m-%dT%H:%M", "%Y-%m-%d"):
        try:
            return datetime.strptime(text[:19], fmt)
        except ValueError:
            continue
    try:
        return datetime.fromisoformat(text)
    except ValueError:
        return None


def fmt_date(value: Any, with_time: bool = False) -> str:
    dt = parse_dt(value)
    if dt is None:
        return str(value or "—")
    if with_time:
        return dt.strftime("%d %b %Y, %I:%M %p").replace(" 0", " ")
    return dt.strftime("%d %b %Y")


def time_ago(value: Any) -> str:
    dt = parse_dt(value)
    if dt is None:
        return ""
    delta = datetime.now() - dt
    seconds = int(delta.total_seconds())
    if seconds < 0:
        return fmt_date(value, with_time=True)
    if seconds < 60:
        return "just now"
    if seconds < 3600:
        return f"{seconds // 60}m ago"
    if seconds < 86400:
        return f"{seconds // 3600}h ago"
    if seconds < 7 * 86400:
        return f"{seconds // 86400}d ago"
    return dt.strftime("%d %b %Y")


def inr(value: Any, decimals: int = 0) -> str:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return "—"
    if decimals:
        return f"₹{number:,.{decimals}f}"
    return f"₹{number:,.0f}"


# ---------------------------------------------------------------------------
# HTML components
# ---------------------------------------------------------------------------
def chip(text: str, tone: str = "green") -> str:
    return f'<span class="ga-chip {esc(tone)}">{esc(text)}</span>'


def status_chip(status: str) -> str:
    return chip(status, STATUS_TONES.get(status, "grey"))


def condition_chip(condition: str) -> str:
    return chip(condition, CONDITION_TONES.get(condition, "grey"))


def page_header(eyebrow: str, title: str, subtitle: str = "") -> None:
    sub = f'<p class="ga-page-sub">{esc(subtitle)}</p>' if subtitle else ""
    st.markdown(
        f'<div class="ga-page-head"><div><span class="ga-eyebrow">{esc(eyebrow)}</span>'
        f'<h1 class="ga-page-title">{esc(title)}</h1>{sub}</div></div>',
        unsafe_allow_html=True,
    )


def metrics_grid(items: list[dict]) -> None:
    """Render responsive custom metric cards. Keys: label, value, sub, icon, tone."""
    cards = []
    for item in items:
        tone = item.get("tone", "")
        icon = item.get("icon", "✦")
        sub = f'<div class="m-sub">{esc(item.get("sub", ""))}</div>' if item.get("sub") else ""
        cards.append(
            f'<div class="ga-metric {esc(tone)}"><div class="m-icon">{icon}</div>'
            f'<div class="m-label">{esc(item.get("label", ""))}</div>'
            f'<div class="m-value">{item.get("value", "")}</div>{sub}</div>'
        )
    st.markdown(f'<div class="ga-metrics">{"".join(cards)}</div>', unsafe_allow_html=True)


def empty_state(title: str, text: str = "", tone: str = "sage") -> None:
    svg = render_empty_state_svg(title, tone)
    st.markdown(
        f'<div class="ga-empty">{svg}<h3>{esc(title)}</h3><p>{esc(text)}</p></div>',
        unsafe_allow_html=True,
    )


def product_card_html(item: dict, show_explanation: bool = True, badge_prefix: str = "") -> str:
    """Render the inner HTML of a product card (buttons are Streamlit widgets below)."""
    uri = image_data_uri(item.get("image_path"))
    cost = int(item.get("credit_cost") or 0)
    cost_html = (
        '<span class="ga-credit">Free donation <small>· 0 credits</small></span>'
        if cost == 0 else
        f'<span class="ga-credit">{cost} <small>credits</small></span>'
    )
    match = item.get("match_percentage")
    badges = []
    if match is not None:
        badges.append(f'<span class="ga-match-badge">{int(match)}% match</span>')
    else:
        badges.append(f'<span class="ga-match-badge alt">{esc(item.get("size_label", ""))}</span>')
    right_badges = []
    if item.get("is_adjacent_category"):
        right_badges.append('<span class="ga-soft-badge">Close alternative</span>')
    if cost == 0:
        right_badges.append('<span class="ga-soft-badge ga-free-badge">Donate</span>')
    badges.extend(right_badges)
    cond_tone = CONDITION_TONES.get(item.get("condition", ""), "grey")
    explanation = ""
    if show_explanation and item.get("explanation"):
        explanation = f'<p class="ga-explanation">{esc(item["explanation"])}</p>'
    fit = f'<div class="ga-fitline">{esc(item.get("fit_summary", ""))}</div>' if item.get("fit_summary") else ""
    score_bar = ""
    if match is not None:
        width = max(4, min(100, int(match)))
        score_bar = f'<div class="ga-score-bar"><span style="width:{width}%"></span></div>'
    afford_note = ""
    if item.get("can_afford") is False and item.get("shortfall"):
        afford_note = f'<div class="ga-fitline">Needs {int(item["shortfall"])} more credits · not requestable yet</div>'
    prefix = f"{esc(badge_prefix)} · " if badge_prefix else ""
    meta = f'{esc(prefix)}{esc(item.get("category", ""))} <span class="ga-dot">•</span> Size {esc(item.get("size_label", ""))} <span class="ga-dot">•</span> {esc(item.get("location", ""))}'
    return (
        '<div class="ga-product-card">'
        f'<div class="ga-product-media"><img src="{uri}" alt="{esc(item.get("title", "Product"))} illustration"/>'
        f'<div class="ga-product-badges"><div>{"".join(badges[:1])}</div><div style="display:flex;flex-direction:column;gap:4px;align-items:flex-end">{"".join(badges[1:])}</div></div></div>'
        f'<div class="ga-product-title">{esc(item.get("title", ""))}</div>'
        f'<div class="ga-product-meta">{meta}</div>'
        f'<div class="ga-product-row">{cost_html}{chip(str(item.get("condition", "")), cond_tone)}</div>'
        f'{score_bar}{explanation}{fit}{afford_note}'
        '</div>'
    )


def breakdown_html(components: dict, weights: dict, match: Optional[int] = None) -> str:
    rows = [
        ("Measurements", "measurement", ""),
        ("Category", "category", "gold"),
        ("Condition", "condition", "peach"),
        ("Affordability", "affordability", "sky"),
    ]
    out = []
    for label, key, cls in rows:
        value = float(components.get(key, 0) or 0)
        out.append(
            f'<div class="ga-breakdown-row"><span class="lbl">{label} <small style="color:#8A968D">× {int(round(weights.get(key, 0) * 100))}%</small></span>'
            f'<div class="ga-bar {cls}"><span style="width:{max(2, min(100, value)):.0f}%"></span></div>'
            f'<span class="val">{value:.0f}%</span></div>'
        )
    return f'<div class="ga-breakdown">{"".join(out)}</div>'


def agent_steps_html(steps: list[dict], compact: bool = False) -> str:
    """Render the visible GrowBuddy agent trace."""
    if not steps:
        return ""
    if compact:
        pills = "".join(
            f'<span class="ga-agent-pill done"><span class="tick">✓</span>{esc(s.get("label", ""))}</span>'
            for s in steps
        )
        return f'<div class="ga-agent-summary">{pills}</div>'
    rows = []
    for step in steps:
        rows.append(
            f'<div class="ga-trace-step"><span class="ga-trace-dot">✓</span>'
            f'<div class="ga-trace-label">{esc(step.get("label", ""))}</div>'
            f'<div class="ga-trace-detail">{esc(step.get("detail", ""))}</div></div>'
        )
    return f'<div class="ga-trace">{"".join(rows)}</div>'


def agent_summary_html(steps: list[dict]) -> str:
    """One-line pill summary of action labels: Understanding → Checking → ..."""
    labels = [str(s.get("label", "")) for s in steps if s.get("label")]
    if not labels:
        return ""
    pills = "".join(
        f'<span class="ga-agent-pill done"><span class="tick">✓</span>{esc(label)}</span>'
        for label in labels
    )
    return f'<div class="ga-agent-summary">{pills}</div>'


def reward_grid() -> str:
    tiles = []
    for category, value in config.CREDIT_VALUES.items():
        tiles.append(f'<div class="ga-reward-tile"><span class="n">{esc(category)}</span><span class="v">{value}<small>credits</small></span></div>')
    return f'<div class="ga-reward-grid">{"".join(tiles)}</div>'
