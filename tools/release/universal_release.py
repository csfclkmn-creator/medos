"""Inventory, normalize, and validate the MedOS universal desktop release."""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import os
import plistlib
import re
import stat
import struct
import sys
import zlib
from dataclasses import dataclass
from pathlib import Path, PurePosixPath, PureWindowsPath
from types import ModuleType
from typing import Iterator, Mapping, Sequence


MANIFEST_NAME = "release-manifest.json"

_UNIVERSAL_EXCLUDED_NAMES = {
    "collection.media.7z",
    "anki_progress.sqlite",
    "anki_userdecks.sqlite",
    "ctgov_cache.sqlite",
    "fcontentsearch.db",
    "qbank_state.sqlite3",
    "status.json",
    "sync_node.json",
    "torrent_state.json",
    "user_content.json",
    "users.sqlite",
    "utd_index.sqlite",
    "utdasset_decrypted.sqlite",
}
_SENSITIVE_METADATA_FRAGMENTS = (
    "api_key",
    "apikey",
    "archive_hash",
    "archive_sha256",
    "auth",
    "authorization",
    "bearer",
    "checksum",
    "credential",
    "digest",
    "password",
    "private_key",
    "secret",
    "sha256",
    "token",
)
_DRIVE_PATH_RE = re.compile(r"^[A-Za-z]:[\\/]")
_EMBEDDED_DRIVE_PATH_RE = re.compile(r"(?:^|[^A-Za-z0-9])[A-Za-z]:[\\/]")
_CREDENTIAL_VALUE_RE = re.compile(
    r"(?i)(?:^|\s)(?:basic|bearer)\s+\S|"
    r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----|"
    r"^(?:AIza|AKIA|nvapi-|sk-)[A-Za-z0-9_-]+$"
)
_ENV_KEY_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
_EOCD_SIGNATURE = 0x06054B50
_ZIP64_EOCD_SIGNATURE = 0x06064B50
_ZIP64_LOCATOR_SIGNATURE = 0x07064B50
_CENTRAL_SIGNATURE = 0x02014B50
_LOCAL_SIGNATURE = 0x04034B50
_DIGITAL_SIGNATURE = 0x05054B50
_MAX_EOCD_SEARCH = 65_535 + 22
_HASH_CHUNK_SIZE = 1024 * 1024
_SMALL_MEMBER_LIMIT = 4 * 1024 * 1024
_SELECTED_APP_MEMBER_LIMIT = 16
_SELECTED_ENV_MEMBER_LIMIT = 2
_VALIDATION_ERROR_LIMIT = 64

_REQUIRED_RELEASE_MEMBERS = {
    "MedOS/START.bat",
    "MedOS/START.ps1",
    "MedOS/tools/python/python.exe",
    "MedOS/tools/node/node.exe",
    "MedOS/mac/start.sh",
    "MedOS/mac/stop.sh",
    "MedOS/mac/smoke-test.sh",
    "MedOS/app/.next/BUILD_ID",
    "MedOS/app/.next/.medos-shipped",
    "MedOS/app/backend/.env",
    "MedOS/MedOS.app/Contents/Info.plist",
    "MedOS/MedOS.app/Contents/MacOS/MedOS",
    "MedOS/MedOS.app/Contents/Resources/MedOS.icns",
    "MedOS/mac-tools/arm64/python/bin/python3",
    "MedOS/mac-tools/arm64/node/bin/node",
    "MedOS/mac-tools/x64/python/bin/python3",
    "MedOS/mac-tools/x64/node/bin/node",
    "MedOS/release-manifest.json",
}
_FORBIDDEN_SEGMENTS = {
    ".cache",
    ".claude",
    ".cursor",
    ".git",
    ".history",
    ".superpowers",
    ".venv",
    "__pycache__",
    "__test__",
    "__tests__",
    "_fa_snippet_cache",
    "archive",
    "cache",
    "history",
    "phone",
    "scratch",
    "test",
    "test-results",
    "tests",
}
_FORBIDDEN_FILE_SUFFIXES = (
    "-journal",
    "-shm",
    "-wal",
    ".7z",
    ".apk",
    ".err",
    ".jks",
    ".keystore",
    ".log",
    ".pid",
    ".tmp",
    ".torrent",
    ".zip",
)
_ALLOWED_ENV_MEMBERS = {
    "MedOS/app/.env",
    "MedOS/app/backend/.env",
}
_SAFE_METADATA_TOP_LEVEL_KEYS = {
    "archive_filename",
    "branch",
    "build_id",
    "build_timestamp",
    "components",
    "dirty",
    "exclusions",
    "filename",
    "frontend_version",
    "git_branch",
    "git_dirty",
    "git_head",
    "head",
    "included_components",
    "mac_architectures",
    "node_version",
    "payload",
    "python_version",
    "schema_version",
    "source_labels",
    "source_roots",
    "timestamp",
    "validation",
    "versions",
}
_SAFE_METADATA_SECTION_KEYS = {
    "components": {
        "architecture",
        "architectures",
        "bytes",
        "count",
        "id",
        "included",
        "label",
        "name",
        "required",
        "version",
    },
    "included_components": {
        "architecture",
        "architectures",
        "bytes",
        "count",
        "id",
        "included",
        "label",
        "name",
        "required",
        "version",
    },
    "payload": {"file_count", "uncompressed_bytes"},
    "source_labels": {
        "arm64",
        "books",
        "kind",
        "label",
        "mac_tools",
        "name",
        "repository",
        "source",
        "workspace",
        "x64",
    },
    "source_roots": {
        "arm64",
        "books",
        "kind",
        "label",
        "mac_tools",
        "name",
        "repository",
        "source",
        "workspace",
        "x64",
    },
    "validation": {
        "errors",
        "file_count",
        "uncompressed_bytes",
        "valid",
        "warnings",
        "zip_bytes",
    },
    "versions": {
        "architecture",
        "arm64",
        "darwin_swc_arm64",
        "darwin_swc_x64",
        "frontend",
        "mac",
        "mac_arm64",
        "mac_node",
        "mac_python",
        "mac_x64",
        "macos",
        "next",
        "nextjs",
        "node",
        "npm",
        "platform",
        "python",
        "react",
        "swc_arm64",
        "swc_x64",
        "version",
        "windows",
        "windows_node",
        "windows_python",
        "x64",
    },
}
_DROP_METADATA_VALUE = object()


