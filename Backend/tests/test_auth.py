"""Authentication and security module tests."""
from datetime import datetime, timedelta, timezone

import jwt
import pytest

from fastapi import HTTPException, status

from app.routers import auth
from app.routers.auth import _normalize_email, _normalize_otp, _parse_utc
from app.database import _SqliteStore
from app.security import create_access_token, decode_access_token, hash_password, verify_password


@pytest.fixture
def otp_collection(tmp_path, monkeypatch):
    store = _SqliteStore(tmp_path / "otps.sqlite")
    collection = store.collection("otps")
    monkeypatch.setattr(
        auth.db,
        "collection",
        lambda name: collection if name == "otps" else None,
    )
    yield collection
    store.conn.close()


def test_password_hashing():
    raw = "secureSecretPass123"
    hashed = hash_password(raw)
    assert verify_password(raw, hashed)
    assert not verify_password("wrongSecret", hashed)


def test_token_encoding_decoding():
    token = create_access_token("user_test_01", {"role": "researcher"})
    decoded = decode_access_token(token)
    assert decoded is not None
    assert decoded.get("sub") == "user_test_01"
    assert decoded.get("role") == "researcher"


def test_email_normalization():
    assert _normalize_email("  User@Example.COM ") == "user@example.com"


def test_utc_timestamp_parsing_supports_z_and_naive_values():
    from datetime import timezone

    assert _parse_utc("2026-11-20T10:15:30Z").tzinfo == timezone.utc
    assert _parse_utc("2026-11-20T10:15:30").tzinfo == timezone.utc


def test_otp_normalization_removes_copy_formatting():
    assert _normalize_otp(" 12 34 56 ") == "123456"


def test_utc_timestamp_parser_rejects_malformed_values():
    with pytest.raises(ValueError):
        _parse_utc("not-a-timestamp")


def test_firebase_verification_rejects_non_object_token_claims(monkeypatch):
    monkeypatch.setattr(auth.jwt, "decode", lambda *_args, **_kwargs: [])

    with pytest.raises(HTTPException) as error:
        auth._verify_firebase_token("header.payload.signature")

    assert error.value.status_code == 401
    assert error.value.detail == "Malformed Firebase ID token"


@pytest.mark.parametrize("payload", [[], {"users": None}, {"users": "not-a-list"}, {"users": [None]}])
def test_firebase_verification_rejects_malformed_lookup_response(monkeypatch, payload):
    token = jwt.encode(
        {
            "aud": auth.settings.firebase_project_id,
            "iss": f"https://securetoken.google.com/{auth.settings.firebase_project_id}",
        },
        "test-secret",
        algorithm="HS256",
    )
    monkeypatch.setattr(auth, "_resolve_firebase_api_key", lambda: "test-key")
    monkeypatch.setattr(auth.jwt, "decode", lambda *_args, **_kwargs: {
        "aud": auth.settings.firebase_project_id,
        "iss": f"https://securetoken.google.com/{auth.settings.firebase_project_id}",
    })

    class Response:
        status_code = 200

        def json(self):
            return payload

    monkeypatch.setattr(auth.requests, "post", lambda *_args, **_kwargs: Response())

    with pytest.raises(HTTPException) as error:
        auth._verify_firebase_token(token)

    assert error.value.status_code == 502
    assert error.value.detail == "Firebase returned a malformed account response."


def test_firebase_verification_rejects_lookup_response_without_email(monkeypatch):
    token = jwt.encode(
        {
            "aud": auth.settings.firebase_project_id,
            "iss": f"https://securetoken.google.com/{auth.settings.firebase_project_id}",
        },
        "test-secret",
        algorithm="HS256",
    )
    monkeypatch.setattr(auth, "_resolve_firebase_api_key", lambda: "test-key")
    monkeypatch.setattr(
        auth.jwt,
        "decode",
        lambda *_args, **_kwargs: {
            "aud": auth.settings.firebase_project_id,
            "iss": f"https://securetoken.google.com/{auth.settings.firebase_project_id}",
        },
    )

    class Response:
        status_code = 200

        def json(self):
            return {"users": [{"localId": "firebase-user"}]}

    monkeypatch.setattr(auth.requests, "post", lambda *_args, **_kwargs: Response())

    with pytest.raises(HTTPException) as error:
        auth._verify_firebase_token(token)

    assert error.value.status_code == 401
    assert error.value.detail == "Firebase account email missing"


