"""Smart upload — contribute an outgrown item with validated, persistent images."""
from __future__ import annotations

import io
import uuid
from pathlib import Path

import streamlit as st
from PIL import Image, ImageOps, UnidentifiedImageError

import config
from modules import authentication, credits, exchange, svg_art, ui
from modules.errors import GrowAgainError

MAX_UPLOAD_BYTES = 6 * 1024 * 1024
ALLOWED_FORMATS = {"PNG", "JPEG", "WEBP", "GIF", "BMP"}


def _chart_for(size_label: str) -> dict:
    for row in config.SIZE_CHART:
        if row["code"] == size_label:
            return row
    return config.SIZE_CHART[0]


def _apply_size_chart() -> None:
    chart = _chart_for(st.session_state.get("up_size", config.SIZE_CODES[0]))
    defaults = {
        "up_age_min": float(chart["age_min"]), "up_age_max": float(chart["age_max"]),
        "up_height_min": float(chart["height_min"]), "up_height_max": float(chart["height_max"]),
        "up_chest_min": float(chart["chest_min"]), "up_chest_max": float(chart["chest_max"]),
        "up_waist_min": float(chart["waist_min"]), "up_waist_max": float(chart["waist_max"]),
        "up_foot_min": float(chart["foot_min"]), "up_foot_max": float(chart["foot_max"]),
    }
    for key, value in defaults.items():
        st.session_state[key] = value


def _sync_category() -> None:
    category = st.session_state.get("up_category", config.CATEGORIES[0])
    st.session_state["up_subcategory"] = config.SUBCATEGORIES[category][0]


def _ensure_defaults() -> None:
    if "up_category" not in st.session_state:
        st.session_state["up_category"] = config.CATEGORIES[0]
    if "up_subcategory" not in st.session_state or st.session_state["up_subcategory"] not in config.SUBCATEGORIES.get(st.session_state["up_category"], []):
        st.session_state["up_subcategory"] = config.SUBCATEGORIES[st.session_state["up_category"]][0]
    if "up_size" not in st.session_state:
        st.session_state["up_size"] = config.SIZE_CODES[0]
    if "up_age_min" not in st.session_state:
        _apply_size_chart()
    st.session_state.setdefault("up_photo_nonce", 0)


def _validate_image(raw: bytes) -> Image.Image:
    if not raw:
        raise GrowAgainError("The uploaded image is empty. Please attach a photo of the item.")
    if len(raw) > MAX_UPLOAD_BYTES:
        raise GrowAgainError("That image is larger than 6 MB. Please use a smaller photo (JPG, PNG, WEBP or GIF).")
    try:
        with Image.open(io.BytesIO(raw)) as probe:
            fmt = (probe.format or "").upper()
            probe.verify()
    except (UnidentifiedImageError, OSError, ValueError):
        raise GrowAgainError("That file isn't a valid image. Upload a JPG, PNG, WEBP or GIF photo.") from None
    if fmt not in ALLOWED_FORMATS:
        raise GrowAgainError("Unsupported image format. Please upload a JPG, PNG, WEBP or GIF.")
    image = Image.open(io.BytesIO(raw))
    image = ImageOps.exif_transpose(image)
    if image.mode in ("RGBA", "LA") or (image.mode == "P" and "transparency" in image.info):
        rgba = image.convert("RGBA")
        background = Image.new("RGB", rgba.size, (250, 247, 239))
        background.paste(rgba, mask=rgba.split()[-1])
        image = background
    else:
        image = image.convert("RGB")
    image.thumbnail((1200, 900))
    return image


def _save_uploaded_photo(uploaded) -> str:
    image = _validate_image(uploaded.getvalue())
    config.UPLOAD_PRODUCT_DIR.mkdir(parents=True, exist_ok=True)
    filename = f"upload_{uuid.uuid4().hex[:12]}.jpg"
    target = config.UPLOAD_PRODUCT_DIR / filename
    image.save(target, "JPEG", quality=86, optimize=True)
    return f"uploads/products/{filename}"


