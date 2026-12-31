# GrowAgain AI — An Agentic AI Platform for Sustainable Children's Retail

> **Small Clothes. Big Impact.**
> A local-first, installable (PWA) circular-retail copilot for growing families: AI fit recommendations, growth forecasts, a Growth Credits economy and a transparent exchange flow for pre-loved children's clothing and footwear.

Built as a hackathon prototype with **Python, Streamlit, SQLite, scikit-learn, Plotly and Pillow**. Everything runs on your machine with no paid APIs, no API keys and no external image URLs.

---

## 1. What it does

| Area | What is implemented |
| --- | --- |
| **Premium web + mobile app** | Custom CSS design system, landing page, installable PWA with home-screen icon, mobile bottom tab bar and responsive layouts verified at 390 px. |
| **Accounts & child profile** | Parent registration / sign-in (bcrypt hashes), child measurements (age, height, chest, waist, foot length, Hyderabad area), demo accounts. |
| **GrowBuddy AI** | Deterministic assistant that parses a parent's request, runs visible agent steps (parse → profile → search → rank → explain), answers fit, credit and growth questions and links to matches. |
| **Smart Upload** | Photo upload with persistent local storage (or a generated local SVG illustration), guided measurements, server-side credit valuation, moderation queue. |
| **Hybrid recommender** | Explainable match percentage for every compatible listing, with component score bars and weighted contributions. |
| **Exchange workflow** | Request → contributor accepts/rejects → confirm handover, with atomic credit transfer, notifications, activity trail and a strict "one active request per item" rule. |
| **Growth Credits wallet** | Spendable balance, pending contribution credits, earned/redeemed totals, full ledger, illustrative flow chart. Credits have no cash value. |
| **Growth Tracker** | Height history, LinearRegression 3- and 6-month height/size forecasts with guardrails, clearly labelled as experimental estimates. |
| **Impact Dashboard** | Actual counted metrics (exchanges, credits moved, items diverted) separated from illustrative estimates (kg of textile waste avoided, original-price value kept in use). |
| **Admin Panel** | Contribution moderation queue, request overview, user summary, credit ledger audit and one-click demo reset. |
| **Demo data** | 168 synthetic listings across 7 categories, 4 demo parents + 1 admin, 22 seeded completed exchanges, 168 locally generated SVG product illustrations. |

All listings, users and measurements are **synthetic demo data**.

---

## 2. Quick start

Requirements: **Python 3.11+** (tested on Python 3.14) on Windows, macOS or Linux.

```powershell
# from the project folder
python -m pip install -r requirements.txt
python -m streamlit run app.py
```

Open **http://localhost:8501**. On first run the database is created and seeded automatically (`data/growagain.db`).

Reset to a clean demo state at any time:

```powershell
python -m modules.seed --reset
```

(The same action is available in the app: signed-in home → **Reset demo data**, or Admin Panel → **Demo controls**.)

### Demo accounts

| Role | Email | Password | Notes |
| --- | --- | --- | --- |
| Parent (main demo) | `priya@growagain.demo` | `Demo@123` | Child Aarav, 6 y, 118 cm, Madhapur, 120 starter credits |
| Parent (contributor) | `rohan@growagain.demo` | `Demo@123` | Child Anaya, 7 y, 124 cm, Gachibowli |
| Parent | `sneha@growagain.demo` | `Demo@123` | Child Kabir, 5 y, 110 cm, Banjara Hills |
| Parent | `arjun@growagain.demo` | `Demo@123` | Child Diya, 8 y, 131 cm, Kondapur |
| Admin | `admin@growagain.demo` | `Admin@123` | Moderation, users, ledger, reset |

New self-registered parents receive a one-time **50 credit** welcome bonus.

### Optional local LLM

GrowBuddy is 100% rule-based and offline by default. If you want friendlier wording for greetings/help/fallback messages from a local model, set:

```powershell
$env:GROWAGAIN_LOCAL_LLM_URL = "http://localhost:11434/v1/chat/completions"
$env:GROWAGAIN_LOCAL_LLM_MODEL = "llama3.2"
```

The local model never changes recommendations, prices, credits or growth numbers, and the app works normally when the endpoint is absent or unreachable.

---

## 3. Five-minute judge demo flow

