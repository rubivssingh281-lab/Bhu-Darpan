"""Authentication routes.

Supports two flows, both issuing a JWT on success:
  * Password login          — POST /login         (email + password)
  * Email OTP (one-time PIN) — POST /register  -> emails a code, then
                               POST /verify-otp -> creates the account
                               POST /request-otp -> emails a login code, then
                               POST /verify-otp -> signs the user in

OTPs are 6-digit codes, hashed at rest, single-collection, expiring after
`OTP_EXPIRE_MINUTES`. Email delivery uses SMTP when configured; otherwise the
service runs in dev mode and returns the code in the response so the flow is
fully demo-able offline.
"""
from __future__ import annotations

import math
import re
import secrets
import uuid
from datetime import datetime, timedelta, timezone

import jwt
import requests
from fastapi import APIRouter, Depends, HTTPException, status

from ..config import settings
from ..database import db
from ..deps import get_current_user
from ..schemas import (
    AuthResponse, FirebaseAuthRequest, LoginRequest, OtpStartResponse, RegisterRequest,
    RequestOtpRequest, UserOut, VerifyOtpRequest,
)
from ..security import create_access_token, hash_password, verify_password
from ..services import email_service

router = APIRouter(prefix="/api/auth", tags=["auth"])


def _public(user: dict) -> dict:
    return {"id": user["id"], "name": user["name"],
            "email": user["email"], "created_at": user["created_at"],
            "organization": user.get("organization", ""), "role": user.get("role", "")}


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _normalize_email(email: str) -> str:
    return email.strip().lower()


def _normalize_otp(code: str) -> str:
    return "".join(code.strip().split())


def _parse_utc(value: str) -> datetime:
    """Parse stored ISO timestamps, including legacy values with a Z suffix."""
    parsed = datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def _issue(user: dict) -> dict:
    token = create_access_token(user["id"], {"email": user["email"]})
    return {"token": token, "user": _public(user)}


def _start_otp(email: str, purpose: str, name: str = "", password_hash: str = "",
               organization: str = "", role: str = "") -> OtpStartResponse:
    """Generate + persist an OTP for `email`, email it, and return the start response.

    Rate-limited per address: a short resend cooldown and a hard cap on how many
    codes may be issued for one pending record — prevents using the endpoint to
    spam / email-bomb an inbox.
    """
    now = _now()
    existing = db.otps.find_one({"email": email})
    send_count = 0
    if existing:
        last = existing.get("last_sent_at")
        if last:
            try:
                elapsed = (now - _parse_utc(last)).total_seconds()
            except (TypeError, ValueError):
                elapsed = settings.otp_resend_cooldown_seconds
            else:
                if elapsed < settings.otp_resend_cooldown_seconds:
                    wait = math.ceil(settings.otp_resend_cooldown_seconds - elapsed)
                    raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS,
                                        f"Please wait {wait}s before requesting another code.")
        send_count = existing.get("send_count", 0)
        if send_count >= settings.otp_max_sends:
            raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS,
                                "Too many codes requested for this email. Try again later.")

    code = f"{secrets.randbelow(1_000_000):06d}"
    expires = (now + timedelta(minutes=settings.otp_expire_minutes)).isoformat()

    db.otps.delete_one({"email": email})           # one active OTP per email
    db.otps.insert_one({
        "email": email,
        "code_hash": hash_password(code),
        "purpose": purpose,
        "name": name,
        "password_hash": password_hash,
        "organization": organization,
        "role": role,
        "expires_at": expires,
        "attempts": 0,
        "send_count": send_count + 1,
        "last_sent_at": now.isoformat(),
    })

    try:
        sent = email_service.send_otp_email(email, code, purpose)
    except RuntimeError as exc:
        if existing:
            existing["send_count"] = send_count + 1
            existing["last_sent_at"] = now.isoformat()
            db.otps.insert_one(existing)
        else:
            db.otps.delete_one({"email": email})
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            "Unable to deliver verification email at this time.",
        ) from exc
    # Expose the code in the response only when there's no real delivery (SMTP not
    # configured) or when the explicit OTP_DEV_MODE test switch is on. In normal
    # production (SMTP set, dev mode off) the code is never returned.
    expose = (not sent) or settings.otp_dev_mode
    return OtpStartResponse(
        status="otp_sent", email=email, purpose=purpose,
        expires_in_minutes=settings.otp_expire_minutes,
        delivery="email" if sent else "dev",
        dev_otp=code if expose else None,
    )


