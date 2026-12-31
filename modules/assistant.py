"""GrowBuddy: a local, rule-based retail agent (NOT a large language model).

Default operation is 100% offline and deterministic:
  * regex/rule slot extraction (age, height, category, size, credits, location, condition)
  * real SQLite + recommendation + growth-forecast + wallet tool calls
  * action-trace steps and grounded explanations

Optional enhancement: if ``GROWAGAIN_LOCAL_LLM_URL`` points to a locally running
OpenAI-compatible server (for example Ollama), it is used ONLY to rephrase
greeting/help/fallback text. It is never required and never invents product
facts, prices or forecasts.
"""
from __future__ import annotations

import json
import os
import re
import urllib.request
from pathlib import Path
from typing import Any, Optional

import config
import database
from modules import analytics, authentication, credits, exchange, growth_prediction, recommendations
from modules.errors import GrowAgainError

MAX_MESSAGE_LEN = 500
DEFAULT_TOP_N = 3

CATEGORY_PATTERNS = [
    ("T-Shirt", r"\bt[\s-]?shirts?\b|\btees?\b"),
    ("Footwear", r"\bfootwear\b|\bfoot\s*wear\b|\bshoes?\b|\bsneakers?\b|\bsandals?\b|\bfloaters?\b|\bchappals?\b|\bchappal\b"),
    ("Dress", r"\bdress(?:es)?\b|\bfrocks?\b|\bgowns?\b"),
    ("Jacket", r"\bjackets?\b|\bhoodies?\b|\bsweaters?\b|\bwindcheaters?\b|\bouterwear\b"),
    ("Ethnic Wear", r"\bethnic\b|\bkurtas?\b|\blehengas?\b|\bsalwar\b|\bdhoti\b|\btraditional\b|\bfestive wear\b"),
    ("Bottoms", r"\bbottoms?\b|\bjeans?\b|\btrousers?\b|\bpants?\b|\bshorts?\b|\bjoggers?\b|\bleggings?\b|\btrack pants?\b"),
    ("Shirt", r"\bshirts?\b"),
    ("Clothing", r"\bclothes?\b|\bclothing\b|\boutfits?\b|\bgarments?\b|\bwear\b"),
]


# ---------------------------------------------------------------------------
# Rule-based parsing (transparent, local, no LLM)
# ---------------------------------------------------------------------------
def _extract_category(text: str) -> Optional[str]:
    for category, pattern in CATEGORY_PATTERNS:
        if re.search(pattern, text, flags=re.IGNORECASE):
            return category
    return None


def _extract_size(text: str) -> tuple[Optional[str], str]:
    """Return (size_code, text with the matched size span removed)."""
    patterns = [
        r"\bsize\s*(?:is|of|=|:)?\s*(\d{1,2})\s*(?:-|–|to)\s*(\d{1,2})\s*(?:y|yr|yrs|years?)?\b",
        r"\b(\d{1,2})\s*(?:-|–|to)\s*(\d{1,2})\s*(?:y|yr|yrs|years?)\b",
    ]
    for pattern in patterns:
        match = re.search(pattern, text, flags=re.IGNORECASE)
        if match:
            code = f"{int(match.group(1))}-{int(match.group(2))}Y"
            if code in config.SIZE_CODES:
                return code, text[:match.start()] + " " + text[match.end():]
    return None, text


def _extract_age(text: str) -> Optional[float]:
    patterns = [
        r"(?<![\d.])(\d{1,2}(?:\.\d)?)\s*(?:years?|yrs?|y)(?:\s*old)?\b",
        r"\bage\s*(?:is|of|=|:)?\s*(\d{1,2}(?:\.\d)?)\b",
    ]
    for pattern in patterns:
        match = re.search(pattern, text, flags=re.IGNORECASE)
        if match:
            value = float(match.group(1))
            if 1.0 <= value <= 16.0:
                return value
    return None


def _extract_height(text: str) -> Optional[float]:
    patterns = [
        r"(?<![\d.])(\d{2,3}(?:\.\d)?)\s*cm\b",
        r"\bheight\s*(?:is|of|=|:)?\s*(\d{2,3}(?:\.\d)?)\b",
    ]
    for pattern in patterns:
        match = re.search(pattern, text, flags=re.IGNORECASE)
        if match:
            value = float(match.group(1))
            if 50.0 <= value <= 200.0:
                return value
    return None


def _extract_budget(text: str) -> tuple[Optional[int], bool]:
    """Return (explicit credit budget, wants_within_my_credits)."""
    budget = None
    patterns = [
        r"(?:under|below|within|less than|up ?to|upto|max(?:imum)?|budget(?: is| of|=|:)?|for|have|with|only)\s*(?:rs\.?|₹)?\s*(\d{1,4})\s*(?:growth\s+)?credits?\b",
        r"\bbudget\s*(?:is|of|=|:)?\s*(?:rs\.?|₹)?\s*(\d{1,4})\b",
    ]
    for pattern in patterns:
        match = re.search(pattern, text, flags=re.IGNORECASE)
        if match:
            budget = max(0, int(match.group(1)))
            break
    within = bool(re.search(
        r"(?:within|with|using|from|in)\s+my\s+(?:growth\s+)?credits?\b|\bwithin\s+credits?\b|"
        r"\bcredits?\s+i\s+have\b|\bthat\s+i\s+can\s+afford\b|\bi\s+can\s+afford\b",
        text, flags=re.IGNORECASE,
    ))
    return budget, within


def _extract_condition(text: str) -> Optional[str]:
    if re.search(r"\blike[\s-]?new\b", text, flags=re.IGNORECASE):
        return "Like New"
    if re.search(r"\b(?:brand[\s-]?new|new condition|unused)\b", text, flags=re.IGNORECASE):
        return "New"
    if re.search(r"\bexcellent\b", text, flags=re.IGNORECASE):
        return "Excellent"
    if re.search(r"\b(?:good condition|at least good)\b", text, flags=re.IGNORECASE):
        return "Good"
    return None