class ReleaseError(RuntimeError):
    """A concise, expected release-helper failure."""


@dataclass(frozen=True)
class PayloadSource:
    """A source path and its normalized release-relative destination."""

    source: Path
    destination: str
    excluded_names: tuple[str, ...] = ()
    excluded_suffixes: tuple[str, ...] = ()
    excluded_directory_names: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, object]:
        return {
            "source": str(self.source),
            "destination": self.destination,
            "excluded_names": list(self.excluded_names),
            "excluded_suffixes": list(self.excluded_suffixes),
            "excluded_directory_names": list(self.excluded_directory_names),
        }


@dataclass(frozen=True)
class ValidationReport:
    """Semantic validation result for one release ZIP."""

    valid: bool
    errors: tuple[str, ...]
    zip_bytes: int
    sha256: str
    file_count: int
    uncompressed_bytes: int

    def to_dict(self) -> dict[str, object]:
        return {
            "valid": self.valid,
            "errors": list(self.errors),
            "zip_bytes": self.zip_bytes,
            "sha256": self.sha256,
            "file_count": self.file_count,
            "uncompressed_bytes": self.uncompressed_bytes,
        }


@dataclass(frozen=True)
class _CentralDirectory:
    offset: int
    size: int
    entries: int
    offset_adjustment: int


@dataclass(frozen=True)
class _CentralEntry:
    name: str
    version_made_by: int
    flags: int
    compression: int
    crc32: int
    compressed_size: int
    uncompressed_size: int
    external_attributes: int
    local_header_offset: int

    @property
    def is_directory(self) -> bool:
        return self.name.endswith("/")


def _load_pack_paths(repo_root: Path) -> ModuleType:
    module_path = repo_root / "app" / "backend" / "pack_paths.py"
    try:
        resolved_module = module_path.resolve(strict=True)
    except FileNotFoundError as exc:
        raise ReleaseError("canonical pack path map is missing") from exc
    try:
        resolved_module.relative_to(repo_root)
    except ValueError as exc:
        raise ValueError("canonical pack path map escapes repository") from exc
    spec = importlib.util.spec_from_file_location("_medos_release_pack_paths", resolved_module)
    if spec is None or spec.loader is None:
        raise ReleaseError("canonical pack path map cannot be loaded")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _normalize_destination(raw_path: str) -> str:
    normalized = raw_path.replace("\\", "/")
    destination = PurePosixPath(normalized)
    windows_destination = PureWindowsPath(raw_path)
    if (
        not normalized
        or destination.is_absolute()
        or windows_destination.is_absolute()
        or windows_destination.drive
        or any(part in ("", ".", "..") for part in destination.parts)
    ):
        raise ValueError("canonical payload path escapes repository")
    return destination.as_posix()


def _repository_source(
    repo_root: Path,
    destination: str,
    *,
    relocated_data_root: Path | None = None,
) -> Path:
    candidate = (repo_root / Path(*PurePosixPath(destination).parts)).resolve(strict=False)
    try:
        candidate.relative_to(repo_root)
    except ValueError as exc:
        parts = PurePosixPath(destination).parts
        if relocated_data_root is None or not parts or parts[0] != "data":
            raise ValueError("canonical payload path escapes repository") from exc
        data_root = Path(relocated_data_root).resolve(strict=True)
        candidate = (data_root / Path(*parts[1:])).resolve(strict=False)
        try:
            candidate.relative_to(data_root)
        except ValueError as relocated_error:
            raise ValueError(
                "canonical relocated data path escapes its reserved root"
            ) from relocated_error
    return candidate


def discover_payload_sources(
    repo_root: Path,
    books_path: Path,
    *,
    relocated_data_root: Path | None = None,
) -> list[PayloadSource]:
    """Return present canonical payload roots plus release-specific additions."""

    repo = Path(repo_root).resolve(strict=True)
    if not repo.is_dir():
        raise ReleaseError("repository root is not a directory")
    books = Path(books_path).resolve(strict=True)
    if not books.is_dir():
        raise ReleaseError("books source is not a directory")
    relocated_data = (
        Path(relocated_data_root).resolve(strict=True)
        if relocated_data_root is not None
        else None
    )
    if relocated_data is not None and not relocated_data.is_dir():
        raise ReleaseError("relocated data source is not a directory")

    pack_paths = _load_pack_paths(repo)
    path_map = getattr(pack_paths, "PACK_TORRENT_PATHS", None)
    if not isinstance(path_map, Mapping):
        raise ReleaseError("canonical pack path map is invalid")

    excluded_names = tuple(
        sorted(
            _UNIVERSAL_EXCLUDED_NAMES
            | {str(name) for name in getattr(pack_paths, "EXCLUDE_NAMES", ())}
        )
    )
    excluded_suffixes = tuple(
        sorted(str(suffix) for suffix in getattr(pack_paths, "EXCLUDE_SUFFIXES", ()))
    )
    excluded_directory_names = tuple(
        sorted(str(name) for name in getattr(pack_paths, "EXCLUDE_DIR_NAMES", ()))
    )

    discovered: dict[str, PayloadSource] = {}
    excluded_names_lower = {name.lower() for name in excluded_names}
    excluded_suffixes_lower = tuple(suffix.lower() for suffix in excluded_suffixes)
    excluded_directories_lower = {name.lower() for name in excluded_directory_names}

    def add_repository_path(raw_path: str) -> None:
        destination = _normalize_destination(raw_path)
        if destination == "data/books":
            return
        destination_parts = PurePosixPath(destination).parts
        basename = destination_parts[-1].lower()
        if (
            basename in excluded_names_lower
            or basename.endswith(excluded_suffixes_lower)
            or any(part.lower() in excluded_directories_lower for part in destination_parts)
        ):
            return
        source = _repository_source(
            repo,
            destination,
            relocated_data_root=relocated_data,
        )
        if not source.exists():
            return
        discovered[destination] = PayloadSource(
            source=source,
            destination=destination,
            excluded_names=excluded_names,
            excluded_suffixes=excluded_suffixes,
            excluded_directory_names=excluded_directory_names,
        )

    paths_for_pack = getattr(pack_paths, "paths_for_pack", None)
    for pack_id in sorted(str(key) for key in path_map):
        raw_paths = paths_for_pack(pack_id, repo) if callable(paths_for_pack) else path_map[pack_id]
        for raw_path in raw_paths:
            add_repository_path(str(raw_path))

    data_root = _repository_source(
        repo,
        "data",
        relocated_data_root=relocated_data,
    )
    if data_root.is_dir():
        for folder in sorted(data_root.glob("mehlman-*"), key=lambda path: path.name):
            matching_database = folder / f"{folder.name}.db"
            if (
                folder.is_dir()
                and matching_database.is_file()
                and matching_database.stat().st_size > 0
            ):
                add_repository_path(f"data/{folder.name}")

    discovered["data/books"] = PayloadSource(
        source=books,
        destination="data/books",
        excluded_names=excluded_names,
        excluded_suffixes=excluded_suffixes,
        excluded_directory_names=excluded_directory_names,
    )

    loose_media = _repository_source(
        repo,
        "data/anki/collection.media",
        relocated_data_root=relocated_data,
    )
    if loose_media.is_dir():
        discovered["data/anki/collection.media"] = PayloadSource(
            source=loose_media,
            destination="data/anki/collection.media",
            excluded_names=excluded_names,
            excluded_suffixes=excluded_suffixes,
            excluded_directory_names=tuple(
                name for name in excluded_directory_names if name != "collection.media"
            ),
        )

    return [discovered[destination] for destination in sorted(discovered)]


