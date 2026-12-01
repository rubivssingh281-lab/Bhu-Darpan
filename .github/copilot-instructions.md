# Copilot instructions for Bhū-Darpan

## Architecture
- The runnable application is in `Backend/`. `Backend/app/main.py` creates the FastAPI app, includes the API routers, and serves both single-page web apps.
- Keep HTTP handling in `Backend/app/routers/` and domain logic in `Backend/app/services/`. Use `Backend/app/schemas.py` for shared Pydantic request/response models where appropriate.
- The main API groups include `/api/health`, `/api/auth/*`, `/api/analysis/*`, `/api/change/*`, `/api/climate/*`, `/api/hazards/*`, `/api/fusion/*`, and `/api/disaster/*`. Keep handlers thin and preserve existing response contracts and authentication dependencies.
- `Backend/app/services/landcover_model.py` contains the EuroSAT CNN and ResNet-Lite inference path. It processes RGB images using overlapping 64x64 patches at stride 32, projects ten EuroSAT labels to five application classes, and runs on CPU. `segmentation.py` combines CNN output with physical spectral/texture rules and fallback classification; `disaster.py` includes RGB index masks such as vegetation where ExG > 0.08.
- `Backend/app/services/climate.py` powers the Jammu & Kashmir Alpine Climate Digital Twin: its historical daily climate record and gridded data support current conditions, forecasts, district summaries, hazards, and a 30-day rainfall/temperature What-If water-balance simulation.
- `Backend/ingest/` contains climate data ingestion; `Backend/app/database.py` provides SQLite-backed persistence. The bundled FastAPI-served UI is in `Backend/webapp/`; `frontend/` is the standalone static deployment copy.

## Python conventions
- Target Python 3.12 and follow the Ruff settings in `pyproject.toml`.
- Add type hints to new or modified functions, especially service APIs and route handlers. Prefer built-in generics and modern unions such as `list[str]` and `dict[str, float] | None`; avoid untyped public interfaces and unnecessary casts.
- Write concise PEP 257 docstrings for public modules, classes, and functions. Document non-obvious arguments, return values, units, thresholds, or side effects; do not restate the code.
- Reuse existing service helpers and schemas. Keep transport validation in routers and domain calculations in services.

## Pytest requirements
- Run the suite from the repository root with `pytest Backend/tests/ -v`.
- Tests must be CPU-only: do not require CUDA/GPU hardware, training, downloaded datasets, external network services, live ingestion, or API credentials. Keep PyTorch model loading and tensors on CPU; mock optional integrations unless they are the behavior under test.
- Use deterministic synthetic fixtures, such as small NumPy RGB arrays and generated image bytes. Use `monkeypatch` and temporary paths for external data boundaries; do not depend on committed imagery or mutate runtime storage.
- Exercise API contracts through FastAPI `TestClient`, covering successful responses, invalid inputs, numerical boundaries, and expected status codes. Assert stable output fields, shapes, finiteness, and bounds instead of brittle exact floating-point values.
- Keep tests isolated and repeatable, without network calls or persistent database, upload, or model artifacts.

## Commit messages
- Follow Conventional Commits: `<type>(<optional scope>): <imperative summary>`.
- Use types such as `feat`, `fix`, `test`, `docs`, and `chore`; for example, `test(climate): cover what-if drought scenarios`.
- Mark breaking changes with `!` and describe the incompatibility in the commit body.