@router.post("/register", response_model=OtpStartResponse)
def register(body: RegisterRequest):
    """Step 1 of sign-up: validate, stash a pending record, email a verification code.
    The account is only created after the code is verified (POST /verify-otp)."""
    email = _normalize_email(body.email)
    if db.users.find_one({"email": email}):
        raise HTTPException(status.HTTP_409_CONFLICT, "Email already registered")
    return _start_otp(email, "register", name=body.name.strip(),
                      password_hash=hash_password(body.password),
                      organization=body.organization.strip(), role=body.role.strip())


@router.post("/request-otp", response_model=OtpStartResponse)
def request_otp(body: RequestOtpRequest):
    """Email a one-time sign-in code to an existing user."""
    email = _normalize_email(body.email)
    if not db.users.find_one({"email": email}):
        raise HTTPException(status.HTTP_404_NOT_FOUND,
                            "No account for that email — create one first.")
    return _start_otp(email, "login")


@router.post("/verify-otp", response_model=AuthResponse)
def verify_otp(body: VerifyOtpRequest):
    """Step 2: verify the code and complete registration or sign-in."""
    email = _normalize_email(body.email)
    code = _normalize_otp(body.code)
    if len(code) != 6 or not code.isdigit():
        raise HTTPException(status.HTTP_400_BAD_REQUEST,
                            "Verification code must contain exactly 6 digits.")
    rec = db.otps.find_one({"email": email})
    if not rec:
        raise HTTPException(status.HTTP_400_BAD_REQUEST,
                            "No pending code for this email. Request a new one.")

    if _parse_utc(rec["expires_at"]) < _now():
        db.otps.delete_one({"email": email})
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Code expired. Request a new one.")

    if rec.get("attempts", 0) >= settings.otp_max_attempts:
        db.otps.delete_one({"email": email})
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS,
                            "Too many attempts. Request a new code.")

    if not verify_password(code, rec["code_hash"]):
        db.otps.update_one({"email": email}, {"$set": {"attempts": rec.get("attempts", 0) + 1}})
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Incorrect code.")

    # Code is valid — consume it
    db.otps.delete_one({"email": email})

    if rec["purpose"] == "register":
        if db.users.find_one({"email": email}):          # race / double-submit guard
            user = db.users.find_one({"email": email})
        else:
            user = {
                "id": uuid.uuid4().hex,
                "name": rec.get("name") or email.split("@")[0],
                "email": email,
                "password_hash": rec["password_hash"],
                "organization": rec.get("organization", ""),
                "role": rec.get("role", ""),
                "email_verified": True,
                "created_at": _now().strftime("%Y-%m-%d %H:%M:%S UTC"),
            }
            db.users.insert_one(user)
    else:  # login
        user = db.users.find_one({"email": email})
        if not user:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Account no longer exists.")

    return _issue(user)


@router.post("/login", response_model=AuthResponse)
def login(body: LoginRequest):
    user = db.users.find_one({"email": _normalize_email(body.email)})
    pwd_hash = user.get("password_hash") if user else None
    if not user or not pwd_hash or not verify_password(body.password, pwd_hash):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid email or password")
    return _issue(user)


def _resolve_firebase_api_key() -> str:
    """Resolve the Firebase Web API key from environment or webapp/js/firebase-config.js."""
    if settings.firebase_api_key:
        return settings.firebase_api_key
    cfg_path = settings.base_dir / "webapp" / "js" / "firebase-config.js"
    if cfg_path.is_file():
        m = re.search(r'apiKey\s*:\s*["\']([^"\']+)["\']', cfg_path.read_text(encoding="utf-8"))
        if m and m.group(1) and "YOUR_API_KEY" not in m.group(1):
            return m.group(1).strip()
    return ""