def _generate_placeholder(category: str, subcategory: str, color: str, size_label: str) -> str:
    config.UPLOAD_PRODUCT_DIR.mkdir(parents=True, exist_ok=True)
    filename = f"placeholder_{uuid.uuid4().hex[:12]}.svg"
    target = config.UPLOAD_PRODUCT_DIR / filename
    svg = svg_art.render_product_svg(f"NEW-{uuid.uuid4().hex[:6]}", category, subcategory, color, size_label)
    target.write_text(svg, encoding="utf-8")
    return f"uploads/products/{filename}"


def _range(label: str, key_prefix: str, low: float, high: float, step: float = 0.5) -> tuple[float, float]:
    c1, c2 = st.columns(2)
    with c1:
        lo = st.number_input(f"{label} min (cm)", min_value=low, max_value=high, step=step, key=f"up_{key_prefix}_min")
    with c2:
        hi = st.number_input(f"{label} max (cm)", min_value=low, max_value=high, step=step, key=f"up_{key_prefix}_max")
    return float(lo), float(hi)


def _reset_form_after_submit() -> None:
    """Defer clearing the form widgets until the next time Upload renders.

    Widget values cannot be modified in the same run after the widget was
    instantiated, so we set a flag consumed at the top of render().
    """
    st.session_state["_ga_reset_upload_form"] = True


def _consume_reset_flag() -> None:
    if not st.session_state.pop("_ga_reset_upload_form", False):
        return
    for key in (
        "up_title", "up_description", "up_price", "up_condition", "up_location", "up_preference",
        "up_category", "up_subcategory", "up_color", "up_size",
        "up_age_min", "up_age_max", "up_height_min", "up_height_max",
        "up_chest_min", "up_chest_max", "up_waist_min", "up_waist_max", "up_foot_min", "up_foot_max",
    ):
        st.session_state.pop(key, None)
    st.session_state["up_photo_nonce"] = int(st.session_state.get("up_photo_nonce", 0)) + 1