def _extract_location(text: str) -> Optional[str]:
    lowered = text.lower()
    for loc in config.HYDERABAD_LOCATIONS:
        if loc == "Other":
            continue
        if re.search(r"\b" + re.escape(loc.lower()) + r"\b", lowered):
            return loc
    return None


def _classify_intent(text: str, category: Optional[str], slots: dict) -> str:
    lowered = text.lower().strip()

    growth_re = (
        r"\bpredict\b|\bforecast\b|\bfuture\s+(?:size|height)\b|\bhow tall\b|"
        r"\bgrowth\s+(?:prediction|forecast|estimate|tracker|graph|chart)\b|"
        r"\bsize\s+(?:in|after)\s+(?:\d+|three|six)\s*months?\b|"
        r"\b(?:3|6|three|six)[\s-]months?\b.*\b(?:height|size|grow|taller)\b|"
        r"\bhow (?:much|many)\b.*\b(?:grow|taller)\b|\bnext\s+(?:clothing\s+)?size\b|"
        r"\bwhat size\b.*\b(?:will|next|future|later)\b|\bwill my child grow\b"
    )
    earn_re = (
        r"\bhow (?:many|much)\b.*\bcredits?\b.*\b(?:earn|get|receive|make|worth)\b|"
        r"\bcredits?\b.*\b(?:can|will|could|do)\s+i\s+(?:earn|get|receive|make)\b|"
        r"\b(?:earn|make)\b.*\bcredits?\b|"
        r"\bcredits?\s+(?:for|on|from)\s+(?:selling|exchanging|donating|listing|a |an )|"
        r"\bcredit\s+(?:value|values|rate|rates|reward|rewards|chart|table|economy)\b|"
        r"\bhow (?:do|does) credits work\b|\bwhat (?:are|is) (?:the )?credit (?:rate|value)s?\b"
    )
    wallet_re = (
        r"\b(?:my|current)\s+(?:credit\s+)?(?:balance|wallet)\b|\bcredit balance\b|\bwallet\b|"
        r"\bhow many credits? (?:do|have) i (?:have|got)\b|\bhow many credits? do i have\b"
    )
    donate_re = r"\bdonat(?:e|ing|ion|ions)\b|\bgive away\b|\bdeclutter\b"
    status_re = (
        r"\bmy\s+(?:exchange\s+)?requests?\b|\bmy\s+(?:exchanges|listings)\b|\brequest status\b|"
        r"\bexchange status\b|\bwho requested\b|\bstatus of my\b|\bmy items\b"
    )
    thanks_re = r"\b(?:thanks|thank you|thx|great|awesome|perfect)\b"
    help_re = r"\bhelp\b|\bwhat can you do\b|\bhow (?:do|does) (?:this|you|growbuddy) work\b|\bfeatures\b|\bcommands\b|\bwhat do you do\b"
    greeting_re = r"^(?:hi|hii+|hello|hey|namaste|vanakkam|good (?:morning|afternoon|evening))\b"
    recommend_re = (
        r"\b(?:need|needs|find|show|recommend|suggest|looking for|browse|buy|get me|options?|suitable|available)\b|"
        r"\bwhat can i (?:get|request)\b|\baffordable\b"
    )

    if re.search(growth_re, lowered):
        return "growth"
    if re.search(earn_re, lowered):
        return "earn_credits"
    if re.search(wallet_re, lowered):
        return "wallet"
    if re.search(donate_re, lowered):
        return "donate_advice"
    if re.search(status_re, lowered):
        return "exchange_status"
    if category is not None or re.search(recommend_re, lowered) or slots.get("within_my_credits") or slots.get("max_credits") is not None:
        return "recommend"
    if re.search(help_re, lowered):
        return "help"
    if re.search(thanks_re, lowered):
        return "thanks"
    if re.search(greeting_re, lowered):
        return "greeting"
    return "fallback"


def parse_message(text: str) -> dict:
    """Extract intent and slots from natural language using deterministic rules."""
    original = (text or "").strip()
    lowered = original.lower()
    size_label, age_text = _extract_size(lowered)
    age = _extract_age(age_text)
    height = _extract_height(lowered)
    category = _extract_category(lowered)
    max_credits, within_my_credits = _extract_budget(lowered)
    location = _extract_location(lowered)
    condition = _extract_condition(lowered)
    slots = {
        "age_years": age,
        "height_cm": height,
        "category": category,
        "size_label": size_label,
        "max_credits": max_credits,
        "within_my_credits": within_my_credits,
        "location": location,
        "min_condition": condition,
    }
    intent = _classify_intent(lowered, category, slots)
    return {"text": original, "intent": intent, "slots": slots}


# ---------------------------------------------------------------------------
# Optional local LLM (strictly optional phrasing enhancement)
# ---------------------------------------------------------------------------
def _optional_local_polish(message: str, draft: str) -> Optional[str]:
    url = os.environ.get(config.LOCAL_LLM_URL_ENV, "").strip()
    if not url:
        return None
    model = os.environ.get(config.LOCAL_LLM_MODEL_ENV, "llama3.2").strip() or "llama3.2"
    payload = {
        "model": model,
        "messages": [
            {"role": "system", "content": "You are GrowBuddy, a warm retail assistant. Reword the supplied reply without adding facts, numbers or promises."},
            {"role": "user", "content": f"User: {message}\nDraft reply: {draft}\nReturn only the reworded reply."},
        ],
        "temperature": 0.2,
        "max_tokens": 180,
        "stream": False,
    }
    try:
        req = urllib.request.Request(url, data=json.dumps(payload).encode("utf-8"),
                                     headers={"Content-Type": "application/json"}, method="POST")
        with urllib.request.urlopen(req, timeout=2.5) as response:
            data = json.loads(response.read().decode("utf-8"))
        content = data.get("choices", [{}])[0].get("message", {}).get("content", "").strip()
        return content if content and len(content) <= 1200 else None
    except Exception:
        # Any failure silently falls back to the deterministic local reply.
        return None


