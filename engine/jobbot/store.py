"""Encrypted SQLite storage. The Fernet key never goes in git."""

from __future__ import annotations

import hashlib
import hmac
import json
import os
import sqlite3
import uuid
from contextlib import contextmanager
from datetime import date, datetime, timedelta
from typing import Iterator

from cryptography.fernet import Fernet

from jobbot.paths import data_dir

SCHEMA = """
CREATE TABLE IF NOT EXISTS profiles (
  id TEXT PRIMARY KEY,
  tier TEXT NOT NULL,
  ciphertext BLOB NOT NULL,
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS documents (
  id TEXT PRIMARY KEY,
  profile_id TEXT NOT NULL,
  job_key TEXT NOT NULL,
  ciphertext BLOB NOT NULL,
  created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS matches (
  id TEXT PRIMARY KEY,
  profile_id TEXT NOT NULL,
  period TEXT NOT NULL,
  company TEXT,
  title TEXT,
  status TEXT NOT NULL,
  score REAL,
  created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS applications (
  id TEXT PRIMARY KEY,
  profile_id TEXT NOT NULL,
  period TEXT NOT NULL,
  company TEXT,
  title TEXT,
  url TEXT,
  location TEXT,
  status TEXT NOT NULL,
  score REAL,
  reason TEXT,
  document_id TEXT,
  confirmation_note TEXT,
  email_path TEXT,
  submitted_at TEXT,
  created_at TEXT NOT NULL,
  email_sent_at TEXT,
  email_error TEXT
);
CREATE TABLE IF NOT EXISTS usage (
  profile_id TEXT NOT NULL,
  day TEXT NOT NULL,
  count INTEGER NOT NULL,
  PRIMARY KEY (profile_id, day)
);
CREATE TABLE IF NOT EXISTS ask_usage (
  profile_id TEXT NOT NULL,
  day TEXT NOT NULL,
  count INTEGER NOT NULL,
  PRIMARY KEY (profile_id, day)
);
CREATE TABLE IF NOT EXISTS tier_history (
  profile_id TEXT NOT NULL,
  tier TEXT NOT NULL,
  period TEXT NOT NULL,
  changed_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS payments (
  id TEXT PRIMARY KEY,
  profile_id TEXT NOT NULL,
  period TEXT NOT NULL,
  plan TEXT NOT NULL,
  amount TEXT NOT NULL,
  note BLOB,
  recorded_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS job_pool (
  id TEXT PRIMARY KEY,
  job_key TEXT NOT NULL UNIQUE,
  job_json TEXT NOT NULL,
  added_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS signups (
  client_hash TEXT NOT NULL,
  day TEXT NOT NULL,
  count INTEGER NOT NULL,
  PRIMARY KEY (client_hash, day)
);
CREATE TABLE IF NOT EXISTS accounts (
  id TEXT PRIMARY KEY,
  email_hash TEXT NOT NULL UNIQUE,
  email_cipher BLOB NOT NULL,
  password_hash TEXT NOT NULL,
  profile_id TEXT,
  created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS sessions (
  token_hash TEXT PRIMARY KEY,
  account_id TEXT NOT NULL,
  created_at TEXT NOT NULL,
  expires_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS stripe_events (
  id TEXT PRIMARY KEY,
  received_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS stripe_subscriptions (
  subscription_id TEXT PRIMARY KEY,
  profile_id TEXT NOT NULL,
  plan TEXT NOT NULL,
  status TEXT NOT NULL,
  updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS refunds (
  profile_id TEXT NOT NULL,
  period TEXT NOT NULL,
  note TEXT,
  updated_at TEXT NOT NULL,
  PRIMARY KEY (profile_id, period)
);
"""


def now_stamp() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def current_period() -> str:
    return datetime.now().astimezone().strftime("%Y-%m")


def today() -> str:
    return datetime.now().astimezone().strftime("%Y-%m-%d")


def _key() -> bytes:
    env = os.environ.get("JOBBOT_DATA_KEY")
    if env:
        return env.encode("utf-8")
    path = data_dir() / ".key"
    if not path.exists():
        path.write_bytes(Fernet.generate_key())
    return path.read_bytes().strip()


def _fernet() -> Fernet:
    return Fernet(_key())


def _dump(payload: dict) -> bytes:
    return _fernet().encrypt(json.dumps(payload).encode("utf-8"))


def _load(blob: bytes) -> dict:
    return json.loads(_fernet().decrypt(blob).decode("utf-8"))


