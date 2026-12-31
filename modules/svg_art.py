"""Locally generated SVG product illustrations and brand assets.

No external image URLs are used anywhere in GrowAgain AI. Each synthetic
product gets its own flat, editorial-style illustration derived from its
category, subcategory, colour and product code.
"""
from __future__ import annotations

import hashlib
from html import escape

COLOR_PALETTE = {
    "Sunshine Yellow": {"main": "#F2C14E", "dark": "#C9992F", "bg": "#FFF6DC", "soft": "#FBE6A8"},
    "Berry Pink": {"main": "#E888A6", "dark": "#C25E7D", "bg": "#FDF0F4", "soft": "#F7C8D6"},
    "Ocean Blue": {"main": "#6DA7DE", "dark": "#3E7CB9", "bg": "#ECF5FD", "soft": "#B9D8F4"},
    "Sage Green": {"main": "#86B48F", "dark": "#4F8760", "bg": "#EEF6EF", "soft": "#C3DEC8"},
    "Coral": {"main": "#F1947F", "dark": "#CE6854", "bg": "#FEF1ED", "soft": "#F9C5B9"},
    "Lavender": {"main": "#A997DA", "dark": "#7C66B6", "bg": "#F5F1FC", "soft": "#D5CAEF"},
    "Terracotta": {"main": "#D78D65", "dark": "#AD6642", "bg": "#FBF1EA", "soft": "#F0C5AC"},
    "Teal": {"main": "#52AAA2", "dark": "#2E7E77", "bg": "#EBF7F5", "soft": "#A9DBD6"},
    "Mustard": {"main": "#DFAD3F", "dark": "#B68720", "bg": "#FCF5E0", "soft": "#F0D58D"},
    "Sky": {"main": "#89C6E8", "dark": "#589EC7", "bg": "#EEF9FD", "soft": "#C4E6F6"},
    "Rust": {"main": "#C96649", "dark": "#A2482F", "bg": "#FCEFE9", "soft": "#EAB5A3"},
    "Mint": {"main": "#8FD0B9", "dark": "#58A58B", "bg": "#EDF9F4", "soft": "#C5E9DC"},
    "Navy": {"main": "#4F6B94", "dark": "#324C72", "bg": "#EEF2F9", "soft": "#AFBFDA"},
    "Plum": {"main": "#9E6C94", "dark": "#784871", "bg": "#F8EFF6", "soft": "#D7B9D1"},
    "Forest": {"main": "#4F8A68", "dark": "#2F6548", "bg": "#EDF5EF", "soft": "#B8D5C2"},
    "Off White": {"main": "#EFE7D7", "dark": "#B9AE98", "bg": "#FAF8F2", "soft": "#E2D9C8"},
}


def _rng(seed: str) -> float:
    """Deterministic pseudo-random float in [0, 1)."""
    digest = hashlib.md5(seed.encode("utf-8")).hexdigest()
    return int(digest[:8], 16) / 0xFFFFFFFF


def _decor(accent: str, r: float) -> str:
    """Playful background ornaments shared by all cards."""
    x1 = 40 + int(r * 30)
    return f"""
    <circle cx="418" cy="58" r="54" fill="#FFFFFF" opacity="0.55"/>
    <circle cx="58" cy="316" r="68" fill="{accent}" opacity="0.22"/>
    <circle cx="392" cy="286" r="20" fill="{accent}" opacity="0.30"/>
    <path d="M52 78 q18 -28 36 0 q-18 22 -36 0z" fill="{accent}" opacity="0.45"/>
    <path d="M396 148 l5 13 13 5 -13 5 -5 13 -5 -13 -13 -5 13 -5z" fill="{accent}" opacity="0.65"/>
    <circle cx="{x1 + 230}" cy="316" r="5" fill="{accent}" opacity="0.55"/>
    <circle cx="{x1 + 252}" cy="330" r="3.5" fill="{accent}" opacity="0.45"/>
    <circle cx="84" cy="186" r="4" fill="{accent}" opacity="0.5"/>
    """