def _parse_env_assignment(line: str) -> tuple[str, str] | None:
    candidate = line.strip()
    if not candidate or candidate.startswith("#") or "=" not in candidate:
        return None
    if candidate.startswith("export "):
        candidate = candidate[7:].lstrip()
    key, value = candidate.split("=", 1)
    key = key.strip()
    if not _ENV_KEY_RE.fullmatch(key):
        return None
    return key, value.strip()


def _unquote_env_value(value: str) -> str:
    if len(value) >= 2 and value[0] == value[-1] and value[0] in ("'", '"'):
        return value[1:-1]
    return value


def write_sanitized_env(source_env: Path, destination: Path, session_secret: str) -> None:
    """Write the small private allowlist needed by a portable release."""

    if not session_secret or "\n" in session_secret or "\r" in session_secret:
        raise ValueError("session secret is invalid")
    source = Path(source_env)
    try:
        lines = source.read_text(encoding="utf-8-sig").splitlines()
    except OSError as exc:
        raise ReleaseError("source environment cannot be read") from exc

    utd_password = ""
    for line in lines:
        parsed = _parse_env_assignment(line)
        if parsed is None:
            continue
        key, raw_value = parsed
        if key == "UTD_PASSWORD":
            value = _unquote_env_value(raw_value)
            if "\n" in value or "\r" in value:
                raise ValueError("UpToDate password is invalid")
            if _DRIVE_PATH_RE.match(value):
                raise ValueError("UpToDate password is invalid")
            utd_password = raw_value

    output_lines = [
        f"UTD_PASSWORD={utd_password}",
        f"MEDOS_SESSION_SECRET={session_secret}",
    ]

    target = Path(destination)
    target.parent.mkdir(parents=True, exist_ok=True)
    try:
        target.write_text("\n".join(output_lines) + "\n", encoding="utf-8", newline="\n")
    except OSError as exc:
        raise ReleaseError("sanitized environment cannot be written") from exc


def _metadata_key_is_sensitive(key: object) -> bool:
    normalized = re.sub(r"[^a-z0-9]+", "_", str(key).lower()).strip("_")
    return any(fragment in normalized for fragment in _SENSITIVE_METADATA_FRAGMENTS)


def _metadata_string_is_private(value: str) -> bool:
    stripped = value.strip().strip("'\"")
    return bool(
        _EMBEDDED_DRIVE_PATH_RE.search(stripped)
        or stripped.startswith(("/", "\\\\", "//"))
        or _CREDENTIAL_VALUE_RE.search(stripped)
    )


def _sanitize_metadata(
    value: object,
    *,
    _top_level: bool = True,
    _section: str | None = None,
) -> object:
    if isinstance(value, Mapping):
        if not _top_level and _section is None:
            return _DROP_METADATA_VALUE
        sanitized: dict[str, object] = {}
        for key, item in value.items():
            string_key = str(key)
            if _top_level and string_key not in _SAFE_METADATA_TOP_LEVEL_KEYS:
                continue
            if (
                not _top_level
                and string_key not in _SAFE_METADATA_SECTION_KEYS[_section]
            ):
                continue
            if _metadata_key_is_sensitive(string_key):
                continue
            child_section = (
                string_key
                if _top_level and string_key in _SAFE_METADATA_SECTION_KEYS
                else _section
            )
            sanitized_item = _sanitize_metadata(
                item,
                _top_level=False,
                _section=child_section,
            )
            if sanitized_item is not _DROP_METADATA_VALUE:
                sanitized[string_key] = sanitized_item
        return sanitized
    if isinstance(value, (list, tuple)):
        sanitized_items: list[object] = []
        for item in value:
            sanitized_item = _sanitize_metadata(
                item,
                _top_level=False,
                _section=_section,
            )
            if sanitized_item is not _DROP_METADATA_VALUE:
                sanitized_items.append(sanitized_item)
        return sanitized_items
    if isinstance(value, Path):
        value = str(value)
    if isinstance(value, str):
        return _DROP_METADATA_VALUE if _metadata_string_is_private(value) else value
    if value is None or isinstance(value, (int, float, bool)):
        return value
    raise TypeError("release metadata contains a non-JSON value")


