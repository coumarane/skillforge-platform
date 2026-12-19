"""Encrypt one-time invitation tokens for the outbox. Never log plaintext or ciphertext."""

from __future__ import annotations

import base64
import hashlib

from cryptography.fernet import Fernet, InvalidToken

from skillforge.config import get_settings
from skillforge.errors import Unavailable


def _fernet() -> Fernet:
    secret = get_settings().session_secret or get_settings().mail_key
    if not secret:
        raise Unavailable("mail encryption key is not configured")
    digest = hashlib.sha256(secret.encode("utf-8")).digest()
    return Fernet(base64.urlsafe_b64encode(digest))


def encrypt_token(token: str) -> str:
    return _fernet().encrypt(token.encode("utf-8")).decode("ascii")


def decrypt_token(payload: str) -> str:
    try:
        return _fernet().decrypt(payload.encode("ascii")).decode("utf-8")
    except InvalidToken as error:
        raise Unavailable("invitation mail payload could not be decrypted") from error