def _tee(c: dict, r: float, variant: str) -> str:
    main, dark, soft = c["main"], c["dark"], c["soft"]
    collar_extra = ""
    if variant == "polo":
        collar_extra = f"""
        <path d="M208 100 L232 136 L240 116 Z" fill="{soft}" stroke="{dark}" stroke-width="3"/>
        <path d="M272 100 L248 136 L240 116 Z" fill="{soft}" stroke="{dark}" stroke-width="3"/>
        <line x1="240" y1="124" x2="240" y2="186" stroke="{dark}" stroke-width="3" opacity="0.65"/>
        <circle cx="240" cy="152" r="3.5" fill="{dark}"/><circle cx="240" cy="172" r="3.5" fill="{dark}"/>"""
    elif variant == "striped":
        collar_extra = f"""
        <path d="M178 176 Q240 190 302 176" fill="none" stroke="{soft}" stroke-width="10" opacity="0.8"/>
        <path d="M182 206 Q240 220 298 206" fill="none" stroke="{soft}" stroke-width="10" opacity="0.8"/>
        <path d="M186 236 Q240 250 294 236" fill="none" stroke="{soft}" stroke-width="10" opacity="0.8"/>"""
    else:
        # playful graphic print: sun + leaf or heart
        if r < 0.5:
            collar_extra = f"""
            <circle cx="240" cy="190" r="24" fill="{soft}"/>
            <g stroke="{soft}" stroke-width="5" stroke-linecap="round">
              <line x1="240" y1="150" x2="240" y2="158"/><line x1="240" y1="222" x2="240" y2="230"/>
              <line x1="200" y1="190" x2="208" y2="190"/><line x1="272" y1="190" x2="280" y2="190"/>
              <line x1="212" y1="162" x2="218" y2="168"/><line x1="262" y1="212" x2="268" y2="218"/>
              <line x1="212" y1="218" x2="218" y2="212"/><line x1="262" y1="168" x2="268" y2="162"/>
            </g>
            <path d="M226 190 q14 -18 28 0 q-14 16 -28 0z" fill="{dark}" opacity="0.85"/>"""
        else:
            collar_extra = f"""
            <path d="M240 218 C206 194 212 158 240 172 C268 158 274 194 240 218 Z" fill="{soft}"/>
            <path d="M152 142 L162 162 L142 170" fill="none" stroke="{soft}" stroke-width="6" stroke-linecap="round"/>
            <text x="240" y="252" text-anchor="middle" font-family="Georgia, serif" font-size="15" fill="{dark}" opacity="0.85" letter-spacing="2">GROW</text>"""
    return f"""
    <g transform="translate(0, 4)">
      <ellipse cx="240" cy="296" rx="108" ry="10" fill="{dark}" opacity="0.12"/>
      <path d="M172 108 L214 92 Q240 114 266 92 L308 108 L350 154 L316 184 L296 164 L296 276 Q240 292 184 276 L184 164 L164 184 L130 154 Z"
            fill="{main}" stroke="{dark}" stroke-width="4" stroke-linejoin="round"/>
      <path d="M214 92 Q240 128 266 92" fill="none" stroke="{dark}" stroke-width="4"/>
      <path d="M184 164 L164 184 L150 168" fill="none" stroke="{dark}" stroke-width="3" opacity="0.45"/>
      <path d="M296 164 L316 184 L330 168" fill="none" stroke="{dark}" stroke-width="3" opacity="0.45"/>
      {collar_extra}
      <circle cx="266" cy="128" r="8" fill="{soft}" opacity="0.9"/>
    </g>"""


