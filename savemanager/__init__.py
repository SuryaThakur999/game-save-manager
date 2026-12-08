"""Game Save Manager: back up, version, restore, and compare game save files."""

__version__ = "0.1.0"

from .core import (
    BackupRecord,
    SaveManagerError,
    backup,
    diff_files,
    list_backups,
    prune,
    restore,
)

__all__ = [
    "BackupRecord",
    "SaveManagerError",
    "backup",
    "diff_files",
    "list_backups",
    "prune",
    "restore",
    "__version__",
]