def render(user: dict | None) -> None:
    if user is None:
        st.session_state["page"] = "auth"
        st.rerun()
        return
    if user["role"] != "parent":
        st.markdown('<div class="ga-callout warn"><span>⚙</span><div>Only parent accounts can contribute items. Sign in with a parent demo account to upload.</div></div>', unsafe_allow_html=True)
        return

    _consume_reset_flag()
    _ensure_defaults()
    uid = int(user["id"])
    parent = authentication.get_user(uid)
    default_location = parent.get("location") if parent.get("location") in config.HYDERABAD_LOCATIONS else "Other"

    ui.page_header(
        "Smart upload",
        "Pass it on in two minutes.",
        "Add a clear photo and the item's real measurements so GrowBuddy can match it to the right child. Every contribution is reviewed by an admin before it goes live.",
    )

    st.markdown(
        '<div class="ga-callout" style="margin-bottom:14px;"><span>✓</span><div>'
        '<b>How credits work:</b> choose <b>Exchange</b> and the platform sets a fixed credit value by category (never by the uploader). '
        'Those credits are <b>pending</b> until a request is accepted and the handover is confirmed. Choose <b>Donate</b> to give it free — donations earn 0 credits.'
        '</div></div>',
        unsafe_allow_html=True,
    )

    left, right = st.columns([0.95, 1.05], gap="large")

    # ---- Left column: photo + story ------------------------------------------
    with left:
        with st.container(key="ga_card_upload_photo"):
            st.markdown("#### 1 · Photo")
            uploaded = st.file_uploader(
                "Item photo (optional)", type=["jpg", "jpeg", "png", "webp", "gif"],
                key=f"up_photo_{st.session_state['up_photo_nonce']}",
                help="Up to 6 MB. Images are validated, resized to max 1200×900, saved locally in uploads/products/ and shown as JPEG.",
            )
            if uploaded is not None:
                try:
                    preview = _validate_image(uploaded.getvalue())
                    st.image(preview, caption="Preview — this exact processed image will be saved with the listing.", width="stretch")
                except GrowAgainError as exc:
                    ui.flash("error", str(exc))
            else:
                st.caption("No photo? We'll generate a local illustration for your category so the listing still looks right — no external image URLs are used.")

        with st.container(key="ga_card_upload_story"):
            st.markdown("#### 2 · Tell us about it")
            st.text_input("Product name *", key="up_title", placeholder="e.g. Rainbow Hop Round Neck Tee", max_chars=90)
            c1, c2 = st.columns(2)
            with c1:
                category = st.selectbox("Category *", config.CATEGORIES, key="up_category", on_change=_sync_category)
            with c2:
                subcategory = st.selectbox("Sub-category *", config.SUBCATEGORIES[category], key="up_subcategory")
            d1, d2 = st.columns(2)
            with d1:
                color = st.selectbox("Primary colour *", list(svg_art.COLOR_PALETTE.keys()), key="up_color")
            with d2:
                condition = st.selectbox("Condition *", config.CONDITIONS, key="up_condition",
                                         help="New, Like New, Excellent, Good or Fair — describe it honestly; parents rely on this.")
            size_label = st.selectbox("Size band *", config.SIZE_CODES, key="up_size", on_change=_apply_size_chart)
            preference_label = st.radio(
                "Contribution mode *", ["Exchange — earn Growth Credits", "Donate — free for the receiving parent"],
                key="up_preference", horizontal=False,
            )
            preference = "Donate" if preference_label.startswith("Donate") else "Exchange"
            reward = credits.credit_value_for(category, preference)
            if preference == "Exchange":
                st.markdown(
                    f'<div class="ga-callout"><span>◉</span><div><strong>{category} on Exchange = {reward} credits</strong>, set by the platform. '
                    f'You receive them only after a handover is confirmed; the receiver pays them at the same moment.</div></div>',
                    unsafe_allow_html=True,
                )
            else:
                st.markdown(
                    '<div class="ga-callout peach"><span>♻</span><div><strong>Donation mode:</strong> the item will be listed for <b>0 credits</b>. '
                    'It still counts toward your passed-on items and the impact dashboard, but earns no credits.</div></div>',
                    unsafe_allow_html=True,
                )

    # ---- Right column: measurements + listing metadata ----------------------
    with right:
        chart = _chart_for(st.session_state["up_size"])
        foot_basis = (
            "Footwear is matched using <b>foot length in cm</b> and age/height; chest and waist are not collected for shoes."
            if category == "Footwear" else
            "Clothing is matched using <b>height, chest and waist</b> measurements in cm. Enter the comfortable range the item actually fits — not just its label."
        )
        st.markdown(
            f"""
            <div class="ga-card" style="padding:20px;margin-bottom:10px;">
              <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap;">
                <h4 class="ga-serif" style="margin:0;color:#143D2B;">3 · Fit &amp; measurements</h4>
                <span class="ga-chip green">Size band {ui.esc(chart['code'])}</span>
              </div>
              <p class="ga-caption" style="margin:8px 0 0;">{foot_basis} The chart below is GrowAgain's illustrative demo size guide — always check the item's actual fit.</p>
              <div style="display:grid;grid-template-columns:repeat(3,1fr);gap:8px;margin-top:12px;">
                <div class="ga-insight" style="margin:0;padding:10px 12px;"><div class="ga-caption">Height</div><b style="color:#143D2B;">{chart['height_min']}–{chart['height_max']} cm</b></div>
                <div class="ga-insight" style="margin:0;padding:10px 12px;"><div class="ga-caption">Chest / Waist</div><b style="color:#143D2B;">{chart['chest_min']}–{chart['chest_max']} / {chart['waist_min']}–{chart['waist_max']}</b></div>
                <div class="ga-insight" style="margin:0;padding:10px 12px;"><div class="ga-caption">Foot length</div><b style="color:#143D2B;">{chart['foot_min']}–{chart['foot_max']} cm</b></div>
              </div>
            </div>
            """,
            unsafe_allow_html=True,
        )
        st.button("Use this size band's ranges  ↺", key="up_apply_chart", on_click=_apply_size_chart,
                  help="Resets the age and measurement inputs below to the values for the selected size band.")

        with st.container(key="ga_card_upload_measure"):
            st.markdown("#### 4 · Age & measurement ranges")
            a1, a2 = st.columns(2)
            with a1:
                age_min = st.number_input("Age group min (years) *", min_value=1.0, max_value=16.0, step=0.5, key="up_age_min")
            with a2:
                age_max = st.number_input("Age group max (years) *", min_value=1.0, max_value=16.0, step=0.5, key="up_age_max")
            height_min, height_max = _range("Height", "height", 40.0, 210.0)
            if category == "Footwear":
                foot_min, foot_max = _range("Foot length", "foot", 8.0, 35.0, step=0.1)
                chest_min = chest_max = waist_min = waist_max = None
            else:
                chest_min, chest_max = _range("Chest", "chest", 20.0, 140.0)
                waist_min, waist_max = _range("Waist", "waist", 20.0, 140.0)
                foot_min = foot_max = None
            p1, p2 = st.columns(2)
            with p1:
                original_price = st.number_input("Original price when new (₹) *", min_value=0.0, max_value=100000.0, value=600.0, step=50.0, key="up_price",
                                                 help="Used only to estimate the value kept in use on the impact dashboard.")
            with p2:
                location = st.selectbox("Pickup area *", config.HYDERABAD_LOCATIONS, key="up_location",
                                        index=config.HYDERABAD_LOCATIONS.index(default_location))
            description = st.text_area("Anything else parents should know? (optional)", key="up_description", max_chars=500,
                                       placeholder="e.g. Soft cotton, worn twice, no stains. Pickup near Madhapur metro.")

    st.markdown("<div style='height:12px'></div>", unsafe_allow_html=True)
    s1, s2, _ = st.columns([1.3, 1.1, 2.6])
    with s1:
        submit = st.button("Submit for admin approval  →", key="up_submit", type="primary", width="stretch")
    with s2:
        if st.button("View my listings", key="up_go_listings", width="stretch"):
            st.session_state["page"] = "exchanges"
            st.session_state["exchange_nav"] = "listings"
            st.rerun()

    if submit:
        try:
            if uploaded is not None:
                image_path = _save_uploaded_photo(uploaded)
            else:
                image_path = _generate_placeholder(category, subcategory, color, size_label)
            data = {
                "title": st.session_state.get("up_title", ""),
                "category": category, "subcategory": subcategory, "color": color,
                "size_label": size_label, "condition": condition, "preference": preference,
                "location": location, "description": description,
                "age_min": age_min, "age_max": age_max,
                "height_min": height_min, "height_max": height_max,
                "chest_min": chest_min, "chest_max": chest_max,
                "waist_min": waist_min, "waist_max": waist_max,
                "foot_min": foot_min, "foot_max": foot_max,
                "original_price": original_price, "image_path": image_path,
            }
            product_id = exchange.create_contribution(uid, data)
            product = exchange.get_product(product_id)
            _reset_form_after_submit()
            ui.flash("success", f"'{product['title']}' ({product['product_code']}) was submitted and is waiting for admin approval. Credits are pending until an exchange is confirmed.")
            st.session_state["page"] = "exchanges"
            st.session_state["exchange_nav"] = "listings"
            st.rerun()
        except GrowAgainError as exc:
            ui.flash("error", str(exc))
            st.rerun()