def _shirt(c: dict, r: float) -> str:
    main, dark, soft = c["main"], c["dark"], c["soft"]
    checks = ""
    if r > 0.45:
        checks = f"""
        <g opacity="0.28" stroke="{soft}" stroke-width="5">
          <line x1="190" y1="154" x2="190" y2="278"/><line x1="220" y1="146" x2="220" y2="284"/>
          <line x1="260" y1="146" x2="260" y2="284"/><line x1="290" y1="154" x2="290" y2="278"/>
          <line x1="176" y1="190" x2="304" y2="190"/><line x1="178" y1="222" x2="302" y2="222"/>
          <line x1="180" y1="254" x2="300" y2="254"/>
        </g>"""
    return f"""
    <g transform="translate(0, 4)">
      <ellipse cx="240" cy="296" rx="108" ry="10" fill="{dark}" opacity="0.12"/>
      <path d="M170 108 L212 92 Q240 116 268 92 L310 108 L352 156 L316 186 L296 166 L296 276 Q240 290 184 276 L184 166 L164 186 L128 156 Z"
            fill="{main}" stroke="{dark}" stroke-width="4" stroke-linejoin="round"/>
      {checks}
      <path d="M212 92 L236 132 L240 120 Z" fill="{soft}" stroke="{dark}" stroke-width="3" stroke-linejoin="round"/>
      <path d="M268 92 L244 132 L240 120 Z" fill="{soft}" stroke="{dark}" stroke-width="3" stroke-linejoin="round"/>
      <line x1="240" y1="120" x2="240" y2="282" stroke="{soft}" stroke-width="7"/>
      <line x1="240" y1="120" x2="240" y2="282" stroke="{dark}" stroke-width="2" opacity="0.45"/>
      <g fill="{dark}">
        <circle cx="240" cy="148" r="3.5"/><circle cx="240" cy="172" r="3.5"/>
        <circle cx="240" cy="196" r="3.5"/><circle cx="240" cy="220" r="3.5"/>
        <circle cx="240" cy="244" r="3.5"/>
      </g>
      <rect x="262" y="146" width="28" height="32" rx="5" fill="{soft}" opacity="0.85"/>
      <path d="M262 158 L290 158" stroke="{dark}" stroke-width="2" opacity="0.35"/>
    </g>"""


def _dress(c: dict, r: float) -> str:
    main, dark, soft = c["main"], c["dark"], c["soft"]
    dots = "".join(
        f'<circle cx="{x}" cy="{y}" r="{rad}" fill="{soft}" opacity="0.75"/>'
        for x, y, rad in [(200, 230, 6), (240, 246, 4), (280, 228, 6), (220, 268, 4),
                          (262, 274, 5), (302, 260, 3), (178, 258, 4)]
    )
    ruffle = f"""
      <path d="M140 270 Q160 288 180 270 Q200 288 220 270 Q240 288 260 270 Q280 288 300 270 Q320 288 340 270"
            fill="none" stroke="{soft}" stroke-width="7" stroke-linecap="round"/>
      <path d="M186 164 Q240 184 294 164" fill="none" stroke="{soft}" stroke-width="8"/>"""
    if r > 0.55:
        ruffle += f"""
        <path d="M240 174 l-16 -14 q16 2 16 14 q0 -12 16 -14 z" fill="{soft}" stroke="{dark}" stroke-width="2"/>
        <circle cx="240" cy="176" r="6" fill="{soft}" stroke="{dark}" stroke-width="2"/>"""
    return f"""
    <g transform="translate(0, 2)">
      <ellipse cx="240" cy="298" rx="118" ry="10" fill="{dark}" opacity="0.12"/>
      <path d="M190 100 L222 90 Q240 106 258 90 L290 100 L296 168 L344 268 Q288 298 240 298 Q192 298 136 268 L184 168 Z"
            fill="{main}" stroke="{dark}" stroke-width="4" stroke-linejoin="round"/>
      <path d="M222 90 Q240 122 258 90" fill="none" stroke="{dark}" stroke-width="4"/>
      <path d="M216 104 Q204 140 190 168" fill="none" stroke="{soft}" stroke-width="6" stroke-linecap="round"/>
      <path d="M264 104 Q276 140 290 168" fill="none" stroke="{soft}" stroke-width="6" stroke-linecap="round"/>
      {dots}
      {ruffle}
    </g>"""