def _iter_stage_files(stage_root: Path) -> Iterator[tuple[Path, PurePosixPath]]:
    stack: list[tuple[Path, PurePosixPath]] = [(stage_root, PurePosixPath())]
    visited_directories: set[tuple[int, int]] = set()
    while stack:
        directory, relative_directory = stack.pop()
        stat_result = directory.stat()
        identity = (stat_result.st_dev, stat_result.st_ino)
        if identity in visited_directories:
            continue
        visited_directories.add(identity)
        with os.scandir(directory) as entries:
            ordered = sorted(entries, key=lambda entry: entry.name)
        for entry in reversed(ordered):
            relative_path = relative_directory / entry.name
            if entry.is_dir(follow_symlinks=True):
                stack.append((Path(entry.path), relative_path))
            elif entry.is_file(follow_symlinks=True):
                yield Path(entry.path), relative_path


def build_payload_manifest(
    stage_root: Path, metadata: dict[str, object]
) -> dict[str, object]:
    """Build non-self-referential payload counts merged with safe metadata."""

    stage = Path(stage_root).resolve(strict=True)
    if not stage.is_dir():
        raise ReleaseError("stage root is not a directory")
    file_count = 0
    uncompressed_bytes = 0
    for file_path, relative_path in _iter_stage_files(stage):
        if relative_path.as_posix() == MANIFEST_NAME:
            continue
        file_count += 1
        uncompressed_bytes += file_path.stat().st_size

    safe_metadata = _sanitize_metadata(metadata)
    if not isinstance(safe_metadata, dict):
        raise TypeError("release metadata must be an object")
    manifest: dict[str, object] = dict(safe_metadata)
    manifest["payload"] = {
        "file_count": file_count,
        "uncompressed_bytes": uncompressed_bytes,
    }
    json.dumps(manifest, allow_nan=False)
    return manifest


def _read_exact(handle: object, size: int, error: str) -> bytes:
    data = handle.read(size)
    if len(data) != size:
        raise ReleaseError(error)
    return data


def _has_signature(handle: object, offset: int, signature: int) -> bool:
    if offset < 0:
        return False
    handle.seek(offset)
    return handle.read(4) == struct.pack("<I", signature)


def _find_eocd(handle: object, archive_size: int) -> tuple[int, bytes]:
    if archive_size < 22:
        raise ReleaseError("ZIP end record is missing")
    tail_size = min(archive_size, _MAX_EOCD_SEARCH)
    handle.seek(archive_size - tail_size)
    tail = _read_exact(handle, tail_size, "ZIP end record cannot be read")
    signature = struct.pack("<I", _EOCD_SIGNATURE)
    cursor = len(tail)
    while True:
        cursor = tail.rfind(signature, 0, cursor)
        if cursor < 0:
            raise ReleaseError("ZIP end record is missing")
        if cursor + 22 <= len(tail):
            comment_length = struct.unpack_from("<H", tail, cursor + 20)[0]
            if cursor + 22 + comment_length == len(tail):
                return archive_size - tail_size + cursor, tail[cursor:]


def _resolve_central_offset(
    handle: object,
    *,
    declared_offset: int,
    central_size: int,
    record_offset: int,
) -> tuple[int, int]:
    if declared_offset < 0 or central_size < 0:
        raise ReleaseError("ZIP central directory values are invalid")
    adjusted_offset = record_offset - central_size
    candidates = (
        (declared_offset, 0),
        (adjusted_offset, adjusted_offset - declared_offset),
    )
    for actual_offset, adjustment in candidates:
        if actual_offset < 0 or actual_offset + central_size > record_offset:
            continue
        if central_size == 0 or _has_signature(handle, actual_offset, _CENTRAL_SIGNATURE):
            return actual_offset, adjustment
    raise ReleaseError("ZIP central directory offset is invalid")


def _read_central_directory(handle: object, archive_size: int) -> _CentralDirectory:
    eocd_offset, eocd = _find_eocd(handle, archive_size)
    (
        disk_number,
        central_disk,
        disk_entries,
        total_entries,
        central_size32,
        central_offset32,
    ) = struct.unpack_from("<HHHHII", eocd, 4)
    if disk_number != 0 or central_disk != 0 or disk_entries != total_entries:
        raise ReleaseError("multi-disk ZIP archives are unsupported")

    needs_zip64 = (
        total_entries == 0xFFFF
        or central_size32 == 0xFFFFFFFF
        or central_offset32 == 0xFFFFFFFF
    )
    if not needs_zip64:
        actual_offset, adjustment = _resolve_central_offset(
            handle,
            declared_offset=central_offset32,
            central_size=central_size32,
            record_offset=eocd_offset,
        )
        return _CentralDirectory(actual_offset, central_size32, total_entries, adjustment)

    locator_offset = eocd_offset - 20
    handle.seek(locator_offset)
    locator = _read_exact(handle, 20, "Zip64 locator is missing")
    signature, zip64_disk, zip64_offset, total_disks = struct.unpack("<IIQI", locator)
    if signature != _ZIP64_LOCATOR_SIGNATURE:
        raise ReleaseError("Zip64 locator is missing")
    if zip64_disk != 0 or total_disks != 1:
        raise ReleaseError("multi-disk Zip64 archives are unsupported")
    if zip64_offset < 0 or zip64_offset + 56 > locator_offset:
        raise ReleaseError("Zip64 end record offset is invalid")
    handle.seek(zip64_offset)
    fixed = _read_exact(handle, 56, "Zip64 end record is truncated")
    (
        signature,
        record_size,
        _version_made,
        _version_needed,
        disk_number,
        central_disk,
        disk_entries64,
        total_entries64,
        central_size64,
        central_offset64,
    ) = struct.unpack("<IQHHIIQQQQ", fixed)
    if signature != _ZIP64_EOCD_SIGNATURE or record_size < 44:
        raise ReleaseError("Zip64 end record is invalid")
    if zip64_offset + 12 + record_size > locator_offset:
        raise ReleaseError("Zip64 end record length is invalid")
    if disk_number != 0 or central_disk != 0 or disk_entries64 != total_entries64:
        raise ReleaseError("multi-disk Zip64 archives are unsupported")
    actual_offset, adjustment = _resolve_central_offset(
        handle,
        declared_offset=central_offset64,
        central_size=central_size64,
        record_offset=zip64_offset,
    )
    return _CentralDirectory(actual_offset, central_size64, total_entries64, adjustment)