# Columns added after v1 databases were created. CREATE TABLE IF NOT EXISTS does not add them.
MIGRATIONS = {
    "applications": (("email_sent_at", "TEXT"), ("email_error", "TEXT")),
    "stripe_subscriptions": (("customer_id", "TEXT"),),
    "accounts": (("agreed_at", "TEXT"), ("terms_version", "TEXT"), ("privacy_version", "TEXT"), ("adult_confirmed", "INTEGER")),
}


def _migrate(connection: sqlite3.Connection) -> None:
    for table, columns in MIGRATIONS.items():
        present = {row["name"] for row in connection.execute(f"PRAGMA table_info({table})")}
        for name, kind in columns:
            if name not in present:
                connection.execute(f"ALTER TABLE {table} ADD COLUMN {name} {kind}")
    connection.commit()


@contextmanager
def connect() -> Iterator[sqlite3.Connection]:
    """Open the store, commit on success, roll back on error, and always close."""
    connection = sqlite3.connect(data_dir() / "jobbot.sqlite")
    try:
        connection.row_factory = sqlite3.Row
        connection.executescript(SCHEMA)
        _migrate(connection)
        yield connection
        connection.commit()
    except BaseException:
        connection.rollback()
        raise
    finally:
        connection.close()


def _record_tier(connection: sqlite3.Connection, profile_id: str, tier: str) -> None:
    """Keep each tier a profile holds with its month, so a past month is judged by that month's plan."""
    connection.execute(
        "INSERT INTO tier_history (profile_id, tier, period, changed_at) VALUES (?, ?, ?, ?)",
        (profile_id, tier, current_period(), now_stamp()),
    )


def save_profile(profile: dict, tier: str) -> str:
    profile_id = str(uuid.uuid4())
    stamp = now_stamp()
    with connect() as connection:
        connection.execute(
            "INSERT INTO profiles (id, tier, ciphertext, created_at, updated_at) VALUES (?, ?, ?, ?, ?)",
            (profile_id, tier, _dump(profile), stamp, stamp),
        )
        _record_tier(connection, profile_id, tier)
    return profile_id


def get_profile(profile_id: str) -> dict | None:
    with connect() as connection:
        row = connection.execute("SELECT * FROM profiles WHERE id = ?", (profile_id,)).fetchone()
    if row is None:
        return None
    return {
        "id": row["id"],
        "tier": row["tier"],
        "profile": _load(row["ciphertext"]),
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
    }


def update_profile(profile_id: str, profile: dict) -> bool:
    with connect() as connection:
        cursor = connection.execute(
            "UPDATE profiles SET ciphertext = ?, updated_at = ? WHERE id = ?",
            (_dump(profile), now_stamp(), profile_id),
        )
        return cursor.rowcount == 1


def set_tier(profile_id: str, tier: str) -> bool:
    with connect() as connection:
        row = connection.execute("SELECT tier FROM profiles WHERE id = ?", (profile_id,)).fetchone()
        if row is None:
            return False
        connection.execute(
            "UPDATE profiles SET tier = ?, updated_at = ? WHERE id = ?",
            (tier, now_stamp(), profile_id),
        )
        if row["tier"] != tier:
            _record_tier(connection, profile_id, tier)
        return True


def tiers_during(profile_id: str, period: str) -> list[str]:
    """Every tier the profile held at some point in YYYY-MM, oldest first.

    A profile saved before tier history was kept has no rows, so its current tier stands in.
    A profile made after the month held no tier in it.
    """
    with connect() as connection:
        rows = connection.execute(
            "SELECT tier, period FROM tier_history WHERE profile_id = ? ORDER BY changed_at ASC, rowid ASC",
            (profile_id,),
        ).fetchall()
        if not rows:
            current = connection.execute("SELECT tier FROM profiles WHERE id = ?", (profile_id,)).fetchone()
            return [current["tier"]] if current else []
    before = [row["tier"] for row in rows if row["period"] < period]
    within = [row["tier"] for row in rows if row["period"] == period]
    return before[-1:] + within


def profile_ids() -> list[str]:
    with connect() as connection:
        rows = connection.execute("SELECT id FROM profiles ORDER BY created_at ASC, rowid ASC").fetchall()
    return [row["id"] for row in rows]


def record_payment(profile_id: str, period: str, plan: str, amount: str, note: str) -> dict:
    """A payment taken outside the app. Nothing here moves money."""
    payment_id = str(uuid.uuid4())
    stamp = now_stamp()
    with connect() as connection:
        connection.execute(
            "INSERT INTO payments (id, profile_id, period, plan, amount, note, recorded_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
            (payment_id, profile_id, period, plan, amount, _dump({"note": note}), stamp),
        )
    return {"id": payment_id, "period": period, "plan": plan, "amount": amount, "note": note, "recorded_at": stamp}


