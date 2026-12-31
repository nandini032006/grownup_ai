"""Central configuration for GrowAgain AI.

Everything in the project is local-first: SQLite, local files, local hashing.
No API keys or paid services are required.
"""
from __future__ import annotations

from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
ASSETS_DIR = BASE_DIR / "assets"
PRODUCT_IMAGE_DIR = ASSETS_DIR / "product_images"
UPLOAD_DIR = BASE_DIR / "uploads"
UPLOAD_PRODUCT_DIR = UPLOAD_DIR / "products"
DATA_DIR = BASE_DIR / "data"
DB_PATH = DATA_DIR / "growagain.db"
PRODUCTS_CSV = DATA_DIR / "products.csv"
SAMPLE_GROWTH_CSV = DATA_DIR / "sample_growth.csv"
STYLE_CSS = ASSETS_DIR / "style.css"
LOGO_SVG = ASSETS_DIR / "logo.svg"
FAVICON_PATH = ASSETS_DIR / "favicon.png"
FALLBACK_PRODUCT_SVG = PRODUCT_IMAGE_DIR / "fallback.svg"

APP_NAME = "GrowAgain AI"
TAGLINE = "Small Clothes. Big Impact."
SUBTITLE = "An intelligent circular retail ecosystem powered by AI."

# ---------------------------------------------------------------------------
# Demo accounts (documented in README.md). Passwords are hashed with bcrypt.
# ---------------------------------------------------------------------------
DEMO_PASSWORD = "Demo@123"
DEMO_ADMIN_PASSWORD = "Admin@123"
DEMO_ACCOUNTS = [
    {
        "name": "Priya Sharma",
        "email": "priya@growagain.demo",
        "password": DEMO_PASSWORD,
        "role": "parent",
        "location": "Madhapur",
        "child": {"name": "Aarav", "age_years": 6.0, "height_cm": 118.0,
                  "chest_cm": 59.0, "waist_cm": 56.0, "foot_length_cm": 18.5},
    },
    {
        "name": "Rohan Mehta",
        "email": "rohan@growagain.demo",
        "password": DEMO_PASSWORD,
        "role": "parent",
        "location": "Gachibowli",
        "child": {"name": "Anaya", "age_years": 7.0, "height_cm": 124.0,
                  "chest_cm": 62.0, "waist_cm": 58.0, "foot_length_cm": 19.5},
    },
    {
        "name": "Sneha Reddy",
        "email": "sneha@growagain.demo",
        "password": DEMO_PASSWORD,
        "role": "parent",
        "location": "Banjara Hills",
        "child": {"name": "Kabir", "age_years": 5.0, "height_cm": 110.0,
                  "chest_cm": 55.0, "waist_cm": 53.0, "foot_length_cm": 17.3},
    },
    {
        "name": "Arjun Nair",
        "email": "arjun@growagain.demo",
        "password": DEMO_PASSWORD,
        "role": "parent",
        "location": "Kondapur",
        "child": {"name": "Diya", "age_years": 8.0, "height_cm": 131.0,
                  "chest_cm": 66.0, "waist_cm": 61.0, "foot_length_cm": 20.8},
    },
    {
        "name": "GrowAgain Admin",
        "email": "admin@growagain.demo",
        "password": DEMO_ADMIN_PASSWORD,
        "role": "admin",
        "location": "Hitech City",
        "child": None,
    },
]
DEMO_PARENT_EMAILS = [a["email"] for a in DEMO_ACCOUNTS if a["role"] == "parent"]
DEMO_MAIN_EMAIL = "priya@growagain.demo"
DEMO_CONTRIBUTOR_EMAIL = "rohan@growagain.demo"
DEMO_ADMIN_EMAIL = "admin@growagain.demo"

WELCOME_CREDITS = 50          # one-time onboarding reward for new registrations
DEMO_STARTER_CREDITS = 120    # starter credits for preloaded demo parents
BCRYPT_ROUNDS = 12
MIN_PASSWORD_LENGTH = 8

