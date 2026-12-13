# Bhū-Darpan — REST API Reference

The Bhū-Darpan backend exposes a modular REST API built with FastAPI.

## Interactive Documentation
- **Swagger UI**: `http://localhost:8000/docs`
- **ReDoc**: `http://localhost:8000/redoc`

## Key Endpoints

### 1. System Health
- **`GET /api/health`**
  - Returns backend version and runtime store status.
  - Response: `{"status": "ok", "version": "1.0.0"}`

### 2. Authentication
- **`POST /api/auth/otp/start`**
  - Request login/registration one-time password.
  - Payload: `{"email": "user@example.com", "purpose": "login"}`
- **`POST /api/auth/otp/verify`**
  - Verify OTP and receive JWT access token.
  - Response: `{"token": "<jwt>", "user": {...}}`

### 3. Satellite Analysis
- **`POST /api/analysis`**
  - Upload satellite image for EuroSAT classification & k-means clustering.
  - Form data: `file=@tile.tif`, `clusters=6`
  - Each uploaded image is limited to 25 MiB; oversized files return `413`.
- **`POST /api/change`**
  - Pairwise temporal difference analysis between two satellite scenes.
  - The 25 MiB limit applies separately to each image.
- **`POST /api/disaster/detect`**
  - Run disaster detection on a scene and optional uploaded baseline.
  - The 25 MiB limit applies separately to the scene and baseline images.

### 4. Climate Digital Twin
- **`GET /api/climate/overview`**
  - Regional climate indicators and baseline anomaly matrices.
- **`GET /api/hazards/summary`**
  - Current drought, flood, and fire risk scores for Jammu & Kashmir.