def _decode_member_name(raw_name: bytes, flags: int) -> str:
    encoding = "utf-8" if flags & 0x800 else "cp437"
    try:
        return raw_name.decode(encoding)
    except UnicodeDecodeError as exc:
        raise ReleaseError("ZIP member name encoding is invalid") from exc


def _zip64_values(
    extra: bytes,
    *,
    uncompressed_size: int,
    compressed_size: int,
    local_offset: int,
    disk_number: int,
) -> tuple[int, int, int, int]:
    needs = (
        uncompressed_size == 0xFFFFFFFF,
        compressed_size == 0xFFFFFFFF,
        local_offset == 0xFFFFFFFF,
        disk_number == 0xFFFF,
    )
    if not any(needs):
        return uncompressed_size, compressed_size, local_offset, disk_number
    cursor = 0
    zip64_payload: bytes | None = None
    while cursor + 4 <= len(extra):
        field_id, field_size = struct.unpack_from("<HH", extra, cursor)
        cursor += 4
        end = cursor + field_size
        if end > len(extra):
            raise ReleaseError("ZIP central extra field is truncated")
        if field_id == 0x0001:
            zip64_payload = extra[cursor:end]
            break
        cursor = end
    if zip64_payload is None:
        raise ReleaseError("Zip64 central values are missing")
    cursor = 0
    values = [uncompressed_size, compressed_size, local_offset, disk_number]
    widths = (8, 8, 8, 4)
    for index, (needed, width) in enumerate(zip(needs, widths)):
        if not needed:
            continue
        if cursor + width > len(zip64_payload):
            raise ReleaseError("Zip64 central values are truncated")
        values[index] = int.from_bytes(zip64_payload[cursor : cursor + width], "little")
        cursor += width
    return values[0], values[1], values[2], values[3]


def _iter_central_entries(handle: object, central: _CentralDirectory) -> Iterator[_CentralEntry]:
    cursor = central.offset
    central_end = central.offset + central.size
    for _ in range(central.entries):
        if cursor + 46 > central_end:
            raise ReleaseError("ZIP central directory is truncated")
        handle.seek(cursor)
        fixed = _read_exact(handle, 46, "ZIP central entry is truncated")
        if struct.unpack_from("<I", fixed)[0] != _CENTRAL_SIGNATURE:
            raise ReleaseError("ZIP central entry signature is invalid")
        version_made_by = struct.unpack_from("<H", fixed, 4)[0]
        flags, compression = struct.unpack_from("<HH", fixed, 8)
        crc32, compressed_size, uncompressed_size = struct.unpack_from("<III", fixed, 16)
        name_length, extra_length, comment_length, disk_number = struct.unpack_from(
            "<HHHH", fixed, 28
        )
        external_attributes, local_offset = struct.unpack_from("<II", fixed, 38)
        variable_size = name_length + extra_length + comment_length
        entry_end = cursor + 46 + variable_size
        if entry_end > central_end:
            raise ReleaseError("ZIP central entry length is invalid")
        raw_name = _read_exact(handle, name_length, "ZIP member name is truncated")
        extra = _read_exact(handle, extra_length, "ZIP central extra field is truncated")
        if comment_length:
            handle.seek(comment_length, os.SEEK_CUR)
        uncompressed_size, compressed_size, local_offset, disk_number = _zip64_values(
            extra,
            uncompressed_size=uncompressed_size,
            compressed_size=compressed_size,
            local_offset=local_offset,
            disk_number=disk_number,
        )
        if disk_number != 0:
            raise ReleaseError("multi-disk ZIP members are unsupported")
        yield _CentralEntry(
            name=_decode_member_name(raw_name, flags),
            version_made_by=version_made_by,
            flags=flags,
            compression=compression,
            crc32=crc32,
            compressed_size=compressed_size,
            uncompressed_size=uncompressed_size,
            external_attributes=external_attributes,
            local_header_offset=local_offset + central.offset_adjustment,
        )
        cursor = entry_end

    _validate_central_trailer(handle, cursor, central_end)


def _validate_central_trailer(handle: object, cursor: int, central_end: int) -> None:
    if cursor == central_end:
        return
    handle.seek(cursor)
    remainder = central_end - cursor
    if remainder < 6:
        raise ReleaseError("ZIP central directory entry count is invalid")
    header = _read_exact(handle, 6, "ZIP central directory trailer is truncated")
    signature, data_size = struct.unpack("<IH", header)
    if signature != _DIGITAL_SIGNATURE or 6 + data_size != remainder:
        raise ReleaseError("ZIP central directory entry count is invalid")


def _is_executable_member(member_name: str) -> bool:
    normalized = member_name.replace("\\", "/")
    lower = normalized.lower()
    basename = PurePosixPath(lower).name
    if lower.endswith((".sh", ".command")):
        return True
    if ".app/contents/macos/" in lower:
        return True
    if "/mac-tools/" not in lower:
        return False
    if "/bin/" in lower:
        return True
    if basename in {"node", "npm", "npx", "corepack", "dyld", "ld.so"}:
        return True
    if re.fullmatch(r"python(?:\d+(?:\.\d+)*)?", basename):
        return True
    return lower.endswith((".dylib", ".node", ".so")) or ".so." in basename


def _unix_external_attributes(member_name: str) -> int:
    if member_name.endswith("/"):
        return ((stat.S_IFDIR | 0o755) << 16) | 0x10
    permissions = 0o755 if _is_executable_member(member_name) else 0o644
    return (stat.S_IFREG | permissions) << 16


def patch_zip_unix_modes(zip_path: Path) -> None:
    """Patch only creator and external-attribute central-directory fields in place."""

    archive = Path(zip_path)
    before_size = archive.stat().st_size
    with archive.open("r+b", buffering=0) as handle:
        central = _read_central_directory(handle, before_size)
        cursor = central.offset
        central_end = central.offset + central.size
        entries_seen = 0
        while entries_seen < central.entries:
            if cursor + 46 > central_end:
                raise ReleaseError("ZIP central directory is truncated")
            handle.seek(cursor)
            fixed = _read_exact(handle, 46, "ZIP central entry is truncated")
            if struct.unpack_from("<I", fixed)[0] != _CENTRAL_SIGNATURE:
                raise ReleaseError("ZIP central entry signature is invalid")
            flags = struct.unpack_from("<H", fixed, 8)[0]
            name_length, extra_length, comment_length = struct.unpack_from("<HHH", fixed, 28)
            entry_size = 46 + name_length + extra_length + comment_length
            if cursor + entry_size > central_end:
                raise ReleaseError("ZIP central entry length is invalid")
            raw_name = _read_exact(handle, name_length, "ZIP member name is truncated")
            member_name = _decode_member_name(raw_name, flags)
            handle.seek(cursor + 5)
            handle.write(b"\x03")
            handle.seek(cursor + 38)
            handle.write(struct.pack("<I", _unix_external_attributes(member_name)))
            cursor += entry_size
            entries_seen += 1
        _validate_central_trailer(handle, cursor, central_end)
    if archive.stat().st_size != before_size:
        raise ReleaseError("ZIP length changed during metadata patch")


