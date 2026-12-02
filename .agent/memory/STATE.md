# Episodic State Ledger — Bhu-Darpan Autonomous Engineering Harness

[COGNITIVE_STATE] θ = { τ: 3, σ: growth-10k-rps, ρ: zero-trust-public, κ: gpu-8gb-vram, δ: full-blueprint, μ: episodic-ledger, β: lean-5pct, π: student-mentor }

## 1. System Identity & Repository Metadata
- **Project**: Bhu-Darpan (AI-Driven Geospatial Satellite Intelligence & Disaster Decision Platform)
- **Primary Remote**: `Saksham-Singh` (`https://github.com/rubivssingh281-lab/Bhu-Darpan.git`)
- **Active Branch**: `main`
- **Runtime Environment**:
  - Python: `3.12` (uv managed CPython / `.venv`)
  - Virtualenv: `d:\Bhu-Darpan\Backend\.venv`
  - Servers: Port `8000` (FastAPI backend), Port `8010` (Static presentation server)

---

## 2. Mandatory CI Verification Protocol (The "Never-Fail-Push" Gate)

### 2.1 Pre-Push Local Replication Gate
Before ANY `git push` is executed, local checks MUST pass identical to GitHub Actions `.github/workflows/ci.yml`:
```powershell
# 1. Whitespace & conflict marker audit
git diff --check

# 2. Syntax, flake8 & ruff linting
Backend\.venv\Scripts\ruff.exe check Backend/app --ignore I001

# 3. Python bytecode compilation check
Backend\.venv\Scripts\python.exe -m compileall -q Backend/app Backend/tests

# 4. Core self-test & model pipeline check
Backend\.venv\Scripts\python.exe Backend/tests/selftest.py
Backend\.venv\Scripts\python.exe Backend/tests/test_carbon_biomass.py
```
> [!NOTE]
> This gate is automatically enforced via the active Git hook: `.git/hooks/pre-push`. Any failing syntax, undefined variable (e.g. `F821`), or trailing whitespace aborts the push before contacting GitHub.

### 2.2 Post-Push Automated Remote Run Status Verification
Immediately following any `git push`, the agent and developer MUST invoke:
```powershell
Backend\.venv\Scripts\python.exe scripts/check_remote_ci.py
```
**Behavior**:
- Queries `https://api.github.com/repos/rubivssingh281-lab/Bhu-Darpan/actions/runs?head_sha=<HEAD_SHA>`.
- Polls until completion.
- Verifies `conclusion == "success"`.
- If failed (`conclusion == "failure"`), automatically extracts failing job and step logs and immediately surfaces a hotfix plan.

---

## 3. Core Architectural Modules
1. **Land-Cover Classification & Segmentation**:
   - EuroSAT 10-class CNN / ResNet backbone
   - High-resolution spatial land use mapping
2. **Object Detection**:
   - YOLOv11 small/nano architecture for infrastructure & vehicles
3. **Multi-Temporal Change Detection & Damage Assessment**:
   - SSIM / Spectral differencing (NDVI, NDWI)
   - Triage severity scoring (Green / Yellow / Red)
4. **Biomass & Carbon Sequestration Accounting**:
   - IPCC Tier-1 biophysical carbon density coefficients
   - Net carbon flux calculations ($\Delta C_{\text{flux}}$) integrated into change detection
5. **FastAPI Backend & Interactive Geo-Dashboard**:
   - `Backend/app/main.py`: REST endpoints + static asset routing
   - `Backend/webapp/satellite.html`: Leaflet-based analytical GIS interface