def payments_for(profile_id: str, period: str | None = None, with_notes: bool = False) -> list[dict]:
    sql = "SELECT id, period, plan, amount, note, recorded_at FROM payments WHERE profile_id = ?"
    args: tuple = (profile_id,)
    if period is not None:
        sql += " AND period = ?"
        args = (profile_id, period)
    with connect() as connection:
        rows = connection.execute(sql + " ORDER BY recorded_at ASC, rowid ASC", args).fetchall()
    payments = []
    for row in rows:
        item = {"id": row["id"], "period": row["period"], "plan": row["plan"], "amount": row["amount"], "recorded_at": row["recorded_at"]}
        if with_notes:
            item["note"] = _load(row["note"])["note"] if row["note"] else ""
        payments.append(item)
    return payments


def delete_profile(profile_id: str) -> bool:
    with connect() as connection:
        existed = connection.execute("SELECT 1 FROM profiles WHERE id = ?", (profile_id,)).fetchone()
        if existed is None:
            return False
        paths = [
            row["email_path"]
            for row in connection.execute(
                "SELECT email_path FROM applications WHERE profile_id = ? AND email_path IS NOT NULL", (profile_id,)
            )
        ]
        _remove_outbox_files(paths)
        for table in ("documents", "matches", "applications", "usage", "ask_usage", "tier_history", "payments", "stripe_subscriptions"):
            connection.execute(f"DELETE FROM {table} WHERE profile_id = ?", (profile_id,))
        connection.execute("DELETE FROM refunds WHERE profile_id = ?", (profile_id,))
        connection.execute("DELETE FROM profiles WHERE id = ?", (profile_id,))
    return True


def export_profile(profile_id: str) -> dict | None:
    """Everything stored for one profile, decrypted, for the person to keep. None if unknown."""
    found = get_profile(profile_id)
    if found is None:
        return None
    with connect() as connection:
        documents = []
        for row in connection.execute(
            "SELECT id, job_key, ciphertext, created_at FROM documents WHERE profile_id = ? ORDER BY created_at",
            (profile_id,),
        ):
            documents.append(
                {"id": row["id"], "job_key": row["job_key"], "created_at": row["created_at"], **_load(row["ciphertext"])}
            )

        def rows(sql: str) -> list[dict]:
            return [dict(row) for row in connection.execute(sql, (profile_id,))]

        matches = rows("SELECT * FROM matches WHERE profile_id = ? ORDER BY created_at")
        applications = rows("SELECT * FROM applications WHERE profile_id = ? ORDER BY created_at")
        usage = rows("SELECT day, count FROM usage WHERE profile_id = ? ORDER BY day")
        ask_usage = rows("SELECT day, count FROM ask_usage WHERE profile_id = ? ORDER BY day")
        refunds = rows("SELECT period, note, updated_at FROM refunds WHERE profile_id = ? ORDER BY period")
        tier_history = rows(
            "SELECT tier, period, changed_at FROM tier_history WHERE profile_id = ? ORDER BY changed_at, rowid"
        )
    for application in applications:
        application.pop("email_path", None)
    return {
        "exported_at": now_stamp(),
        "profile": found,
        "documents": documents,
        "matches": matches,
        "applications": applications,
        "usage": usage,
        "model_answer_usage": ask_usage,
        "refunds": refunds,
        "tier_history": tier_history,
        "payments": payments_for(profile_id, with_notes=True),
    }


def _remove_outbox_files(paths: list[str]) -> None:
    """Delete confirmation files for a profile. Only paths inside data/outbox are touched."""
    outbox = (data_dir() / "outbox").resolve()
    for relative in paths:
        target = (data_dir() / relative).resolve()
        if target.parent != outbox or not target.is_file():
            continue
        target.unlink()


def save_document(profile_id: str, job_key: str, payload: dict) -> str:
    document_id = str(uuid.uuid4())
    with connect() as connection:
        connection.execute(
            "INSERT INTO documents (id, profile_id, job_key, ciphertext, created_at) VALUES (?, ?, ?, ?, ?)",
            (document_id, profile_id, job_key, _dump(payload), now_stamp()),
        )
    return document_id


