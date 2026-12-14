"""Accounts for hosted use (issue 154). Off unless JOBBOT_ACCOUNTS=1.

Self-hosted, the person at the keyboard owns every profile and a profile id is the access code.
Hosted, each account has an email, a password and at most one profile, and a session cookie
decides which profile a request may touch.

Nothing here is stored in the clear: the email is encrypted (with a keyed hash for lookup),
the password is a salted scrypt hash, and the session token is stored only as a hash.
"""

from __future__ import annotations

import hashlib
import hmac
import os
import re
import secrets
import uuid
from datetime import datetime, timedelta

from jobbot import store

COOKIE = "jobbot_session"
MIN_PASSWORD = 10
MAX_PASSWORD = 200
EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
SCRYPT = {"n": 2**14, "r": 8, "p": 1}


class AccountError(Exception):
    """A sign-up or sign-in the person can fix. The message is safe to show."""


def enabled() -> bool:
    return os.environ.get("JOBBOT_ACCOUNTS") == "1"


def session_days() -> int:
    return max(1, int(os.environ.get("JOBBOT_SESSION_DAYS", "30")))


def secure_cookie() -> bool:
    """Send the cookie over HTTPS only. On by default; JOBBOT_COOKIE_SECURE=0 for plain-HTTP testing."""
    return os.environ.get("JOBBOT_COOKIE_SECURE", "1") != "0"


def normal_email(email: str) -> str:
    value = (email or "").strip().lower()
    if len(value) > 254 or not EMAIL.match(value):
        raise AccountError("Enter a valid email address.")
    return value


def _email_hash(email: str) -> str:
    key = hashlib.sha256(b"jobbot-accounts:" + store._key()).digest()
    return hmac.new(key, email.encode("utf-8"), hashlib.sha256).hexdigest()


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.scrypt(password.encode("utf-8"), salt=salt, dklen=32, **SCRYPT)
    return f"scrypt${SCRYPT['n']}${SCRYPT['r']}${SCRYPT['p']}${salt.hex()}${digest.hex()}"


def check_password(password: str, stored: str) -> bool:
    try:
        kind, n, r, p, salt, digest = stored.split("$")
        if kind != "scrypt":
            return False
        given = hashlib.scrypt(
            password.encode("utf-8"), salt=bytes.fromhex(salt), n=int(n), r=int(r), p=int(p), dklen=len(digest) // 2
        )
    except (ValueError, TypeError):
        return False
    return hmac.compare_digest(given.hex(), digest)


# Compared against when the email is unknown, so a wrong email takes as long as a wrong password.
_DUMMY = hash_password(secrets.token_hex(8))


def _check_new_password(password: str) -> None:
    if len(password or "") < MIN_PASSWORD:
        raise AccountError(f"Use a password of at least {MIN_PASSWORD} characters.")
    if len(password) > MAX_PASSWORD:
        raise AccountError(f"Use a password of at most {MAX_PASSWORD} characters.")


def create(email: str, password: str, agreed: bool = False, adult: bool = False) -> dict:
    """A new account. The person must confirm they are 18 or older and agree to the current terms and
    privacy policy; the time and both document versions are stored with the account (issue 171)."""
    from jobbot import legal

    email = normal_email(email)
    _check_new_password(password)
    if not (agreed and adult):
        raise AccountError(f"Confirm you are {legal.MIN_AGE} or older and agree to the Terms and Privacy Policy.")
    account_id = uuid.uuid4().hex
    with store.connect() as connection:
        taken = connection.execute("SELECT 1 FROM accounts WHERE email_hash = ?", (_email_hash(email),)).fetchone()
        if taken:
            raise AccountError("That email already has an account. Sign in instead.")
        stamp = store.now_stamp()
        connection.execute(
            """
            INSERT INTO accounts (id, email_hash, email_cipher, password_hash, profile_id, created_at,
                                  agreed_at, terms_version, privacy_version, adult_confirmed)
            VALUES (?, ?, ?, ?, NULL, ?, ?, ?, ?, 1)
            """,
            (
                account_id,
                _email_hash(email),
                store._dump({"email": email}),
                hash_password(password),
                stamp,
                stamp,
                legal.version("terms"),
                legal.version("privacy"),
            ),
        )
    return get(account_id)


def authenticate(email: str, password: str) -> dict:
    """The account for this email and password. One message for every failure."""
    failure = AccountError("Email or password is wrong.")
    try:
        email = normal_email(email)
    except AccountError:
        check_password(password or "", _DUMMY)
        raise failure from None
    with store.connect() as connection:
        row = connection.execute("SELECT id, password_hash FROM accounts WHERE email_hash = ?", (_email_hash(email),)).fetchone()
    if row is None:
        check_password(password or "", _DUMMY)
        raise failure
    if not check_password(password or "", row["password_hash"]):
        raise failure
    return get(row["id"])


def get(account_id: str) -> dict | None:
    with store.connect() as connection:
        row = connection.execute("SELECT * FROM accounts WHERE id = ?", (account_id,)).fetchone()
    if row is None:
        return None
    return {
        "id": row["id"],
        "email": store._load(row["email_cipher"])["email"],
        "profile_id": row["profile_id"],
        "created_at": row["created_at"],
        "agreed_at": row["agreed_at"],
        "terms_version": row["terms_version"],
        "privacy_version": row["privacy_version"],
    }


def password_ok(account_id: str, password: str) -> bool:
    with store.connect() as connection:
        row = connection.execute("SELECT password_hash FROM accounts WHERE id = ?", (account_id,)).fetchone()
    return row is not None and check_password(password or "", row["password_hash"])


def link_profile(account_id: str, profile_id: str | None) -> None:
    with store.connect() as connection:
        connection.execute("UPDATE accounts SET profile_id = ? WHERE id = ?", (profile_id, account_id))


def account_for_profile(profile_id: str) -> str | None:
    with store.connect() as connection:
        row = connection.execute("SELECT id FROM accounts WHERE profile_id = ?", (profile_id,)).fetchone()
    return row["id"] if row else None


def _token_hash(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def _now() -> datetime:
    return datetime.now().astimezone()


def start_session(account_id: str) -> str:
    token = secrets.token_urlsafe(32)
    now = _now()
    with store.connect() as connection:
        connection.execute("DELETE FROM sessions WHERE expires_at < ?", (now.isoformat(timespec="seconds"),))
        connection.execute(
            "INSERT INTO sessions (token_hash, account_id, created_at, expires_at) VALUES (?, ?, ?, ?)",
            (
                _token_hash(token),
                account_id,
                now.isoformat(timespec="seconds"),
                (now + timedelta(days=session_days())).isoformat(timespec="seconds"),
            ),
        )
    return token


def session_account(token: str | None) -> dict | None:
    if not token:
        return None
    with store.connect() as connection:
        row = connection.execute("SELECT account_id, expires_at FROM sessions WHERE token_hash = ?", (_token_hash(token),)).fetchone()
    if row is None or datetime.fromisoformat(row["expires_at"]) < _now():
        return None
    return get(row["account_id"])


def end_session(token: str | None) -> None:
    if token:
        with store.connect() as connection:
            connection.execute("DELETE FROM sessions WHERE token_hash = ?", (_token_hash(token),))


def delete(account_id: str) -> None:
    """The account, every session, and the profile with everything stored under it."""
    found = get(account_id)
    if found and found["profile_id"]:
        store.delete_profile(found["profile_id"])
    with store.connect() as connection:
        connection.execute("DELETE FROM sessions WHERE account_id = ?", (account_id,))
        connection.execute("DELETE FROM accounts WHERE id = ?", (account_id,))
