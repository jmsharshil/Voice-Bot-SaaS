"""
WhatsApp Secret Encryption Utility
===================================
Provides authenticated symmetric encryption at rest (Fernet: AES-128-CBC + HMAC-SHA256)
for sensitive Meta credentials such as App Secrets.

Security properties:
- Master key is loaded exclusively from the `WHATSAPP_ENCRYPTION_KEY` environment variable
  (or Django setting `WHATSAPP_ENCRYPTION_KEY`), kept completely separate from both the
  database and source code.
- Supports standard 32-byte URL-safe base64 Fernet keys directly, as well as comma-separated
  keys via MultiFernet for zero-downtime key rotation (first key encrypts; all keys decrypt).
- Plaintext values are never stored in the database or written to logs.
"""

import base64
import hashlib
import os
from cryptography.fernet import Fernet, MultiFernet, InvalidToken
from django.conf import settings

ENCRYPTED_PREFIX = "enc::v1::"


class SecretEncryptionError(Exception):
    """Raised when encryption/decryption fails due to missing key or invalid ciphertext."""


def _normalize_single_fernet_key(raw_key: str) -> bytes:
    """
    Accepts either:
      1. A standard Fernet key (44-char URL-safe base64 decoding to 32 bytes), OR
      2. A custom passphrase (>= 16 chars), deterministically derived to 32 bytes via SHA-256.
    """
    cleaned = str(raw_key or "").strip()
    if not cleaned:
        raise SecretEncryptionError("Empty encryption key segment.")

    # Try as native Fernet key first
    try:
        key_bytes = cleaned.encode("utf-8")
        Fernet(key_bytes)
        return key_bytes
    except Exception:
        pass

    # Allow strong custom passphrase fallback (>= 16 chars)
    if len(cleaned) < 16:
        raise SecretEncryptionError(
            "WHATSAPP_ENCRYPTION_KEY is too short. Generate a valid Fernet key using: "
            "python -c \"from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())\""
        )
    digest = hashlib.sha256(cleaned.encode("utf-8")).digest()
    return base64.urlsafe_b64encode(digest)


def _get_cipher() -> MultiFernet:
    """
    Builds a MultiFernet instance from WHATSAPP_ENCRYPTION_KEY.
    Supports comma-separated keys for seamless key rotation.
    """
    raw_env = (
        os.getenv("WHATSAPP_ENCRYPTION_KEY")
        or getattr(settings, "WHATSAPP_ENCRYPTION_KEY", "")
        or ""
    ).strip()

    if not raw_env:
        raise SecretEncryptionError(
            "WHATSAPP_ENCRYPTION_KEY is not configured in server environment variables "
            "(.env or Azure App Settings). Generate a Fernet key and set WHATSAPP_ENCRYPTION_KEY "
            "before storing or using an encrypted Meta App Secret."
        )

    parts = [p.strip() for p in raw_env.split(",") if p.strip()]
    fernets = [Fernet(_normalize_single_fernet_key(part)) for part in parts]
    return MultiFernet(fernets)


def is_encrypted_value(value: str) -> bool:
    """Returns True if the stored string is already encrypted with our versioned prefix."""
    return isinstance(value, str) and value.startswith(ENCRYPTED_PREFIX)


def encrypt_secret(plaintext: str) -> str:
    """
    Encrypts a plaintext secret string into a versioned Fernet token string.
    Returns '' for empty input. Already-encrypted values are returned unchanged.
    """
    if not plaintext:
        return ""
    cleaned = str(plaintext).strip()
    if not cleaned:
        return ""
    if is_encrypted_value(cleaned):
        return cleaned

    cipher = _get_cipher()
    token = cipher.encrypt(cleaned.encode("utf-8")).decode("utf-8")
    return f"{ENCRYPTED_PREFIX}{token}"


def decrypt_secret(stored_value: str) -> str:
    """
    Decrypts an encrypted secret string strictly in memory.
    Returns '' for empty input. Raises SecretEncryptionError if key is missing or mismatched.
    """
    if not stored_value:
        return ""
    cleaned = str(stored_value).strip()
    if not cleaned:
        return ""

    if not is_encrypted_value(cleaned):
        # Legacy/unencrypted safety fallback (should not occur once save() encrypts)
        return cleaned

    token_str = cleaned[len(ENCRYPTED_PREFIX):]
    cipher = _get_cipher()
    try:
        return cipher.decrypt(token_str.encode("utf-8")).decode("utf-8")
    except InvalidToken as exc:
        raise SecretEncryptionError(
            "Failed to decrypt Meta App Secret. Verify that WHATSAPP_ENCRYPTION_KEY matches "
            "the key used when the secret was saved (or re-save the App Secret in Django Admin)."
        ) from exc
