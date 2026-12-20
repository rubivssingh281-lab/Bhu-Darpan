# Bhū-Darpan (भू-दर्पण) — AI Climate Digital Twin for Jammu & Kashmir

[![CI](https://github.com/rubivssingh281-lab/Bhu-Darpan/actions/workflows/ci.yml/badge.svg)](https://github.com/rubivssingh281-lab/Bhu-Darpan/actions)
[![Python 3.12](https://img.shields.io/badge/python-3.12-blue.svg)](https://www.python.org/downloads/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.115-009688.svg?logo=fastapi)](https://fastapi.tiangolo.com)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![Ruff](https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/astral-sh/ruff/main/assets/badge/v2.json)](https://github.com/astral-sh/ruff)

> **Bhū-Darpan** ("Earth-Mirror") is an AI-powered **climate digital twin** for the
> Jammu & Kashmir region, bundled with a **satellite image-analysis** module
> (land-cover segmentation, change detection, and drought/flood/fire disaster
> detection). It fuses real gridded climate data (NASA POWER, IMD-style, Open-Meteo)
> with deep-learning forecasters and a EuroSAT-trained land-cover CNN.

The **entire application (backend API + both web UIs) runs from a single Python
process.** There is no separate frontend build step required — FastAPI serves the
web app directly.

Detailed technical documentation and architecture blueprints:
- 🧠 **[AI/ML Architecture & Pipelining](docs/AI_ML_PIPELINE.md)**: Deep Learning ResNet-Lite CNN, EuroSAT benchmarks, TTA, morphological detection, and recursive time-series climate forecasting.
- 📐 **[System Architecture](docs/ARCHITECTURE.md)**: High-level topology, component layouts, and end-to-end data pipelines.
- 🛰️ **[Climate Data Ingestion Pipeline](docs/DATA_PIPELINE.md)**: IMD, NASA POWER, and ERA5 spatial regridding.
- 🔌 **[REST API Reference](docs/API_REFERENCE.md)**: OpenAPI endpoints, request schemas, and payloads.

---

## Quick Start for First-Time Runners

Everything installs into a **local virtual environment** inside the project. Nothing
is installed globally and **no system or Program Files directories are touched.**

### Windows (PowerShell)

```powershell
# from the repository root
.\start-backend.ps1
```

That script creates `Backend/.venv`, installs dependencies into it, and starts the
server. Then open **http://localhost:8000**.

### macOS / Linux (or manual Windows)

```bash
cd Backend
python3.12 -m venv .venv                 # isolated env inside the project
# activate it:
#   macOS/Linux:  source .venv/bin/activate
#   Windows:      .\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
python run.py                            # serves on http://localhost:8000
```

Open **http://localhost:8000** (climate twin) and **http://localhost:8000/satellite**
(satellite module). API docs: **http://localhost:8000/docs**.

**That's it — no config, no database server, no API keys required.** The app ships
with pretrained models and seed climate data, runs on CPU, and falls back to sensible
offline defaults for every optional integration.

---

## 1. What you get out of the box

| Capability | Endpoint / UI | Notes |
|---|---|---|
| Climate digital twin (Overview, Forecast, Hazards, What-If, Insights) | `/` | Live current-state from ingested NASA POWER grids |
| Satellite image analysis (segmentation, detection, change, disaster) | `/satellite` | EuroSAT-trained CNN + spectral indices |
| Interactive API docs (Swagger) | `/docs` | Auto-generated |
| Health check | `/api/health` | Version + DB status |
| Auth (JWT + email OTP) | `/api/auth/*` | Works offline in "dev OTP" mode |

The What-If Simulator can keep up to ten named scenarios in this browser so you can
return to rainfall and temperature settings later. Select two to four saved scenarios
and compare their projected soil moisture, drought risk, crop-water stress, and reservoir
inflow side by side against the current seasonal baseline. Saved scenarios stay on this
device and browser; they are not uploaded or synced to an account. Remove saved
scenarios from the simulator, or clear this site's browser data to erase them all.

The satellite module (`/satellite`) is behind a sign-in gate. With no SMTP configured,
the app runs in **dev-OTP mode**: sign-up/sign-in codes are printed to the server
console and returned in the API response, so you can log in fully offline.

---

## 2. Requirements

- **Python 3.12** (tested on 3.12.0). Other 3.11+ versions likely work but are untested.
- ~2 GB free disk for the CPU PyTorch wheels and dependencies.
- No GPU required — everything runs on CPU.
- No external database — data is stored in a local file under `Backend/storage/`.
- Git + (optionally) the GitHub CLI `gh` if you want to push.

Check your Python:

```bash
python3.12 --version    # macOS/Linux
py -3.12 --version      # Windows
```

---

## 3. Installation (isolated, non-invasive)

All dependencies go into `Backend/.venv` — a project-local virtual environment. This is
the standard, safe way to install Python packages **without modifying any system-wide
or Program Files locations.** Delete the `.venv` folder to fully uninstall.

```bash
cd Backend
python3.12 -m venv .venv
source .venv/bin/activate          # Windows: .\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

### If PyTorch fails to install

`requirements.txt` pins CPU builds of `torch` / `torchvision`. If pip cannot find them
for your platform, install them explicitly from the PyTorch CPU index, then re-run the
requirements install:

```bash
pip install torch torchvision --index-url https://download.pytorch.org/whl/cpu
pip install -r requirements.txt
```

---

## 4. Running

```bash
# from Backend/, with the venv active
python run.py
```

- Serves on `http://localhost:8000` with auto-reload.
- Or run without reload: `python -m uvicorn app.main:app --host 0.0.0.0 --port 8000`
- Change the port via the `PORT` env var (see Configuration).

**Verify it's up:**

```bash
curl http://localhost:8000/api/health
```

Expected: `{"status":"ok", ...}`.

---

## 5. Configuration (all optional)

The app runs with **zero configuration**. To customise, copy the example env file and
edit values — every setting has a safe default:

```bash
cd Backend
cp .env.example .env        # Windows: Copy-Item .env.example .env
```

Key optional settings (`Backend/.env`):

| Variable | Default | Purpose |
|---|---|---|
| `PORT` | `8000` | HTTP port |
| `JWT_SECRET` | dev value | **Set a long random string for any real deployment** |
| `AUTO_REFRESH_HOURS` | `6` | Background near-real-time data refresh interval (also runs at startup if data is stale); `0` disables it |
| `SMTP_*` | empty | Set to send real OTP emails; empty = offline dev-OTP mode |
| `NEWS_PROVIDER` / `NEWS_API_KEY` | `newsapi` / empty | Optional J&K weather headlines panel (free key from newsapi.org or gnews.io) |

> **Never commit `.env`.** It is gitignored. Secrets belong only in your local `.env`.

---

## 6. Project structure

```
Bhu-Darpan/
├─ Backend/
│  ├─ app/
│  │  ├─ main.py            # FastAPI app; serves the web UIs + mounts routers
│  │  ├─ config.py          # settings (env-driven, zero-config defaults)
│  │  ├─ database.py        # local file-backed store (SQLite-style interface)
│  │  ├─ routers/           # API endpoints (auth, climate, hazards, fusion,
│  │  │                     #   analysis, change, disaster, weather, ingest, …)
│  │  └─ services/          # domain logic: forecasting, gridded analysis,
│  │                        #   segmentation, detection, disaster, multispectral…
│  ├─ webapp/               # the two single-page UIs (index.html, satellite.html)
│  ├─ models/               # pretrained weights the app loads at runtime
│  │                        #   (landcover_cnn.pt, lstm_climate.pt, *.csv) — committed
│  ├─ data/gridded/         # seed climate grids (NASA POWER / Open-Meteo caches)
│  ├─ scripts/              # training / data pipelines (see below)
│  ├─ requirements.txt
│  ├─ run.py                # dev entrypoint: python run.py
│  └─ .env.example
├─ frontend/                # Standalone static webapp for Vercel deployment
├─ docs/                    # project documentation
├─ start-backend.ps1        # Windows one-command setup + run
├─ start-frontend.ps1       # Static local web server (http://localhost:8010)
└─ README.md
```

## Learning GitHub Copilot with this project

Use Bhū-Darpan as a practice ground: increase the size of the task only after you
can explain the change and verify it yourself. These are learning stages, not
official GitHub Copilot certification levels.

### Level 1 — Understand before editing

- Pick a small behavior, such as the health check. Trace it from
  `Backend/tests/test_health.py` to `Backend/app/main.py` and the router it calls.
- Ask Copilot to explain the flow and identify the relevant files. Ask it to point
  to evidence in the code; check those files yourself before accepting its explanation.
- Make no edits until you can describe the expected behavior in your own words.

### Level 2 — Make a focused, tested change

- Choose a small bug or behavior in one backend area. Inspect its implementation and
  nearby tests first; for authentication, start with `Backend/app/routers/auth.py`
  and `Backend/tests/test_auth.py`.
- Ask Copilot to propose a minimal change and a regression test. Review the diff,
  run the targeted test, then run the wider test suite when practical.
- Check that the test would fail for the original behavior and pass for the fix.

### Level 3 — Deliver a complete feature

- Choose a bounded feature that crosses an API route, service, and test. Ask Copilot
  to map the existing flow and conventions before making edits.
- Agree on the request/response behavior and edge cases first. Implement in small
  steps, keeping validation, error responses, and documentation consistent with
  nearby code.
- Run relevant tests and Ruff checks, and inspect the final diff for unrelated edits.

### Level 4 — Work with data and models

- Trace an existing ingestion or analysis flow using
  `docs/DATA_PIPELINE.md` or `docs/AI_ML_PIPELINE.md` before asking Copilot to change it.
- Require a reproducible check or evaluation for any model/data change. Keep generated
  datasets, credentials, local storage, and model artifacts out of unrelated changes.
- Have Copilot explain assumptions and limitations; verify the metrics and inputs
  independently before treating a result as reliable.

### Level 5 — Review and explain the change

- Ask Copilot to review the finished diff for correctness, edge cases, and unintended
  behavior—not just style. Require each finding to point to the changed code and a
  concrete failure scenario.
- Check each finding against the implementation and tests. Add a regression test for
  valid findings, and record why any suggestion does not apply.
- Before committing, explain the behavior change, the checks you ran, and any remaining
  limitation without relying on Copilot's summary.

### Keep evidence of your practice

For each exercise, write down the expected behavior before editing, the test or
evaluation that verifies it, and one design choice you can explain. This makes it
easier to distinguish verified understanding from code that merely looks plausible.

### Practice exercise — cache timing

- Read `Backend/app/services/weather_live.py` and its weather tests. State when the
  cache TTL and upstream-failure cooldown should begin, including what happens if a
  request takes time or the system clock changes.
- Ask Copilot to write deterministic tests using a controlled clock before changing
  the implementation. Confirm the tests fail for the old behavior.
- Implement the smallest fix, run the focused weather tests and Ruff, then explain
  why elapsed-time deadlines use a monotonic clock and why they start after a request.

### Practice exercise — external API contracts

- Trace the weather-news flow from `Backend/app/routers/weather.py` through
  `Backend/app/services/weather_news.py` to its provider tests.
- Ask Copilot to identify malformed upstream payloads and shared mutable state. Write
  regression tests for the expected behavior before changing the service.
- Validate the provider response shape, preserve usable articles when individual
  records are malformed, and ensure callers cannot alter cached results. Run the
  focused tests and explain how provider failures remain visible to the API caller.

### Practice exercise — identity-provider boundaries

- Trace Firebase sign-in from `Backend/app/routers/auth.py` and identify which data
  comes from the decoded token versus the verified Identity Toolkit response.
- Ask Copilot to design tests for malformed claims, provider JSON, missing account
  fields, provider throttling/outages, and a valid response. Keep invalid credentials
  distinct from an unavailable or malformed upstream response.
- Add shape checks at the integration boundary, run the focused authentication tests,
  and explain why an unverified token claim alone must not establish a user identity
  and why provider failures should not be reported as invalid credentials.

### Practice exercise — OTP delivery failures

- Trace the OTP request from `_start_otp` through the email service and storage layer.
  Write down what should happen when the first email fails versus when a resend fails.
- Ask Copilot for tests that prove an undelivered first code cannot be used, a
  previously delivered code remains usable after a failed resend, and resend
  throttling still applies.
- Implement against those tests, then explain how the API signals the delivery error
  without exposing SMTP details or accidentally invalidating a working code.

### Practice exercise — bounded multipart uploads

- Trace image uploads through the analysis, change-detection, and disaster routes.
  Identify where request data is read and which validation is shared.
- Ask Copilot to add tests for exact-limit files, oversized files, unsupported media
  types, and the optional disaster baseline before changing the handlers.
- Introduce one bounded reader and reuse it across routes. Verify that oversized
  uploads return `413` before model inference and explain why chunked reads cap memory.

### A prompt pattern to reuse

> In this project, [describe the user-visible behavior]. First inspect the relevant
> implementation, tests, and docs; summarize the current behavior and propose a
> minimal plan. Do not edit unrelated files. Then implement the change with a focused
> regression test, run the relevant checks, and summarize the diff and any limitations.

At every level, treat Copilot's output as a proposal: check the repository context,
read every changed line, run the appropriate checks, and make sure you can explain
why the change is correct.

### Training / data scripts (optional, not needed to run)

Under `Backend/scripts/` (run with the venv active, from `Backend/`):

- `train_landcover.py` — trains the EuroSAT land-cover CNN.
- `train_disaster.py` — transfer-learning disaster-detection pipeline.
- `train_landcover_resnet.py` — trains the residual land-cover CNN candidate (promotes it only if it beats the current model on the same test split).
- `train_lstm.py` — trains the LSTM climate forecaster.
- `backtest_forecast.py` — unified 14-day forecast backtest; writes the per-lead ensemble weights to `models/forecast_backtest.json`.
- `eval_segmentation.py` — scores the full land-cover segmentation pipeline (EuroSAT held-out tiles + hand-labelled regions in `test_images/`); writes `models/segmentation_eval.json`.
- `populate.py` — ingests/refreshes gridded climate data.

The **EuroSAT training dataset (~90 MB) is not committed** (see below); the training
scripts download it on demand. **You do not need it to run the app** — the pretrained
`landcover_cnn.pt` is included.

---

## 7. What is intentionally NOT in this repo

To keep the repository lean and within GitHub's limits, `.gitignore` excludes files
that are either regenerable, local, or secret. **None of these are required to run the
app:**

- `Backend/.venv/`, `__pycache__/` — recreated by the install step.
- `Backend/storage/` — local database, uploaded images, generated PDF reports (created at runtime).
- `Backend/data/eurosat/` — the EuroSAT training dataset (downloaded by the training script).
- `Backend/models/*.pkl` — large/unused experimental model artefacts (one is 125 MB, over GitHub's 100 MB limit; the app loads the `.pt`/`.csv` models, which **are** committed).
- `team_zips/` — redundant zipped hand-off copies of the project.
- `.env` — secrets and local config.
- `node_modules/`, `frontend/dist/` — optional-frontend build artefacts.

---

## 8. Troubleshooting

| Symptom | Fix |
|---|---|
| `torch` won't install | Use the PyTorch CPU index (section 3). |
| Port 8000 in use | Set `PORT` in `.env`, or run uvicorn with `--port 8010`. |
| Can't sign in to `/satellite` | No SMTP configured → the OTP is printed in the server console and returned by the API (dev mode). |
| News panel says "not configured" | Optional — add a free `NEWS_API_KEY` in `.env`. Everything else still works. |
| `python3.12` not found | Install Python 3.12, or use your platform's launcher (`py -3.12` on Windows). |

---

## 9. License

See [LICENSE](LICENSE).
