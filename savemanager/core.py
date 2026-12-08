"""Core backup/restore/diff logic. No third-party dependencies.

A backup is a timestamped copy of a save file stored under a per-game
directory, paired with a sidecar JSON manifest that records the source
path, byte size, and a SHA-256 hash. The hash lets `verify` and `restore`
confirm a backup was not truncated or altered on disk before it is used.
"""

from __future__ import annotations

import dataclasses
import hashlib
import json
import shutil
from datetime import datetime, timezone
from pathlib import Path

# Backup filenames look like: 20260115T093000Z_slot1.sav
# A matching sidecar adds ".manifest.json".
_TIMESTAMP_FMT = "%Y%m%dT%H%M%SZ"
_MANIFEST_SUFFIX = ".manifest.json"
_READ_CHUNK = 1024 * 1024


class SaveManagerError(Exception):
    """Raised for any recoverable error (missing file, hash mismatch, bad arg)."""


@dataclasses.dataclass(frozen=True)
class BackupRecord:
    """One stored backup plus its verified metadata."""

    path: Path
    source: str
    created_utc: str
    size_bytes: int
    sha256: str

    @property
    def timestamp(self) -> datetime:
        return datetime.strptime(self.created_utc, _TIMESTAMP_FMT).replace(
            tzinfo=timezone.utc
        )


def _hash_file(path: Path) -> tuple[str, int]:
    """Return (sha256_hex, size_bytes), reading in chunks to bound memory."""
    digest = hashlib.sha256()
    size = 0
    with path.open("rb") as handle:
        while True:
            chunk = handle.read(_READ_CHUNK)
            if not chunk:
                break
            size += len(chunk)
            digest.update(chunk)
    return digest.hexdigest(), size


def _now_stamp() -> str:
    return datetime.now(timezone.utc).strftime(_TIMESTAMP_FMT)


def backup(source: Path, store: Path, label: str = "save") -> BackupRecord:
    """Copy `source` into `store` with a timestamped name and a manifest.

    `label` is a short tag (e.g. a slot name) appended to the filename so a
    human can tell backups apart. Returns the created BackupRecord.
    """
    source = Path(source)
    store = Path(store)
    if not source.is_file():
        raise SaveManagerError(f"source save not found: {source}")
    if not label or any(c in label for c in r'/\:*?"<>|'):
        raise SaveManagerError(f"invalid label: {label!r}")

    store.mkdir(parents=True, exist_ok=True)
    stamp = _now_stamp()
    dest = store / f"{stamp}_{label}{source.suffix}"

    # Copy first, then hash the copy on disk so the manifest describes what
    # was actually written, not what we hoped to write.
    shutil.copy2(source, dest)
    sha, size = _hash_file(dest)
    record = BackupRecord(
        path=dest, source=str(source), created_utc=stamp, size_bytes=size, sha256=sha
    )
    _write_manifest(record)
    return record


def _manifest_path(backup_path: Path) -> Path:
    return backup_path.with_name(backup_path.name + _MANIFEST_SUFFIX)


def _write_manifest(record: BackupRecord) -> None:
    payload = {
        "source": record.source,
        "created_utc": record.created_utc,
        "size_bytes": record.size_bytes,
        "sha256": record.sha256,
    }
    _manifest_path(record.path).write_text(
        json.dumps(payload, indent=2), encoding="utf-8"
    )


def _read_manifest(backup_path: Path) -> BackupRecord:
    manifest = _manifest_path(backup_path)
    if not manifest.is_file():
        raise SaveManagerError(f"manifest missing for {backup_path.name}")
    data = json.loads(manifest.read_text(encoding="utf-8"))
    try:
        return BackupRecord(
            path=backup_path,
            source=data["source"],
            created_utc=data["created_utc"],
            size_bytes=int(data["size_bytes"]),
            sha256=data["sha256"],
        )
    except (KeyError, ValueError) as exc:
        raise SaveManagerError(f"corrupt manifest for {backup_path.name}: {exc}") from exc


def list_backups(store: Path) -> list[BackupRecord]:
    """Return all backups in `store`, newest first, skipping sidecar files."""
    store = Path(store)
    if not store.is_dir():
        return []
    records = []
    for entry in sorted(store.iterdir()):
        if entry.is_file() and not entry.name.endswith(_MANIFEST_SUFFIX):
            records.append(_read_manifest(entry))
    records.sort(key=lambda r: r.created_utc, reverse=True)
    return records


def verify(backup_path: Path) -> bool:
    """Re-hash a backup and compare it to its manifest. True if they match."""
    backup_path = Path(backup_path)
    record = _read_manifest(backup_path)
    actual, size = _hash_file(backup_path)
    return actual == record.sha256 and size == record.size_bytes


def restore(backup_path: Path, target: Path, keep_backup_of_target: bool = True) -> None:
    """Restore a verified backup to `target`.

    Refuses to restore if the backup fails its hash check. By default the
    current `target` (if any) is itself backed up next to it as
    `<target>.pre-restore` so a restore is never a one-way door.
    """
    backup_path = Path(backup_path)
    target = Path(target)
    if not verify(backup_path):
        raise SaveManagerError(
            f"refusing to restore: {backup_path.name} failed hash verification"
        )
    target.parent.mkdir(parents=True, exist_ok=True)
    if keep_backup_of_target and target.is_file():
        shutil.copy2(target, target.with_name(target.name + ".pre-restore"))
    shutil.copy2(backup_path, target)


def prune(store: Path, keep: int) -> list[BackupRecord]:
    """Delete all but the `keep` newest backups. Returns the removed records."""
    if keep < 0:
        raise SaveManagerError("keep must be >= 0")
    records = list_backups(store)
    doomed = records[keep:]
    for record in doomed:
        record.path.unlink(missing_ok=True)
        _manifest_path(record.path).unlink(missing_ok=True)
    return doomed


def diff_files(left: Path, right: Path, context_bytes: int = 8) -> list[dict]:
    """Compare two save files byte-for-byte; return a list of change spans.

    Each span is {"offset", "length", "left", "right"} where left/right are
    the differing byte slices (trimmed to `context_bytes`). Useful for seeing
    which region of a save a given in-game action actually writes.
    """
    left_data = Path(left).read_bytes()
    right_data = Path(right).read_bytes()
    spans: list[dict] = []
    longest = max(len(left_data), len(right_data))
    i = 0
    while i < longest:
        lb = left_data[i] if i < len(left_data) else None
        rb = right_data[i] if i < len(right_data) else None
        if lb == rb:
            i += 1
            continue
        start = i
        while i < longest:
            a = left_data[i] if i < len(left_data) else None
            b = right_data[i] if i < len(right_data) else None
            if a == b:
                break
            i += 1
        spans.append(
            {
                "offset": start,
                "length": i - start,
                "left": left_data[start : start + context_bytes].hex(),
                "right": right_data[start : start + context_bytes].hex(),
            }
        )
    return spans