# ---------------------------------------------------------------------------
# Chat persistence
# ---------------------------------------------------------------------------
def save_message(user_id: int, role: str, content: str, metadata: Optional[dict] = None,
                 db_path: Optional[str | Path] = None) -> int:
    if role not in ("user", "assistant"):
        raise ValueError("role must be user or assistant")
    with database.connection(db_path) as conn:
        with database.transaction(conn):
            cur = conn.execute(
                "INSERT INTO chat_messages (user_id, role, content, metadata, created_at) VALUES (?, ?, ?, ?, ?)",
                (user_id, role, content, json.dumps(metadata or {}, ensure_ascii=False), database.now_iso()),
            )
            return int(cur.lastrowid)


def get_chat_history(user_id: int, limit: int = 100, db_path: Optional[str | Path] = None) -> list[dict]:
    with database.connection(db_path) as conn:
        rows = conn.execute(
            "SELECT id, user_id, role, content, metadata, created_at FROM ("
            "SELECT id, user_id, role, content, metadata, created_at FROM chat_messages WHERE user_id = ? "
            "ORDER BY id DESC LIMIT ?) ORDER BY id ASC",
            (user_id, int(limit)),
        ).fetchall()
    out = []
    for row in rows:
        item = dict(row)
        try:
            item["metadata"] = json.loads(item["metadata"] or "{}")
        except (TypeError, ValueError):
            item["metadata"] = {}
        out.append(item)
    return out


def clear_chat(user_id: int, db_path: Optional[str | Path] = None) -> None:
    with database.connection(db_path) as conn:
        with database.transaction(conn):
            conn.execute("DELETE FROM chat_messages WHERE user_id = ?", (user_id,))


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
def _action(label: str, page: str, tone: str = "secondary") -> dict:
    return {"label": label, "page": page, "tone": tone}


def _step(label: str, detail: str) -> dict:
    return {"label": label, "detail": detail}


def _profile_step(child: Optional[dict], ad_hoc: bool, slots: dict) -> str:
    if child is None:
        return "No saved child profile found, and no age was stated in the message."
    if ad_hoc:
        bits = [f"using stated age {child['age_years']:g} yrs"]
        if slots.get("height_cm"):
            bits.append(f"stated height {child['height_cm']:g} cm")
        else:
            bits.append(f"height estimated at {child['height_cm']:g} cm for that age")
        bits.append("chest/waist/foot not assumed")
        return "; ".join(bits) + "."
    bits = [f"{child['name']}, {child['age_years']:g} yrs, {child['height_cm']:g} cm"]
    if child.get("chest_cm"):
        bits.append(f"chest {child['chest_cm']:g} cm")
    if child.get("waist_cm"):
        bits.append(f"waist {child['waist_cm']:g} cm")
    if child.get("foot_length_cm"):
        bits.append(f"foot {child['foot_length_cm']:g} cm")
    return "Saved profile: " + ", ".join(bits) + "."


def _resolve_child(user_id: int, slots: dict, db_path=None) -> tuple[Optional[dict], bool, Optional[str]]:
    """Return (child_for_matching, is_ad_hoc, saved_child_name)."""
    profile = authentication.get_child_profile(user_id, db_path)
    stated_age = slots.get("age_years")
    stated_height = slots.get("height_cm")
    if profile is not None:
        if stated_age is None:
            child = dict(profile)
            if stated_height is not None:
                child["height_cm"] = stated_height
            return child, False, profile["name"]
        if abs(float(profile["age_years"]) - float(stated_age)) <= 0.75:
            child = dict(profile)
            child["age_years"] = float(stated_age)
            if stated_height is not None:
                child["height_cm"] = stated_height
            return child, False, profile["name"]
        # Different age stated: evaluate an ad-hoc profile, do not overwrite the saved one.
        ref_height = _reference_height(stated_age)
        return {
            "name": profile["name"], "age_years": float(stated_age),
            "height_cm": float(stated_height) if stated_height is not None else ref_height,
            "chest_cm": None, "waist_cm": None, "foot_length_cm": None,
        }, True, profile["name"]
    if stated_age is not None:
        return {
            "name": "your child", "age_years": float(stated_age),
            "height_cm": float(stated_height) if stated_height is not None else _reference_height(stated_age),
            "chest_cm": None, "waist_cm": None, "foot_length_cm": None,
        }, True, None
    return None, False, None


def _reference_height(age: float) -> float:
    low = max(3, min(14, int(age)))
    high = min(14, low + 1)
    if low == high:
        return float(config.AGE_HEIGHT_REFERENCE[low])
    frac = age - low
    return round(config.AGE_HEIGHT_REFERENCE[low] + (config.AGE_HEIGHT_REFERENCE[high] - config.AGE_HEIGHT_REFERENCE[low]) * frac, 1)


def _format_money_free(cost: int) -> str:
    return "Free donation" if cost == 0 else f"{cost} credits"


def _available_inventory_by_category(conn, size_label: Optional[str] = None) -> dict[str, int]:
    if size_label:
        rows = conn.execute(
            "SELECT category, COUNT(*) AS n FROM products WHERE status = 'Available' AND size_label = ? GROUP BY category",
            (size_label,),
        ).fetchall()
    else:
        rows = conn.execute("SELECT category, COUNT(*) AS n FROM products WHERE status = 'Available' GROUP BY category").fetchall()
    counts = {c: 0 for c in config.CATEGORIES}
    for row in rows:
        counts[row["category"]] = int(row["n"])
    return counts