def get_document(document_id: str) -> dict | None:
    with connect() as connection:
        row = connection.execute("SELECT * FROM documents WHERE id = ?", (document_id,)).fetchone()
    if row is None:
        return None
    payload = _load(row["ciphertext"])
    payload["id"] = row["id"]
    payload["profile_id"] = row["profile_id"]
    payload["created_at"] = row["created_at"]
    return payload


def _resume_title(payload: dict) -> str:
    """Older rows did not store the job. The resume's second heading is '## {title} - ...'."""
    resume = ((payload.get("documents") or {}).get("resume_markdown")) or ""
    for line in resume.splitlines():
        if line.startswith("## "):
            return line[3:].split(" - ", 1)[0].strip()
    return ""


def list_documents(profile_id: str) -> list[dict]:
    """Packets saved for one profile, newest first. Only that profile's rows."""
    with connect() as connection:
        rows = connection.execute(
            "SELECT id, ciphertext, created_at FROM documents WHERE profile_id = ? ORDER BY created_at DESC",
            (profile_id,),
        ).fetchall()
    listed = []
    for row in rows:
        payload = _load(row["ciphertext"])
        job = payload.get("job") or {}
        decision = payload.get("decision") or {}
        listed.append(
            {
                "id": row["id"],
                "title": job.get("title") or _resume_title(payload),
                "company": job.get("company") or "",
                "decision": {
                    "status": decision.get("status"),
                    "score": decision.get("score"),
                    "reason": decision.get("reason") or "",
                },
                "created_at": row["created_at"],
            }
        )
    return listed


def find_cached(profile_id: str, job_key: str, profile_updated_at: str) -> dict | None:
    with connect() as connection:
        row = connection.execute(
            """
            SELECT * FROM documents
            WHERE profile_id = ? AND job_key = ? AND created_at >= ?
            ORDER BY created_at DESC LIMIT 1
            """,
            (profile_id, job_key, profile_updated_at),
        ).fetchone()
    if row is None:
        return None
    payload = _load(row["ciphertext"])
    payload["id"] = row["id"]
    payload["created_at"] = row["created_at"]
    return payload


