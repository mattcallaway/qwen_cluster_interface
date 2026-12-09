"""Authenticated at-rest encryption for database-stored backend API keys and worker tokens."""
from __future__ import annotations

import base64
import hashlib
import sqlite3
from typing import Dict, Optional

from cryptography.fernet import Fernet, InvalidToken

from app.config import settings

ENC_PREFIX = "enc:v1:"
_PBKDF2_SALT = b"qwen-collective-at-rest-secret-v1"
_FERNET_CACHE: Dict[str, Fernet] = {}


def _get_fernet(secret_override: Optional[str] = None) -> Fernet:
    raw_secret = (secret_override if secret_override is not None else settings.secret_key) or ""
    if not raw_secret:
        raise ValueError("settings.secret_key must be non-empty for at-rest secret encryption.")
    cached = _FERNET_CACHE.get(raw_secret)
    if cached is not None:
        return cached
    dk = hashlib.pbkdf2_hmac("sha256", raw_secret.encode("utf-8"), _PBKDF2_SALT, 100_000, dklen=32)
    fernet = Fernet(base64.urlsafe_b64encode(dk))
    if len(_FERNET_CACHE) > 16:
        _FERNET_CACHE.clear()
    _FERNET_CACHE[raw_secret] = fernet
    return fernet


def is_encrypted_at_rest(value: Optional[str]) -> bool:
    return isinstance(value, str) and value.startswith(ENC_PREFIX)


def encrypt_secret_at_rest(plaintext: Optional[str], *, secret_override: Optional[str] = None) -> Optional[str]:
    """Encrypt a non-empty secret string with authenticated Fernet (`enc:v1:...`)."""
    if plaintext is None:
        return None
    clean = str(plaintext)
    if not clean:
        return clean
    if clean.startswith(ENC_PREFIX):
        return clean
    token = _get_fernet(secret_override).encrypt(clean.encode("utf-8")).decode("ascii")
    return f"{ENC_PREFIX}{token}"


def decrypt_secret_at_rest(stored: Optional[str], *, secret_override: Optional[str] = None) -> Optional[str]:
    """Decrypt an `enc:v1:...` ciphertext, transparently returning legacy plaintext values unchanged."""
    if stored is None:
        return None
    val = str(stored)
    if not val or not val.startswith(ENC_PREFIX):
        return val
    token_bytes = val[len(ENC_PREFIX) :].encode("ascii")
    try:
        return _get_fernet(secret_override).decrypt(token_bytes).decode("utf-8")
    except InvalidToken as exc:
        raise ValueError("Unable to decrypt at-rest database secret with current QC_SECRET_KEY.") from exc


def migrate_plaintext_db_secrets(conn: sqlite3.Connection) -> int:
    """Upgrade any legacy plaintext `inference_backends.api_key` and `vps_nodes.auth_token` rows in place."""
    upgraded = 0
    tables_cols = (
        ("inference_backends", "id", "api_key"),
        ("vps_nodes", "id", "auth_token"),
    )
    existing_tables = {
        r[0]
        for r in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'").fetchall()
    }
    for table, pk_col, secret_col in tables_cols:
        if table not in existing_tables:
            continue
        rows = conn.execute(
            f"SELECT {pk_col}, {secret_col} FROM {table} WHERE {secret_col} IS NOT NULL AND {secret_col} != ''"
        ).fetchall()
        for row in rows:
            pk_val = row[0]
            raw_val = str(row[1])
            if not raw_val.startswith(ENC_PREFIX):
                enc_val = encrypt_secret_at_rest(raw_val)
                conn.execute(
                    f"UPDATE {table} SET {secret_col} = ? WHERE {pk_col} = ?",
                    (enc_val, pk_val),
                )
                upgraded += 1
    if upgraded:
        conn.commit()
    return upgraded