# ---------------------------------------------------------------------------
# Intent handlers
# ---------------------------------------------------------------------------
def _handle_recommend(user_id: int, parsed: dict, steps: list[dict], db_path=None) -> dict:
    slots = parsed["slots"]
    user = authentication.get_user(user_id, db_path)
    balance = int(user["credit_balance"])
    category = slots["category"]
    category_label = category or "anything"
    slot_bits = [f"category={category_label}"]
    if slots["age_years"] is not None:
        slot_bits.append(f"age={slots['age_years']:g}y")
    if slots["size_label"]:
        slot_bits.append(f"size={slots['size_label']}")
    if slots["within_my_credits"]:
        slot_bits.append("within my credits")
    if slots["max_credits"] is not None:
        slot_bits.append(f"budget={slots['max_credits']} credits")
    if slots["location"]:
        slot_bits.append(f"location={slots['location']}")
    if slots["min_condition"]:
        slot_bits.append(f"condition≥{slots['min_condition']}")
    steps.append(_step("Understanding request", "Rule-based parser extracted: " + ", ".join(slot_bits) + "."))

    child, ad_hoc, saved_name = _resolve_child(user_id, slots, db_path)
    steps.append(_step("Checking child profile", _profile_step(child, ad_hoc, slots)))
    if child is None:
        reply = (
            "I'd love to find a good fit, but I don't have your child's profile yet and no age was stated. "
            "Add your child's age and height in **Child Profile**, or tell me their age like "
            "*“My child is 6 years old and needs a T-shirt.”*"
        )
        return {"reply": reply, "metadata": {
            "intent": "recommend", "slots": slots, "product_ids": [], "steps": steps,
            "quick_actions": [_action("Open Child Profile", "profile", "primary")],
        }}

    effective_budget = slots["max_credits"]
    if slots["within_my_credits"]:
        effective_budget = balance if effective_budget is None else min(effective_budget, balance)
    elif effective_budget is not None:
        effective_budget = min(effective_budget, balance)

    try:
        all_matches = recommendations.recommend_products(
            user_id, category=category, size_label=slots["size_label"], max_credits=effective_budget,
            location=slots["location"], min_condition=slots["min_condition"], include_adjacent=True,
            top_n=None, child=child, db_path=db_path,
        )
    except GrowAgainError as exc:
        raise exc

    active_filters = []
    if category:
        active_filters.append(f"{category} (incl. close alternatives)" if category in ("T-Shirt", "Dress", "Shirt", "Ethnic Wear") else category)
    if slots["size_label"]:
        active_filters.append(f"size {slots['size_label']}")
    if effective_budget is not None:
        active_filters.append(f"≤ {effective_budget} credits")
    if slots["location"]:
        active_filters.append(slots["location"])
    if slots["min_condition"]:
        active_filters.append(f"{slots['min_condition']}+")
    filter_text = "; ".join(active_filters) if active_filters else "no extra filters"
    steps.append(_step(
        "Searching inventory",
        f"Checked Available listings owned by other parents ({filter_text}); {len(all_matches)} compatible match(es) found.",
    ))

    top = all_matches[:DEFAULT_TOP_N]
    if not top:
        steps.append(_step("Ranking matches", "No eligible candidates passed the filters — nothing to rank."))
        steps.append(_step("Explaining recommendation", "Prepared specific suggestions to widen the search."))
        reply = (
            "I couldn't find an available item that passes those filters right now. "
            "Try one of these:\n"
            "- Widen the category (for example, *clothes* instead of *T-shirt*)\n"
            "- Remove the size or condition filter\n"
            "- Search **within my credits** or check another Hyderabad location\n"
            "- List an outgrown item in Exchange or Donate mode to keep the circle moving"
        )
        return {"reply": reply, "metadata": {
            "intent": "recommend", "slots": slots, "product_ids": [], "steps": steps,
            "quick_actions": [_action("Browse Marketplace", "marketplace"), _action("Upload an item", "upload", "primary")],
        }}

    top_score = max(item["match_percentage"] for item in top)
    steps.append(_step(
        "Ranking matches",
        "Applied hybrid score: 45% measurements + 25% category + 15% condition + 15% affordability "
        f"(MinMaxScaler + OneHotEncoder). Top {len(top)} of {len(all_matches)} selected; best score {top_score}%.",
    ))
    steps.append(_step(
        "Explaining recommendation",
        "Generated factor-by-factor reasons from the score components and checked wallet affordability.",
    ))

    wallet = credits.get_wallet_summary(user_id, db_path)
    child_for_text = f"**{child['name']}**" if not ad_hoc and saved_name else "the child profile you described"
    intro_bits = []
    if ad_hoc:
        intro_bits.append(
            f"I used the age you mentioned ({child['age_years']:g} yrs) with an estimated height of {child['height_cm']:g} cm "
            "for this search. Add chest, waist and foot measurements in Child Profile for sharper fit checks."
        )
    lines = []
    if intro_bits:
        lines.append(" ".join(intro_bits))
    lines.append(f"Here are GrowBuddy's top {len(top)} matches for {child_for_text} from real, available listings:")
    for rank, item in enumerate(top, start=1):
        lines.append(
            f"\n**{rank}. {item['title']}** — {item['match_percentage']}% match · {_format_money_free(item['credit_cost'])} · "
            f"{item['condition']} · size {item['size_label']}\n"
            f"{item['explanation']}\n"
            f"Fit notes: {item['fit_summary']}."
        )

    best = top[0]
    if best["can_afford"]:
        suggestion = (
            f"**Suggested next step — Request:** tap Request on the shortlist below. "
            f"If the contributor accepts and you confirm handover, {best['credit_cost']} credits move from your "
            f"{balance}-credit balance to them."
        )
    else:
        suggestion = (
            f"**Suggested next step — Earn credits first:** the top match costs {best['credit_cost']} credits, "
            f"{best['shortfall']} more than your {balance}-credit balance. List an outgrown item as an Exchange, "
            "or pick a free donation item marked 0 credits."
        )
    if wallet["pending_credits"] > 0:
        suggestion += (
            f" You already have {wallet['pending_credits']} pending contribution credits across "
            f"{wallet['pending_item_count']} active listing(s); they unlock when an exchange is confirmed."
        )
    lines.append("\n" + suggestion)
    lines.append(
        "\n*How it works: Request → contributor accepts → confirm handover in Exchange Hub. "
        "Credits are only deducted at confirmation. Match % is the transparent hybrid fit score, not a probability.*"
    )
    shortlist = [
        {
            "id": int(p["id"]), "match_percentage": int(p["match_percentage"]), "match_label": p["match_label"],
            "explanation": p["explanation"], "fit_summary": p["fit_summary"], "fit_details": p["fit_details"],
            "can_afford": bool(p["can_afford"]), "shortfall": int(p["shortfall"]),
        }
        for p in top
    ]
    return {"reply": "\n".join(lines), "metadata": {
        "intent": "recommend", "slots": slots, "product_ids": [p["id"] for p in top], "shortlist": shortlist, "steps": steps,
        "child_used": {"name": child.get("name"), "age_years": child.get("age_years"), "height_cm": child.get("height_cm"), "ad_hoc": ad_hoc},
        "effective_budget": effective_budget, "match_count": len(all_matches), "best_score": top_score,
        "quick_actions": [_action("Open Marketplace", "marketplace"), _action("View growth forecast", "growth")],
    }}