# ---------------------------------------------------------------------------
# Credit economy. Credits are computed server-side from the category, never
# trusted from the browser form.
# ---------------------------------------------------------------------------
CREDIT_VALUES = {
    "T-Shirt": 10,
    "Shirt": 12,
    "Dress": 15,
    "Jacket": 20,
    "Bottoms": 12,
    "Ethnic Wear": 15,
    "Footwear": 20,
}

CATEGORIES = list(CREDIT_VALUES.keys())

SUBCATEGORIES = {
    "T-Shirt": ["Graphic Tee", "Round Neck Tee", "Polo Tee", "Striped Tee"],
    "Shirt": ["Casual Shirt", "Check Shirt", "Linen Shirt", "Party Shirt"],
    "Dress": ["A-Line Frock", "Party Dress", "Cotton Dress", "Maxi Dress"],
    "Jacket": ["Denim Jacket", "Puffer Jacket", "Fleece Hoodie", "Windcheater"],
    "Bottoms": ["Denim Jeans", "Joggers", "Shorts", "Leggings", "Track Pants"],
    "Ethnic Wear": ["Kurta Set", "Lehenga Set", "Dhoti Kurta", "Festive Frock"],
    "Footwear": ["Sneakers", "School Shoes", "Sandals", "Sports Shoes", "Floaters"],
}

CONDITIONS = ["New", "Like New", "Excellent", "Good", "Fair"]
# Raw condition score used by the recommender (domain 1..5 before scaling).
CONDITION_SCORE = {"New": 5.0, "Like New": 4.5, "Excellent": 4.0, "Good": 3.0, "Fair": 2.0}

PRODUCT_STATUSES = ["Pending Approval", "Available", "Requested", "Accepted", "Exchanged", "Rejected"]
REQUEST_STATUSES = ["Pending", "Accepted", "Completed", "Rejected", "Cancelled"]

# ---------------------------------------------------------------------------
# Illustrative children's size chart used ONLY for this demo's fit logic and
# growth estimate labels. It is not a clinical or official size standard.
# ---------------------------------------------------------------------------
SIZE_CHART = [
    {"code": "3-4Y", "age_min": 3, "age_max": 4, "height_min": 90, "height_max": 100,
     "chest_min": 50, "chest_max": 56, "waist_min": 47, "waist_max": 53,
     "foot_min": 14.5, "foot_max": 16.5},
    {"code": "4-5Y", "age_min": 4, "age_max": 5, "height_min": 100, "height_max": 108,
     "chest_min": 53, "chest_max": 59, "waist_min": 49, "waist_max": 55,
     "foot_min": 15.5, "foot_max": 17.5},
    {"code": "5-6Y", "age_min": 5, "age_max": 6, "height_min": 108, "height_max": 116,
     "chest_min": 55, "chest_max": 61, "waist_min": 51, "waist_max": 57,
     "foot_min": 16.5, "foot_max": 18.5},
    {"code": "6-7Y", "age_min": 6, "age_max": 7, "height_min": 116, "height_max": 124,
     "chest_min": 57, "chest_max": 64, "waist_min": 53, "waist_max": 60,
     "foot_min": 17.5, "foot_max": 19.5},
    {"code": "7-8Y", "age_min": 7, "age_max": 8, "height_min": 124, "height_max": 130,
     "chest_min": 60, "chest_max": 67, "waist_min": 56, "waist_max": 62,
     "foot_min": 18.5, "foot_max": 20.5},
    {"code": "8-9Y", "age_min": 8, "age_max": 9, "height_min": 130, "height_max": 136,
     "chest_min": 63, "chest_max": 70, "waist_min": 58, "waist_max": 64,
     "foot_min": 19.5, "foot_max": 21.5},
    {"code": "9-10Y", "age_min": 9, "age_max": 10, "height_min": 136, "height_max": 142,
     "chest_min": 66, "chest_max": 73, "waist_min": 60, "waist_max": 66,
     "foot_min": 20.5, "foot_max": 22.5},
    {"code": "10-11Y", "age_min": 10, "age_max": 11, "height_min": 142, "height_max": 148,
     "chest_min": 69, "chest_max": 76, "waist_min": 62, "waist_max": 68,
     "foot_min": 21.5, "foot_max": 23.5},
    {"code": "11-12Y", "age_min": 11, "age_max": 12, "height_min": 148, "height_max": 155,
     "chest_min": 72, "chest_max": 80, "waist_min": 64, "waist_max": 71,
     "foot_min": 22.5, "foot_max": 24.5},
]
SIZE_CODES = [s["code"] for s in SIZE_CHART]

