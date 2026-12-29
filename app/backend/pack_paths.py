"""
Pack ↔ on-disk path map for the *data torrent* distribution mode.

Why this exists: shipping each pack as a separate .7z forces every seeder to
keep BOTH the extracted MedOS tree they use daily AND a second copy of the
same bytes inside archives. Sharing the live `data/` (and a few siblings like
`models/`) as a multi-file torrent means:

  - Seeders point their client at their existing MedOS folder — zero extra disk.
  - Downloaders tick packs → libtorrent only fetches those path prefixes.
  - Files land exactly where readers already look — no extract / password step.

`PACK_TORRENT_PATHS` keys MUST match pack ids in packs.py. Paths are relative
to the MedOS root (forward slashes). A trailing-less path is a file; a path
that exists as a directory on disk is included recursively (minus EXCLUDE_*).
"""
from __future__ import annotations

from pathlib import Path
from typing import Iterable

# Files/dirs never shipped even when their parent pack is selected.
EXCLUDE_NAMES = {
    "utdasset_decrypted.sqlite",
    "fcontentsearch.db",
    "utd_index.sqlite",
    "qbank_state.sqlite3",
    "anki_progress.sqlite",
    "anki_userdecks.sqlite",
    "users.sqlite",
    "sync_node.json",
    "user_content.json",
    "torrent_state.json",
    "status.json",  # data/.packs/status.json — machine-local verify cache
    "ctgov_cache.sqlite",
}
EXCLUDE_SUFFIXES = (
    "-wal",
    "-shm",
    "-journal",
    ".log",
    ".pid",
    ".tmp",
    ".err",
)
EXCLUDE_DIR_NAMES = {
    ".downloads",
    "cache",
    "_fa_snippet_cache",
    "__pycache__",
    ".cache",
    "RxNorm_full_05042026",
    "WSA",
    "phone",
    "scratch",
    "archive",
    ".git",
    # Loose Anki media (74k+ files) — torrent ships collection.media.7z instead.
    "collection.media",
    "node_modules",
}

PACK_TORRENT_PATHS: dict[str, tuple[str, ...]] = {
    "core": (
        "data/global_search.sqlite",
        "data/umls_lite.sqlite",
        "data/sanfordguide",
        "data/utdpathways",
        "data/uptodate ddx",
        "data/drug_reference.sqlite",
        "data/acls",
        "data/ao",
        "data/anatomy",
        "data/Assesment",
        "data/concept_links.sqlite",
        "data/content_concepts.sqlite",
        "data/paragraph_concepts.sqlite",
        "data/reference_entities.sqlite",
        "data/reference_lookup.sqlite",
        "data/glossary.db",
        "data/cliniccons_disease_reference.sqlite",
        "data/Lexi/calc",
        "data/openfda_labels.sqlite",
    ),
    "umls-full": ("data/umls.sqlite",),
    "uptodate": (
        "data/uptodate/utdasset.sqlite",
        "data/uptodate/unidex.en.sqlite",
        "data/uptodate/utdtoc.db",
        "data/uptodate/utdqf.sqlite",
        "data/uptodate/thumbs.db",
        "data/uptodate/background.png",
        "data/uptodate/uptodate.png",
        "data/uptodate/info.vbe",
    ),
    "books": (
        "data/books",
        "data/faiss",
        "data/bm25",
        "data/firstaid_index.sqlite",
        "data/book_chapter_index.sqlite",
        "models",
    ),
    "uworld-step1": (
        "data/uworld/STEP-1-2026-march",
        "data/uworldstep1library-March-2026",
    ),
    "uworld-step2": ("data/uworld/STEP2-2026-march",),
    "uworld-step3": ("data/uworld/STEP3-2026-march",),
    "amboss": (
        "data/amboss",
        "data/Amboss - USMLE Step 12025",
        "data/Amboss - USMLE Step 2 CK2025",
        "data/Amboss - USMLE Step 32025",
    ),
    "drugs-pro": (
        "data/Lexi/1-patch",
        "data/Lexi/Cliniccons",
        "data/Lexi/e-TG",
        "data/Lexi/martindalf",
        "data/Lexi/mm",
        "data/Lexi/triselff",
        "data/rxnorm.sqlite",
    ),
    "mehlman": (),  # filled dynamically — every complete data/mehlman-* folder
    "mksap19": ("data/mksap19part2db",),
    "boardvitals": ("data/boardvitals-15-2025",),
    "amboss-abim": ("data/Amboss - Internal Medicine (ABIM)2025",),
    "uworld-abim": ("data/INTERNAL-2026-march",),
    "anki": ("data/anki",),
}

