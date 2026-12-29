"""Bounded completeness audit for MedOS desktop release manifests.

The audit reads only declared marker metadata and manifest records.  It never
walks or hashes books, models, Qbank media, or other large payload roots.
"""

from __future__ import annotations

import stat
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable

from app.backend import pack_paths
from setup_center.manifest import ComponentManifest


FEATURE_MARKERS: dict[str, tuple[str, ...]] = {
    "network-access": (
        "app/backend/network_access.py",
        "app/Set-MedOSNetworkAccess.ps1",
    ),
    "guarded-frontend": (
        "app/medos_server.mjs",
        "app/.next/BUILD_ID",
    ),
    "torrent-fetch": (
        "app/backend/torrent_fetch.py",
        "app/backend/scripts/build_medos_torrent.py",
    ),
    "universal-installer": (
        "app/.next/BUILD_ID",
    ),
    "portable-activation": (
        "app/.next/BUILD_ID",
    ),
    "mac-runtime-arm64": (
        "mac-tools/arm64/python/bin/python3",
        "mac-tools/arm64/node/bin/node",
    ),
    "mac-runtime-x64": (
        "mac-tools/x64/python/bin/python3",
        "mac-tools/x64/node/bin/node",
    ),
}

# Setup Center is published as a separately hashed preparation artifact rather
# than as component rows. Frontend source is compiled into .next. These small
# source sentinels therefore complement, but never replace, component markers.
FEATURE_SOURCE_MARKERS: dict[str, tuple[str, ...]] = {
    "guarded-frontend": ("app/lib/networkAccess.ts",),
    "universal-installer": (
        "setup_center/platforms.py",
        "setup_center/mac_runtime.py",
    ),
    "portable-activation": (
        "setup_center/portable.py",
        "setup_center/shortcuts.py",
    ),
}

REQUIRED_FEATURES: tuple[str, ...] = tuple(sorted(FEATURE_MARKERS))


@dataclass(frozen=True, slots=True)
class ReleaseFeatureAudit:
    missing_packs: tuple[str, ...]
    missing_features: tuple[str, ...]
    incomplete_packs: tuple[str, ...]
    mac_architectures: tuple[str, ...]
    portable_activation: bool
    shortcut_count: int

    @property
    def ready(self) -> bool:
        return not (self.missing_packs or self.missing_features or self.incomplete_packs)


class ReleaseFeatureAuditError(RuntimeError):
    pass


def _marker_complete(source_root: Path, record: str) -> tuple[bool, str]:
    marker = source_root / Path(record)
    try:
        metadata = marker.lstat()
    except FileNotFoundError:
        return False, f"missing marker: {record}"
    if marker.is_symlink() or not stat.S_ISREG(metadata.st_mode):
        return False, f"unsafe marker: {record}"
    if metadata.st_size <= 0:
        return False, f"empty marker: {record}"
    return True, "complete"


def _target_prefix_present(targets: frozenset[str], prefix: str) -> bool:
    return prefix in targets or any(target.startswith(prefix + "/") for target in targets)


def audit_release_features(
    source_root: Path,
    component_manifest: ComponentManifest,
    required_features: Iterable[str] = REQUIRED_FEATURES,
) -> ReleaseFeatureAudit:
    """Compare a component manifest with bounded feature/pack declarations."""
    root = Path(source_root)
    targets = frozenset(record.target.as_posix() for record in component_manifest.files)

    requested = tuple(sorted(set(required_features)))
    unknown = tuple(feature for feature in requested if feature not in FEATURE_MARKERS)
    if unknown:
        raise ValueError(f"unknown required release features: {', '.join(unknown)}")
    missing_features_list: list[str] = []
    for feature in requested:
        component_complete = all(
            marker in targets for marker in FEATURE_MARKERS[feature]
        )
        source_complete = all(
            _marker_complete(root, marker)[0]
            for marker in FEATURE_SOURCE_MARKERS.get(feature, ())
        )
        if not component_complete or not source_complete:
            missing_features_list.append(feature)
    missing_features = tuple(missing_features_list)

    incomplete: list[str] = []
    missing_packs: list[str] = []
    for pack_id in pack_paths.ADDITIONAL_QBANK_PACK_IDS:
        records = pack_paths.required_marker_records_for_pack(pack_id)
        failure = next(
            (
                detail
                for complete, detail in (_marker_complete(root, record) for record in records)
                if not complete
            ),
            None,
        )
        if failure is not None:
            incomplete.append(f"{pack_id}: {failure}")
            continue
        prefixes = pack_paths.paths_for_pack(pack_id, root)
        if not prefixes or not all(_target_prefix_present(targets, prefix) for prefix in prefixes):
            missing_packs.append(pack_id)

    mac_architectures = tuple(
        architecture
        for architecture in ("arm64", "x64")
        if f"mac-runtime-{architecture}" not in missing_features
    )
    portable = "portable-activation" not in missing_features
    shortcut_count = 1 if _marker_complete(root, "setup_center/shortcuts.py")[0] else 0
    return ReleaseFeatureAudit(
        missing_packs=tuple(sorted(missing_packs)),
        missing_features=tuple(sorted(missing_features)),
        incomplete_packs=tuple(sorted(incomplete)),
        mac_architectures=mac_architectures,
        portable_activation=portable,
        shortcut_count=shortcut_count,
    )


def require_release_features(
    source_root: Path,
    component_manifest: ComponentManifest,
    required_features: Iterable[str] = REQUIRED_FEATURES,
) -> ReleaseFeatureAudit:
    audit = audit_release_features(source_root, component_manifest, required_features)
    if not audit.ready:
        raise ReleaseFeatureAuditError(
            "incomplete release: "
            f"missing_features={list(audit.missing_features)}; "
            f"missing_packs={list(audit.missing_packs)}; "
            f"incomplete_packs={list(audit.incomplete_packs)}"
        )
    return audit


__all__ = [
    "FEATURE_MARKERS",
    "FEATURE_SOURCE_MARKERS",
    "REQUIRED_FEATURES",
    "ReleaseFeatureAudit",
    "ReleaseFeatureAuditError",
    "audit_release_features",
    "require_release_features",
]