def _handle_growth(user_id: int, parsed: dict, steps: list[dict], db_path=None) -> dict:
    slots = parsed["slots"]
    steps.append(_step("Understanding request", "Intent: growth forecast for the next 3 and 6 months (experimental estimate)."))
    profile = authentication.get_child_profile(user_id, db_path)
    if profile is None:
        steps.append(_step("Checking child profile", "No child profile found."))
        reply = (
            "I need a child profile before I can estimate future height or clothing size. "
            "Add your child's age, height and a few past measurements in **Child Profile → Growth Tracker**, then ask me again."
        )
        return {"reply": reply, "metadata": {
            "intent": "growth", "steps": steps, "quick_actions": [_action("Open Child Profile", "profile", "primary")],
        }}

    steps.append(_step("Checking child profile", _profile_step(profile, False, slots)))
    records = growth_prediction.get_growth_records(int(profile["id"]), db_path)
    steps.append(_step(
        "Loading growth history",
        f"{len(records)} measurement(s) found for {profile['name']}." + ("" if len(records) >= 2 else " At least two distinct ages are needed for regression."),
    ))
    pred = growth_prediction.predict_growth(int(profile["id"]), db_path)
    if pred["method"] == "linear_regression":
        clamped = " (guardrail applied)" if pred["slope_was_clamped"] else ""
        fit_detail = (
            f"LinearRegression slope {pred['slope_raw_cm_per_year']} cm/yr → using {pred['slope_used_cm_per_year']} cm/yr{clamped} from {pred['records_used']} ages."
        )
    else:
        fit_detail = f"Fewer than two ages logged → reference velocity {pred['slope_used_cm_per_year']} cm/yr used instead."
    steps.append(_step("Fitting LinearRegression", fit_detail))
    three, six = pred["three_month"], pred["six_month"]
    steps.append(_step(
        "Preparing estimate",
        f"Anchored on {pred['anchor_height_cm']:g} cm at age {pred['anchor_age_years']:g}; estimated +{three['delta_cm']:g} cm in 3 months and +{six['delta_cm']:g} cm in 6 months.",
    ))
    reply = (
        f"**Growth estimate for {pred['child_name']}** *(experimental — not medical advice)*\n\n"
        f"- **Now:** {pred['current_height_cm']:g} cm · clothing size band **{pred['current_size']['code']}**\n"
        f"- **In 3 months** (≈ age {three['age_years']:g}): **{three['height_cm']:g} cm** (+{three['delta_cm']:g} cm) · size band **{three['size_code']}**\n"
        f"- **In 6 months** (≈ age {six['age_years']:g}): **{six['height_cm']:g} cm** (+{six['delta_cm']:g} cm) · size band **{six['size_code']}**\n"
        f"- **Estimated size path:** {pred['size_range_text']}\n\n"
        f"**How this was calculated:** {pred['method_note']} "
        "The forecast anchors on the latest logged height, applies 3–8 cm/year guardrails and maps height to this demo's illustrative size chart. "
        "It is a simple trend estimate, not a diagnosis or a clinical prediction. Real growth varies with nutrition, sleep, genetics and health — "
        "consult a paediatrician for concerns."
    )
    return {"reply": reply, "metadata": {
        "intent": "growth", "steps": steps, "prediction": pred,
        "quick_actions": [_action("Open Growth Tracker", "growth", "primary"), _action("Find clothes in this size", "marketplace")],
    }}