# These four banks were added as completed, first-class export packs. Keep
# their primary completeness markers beside the path registry so torrent,
# portable-release, and Setup audits all consume one declaration.
ADDITIONAL_QBANK_PACK_IDS: tuple[str, ...] = (
    "mksap19",
    "boardvitals",
    "amboss-abim",
    "uworld-abim",
)

_REQUIRED_PACK_MARKERS: dict[str, tuple[str, ...]] = {
    "mksap19": ("data/mksap19part2db/medos-mksap19-qbank.db",),
    "boardvitals": (
        "data/boardvitals-15-2025/boardvitals-15-2025.db",
    ),
    "amboss-abim": (
        "data/Amboss - Internal Medicine (ABIM)2025/"
        "ambossqb-Internal Medicine (ABIM)2025.db",
    ),
    "uworld-abim": (
        "data/INTERNAL-2026-march/uworldINTERNAL-2026-march.db",
    ),
}


def required_marker_records_for_pack(pack_id: str) -> tuple[str, ...]:
    """Return canonical MedOS-root-relative completeness markers."""
    return _REQUIRED_PACK_MARKERS.get(pack_id, ())


def required_markers_for_pack(pack_id: str, root: Path) -> tuple[Path, ...]:
    return tuple(root / Path(record) for record in required_marker_records_for_pack(pack_id))


def _is_excluded(path: Path) -> bool:
    name = path.name
    if name in EXCLUDE_NAMES:
        return True
    if name in EXCLUDE_DIR_NAMES and path.is_dir():
        return True
    lower = name.lower()
    for suf in EXCLUDE_SUFFIXES:
        if lower.endswith(suf):
            return True
    return False


def mehlman_path_entries(root: Path) -> tuple[str, ...]:
    data = root / "data"
    if not data.exists():
        return ()
    out: list[str] = []
    for folder in sorted(data.glob("mehlman-*")):
        if not folder.is_dir():
            continue
        db = folder / f"{folder.name}.db"
        if not db.exists() or db.stat().st_size <= 0:
            continue
        out.append(f"data/{folder.name}")
    return tuple(out)


def paths_for_pack(pack_id: str, root: Path) -> tuple[str, ...]:
    if pack_id == "mehlman":
        return mehlman_path_entries(root)
    return PACK_TORRENT_PATHS.get(pack_id, ())


def all_pack_path_map(root: Path) -> dict[str, list[str]]:
    """pack_id → list of relative path prefixes included in the data torrent."""
    return {pid: list(paths_for_pack(pid, root)) for pid in PACK_TORRENT_PATHS}


def pack_id_for_torrent_path(rel_path: str, path_map: dict[str, list[str]] | None = None) -> str | None:
    """Map a torrent file path (e.g. data/umls.sqlite or MedOS/data/…)
    back to a pack id. Longest matching prefix wins."""
    norm = rel_path.replace("\\", "/").lstrip("./")
    if norm.startswith("MedOS/"):
        norm = norm[len("MedOS/"):]
    base = Path(norm).name.lower()
    if base in ("packs-map.json", "packs-manifest.json", "readme.txt"):
        return None
    mapping = path_map or {k: list(v) for k, v in PACK_TORRENT_PATHS.items()}
    best: tuple[int, str] | None = None
    for pid, prefixes in mapping.items():
        for pref in prefixes:
            p = pref.replace("\\", "/").rstrip("/")
            if norm == p or norm.startswith(p + "/"):
                score = len(p)
                if best is None or score > best[0]:
                    best = (score, pid)
    return best[1] if best else None