def test_firebase_verification_maps_invalid_json_to_bad_gateway(monkeypatch):
    token = jwt.encode(
        {
            "aud": auth.settings.firebase_project_id,
            "iss": f"https://securetoken.google.com/{auth.settings.firebase_project_id}",
        },
        "test-secret",
        algorithm="HS256",
    )
    monkeypatch.setattr(auth, "_resolve_firebase_api_key", lambda: "test-key")
    monkeypatch.setattr(
        auth.jwt,
        "decode",
        lambda *_args, **_kwargs: {
            "aud": auth.settings.firebase_project_id,
            "iss": f"https://securetoken.google.com/{auth.settings.firebase_project_id}",
        },
    )

    class Response:
        status_code = 200

        def json(self):
            raise ValueError("invalid JSON")

    monkeypatch.setattr(auth.requests, "post", lambda *_args, **_kwargs: Response())

    with pytest.raises(HTTPException) as error:
        auth._verify_firebase_token(token)

    assert error.value.status_code == 502
    assert error.value.detail == "Firebase returned a malformed account response."


def test_firebase_verification_returns_first_valid_account(monkeypatch):
    claims = {
        "aud": auth.settings.firebase_project_id,
        "iss": f"https://securetoken.google.com/{auth.settings.firebase_project_id}",
    }
    account = {"email": "researcher@example.test", "emailVerified": True}
    monkeypatch.setattr(auth, "_resolve_firebase_api_key", lambda: "test-key")
    monkeypatch.setattr(auth.jwt, "decode", lambda *_args, **_kwargs: claims)

    class Response:
        status_code = 200

        def json(self):
            return {"users": [account]}

    monkeypatch.setattr(auth.requests, "post", lambda *_args, **_kwargs: Response())

    assert auth._verify_firebase_token("header.payload.signature") == account


@pytest.mark.parametrize(
    ("status_code", "expected_status"),
    [(400, 401), (401, 401), (429, 503), (500, 503), (503, 503)],
)
def test_firebase_verification_maps_provider_status(monkeypatch, status_code, expected_status):
    claims = {
        "aud": auth.settings.firebase_project_id,
        "iss": f"https://securetoken.google.com/{auth.settings.firebase_project_id}",
    }
    monkeypatch.setattr(auth, "_resolve_firebase_api_key", lambda: "test-key")
    monkeypatch.setattr(auth.jwt, "decode", lambda *_args, **_kwargs: claims)

    class Response:
        def __init__(self):
            self.status_code = status_code

    monkeypatch.setattr(auth.requests, "post", lambda *_args, **_kwargs: Response())

    with pytest.raises(HTTPException) as error:
        auth._verify_firebase_token("header.payload.signature")

    assert error.value.status_code == expected_status


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("emailVerified", "false"),
        ("disabled", "false"),
        ("displayName", []),
        ("photoUrl", []),
    ],
)
def test_firebase_verification_rejects_malformed_account_fields(monkeypatch, field, value):
    claims = {
        "aud": auth.settings.firebase_project_id,
        "iss": f"https://securetoken.google.com/{auth.settings.firebase_project_id}",
    }
    account = {"email": "researcher@example.test", field: value}
    monkeypatch.setattr(auth, "_resolve_firebase_api_key", lambda: "test-key")
    monkeypatch.setattr(auth.jwt, "decode", lambda *_args, **_kwargs: claims)

    class Response:
        status_code = 200

        def json(self):
            return {"users": [account]}

    monkeypatch.setattr(auth.requests, "post", lambda *_args, **_kwargs: Response())

    with pytest.raises(HTTPException) as error:
        auth._verify_firebase_token("header.payload.signature")

    assert error.value.status_code == 502
    assert error.value.detail == "Firebase returned a malformed account response."


