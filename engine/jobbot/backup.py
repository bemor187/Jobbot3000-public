"""Back up and restore the data folder: the encrypted database, the outbox, and optionally the key."""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import sqlite3
from datetime import datetime
from pathlib import Path

from cryptography.fernet import Fernet, InvalidToken

from jobbot.paths import data_dir

DB_NAME = "jobbot.sqlite"
KEY_NAME = ".key"
MANIFEST = "manifest.json"


class BackupError(RuntimeError):
    """A backup or restore that can't go ahead, with a plain reason."""


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def _count_profiles(path: Path) -> int:
    connection = sqlite3.connect(path)
    try:
        return int(connection.execute("SELECT COUNT(*) FROM profiles").fetchone()[0])
    finally:
        connection.close()


def backup(to_dir: Path, include_key: bool = False) -> tuple[Path, list[str]]:
    """Write a dated backup folder under to_dir. Returns the folder and lines to print."""
    source_dir = data_dir()
    source_db = source_dir / DB_NAME
    if not source_db.is_file():
        raise BackupError(f"No database at {source_db}. Nothing to back up.")
    to_dir = Path(to_dir)
    to_dir.mkdir(parents=True, exist_ok=True)
    folder = to_dir / f"jobbot-backup-{datetime.now().strftime('%Y%m%d-%H%M%S')}"
    if folder.exists():
        raise BackupError(f"{folder} already exists. Wait a second and run it again.")
    folder.mkdir(mode=0o700)

    # The SQLite backup API gives a consistent copy even while the server is writing.
    target_db = folder / DB_NAME
    source = sqlite3.connect(source_db)
    target = sqlite3.connect(target_db)
    try:
        source.backup(target)
    finally:
        target.close()
        source.close()

    outbox = source_dir / "outbox"
    outbox_files = 0
    if outbox.is_dir():
        shutil.copytree(outbox, folder / "outbox")
        outbox_files = sum(1 for item in (folder / "outbox").rglob("*") if item.is_file())

    lines = []
    key_copied = False
    if include_key:
        if os.environ.get("JOBBOT_DATA_KEY"):
            lines.append("The key comes from JOBBOT_DATA_KEY on this host, so no key file was copied. Keep that value safe yourself.")
        elif (source_dir / KEY_NAME).is_file():
            shutil.copy2(source_dir / KEY_NAME, folder / KEY_NAME)
            os.chmod(folder / KEY_NAME, 0o600)
            key_copied = True
        else:
            lines.append(f"No key file at {source_dir / KEY_NAME}, so none was copied.")

    manifest = {
        "created_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "database_sha256": _sha256(target_db),
        "profiles": _count_profiles(target_db),
        "outbox_files": outbox_files,
        "key_included": key_copied,
    }
    (folder / MANIFEST).write_text(json.dumps(manifest, indent=2), encoding="utf-8")

    lines.insert(0, f"Backup written to {folder}: {manifest['profiles']} profiles, {outbox_files} outbox files.")
    if key_copied:
        lines.append("The key is in this backup. Anyone with this folder can read every profile. Store it somewhere safe.")
    else:
        lines.append(
            "The key is not in this backup. Keep a copy of data/.key (or JOBBOT_DATA_KEY) somewhere else. "
            "Without it the backup can't be read."
        )
    return folder, lines


def prune(to_dir: Path, keep: int) -> list[Path]:
    """Remove all but the newest `keep` backup folders under to_dir. Only folders this tool made."""
    if keep < 1:
        raise BackupError("--keep must be 1 or more.")
    folders = sorted(
        (item for item in Path(to_dir).glob("jobbot-backup-*") if item.is_dir() and (item / MANIFEST).is_file()),
        key=lambda item: item.name,
    )
    removed = folders[:-keep]
    for folder in removed:
        shutil.rmtree(folder)
    return removed


def _current_key(folder: Path) -> bytes | None:
    env = os.environ.get("JOBBOT_DATA_KEY")
    if env:
        return env.encode("utf-8")
    path = folder / KEY_NAME
    return path.read_bytes().strip() if path.is_file() else None


def _readable_with(key: bytes, db_path: Path) -> bool | None:
    """True when the first profile decrypts with key, None when there are no profiles."""
    connection = sqlite3.connect(db_path)
    try:
        row = connection.execute("SELECT ciphertext FROM profiles LIMIT 1").fetchone()
    finally:
        connection.close()
    if row is None:
        return None
    try:
        Fernet(key).decrypt(row[0])
    except (InvalidToken, ValueError):
        return False
    return True


def restore(from_dir: Path) -> list[str]:
    """Restore a backup folder into an empty data folder. Never overwrites a database."""
    from_dir = Path(from_dir)
    backup_db = from_dir / DB_NAME
    if not backup_db.is_file():
        raise BackupError(f"No {DB_NAME} in {from_dir}. Point --from at one jobbot-backup-... folder.")
    manifest_path = from_dir / MANIFEST
    if manifest_path.is_file():
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        expected = manifest.get("database_sha256")
        if expected and expected != _sha256(backup_db):
            raise BackupError("The database in this backup doesn't match its manifest. It may be damaged.")

    connection = sqlite3.connect(backup_db)
    try:
        check = connection.execute("PRAGMA integrity_check").fetchone()[0]
    finally:
        connection.close()
    if check != "ok":
        raise BackupError(f"The database in this backup failed SQLite's integrity check: {check}")

    target_dir = data_dir()
    target_db = target_dir / DB_NAME
    if target_db.exists():
        raise BackupError(
            f"{target_db} already exists. Restore only goes into an empty data folder. "
            "Move the current one aside first, or set JOBBOT_DATA_DIR to a new folder."
        )

    backup_key = from_dir / KEY_NAME
    target_key = target_dir / KEY_NAME
    if backup_key.is_file() and target_key.is_file() and backup_key.read_bytes().strip() != target_key.read_bytes().strip():
        raise BackupError(
            f"{target_key} holds a different key from the backup. Restoring would leave the data unreadable. "
            "Move that key aside first."
        )

    shutil.copy2(backup_db, target_db)
    copied_outbox = 0
    source_outbox = from_dir / "outbox"
    if source_outbox.is_dir():
        target_outbox = target_dir / "outbox"
        target_outbox.mkdir(exist_ok=True)
        for item in source_outbox.rglob("*"):
            if not item.is_file():
                continue
            dest = target_outbox / item.relative_to(source_outbox)
            if dest.exists():
                continue
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(item, dest)
            copied_outbox += 1
    if backup_key.is_file() and not target_key.is_file() and not os.environ.get("JOBBOT_DATA_KEY"):
        shutil.copy2(backup_key, target_key)
        os.chmod(target_key, 0o600)

    lines = [f"Restored {_count_profiles(target_db)} profiles and {copied_outbox} outbox files into {target_dir}."]
    key = _current_key(target_dir)
    if key is None:
        lines.append(
            "No key is in place yet. Put the matching key at data/.key or in JOBBOT_DATA_KEY before starting the server."
        )
    else:
        readable = _readable_with(key, target_db)
        if readable is False:
            lines.append("WARNING: the key in place can't read these profiles. Put the key from the backup's host in place.")
        elif readable:
            lines.append("The key in place reads the restored profiles.")
    return lines
