# Game Save Manager

A small command-line tool for keeping your single-player game saves safe. It
makes timestamped backups, checks each one with a SHA-256 hash, restores a
chosen backup without clobbering the current file, prunes old copies, and can
show you the exact bytes that changed between two saves.

No third-party dependencies. Python 3.8+. Runs on Windows, macOS, and Linux.

## Why it exists

Save corruption and "I overwrote my good save" are common and avoidable. This
tool treats a save file the way you would treat source code: every backup is
versioned and hash-checked, and a restore always keeps a copy of what it
replaced, so nothing is a one-way door.

The `diff` command is there for the curious: point it at a save before and
after an in-game action and it tells you which byte range the game wrote.

## Install

```bash
git clone https://github.com/<your-username>/game-save-manager.git
cd game-save-manager
pip install -e .
```

That puts a `savemanager` command on your PATH. You can also run it without
installing, as `python -m savemanager.cli ...`.

## Usage

```bash
# Back up a save into a per-game store
savemanager backup "~/Documents/My Games/ExampleRPG/slot1.sav" ~/game-backups/rpg --label slot1

# List what you have, newest first
savemanager list ~/game-backups/rpg

# Confirm a backup is intact (re-hashes and compares the manifest)
savemanager verify ~/game-backups/rpg/20260115T093000Z_slot1.sav

# Restore it; the current target is copied to <target>.pre-restore first
savemanager restore ~/game-backups/rpg/20260115T093000Z_slot1.sav "~/Documents/My Games/ExampleRPG/slot1.sav"

# Keep only the 10 newest backups
savemanager prune ~/game-backups/rpg --keep 10

# See which bytes differ between two saves
savemanager diff before.sav after.sav
```

## How a backup is stored

Each backup is a plain copy named `<UTC-timestamp>_<label><ext>`, next to a
sidecar `.manifest.json` that records the original path, size, and SHA-256.
Because the copy is hashed after it lands on disk, the manifest describes what
was actually written, not what was intended. `verify` and `restore` both
re-check that hash before trusting a file.

## Tests

```bash
python -m unittest discover -s tests -v
```

Nine tests cover backup, listing order, tamper detection, restore round-trip,
prune, and diff. They use only the standard library and a temp directory.

## Scope and honesty

This tool reads and writes files you already have. It does not modify running
games, read process memory, or touch online or multiplayer saves. The
`examples/games.json` paths are illustrative; set your own.

## License

MIT. See [LICENSE](LICENSE).