def _stream_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while True:
            chunk = handle.read(_HASH_CHUNK_SIZE)
            if not chunk:
                break
            digest.update(chunk)
    return digest.hexdigest()


def _read_member_bytes(handle: object, entry: _CentralEntry, limit: int) -> bytes:
    if entry.flags & 0x1:
        raise ReleaseError("encrypted ZIP members are unsupported")
    if entry.uncompressed_size > limit:
        raise ReleaseError("release metadata member is too large")
    handle.seek(entry.local_header_offset)
    fixed = _read_exact(handle, 30, "ZIP local header is truncated")
    if struct.unpack_from("<I", fixed)[0] != _LOCAL_SIGNATURE:
        raise ReleaseError("ZIP local header signature is invalid")
    name_length, extra_length = struct.unpack_from("<HH", fixed, 26)
    handle.seek(name_length + extra_length, os.SEEK_CUR)

    remaining = entry.compressed_size
    output = bytearray()
    checksum = 0
    decompressor = zlib.decompressobj(-15) if entry.compression == 8 else None
    if entry.compression not in (0, 8):
        raise ReleaseError("release metadata uses unsupported ZIP compression")
    try:
        while remaining:
            chunk = _read_exact(
                handle,
                min(_HASH_CHUNK_SIZE, remaining),
                "ZIP member payload is truncated",
            )
            remaining -= len(chunk)
            decoded = (
                decompressor.decompress(chunk, limit + 1 - len(output))
                if decompressor
                else chunk
            )
            output.extend(decoded)
            if len(output) > limit:
                raise ReleaseError("release metadata member is too large")
        if decompressor:
            output.extend(decompressor.flush(limit + 1 - len(output)))
    except zlib.error as exc:
        raise ReleaseError("ZIP member compression stream is invalid") from exc
    if len(output) != entry.uncompressed_size:
        raise ReleaseError("ZIP member size does not match central directory")
    checksum = zlib.crc32(output, checksum) & 0xFFFFFFFF
    if checksum != entry.crc32:
        raise ReleaseError("ZIP member checksum is invalid")
    return bytes(output)


def _member_is_forbidden(member_name: str) -> bool:
    if "\\" in member_name or member_name.startswith("/"):
        return True
    path = PurePosixPath(member_name)
    if not path.parts or any(part in ("", ".", "..") for part in path.parts):
        return True
    if path.parts[0] != "MedOS":
        return True
    lowered_parts = tuple(part.lower() for part in path.parts)
    if any(part in _FORBIDDEN_SEGMENTS for part in lowered_parts):
        return True
    basename = lowered_parts[-1]
    if basename in _UNIVERSAL_EXCLUDED_NAMES:
        return True
    if (
        basename == "_search_regression_snapshot.json"
        or basename == "conftest.py"
        or (basename.startswith("test_") and basename.endswith(".py"))
        or basename.endswith("_test.py")
    ):
        return True
    if basename == ".env" and member_name not in _ALLOWED_ENV_MEMBERS:
        return True
    allowed_python_zip = bool(
        re.fullmatch(r"medos/tools/python/python\d+\.zip", member_name.lower())
    )
    if basename.startswith(".env.") or (
        basename.endswith(_FORBIDDEN_FILE_SUFFIXES) and not allowed_python_zip
    ):
        return True
    if "phone" in basename and basename.endswith((".md", ".txt", ".zip")):
        return True
    return False


def _manifest_has_archive_hash(value: object) -> bool:
    if isinstance(value, Mapping):
        for key, child in value.items():
            normalized = re.sub(r"[^a-z0-9]+", "_", str(key).lower()).strip("_")
            if any(
                digest in normalized
                for digest in ("checksum", "digest", "hash", "sha")
            ):
                return True
            if _manifest_has_archive_hash(child):
                return True
    elif isinstance(value, list):
        return any(_manifest_has_archive_hash(child) for child in value)
    return False


def _validate_sanitized_env(content: bytes) -> bool:
    try:
        lines = content.decode("utf-8-sig").splitlines()
    except UnicodeDecodeError:
        return False
    required_keys = {"UTD_PASSWORD", "MEDOS_SESSION_SECRET"}
    assignments: dict[str, str] = {}
    for line in lines:
        if not line.strip():
            return False
        parsed = _parse_env_assignment(line)
        if parsed is None:
            return False
        key, raw_value = parsed
        if key not in required_keys or key in assignments:
            return False
        value = _unquote_env_value(raw_value)
        if _DRIVE_PATH_RE.match(value):
            return False
        assignments[key] = value
    return (
        set(assignments) == required_keys
        and bool(assignments["MEDOS_SESSION_SECRET"])
    )


def _add_validation_error(errors: list[str], message: str) -> None:
    if message in errors:
        return
    if len(errors) < _VALIDATION_ERROR_LIMIT:
        errors.append(message)
        return
    limit_message = "validation error limit reached"
    if errors[-1] != limit_message:
        errors[-1] = limit_message


