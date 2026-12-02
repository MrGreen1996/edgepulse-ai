import hashlib
import hmac
import json
import secrets
import string
from datetime import datetime, timedelta, timezone
from typing import Any
from urllib.parse import parse_qsl
from uuid import UUID, uuid4

import jwt
import phonenumbers
from argon2 import PasswordHasher, Type
from argon2.exceptions import VerifyMismatchError

from app.core.config import Settings

# Argon2id explicitly configured per PDR specification
_password_hasher = PasswordHasher(
    time_cost=3,
    memory_cost=65536,
    parallelism=4,
    hash_len=32,
    salt_len=16,
    type=Type.ID,
)


def hash_password(password: str) -> str:
    return _password_hasher.hash(password)


def verify_password(plain_password: str, password_hash: str) -> bool:
    try:
        return _password_hasher.verify(password_hash, plain_password)
    except VerifyMismatchError:
        return False
    except Exception:
        return False


def generate_strong_password(length: int = 12) -> str:
    """Generate a strong random password with upper, lower, digit, and symbol."""
    if length < 12:
        length = 12
    uppers = string.ascii_uppercase
    lowers = string.ascii_lowercase
    digits = string.digits
    symbols = "!@#$%&*?"
    chars = [
        secrets.choice(uppers),
        secrets.choice(lowers),
        secrets.choice(digits),
        secrets.choice(symbols),
    ]
    alphabet = uppers + lowers + digits + symbols
    chars.extend(secrets.choice(alphabet) for _ in range(length - 4))
    secrets.SystemRandom().shuffle(chars)
    return "".join(chars)


def hash_token(raw_token: str, secret: str) -> str:
    return hmac.new(
        secret.encode("utf-8"),
        raw_token.encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()


def hash_ea_token(raw_token: str, pepper: str) -> str:
    return hmac.new(
        pepper.encode("utf-8"),
        raw_token.encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()


def generate_ea_token() -> tuple[str, str]:
    """Return (raw_token='ep_live_<64_hex>', prefix)."""
    raw = f"ep_live_{secrets.token_hex(32)}"
    return raw, raw[:16]


def derive_internal_bot_secret(bot_token: str, ea_pepper: str) -> str:
    """Derive deterministic internal shared secret from TELEGRAM_BOT_TOKEN + EA_TOKEN_PEPPER."""
    msg = f"edgepulse-internal-tg:{bot_token}".encode("utf-8")
    return hmac.new(ea_pepper.encode("utf-8"), msg, hashlib.sha256).hexdigest()


def verify_internal_bot_secret(provided: str | None, settings: Settings) -> bool:
    if not provided:
        return False
    expected = derive_internal_bot_secret(
        settings.TELEGRAM_BOT_TOKEN,
        settings.EA_TOKEN_PEPPER,
    )
    return hmac.compare_digest(provided, expected)


def create_access_token(
    user_id: UUID | str,
    role: str,
    settings: Settings,
    expires_minutes: int | None = None,
) -> tuple[str, datetime]:
    now = datetime.now(timezone.utc)
    ttl = expires_minutes or settings.ACCESS_TOKEN_EXPIRE_MINUTES
    exp = now + timedelta(minutes=ttl)
    payload = {
        "sub": str(user_id),
        "role": role,
        "type": "access",
        "jti": str(uuid4()),
        "iat": int(now.timestamp()),
        "exp": int(exp.timestamp()),
    }
    encoded = jwt.encode(payload, settings.JWT_SECRET_KEY, algorithm="HS256")
    return encoded, exp


def decode_access_token(token: str, settings: Settings) -> dict[str, Any]:
    payload = jwt.decode(
        token,
        settings.JWT_SECRET_KEY,
        algorithms=["HS256"],
        options={"require": ["sub", "exp", "type"]},
    )
    if payload.get("type") != "access":
        raise jwt.InvalidTokenError("Invalid token type")
    return payload


def validate_telegram_init_data(
    init_data: str,
    bot_token: str,
    max_age_seconds: int = 86400,
) -> dict[str, Any]:
    """Validate Telegram Mini App initData per official HMAC-SHA256 specification."""
    if not init_data or not bot_token:
        raise ValueError("Missing initData or bot token")

    pairs = parse_qsl(init_data, keep_blank_values=True)
    data_map = dict(pairs)
    received_hash = data_map.pop("hash", None)
    if not received_hash:
        raise ValueError("Missing hash in initData")

    auth_date_raw = data_map.get("auth_date")
    if not auth_date_raw:
        raise ValueError("Missing auth_date in initData")
    try:
        auth_date = int(auth_date_raw)
    except ValueError as exc:
        raise ValueError("Invalid auth_date in initData") from exc

    now_ts = int(datetime.now(timezone.utc).timestamp())
    if now_ts - auth_date > max_age_seconds or auth_date > now_ts + 300:
        raise ValueError("Expired initData auth_date")

    data_check_string = "\n".join(
        f"{k}={v}" for k, v in sorted(data_map.items(), key=lambda item: item[0])
    )
    secret_key = hmac.new(b"WebAppData", bot_token.encode("utf-8"), hashlib.sha256).digest()
    calculated_hash = hmac.new(
        secret_key,
        data_check_string.encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()

    if not hmac.compare_digest(calculated_hash, received_hash):
        raise ValueError("Invalid initData signature")

    user_raw = data_map.get("user")
    if not user_raw:
        raise ValueError("Missing user object in initData")
    try:
        user_obj = json.loads(user_raw)
    except json.JSONDecodeError as exc:
        raise ValueError("Malformed user JSON in initData") from exc

    if not isinstance(user_obj, dict) or "id" not in user_obj:
        raise ValueError("Missing Telegram user id in initData")

    return {"user": user_obj, "auth_date": auth_date, "raw": data_map}


def normalize_e164_phone(raw_phone: str, default_region: str = "IR") -> str:
    """Parse and format phone number to strict E.164 format."""
    cleaned = raw_phone.strip()
    if not cleaned:
        raise ValueError("Empty phone number")
    candidate = cleaned if cleaned.startswith("+") else f"+{cleaned}"
    try:
        parsed = phonenumbers.parse(candidate, None)
        if not phonenumbers.is_valid_number(parsed):
            parsed = phonenumbers.parse(cleaned, default_region)
    except phonenumbers.NumberParseException as exc:
        raise ValueError(f"Invalid phone number: {exc}") from exc

    if not phonenumbers.is_valid_number(parsed):
        raise ValueError("Phone number failed validation")
    return phonenumbers.format_number(parsed, phonenumbers.PhoneNumberFormat.E164)