def test_firebase_endpoint_preserves_provider_unavailable_status(client, monkeypatch):
    def unavailable(_id_token):
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            "Unable to verify Google token with Firebase at this time.",
        )

    monkeypatch.setattr(auth, "_verify_firebase_token", unavailable)

    response = client.post(
        "/api/auth/firebase",
        json={"id_token": "header.payload.signature", "email": "researcher@example.com"},
    )

    assert response.status_code == 503
    assert response.json() == {
        "detail": "Unable to verify Google token with Firebase at this time."
    }


def test_failed_initial_otp_delivery_removes_undelivered_code(
    otp_collection, monkeypatch
):
    monkeypatch.setattr(auth.settings, "otp_resend_cooldown_seconds", 0)
    monkeypatch.setattr(
        auth.email_service,
        "send_otp_email",
        lambda *_args: (_ for _ in ()).throw(RuntimeError("smtp unavailable")),
    )

    with pytest.raises(HTTPException) as error:
        auth._start_otp("new-user@example.com", "register")

    assert error.value.status_code == status.HTTP_503_SERVICE_UNAVAILABLE
    assert otp_collection.find_one({"email": "new-user@example.com"}) is None


def test_failed_otp_resend_preserves_previous_code_and_throttle_state(
    otp_collection, monkeypatch
):
    now = datetime(2026, 12, 12, 12, 0, tzinfo=timezone.utc)
    previous_sent = now - timedelta(minutes=2)
    previous = {
        "email": "existing-user@example.com",
        "code_hash": hash_password("123456"),
        "purpose": "login",
        "expires_at": (now + timedelta(minutes=5)).isoformat(),
        "attempts": 1,
        "send_count": 1,
        "last_sent_at": previous_sent.isoformat(),
    }
    otp_collection.insert_one(previous)
    monkeypatch.setattr(auth, "_now", lambda: now)
    monkeypatch.setattr(auth.settings, "otp_resend_cooldown_seconds", 30)
    monkeypatch.setattr(
        auth.email_service,
        "send_otp_email",
        lambda *_args: (_ for _ in ()).throw(RuntimeError("smtp unavailable")),
    )

    with pytest.raises(HTTPException) as error:
        auth._start_otp("existing-user@example.com", "login")

    restored = otp_collection.find_one({"email": "existing-user@example.com"})
    assert error.value.status_code == status.HTTP_503_SERVICE_UNAVAILABLE
    assert restored["code_hash"] == previous["code_hash"]
    assert restored["expires_at"] == previous["expires_at"]
    assert restored["send_count"] == 2
    assert restored["last_sent_at"] == now.isoformat()
    assert verify_password("123456", restored["code_hash"])


def test_failed_otp_resend_still_enforces_cooldown(otp_collection, monkeypatch):
    now = datetime(2026, 12, 12, 12, 0, tzinfo=timezone.utc)
    otp_collection.insert_one({
        "email": "existing-user@example.com",
        "code_hash": hash_password("123456"),
        "purpose": "login",
        "expires_at": (now + timedelta(minutes=5)).isoformat(),
        "attempts": 0,
        "send_count": 1,
        "last_sent_at": (now - timedelta(minutes=2)).isoformat(),
    })
    monkeypatch.setattr(auth, "_now", lambda: now)
    monkeypatch.setattr(auth.settings, "otp_resend_cooldown_seconds", 30)
    monkeypatch.setattr(
        auth.email_service,
        "send_otp_email",
        lambda *_args: (_ for _ in ()).throw(RuntimeError("smtp unavailable")),
    )

    with pytest.raises(HTTPException) as delivery_error:
        auth._start_otp("existing-user@example.com", "login")
    with pytest.raises(HTTPException) as cooldown_error:
        auth._start_otp("existing-user@example.com", "login")

    assert delivery_error.value.status_code == status.HTTP_503_SERVICE_UNAVAILABLE
    assert cooldown_error.value.status_code == status.HTTP_429_TOO_MANY_REQUESTS
    assert cooldown_error.value.detail == "Please wait 30s before requesting another code."