def inspect_release_zip(zip_path: Path) -> ValidationReport:
    """Stream central metadata and selected small members to validate a release."""

    archive = Path(zip_path)
    archive_size = archive.stat().st_size
    errors: list[str] = []
    file_count = 0
    uncompressed_bytes = 0
    payload_file_count = 0
    payload_uncompressed_bytes = 0
    seen_required: set[str] = set()
    app_executables: set[str] = set()
    manifest_entry: _CentralEntry | None = None
    plist_entries: list[_CentralEntry] = []
    env_entries: list[_CentralEntry] = []

    try:
        with archive.open("rb") as handle:
            central = _read_central_directory(handle, archive_size)
            for entry in _iter_central_entries(handle, central):
                name = entry.name
                if _member_is_forbidden(name):
                    _add_validation_error(errors, "forbidden archive member detected")
                if name in _REQUIRED_RELEASE_MEMBERS:
                    seen_required.add(name)
                creator = entry.version_made_by >> 8
                mode = (entry.external_attributes >> 16) & 0xFFFF
                expected_permissions = 0o755 if (
                    entry.is_directory or _is_executable_member(name)
                ) else 0o644
                if creator != 3:
                    _add_validation_error(errors, "archive member lacks Unix creator metadata")
                if stat.S_IMODE(mode) != expected_permissions:
                    if ".app/Contents/MacOS/" in name and not entry.is_directory:
                        _add_validation_error(errors, "application launcher is not executable")
                    else:
                        _add_validation_error(errors, "archive member has incorrect Unix mode")
                if entry.is_directory:
                    if stat.S_IFMT(mode) != stat.S_IFDIR:
                        _add_validation_error(
                            errors, "archive directory lacks directory file type"
                        )
                    continue
                if stat.S_IFMT(mode) != stat.S_IFREG:
                    _add_validation_error(errors, "archive file lacks regular-file type")
                file_count += 1
                uncompressed_bytes += entry.uncompressed_size
                if name != "MedOS/release-manifest.json":
                    payload_file_count += 1
                    payload_uncompressed_bytes += entry.uncompressed_size
                if name == "MedOS/release-manifest.json":
                    if manifest_entry is None:
                        manifest_entry = entry
                    else:
                        _add_validation_error(
                            errors, "selected metadata member limit exceeded"
                        )
                elif name.endswith(".app/Contents/Info.plist"):
                    if len(plist_entries) < _SELECTED_APP_MEMBER_LIMIT:
                        plist_entries.append(entry)
                    else:
                        _add_validation_error(
                            errors, "selected metadata member limit exceeded"
                        )
                elif ".app/Contents/MacOS/" in name:
                    if (
                        name in app_executables
                        or len(app_executables) < _SELECTED_APP_MEMBER_LIMIT
                    ):
                        app_executables.add(name)
                    else:
                        _add_validation_error(
                            errors, "selected metadata member limit exceeded"
                        )
                elif name in _ALLOWED_ENV_MEMBERS:
                    if len(env_entries) < _SELECTED_ENV_MEMBER_LIMIT:
                        env_entries.append(entry)
                    else:
                        _add_validation_error(
                            errors, "selected metadata member limit exceeded"
                        )

            for missing in sorted(_REQUIRED_RELEASE_MEMBERS - seen_required):
                _add_validation_error(
                    errors, f"required release member is missing: {missing}"
                )

            if manifest_entry is not None:
                try:
                    manifest = json.loads(
                        _read_member_bytes(handle, manifest_entry, _SMALL_MEMBER_LIMIT)
                    )
                    if not isinstance(manifest, dict):
                        raise ValueError
                    if _manifest_has_archive_hash(manifest):
                        _add_validation_error(
                            errors, "internal manifest contains an archive hash"
                        )
                    payload = manifest.get("payload")
                    if not isinstance(payload, dict):
                        _add_validation_error(
                            errors, "internal manifest payload inventory is missing"
                        )
                    elif (
                        payload.get("file_count") != payload_file_count
                        or payload.get("uncompressed_bytes") != payload_uncompressed_bytes
                    ):
                        _add_validation_error(
                            errors,
                            "internal manifest payload inventory does not match archive",
                        )
                except (ReleaseError, UnicodeDecodeError, json.JSONDecodeError, ValueError):
                    _add_validation_error(errors, "internal release manifest is invalid")

            for plist_entry in plist_entries:
                try:
                    plist = plistlib.loads(
                        _read_member_bytes(handle, plist_entry, _SMALL_MEMBER_LIMIT)
                    )
                    executable = plist.get("CFBundleExecutable") if isinstance(plist, dict) else None
                    if not isinstance(executable, str) or not executable:
                        raise ValueError
                    bundle_root = plist_entry.name[: -len("Contents/Info.plist")]
                    executable_member = f"{bundle_root}Contents/MacOS/{executable}"
                    if executable_member not in app_executables:
                        raise ValueError
                except (ReleaseError, plistlib.InvalidFileException, ValueError):
                    _add_validation_error(errors, "application Info.plist is invalid")

            for env_entry in env_entries:
                try:
                    if not _validate_sanitized_env(
                        _read_member_bytes(handle, env_entry, _SMALL_MEMBER_LIMIT)
                    ):
                        _add_validation_error(
                            errors, "staged environment is not sanitized"
                        )
                except ReleaseError:
                    _add_validation_error(errors, "staged environment is invalid")
    except (OSError, ReleaseError) as exc:
        _add_validation_error(
            errors, str(exc).splitlines()[0] if str(exc) else "ZIP inspection failed"
        )

    return ValidationReport(
        valid=not errors,
        errors=tuple(errors),
        zip_bytes=archive_size,
        sha256=_stream_sha256(archive),
        file_count=file_count,
        uncompressed_bytes=uncompressed_bytes,
    )