def record_match(profile_id: str, period: str, job: dict, decision: dict) -> None:
    with connect() as connection:
        connection.execute(
            """
            INSERT INTO matches (id, profile_id, period, company, title, status, score, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                str(uuid.uuid4()),
                profile_id,
                period,
                job.get("company") or "",
                job.get("title") or "",
                decision["status"],
                decision["score"],
                now_stamp(),
            ),
        )


def qualifying_jobs(profile_id: str, period: str) -> int:
    with connect() as connection:
        row = connection.execute(
            """
            SELECT COUNT(DISTINCT lower(company) || '|' || lower(title)) AS n
            FROM matches
            WHERE profile_id = ? AND period = ? AND status IN ('to_apply', 'manual_review')
            """,
            (profile_id, period),
        ).fetchone()
    return int(row["n"])


def applied_count(profile_id: str, period: str) -> int:
    with connect() as connection:
        row = connection.execute(
            """
            SELECT COUNT(*) AS n FROM applications
            WHERE profile_id = ? AND period = ? AND status = 'applied'
            """,
            (profile_id, period),
        ).fetchone()
    return int(row["n"])


def operator_queue(period: str) -> dict:
    """Every premium row waiting for a person, across profiles. No packet text."""
    with connect() as connection:
        waiting = connection.execute(
            """
            SELECT id, profile_id, title, company, url, status, score, document_id, created_at
            FROM applications WHERE status = 'package_ready' ORDER BY created_at ASC, rowid ASC
            """
        ).fetchall()
        applied = connection.execute(
            "SELECT COUNT(*) AS n FROM applications WHERE period = ? AND status = 'applied'", (period,)
        ).fetchone()
    names: dict[str, str] = {}
    rows = []
    for row in waiting:
        profile_id = row["profile_id"]
        if profile_id not in names:
            found = get_profile(profile_id)
            names[profile_id] = ((found or {}).get("profile") or {}).get("identity", {}).get("full_name") or ""
        document = get_document(row["document_id"]) if row["document_id"] else None
        rows.append(
            {
                "id": row["id"],
                "profile_id": profile_id,
                "profile_name": names[profile_id],
                "title": row["title"] or "",
                "company": row["company"] or "",
                "url": row["url"] or "",
                "decision_status": ((document or {}).get("decision") or {}).get("status") or "",
                "score": row["score"],
                "document_id": row["document_id"] or "",
                "created_at": row["created_at"],
            }
        )
    return {"package_ready": rows, "applied_this_period": int(applied["n"])}


def premium_load(period: str) -> int:
    with connect() as connection:
        row = connection.execute(
            """
            SELECT COUNT(*) AS n FROM applications
            WHERE period = ? AND status IN ('package_ready', 'applied')
            """,
            (period,),
        ).fetchone()
    return int(row["n"])


def create_application(profile_id: str, period: str, job: dict, decision: dict, document_id: str) -> str:
    application_id = str(uuid.uuid4())
    with connect() as connection:
        connection.execute(
            """
            INSERT INTO applications (
              id, profile_id, period, company, title, url, location, status, score, reason,
              document_id, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, 'package_ready', ?, ?, ?, ?)
            """,
            (
                application_id,
                profile_id,
                period,
                job.get("company") or "",
                job.get("title") or "",
                job.get("url") or "",
                job.get("location") or "",
                decision.get("score"),
                decision.get("reason") or "",
                document_id,
                now_stamp(),
            ),
        )
    return application_id


def get_application(application_id: str) -> dict | None:
    with connect() as connection:
        row = connection.execute("SELECT * FROM applications WHERE id = ?", (application_id,)).fetchone()
    if row is None:
        return None
    return dict(row)


def list_applications(profile_id: str) -> list[dict]:
    with connect() as connection:
        rows = connection.execute(
            "SELECT * FROM applications WHERE profile_id = ? ORDER BY created_at DESC",
            (profile_id,),
        ).fetchall()
    return [dict(row) for row in rows]


def confirm_application(application_id: str, note: str, email_path: str) -> dict | None:
    stamp = now_stamp()
    with connect() as connection:
        cursor = connection.execute(
            """
            UPDATE applications
            SET status = 'applied', confirmation_note = ?, email_path = ?, submitted_at = ?
            WHERE id = ? AND status = 'package_ready'
            """,
            (note, email_path, stamp, application_id),
        )
        if cursor.rowcount != 1:
            return None
        row = connection.execute("SELECT * FROM applications WHERE id = ?", (application_id,)).fetchone()
    return dict(row) if row else None


def record_email(application_id: str, sent: bool, detail: str) -> dict | None:
    """Store the outcome of a send. A failure keeps any earlier sent time."""
    with connect() as connection:
        if sent:
            connection.execute(
                "UPDATE applications SET email_sent_at = ?, email_error = NULL WHERE id = ?",
                (now_stamp(), application_id),
            )
        else:
            connection.execute(
                "UPDATE applications SET email_error = ? WHERE id = ?",
                (detail, application_id),
            )
        row = connection.execute("SELECT * FROM applications WHERE id = ?", (application_id,)).fetchone()
    return dict(row) if row else None


def bump_usage(profile_id: str, day: str) -> int:
    with connect() as connection:
        connection.execute(
            """
            INSERT INTO usage (profile_id, day, count) VALUES (?, ?, 1)
            ON CONFLICT(profile_id, day) DO UPDATE SET count = count + 1
            """,
            (profile_id, day),
        )
        row = connection.execute(
            "SELECT count FROM usage WHERE profile_id = ? AND day = ?",
            (profile_id, day),
        ).fetchone()
    return int(row["count"])


def get_usage(profile_id: str, day: str) -> int:
    with connect() as connection:
        row = connection.execute(
            "SELECT count FROM usage WHERE profile_id = ? AND day = ?",
            (profile_id, day),
        ).fetchone()
    return int(row["count"]) if row else 0


def ready_check() -> str:
    """Open the database, write and read back inside a rolled-back transaction, and decrypt with the key."""
    blob = _dump({"ready": True})
    if _load(blob) != {"ready": True}:
        return "failed: key"
    connection = sqlite3.connect(data_dir() / "jobbot.sqlite")
    try:
        connection.executescript(SCHEMA)
        connection.execute("BEGIN")
        connection.execute("INSERT INTO stripe_events (id, received_at) VALUES ('ready-check', ?)", (now_stamp(),))
        found = connection.execute("SELECT 1 FROM stripe_events WHERE id = 'ready-check'").fetchone()
        connection.rollback()
        integrity = connection.execute("PRAGMA quick_check").fetchone()[0]
    finally:
        connection.close()
    if not found:
        return "failed: write"
    return "ok" if integrity == "ok" else f"failed: {integrity}"


def get_month_usage(profile_id: str, period: str) -> int:
    """Packets counted in one month (YYYY-MM)."""
    with connect() as connection:
        row = connection.execute(
            "SELECT COALESCE(SUM(count), 0) AS total FROM usage WHERE profile_id = ? AND day LIKE ?",
            (profile_id, f"{period}-%"),
        ).fetchone()
    return int(row["total"])


def bump_ask_usage(profile_id: str, day: str) -> int:
    """Count one model-worded answer. Separate from packet usage."""
    with connect() as connection:
        connection.execute(
            """
            INSERT INTO ask_usage (profile_id, day, count) VALUES (?, ?, 1)
            ON CONFLICT(profile_id, day) DO UPDATE SET count = count + 1
            """,
            (profile_id, day),
        )
        row = connection.execute(
            "SELECT count FROM ask_usage WHERE profile_id = ? AND day = ?",
            (profile_id, day),
        ).fetchone()
    return int(row["count"])


def get_ask_usage(profile_id: str, day: str) -> int:
    with connect() as connection:
        row = connection.execute(
            "SELECT count FROM ask_usage WHERE profile_id = ? AND day = ?",
            (profile_id, day),
        ).fetchone()
    return int(row["count"]) if row else 0


def add_pool_jobs(jobs: list[tuple[str, dict]]) -> tuple[int, int]:
    """Store operator-loaded postings by key. Returns (added, already there)."""
    added = 0
    stamp = now_stamp()
    with connect() as connection:
        for key, job in jobs:
            cursor = connection.execute(
                "INSERT OR IGNORE INTO job_pool (id, job_key, job_json, added_at) VALUES (?, ?, ?, ?)",
                (str(uuid.uuid4()), key, json.dumps(job), stamp),
            )
            added += cursor.rowcount
    return added, len(jobs) - added


def pool_jobs() -> list[dict]:
    with connect() as connection:
        rows = connection.execute("SELECT id, job_json, added_at FROM job_pool ORDER BY added_at, rowid").fetchall()
    return [{"id": row["id"], "job": json.loads(row["job_json"]), "added_at": row["added_at"]} for row in rows]


def delete_pool_job(job_id: str) -> bool:
    with connect() as connection:
        return connection.execute("DELETE FROM job_pool WHERE id = ?", (job_id,)).rowcount == 1


def queued_jobs(profile_id: str) -> list[dict]:
    """Title, company and URL of every application for a profile, any status."""
    with connect() as connection:
        rows = connection.execute(
            "SELECT title, company, url FROM applications WHERE profile_id = ?", (profile_id,)
        ).fetchall()
    return [dict(row) for row in rows]


SIGNUP_KEEP_DAYS = 7


def client_hash(address: str) -> str:
    """A keyed hash of a client address, so the address itself is never stored."""
    key = hashlib.sha256(b"jobbot-signups:" + _key()).digest()
    return hmac.new(key, address.encode("utf-8"), hashlib.sha256).hexdigest()[:32]


def get_signups(client: str, day: str) -> int:
    with connect() as connection:
        row = connection.execute(
            "SELECT count FROM signups WHERE client_hash = ? AND day = ?",
            (client, day),
        ).fetchone()
    return int(row["count"]) if row else 0


def bump_signups(client: str, day: str) -> int:
    """Count one new profile from a client, and drop counts older than SIGNUP_KEEP_DAYS."""
    oldest = (date.fromisoformat(day) - timedelta(days=SIGNUP_KEEP_DAYS)).isoformat()
    with connect() as connection:
        connection.execute("DELETE FROM signups WHERE day < ?", (oldest,))
        connection.execute(
            """
            INSERT INTO signups (client_hash, day, count) VALUES (?, ?, 1)
            ON CONFLICT(client_hash, day) DO UPDATE SET count = count + 1
            """,
            (client, day),
        )
        row = connection.execute(
            "SELECT count FROM signups WHERE client_hash = ? AND day = ?",
            (client, day),
        ).fetchone()
    return int(row["count"])


def mark_refund(profile_id: str, period: str, note: str) -> None:
    with connect() as connection:
        connection.execute(
            """
            INSERT INTO refunds (profile_id, period, note, updated_at) VALUES (?, ?, ?, ?)
            ON CONFLICT(profile_id, period) DO UPDATE SET note = excluded.note, updated_at = excluded.updated_at
            """,
            (profile_id, period, note, now_stamp()),
        )


def refund_note(profile_id: str, period: str) -> str | None:
    with connect() as connection:
        row = connection.execute(
            "SELECT note FROM refunds WHERE profile_id = ? AND period = ?",
            (profile_id, period),
        ).fetchone()
    return None if row is None else row["note"]