1. **Landing → Try live demo.** Opens Priya's home with balance (127 credits after seed), pending contribution credits, active listings and the guided 5-minute tour.
2. **Ask GrowBuddy:** open **GrowBuddy AI** and send *"My child is 6 years old and needs a T-shirt"* (or tap a prompt chip). Watch the visible agent steps and the ranked shortlist with match percentages.
3. **Open a match:** select a recommended T-shirt → product dialog shows the component breakdown (45% measurements, 25% category, 15% condition, 15% affordability) and any fit caveats.
4. **Request it:** tap **Request this item**. The listing becomes *Requested*, the request is *Pending*, and a notification goes to the contributor.
5. **Play contributor:** log out and sign in as `rohan@growagain.demo / Demo@123` (or whichever parent owns the item) → **Exchange Hub → Incoming requests** → **Accept**, then **Confirm handover**.
   - At confirmation, in one SQLite transaction: the receiver is debited, the contributor is credited, the item becomes *Exchanged*, the request becomes *Completed*, and both wallets are updated. Credits for the contributor were only *pending* until this moment.
6. **Back as Priya:** the balance is reduced by the item's credit cost, the ledger has a matching debit entry, and the home metrics reflect the exchange.
7. **Growth Tracker:** view height history and the 3- and 6-month LinearRegression estimate (with the experimental disclaimer).
8. **Impact Dashboard:** compare counted facts (exchanges completed, credits moved) with labelled illustrative estimates (textile waste avoided, original value kept in use).
9. **Admin peek (optional):** sign in as `admin@growagain.demo / Admin@123` to approve a pending upload, inspect the ledger and users, or reset the demo.

> **Donations** (items marked *Donate*) cost and earn 0 credits; the exchange still moves through request → accept → confirm.

---

## 4. Architecture

```
grownup_ai/
├── app.py                     # Streamlit entry: page config, bootstrap, custom router,
│                              # branded sidebar, mobile bottom tab bar, PWA injection
├── config.py                  # Constants: demo accounts, credit values, size chart,
│                              # categories, weights, Hyderabad areas, impact assumptions
├── database.py                # SQLite schema, connections, BEGIN IMMEDIATE transactions
├── modules/
│   ├── authentication.py      # Register/sign-in, bcrypt, child profile CRUD
│   ├── recommendations.py     # Hybrid recommender (scikit-learn OneHotEncoder + MinMaxScaler)
│   ├── growth_prediction.py   # LinearRegression growth forecast + guardrails + size mapping
│   ├── exchange.py            # Listing lifecycle, requests, handover confirmation
│   ├── credits.py             # Wallet balances derived from ledger, credit policy
│   ├── assistant.py           # GrowBuddy intent parser, tool steps, responses
│   ├── analytics.py           # Actual vs estimated metrics, notifications, activity feed
│   ├── seed.py                # Deterministic dataset + demo state + `--reset`
│   ├── svg_art.py             # Local SVG product illustrations & empty states
│   ├── product_ui.py          # Product cards, product dialog, breakdown HTML
│   ├── dialogs.py             # Reset demo confirmation dialog
│   ├── ui.py                  # CSS injection, PWA bootstrap, flashing, formatting helpers
│   └── errors.py              # Domain error type with user-safe messages
├── pages/                     # Render functions imported by the app.py router
│   ├── home.py                # Public landing + signed-in / admin home
│   ├── auth.py                # Sign in / create account + demo logins
│   ├── growbuddy.py           # Chat UI, prompt chips, agent trace, shortlist
│   ├── marketplace.py         # AI-ranked recommendations + browse/filter/search
│   ├── exchanges.py           # Incoming / my requests / my listings, accept & confirm
│   ├── upload.py              # Smart upload form + moderation note
│   ├── growth_tracker.py      # Growth chart, forecast cards, history, log form
│   ├── wallet.py              # Balance, flow chart, pending table, ledger
│   ├── dashboard.py           # Plotly impact charts, assumptions expander
│   ├── admin.py               # Moderation queue, requests, users, ledger, demo controls
│   └── profile.py             # Child measurements + illustrative size chart
├── static/                    # Served by Streamlit at /app/static/ (PWA assets)
│   ├── manifest.webmanifest   # App name, icons, standalone display, theme colours
│   ├── sw.js                  # Minimal service worker (caches icons + manifest)
│   └── icons/                 # 192/512/maskable/apple-touch/favicon PNGs
├── tools/generate_pwa_icons.py# Reproducible Pillow icon generator
├── assets/
│   ├── style.css              # Complete custom visual system + mobile/PWA rules
│   ├── logo.svg, favicon.png
│   └── product_images/        # 168 generated SVG illustrations + fallback
├── data/                      # SQLite DB (created at runtime) + seed CSVs
├── uploads/products/          # Uploaded product photos (persist across restarts)
├── tests/                     # 174 pytest tests (isolated temp DB copies)
├── .streamlit/config.toml     # Theme, hidden native nav, static serving
└── requirements.txt
```