def _ethnic(c: dict, r: float, lehenga: bool) -> str:
    main, dark, soft = c["main"], c["dark"], c["soft"]
    if lehenga:
        pattern = "".join(
            f'<path d="M{240 + dx} {232 + dy} l6 10 l-6 10 l-6 -10z" fill="{soft}" opacity="0.65"/>'
            for dx, dy in [(-56, 0), (-28, 22), (0, 0), (28, 22), (56, 0), (-42, 44), (0, 44), (42, 44)]
        )
        return f"""
        <g transform="translate(0, 2)">
          <ellipse cx="240" cy="298" rx="118" ry="10" fill="{dark}" opacity="0.12"/>
          <path d="M146 276 Q140 212 194 174 L286 174 Q340 212 334 276 Q240 302 146 276 Z"
                fill="{main}" stroke="{dark}" stroke-width="4" stroke-linejoin="round"/>
          <path d="M194 174 L286 174" stroke="{soft}" stroke-width="9" stroke-linecap="round"/>
          {pattern}
          <path d="M190 102 L220 92 Q240 108 260 92 L290 102 L294 166 L186 166 Z"
                fill="{soft}" stroke="{dark}" stroke-width="4" stroke-linejoin="round"/>
          <path d="M220 92 Q240 122 260 92" fill="none" stroke="{dark}" stroke-width="4"/>
          <path d="M240 112 L240 164" stroke="{dark}" stroke-width="2" opacity="0.4"/>
          <circle cx="240" cy="178" r="8" fill="{main}" stroke="{dark}" stroke-width="3"/>
          <path d="M182 106 Q138 60 122 108 Q142 150 182 106 Z" fill="{soft}" opacity="0.85" stroke="{dark}" stroke-width="3"/>
          <path d="M150 96 Q160 118 172 128" fill="none" stroke="{dark}" stroke-width="2" opacity="0.4"/>
        </g>"""
    embroidery = "".join(
        f'<circle cx="240" cy="{y}" r="4" fill="{soft}"/><path d="M228 {y} h24" stroke="{soft}" stroke-width="2" opacity="0.8"/>'
        for y in [150, 176, 202, 228]
    )
    return f"""
    <g transform="translate(0, 2)">
      <ellipse cx="240" cy="298" rx="94" ry="10" fill="{dark}" opacity="0.12"/>
      <path d="M196 102 L222 90 Q240 108 258 90 L284 102 L306 148 L290 164 L288 284 Q240 296 192 284 L190 164 L174 148 Z"
            fill="{main}" stroke="{dark}" stroke-width="4" stroke-linejoin="round"/>
      <path d="M222 90 Q240 124 258 90" fill="none" stroke="{dark}" stroke-width="4"/>
      <line x1="240" y1="122" x2="240" y2="288" stroke="{soft}" stroke-width="6"/>
      <line x1="192" y1="250" x2="192" y2="282" stroke="{soft}" stroke-width="5" stroke-linecap="round"/>
      <line x1="288" y1="250" x2="288" y2="282" stroke="{soft}" stroke-width="5" stroke-linecap="round"/>
      <path d="M196 276 Q240 288 284 276" fill="none" stroke="{soft}" stroke-width="5"/>
      {embroidery}
      <path d="M176 150 L202 138 M304 150 L278 138" stroke="{dark}" stroke-width="3" opacity="0.4" stroke-linecap="round"/>
    </g>"""