def _handle_earn_credits(user_id: int, parsed: dict, steps: list[dict], db_path=None) -> dict:
    steps.append(_step("Understanding request", "Intent: explain how Growth Credits are earned and estimate potential credits."))
    user = authentication.get_user(user_id, db_path)
    wallet = credits.get_wallet_summary(user_id, db_path)
    own_products = exchange.list_my_products(user_id, db_path)
    active = [p for p in own_products if p["status"] in ("Pending Approval", "Available", "Requested", "Accepted") and int(p["credit_cost"]) > 0]
    steps.append(_step(
        "Checking contribution reward rules",
        "Loaded server-side reward table: " + ", ".join(f"{k} {v}" for k, v in config.CREDIT_VALUES.items()) + ". Donations = 0 credits.",
    ))
    steps.append(_step(
        "Reviewing your listings",
        f"{len(active)} active credit-eligible listing(s) worth {wallet['pending_credits']} pending credits; "
        f"{wallet['earned_credits']} credits earned from {wallet['completed_exchanges']} completed exchange(s).",
    ))
    steps.append(_step("Personalising estimate", "Pending credits are separated from spendable balance; credits release only on confirmed exchanges."))
    steps.append(_step("Preparing guidance", "Compiled the reward chart and next best action for this account."))

    rate_lines = "\n".join(f"- {cat}: **{val} credits**" for cat, val in config.CREDIT_VALUES.items())
    if active:
        active_text = "; ".join(f"{p['title']} ({p['status']}, {p['credit_cost']} cr)" for p in active[:4])
        if len(active) > 4:
            active_text += f"; +{len(active) - 4} more"
    else:
        active_text = "none yet"
    reply = (
        "**Growth Credit rewards** (set by the platform, not by the uploader):\n"
        f"{rate_lines}\n\n"
        "- Donations earn **0 credits** for the giver, but still count toward exchanged items and impact.\n"
        "- Pending contribution credits are **potential** earnings. They are added to your wallet only when an exchange is confirmed, "
        "and the receiver's credits are deducted in the same atomic transaction.\n\n"
        f"**For {user['name']}:**\n"
        f"- Spendable balance: **{wallet['balance']} credits**\n"
        f"- Pending contribution credits: **{wallet['pending_credits']}** across {wallet['pending_item_count']} listing(s): {active_text}\n"
        f"- Earned so far from confirmed exchanges: **{wallet['earned_credits']} credits**\n"
        f"- Redeemed so far: **{wallet['redeemed_credits']} credits**\n\n"
        "**Best next step:** upload an outgrown item in good condition, choose **Exchange** so the category reward applies, "
        "and keep its measurements accurate. An item earns credits only after a request is accepted and the handover is confirmed."
    )
    return {"reply": reply, "metadata": {
        "intent": "earn_credits", "steps": steps, "wallet": wallet, "pending_products": [p["id"] for p in active[:4]],
        "quick_actions": [_action("Open Credit Wallet", "wallet"), _action("Upload an item", "upload", "primary")],
    }}


def _handle_wallet(user_id: int, parsed: dict, steps: list[dict], db_path=None) -> dict:
    steps.append(_step("Understanding request", "Intent: read the Growth Credit wallet."))
    user = authentication.get_user(user_id, db_path)
    wallet = credits.get_wallet_summary(user_id, db_path)
    steps.append(_step(
        "Reading wallet ledger",
        f"Spendable balance {wallet['balance']} credits · earned {wallet['earned_credits']} · redeemed {wallet['redeemed_credits']} · pending {wallet['pending_credits']} · welcome bonus {wallet['welcome_credits']}.",
    ))
    steps.append(_step(
        "Checking pending contribution credits",
        f"{wallet['pending_credits']} credits are still locked in {wallet['pending_item_count']} active listing(s).",
    ))
    steps.append(_step("Preparing answer", "Summarised balance, pending value and how credits can be used."))
    reply = (
        f"**{user['name']}'s Growth Credit wallet**\n\n"
        f"- **Spendable balance: {wallet['balance']} credits**\n"
        f"- Pending contribution credits: {wallet['pending_credits']} credits ({wallet['pending_item_count']} active listing(s))\n"
        f"- Earned from confirmed exchanges: {wallet['earned_credits']} credits\n"
        f"- Redeemed on exchanges: {wallet['redeemed_credits']} credits\n"
        f"- Welcome bonus included in your balance: {wallet['welcome_credits']} credits\n\n"
        "You can request any available item priced at or below your spendable balance. "
        "Credits are deducted only when you confirm an exchange in **Exchange Hub**."
    )
    return {"reply": reply, "metadata": {
        "intent": "wallet", "steps": steps, "wallet": wallet,
        "quick_actions": [_action("Open Credit Wallet", "wallet", "primary"), _action("Find items within my credits", "marketplace")],
    }}