def write_release_sidecars(
    zip_path: Path, metadata: dict[str, object]
) -> tuple[Path, Path]:
    """Write deterministic final-archive JSON and conventional SHA-256 sidecars."""

    archive = Path(zip_path)
    digest = _stream_sha256(archive)
    safe_metadata = _sanitize_metadata(metadata)
    if not isinstance(safe_metadata, dict):
        raise TypeError("release metadata must be an object")
    release_metadata = dict(safe_metadata)
    release_metadata["archive"] = {
        "filename": archive.name,
        "bytes": archive.stat().st_size,
        "sha256": digest,
    }
    release_path = archive.with_suffix(".release.json")
    sha_path = archive.with_suffix(".sha256")
    release_path.write_text(
        json.dumps(release_metadata, indent=2, sort_keys=True, allow_nan=False) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    sha_path.write_text(f"{digest}  {archive.name}\n", encoding="ascii", newline="\n")
    return release_path, sha_path


def generate_mac_bundles(stage_root: Path) -> None:
    """Generate the one Finder-launchable MedOS application bundle."""

    stage = Path(stage_root)
    icon_source = stage / "medos.icns"
    icon_payload = icon_source.read_bytes()
    if len(icon_payload) < 8 or icon_payload[:4] != b"icns":
        raise ReleaseError("MedOS macOS icon is invalid")
    bundles = (("MedOS.app", "MedOS", "org.medos.desktop", "mac/start.sh"),)
    for bundle_name, executable_name, identifier, launcher in bundles:
        contents = stage / bundle_name / "Contents"
        executable_path = contents / "MacOS" / executable_name
        resources = contents / "Resources"
        executable_path.parent.mkdir(parents=True, exist_ok=True)
        resources.mkdir(parents=True, exist_ok=True)
        script = (
            "#!/bin/sh\n"
            "SCRIPT_DIR=$(CDPATH= cd -- \"$(dirname -- \"$0\")\" && pwd)\n"
            f'exec /bin/sh "$SCRIPT_DIR/../../../{launcher}" "$@"\n'
        )
        executable_path.write_text(script, encoding="utf-8", newline="\n")
        executable_path.chmod(0o755)
        plist = {
            "CFBundleDevelopmentRegion": "en",
            "CFBundleExecutable": executable_name,
            "CFBundleIconFile": "MedOS.icns",
            "CFBundleIdentifier": identifier,
            "CFBundleInfoDictionaryVersion": "6.0",
            "CFBundleName": executable_name,
            "CFBundlePackageType": "APPL",
            "CFBundleShortVersionString": "1.0",
            "CFBundleVersion": "1",
        }
        contents.mkdir(parents=True, exist_ok=True)
        (contents / "Info.plist").write_bytes(
            plistlib.dumps(plist, fmt=plistlib.FMT_XML, sort_keys=True)
        )
        (contents / "PkgInfo").write_bytes(b"APPL????")
        (resources / "MedOS.icns").write_bytes(icon_payload)


def _write_json(path: Path, value: object, *, sanitize: bool = True) -> None:
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    safe_value = _sanitize_metadata(value) if sanitize else value
    target.write_text(
        json.dumps(safe_value, indent=2, sort_keys=True, allow_nan=False) + "\n",
        encoding="utf-8",
        newline="\n",
    )


class _ArgumentParser(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        raise ReleaseError(message)


def _build_parser() -> argparse.ArgumentParser:
    parser = _ArgumentParser(prog="universal_release.py", add_help=True)
    subparsers = parser.add_subparsers(dest="command", required=True)

    sources = subparsers.add_parser("sources")
    sources.add_argument("--repo", type=Path, required=True)
    sources.add_argument("--books", type=Path, required=True)

    sanitize_env = subparsers.add_parser("sanitize-env")
    sanitize_env.add_argument("--source", type=Path, required=True)
    sanitize_env.add_argument("--destination", type=Path, required=True)
    sanitize_env.add_argument("--session-secret", required=True)

    manifest = subparsers.add_parser("manifest")
    manifest.add_argument("--stage", type=Path, required=True)
    manifest.add_argument("--output", type=Path, required=True)
    manifest.add_argument("--metadata-json", type=Path, required=True)

    generate_bundles = subparsers.add_parser("generate-mac-bundles")
    generate_bundles.add_argument("--stage", type=Path, required=True)

    patch_modes = subparsers.add_parser("patch-modes")
    patch_modes.add_argument("--zip", type=Path, required=True)

    validate = subparsers.add_parser("validate")
    validate.add_argument("--zip", type=Path, required=True)
    validate.add_argument("--json-output", type=Path, required=True)

    sidecars = subparsers.add_parser("sidecars")
    sidecars.add_argument("--zip", type=Path, required=True)
    sidecars.add_argument("--metadata-json", type=Path, required=True)
    return parser


def _read_metadata(path: Path) -> dict[str, object]:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ReleaseError("metadata JSON cannot be read") from exc
    if not isinstance(value, dict):
        raise ReleaseError("metadata JSON must contain an object")
    return value


def main(argv: Sequence[str] | None = None) -> int:
    try:
        args = _build_parser().parse_args(argv)
        if args.command == "sources":
            payload = [source.to_dict() for source in discover_payload_sources(args.repo, args.books)]
            print(json.dumps(payload, sort_keys=True))
        elif args.command == "sanitize-env":
            write_sanitized_env(args.source, args.destination, args.session_secret)
            print(json.dumps({"destination": str(args.destination), "written": True}, sort_keys=True))
        elif args.command == "manifest":
            manifest = build_payload_manifest(args.stage, _read_metadata(args.metadata_json))
            _write_json(args.output, manifest)
            print(json.dumps({"output": str(args.output), "payload": manifest["payload"]}, sort_keys=True))
        elif args.command == "generate-mac-bundles":
            generate_mac_bundles(args.stage)
            print(json.dumps({"stage": str(args.stage), "written": True}, sort_keys=True))
        elif args.command == "patch-modes":
            patch_zip_unix_modes(args.zip)
            print(json.dumps({"patched": True, "zip": str(args.zip)}, sort_keys=True))
        elif args.command == "validate":
            report = inspect_release_zip(args.zip)
            _write_json(args.json_output, report.to_dict(), sanitize=False)
            if not report.valid:
                print("error: release ZIP validation failed", file=sys.stderr)
                return 1
            print(json.dumps(report.to_dict(), sort_keys=True))
        elif args.command == "sidecars":
            release_path, sha_path = write_release_sidecars(
                args.zip, _read_metadata(args.metadata_json)
            )
            print(
                json.dumps(
                    {"release_json": str(release_path), "sha256": str(sha_path)},
                    sort_keys=True,
                )
            )
        else:  # pragma: no cover - argparse enforces known commands.
            raise ReleaseError("unknown command")
        return 0
    except (ReleaseError, ValueError, TypeError, FileNotFoundError, OSError) as exc:
        message = str(exc).splitlines()[0] if str(exc) else "command failed"
        print(f"error: {message}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