def _jacket(c: dict, r: float) -> str:
    main, dark, soft = c["main"], c["dark"], c["soft"]
    if r > 0.5:
        detail = f"""
        <path d="M188 190 Q240 202 292 190 M188 220 Q240 232 292 220 M188 250 Q240 262 292 250"
              fill="none" stroke="{soft}" stroke-width="6" opacity="0.7"/>"""
    else:
        detail = f"""
        <path d="M198 190 L226 208 L198 226 Z" fill="{soft}" opacity="0.65"/>
        <path d="M282 190 L254 208 L282 226 Z" fill="{soft}" opacity="0.65"/>
        <rect x="206" y="242" width="26" height="22" rx="4" fill="{soft}" opacity="0.6"/>
        <rect x="248" y="242" width="26" height="22" rx="4" fill="{soft}" opacity="0.6"/>"""
    return f"""
    <g transform="translate(0, 2)">
      <ellipse cx="240" cy="298" rx="104" ry="10" fill="{dark}" opacity="0.12"/>
      <path d="M198 98 Q240 72 282 98 Q300 114 294 130 Q270 128 256 112 L240 128 L224 112 Q210 128 186 130 Q180 114 198 98 Z"
            fill="{soft}" stroke="{dark}" stroke-width="4" stroke-linejoin="round"/>
      <path d="M166 112 L220 92 L240 124 L260 92 L314 112 L352 160 L316 190 L302 168 L302 282 Q240 294 178 282 L178 168 L164 190 L128 160 Z"
            fill="{main}" stroke="{dark}" stroke-width="4" stroke-linejoin="round"/>
      <line x1="240" y1="124" x2="240" y2="288" stroke="{soft}" stroke-width="7"/>
      <line x1="240" y1="124" x2="240" y2="288" stroke="{dark}" stroke-width="2" stroke-dasharray="6 5" opacity="0.6"/>
      <rect x="234" y="146" width="12" height="20" rx="4" fill="{soft}" stroke="{dark}" stroke-width="2"/>
      {detail}
      <path d="M178 268 Q240 282 302 268" fill="none" stroke="{soft}" stroke-width="8"/>
    </g>"""


def _bottoms(c: dict, r: float) -> str:
    main, dark, soft = c["main"], c["dark"], c["soft"]
    pocket = f"""
      <path d="M176 118 Q192 136 178 146" fill="none" stroke="{dark}" stroke-width="3" opacity="0.55"/>
      <path d="M304 118 Q288 136 302 146" fill="none" stroke="{dark}" stroke-width="3" opacity="0.55"/>
      <path d="M240 122 L240 182 Q250 176 248 160" fill="none" stroke="{dark}" stroke-width="3" opacity="0.55"/>
      <path d="M186 280 Q200 276 214 280 M266 280 Q280 276 294 280" fill="none" stroke="{soft}" stroke-width="4" opacity="0.75"/>"""
    if r > 0.5:
        pocket += f"""
        <circle cx="240" cy="114" r="7" fill="{soft}" stroke="{dark}" stroke-width="2"/>
        <path d="M186 196 L216 192 M264 192 L294 196" stroke="{soft}" stroke-width="4" opacity="0.65" stroke-linecap="round"/>"""
    return f"""
    <g transform="translate(0, 2)">
      <ellipse cx="240" cy="296" rx="98" ry="10" fill="{dark}" opacity="0.12"/>
      <path d="M176 104 L304 104 L318 284 L260 284 L246 182 L232 284 L162 284 Z"
            fill="{main}" stroke="{dark}" stroke-width="4" stroke-linejoin="round"/>
      <rect x="176" y="98" width="128" height="24" rx="6" fill="{soft}" stroke="{dark}" stroke-width="4"/>
      <line x1="204" y1="100" x2="204" y2="121" stroke="{dark}" stroke-width="3" opacity="0.6"/>
      <line x1="276" y1="100" x2="276" y2="121" stroke="{dark}" stroke-width="3" opacity="0.6"/>
      <line x1="240" y1="122" x2="240" y2="132" stroke="{dark}" stroke-width="3"/>
      {pocket}
      <path d="M232 182 L246 182" stroke="{dark}" stroke-width="4"/>
    </g>"""


