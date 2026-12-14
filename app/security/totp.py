from __future__ import annotations

import base64
import hashlib
import hmac
import secrets
import time

import pyotp
from fastapi import HTTPException, status

_totp_failures: dict[str, tuple[int, float]] = {}
MAX_TOTP_ATTEMPTS = 5
BASE_LOCKOUT_SECONDS = 30
MAX_LOCKOUT_SECONDS = 900


def generate_secret() -> str:
    return pyotp.random_base32()


def provisioning_uri(secret: str, username: str) -> str:
    return pyotp.TOTP(secret).provisioning_uri(name=username, issuer_name="ObServer")


def verify_code(secret: str, code: str) -> bool:
    cleaned = code.strip().replace(" ", "")
    if not cleaned.isdigit() or len(cleaned) != 6:
        return False
    return bool(pyotp.TOTP(secret).verify(cleaned, valid_window=1))


def _derive_keystream(master_key: str, context: str, nonce: bytes, length: int) -> bytes:
    key = (master_key or "dev-fallback-key").encode("utf-8")
    out = bytearray()
    counter = 0
    while len(out) < length:
        msg = context.encode("utf-8") + nonce + counter.to_bytes(4, "big")
        out.extend(hmac.new(key, msg, hashlib.sha256).digest())
        counter += 1
    return bytes(out[:length])


def encrypt_secret(secret: str, context: str, master_key: str) -> str:
    nonce = secrets.token_bytes(16)
    plaintext = secret.encode("utf-8")
    stream = _derive_keystream(master_key, context, nonce, len(plaintext))
    ciphertext = bytes(a ^ b for a, b in zip(plaintext, stream))
    key = (master_key or "dev-fallback-key").encode("utf-8")
    tag = hmac.new(key, context.encode("utf-8") + nonce + ciphertext, hashlib.sha256).digest()
    return base64.urlsafe_b64encode(nonce + tag + ciphertext).decode("ascii")


def decrypt_secret(token: str, context: str, master_key: str) -> str:
    raw = base64.urlsafe_b64decode(token.encode("ascii"))
    if len(raw) < 48:
        raise ValueError("Invalid encrypted secret")
    nonce = raw[:16]
    tag = raw[16:48]
    ciphertext = raw[48:]
    key = (master_key or "dev-fallback-key").encode("utf-8")
    expected_tag = hmac.new(
        key, context.encode("utf-8") + nonce + ciphertext, hashlib.sha256
    ).digest()
    if not hmac.compare_digest(tag, expected_tag):
        raise ValueError("Invalid secret signature")
    stream = _derive_keystream(master_key, context, nonce, len(ciphertext))
    plaintext = bytes(a ^ b for a, b in zip(ciphertext, stream))
    return plaintext.decode("utf-8")


def check_totp_attempts(key: str) -> None:
    entry = _totp_failures.get(key)
    if not entry:
        return
    _, locked_until = entry
    now = time.monotonic()
    if now < locked_until:
        retry_after = int(locked_until - now) + 1
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"Too many failed 2FA attempts. Try again in {retry_after}s.",
            headers={"Retry-After": str(retry_after)},
        )


def record_totp_failure(key: str) -> None:
    attempts, _ = _totp_failures.get(key, (0, 0.0))
    attempts += 1
    locked_until = 0.0
    if attempts >= MAX_TOTP_ATTEMPTS:
        exponent = attempts - MAX_TOTP_ATTEMPTS
        lockout = min(BASE_LOCKOUT_SECONDS * (2**exponent), MAX_LOCKOUT_SECONDS)
        locked_until = time.monotonic() + lockout
    _totp_failures[key] = (attempts, locked_until)


def clear_totp_failures(key: str) -> None:
    _totp_failures.pop(key, None)