def _handle_donate_advice(user_id: int, parsed: dict, steps: list[dict], db_path=None) -> dict:
    slots = parsed["slots"]
    category_q = slots["category"] if slots["category"] in config.CATEGORIES else None
    steps.append(_step(
        "Understanding request",
        "Intent: advise what to donate based on the child's growth and live inventory" + (f"; category focus: {category_q}" if category_q else "") + ".",
    ))
    profile = authentication.get_child_profile(user_id, db_path)
    own_products = exchange.list_my_products(user_id, db_path)
    wallet = credits.get_wallet_summary(user_id, db_path)
    active_own = [p for p in own_products if p["status"] in ("Pending Approval", "Available", "Requested", "Accepted")]
    active_count = len(active_own)
    active_titles = ", ".join(p["title"] for p in active_own[:3]) + ("…" if active_count > 3 else "")

    growth_text = ""
    current_size = None
    if profile is not None:
        current_size = growth_prediction.size_for_height(float(profile["height_cm"]))["code"]
        steps.append(_step("Checking child profile", _profile_step(profile, False, slots)))
        records = growth_prediction.get_growth_records(int(profile["id"]), db_path)
        if len(records) >= 2:
            pred = growth_prediction.predict_growth(int(profile["id"]), db_path)
            growth_text = (
                f"{profile['name']} is currently in size **{current_size}**; the experimental growth estimate points to "
                f"**{pred['six_month']['size_code']}** in about six months, so well-fitting {current_size} and one-band-smaller items are the natural hand-me-downs."
            )
            steps.append(_step("Reviewing growth forecast", f"Current {current_size} → estimated {pred['six_month']['size_code']} in 6 months (experimental)."))
        else:
            growth_text = f"{profile['name']} is currently in size **{current_size}**."
    else:
        steps.append(_step("Checking child profile", "No saved child profile; using general inventory demand instead of child-specific sizing."))
        growth_text = "Add a child profile to get size-specific donation suggestions."

    with database.connection(db_path) as conn:
        counts = _available_inventory_by_category(conn, current_size)

    scope = current_size or "all sizes"
    if category_q:
        focused = [(category_q, counts.get(category_q, 0))]
    else:
        focused = sorted(counts.items(), key=lambda kv: (kv[1], kv[0]))
    lowest = focused[:3]
    gap_text = ", ".join(f"{cat} ({n} available in {scope})" for cat, n in lowest)
    steps.append(_step(
        "Analysing inventory gaps",
        f"Counted Available listings by category for {scope}: " + ", ".join(f"{c} {n}" for c, n in counts.items()) + ".",
    ))

    if active_count:
        own_detail = f"{active_count} active listing(s) already live: {active_titles}. Pending contribution credits: {wallet['pending_credits']}."
    else:
        own_detail = "No active listings yet — the upload shelf is empty."
    steps.append(_step("Reviewing your listings", own_detail))

    earn = config.CREDIT_VALUES.get(category_q) if category_q else None
    reward_line = f" For a {category_q}, Exchange earns **{earn} credits** once the exchange is confirmed." if earn else ""
    suggested_category = category_q or lowest[0][0]
    steps.append(_step("Preparing donation advice", f"Selected {suggested_category} as the lead suggestion and separated Donate vs Exchange trade-offs."))

    reply = (
        "**What to pass on next**\n\n"
        f"{growth_text}\n\n"
        f"**Live inventory gaps ({scope}):** the thinnest categories right now are {gap_text}. "
        f"Items in **{suggested_category}** that your child has outgrown would be most useful to other families.\n\n"
        "**Practical checklist**\n"
        "- Start with items one size band below your child's current fit, plus quality pieces they skip.\n"
        "- Check the measurement labels: a garment only matches when height, chest/waist (or foot length for footwear) fit the next child.\n"
        "- Choose **Donate** for free access (0 credits) or **Exchange** to earn credits when someone requests and the handover is confirmed." + reward_line + "\n\n"
        f"**Your shelf:** {own_detail} "
        + ("Upload a photo and measurements so GrowBuddy can match it to the right family."
           if active_count == 0 else "Keep existing listings accurate and respond to pending requests quickly.")
    )
    return {"reply": reply, "metadata": {
        "intent": "donate_advice", "steps": steps, "scope": scope, "inventory_gaps": lowest,
        "quick_actions": [_action("Upload an item", "upload", "primary"), _action("Open Exchange Hub", "exchanges")],
    }}


def _handle_exchange_status(user_id: int, parsed: dict, steps: list[dict], db_path=None) -> dict:
    steps.append(_step("Understanding request", "Intent: check exchange requests and listings."))
    incoming = exchange.get_requests_for_owner(user_id, db_path=db_path)
    outgoing = exchange.get_requests_for_requester(user_id, db_path=db_path)
    own = exchange.list_my_products(user_id, db_path)
    inc_pending = [r for r in incoming if r["status"] == "Pending"]
    inc_accepted = [r for r in incoming if r["status"] == "Accepted"]
    out_pending = [r for r in outgoing if r["status"] == "Pending"]
    out_accepted = [r for r in outgoing if r["status"] == "Accepted"]
    out_completed = [r for r in outgoing if r["status"] == "Completed"]
    inc_completed = [r for r in incoming if r["status"] == "Completed"]
    pending_listings = [p for p in own if p["status"] == "Pending Approval"]
    steps.append(_step(
        "Loading your requests",
        f"Incoming: {len(inc_pending)} pending, {len(inc_accepted)} awaiting confirmation. "
        f"Outgoing: {len(out_pending)} pending, {len(out_accepted)} awaiting confirmation.",
    ))
    steps.append(_step(
        "Checking your listings",
        f"{sum(1 for p in own if p['status'] == 'Available')} available, {len(pending_listings)} awaiting admin approval, "
        f"{sum(1 for p in own if p['status'] == 'Exchanged')} exchanged.",
    ))
    steps.append(_step("Suggesting next step", "Prioritised requests that need your response or confirmation."))

    lines = ["**Your exchange snapshot**\n"]
    lines.append(f"- **Incoming requests:** {len(inc_pending)} pending · {len(inc_accepted)} accepted, awaiting handover confirmation · {len(inc_completed)} completed")
    if inc_pending:
        best = inc_pending[0]
        lines.append(f"  - Next: respond to **{best['requester_name']}** for *{best['title']}* ({best['credits_amount']} credits).")
    if inc_accepted:
        best = inc_accepted[0]
        lines.append(f"  - Next: confirm handover for *{best['title']}* to release {best['credits_amount']} credits.")
    lines.append(f"- **My requests:** {len(out_pending)} pending · {len(out_accepted)} accepted, awaiting confirmation · {len(out_completed)} completed")
    if out_pending:
        best = out_pending[0]
        lines.append(f"  - Next: waiting on {best['owner_name']} to respond to *{best['title']}* ({best['credits_amount']} credits).")
    if out_accepted:
        best = out_accepted[0]
        lines.append(f"  - Next: confirm once received — *{best['title']}* from {best['owner_name']} ({best['credits_amount']} credits).")
    if pending_listings:
        lines.append(f"- **Awaiting admin approval:** {len(pending_listings)} listing(s) — an admin needs to approve them before parents can request them.")
    if not any([inc_pending, inc_accepted, out_pending, out_accepted, pending_listings]):
        lines.append("- Nothing needs your attention right now. Browse the marketplace to request an item, or upload an outgrown one.")
    return {"reply": "\n".join(lines), "metadata": {
        "intent": "exchange_status", "steps": steps,
        "quick_actions": [_action("Open Exchange Hub", "exchanges", "primary"), _action("Browse Marketplace", "marketplace")],
    }}