def _footwear(c: dict, r: float, variant: str) -> str:
    main, dark, soft = c["main"], c["dark"], c["soft"]
    if variant in {"sandals", "floaters"}:
        strap = f"""
        <path d="M132 246 Q190 214 250 224 Q285 230 304 252" fill="none" stroke="{main}" stroke-width="15" stroke-linecap="round"/>
        <path d="M188 224 Q222 190 268 204" fill="none" stroke="{soft}" stroke-width="11" stroke-linecap="round"/>
        <circle cx="252" cy="216" r="8" fill="{dark}"/>
        <path d="M124 266 Q236 290 330 266" fill="none" stroke="{dark}" stroke-width="4" opacity="0.25"/>"""
    else:
        strap = f"""
        <path d="M150 240 Q160 186 216 178 Q260 172 286 204 Q316 220 330 246 Z"
              fill="{main}" stroke="{dark}" stroke-width="4" stroke-linejoin="round"/>
        <path d="M150 240 Q162 196 204 186 Q178 208 178 240 Z" fill="{soft}" opacity="0.8"/>
        <path d="M214 184 Q194 204 194 222 M244 186 Q230 206 230 226 M272 200 Q260 216 260 232"
              fill="none" stroke="#FFFFFF" stroke-width="5" stroke-linecap="round" opacity="0.9"/>
        <path d="M240 186 Q262 180 276 196" fill="none" stroke="{dark}" stroke-width="5" stroke-linecap="round"/>
        <circle cx="233" cy="212" r="5" fill="{dark}"/><circle cx="257" cy="218" r="5" fill="{dark}"/>"""
    return f"""
    <g transform="translate(0, 2)">
      <ellipse cx="238" cy="286" rx="116" ry="10" fill="{dark}" opacity="0.12"/>
      <path d="M124 246 Q130 234 152 235 L316 239 Q338 242 338 258 Q336 270 318 272 L140 272 Q120 268 124 246 Z"
            fill="{soft}" stroke="{dark}" stroke-width="4" stroke-linejoin="round"/>
      <path d="M126 260 Q232 278 336 260" fill="none" stroke="#FFFFFF" stroke-width="5" opacity="0.65"/>
      {strap}
      <path d="M312 242 Q336 238 350 250" fill="none" stroke="{dark}" stroke-width="4" stroke-linecap="round"/>
      <path d="M140 262 l16 0 M188 268 l22 0 M252 270 l22 0" stroke="{dark}" stroke-width="3" opacity="0.35" stroke-linecap="round"/>
    </g>"""


