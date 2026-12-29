#!/usr/bin/env python3
"""
Golden-query search regression harness.

Purpose: the content-pack work adds an installed-sources filter to
routers/search.py. That filter must be a no-op on a full install — every
source green, every result and its order identical to pre-pack MedOS. This
script is the enforcement mechanism:

  1. `--update`   snapshot today's exact result order for a fixed query set
                   (a plain drug name, an antibiotic, a disease, comma-
                   separated symptoms, a calculator, an abbreviation) to
                   app/backend/scripts/_search_regression_snapshot.json.
  2. (default)    re-run the same queries and diff against that snapshot.
                   Any change in which ids appear or what order they appear
                   in is a FAIL.
  3. `--partial SOURCE` additionally disables one source (via a monkeypatch
                   of packs.installed_search_sources) and asserts the
                   REMAINING rows keep their relative order — i.e. filtering
                   only removes rows, it never reshuffles what's left.

Run from app/backend:  python scripts/test_search_regression.py [--update]
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

_HERE = Path(__file__).resolve().parent
_BACKEND = _HERE.parent
sys.path.insert(0, str(_BACKEND))

SNAPSHOT_PATH = _HERE / "_search_regression_snapshot.json"

# One query per priority-ordering rule called out in the plan / docs:
#   - plain drug name           -> drugs/sanford lead
#   - antibiotic                -> Sanford drug/organism leads everything
#   - disease                   -> First Aid / Sanford / UMLS lead over UTD/AMBOSS
#   - comma-separated symptoms  -> UMLS phenotype bundle at score 9999
#   - calculator                -> calc intent
#   - abbreviation               -> abbreviation expansion path
GOLDEN_QUERIES: list[dict] = [
    {"label": "plain-drug", "q": "metformin", "grouped": False},
    {"label": "antibiotic", "q": "ceftriaxone", "grouped": False},
    {"label": "disease", "q": "sarcoidosis", "grouped": False},
    {"label": "phenotype-bundle", "q": "fever, joint pain, rash", "grouped": False},
    {"label": "calculator", "q": "CHA2DS2-VASc", "grouped": False},
    {"label": "abbreviation", "q": "COPD", "grouped": False},
    {"label": "plain-drug-grouped", "q": "metformin", "grouped": True},
    {"label": "antibiotic-grouped", "q": "ceftriaxone", "grouped": True},
]


def _run_query(unified_search, spec: dict) -> list[tuple]:
    result = unified_search(
        q=spec["q"], scopes="all", grouped=spec["grouped"], limit=30, fast=False,
    )
    if spec["grouped"]:
        rows: list[tuple] = []
        for source, items in sorted(result.get("groups", {}).items()):
            for item in items:
                rows.append((source, item.get("kind"), str(item.get("id"))))
        return rows
    return [
        (item.get("scope"), item.get("kind"), str(item.get("id")))
        for item in result.get("results", [])
    ]


def _snapshot() -> dict[str, list[list]]:
    from routers.search import unified_search  # deferred: needs sys.path set up

    out: dict[str, list[list]] = {}
    for spec in GOLDEN_QUERIES:
        out[spec["label"]] = [list(row) for row in _run_query(unified_search, spec)]
    return out


def cmd_update() -> int:
    snap = _snapshot()
    SNAPSHOT_PATH.write_text(json.dumps(snap, indent=2), encoding="utf-8")
    print(f"[regression] wrote {SNAPSHOT_PATH} ({sum(len(v) for v in snap.values())} total rows)")
    return 0


def cmd_check() -> int:
    if not SNAPSHOT_PATH.exists():
        print(f"[regression] no snapshot at {SNAPSHOT_PATH} — run with --update first")
        return 1
    baseline = json.loads(SNAPSHOT_PATH.read_text(encoding="utf-8"))
    current = _snapshot()
    failed = False
    for label, expected in baseline.items():
        got = current.get(label, [])
        expected_t = [tuple(r) for r in expected]
        got_t = [tuple(r) for r in got]
        if expected_t != got_t:
            failed = True
            print(f"[regression] FAIL {label}: order/content changed")
            print(f"  expected: {expected_t[:8]}{'…' if len(expected_t) > 8 else ''}")
            print(f"  got:      {got_t[:8]}{'…' if len(got_t) > 8 else ''}")
        else:
            print(f"[regression] OK   {label} ({len(got_t)} rows)")
    if failed:
        print("[regression] FAILED — search behavior changed on a full install")
        return 1
    print("[regression] all golden queries match the snapshot")
    return 0


def cmd_partial(source: str) -> int:
    """Disable one source and assert the remaining rows keep relative order."""
    import packs

    baseline: dict[str, list[tuple]] = {}
    from routers.search import unified_search

    for spec in GOLDEN_QUERIES:
        baseline[spec["label"]] = _run_query(unified_search, spec)

    real_installed = packs.installed_search_sources
    all_sources = set()
    for pack in packs.all_packs():
        all_sources.update(pack.search_sources)
    reduced = frozenset(all_sources - {source})
    packs.installed_search_sources = lambda: reduced  # type: ignore[assignment]
    try:
        import importlib
        import routers.search as search_mod
        importlib.reload(search_mod)
        for spec in GOLDEN_QUERIES:
            before = [r for r in baseline[spec["label"]] if r[0] != source]
            after = _run_query(search_mod.unified_search, spec)
            after_same_sources = [r for r in after if r[0] != source]
            # A freed slot (within the same `limit`) may pull in one extra row
            # from beyond the old cutoff — that's a legitimate backfill, not a
            # reorder. Only the OVERLAPPING prefix must stay byte-identical.
            n = min(len(before), len(after_same_sources))
            if before[:n] != after_same_sources[:n]:
                print(f"[regression] FAIL partial({source}) on {spec['label']}: remaining order changed")
                print(f"  before: {before[:n]}")
                print(f"  after:  {after_same_sources[:n]}")
                return 1
        print(f"[regression] OK partial({source}) — removing it only drops rows, order otherwise unchanged")
        return 0
    finally:
        packs.installed_search_sources = real_installed  # type: ignore[assignment]
        importlib.reload(search_mod)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--update", action="store_true", help="write the baseline snapshot")
    ap.add_argument("--partial", metavar="SOURCE", help="sanity-check disabling one source")
    args = ap.parse_args()
    if args.partial:
        return cmd_partial(args.partial)
    if args.update:
        return cmd_update()
    return cmd_check()


if __name__ == "__main__":
    raise SystemExit(main())