def _intro_reply() -> str:
    return (
        "Hi, I'm **GrowBuddy** — GrowAgain AI's local retail agent. I run on transparent, rule-based language parsing "
        "and real database tools (no API keys, no external LLM required).\n\n"
        "Tell me what your child needs and I will check their profile, search live listings, rank matches and explain the fit. For example:\n"
        "- *“My child is 6 years old and needs a T-shirt.”*\n"
        "- *“Show footwear suitable for my child.”*\n"
        "- *“What clothes should I donate?”*\n"
        "- *“Find clothes within my credits.”*\n"
        "- *“Predict my child's future size.”*\n"
        "- *“How many credits can I earn?”*"
    )


# ---------------------------------------------------------------------------
# Public entry point
# ---------------------------------------------------------------------------
def respond(message: str, user_id: int, db_path: Optional[str | Path] = None) -> dict:
    """Process one user message and return {reply, metadata}."""
    text = (message or "").strip()
    if not text:
        return {"reply": "Please type a request so I can help.", "metadata": {"intent": "fallback", "steps": []}}
    if len(text) > MAX_MESSAGE_LEN:
        return {
            "reply": f"Your message is a little long for the local parser ({len(text)} characters). Please keep it under {MAX_MESSAGE_LEN} characters.",
            "metadata": {"intent": "fallback", "steps": []},
        }
    user = authentication.get_user(user_id, db_path)
    if user is None:
        return {"reply": "Please sign in again — I couldn't find your account.", "metadata": {"intent": "fallback", "steps": []}}
    parsed = parse_message(text)
    intent = parsed["intent"]
    if user["role"] != "parent" and (
        intent in ("growth", "donate_advice", "earn_credits", "wallet", "exchange_status")
        or (
            intent == "recommend"
            and parsed["slots"]["age_years"] is None
            and parsed["slots"]["height_cm"] is None
        )
    ):
        # Admin accounts have no child profile, wallet activity or request inbox.
        steps = [
            _step("Understanding request", f"Detected intent: {intent}."),
            _step("Checking child profile", "This is an admin account with no child profile or wallet activity."),
            _step("Preparing answer", "Suggested signing in with a parent account for personalised tools."),
        ]
        return {"reply": (
            "You're signed in as an admin, so there's no child profile or Growth Credit wallet attached to this account. "
            "Sign in with the parent demo (priya@growagain.demo) for personalised recommendations, growth forecasts and credits — "
            "or open the Admin Panel to review contributions and platform metrics."
        ), "metadata": {"intent": intent, "steps": steps, "slots": parsed["slots"],
                       "quick_actions": [_action("Open Admin Panel", "admin", "primary")]}}

    steps: list[dict] = []
    try:
        if intent == "recommend":
            result = _handle_recommend(user_id, parsed, steps, db_path)
        elif intent == "growth":
            result = _handle_growth(user_id, parsed, steps, db_path)
        elif intent == "earn_credits":
            result = _handle_earn_credits(user_id, parsed, steps, db_path)
        elif intent == "wallet":
            result = _handle_wallet(user_id, parsed, steps, db_path)
        elif intent == "donate_advice":
            result = _handle_donate_advice(user_id, parsed, steps, db_path)
        elif intent == "exchange_status":
            result = _handle_exchange_status(user_id, parsed, steps, db_path)
        elif intent in ("greeting", "help"):
            steps.append(_step("Understanding request", "Intent: greeting / capability overview."))
            steps.append(_step("Preparing answer", "Listed real GrowBuddy capabilities and example prompts."))
            reply = _intro_reply()
            optional = _optional_local_polish(text, reply)
            result = {"reply": optional or reply, "metadata": {
                "intent": intent, "steps": steps,
                "quick_actions": [_action("Try a T-shirt search", "growbuddy"), _action("Browse Marketplace", "marketplace")],
            }}
        elif intent == "thanks":
            steps.append(_step("Understanding request", "Intent: thanks."))
            steps.append(_step("Preparing answer", "Acknowledged and offered next steps."))
            result = {"reply": "Happy to help! Ask me for another match, a growth estimate, or what to pass on next.", "metadata": {
                "intent": intent, "steps": steps,
                "quick_actions": [_action("Open Marketplace", "marketplace"), _action("Open Growth Tracker", "growth")],
            }}
        else:
            steps.append(_step("Understanding request", "The local parser could not map this message to a supported intent."))
            steps.append(_step("Preparing answer", "Offered example prompts and capabilities."))
            reply = (
                "I didn't quite catch a clothing, credit or growth request. I'm a rule-based agent, so clear phrases work best. Try:\n\n"
                "- *“My child is 6 years old and needs a T-shirt.”*\n"
                "- *“Show footwear suitable for my child.”*\n"
                "- *“Find clothes within my credits.”*\n"
                "- *“What clothes should I donate?”*\n"
                "- *“How many credits can I earn?”*\n"
                "- *“Predict my child's future size.”*"
            )
            optional = _optional_local_polish(text, reply)
            result = {"reply": optional or reply, "metadata": {
                "intent": "fallback", "steps": steps, "slots": parsed["slots"],
                "quick_actions": [_action("Open Marketplace", "marketplace"), _action("Open Exchange Hub", "exchanges")],
            }}
    except GrowAgainError as exc:
        steps.append(_step("Handling issue", f"Action could not be completed: {exc}"))
        result = {"reply": f"I couldn't complete that action: {exc}", "metadata": {
            "intent": intent, "steps": steps, "slots": parsed["slots"],
        }}

    metadata = dict(result.get("metadata") or {})
    metadata.setdefault("intent", intent)
    metadata.setdefault("steps", steps)
    metadata["slots"] = parsed["slots"]
    metadata["parser"] = "rule_based_local"
    return {"reply": result["reply"], "metadata": metadata}