def iter_files_for_pack(root: Path, pack_id: str) -> Iterable[Path]:
    """Absolute file paths under root that belong to pack_id (after exclusions)."""
    for rel in paths_for_pack(pack_id, root):
        target = root / Path(rel)
        if not target.exists():
            continue
        if target.is_file():
            if not _is_excluded(target):
                yield target
            continue
        for f in target.rglob("*"):
            if not f.is_file():
                continue
            # Skip if any path component is an excluded dir name
            if any(part in EXCLUDE_DIR_NAMES for part in f.relative_to(root).parts):
                continue
            if _is_excluded(f):
                continue
            yield f


_SIZE_CACHE: dict[str, tuple[float, int]] = {}
_SIZE_CACHE_TTL = 180.0  # seconds — size scans on big packs are expensive


def path_bytes_on_disk(root: Path, rel: str) -> int:
    """Bytes present on disk for a torrent path prefix (file or directory)."""
    import os
    import time as _time

    cache_key = f"{root.resolve()}::{rel}"
    now = _time.time()
    hit = _SIZE_CACHE.get(cache_key)
    if hit and now - hit[0] < _SIZE_CACHE_TTL:
        return hit[1]

    target = root / Path(rel)
    total = 0
    if not target.exists():
        total = 0
    elif target.is_file():
        try:
            total = 0 if _is_excluded(target) else int(target.stat().st_size)
        except OSError:
            total = 0
    else:
        # Fast directory walk via scandir (avoids Path.rglob overhead on huge trees).
        stack = [target]
        deadline = now + 2.5  # soft cap so /content/sync never hangs the UI
        while stack:
            if _time.time() > deadline:
                break
            cur = stack.pop()
            try:
                with os.scandir(cur) as it:
                    for entry in it:
                        name = entry.name
                        if name in EXCLUDE_DIR_NAMES or name in EXCLUDE_NAMES:
                            continue
                        try:
                            if entry.is_dir(follow_symlinks=False):
                                stack.append(Path(entry.path))
                            elif entry.is_file(follow_symlinks=False):
                                if _is_excluded(Path(entry.path)):
                                    continue
                                total += int(entry.stat(follow_symlinks=False).st_size)
                        except OSError:
                            continue
            except OSError:
                continue
    _SIZE_CACHE[cache_key] = (now, total)
    return total


def pack_bytes_on_disk(root: Path, pack_id: str) -> int:
    return sum(path_bytes_on_disk(root, rel) for rel in paths_for_pack(pack_id, root))


# Hierarchical sync "rooms" shown in Content Manager.
# pack ids must match packs.py / PACK_TORRENT_PATHS.
SYNC_ROOMS: tuple[dict, ...] = (
    {
        "id": "core-refs",
        "label": "Core references",
        "glyph": "home_storage",
        "pack_ids": ("core",),
    },
    {
        "id": "databases",
        "label": "Databases",
        "glyph": "database",
        "pack_ids": ("umls-full", "uptodate", "drugs-pro"),
    },
    {
        "id": "qbanks",
        "label": "Question banks",
        "glyph": "quiz",
        "pack_ids": (
            "uworld-step1", "uworld-step2", "uworld-step3", "amboss", "mehlman",
            "mksap19", "boardvitals", "amboss-abim", "uworld-abim",
        ),
    },
    {
        "id": "books",
        "label": "Books & retrieval",
        "glyph": "menu_book",
        "pack_ids": ("books",),
    },
    {
        "id": "flashcards",
        "label": "Flashcards",
        "glyph": "style",
        "pack_ids": ("anki",),
    },
)