def _verify_firebase_token(id_token: str) -> dict:
    """Verify a Firebase ID token against Google Identity Toolkit and return account claims."""
    if not id_token or id_token.count(".") != 2:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid Firebase ID token")

    try:
        unverified = jwt.decode(
            id_token,
            options={"verify_signature": False, "verify_exp": False, "verify_aud": False},
        )
    except jwt.PyJWTError as exc:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Malformed Firebase ID token") from exc

    if not isinstance(unverified, dict):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Malformed Firebase ID token")

    expected_project = settings.firebase_project_id
    if expected_project:
        aud = unverified.get("aud")
        iss = unverified.get("iss")
        if aud != expected_project or iss != f"https://securetoken.google.com/{expected_project}":
            raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Firebase token project mismatch")

    api_key = _resolve_firebase_api_key()
    if not api_key:
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            "Firebase API key is not configured on the server.",
        )

    try:
        resp = requests.post(
            f"https://identitytoolkit.googleapis.com/v1/accounts:lookup?key={api_key}",
            json={"idToken": id_token},
            timeout=8,
        )
    except requests.RequestException as exc:
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            "Unable to verify Google token with Firebase at this time.",
        ) from exc

    try:
        if resp.status_code in (400, 401):
            raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid or expired Google Sign-In session")
        if resp.status_code != 200:
            raise HTTPException(
                status.HTTP_503_SERVICE_UNAVAILABLE,
                "Unable to verify Google token with Firebase at this time.",
            )

        try:
            payload = resp.json()
        except (ValueError, requests.RequestException) as exc:
            raise HTTPException(
                status.HTTP_502_BAD_GATEWAY,
                "Firebase returned a malformed account response.",
            ) from exc
    finally:
        close_fn = getattr(resp, "close", None)
        if callable(close_fn):
            close_fn()

    users = payload.get("users") if isinstance(payload, dict) else None
    if not isinstance(users, list) or (users and not isinstance(users[0], dict)):
        raise HTTPException(
            status.HTTP_502_BAD_GATEWAY,
            "Firebase returned a malformed account response.",
        )
    if not users or not isinstance(users[0].get("email"), str) or not users[0]["email"].strip():
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Firebase account email missing")

    account = users[0]
    if any(
        field in account and not isinstance(account[field], bool)
        for field in ("emailVerified", "disabled")
    ) or any(
        field in account and not isinstance(account[field], str)
        for field in ("displayName", "photoUrl")
    ):
        raise HTTPException(
            status.HTTP_502_BAD_GATEWAY,
            "Firebase returned a malformed account response.",
        )
    if account.get("disabled"):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Firebase account is disabled")
    return account


@router.post("/firebase", response_model=AuthResponse)
def auth_firebase(body: FirebaseAuthRequest):
    """Authenticate or register a user verified via Google Firebase Auth."""
    account = _verify_firebase_token(body.id_token)
    if account.get("emailVerified") is False:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Firebase email address is not verified")
    email = _normalize_email(account["email"])
    if _normalize_email(body.email) != email:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Token email mismatch")

    verified_name = (account.get("displayName") or body.name or "").strip()
    verified_photo = (account.get("photoUrl") or body.photo_url or "").strip()

    user = db.users.find_one({"email": email})
    now_str = _now().strftime("%Y-%m-%d %H:%M:%S UTC")

    if not user:
        name = verified_name or email.split("@")[0]
        user = {
            "id": uuid.uuid4().hex,
            "name": name,
            "email": email,
            "password_hash": "",
            "organization": "",
            "role": "",
            "email_verified": bool(account.get("emailVerified", True)),
            "auth_provider": "google_firebase",
            "photo_url": verified_photo,
            "created_at": now_str,
        }
        db.users.insert_one(user)
    else:
        updates: dict[str, str] = {}
        if not user.get("name") and verified_name:
            updates["name"] = verified_name
        if not user.get("photo_url") and verified_photo:
            updates["photo_url"] = verified_photo
        if updates:
            db.users.update_one({"email": email}, {"$set": updates})
            user = db.users.find_one({"email": email}) or user

    return _issue(user)


@router.get("/me", response_model=UserOut)
def me(user: dict = Depends(get_current_user)):
    return _public(user)
