"""Unit tests for security token/password guards, auth hardening, ingest region validation, and drought SPI safety."""
from __future__ import annotations

import pathlib
import sys
from types import SimpleNamespace
from unittest.mock import patch

import jwt
from fastapi import HTTPException
from fastapi.testclient import TestClient

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

from app import security
from app.config import settings
from app.main import app
from app.routers import auth
from app.schemas import FirebaseAuthRequest, LoginRequest
from app.services import hazards


def test_security_rejects_empty_hash_and_missing_jwt_claims() -> None:
    assert not security.verify_password("secret", "")
    assert not security.verify_password("", "somehash")
    assert security.decode_access_token("") is None

    no_exp = jwt.encode({"sub": "u1"}, settings.jwt_secret, algorithm=settings.jwt_algorithm)
    no_sub = jwt.encode({"exp": 4102444800}, settings.jwt_secret, algorithm=settings.jwt_algorithm)
    assert security.decode_access_token(no_exp) is None
    assert security.decode_access_token(no_sub) is None


def test_auth_login_and_firebase_verified_email_guards() -> None:
    fake_users = SimpleNamespace(
        find_one=lambda q: {"id": "u1", "email": "fb@example.com", "password_hash": ""}
    )
    with patch.object(auth, "db", SimpleNamespace(users=fake_users)):
        try:
            auth.login(LoginRequest(email="fb@example.com", password="any-password"))
            raise AssertionError("Expected HTTPException 401 for Firebase-only account")
        except HTTPException as exc:
            assert exc.status_code == 401

    with patch.object(
        auth,
        "_verify_firebase_token",
        return_value={"email": "unverified@example.com", "emailVerified": False},
    ):
        try:
            auth.auth_firebase(FirebaseAuthRequest(id_token="a.b.c", email="unverified@example.com"))
            raise AssertionError("Expected HTTPException 403 for unverified email")
        except HTTPException as exc:
            assert exc.status_code == 403


def test_ingest_refresh_rejects_unknown_region() -> None:
    orig_refresh = settings.auto_refresh_hours
    settings.auto_refresh_hours = 0
    try:
        with TestClient(app) as client:
            resp = client.post("/api/ingest/refresh?region=invalid_region")
            assert resp.status_code == 400
    finally:
        settings.auto_refresh_hours = orig_refresh


def test_hazards_spi_class_and_drought_handle_nan() -> None:
    label, _ = hazards._spi_class(float("nan"))
    assert label == "Insufficient data"

    short_data = {
        "dates": [__import__("datetime").date(2026, 1, 1)],
        "precip": __import__("numpy").array([1.0]),
    }
    with patch.object(hazards, "_data", return_value=short_data):
        out = hazards.drought()
    assert out["value"] is None
    assert out["class"] == "Insufficient data"


if __name__ == "__main__":
    test_security_rejects_empty_hash_and_missing_jwt_claims()
    test_auth_login_and_firebase_verified_email_guards()
    test_ingest_refresh_rejects_unknown_region()
    test_hazards_spi_class_and_drought_handle_nan()
    print("All security & hazards unit tests passed successfully!")