def render_product_svg(
    product_code: str,
    category: str,
    subcategory: str,
    color: str,
    size_label: str = "",
) -> str:
    """Return a complete, self-contained SVG string for a product."""
    palette = COLOR_PALETTE.get(color, COLOR_PALETTE["Sage Green"])
    main, dark, bg, soft = palette["main"], palette["dark"], palette["bg"], palette["soft"]
    r = _rng(f"{product_code}-{category}-{subcategory}-{color}")
    sub = (subcategory or "").lower()

    if category == "T-Shirt":
        art = _tee({"main": main, "dark": dark, "soft": soft}, r, "polo" if "polo" in sub else "striped" if "striped" in sub else "graphic")
    elif category == "Shirt":
        art = _shirt({"main": main, "dark": dark, "soft": soft}, r)
    elif category == "Dress":
        art = _dress({"main": main, "dark": dark, "soft": soft}, r)
    elif category == "Jacket":
        art = _jacket({"main": main, "dark": dark, "soft": soft}, r)
    elif category == "Bottoms":
        art = _bottoms({"main": main, "dark": dark, "soft": soft}, r)
    elif category == "Ethnic Wear":
        art = _ethnic({"main": main, "dark": dark, "soft": soft}, r, "lehenga" in sub)
    elif category == "Footwear":
        art = _footwear({"main": main, "dark": dark, "soft": soft}, r, "sandals" if "sandal" in sub else "floaters" if "floater" in sub else "sneaker")
    else:
        # Fallback: folded garment stack
        art = f"""
        <g>
          <rect x="150" y="180" width="190" height="92" rx="22" fill="{main}" stroke="{dark}" stroke-width="4"/>
          <rect x="164" y="146" width="164" height="72" rx="20" fill="{soft}" stroke="{dark}" stroke-width="4"/>
          <path d="M190 164 Q244 182 302 164" fill="none" stroke="{dark}" stroke-width="3" opacity="0.5"/>
        </g>"""

    label = escape(category.upper())
    size = escape(size_label or "GROWAGAIN")
    code = escape(product_code.replace("GA-", "GA "))
    accent = dark
    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 480 360" width="480" height="360" role="img" aria-label="{escape(category)} illustration">
  <rect width="480" height="360" rx="30" fill="{bg}"/>
  {_decor(accent, r)}
  {art}
  <g font-family="Segoe UI, Arial, sans-serif">
    <rect x="26" y="24" width="{max(96, 20 + len(category) * 10)}" height="28" rx="14" fill="#FFFFFF" opacity="0.82"/>
    <text x="40" y="42" font-size="11" font-weight="700" fill="{dark}" letter-spacing="1.4">{label}</text>
    <text x="454" y="42" text-anchor="end" font-size="11" font-weight="700" fill="{dark}" opacity="0.75" letter-spacing="1">{size}</text>
    <text x="26" y="338" font-size="10" font-weight="600" fill="{dark}" opacity="0.62" letter-spacing="1.6">GROWAGAIN AI · {code}</text>
  </g>
</svg>"""


def render_empty_state_svg(title: str = "Nothing here yet", tone: str = "sage") -> str:
    """Friendly inline SVG used for empty-state panels."""
    palettes = {
        "sage": ("#DDEBDD", "#86B48F", "#4F8760", "#F6FAF5"),
        "peach": ("#FBE3D4", "#F1947F", "#C45E49", "#FFF8F3"),
        "sky": ("#DCEBF7", "#6DA7DE", "#3E7CB9", "#F5FAFE"),
        "gold": ("#F8EDC8", "#DFAD3F", "#A87D1C", "#FFFBEF"),
    }
    soft, mid, dark, bg = palettes.get(tone, palettes["sage"])
    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 420 190" width="420" height="190">
  <rect width="420" height="190" rx="24" fill="{bg}"/>
  <circle cx="210" cy="98" r="64" fill="{soft}"/>
  <path d="M160 130 Q210 92 260 130" fill="none" stroke="{mid}" stroke-width="9" stroke-linecap="round"/>
  <path d="M184 96 Q210 66 236 96" fill="none" stroke="{dark}" stroke-width="5" stroke-linecap="round" opacity="0.75"/>
  <circle cx="186" cy="112" r="5" fill="{dark}"/><circle cx="234" cy="112" r="5" fill="{dark}"/>
  <path d="M200 124 Q210 134 220 124" fill="none" stroke="{dark}" stroke-width="5" stroke-linecap="round"/>
  <path d="M114 52 l4 10 10 4 -10 4 -4 10 -4 -10 -10 -4 10 -4z" fill="{mid}" opacity="0.7"/>
  <circle cx="322" cy="62" r="7" fill="{mid}" opacity="0.55"/>
  <circle cx="86" cy="146" r="5" fill="{dark}" opacity="0.35"/>
  <text x="210" y="174" text-anchor="middle" font-family="Georgia, serif" font-size="15" fill="{dark}">{escape(title)}</text>
</svg>"""