# Illustrative age -> median height reference (cm) for ad-hoc assistant queries.
AGE_HEIGHT_REFERENCE = {
    3: 96, 4: 103, 5: 110, 6: 117, 7: 123, 8: 129,
    9: 134, 10: 139, 11: 145, 12: 151, 13: 157, 14: 163,
}

HYDERABAD_LOCATIONS = [
    "Madhapur", "Gachibowli", "Banjara Hills", "Jubilee Hills", "Kondapur",
    "Kukatpally", "Miyapur", "Begumpet", "Secunderabad", "Ameerpet",
    "Manikonda", "Bachupally", "Hitech City", "Nallagandla", "Other",
]

# ---------------------------------------------------------------------------
# Recommender weights and documented domains. Components sum to 1.00.
# ---------------------------------------------------------------------------
RECOMMENDATION_WEIGHTS = {
    "measurement": 0.45,
    "category": 0.25,
    "condition": 0.15,
    "affordability": 0.15,
}

# Raw numeric domains for MinMaxScaler (fit on domain bounds, not on the
# candidate set, so scores are comparable across searches).
FEATURE_DOMAINS = {
    "measurement": (0.0, 100.0),   # measurement fit percent
    "category": (0.0, 100.0),      # category similarity percent
    "condition": (1.0, 5.0),       # raw condition points
    "affordability": (0.0, 100.0), # headroom percent
}

# Category compatibility. Same type = 1.0. Close alternatives = 0.6.
# Edges not listed here are filtered out before ranking when a category is asked.
CATEGORY_NEIGHBOURS = {
    ("T-Shirt", "Shirt"), ("Shirt", "T-Shirt"),
    ("Dress", "Ethnic Wear"), ("Ethnic Wear", "Dress"),
}
ADJACENT_CATEGORY_SCORE = 0.6
CLOTHING_CATEGORIES = [c for c in CATEGORIES if c != "Footwear"]

# Growth forecasting guardrails (clearly labelled as experimental estimates).
GROWTH_MIN_SLOPE_CM_PER_YEAR = 3.0
GROWTH_MAX_SLOPE_CM_PER_YEAR = 8.0
GROWTH_FALLBACK_SLOPE_CM_PER_YEAR = 5.5

# Documented, illustrative impact assumptions. These are sample assumptions,
# not audited environmental measurements.
Waste_KG_BY_CATEGORY = {
    "T-Shirt": 0.18, "Shirt": 0.22, "Dress": 0.30, "Jacket": 0.55,
    "Bottoms": 0.40, "Ethnic Wear": 0.45, "Footwear": 0.60,
}
IMPACT_ASSUMPTIONS = (
    "Money saved is the sum of each exchanged item's original estimated price (INR) "
    "from the synthetic listing data. It is a proxy for value kept in use, not a verified saving. "
    "Textile waste avoided uses illustrative per-category weights (e.g., T-shirt 0.18 kg, "
    "jacket 0.55 kg, footwear 0.60 kg); it is an estimate, not a life-cycle audit."
)

# ---------------------------------------------------------------------------
# Dataset generation
# ---------------------------------------------------------------------------
DATASET_SIZE = 168
DATASET_HISTORY_COUNT = 22
DATASET_PENDING_COUNT = 9
DATASET_REJECTED_COUNT = 3

# Optional local LLM enhancement. Leave unset to run 100% rule-based/offline.
# Example (Ollama OpenAI-compatible endpoint):
#   GROWAGAIN_LOCAL_LLM_URL=http://localhost:11434/v1/chat/completions
#   GROWAGAIN_LOCAL_LLM_MODEL=llama3.2
LOCAL_LLM_URL_ENV = "GROWAGAIN_LOCAL_LLM_URL"
LOCAL_LLM_MODEL_ENV = "GROWAGAIN_LOCAL_LLM_MODEL"