### Persistence and integrity

- SQLite with one short-lived connection per operation; autocommit plus explicit `BEGIN IMMEDIATE` transactions for multi-step writes (no global connection shared across sessions).
- Parameterised SQL everywhere; balances have a `CHECK (credit_balance >= 0)` constraint.
- A partial unique index (`idx_one_active_request_per_product`) guarantees an item can have only one live (Pending/Accepted) request even under concurrent clicks.
- Credits are derived from the append-only `credit_transactions` ledger and always computed server-side; the browser never submits a price.
- Uploaded photos are stored under `uploads/products/` with randomised names and persistent paths; seed listings use local `assets/product_images/*.svg` files.

---

## 5. How the AI works

### 5.1 Hybrid recommender (`modules/recommendations.py`)

Every eligible listing (available, owned by another parent, compatible category, within the parent's credit headroom) is scored:

| Component | Weight | How it is computed |
| --- | --- | --- |
| Measurement fit | **45%** | Child age/height/chest/waist/foot length against the listing's size band and garment intervals, with per-category fit logic and explicit caveats when data is missing. |
| Category match | **25%** | `OneHotEncoder` embedding + cosine similarity between the requested category and the item category. Same category = 1.0; documented neighbours (T-Shirt ↔ Shirt, Dress ↔ Ethnic Wear) = 0.6 and labelled as adjacent. Unrelated categories are filtered out when a category is requested. |
| Condition | **15%** | Contributor-declared condition mapped to points (New 5 → Fair 2) and `MinMaxScaler`-normalised on a fixed domain. |
| Affordability | **15%** | Headroom percent = how comfortably the item's credit cost sits inside the parent's spendable balance, normalised on a fixed domain. |

- `MinMaxScaler` is fitted to **fixed documented domains** (not to the candidate set), so a score means the same thing across searches.
- Weighted components produce an **explainable match percentage** (0–100), not a probability or an accuracy claim.
- Each product card/dialog shows the component bars and weighted contributions; the marketplace also shows the "Top match explained" breakdown.
- If the parent has no child profile, the UI directs them to add at least age and height first.

### 5.2 Growth forecast (`modules/growth_prediction.py`)

- `LinearRegression` on the child's logged height records (age → height).
- Slope clamped to a conservative **3–8 cm/year** guardrail; forecast anchored to the latest measured height.
- Fewer than two distinct ages → **5.5 cm/year** fallback with a visible note.
- Outputs 3- and 6-month estimates plus the mapped size band from the illustrative `SIZE_CHART` in `config.py`.
- Always labelled **experimental estimate, not medical advice**; the size chart is illustrative, not an official standard.

### 5.3 GrowBuddy (`modules/assistant.py`)

- Deterministic rule-based intent parsing (category, size, budget, "needs", "donate", "future size", credit questions, greetings/help).
- Responses are assembled from real database results and show **visible agent steps** (e.g., parse request → read child profile → search inventory → rank with hybrid recommender → explain) plus agent pills summarising tool use.
- The optional local LLM (see §2) only rephrases greeting/help/fallback wording; numbers and recommendations are never model-generated.

### 5.4 Credit policy (`modules/credits.py`, `modules/exchange.py`)

| Category | Credits |
| --- | --- |
| T-Shirt | 10 |
| Shirt / Bottoms | 12 |
| Dress / Ethnic Wear | 15 |
| Jacket / Footwear | 20 |

- Contribution credits are **pending** while a listing is active and are added to the contributor only when an exchange is confirmed.
- The receiver is debited at confirmation. Donations cost and earn 0 credits.
- Listing statuses: `Pending Approval → Available → Requested → Accepted → Exchanged` (or `Rejected`). Request statuses: `Pending → Accepted → Completed` (or `Rejected` / `Cancelled`).

### 5.5 Impact metrics (`modules/analytics.py`)

- **Actual** (counted from database rows): completed exchanges, credit exchanges vs donations, credits moved, active listings, members, ledger entries.
- **Illustrative estimates**: textile waste avoided = Σ per-category kg weights (e.g., T-shirt 0.18 kg, jacket 0.55 kg, footwear 0.60 kg); money saved = Σ original estimated price of exchanged items. These are labelled assumptions, not audited measurements.

---

## 6. Mobile app / PWA

The app is installable on phones and desktops as a standalone web app.

- **Manifest**: `static/manifest.webmanifest` — name, short name, standalone display, portrait orientation, cream/forest theme colours, 192 & 512 regular icons plus 192 & 512 maskable icons.
- **Install metadata & service worker**: `modules/ui.py:inject_pwa()` runs a tiny same-origin iframe (`st.iframe`) that adds the manifest link, `theme-color`, Apple home-screen meta tags and touch icon to the page head, registers `static/sw.js`, and wires the browser's `beforeinstallprompt` event to a floating **Install app** chip (shown only when the browser offers installation). iOS Safari gets a dismissible "Share → Add to Home Screen" hint instead.
- **Static serving**: `.streamlit/config.toml` enables `server.enableStaticServing = true`, which serves `./static` at `/app/static/` (manifest is served as `application/manifest+json`).
- **Mobile layout** (`assets/style.css`, `@media (max-width: 768px)` / `640px`):
  - Fixed, glass-styled **bottom tab bar** with safe-area padding for signed-in users: Home · Buddy · Market · Swaps · Wallet (admins get Home · Admin · Impact). Inactive on desktop.
  - Sidebar starts collapsed on phones (`initial_sidebar_state="auto"`) and opens as a drawer for the remaining pages (Upload, Growth Tracker, Dashboard, Profile, notifications, log out).
  - Stacked home hero and action grid, 2-up product cards, 16 px form fields (prevents iOS focus zoom), horizontally scrollable tabs/tables, `viewport-fit=cover`.
- **Regenerate icons** after brand changes:

```powershell
python tools/generate_pwa_icons.py
```

### Installing on a phone

1. Open the app over **HTTPS** (or `localhost` on the same device — service workers and install prompts require a secure context).
2. **Android Chrome:** tap the **Install app** chip or ⋮ menu → *Install app / Add to Home screen*.
3. **iOS Safari:** Share → *Add to Home Screen* (the app shows a hint in Safari).
4. Launch from the home screen: it opens standalone (no browser chrome) with the GrowAgain icon.

**Limits of the PWA here, stated honestly:** Streamlit serves the app shell at `/`, so the service worker scope is `/app/static/` and only caches our icons and manifest. The app is *not* an offline app — live data, charts and the WebSocket connection need the running Streamlit server. There are no push notifications. Without HTTPS (or localhost) browsers will not offer installation.

### Sharing the running demo

`localhost` only works on your machine. Options for a public link:

- **Cloudflare quick tunnel (what the live demo link uses — no warning page):** visitors go straight to the app; no account, no interstitial, HTTPS and WebSockets work.

  ```powershell
  cloudflared tunnel --url http://localhost:8501 --no-autoupdate
  # prints: https://<random>.z1.trycloudflare.com
  ```

  - Install `cloudflared` once (e.g. `winget install Cloudflare.cloudflared`, or download `cloudflared.exe` from Cloudflare's releases page). On this machine it lives at `%LOCALAPPDATA%\cloudflared\cloudflared.exe`.
  - The URL stays the same for as long as the `cloudflared` process keeps running; restarting the tunnel gives a new random hostname.
  - Quick-tunnel hostnames are created on a best-effort basis: if a freshly printed hostname does not resolve yet, wait a few seconds and retry; if it still does not resolve, stop the process and start a new tunnel. (Newer `cloudflared` versions print hostnames like `<words>.z1.trycloudflare.com`; the shorter hostnames sometimes failed to resolve on this network.)
  - The tunnel only works while the Streamlit server **and** `cloudflared` are running on this machine.

- **Serveo (SSH fallback, no download needed — but shows a warning page):**

  ```powershell
  ssh -o StrictHostKeyChecking=no -R 80:localhost:8501 serveo.net
  # -> https://<random>-<your-ip>.serveousercontent.com
  ```

  - New visitors first see Serveo's **"Browser Warning"** page and must click **Continue to Site**. Per Serveo's docs the warning appears on anonymous *and* free-account tunnels (only their paid tunnels remove it), so Serveo is a fallback rather than the primary link.
  - Anonymous Serveo tunnels expire after 10 minutes and each reconnect returns a new random URL. Adding an SSH key to a free account at <https://console.serveo.net/> removes the timer and lets you request a fixed subdomain (`ssh -R growagain-demo:80:localhost:8501 serveo.net`), but not the warning page.

- **Permanent hosted deployment:** push the project to a GitHub repository and deploy it on **Streamlit Community Cloud** or **Hugging Face Spaces** (Streamlit SDK). The app runs as-is; note that SQLite data and uploads live on the instance, reset on rebuilds, and all visitors share one demo database.

- **Other tunnels tried on this network:** localtunnel showed a browser "Tunnel website ahead" password interstitial; localhost.run's free tier was throttled and rotates its domain; Tunnelmole's WebSocket forwarding failed with Streamlit (handshake returned HTTP 200). None of these give a clean link here.

- **Same Wi-Fi:** `streamlit run app.py --server.address 0.0.0.0` then visit `http://<your-LAN-IP>:8501` (plain HTTP is fine for browsing but not for PWA installation; allow the port through your firewall).

Anyone with the link reaches the same app instance (and its SQLite demo data). Demo accounts and passwords are intentionally public demo credentials — do not put real personal data or real photos into a shared demo.

---

## 7. Testing

```powershell
python -m pytest -q
python -m compileall -q app.py config.py database.py modules pages tools
```

- **174 tests** cover authentication, credit policy, exchange lifecycle and concurrency constraints, recommender weighting/explainability, growth guardrails, GrowBuddy intents/agent trace, analytics and seed integrity.
- Tests run against isolated temporary copies of the database, so the seeded live demo database is not mutated by the suite.
- Manual QA: desktop (990–1000 px) and mobile (390 × 844) layouts checked page-by-page in Chromium; the PWA manifest, icons, service worker registration and public tunnel link were verified over HTTPS.

---

## 8. Known limitations (by design for this prototype)

- **Synthetic data only**: listings, prices, locations and measurements are generated; nothing here reflects real users or real inventory.
- **No accuracy or impact claims**: match percentages are weighted similarity scores, not model accuracy; waste/value figures are illustrative assumptions; growth forecasts are experimental, non-medical estimates.
- **No payments**: Growth Credits are an internal reward unit with no cash value and no redemption for money.
- **Demo-grade security**: passwords are bcrypt-hashed and SQL is parameterised, but sessions are in-memory Streamlit state, there is no email verification/rate limiting/2FA, and demo credentials are published on the landing page. Not production hardened.
- **Single-node storage**: SQLite and local uploads fit a local demo; multi-user production use would need a real database, object storage and backups.
- **PWA is installable but not offline**: the service worker only caches static icons/manifest (see §6).
- **Language**: English only; measurements are metric.
- **Admin photos**: uploaded images are served from local disk through Streamlit's media handling; there is no image CDN or malware scanning.

---

## 9. Judge Q&A cheat sheet

| Question | Short answer |
| --- | --- |
| *Is this really AI or hard-coded rules?* | Two real scikit-learn components: a hybrid recommender using a `OneHotEncoder` + cosine similarity and `MinMaxScaler` components, and a `LinearRegression` growth forecast. GrowBuddy is deliberately deterministic so every answer is reproducible and explainable; an optional local LLM only rephrases chat wording. |
| *Why these weights (45/25/15/15)?* | Fit matters most for children's clothing; category and condition ensure the item is appropriate and wearable; affordability keeps recommendations realistic. Weights live in `config.py` and every score is shown as a component breakdown. |
| *Is the match % a probability?* | No. It is an explainable weighted score normalised to 0–100. We never claim accuracy. |
| *How do you prevent credit fraud/double-spending?* | Credits are server-side, ledger-based and constrained non-negative; confirmation is one atomic SQLite transaction with `BEGIN IMMEDIATE`; a partial unique index allows only one active request per item. |
| *Who pays when?* | Neither side moves until handover confirmation: then the receiver is debited and the contributor credited. Listing credits are pending until then. Donations are 0 credits. |
| *Where is the "agentic" part?* | GrowBuddy takes a natural-language request, plans steps (parse → load profile → search inventory → rank → explain), calls the same recommender and growth modules as the UI, surfaces its tool trace, and links to product actions the parent confirms. |
| *What happens with no child profile or new account?* | Recommendations ask for at least age and height; growth forecast falls back to 5.5 cm/year when fewer than 2 height records exist; new accounts start with 50 welcome credits. |
| *What's real vs estimated on the dashboard?* | Counted facts (exchanges, credits moved, members, listings) are separated from illustrative estimates (kg waste avoided, original value kept in use) and both are explained in the methodology expander. |
| *Why Streamlit, and is it mobile-ready?* | Streamlit gives a fast, local-first full-stack prototype with real-time Python. We added a custom router, full CSS design system, responsive layouts and PWA packaging so it installs and behaves like an app on a phone. |
| *What's next for production?* | Real auth/verification, Postgres, object storage for photos, push notifications, offline shell, real logistics/QR handover, configurable impact life-cycle data, and fairness/bias monitoring. |
