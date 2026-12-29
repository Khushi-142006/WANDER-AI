"""
Persistent SQLite authentication, session management, and preferred starting-location
store for WANDER-AI.

Security & privacy properties:
- Uses `hashlib.scrypt` with unique per-user random salt and `hmac.compare_digest`.
- Issues HMAC-SHA256 signed bearer tokens whose SHA-256 hash is tracked in SQLite
  `sessions` so logouts and expirations are enforced server-side.
- Stores the user's preferred starting locality cleanly across sessions and logins.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
import hashlib
import hmac
import os
from pathlib import Path
import secrets
import sqlite3
import threading
from typing import Any, Optional
import uuid

DEFAULT_DB_PATH = Path(__file__).resolve().parents[1] / "data" / "wander_ai.db"
SESSION_TTL_DAYS = 14


def _get_auth_secret() -> str:
    env_secret = (os.getenv("AUTH_SECRET_KEY") or "").strip()
    if env_secret:
        return env_secret
    # Process-local fallback for isolated test runs when no .env secret is loaded
    return _PROCESS_FALLBACK_SECRET


_PROCESS_FALLBACK_SECRET = secrets.token_hex(32)


def _hash_password(password: str, salt_hex: Optional[str] = None) -> str:
    salt = bytes.fromhex(salt_hex) if salt_hex else secrets.token_bytes(16)
    derived = hashlib.scrypt(
        password.encode("utf-8"),
        salt=salt,
        n=2**14,
        r=8,
        p=1,
        dklen=32,
    )
    return f"scrypt${salt.hex()}${derived.hex()}"


def _verify_password(password: str, stored_hash: str) -> bool:
    parts = stored_hash.split("$")
    if len(parts) != 3 or parts[0] != "scrypt":
        return False
    _, salt_hex, expected_hex = parts
    try:
        candidate = _hash_password(password, salt_hex=salt_hex)
    except ValueError:
        return False
    return hmac.compare_digest(candidate, f"scrypt${salt_hex}${expected_hex}")


def _hash_token(raw_token: str) -> str:
    secret_key = _get_auth_secret().encode("utf-8")
    return hmac.new(secret_key, raw_token.encode("utf-8"), hashlib.sha256).hexdigest()


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


class AuthDatabase:
    """Thread-safe SQLite repository for users, sessions, and persistent starting origin."""

    def __init__(self, db_path: Path = DEFAULT_DB_PATH) -> None:
        self.db_path = db_path
        self._lock = threading.RLock()
        self._init_schema()

    def _connect(self) -> sqlite3.Connection:
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(str(self.db_path), check_same_thread=False)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_schema(self) -> None:
        with self._lock, self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS users (
                    id TEXT PRIMARY KEY,
                    email TEXT UNIQUE NOT NULL,
                    full_name TEXT NOT NULL,
                    password_hash TEXT NOT NULL,
                    preferred_origin_label TEXT,
                    preferred_origin_lat REAL,
                    preferred_origin_lon REAL,
                    preferred_origin_verified INTEGER DEFAULT 0,
                    preferred_origin_source TEXT,
                    onboarding_completed INTEGER DEFAULT 0,
                    crowd_consent_status TEXT NOT NULL DEFAULT 'unset',
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                )
                """
            )
            cols = {
                row["name"]
                for row in conn.execute("PRAGMA table_info(users)").fetchall()
            }
            if "crowd_consent_status" not in cols:
                conn.execute(
                    "ALTER TABLE users ADD COLUMN crowd_consent_status TEXT NOT NULL DEFAULT 'unset'"
                )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS sessions (
                    token_hash TEXT PRIMARY KEY,
                    user_id TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    expires_at TEXT NOT NULL,
                    revoked INTEGER DEFAULT 0,
                    FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE
                )
                """
            )
            conn.commit()

    def _serialize_user(self, row: sqlite3.Row) -> dict[str, Any]:
        coords = None
        if (
            row["preferred_origin_lat"] is not None
            and row["preferred_origin_lon"] is not None
        ):
            coords = {
                "latitude": float(row["preferred_origin_lat"]),
                "longitude": float(row["preferred_origin_lon"]),
                "is_verified": bool(row["preferred_origin_verified"]),
            }
        return {
            "id": row["id"],
            "email": row["email"],
            "full_name": row["full_name"],
            "preferred_origin_label": row["preferred_origin_label"],
            "preferred_origin_coordinates": coords,
            "preferred_origin_source": row["preferred_origin_source"],
            "onboarding_completed": bool(row["onboarding_completed"]),
            "crowd_consent_status": row["crowd_consent_status"] if "crowd_consent_status" in row.keys() and row["crowd_consent_status"] else "unset",
            "created_at": row["created_at"],
            "updated_at": row["updated_at"],
        }

    def create_user(self, email: str, full_name: str, password: str) -> dict[str, Any]:
        clean_email = email.strip().lower()
        clean_name = full_name.strip()
        if not clean_email or "@" not in clean_email:
            raise ValueError("Please provide a valid email address.")
        if len(clean_name) < 2:
            raise ValueError("Full name must be at least 2 characters.")
        if len(password) < 8:
            raise ValueError("Password must be at least 8 characters long.")

        now_iso = _utc_now().isoformat()
        uid = f"USR-{uuid.uuid4().hex[:12]}"
        pw_hash = _hash_password(password)

        with self._lock, self._connect() as conn:
            existing = conn.execute(
                "SELECT id FROM users WHERE email = ?", (clean_email,)
            ).fetchone()
            if existing:
                raise KeyError("An account with this email already exists.")

            conn.execute(
                """
                INSERT INTO users (
                    id, email, full_name, password_hash, onboarding_completed, created_at, updated_at
                ) VALUES (?, ?, ?, ?, 0, ?, ?)
                """,
                (uid, clean_email, clean_name, pw_hash, now_iso, now_iso),
            )
            conn.commit()
            row = conn.execute("SELECT * FROM users WHERE id = ?", (uid,)).fetchone()
            assert row is not None
            return self._serialize_user(row)

    def authenticate_user(self, email: str, password: str) -> dict[str, Any]:
        clean_email = email.strip().lower()
        with self._lock, self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM users WHERE email = ?", (clean_email,)
            ).fetchone()
            if row is None or not _verify_password(password, row["password_hash"]):
                raise PermissionError("Invalid email or password.")
            return self._serialize_user(row)

    def create_session(self, user_id: str) -> str:
        raw_token = f"wai_{secrets.token_urlsafe(32)}"
        token_h = _hash_token(raw_token)
        now = _utc_now()
        exp = now + timedelta(days=SESSION_TTL_DAYS)
        with self._lock, self._connect() as conn:
            conn.execute(
                """
                INSERT INTO sessions (token_hash, user_id, created_at, expires_at, revoked)
                VALUES (?, ?, ?, ?, 0)
                """,
                (token_h, user_id, now.isoformat(), exp.isoformat()),
            )
            conn.commit()
        return raw_token

    def get_user_by_token(self, raw_token: str) -> Optional[dict[str, Any]]:
        if not raw_token:
            return None
        token_h = _hash_token(raw_token)
        now = _utc_now()
        with self._lock, self._connect() as conn:
            row = conn.execute(
                """
                SELECT s.expires_at, s.revoked, u.*
                FROM sessions s
                JOIN users u ON u.id = s.user_id
                WHERE s.token_hash = ?
                """,
                (token_h,),
            ).fetchone()
            if row is None or row["revoked"]:
                return None
            try:
                exp_dt = datetime.fromisoformat(row["expires_at"])
                if exp_dt.tzinfo is None:
                    exp_dt = exp_dt.replace(tzinfo=timezone.utc)
                if exp_dt <= now:
                    return None
            except ValueError:
                return None
            return self._serialize_user(row)

    def revoke_session(self, raw_token: str) -> bool:
        if not raw_token:
            return False
        token_h = _hash_token(raw_token)
        with self._lock, self._connect() as conn:
            cur = conn.execute(
                "UPDATE sessions SET revoked = 1 WHERE token_hash = ?",
                (token_h,),
            )
            conn.commit()
            return cur.rowcount > 0

    def update_user_location(
        self,
        user_id: str,
        origin_label: Optional[str],
        latitude: Optional[float],
        longitude: Optional[float],
        is_verified: bool,
        source: str,
        onboarding_completed: bool = True,
    ) -> dict[str, Any]:
        now_iso = _utc_now().isoformat()
        clean_label = origin_label.strip() if origin_label and origin_label.strip() else None
        with self._lock, self._connect() as conn:
            conn.execute(
                """
                UPDATE users
                SET preferred_origin_label = ?,
                    preferred_origin_lat = ?,
                    preferred_origin_lon = ?,
                    preferred_origin_verified = ?,
                    preferred_origin_source = ?,
                    onboarding_completed = ?,
                    updated_at = ?
                WHERE id = ?
                """,
                (
                    clean_label,
                    latitude,
                    longitude,
                    1 if is_verified else 0,
                    source,
                    1 if onboarding_completed else 0,
                    now_iso,
                    user_id,
                ),
            )
            conn.commit()
            row = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
            if row is None:
                raise KeyError("User not found.")
            return self._serialize_user(row)

    def update_crowd_consent(
        self,
        user_id: str,
        status: str,
    ) -> dict[str, Any]:
        if status not in ("unset", "accepted", "declined"):
            raise ValueError("Invalid crowd consent status.")
        now_iso = _utc_now().isoformat()
        with self._lock, self._connect() as conn:
            conn.execute(
                """
                UPDATE users
                SET crowd_consent_status = ?,
                    updated_at = ?
                WHERE id = ?
                """,
                (status, now_iso, user_id),
            )
            conn.commit()
            row = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
            if row is None:
                raise KeyError("User not found.")
            return self._serialize_user(row)


_DEFAULT_AUTH_DB: Optional[AuthDatabase] = None


def get_auth_db() -> AuthDatabase:
    global _DEFAULT_AUTH_DB
    if _DEFAULT_AUTH_DB is None:
        _DEFAULT_AUTH_DB = AuthDatabase()
    return _DEFAULT_AUTH_DB