def _entry_label(pack_id: str, pack_name: str | None = None) -> str:
    return pack_name or pack_id


def build_sync_tree(
    root: Path,
    *,
    pack_status: list[dict] | None = None,
    torrent_packs: list[dict] | None = None,
) -> dict:
    """Hierarchical rooms with on-disk sizes + optional torrent progress."""
    status_by_id = {p["id"]: p for p in (pack_status or []) if isinstance(p, dict) and "id" in p}
    torrent_by_id = {
        p["pack_id"]: p
        for p in (torrent_packs or [])
        if isinstance(p, dict) and p.get("pack_id")
    }
    rooms_out: list[dict] = []
    total_on_disk = 0
    total_approx = 0

    for room in SYNC_ROOMS:
        entries: list[dict] = []
        room_disk = 0
        room_approx = 0
        for pack_id in room["pack_ids"]:
            st = status_by_id.get(pack_id) or {}
            paths = list(paths_for_pack(pack_id, root))
            disk = pack_bytes_on_disk(root, pack_id)
            approx_gb = float(st.get("approx_size_gb") or 0)
            approx = int(approx_gb * (1024 ** 3)) if approx_gb else disk
            tp = torrent_by_id.get(pack_id) or {}
            children: list[dict] = []
            if pack_id == "mehlman":
                for rel in paths:
                    folder = Path(rel).name
                    title_path = root / rel / "title.txt"
                    label = folder
                    if title_path.exists():
                        try:
                            raw = title_path.read_text(encoding="utf-8", errors="ignore").strip()
                            if raw and raw.lower() != "system.object[]":
                                label = raw
                        except OSError:
                            pass
                    c_disk = path_bytes_on_disk(root, rel)
                    children.append({
                        "id": folder,
                        "label": label,
                        "path": rel,
                        "size_on_disk": c_disk,
                        "present": c_disk > 0,
                    })
            elif pack_id == "books":
                books_dir = root / "data" / "books"
                if books_dir.is_dir():
                    for sub in sorted(books_dir.iterdir()):
                        if not sub.is_dir() or sub.name.startswith("."):
                            continue
                        rel = f"data/books/{sub.name}"
                        c_disk = path_bytes_on_disk(root, rel)
                        children.append({
                            "id": sub.name,
                            "label": sub.name,
                            "path": rel,
                            "size_on_disk": c_disk,
                            "present": c_disk > 0,
                        })
            present_ratio = (disk / approx) if approx > 0 else (1.0 if disk > 0 else 0.0)
            present_ratio = max(0.0, min(1.0, present_ratio))
            entry = {
                "id": pack_id,
                "pack_id": pack_id,
                "label": _entry_label(pack_id, st.get("name")),
                "description": st.get("description") or "",
                "required": bool(st.get("required")),
                "state": st.get("state") or ("green" if disk > 0 else "grey"),
                "detail": st.get("detail") or "",
                "paths": paths,
                "size_on_disk": disk,
                "size_approx": approx,
                "present_ratio": round(present_ratio, 4),
                "torrent_progress": float(tp.get("progress") or 0),
                "torrent_selected": bool(tp.get("selected")) if tp else False,
                "torrent_complete": bool(tp.get("complete")) if tp else False,
                "torrent_downloaded": int(tp.get("downloaded") or 0),
                "torrent_size": int(tp.get("size") or 0),
                "children": children,
            }
            entries.append(entry)
            room_disk += disk
            room_approx += approx
        rooms_out.append({
            "id": room["id"],
            "label": room["label"],
            "glyph": room["glyph"],
            "size_on_disk": room_disk,
            "size_approx": room_approx,
            "entries": entries,
        })
        total_on_disk += room_disk
        total_approx += room_approx

    return {
        "layout": "medos-folder",
        "root": str(root),
        "save_path_hint": str(root.parent),
        "size_on_disk": total_on_disk,
        "size_approx": total_approx,
        "rooms": rooms_out,
    }
