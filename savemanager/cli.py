"""Command-line interface for the save manager.

Subcommands:
    backup   SOURCE STORE [--label NAME]
    list     STORE
    verify   BACKUP
    restore  BACKUP TARGET [--no-target-backup]
    prune    STORE --keep N
    diff     LEFT RIGHT [--context N]
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from . import __version__, core


def _cmd_backup(args: argparse.Namespace) -> int:
    rec = core.backup(Path(args.source), Path(args.store), label=args.label)
    print(f"backed up -> {rec.path}")
    print(f"  size {rec.size_bytes} bytes  sha256 {rec.sha256[:16]}...")
    return 0


def _cmd_list(args: argparse.Namespace) -> int:
    records = core.list_backups(Path(args.store))
    if not records:
        print("no backups found")
        return 0
    for rec in records:
        print(f"{rec.created_utc}  {rec.size_bytes:>10} B  {rec.path.name}")
    return 0


def _cmd_verify(args: argparse.Namespace) -> int:
    ok = core.verify(Path(args.backup))
    print("OK" if ok else "FAILED")
    return 0 if ok else 1


def _cmd_restore(args: argparse.Namespace) -> int:
    core.restore(
        Path(args.backup),
        Path(args.target),
        keep_backup_of_target=not args.no_target_backup,
    )
    print(f"restored {Path(args.backup).name} -> {args.target}")
    return 0


def _cmd_prune(args: argparse.Namespace) -> int:
    removed = core.prune(Path(args.store), keep=args.keep)
    print(f"removed {len(removed)} old backup(s), kept newest {args.keep}")
    return 0


def _cmd_diff(args: argparse.Namespace) -> int:
    spans = core.diff_files(Path(args.left), Path(args.right), context_bytes=args.context)
    if not spans:
        print("files are identical")
        return 0
    print(f"{len(spans)} differing span(s):")
    for span in spans:
        print(
            f"  offset 0x{span['offset']:08x}  len {span['length']}"
            f"  {span['left']} != {span['right']}"
        )
    return 1


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="savemanager", description=__doc__)
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("backup", help="copy a save into the store")
    p.add_argument("source")
    p.add_argument("store")
    p.add_argument("--label", default="save")
    p.set_defaults(func=_cmd_backup)

    p = sub.add_parser("list", help="list backups in a store")
    p.add_argument("store")
    p.set_defaults(func=_cmd_list)

    p = sub.add_parser("verify", help="re-hash a backup against its manifest")
    p.add_argument("backup")
    p.set_defaults(func=_cmd_verify)

    p = sub.add_parser("restore", help="restore a backup to a target path")
    p.add_argument("backup")
    p.add_argument("target")
    p.add_argument("--no-target-backup", action="store_true")
    p.set_defaults(func=_cmd_restore)

    p = sub.add_parser("prune", help="keep only the N newest backups")
    p.add_argument("store")
    p.add_argument("--keep", type=int, required=True)
    p.set_defaults(func=_cmd_prune)

    p = sub.add_parser("diff", help="byte-diff two save files")
    p.add_argument("left")
    p.add_argument("right")
    p.add_argument("--context", type=int, default=8)
    p.set_defaults(func=_cmd_diff)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return args.func(args)
    except core.SaveManagerError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
