#!/usr/bin/env python3
"""
Build `utdasset_decrypted.sqlite` locally from the shipped `utdasset.sqlite`.

Why this script exists: the uptodate pack used to ship BOTH the original
encrypted iMD bundle (utdasset.sqlite, ~3 GB) AND a pre-decrypted copy of the
same content (utdasset_decrypted.sqlite, ~7.85 GB) so the reader never pays a
per-request decrypt cost. Shipping both doubled the download for no reason —
this script produces the second file on the user's own machine (one-time,
CPU-bound, no network) from the first, using the exact decrypt routine
`utd_reader.py` already uses at request time (utd_crypto.UTDKey).

Run:  python app/backend/scripts/utd_decrypt_assets.py [--utd-dir PATH]

Progress is printed as "[utd-decrypt] N/total" so the Content Manager's
"Prepare UpToDate" button can tail this process's stdout.
"""
from __future__ import annotations

import argparse
import os
import sqlite3
import sys
import time
from pathlib import Path

_HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(_HERE.parent))  # app/backend/

from utd_crypto import UTDKey  # noqa: E402

try:
    from config import UTD_DB_PATH as _DEFAULT_UTD_DIR
except Exception:
    _DEFAULT_UTD_DIR = _HERE.parent.parent.parent / "data" / "uptodate"


def log(msg: str) -> None:
    print(f"[utd-decrypt] {msg}", flush=True)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--utd-dir", default=str(_DEFAULT_UTD_DIR), help="Folder holding utdasset.sqlite")
    ap.add_argument("--password", default=os.environ.get("UTD_PASSWORD", "").strip(),
                     help="Activation password (defaults to UTD_PASSWORD env / .env)")
    ap.add_argument("--force", action="store_true", help="Rebuild even if the output already exists")
    args = ap.parse_args()

    utd_dir = Path(args.utd_dir)
    src_path = utd_dir / "utdasset.sqlite"
    out_path = utd_dir / "utdasset_decrypted.sqlite"
    tmp_path = utd_dir / "utdasset_decrypted.sqlite.tmp"

    if not src_path.exists():
        log(f"ERROR: {src_path} not found — is the uptodate pack installed?")
        return 1
    if out_path.exists() and not args.force:
        log(f"already built at {out_path} — pass --force to rebuild")
        return 0
    if not args.password:
        log("ERROR: no UTD_PASSWORD configured (backend/.env or --password)")
        return 1

    key = UTDKey(password=args.password)

    if tmp_path.exists():
        tmp_path.unlink()

    src = sqlite3.connect(f"file:{src_path}?mode=ro", uri=True)
    src.row_factory = sqlite3.Row
    total = src.execute("SELECT count(*) FROM topic_asset").fetchone()[0]
    log(f"decrypting {total:,} topics from {src_path.name}…")

    dst = sqlite3.connect(str(tmp_path))
    dst.executescript(
        "PRAGMA journal_mode=OFF; PRAGMA synchronous=OFF;"
        "CREATE TABLE topic_content (id INTEGER PRIMARY KEY, content TEXT NOT NULL);"
    )

    t0 = time.time()
    done = 0
    failed = 0
    cur = src.execute("SELECT id, payload FROM topic_asset ORDER BY id")
    batch: list[tuple[int, str]] = []
    for row in cur:
        try:
            raw = key.decrypt_payload(row["id"], row["payload"])
            content = raw.decode("utf-8")
        except Exception:
            failed += 1
            continue
        batch.append((row["id"], content))
        done += 1
        if len(batch) >= 500:
            dst.executemany("INSERT INTO topic_content (id, content) VALUES (?, ?)", batch)
            dst.commit()
            batch.clear()
            elapsed = time.time() - t0
            log(f"{done + failed}/{total} ({elapsed:.0f}s, {failed} failed)")
    if batch:
        dst.executemany("INSERT INTO topic_content (id, content) VALUES (?, ?)", batch)
        dst.commit()

    dst.execute("CREATE INDEX idx_topic_content_id ON topic_content(id)")
    dst.commit()
    dst.close()
    src.close()

    os.replace(tmp_path, out_path)
    log(f"DONE — {done:,} topics decrypted, {failed} skipped, in {time.time() - t0:.0f}s -> {out_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
