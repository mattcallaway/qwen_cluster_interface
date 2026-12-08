import hashlib
import hmac
import os
import secrets
import time
from datetime import datetime, timezone
from typing import Dict, List, Optional, Tuple
import threading
from fastapi import Request, HTTPException, status
from app.config import settings
from app.database import get_db_connection

_BEARER_FAIL_LOCK = threading.Lock()
_BEARER_FAILURES: Dict[str, List[float]] = {}
BEARER_RATE_LIMIT_WINDOW_SEC: float = 300.0
BEARER_RATE_LIMIT_MAX_FAILURES: int = 15


def reset_bearer_rate_limits() -> None:
    """Clear in-memory failed Bearer authentication counters (used in tests)."""
    with _BEARER_FAIL_LOCK:
        _BEARER_FAILURES.clear()


def _client_rate_key(request: Optional[Request]) -> str:
    if request is not None and getattr(request, "client", None) and request.client.host:
        return str(request.client.host)
    return "local"


def verify_bearer_token(
    request: Optional[Request],
    raw_token: str,
    *,
    recognize_worker_tokens: bool = True,
) -> Tuple[Optional[str], bool]:
    """Verify a Bearer token in constant time with per-IP brute-force throttling.

    Returns `(principal, is_rate_limited)`:
    - `(username_or_node_principal, False)` on valid session, admin, or active worker token
    - `(None, True)` when the caller IP has exceeded BEARER_RATE_LIMIT_MAX_FAILURES
    - `(None, False)` on invalid/disabled token
    """
    tok = (raw_token or "").strip()
    if not tok:
        return None, False

    now = time.monotonic()
    ip_key = _client_rate_key(request)
    with _BEARER_FAIL_LOCK:
        recent = [t for t in _BEARER_FAILURES.get(ip_key, []) if now - t < BEARER_RATE_LIMIT_WINDOW_SEC]
        _BEARER_FAILURES[ip_key] = recent
        if len(recent) >= BEARER_RATE_LIMIT_MAX_FAILURES:
            return None, True

    # 1. Signed session token
    session_u = verify_session_token(tok)
    if session_u:
        return session_u, False

    # 2. Constant-time admin credential check (configured env secret or rotated DB hash)
    cfg_pw = settings.admin_password or ""
    if cfg_pw and hmac.compare_digest(tok.encode("utf-8"), cfg_pw.encode("utf-8")):
        return "admin", False

    # 3. Active, enabled worker token recognition (returned as 'node:<id>' so callers enforce 403 scope)
    if recognize_worker_tokens:
        tok_hash = hashlib.sha256(tok.encode("utf-8")).hexdigest()
        conn = get_db_connection()
        try:
            row = conn.execute(
                """SELECT t.node_id
                   FROM worker_auth_tokens t
                   LEFT JOIN infrastructure_nodes n ON n.id = t.node_id
                   WHERE t.token_hash = ? AND t.revoked = 0
                     AND COALESCE(n.is_enabled, 1) != 0
                     AND t.node_id != 'node-d35568f5'""",
                (tok_hash,),
            ).fetchone()
            if row:
                return f"node:{row['node_id']}", False
        finally:
            conn.close()

    with _BEARER_FAIL_LOCK:
        bucket = [t for t in _BEARER_FAILURES.get(ip_key, []) if now - t < BEARER_RATE_LIMIT_WINDOW_SEC]
        bucket.append(now)
        _BEARER_FAILURES[ip_key] = bucket

    return None, False

def hash_password(password: str) -> str:
    """Hash a password using PBKDF2 with SHA-256 and a random salt."""
    salt = secrets.token_hex(16)
    key = hashlib.pbkdf2_hmac(
        'sha256',
        password.encode('utf-8'),
        salt.encode('utf-8'),
        100_000
    )
    return f"{salt}${key.hex()}"

def verify_password(stored_hash: str, password: str) -> bool:
    """Verify password against stored salt$key."""
    try:
        salt, key_hex = stored_hash.split('$')
        computed_key = hashlib.pbkdf2_hmac(
            'sha256',
            password.encode('utf-8'),
            salt.encode('utf-8'),
            100_000
        )
        return hmac.compare_digest(computed_key.hex(), key_hex)
    except Exception:
        return False

def ensure_default_admin():
    """Ensure at least one admin user exists and password reflects configured admin_password."""
    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        cursor.execute("SELECT id, password_hash FROM users WHERE username = 'admin'")
        row = cursor.fetchone()
        if not row:
            pw_hash = hash_password(settings.admin_password)
            now = datetime.now(timezone.utc).isoformat()
            cursor.execute(
                "INSERT INTO users (username, password_hash, created_at) VALUES (?, ?, ?)",
                ('admin', pw_hash, now)
            )
            conn.commit()
        else:
            # If configured admin_password doesn't match current hash, update it
            if not verify_password(row["password_hash"], settings.admin_password):
                pw_hash = hash_password(settings.admin_password)
                cursor.execute(
                    "UPDATE users SET password_hash = ? WHERE username = 'admin'",
                    (pw_hash,)
                )
                conn.commit()
    finally:
        conn.close()

def create_session_token(username: str) -> str:
    """Create a signed, time-limited session token."""
    timestamp = str(int(time.time()))
    payload = f"{username}:{timestamp}"
    sig = hmac.new(
        settings.secret_key.encode('utf-8'),
        payload.encode('utf-8'),
        hashlib.sha256
    ).hexdigest()
    return f"{payload}:{sig}"

def verify_session_token(token: Optional[str]) -> Optional[str]:
    """Verify signed session token. Returns username if valid, None otherwise."""
    if not token or ":" not in token:
        return None
    parts = token.split(":")
    if len(parts) != 3:
        return None
    username, ts_str, sig = parts
    try:
        ts = int(ts_str)
        # Check expiration
        max_age = settings.session_expire_hours * 3600
        if time.time() - ts > max_age:
            return None
        payload = f"{username}:{ts_str}"
        expected_sig = hmac.new(
            settings.secret_key.encode('utf-8'),
            payload.encode('utf-8'),
            hashlib.sha256
        ).hexdigest()
        if hmac.compare_digest(sig, expected_sig):
            return username
    except Exception:
        return None
    return None

def get_csrf_token(request: Request) -> str:
    """Generate or retrieve a CSRF token for the session."""
    session = request.cookies.get("qc_session")
    if not session:
        return ""
    # Deterministic CSRF token derived from session + secret
    return hmac.new(
        settings.secret_key.encode('utf-8'),
        f"csrf:{session}".encode('utf-8'),
        hashlib.sha256
    ).hexdigest()[:32]

def verify_csrf(request: Request, submitted_token: Optional[str]) -> bool:
    """Verify submitted CSRF token against expected session token."""
    expected = get_csrf_token(request)
    if not expected or not submitted_token:
        return False
    return hmac.compare_digest(expected, submitted_token)

def get_current_user(request: Request) -> Optional[str]:
    """Extract and verify authenticated user from request cookie."""
    token = request.cookies.get("qc_session")
    return verify_session_token(token)
