"""Create a portable, no-clobber hardlink mirror of the canonical books."""

from __future__ import annotations

import argparse
import contextlib
import ctypes
import errno
import hashlib
import io
import json
import os
import re
import sqlite3
import stat
import subprocess
import sys
import tempfile
import time
import unicodedata
import uuid
from collections.abc import Callable, Mapping
from ctypes import wintypes
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath
from urllib.parse import quote, urlencode

from app.backend.scripts import build_book_chapter_index as chapter_builder
from app.backend.scripts import build_global_search_index as global_search_builder
from app.backend.scripts.build_library_index import build_library_index

from setup_center.portable_paths import (
    LEGACY_BOOK_RENAMES,
    PortablePathError,
    portable_path_key,
    portable_relative_path,
)


_EXPECTED_LEGACY_RENAME_COUNT = 7
_RELEASE_ID_RE = re.compile(r"[a-z0-9][a-z0-9._-]*")
_BUILD_TOKEN_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9-]*")
_SHA256_RE = re.compile(r"[0-9a-f]{64}")
_RECEIPT_SCHEMA_VERSION = 2
_RECEIPT_NAME = "release-stage.json"
_RECEIPT_SIDECAR_NAME = "release-stage.json.sha256"
_INVALID_PDF_MANIFEST_SCHEMA_VERSION = 1
_INVALID_PDF_MANIFEST_MAX_BYTES = 1024 * 1024
_PDF_READABILITY_TIMEOUT_SECONDS = 20
_QUARANTINE_ROOT = PurePosixPath(".medos-quarantine/invalid-books")
_QUARANTINE_CATALOG = PurePosixPath(".medos-quarantine/invalid-books.json")
_MACRO_PHASES = (
    "validate source",
    "mirror all books",
    "build library index",
    "build chapter index",
    "build global search",
    "verify release",
    "finalize release",
)
_OVERRIDE_MAP = {
    "app/backend/library_index.sqlite3": "app/backend/library_index.sqlite3",
    "data/book_chapter_index.sqlite": "data/book_chapter_index.sqlite",
    "data/books": "data/books",
    "data/global_search.sqlite": "data/global_search.sqlite",
}
_DATABASE_PATHS = (
    "app/backend/library_index.sqlite3",
    "data/book_chapter_index.sqlite",
    "data/global_search.sqlite",
)
_IGNORED_LIBRARY_CACHE_ROOTS = frozenset((".thumbnails", "_thumbs"))


class StageError(RuntimeError):
    """Raised when a portable release stage cannot be constructed safely."""


@dataclass(frozen=True, slots=True)
class VolumeInfo:
    """Resolved filesystem identity used by the same-NTFS-volume guard."""

    identity: object
    filesystem: str | None
    mount: str | None = None


@dataclass(frozen=True, slots=True)
class StageProgress:
    """One stable, macro-level release staging progress update."""

    phase: str
    overall_percent: float
    completed: int
    total: int
    elapsed_seconds: float
    rate: float | None
    eta_seconds: float | None


@dataclass(frozen=True, slots=True)
class ReleaseStageReport:
    """Summary returned by the complete release-stage orchestration."""

    manifest_path: Path
    stage_root: Path
    release_id: str
    book_file_count: int
    book_bytes: int
    ignored_thumbnail_cache_file_count: int
    ignored_thumbnail_cache_bytes: int
    generated_database_bytes: int
    renamed_paths: tuple[tuple[PurePosixPath, PurePosixPath], ...]
    valid_pdf_count: int
    quarantined_pdf_count: int
    quarantined_pdf_bytes: int
    quarantined_pdfs: tuple[QuarantinedPdfRecord, ...]


@dataclass(frozen=True, slots=True)
class SourceFileRecord:
    """Canonical identity and its corresponding portable staged path."""

    canonical_path: PurePosixPath
    staged_path: PurePosixPath
    size: int
    mtime_ns: int
    device: int
    file_id: int


@dataclass(frozen=True, slots=True)
class QuarantinedPdfRecord:
    """One source PDF retained as raw bytes but excluded from search indexes."""

    relative_path: PurePosixPath
    quarantine_path: PurePosixPath
    size: int
    sha256: str
    reason: str
    probe_kind: str
    probe_timeout_seconds: int
    diagnostic: str
    mtime_ns: int
    device: int
    file_id: int


@dataclass(frozen=True, slots=True)
class PdfReadabilityProbe:
    """Typed result from the fixed production PDF open/page-count helper."""

    kind: str
    timeout_seconds: int
    diagnostic: str
    page_count: int | None = None


@dataclass(frozen=True, slots=True)
class _InvalidPdfDeclaration:
    relative_path: PurePosixPath
    size: int
    sha256: str
    reason: str


@dataclass(frozen=True, slots=True)
class HardlinkMirrorReport:
    """Serializable data describing the books portion of a UUID build stage."""

    build_root: Path
    release_id: str
    book_file_count: int
    book_bytes: int
    ignored_thumbnail_cache_file_count: int
    ignored_thumbnail_cache_bytes: int
    renamed_paths: tuple[tuple[PurePosixPath, PurePosixPath], ...]
    source_files: tuple[SourceFileRecord, ...]


@dataclass(frozen=True, slots=True)
class _IgnoredThumbnailCache:
    file_count: int = 0
    logical_bytes: int = 0


def _add_cleanup_note(primary: BaseException, cleanup: BaseException) -> None:
    try:
        primary.add_note(
            "mirror resource cleanup also failed: "
            f"{type(cleanup).__name__}: {cleanup}"
        )
    except BaseException:
        pass


class _PreservingExitStack(contextlib.ExitStack):
    """Close immediately without replacing an already-active primary failure."""

    def __exit__(self, exc_type, exc, traceback):
        try:
            return super().__exit__(exc_type, exc, traceback)
        except BaseException as cleanup:
            if exc is None:
                raise
            _add_cleanup_note(exc, cleanup)
            return False


class HardlinkMirrorLease(HardlinkMirrorReport):
    """Caller-owned mirror report retaining its validated filesystem guards.

    On Windows, sharing guards preserve the validated mirror invariants while the
    lease is open. POSIX retains no-follow identities but cannot exclude unlink or
    replacement, so its caller must also control external writers. Close the lease
    after downstream stage work; after close no point-in-time API can exclude later
    external mutation.
    """

    __slots__ = (
        "_resources",
        "_closed",
        "_output_bindings",
        "_output_directories",
        "_quarantined_pdfs",
        "_invalid_pdf_manifest_sha256",
        "_quarantine_catalog_sha256",
        "_quarantine_catalog_size",
        "_invalid_manifest_file",
    )

    def __init__(
        self,
        build_root: Path,
        release_id: str,
        book_file_count: int,
        book_bytes: int,
        ignored_thumbnail_cache_file_count: int,
        ignored_thumbnail_cache_bytes: int,
        renamed_paths: tuple[tuple[PurePosixPath, PurePosixPath], ...],
        source_files: tuple[SourceFileRecord, ...],
        *,
        _resources: contextlib.ExitStack,
        _output_bindings: tuple[
            tuple[_LockedDirectory, str, _LockedDirectory], ...
        ],
        _output_directories: Mapping[str, _LockedDirectory],
        _quarantined_pdfs: tuple[QuarantinedPdfRecord, ...] = (),
        _invalid_pdf_manifest_sha256: str | None = None,
        _quarantine_catalog_sha256: str | None = None,
        _quarantine_catalog_size: int = 0,
        _invalid_manifest_file: _LockedFile | None = None,
    ) -> None:
        super().__init__(
            build_root=build_root,
            release_id=release_id,
            book_file_count=book_file_count,
            book_bytes=book_bytes,
            ignored_thumbnail_cache_file_count=ignored_thumbnail_cache_file_count,
            ignored_thumbnail_cache_bytes=ignored_thumbnail_cache_bytes,
            renamed_paths=renamed_paths,
            source_files=source_files,
        )
        object.__setattr__(self, "_resources", _resources)
        object.__setattr__(self, "_closed", False)
        object.__setattr__(self, "_output_bindings", _output_bindings)
        object.__setattr__(self, "_output_directories", dict(_output_directories))
        object.__setattr__(self, "_quarantined_pdfs", _quarantined_pdfs)
        object.__setattr__(
            self,
            "_invalid_pdf_manifest_sha256",
            _invalid_pdf_manifest_sha256,
        )
        object.__setattr__(
            self,
            "_quarantine_catalog_sha256",
            _quarantine_catalog_sha256,
        )
        object.__setattr__(self, "_quarantine_catalog_size", _quarantine_catalog_size)
        object.__setattr__(self, "_invalid_manifest_file", _invalid_manifest_file)

    @property
    def closed(self) -> bool:
        """Whether this lease has released all retained filesystem guards."""

        return bool(getattr(self, "_closed", True))

    def _take_resources(self) -> contextlib.ExitStack | None:
        if self.closed:
            return None
        resources = getattr(self, "_resources", None)
        object.__setattr__(self, "_resources", None)
        object.__setattr__(self, "_closed", True)
        return resources

    def close(self) -> None:
        """Release all guards exactly once; explicit cleanup failures propagate."""

        resources = self._take_resources()
        if resources is not None:
            resources.close()

    def _assert_output_topology(self) -> None:
        if self.closed:
            raise StageError("hardlink mirror lease is already closed")
        for parent, name, retained in self._output_bindings:
            _assert_locked_directory_binding(parent, name, retained)
        manifest = self._invalid_manifest_file
        if manifest is not None:
            _assert_locked_file_path_binding(manifest, "invalid-PDF manifest")

    def _output_path(self, name: str) -> Path:
        self._assert_output_topology()
        try:
            return self._output_directories[name].path
        except KeyError as exc:
            raise StageError(f"unknown retained output directory: {name}") from exc

    def __enter__(self) -> HardlinkMirrorLease:
        if self.closed:
            raise StageError("hardlink mirror lease is already closed")
        return self

    def __exit__(self, exc_type, exc, traceback) -> bool:
        resources = self._take_resources()
        if resources is None:
            return False
        try:
            resources.close()
        except BaseException as cleanup:
            if exc is None:
                raise
            _add_cleanup_note(exc, cleanup)
        return False

    def __del__(self) -> None:
        try:
            resources = self._take_resources()
            if resources is not None:
                resources.close()
        except BaseException:
            pass


@dataclass(frozen=True, slots=True)
class _InventoryEntry:
    source: Path
    relative: PurePosixPath
    size: int
    mtime_ns: int
    device: int
    file_id: int
    parent_handle: _LockedDirectory
    source_handle: _LockedFile


@dataclass(slots=True)
class _LockedDirectory:
    path: Path
    raw: int
    stat_device: int
    stat_file_id: int
    handle_identity: tuple[int, int]
    windows: bool

    def close(self) -> None:
        if self.windows:
            _win_close_handle(self.raw)
        else:
            os.close(self.raw)


@dataclass(slots=True)
class _LockedFile:
    path: Path
    name: str
    raw: int
    parent: _LockedDirectory
    size: int
    mtime_ns: int
    stat_device: int
    stat_file_id: int
    handle_identity: tuple[int, int]
    windows: bool

    def close(self) -> None:
        if self.windows:
            _win_close_handle(self.raw)
        else:
            os.close(self.raw)


def _assert_locked_file_path_binding(locked: _LockedFile, label: str) -> None:
    try:
        current = _directory_entry_stat(locked.parent, locked.name)
    except OSError as exc:
        raise StageError(f"{label} pathname identity changed") from exc
    if (
        _is_reparse_point(locked.path, current)
        or not stat.S_ISREG(current.st_mode)
        or not _matches_stat(
            current,
            size=locked.size,
            mtime_ns=locked.mtime_ns,
            device=locked.stat_device,
            file_id=locked.stat_file_id,
        )
    ):
        raise StageError(f"{label} pathname identity changed")
    try:
        if locked.windows:
            attributes, volume, file_id, size, mtime_ns, _links = _win_file_info(locked.raw)
            identity = (volume, file_id)
            regular = not attributes & (
                _FILE_ATTRIBUTE_DIRECTORY | _FILE_ATTRIBUTE_REPARSE_POINT
            )
        else:
            info = os.fstat(locked.raw)
            identity = (info.st_dev, info.st_ino)
            size = info.st_size
            mtime_ns = info.st_mtime_ns
            regular = stat.S_ISREG(info.st_mode)
    except OSError as exc:
        raise StageError(f"cannot inspect retained {label}") from exc
    if (
        identity != locked.handle_identity
        or size != locked.size
        or mtime_ns != locked.mtime_ns
        or not regular
    ):
        raise StageError(f"retained {label} identity changed")


if os.name == "nt":
    _KERNEL32 = ctypes.WinDLL("kernel32", use_last_error=True)
    _NTDLL = ctypes.WinDLL("ntdll", use_last_error=True)

    class _FileTime(ctypes.Structure):
        _fields_ = (("low", wintypes.DWORD), ("high", wintypes.DWORD))

    class _ByHandleFileInformation(ctypes.Structure):
        _fields_ = (
            ("attributes", wintypes.DWORD),
            ("creation_time", _FileTime),
            ("access_time", _FileTime),
            ("write_time", _FileTime),
            ("volume_serial", wintypes.DWORD),
            ("size_high", wintypes.DWORD),
            ("size_low", wintypes.DWORD),
            ("link_count", wintypes.DWORD),
            ("file_index_high", wintypes.DWORD),
            ("file_index_low", wintypes.DWORD),
        )

    class _IoStatusBlock(ctypes.Structure):
        _fields_ = (("status", ctypes.c_void_p), ("information", ctypes.c_void_p))

    class _FileLinkInformation(ctypes.Structure):
        _fields_ = (
            ("replace_if_exists", ctypes.c_ubyte),
            ("root_directory", wintypes.HANDLE),
            ("file_name_length", wintypes.DWORD),
            ("file_name", wintypes.WCHAR * 1),
        )

    _CreateFileW = _KERNEL32.CreateFileW
    _CreateFileW.argtypes = (
        wintypes.LPCWSTR,
        wintypes.DWORD,
        wintypes.DWORD,
        ctypes.c_void_p,
        wintypes.DWORD,
        wintypes.DWORD,
        wintypes.HANDLE,
    )
    _CreateFileW.restype = wintypes.HANDLE
    _CloseHandle = _KERNEL32.CloseHandle
    _CloseHandle.argtypes = (wintypes.HANDLE,)
    _CloseHandle.restype = wintypes.BOOL
    _GetFileInformationByHandle = _KERNEL32.GetFileInformationByHandle
    _GetFileInformationByHandle.argtypes = (
        wintypes.HANDLE,
        ctypes.POINTER(_ByHandleFileInformation),
    )
    _GetFileInformationByHandle.restype = wintypes.BOOL
    _GetVolumePathNameW = _KERNEL32.GetVolumePathNameW
    _GetVolumePathNameW.argtypes = (
        wintypes.LPCWSTR,
        wintypes.LPWSTR,
        wintypes.DWORD,
    )
    _GetVolumePathNameW.restype = wintypes.BOOL
    _GetVolumeNameForVolumeMountPointW = _KERNEL32.GetVolumeNameForVolumeMountPointW
    _GetVolumeNameForVolumeMountPointW.argtypes = (
        wintypes.LPCWSTR,
        wintypes.LPWSTR,
        wintypes.DWORD,
    )
    _GetVolumeNameForVolumeMountPointW.restype = wintypes.BOOL
    _GetVolumeInformationW = _KERNEL32.GetVolumeInformationW
    _GetVolumeInformationW.argtypes = (
        wintypes.LPCWSTR,
        wintypes.LPWSTR,
        wintypes.DWORD,
        ctypes.POINTER(wintypes.DWORD),
        ctypes.POINTER(wintypes.DWORD),
        ctypes.POINTER(wintypes.DWORD),
        wintypes.LPWSTR,
        wintypes.DWORD,
    )
    _GetVolumeInformationW.restype = wintypes.BOOL
    _NtSetInformationFile = _NTDLL.NtSetInformationFile
    _NtSetInformationFile.argtypes = (
        wintypes.HANDLE,
        ctypes.POINTER(_IoStatusBlock),
        ctypes.c_void_p,
        wintypes.ULONG,
        ctypes.c_int,
    )
    _NtSetInformationFile.restype = ctypes.c_long
    _RtlNtStatusToDosError = _NTDLL.RtlNtStatusToDosError
    _RtlNtStatusToDosError.argtypes = (ctypes.c_long,)
    _RtlNtStatusToDosError.restype = wintypes.ULONG

    _INVALID_HANDLE_VALUE = ctypes.c_void_p(-1).value
    _GENERIC_READ = 0x80000000
    _FILE_LIST_DIRECTORY = 0x00000001
    _FILE_READ_ATTRIBUTES = 0x00000080
    _FILE_SHARE_READ = 0x00000001
    _FILE_SHARE_WRITE = 0x00000002
    _FILE_SHARE_DELETE = 0x00000004
    _OPEN_EXISTING = 3
    _FILE_ATTRIBUTE_DIRECTORY = 0x00000010
    _FILE_ATTRIBUTE_REPARSE_POINT = 0x00000400
    _FILE_FLAG_BACKUP_SEMANTICS = 0x02000000
    _FILE_FLAG_OPEN_REPARSE_POINT = 0x00200000
    _FILE_LINK_INFORMATION_CLASS = 11
    _WINDOWS_EPOCH_100NS = 116_444_736_000_000_000


def _win_close_handle(handle: int) -> None:
    if os.name == "nt" and handle != _INVALID_HANDLE_VALUE:
        _CloseHandle(handle)


def _win_file_info(handle: int) -> tuple[int, int, int, int, int, int]:
    info = _ByHandleFileInformation()
    if not _GetFileInformationByHandle(handle, ctypes.byref(info)):
        raise ctypes.WinError(ctypes.get_last_error())
    size = (info.size_high << 32) | info.size_low
    file_id = (info.file_index_high << 32) | info.file_index_low
    written = (info.write_time.high << 32) | info.write_time.low
    mtime_ns = (written - _WINDOWS_EPOCH_100NS) * 100
    return (
        info.attributes,
        info.volume_serial,
        file_id,
        size,
        mtime_ns,
        info.link_count,
    )


def _win_open_handle(
    path: Path,
    *,
    directory: bool,
    source_file: bool = False,
) -> tuple[int, tuple[int, int, int, int, int, int]]:
    desired_access = _GENERIC_READ if source_file else _FILE_READ_ATTRIBUTES
    if directory:
        desired_access |= _FILE_LIST_DIRECTORY
    share_mode = _FILE_SHARE_READ
    if directory:
        share_mode |= _FILE_SHARE_WRITE
    flags = _FILE_FLAG_OPEN_REPARSE_POINT
    if directory:
        flags |= _FILE_FLAG_BACKUP_SEMANTICS
    handle = _CreateFileW(
        str(path),
        desired_access,
        share_mode,
        None,
        _OPEN_EXISTING,
        flags,
        None,
    )
    if handle == _INVALID_HANDLE_VALUE:
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        return handle, _win_file_info(handle)
    except BaseException:
        _win_close_handle(handle)
        raise


def _win_create_hardlink(
    source_handle: int,
    destination_directory_handle: int,
    name: str,
) -> None:
    encoded_name = name.encode("utf-16-le")
    size = max(
        ctypes.sizeof(_FileLinkInformation),
        _FileLinkInformation.file_name.offset + len(encoded_name),
    )
    buffer = ctypes.create_string_buffer(size)
    ctypes.c_ubyte.from_buffer(
        buffer,
        _FileLinkInformation.replace_if_exists.offset,
    ).value = 0
    ctypes.c_void_p.from_buffer(
        buffer,
        _FileLinkInformation.root_directory.offset,
    ).value = destination_directory_handle
    wintypes.DWORD.from_buffer(
        buffer,
        _FileLinkInformation.file_name_length.offset,
    ).value = len(encoded_name)
    ctypes.memmove(
        ctypes.addressof(buffer) + _FileLinkInformation.file_name.offset,
        encoded_name,
        len(encoded_name),
    )
    io_status = _IoStatusBlock()
    status = _NtSetInformationFile(
        source_handle,
        ctypes.byref(io_status),
        buffer,
        size,
        _FILE_LINK_INFORMATION_CLASS,
    )
    if status < 0:
        error = _RtlNtStatusToDosError(status)
        raise ctypes.WinError(error)


def _path_lexists(path: Path) -> bool:
    return os.path.lexists(path)


def _is_reparse_point(path: Path, info: os.stat_result) -> bool:
    reparse_flag = getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0x400)
    return stat.S_ISLNK(info.st_mode) or bool(
        getattr(info, "st_file_attributes", 0) & reparse_flag
    )


def _resolved_directory(path: Path, label: str) -> Path:
    candidate = Path(path).expanduser()
    try:
        initial = candidate.lstat()
        resolved = candidate.resolve(strict=True)
    except (OSError, RuntimeError) as exc:
        raise StageError(f"{label} is unavailable: {candidate}") from exc
    if _is_reparse_point(candidate, initial):
        raise StageError(f"{label} must not be a symlink or reparse point: {candidate}")
    if not stat.S_ISDIR(initial.st_mode) or not resolved.is_dir():
        raise StageError(f"{label} must be a regular directory: {candidate}")
    return resolved


def _resolved_stage_root(path: Path) -> tuple[Path, Path]:
    candidate = Path(path).expanduser()
    try:
        resolved = candidate.resolve(strict=False)
        parent = candidate.parent.resolve(strict=True)
    except (OSError, RuntimeError) as exc:
        raise StageError(f"stage parent is unavailable: {candidate.parent}") from exc
    if not parent.is_dir():
        raise StageError(f"stage parent must be a directory: {candidate.parent}")
    return resolved, parent


def _is_within(candidate: Path, root: Path) -> bool:
    try:
        candidate.relative_to(root)
    except ValueError:
        return False
    return True


def _default_home_roots() -> tuple[Path, ...]:
    values: list[Path] = [Path.home()]
    for variable in ("USERPROFILE", "HOME"):
        value = os.environ.get(variable)
        if value:
            values.append(Path(value))
    home_drive = os.environ.get("HOMEDRIVE")
    home_path = os.environ.get("HOMEPATH")
    if home_drive and home_path:
        values.append(Path(home_drive + home_path))
    resolved: list[Path] = []
    for value in values:
        try:
            home = value.expanduser().resolve(strict=False)
        except (OSError, RuntimeError):
            continue
        if home not in resolved:
            resolved.append(home)
    return tuple(resolved)


def _validate_stage_location(
    stage_root: Path,
    source_root: Path,
    library_root: Path,
    home_roots: tuple[Path, ...],
) -> None:
    anchor = Path(stage_root.anchor)
    if stage_root == anchor:
        raise StageError("stage root must not be a filesystem root")
    if _is_within(stage_root, source_root):
        raise StageError("stage root must be outside the source root")
    if _is_within(stage_root, library_root):
        raise StageError("stage root must be outside the library root")
    for home in home_roots:
        if stage_root == home or _is_within(stage_root, home):
            raise StageError("stage root must be outside every user home root")


def _validate_canonical_library_binding(
    source_root: Path,
    library_root: Path,
) -> None:
    canonical_books = source_root / "data" / "books"
    try:
        bound_library = canonical_books.resolve(strict=True)
    except OSError as exc:
        raise StageError(
            f"canonical data/books binding is unavailable: {canonical_books}"
        ) from exc
    if not bound_library.is_dir() or bound_library != library_root:
        raise StageError(
            "canonical data/books must resolve exactly to the supplied library root"
        )


def _windows_volume_info(path: Path) -> VolumeInfo:
    mount_buffer = ctypes.create_unicode_buffer(32_768)
    if not _GetVolumePathNameW(str(path), mount_buffer, len(mount_buffer)):
        raise StageError(f"cannot resolve Windows volume mount for: {path}") from ctypes.WinError(
            ctypes.get_last_error()
        )
    mount = mount_buffer.value
    volume_buffer = ctypes.create_unicode_buffer(128)
    if not _GetVolumeNameForVolumeMountPointW(
        mount,
        volume_buffer,
        len(volume_buffer),
    ):
        raise StageError(f"cannot resolve Windows volume identity for: {path}") from ctypes.WinError(
            ctypes.get_last_error()
        )
    filesystem_buffer = ctypes.create_unicode_buffer(261)
    label_buffer = ctypes.create_unicode_buffer(261)
    serial = wintypes.DWORD()
    maximum_component = wintypes.DWORD()
    flags = wintypes.DWORD()
    if not _GetVolumeInformationW(
        mount,
        label_buffer,
        len(label_buffer),
        ctypes.byref(serial),
        ctypes.byref(maximum_component),
        ctypes.byref(flags),
        filesystem_buffer,
        len(filesystem_buffer),
    ):
        raise StageError(f"cannot query Windows filesystem type for: {path}") from ctypes.WinError(
            ctypes.get_last_error()
        )
    return VolumeInfo(
        identity=(volume_buffer.value.casefold(), serial.value),
        filesystem=filesystem_buffer.value.upper(),
        mount=mount,
    )


def _stat_volume_identity(path: Path) -> VolumeInfo:
    if os.name == "nt":
        return _windows_volume_info(path)
    try:
        return VolumeInfo(path.stat().st_dev, None, path.anchor)
    except OSError as exc:
        raise StageError(f"cannot determine volume identity for: {path}") from exc


def _normalized_volume_info(value: object) -> VolumeInfo:
    if isinstance(value, VolumeInfo):
        return value
    identity = getattr(value, "identity", value)
    filesystem = getattr(value, "filesystem", None)
    mount = getattr(value, "mount", None)
    return VolumeInfo(identity, filesystem, mount)


def _matches_stat(
    info: os.stat_result,
    *,
    size: int,
    mtime_ns: int,
    device: int,
    file_id: int,
) -> bool:
    return (
        info.st_size == size
        and info.st_mtime_ns == mtime_ns
        and info.st_dev == device
        and info.st_ino == file_id
    )


def _directory_entry_stat(parent: _LockedDirectory, name: str) -> os.stat_result:
    if parent.windows:
        return (parent.path / name).lstat()
    return os.stat(name, dir_fd=parent.raw, follow_symlinks=False)


def _directory_entries(parent: _LockedDirectory):
    if parent.windows:
        return sorted(os.scandir(parent.path), key=lambda entry: entry.name)
    return sorted(os.scandir(parent.raw), key=lambda entry: entry.name)


def _open_locked_directory(
    path: Path,
    info: os.stat_result,
    resources: contextlib.ExitStack,
    *,
    parent: _LockedDirectory | None = None,
    name: str | None = None,
) -> _LockedDirectory:
    try:
        if os.name == "nt":
            raw, handle_info = _win_open_handle(path, directory=True)
            attributes, volume, file_id, _size, _mtime, _links = handle_info
            if attributes & _FILE_ATTRIBUTE_REPARSE_POINT:
                raise StageError(f"directory became a reparse point: {path}")
            if not attributes & _FILE_ATTRIBUTE_DIRECTORY:
                raise StageError(f"directory became non-regular: {path}")
            if file_id != info.st_ino:
                raise StageError(f"directory changed during staging: {path}")
            handle = _LockedDirectory(
                path,
                raw,
                info.st_dev,
                info.st_ino,
                (volume, file_id),
                True,
            )
        else:
            flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
            if parent is None:
                raw = os.open(path, flags)
            else:
                raw = os.open(name, flags, dir_fd=parent.raw)
            current = os.fstat(raw)
            if current.st_dev != info.st_dev or current.st_ino != info.st_ino:
                os.close(raw)
                raise StageError(f"directory changed during staging: {path}")
            handle = _LockedDirectory(
                path,
                raw,
                info.st_dev,
                info.st_ino,
                (info.st_dev, info.st_ino),
                False,
            )
    except StageError:
        if os.name == "nt" and "raw" in locals():
            _win_close_handle(raw)
        raise
    except OSError as exc:
        raise StageError(f"cannot retain no-follow directory handle: {path}") from exc
    resources.callback(handle.close)
    return handle


def _open_locked_file(
    path: Path,
    name: str,
    parent: _LockedDirectory,
    info: os.stat_result,
    resources: contextlib.ExitStack,
) -> _LockedFile:
    try:
        if os.name == "nt":
            raw, handle_info = _win_open_handle(path, directory=False, source_file=True)
            attributes, volume, file_id, size, mtime_ns, _links = handle_info
            if attributes & (_FILE_ATTRIBUTE_DIRECTORY | _FILE_ATTRIBUTE_REPARSE_POINT):
                raise StageError(f"source became non-regular or reparse: {path}")
            if (
                file_id != info.st_ino
                or size != info.st_size
                or mtime_ns != info.st_mtime_ns
            ):
                raise StageError(f"source changed during staging: {path}")
            handle_identity = (volume, file_id)
        else:
            raw = os.open(name, os.O_RDONLY | os.O_NOFOLLOW, dir_fd=parent.raw)
            current = os.fstat(raw)
            if not _matches_stat(
                current,
                size=info.st_size,
                mtime_ns=info.st_mtime_ns,
                device=info.st_dev,
                file_id=info.st_ino,
            ):
                os.close(raw)
                raise StageError(f"source changed during staging: {path}")
            handle_identity = (current.st_dev, current.st_ino)
    except StageError:
        if os.name == "nt" and "raw" in locals():
            _win_close_handle(raw)
        raise
    except OSError as exc:
        raise StageError(f"cannot retain no-follow source handle: {path}") from exc
    handle = _LockedFile(
        path=path,
        name=name,
        raw=raw,
        parent=parent,
        size=info.st_size,
        mtime_ns=info.st_mtime_ns,
        stat_device=info.st_dev,
        stat_file_id=info.st_ino,
        handle_identity=handle_identity,
        windows=os.name == "nt",
    )
    resources.callback(handle.close)
    return handle


def _measure_ignored_thumbnail_cache(
    path: Path,
    info: os.stat_result,
    parent: _LockedDirectory,
    is_reparse: Callable[[Path, os.stat_result], bool],
) -> _IgnoredThumbnailCache:
    """Count regular cache files without following a cache reparse boundary."""

    if is_reparse(path, info):
        return _IgnoredThumbnailCache()
    file_count = 0
    logical_bytes = 0
    with _PreservingExitStack() as resources:
        cache_handle = _open_locked_directory(
            path,
            info,
            resources,
            parent=parent,
            name=path.name,
        )

        def visit(directory: Path, directory_handle: _LockedDirectory) -> None:
            nonlocal file_count, logical_bytes
            try:
                entries = _directory_entries(directory_handle)
            except OSError as exc:
                raise StageError(
                    f"cannot enumerate ignored thumbnail cache: {directory}"
                ) from exc
            for entry in entries:
                child = directory / entry.name
                try:
                    child_info = _directory_entry_stat(directory_handle, entry.name)
                except OSError as exc:
                    raise StageError(
                        f"cannot inspect ignored thumbnail cache: {child}"
                    ) from exc
                if is_reparse(child, child_info):
                    continue
                if stat.S_ISDIR(child_info.st_mode):
                    child_handle = _open_locked_directory(
                        child,
                        child_info,
                        resources,
                        parent=directory_handle,
                        name=entry.name,
                    )
                    visit(child, child_handle)
                elif stat.S_ISREG(child_info.st_mode):
                    file_count += 1
                    logical_bytes += child_info.st_size

        visit(path, cache_handle)
    return _IgnoredThumbnailCache(file_count, logical_bytes)


def _scan_library(
    library_root: Path,
    is_reparse: Callable[[Path, os.stat_result], bool],
    resources: contextlib.ExitStack,
    *,
    measure_ignored_cache: bool = True,
) -> tuple[
    tuple[_InventoryEntry, ...],
    _LockedDirectory,
    _IgnoredThumbnailCache,
]:
    inventory: list[_InventoryEntry] = []
    ignored_cache = _IgnoredThumbnailCache()
    try:
        root_info = library_root.lstat()
    except OSError as exc:
        raise StageError(f"cannot inspect canonical library: {library_root}") from exc
    root_handle = _open_locked_directory(library_root, root_info, resources)

    def visit(directory: Path, directory_handle: _LockedDirectory) -> None:
        nonlocal ignored_cache
        try:
            entries = _directory_entries(directory_handle)
        except OSError as exc:
            raise StageError(f"cannot enumerate canonical library: {directory}") from exc
        for entry in entries:
            name = entry.name
            path = directory / name
            if directory == library_root and name.casefold() == ".medos-quarantine":
                raise StageError("canonical library contains the reserved quarantine namespace")
            try:
                info = _directory_entry_stat(directory_handle, name)
            except OSError as exc:
                raise StageError(f"cannot inspect canonical source: {path}") from exc
            reparse = is_reparse(path, info)
            if (
                directory == library_root
                and name in _IGNORED_LIBRARY_CACHE_ROOTS
                and (reparse or stat.S_ISDIR(info.st_mode))
            ):
                if measure_ignored_cache:
                    measured_cache = _measure_ignored_thumbnail_cache(
                        path,
                        info,
                        directory_handle,
                        is_reparse,
                    )
                    ignored_cache = _IgnoredThumbnailCache(
                        ignored_cache.file_count + measured_cache.file_count,
                        ignored_cache.logical_bytes + measured_cache.logical_bytes,
                    )
                continue
            if reparse:
                raise StageError(
                    f"canonical source contains a symlink or reparse point: {path}"
                )
            if stat.S_ISDIR(info.st_mode):
                child_handle = _open_locked_directory(
                    path,
                    info,
                    resources,
                    parent=directory_handle,
                    name=name,
                )
                visit(path, child_handle)
                continue
            if not stat.S_ISREG(info.st_mode):
                raise StageError(f"canonical source contains a non-regular file: {path}")
            source_handle = _open_locked_file(
                path,
                name,
                directory_handle,
                info,
                resources,
            )
            relative_parts = path.relative_to(library_root).parts
            inventory.append(
                _InventoryEntry(
                    source=path,
                    relative=PurePosixPath(*relative_parts),
                    size=info.st_size,
                    mtime_ns=info.st_mtime_ns,
                    device=info.st_dev,
                    file_id=info.st_ino,
                    parent_handle=directory_handle,
                    source_handle=source_handle,
                )
            )

    visit(library_root, root_handle)
    ordered = tuple(sorted(inventory, key=lambda item: item.relative.as_posix()))
    return ordered, root_handle, ignored_cache


def _portable_target_map(
    inventory: tuple[_InventoryEntry, ...],
    legacy_renames: Mapping[PurePosixPath, PurePosixPath],
) -> tuple[
    dict[PurePosixPath, PurePosixPath],
    tuple[tuple[PurePosixPath, PurePosixPath], ...],
]:
    if len(legacy_renames) != _EXPECTED_LEGACY_RENAME_COUNT:
        raise StageError("portable staging requires exactly seven mappings")

    mapping_items = tuple(legacy_renames.items())
    mapping_sources = {source for source, _target in mapping_items}
    inventory_paths = {entry.relative for entry in inventory}
    if not mapping_sources.issubset(inventory_paths):
        raise StageError("canonical library must contain exactly seven legacy sources")

    for source, target in mapping_items:
        if source == target:
            raise StageError("legacy mapping source and target must differ")
        try:
            portable_relative_path(source, "legacy mapping source")
        except PortablePathError:
            pass
        else:
            raise StageError("legacy mapping source is unexpectedly portable")
        try:
            portable_relative_path(target, "legacy mapping target")
        except PortablePathError as exc:
            raise StageError("legacy mapping target is not portable") from exc
        if target in inventory_paths:
            raise StageError(f"legacy mapping target already exists: {target.as_posix()}")

    targets: dict[PurePosixPath, PurePosixPath] = {}
    collision_sources: dict[str, PurePosixPath] = {}
    for entry in inventory:
        target = legacy_renames.get(entry.relative)
        if target is None:
            try:
                target = portable_relative_path(entry.relative, "canonical book path")
            except PortablePathError as exc:
                raise StageError(
                    f"unapproved nonportable canonical path: {entry.relative.as_posix()}"
                ) from exc
        key = portable_path_key(target)
        previous = collision_sources.get(key)
        if previous is not None:
            raise StageError(
                "portable path collision: "
                f"{previous.as_posix()} and {entry.relative.as_posix()}"
            )
        collision_sources[key] = entry.relative
        targets[entry.relative] = target
    return targets, mapping_items


def _assert_source_unchanged(
    entry: _InventoryEntry,
    is_reparse: Callable[[Path, os.stat_result], bool],
) -> None:
    try:
        current = _directory_entry_stat(entry.parent_handle, entry.source_handle.name)
    except OSError as exc:
        raise StageError(f"source changed during staging: {entry.relative.as_posix()}") from exc
    if (
        not _matches_stat(
            current,
            size=entry.size,
            mtime_ns=entry.mtime_ns,
            device=entry.device,
            file_id=entry.file_id,
        )
        or not stat.S_ISREG(current.st_mode)
        or is_reparse(entry.source, current)
    ):
        raise StageError(f"source changed during staging: {entry.relative.as_posix()}")
    try:
        if entry.source_handle.windows:
            attributes, volume, file_id, size, mtime_ns, _links = _win_file_info(
                entry.source_handle.raw
            )
            handle_current = (volume, file_id)
            regular = not attributes & (
                _FILE_ATTRIBUTE_DIRECTORY | _FILE_ATTRIBUTE_REPARSE_POINT
            )
        else:
            handle_info = os.fstat(entry.source_handle.raw)
            handle_current = (handle_info.st_dev, handle_info.st_ino)
            size = handle_info.st_size
            mtime_ns = handle_info.st_mtime_ns
            regular = stat.S_ISREG(handle_info.st_mode)
    except OSError as exc:
        raise StageError(f"source changed during staging: {entry.relative.as_posix()}") from exc
    if (
        handle_current != entry.source_handle.handle_identity
        or size != entry.size
        or mtime_ns != entry.mtime_ns
        or not regular
    ):
        raise StageError(f"source changed during staging: {entry.relative.as_posix()}")


def _assert_inventory_unchanged(
    expected: tuple[_InventoryEntry, ...],
    library_root: Path,
    is_reparse: Callable[[Path, os.stat_result], bool],
) -> None:
    with contextlib.ExitStack() as resources:
        current, _root_handle, _ignored_cache = _scan_library(
            library_root,
            is_reparse,
            resources,
            measure_ignored_cache=False,
        )
    expected_state = tuple(
        (item.relative, item.size, item.mtime_ns, item.device, item.file_id)
        for item in expected
    )
    current_state = tuple(
        (item.relative, item.size, item.mtime_ns, item.device, item.file_id)
        for item in current
    )
    if current_state != expected_state:
        raise StageError("canonical source inventory changed during staging")


def _directory_entry_exists(parent: _LockedDirectory, name: str) -> bool:
    try:
        _directory_entry_stat(parent, name)
    except FileNotFoundError:
        return False
    return True


def _assert_locked_directory_binding(
    parent: _LockedDirectory,
    name: str,
    retained: _LockedDirectory,
) -> None:
    path = parent.path / name
    try:
        info = _directory_entry_stat(parent, name)
    except OSError as exc:
        raise StageError(f"retained output directory is missing: {path}") from exc
    if (
        _is_reparse_point(path, info)
        or not stat.S_ISDIR(info.st_mode)
        or (info.st_dev, info.st_ino)
        != (retained.stat_device, retained.stat_file_id)
    ):
        raise StageError(f"retained output directory identity changed: {path}")


def _create_locked_child_directory(
    parent: _LockedDirectory,
    name: str,
    resources: contextlib.ExitStack,
    *,
    collision_message: str,
) -> _LockedDirectory:
    path = parent.path / name
    try:
        if parent.windows:
            path.mkdir()
            info = path.lstat()
        else:
            os.mkdir(name, dir_fd=parent.raw)
            info = os.stat(name, dir_fd=parent.raw, follow_symlinks=False)
    except FileExistsError as exc:
        raise StageError(f"{collision_message}: {path}") from exc
    except OSError as exc:
        raise StageError(f"cannot create staged directory: {path}") from exc
    if _is_reparse_point(path, info) or not stat.S_ISDIR(info.st_mode):
        raise StageError(f"new staged directory is non-regular or reparse: {path}")
    return _open_locked_directory(
        path,
        info,
        resources,
        parent=parent,
        name=name,
    )


def _create_retained_destination_topology(
    stage_parent: _LockedDirectory,
    build_name: str,
    targets: Mapping[PurePosixPath, PurePosixPath],
    resources: contextlib.ExitStack,
) -> tuple[
    _LockedDirectory,
    _LockedDirectory,
    _LockedDirectory,
    _LockedDirectory,
    dict[PurePosixPath, _LockedDirectory],
]:
    build_handle = _create_locked_child_directory(
        stage_parent,
        build_name,
        resources,
        collision_message="build directory already exists",
    )
    data_handle = _create_locked_child_directory(
        build_handle,
        "data",
        resources,
        collision_message="staged data directory already exists",
    )
    books_handle = _create_locked_child_directory(
        data_handle,
        "books",
        resources,
        collision_message="staged books directory already exists",
    )
    app_handle = _create_locked_child_directory(
        build_handle,
        "app",
        resources,
        collision_message="staged app directory already exists",
    )
    backend_handle = _create_locked_child_directory(
        app_handle,
        "backend",
        resources,
        collision_message="staged backend directory already exists",
    )
    directories: dict[PurePosixPath, _LockedDirectory] = {
        PurePosixPath("."): books_handle
    }
    relative_directories = {
        PurePosixPath(*target.parts[:depth])
        for target in targets.values()
        for depth in range(1, len(target.parts))
    }
    for relative in sorted(
        relative_directories,
        key=lambda value: (len(value.parts), value.as_posix()),
    ):
        parent_relative = relative.parent
        parent_handle = directories[parent_relative]
        directories[relative] = _create_locked_child_directory(
            parent_handle,
            relative.name,
            resources,
            collision_message="staged directory already exists",
        )
    return build_handle, data_handle, app_handle, backend_handle, directories


def _create_hardlink_from_handles(
    entry: _InventoryEntry,
    destination_parent: _LockedDirectory,
    destination_name: str,
) -> None:
    try:
        if destination_parent.windows:
            _win_create_hardlink(
                entry.source_handle.raw,
                destination_parent.raw,
                destination_name,
            )
        else:
            os.link(
                entry.source_handle.name,
                destination_name,
                src_dir_fd=entry.source_handle.parent.raw,
                dst_dir_fd=destination_parent.raw,
                follow_symlinks=False,
            )
    except FileExistsError as exc:
        raise StageError(
            f"staged destination already exists: {destination_parent.path / destination_name}"
        ) from exc
    except OSError as exc:
        if getattr(exc, "winerror", None) in {80, 183}:
            raise StageError(
                "staged destination already exists: "
                f"{destination_parent.path / destination_name}"
            ) from exc
        raise StageError(
            f"cannot create canonical hardlink for: {entry.relative.as_posix()}"
        ) from exc


def _staged_file_info(
    parent: _LockedDirectory,
    name: str,
) -> tuple[os.stat_result, tuple[int, int]]:
    path = parent.path / name
    try:
        info = _directory_entry_stat(parent, name)
    except OSError as exc:
        raise StageError(f"staged book is missing: {path}") from exc
    if _is_reparse_point(path, info) or not stat.S_ISREG(info.st_mode):
        raise StageError(f"staged book is non-regular or reparse: {path}")
    if parent.windows:
        try:
            handle, handle_info = _win_open_handle(path, directory=False)
        except OSError as exc:
            raise StageError(f"cannot inspect staged book handle: {path}") from exc
        try:
            attributes, volume, file_id, _size, _mtime, _links = handle_info
            if attributes & (_FILE_ATTRIBUTE_DIRECTORY | _FILE_ATTRIBUTE_REPARSE_POINT):
                raise StageError(f"staged book is non-regular or reparse: {path}")
            handle_identity = (volume, file_id)
        finally:
            _win_close_handle(handle)
    else:
        handle_identity = (info.st_dev, info.st_ino)
    return info, handle_identity


def _retain_staged_file(
    parent: _LockedDirectory,
    name: str,
    info: os.stat_result,
    resources: contextlib.ExitStack,
) -> _LockedFile:
    path = parent.path / name
    try:
        return _open_locked_file(path, name, parent, info, resources)
    except StageError as exc:
        raise StageError(f"staged book changed during final validation: {path}") from exc


def _assert_staged_file_binding(retained: _LockedFile) -> os.stat_result:
    path = retained.path
    try:
        current = _directory_entry_stat(retained.parent, retained.name)
    except OSError as exc:
        raise StageError(f"staged book is missing: {path}") from exc
    if _is_reparse_point(path, current) or not stat.S_ISREG(current.st_mode):
        raise StageError(f"staged book is non-regular or reparse: {path}")
    if not _matches_stat(
        current,
        size=retained.size,
        mtime_ns=retained.mtime_ns,
        device=retained.stat_device,
        file_id=retained.stat_file_id,
    ):
        raise StageError(f"staged book pathname identity changed: {path}")
    try:
        if retained.windows:
            attributes, volume, file_id, size, mtime_ns, _links = _win_file_info(
                retained.raw
            )
            handle_identity = (volume, file_id)
            regular = not attributes & (
                _FILE_ATTRIBUTE_DIRECTORY | _FILE_ATTRIBUTE_REPARSE_POINT
            )
        else:
            handle_info = os.fstat(retained.raw)
            handle_identity = (handle_info.st_dev, handle_info.st_ino)
            size = handle_info.st_size
            mtime_ns = handle_info.st_mtime_ns
            regular = stat.S_ISREG(handle_info.st_mode)
    except OSError as exc:
        raise StageError(f"cannot inspect retained staged book: {path}") from exc
    if (
        handle_identity != retained.handle_identity
        or size != retained.size
        or mtime_ns != retained.mtime_ns
        or not regular
    ):
        raise StageError(f"retained staged book identity changed: {path}")
    return current


def _validate_staged_mirror(
    stage_parent: _LockedDirectory,
    build: _LockedDirectory,
    data: _LockedDirectory,
    directories: Mapping[PurePosixPath, _LockedDirectory],
    expected: Mapping[PurePosixPath, _InventoryEntry],
    is_reparse: Callable[[Path, os.stat_result], bool],
    resources: contextlib.ExitStack,
) -> None:
    seen: dict[PurePosixPath, _LockedFile] = {}

    def assert_directory_binding(
        parent: _LockedDirectory,
        name: str,
        retained: _LockedDirectory,
    ) -> None:
        path = parent.path / name
        try:
            info = _directory_entry_stat(parent, name)
        except OSError as exc:
            raise StageError(f"staged mirror directory is missing: {path}") from exc
        if (
            is_reparse(path, info)
            or not stat.S_ISDIR(info.st_mode)
            or (info.st_dev, info.st_ino)
            != (retained.stat_device, retained.stat_file_id)
        ):
            raise StageError(f"staged mirror directory identity changed: {path}")

    books = directories[PurePosixPath(".")]
    assert_directory_binding(stage_parent, build.path.name, build)
    assert_directory_binding(build, "data", data)
    assert_directory_binding(data, "books", books)

    def visit(relative: PurePosixPath) -> None:
        directory = directories[relative]
        try:
            entries = _directory_entries(directory)
        except OSError as exc:
            raise StageError(
                f"cannot enumerate staged book directory: {directory.path}"
            ) from exc
        for dir_entry in entries:
            name = dir_entry.name
            path = directory.path / name
            child_relative = (
                PurePosixPath(name)
                if relative == PurePosixPath(".")
                else relative / name
            )
            try:
                info = _directory_entry_stat(directory, name)
            except OSError as exc:
                raise StageError(f"cannot inspect staged book entry: {path}") from exc
            if stat.S_ISDIR(info.st_mode):
                if is_reparse(path, info):
                    raise StageError(f"staged mirror contains a reparse point: {path}")
                retained = directories.get(child_relative)
                if retained is None:
                    raise StageError(f"staged mirror contains an unexpected directory: {path}")
                if (info.st_dev, info.st_ino) != (
                    retained.stat_device,
                    retained.stat_file_id,
                ):
                    raise StageError(f"staged mirror directory identity changed: {path}")
                visit(child_relative)
                continue
            if not stat.S_ISREG(info.st_mode):
                if is_reparse(path, info):
                    raise StageError(f"staged mirror contains a reparse point: {path}")
                raise StageError(f"staged mirror contains a non-regular entry: {path}")
            retained_file = _retain_staged_file(
                directory,
                name,
                info,
                resources,
            )
            if is_reparse(path, info):
                raise StageError(f"staged mirror contains a reparse point: {path}")
            _assert_staged_file_binding(retained_file)
            seen[child_relative] = retained_file

    visit(PurePosixPath("."))
    expected_paths = set(expected)
    seen_paths = set(seen)
    if expected_paths != seen_paths:
        missing = sorted(path.as_posix() for path in expected_paths - seen_paths)
        extra = sorted(path.as_posix() for path in seen_paths - expected_paths)
        raise StageError(
            f"staged book inventory mismatch; missing={missing!r}; extra={extra!r}"
        )
    for target, source in expected.items():
        retained = seen[target]
        info = _assert_staged_file_binding(retained)
        if (
            info.st_dev != source.device
            or info.st_ino != source.file_id
            or info.st_size != source.size
            or info.st_mtime_ns != source.mtime_ns
            or retained.handle_identity != source.source_handle.handle_identity
        ):
            raise StageError(f"staged book identity mismatch: {target.as_posix()}")


def _progress(
    phase: str,
    overall_percent: float,
    completed: int,
    total: int,
    started_at: float,
) -> StageProgress:
    elapsed = max(0.0, time.monotonic() - started_at)
    rate = completed / elapsed if completed and elapsed else None
    remaining = total - completed
    eta = remaining / rate if rate and remaining else (0.0 if completed == total else None)
    return StageProgress(
        phase=phase,
        overall_percent=overall_percent,
        completed=completed,
        total=total,
        elapsed_seconds=elapsed,
        rate=rate,
        eta_seconds=eta,
    )


_PDF_READABILITY_HELPER = r"""
import json
import sys

try:
    import fitz
except BaseException as exc:
    print(json.dumps({"kind": "helper_error", "diagnostic": f"{type(exc).__name__}: {exc}"}))
    raise SystemExit(0)

try:
    if sys.argv[1] == "sentinel":
        with fitz.open() as document:
            document.new_page()
            page_count = int(document.page_count or 0)
    else:
        with fitz.open(sys.argv[2]) as document:
            page_count = int(document.page_count or 0)
    if page_count <= 0:
        print(json.dumps({"kind": "structural_parse_failure", "diagnostic": "PDF has no readable pages"}))
    else:
        print(json.dumps({"kind": "readable", "diagnostic": "", "page_count": page_count}))
except (fitz.FileDataError, fitz.EmptyFileError) as exc:
    print(json.dumps({"kind": "structural_parse_failure", "diagnostic": f"{type(exc).__name__}: {exc}"}))
except BaseException as exc:
    print(json.dumps({"kind": "helper_error", "diagnostic": f"{type(exc).__name__}: {exc}"}))
"""


def _sanitize_probe_diagnostic(value: object) -> str:
    text = str(value or "").replace("\x00", "").strip()
    text = " ".join(text.split())
    return text[:2048] or "unspecified PDF readability failure"


def _probe_pdf_readability(
    path: Path | None,
    timeout_seconds: int = _PDF_READABILITY_TIMEOUT_SECONDS,
) -> PdfReadabilityProbe:
    """Run the fixed structural open/page-count helper with a hard ceiling."""

    mode = "sentinel" if path is None else "file"
    command = [sys.executable, "-B", "-E", "-s", "-c", _PDF_READABILITY_HELPER, mode]
    if path is not None:
        command.append(str(path))
    try:
        result = subprocess.run(
            command,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout_seconds,
            check=False,
        )
    except subprocess.TimeoutExpired:
        return PdfReadabilityProbe(
            "readability_timeout",
            timeout_seconds,
            f"PDF open/page-count probe reached the {timeout_seconds}s hard ceiling",
        )
    except OSError as exc:
        return PdfReadabilityProbe(
            "helper_error",
            timeout_seconds,
            _sanitize_probe_diagnostic(exc),
        )
    if result.returncode != 0:
        diagnostic = result.stderr or result.stdout or f"exit {result.returncode}"
        return PdfReadabilityProbe(
            "ambiguous_failure",
            timeout_seconds,
            _sanitize_probe_diagnostic(diagnostic),
        )
    try:
        payload = json.loads(result.stdout)
    except (TypeError, json.JSONDecodeError):
        return PdfReadabilityProbe(
            "ambiguous_failure",
            timeout_seconds,
            _sanitize_probe_diagnostic(result.stdout or result.stderr),
        )
    if type(payload) is not dict or set(payload) not in (
        {"kind", "diagnostic"},
        {"kind", "diagnostic", "page_count"},
    ):
        return PdfReadabilityProbe(
            "ambiguous_failure",
            timeout_seconds,
            "PDF helper returned a malformed result",
        )
    kind = payload.get("kind")
    if kind not in {"readable", "structural_parse_failure", "helper_error"}:
        return PdfReadabilityProbe(
            "ambiguous_failure",
            timeout_seconds,
            "PDF helper returned an unknown result kind",
        )
    page_count = payload.get("page_count")
    if kind == "readable":
        if type(page_count) is not int or page_count <= 0:
            return PdfReadabilityProbe(
                "ambiguous_failure",
                timeout_seconds,
                "PDF helper returned an invalid page count",
            )
        diagnostic = ""
    else:
        if "page_count" in payload:
            return PdfReadabilityProbe(
                "ambiguous_failure",
                timeout_seconds,
                "PDF helper returned contradictory failure evidence",
            )
        diagnostic = _sanitize_probe_diagnostic(payload.get("diagnostic"))
    return PdfReadabilityProbe(kind, timeout_seconds, diagnostic, page_count)


def _json_without_duplicate_keys(pairs: list[tuple[str, object]]) -> dict:
    value: dict[str, object] = {}
    for key, item in pairs:
        if key in value:
            raise StageError(f"invalid-PDF manifest contains duplicate JSON key: {key}")
        value[key] = item
    return value


def _assert_safe_manifest_ancestry(path: Path) -> None:
    current = path.parent
    while True:
        try:
            info = current.lstat()
        except OSError as exc:
            raise StageError(f"invalid-PDF manifest parent is unavailable: {current}") from exc
        if _is_reparse_point(current, info) or not stat.S_ISDIR(info.st_mode):
            raise StageError("invalid-PDF manifest has an unsafe parent")
        if os.name != "nt" and info.st_mode & (stat.S_IWGRP | stat.S_IWOTH):
            raise StageError("invalid-PDF manifest parent permissions are unsafe")
        if current == Path(current.anchor):
            break
        current = current.parent


def _read_locked_payload(
    locked: _LockedFile,
    *,
    maximum_bytes: int | None = None,
) -> bytes:
    if maximum_bytes is not None and locked.size > maximum_bytes:
        raise StageError("invalid-PDF manifest exceeds the bounded read limit")
    try:
        if locked.windows:
            with locked.path.open("rb") as handle:
                payload = handle.read(-1 if maximum_bytes is None else maximum_bytes + 1)
        else:
            chunks: list[bytes] = []
            offset = 0
            remaining = locked.size if maximum_bytes is None else maximum_bytes + 1
            while remaining > 0:
                chunk = os.pread(locked.raw, min(1024 * 1024, remaining), offset)
                if not chunk:
                    break
                chunks.append(chunk)
                offset += len(chunk)
                remaining -= len(chunk)
            payload = b"".join(chunks)
    except OSError as exc:
        raise StageError(f"cannot read retained file: {locked.path}") from exc
    if maximum_bytes is not None and len(payload) > maximum_bytes:
        raise StageError("invalid-PDF manifest exceeds the bounded read limit")
    return payload


def _sha256_inventory_entry(entry: _InventoryEntry) -> str:
    digest = hashlib.sha256()
    try:
        if entry.source_handle.windows:
            with entry.source.open("rb") as handle:
                for chunk in iter(lambda: handle.read(1024 * 1024), b""):
                    digest.update(chunk)
        else:
            offset = 0
            while True:
                chunk = os.pread(entry.source_handle.raw, 1024 * 1024, offset)
                if not chunk:
                    break
                digest.update(chunk)
                offset += len(chunk)
    except OSError as exc:
        raise StageError(
            f"cannot hash quarantined PDF: {entry.relative.as_posix()}"
        ) from exc
    return digest.hexdigest()


def _load_invalid_pdf_manifest(
    manifest_path: Path,
    *,
    source_root: Path,
    library_root: Path,
    stage_root: Path,
    resources: contextlib.ExitStack,
) -> tuple[tuple[_InvalidPdfDeclaration, ...], str, _LockedFile]:
    candidate = Path(manifest_path).expanduser()
    if not candidate.is_absolute():
        candidate = Path.cwd() / candidate
    _assert_safe_manifest_ancestry(candidate)
    try:
        info = candidate.lstat()
        resolved = candidate.resolve(strict=True)
    except (OSError, RuntimeError) as exc:
        raise StageError("invalid-PDF manifest is unavailable") from exc
    if (
        _is_reparse_point(candidate, info)
        or not stat.S_ISREG(info.st_mode)
        or info.st_nlink != 1
    ):
        raise StageError("invalid-PDF manifest must be one regular, non-reparse file")
    if os.name != "nt" and info.st_mode & (stat.S_IWGRP | stat.S_IWOTH):
        raise StageError("invalid-PDF manifest permissions are unsafe")
    if any(_is_within(resolved, root) for root in (source_root, library_root, stage_root)):
        raise StageError("invalid-PDF manifest must be outside source, library, and stage roots")
    parent_info = resolved.parent.lstat()
    parent_handle = _open_locked_directory(resolved.parent, parent_info, resources)
    locked = _open_locked_file(resolved, resolved.name, parent_handle, info, resources)
    payload = _read_locked_payload(
        locked,
        maximum_bytes=_INVALID_PDF_MANIFEST_MAX_BYTES,
    )
    try:
        value = json.loads(
            payload.decode("utf-8"),
            object_pairs_hook=_json_without_duplicate_keys,
        )
    except (UnicodeError, json.JSONDecodeError) as exc:
        raise StageError("invalid-PDF manifest is not valid UTF-8 JSON") from exc
    if _canonical_json_bytes(value) != payload:
        raise StageError("invalid-PDF manifest is not canonical JSON")
    if type(value) is not dict or set(value) != {"schema_version", "entries"}:
        raise StageError("invalid-PDF manifest has an incorrect exact schema")
    if (
        type(value["schema_version"]) is not int
        or value["schema_version"] != _INVALID_PDF_MANIFEST_SCHEMA_VERSION
    ):
        raise StageError("unsupported invalid-PDF manifest schema version")
    if type(value["entries"]) is not list or not value["entries"]:
        raise StageError("invalid-PDF manifest entries must be a non-empty list")
    declarations: list[_InvalidPdfDeclaration] = []
    keys: set[str] = set()
    for index, row in enumerate(value["entries"]):
        if type(row) is not dict or set(row) != {
            "relative_path",
            "size",
            "sha256",
            "reason",
        }:
            raise StageError(f"invalid-PDF manifest entry {index} has an incorrect exact schema")
        if type(row["relative_path"]) is not str:
            raise StageError("invalid-PDF manifest relative_path has a noncanonical type")
        try:
            relative = portable_relative_path(
                row["relative_path"],
                "invalid-PDF manifest relative_path",
            )
        except PortablePathError as exc:
            raise StageError(str(exc)) from exc
        if relative.as_posix() != row["relative_path"] or relative.suffix.lower() != ".pdf":
            raise StageError("invalid-PDF manifest path must be a canonical .pdf relative path")
        key = portable_path_key(relative)
        if key in keys:
            raise StageError("invalid-PDF manifest paths contain a duplicate or case collision")
        keys.add(key)
        size = row["size"]
        if type(size) is not int or not 0 <= size <= (1 << 63) - 1:
            raise StageError("invalid-PDF manifest size has a noncanonical value")
        sha256 = row["sha256"]
        if type(sha256) is not str or _SHA256_RE.fullmatch(sha256) is None:
            raise StageError("invalid-PDF manifest SHA-256 is malformed")
        reason = row["reason"]
        if (
            type(reason) is not str
            or not reason.strip()
            or reason != reason.strip()
            or len(reason) > 1024
            or any(ord(character) < 32 for character in reason)
        ):
            raise StageError("invalid-PDF manifest reason is malformed")
        declarations.append(_InvalidPdfDeclaration(relative, size, sha256, reason))
    if declarations != sorted(declarations, key=lambda item: item.relative_path.as_posix()):
        raise StageError("invalid-PDF manifest entries are not canonically ordered")
    _assert_locked_file_path_binding(locked, "invalid-PDF manifest")
    return tuple(declarations), hashlib.sha256(payload).hexdigest(), locked


def _quarantine_path(relative: PurePosixPath) -> PurePosixPath:
    name = hashlib.sha256(relative.as_posix().encode("utf-8")).hexdigest()
    return _QUARANTINE_ROOT / f"{name}.pdf.invalid"


def _catalog_entry(record: QuarantinedPdfRecord) -> dict:
    return {
        "relative_path": record.relative_path.as_posix(),
        "quarantine_path": record.quarantine_path.as_posix(),
        "size": record.size,
        "sha256": record.sha256,
        "reason": record.reason,
        "probe_kind": record.probe_kind,
        "probe_timeout_seconds": record.probe_timeout_seconds,
        "diagnostic": record.diagnostic,
    }


def _validate_quarantine_declarations(
    inventory: tuple[_InventoryEntry, ...],
    declarations: tuple[_InvalidPdfDeclaration, ...],
    *,
    is_reparse: Callable[[Path, os.stat_result], bool],
    probe: Callable[[Path | None, int], PdfReadabilityProbe],
) -> tuple[tuple[QuarantinedPdfRecord, ...], dict[PurePosixPath, _InventoryEntry]]:
    by_path = {entry.relative: entry for entry in inventory}
    if any(declaration.relative_path in LEGACY_BOOK_RENAMES for declaration in declarations):
        raise StageError("one of the seven mandatory legacy mapping PDFs cannot be quarantined")
    sentinel = probe(None, _PDF_READABILITY_TIMEOUT_SECONDS)
    if sentinel.kind != "readable":
        raise StageError("PDF readability helper sentinel failed")
    records: list[QuarantinedPdfRecord] = []
    entries: dict[PurePosixPath, _InventoryEntry] = {}
    for declaration in declarations:
        entry = by_path.get(declaration.relative_path)
        if entry is None:
            raise StageError(
                f"quarantined PDF is missing: {declaration.relative_path.as_posix()}"
            )
        _assert_source_unchanged(entry, is_reparse)
        if entry.size != declaration.size:
            raise StageError("quarantined PDF size differs from the manifest")
        if _sha256_inventory_entry(entry) != declaration.sha256:
            raise StageError("quarantined PDF SHA-256 differs from the manifest")
        result = probe(entry.source, _PDF_READABILITY_TIMEOUT_SECONDS)
        if result.kind == "readable":
            raise StageError("a healthy PDF cannot be quarantined")
        if result.kind not in {"structural_parse_failure", "readability_timeout"}:
            raise StageError("PDF quarantine probe failed ambiguously")
        if result.timeout_seconds != _PDF_READABILITY_TIMEOUT_SECONDS:
            raise StageError("PDF quarantine probe used a noncanonical timeout")
        _assert_source_unchanged(entry, is_reparse)
        record = QuarantinedPdfRecord(
            relative_path=entry.relative,
            quarantine_path=_quarantine_path(entry.relative),
            size=entry.size,
            sha256=declaration.sha256,
            reason=declaration.reason,
            probe_kind=result.kind,
            probe_timeout_seconds=result.timeout_seconds,
            diagnostic=_sanitize_probe_diagnostic(result.diagnostic),
            mtime_ns=entry.mtime_ns,
            device=entry.device,
            file_id=entry.file_id,
        )
        records.append(record)
        entries[entry.relative] = entry
    return tuple(records), entries


def build_hardlink_mirror(
    source_root: Path,
    library_root: Path,
    stage_root: Path,
    *,
    release_id: str,
    on_progress: Callable[[StageProgress], None] | None = None,
    _volume_identity: Callable[[Path], object] | None = None,
    _token_factory: Callable[[], object] | None = None,
    _before_link: Callable[[int, Path, Path], None] | None = None,
    _link_created: Callable[[int, Path, Path], None] | None = None,
    _after_link: Callable[[int, Path, Path], None] | None = None,
    _legacy_renames: Mapping[PurePosixPath, PurePosixPath] | None = None,
    _is_reparse: Callable[[Path, os.stat_result], bool] | None = None,
    _home_roots: tuple[Path, ...] | None = None,
    invalid_pdf_manifest: Path | None = None,
    _pdf_readability_probe: Callable[[Path | None, int], PdfReadabilityProbe] | None = None,
) -> HardlinkMirrorLease:
    """Build the books mirror and return its open, caller-owned guard lease.

    Windows mirror invariants are protected while the lease remains open. POSIX
    callers must additionally control external writers because retained descriptors
    cannot exclude unlink. Callers must close the lease after downstream stage work.
    Private keyword seams make races deterministic in tests; normal callers omit them.
    """

    if not isinstance(release_id, str) or _RELEASE_ID_RE.fullmatch(release_id) is None:
        raise StageError("release ID must be a safe lowercase identifier")
    started_at = time.monotonic()
    if on_progress is not None:
        on_progress(_progress("validating-sources", 0.0, 0, 0, started_at))

    resolved_source = _resolved_directory(source_root, "source root")
    resolved_library = _resolved_directory(library_root, "canonical library")
    resolved_stage, resolved_stage_parent = _resolved_stage_root(stage_root)
    home_roots = _default_home_roots() if _home_roots is None else tuple(
        Path(home).expanduser().resolve(strict=False) for home in _home_roots
    )
    _validate_stage_location(
        resolved_stage,
        resolved_source,
        resolved_library,
        home_roots,
    )
    stage_parent_input = Path(stage_root).expanduser().parent
    try:
        stage_parent_info = stage_parent_input.lstat()
    except OSError as exc:
        raise StageError(f"stage parent is unavailable: {stage_parent_input}") from exc
    if _is_reparse_point(stage_parent_input, stage_parent_info):
        raise StageError(f"stage parent must not be a symlink or reparse point: {stage_parent_input}")
    if resolved_stage.name != release_id:
        raise StageError("final stage directory name must match the release ID")
    if _path_lexists(Path(stage_root).expanduser()) or resolved_stage.exists():
        raise StageError(f"final stage already exists: {resolved_stage}")

    volume_identity = _stat_volume_identity if _volume_identity is None else _volume_identity
    library_volume = _normalized_volume_info(volume_identity(resolved_library))
    stage_volume = _normalized_volume_info(volume_identity(resolved_stage_parent))
    for label, volume in (
        ("canonical library", library_volume),
        ("stage parent", stage_volume),
    ):
        if volume.filesystem is not None and volume.filesystem.upper() != "NTFS":
            raise StageError(f"{label} must use NTFS, not {volume.filesystem}")
    if library_volume.identity != stage_volume.identity:
        raise StageError("canonical library and stage parent must be on the same volume")

    is_reparse = _is_reparse_point if _is_reparse is None else _is_reparse
    with _PreservingExitStack() as resources:
        try:
            library_root_info = resolved_library.lstat()
            stage_parent_resolved_info = resolved_stage_parent.lstat()
        except OSError as exc:
            raise StageError("source or stage parent changed before handle retention") from exc
        _library_handle = _open_locked_directory(
            resolved_library,
            library_root_info,
            resources,
        )
        stage_parent_handle = _open_locked_directory(
            resolved_stage_parent,
            stage_parent_resolved_info,
            resources,
        )
        if _directory_entry_exists(stage_parent_handle, release_id):
            raise StageError(f"final stage already exists: {resolved_stage}")

        inventory, _scanned_library_handle, ignored_cache = _scan_library(
            resolved_library,
            is_reparse,
            resources,
        )
        quarantined_pdfs: tuple[QuarantinedPdfRecord, ...] = ()
        quarantined_entries: dict[PurePosixPath, _InventoryEntry] = {}
        invalid_pdf_manifest_sha256: str | None = None
        if invalid_pdf_manifest is not None:
            (
                declarations,
                invalid_pdf_manifest_sha256,
                invalid_manifest_file,
            ) = _load_invalid_pdf_manifest(
                invalid_pdf_manifest,
                source_root=resolved_source,
                library_root=resolved_library,
                stage_root=resolved_stage,
                resources=resources,
            )
            probe = (
                _probe_pdf_readability
                if _pdf_readability_probe is None
                else _pdf_readability_probe
            )
            quarantined_pdfs, quarantined_entries = _validate_quarantine_declarations(
                inventory,
                declarations,
                is_reparse=is_reparse,
                probe=probe,
            )
        else:
            invalid_manifest_file = None
        valid_inventory = tuple(
            entry for entry in inventory if entry.relative not in quarantined_entries
        )
        legacy_renames = (
            LEGACY_BOOK_RENAMES if _legacy_renames is None else _legacy_renames
        )
        targets, renamed_paths = _portable_target_map(valid_inventory, legacy_renames)

        token_factory = uuid.uuid4 if _token_factory is None else _token_factory
        token = str(token_factory())
        if _BUILD_TOKEN_RE.fullmatch(token) is None:
            raise StageError(
                "build token must contain only ASCII letters, digits, and hyphens"
            )
        build_name = f"{resolved_stage.name}.building-{token}"
        topology_targets = dict(targets)
        for record in quarantined_pdfs:
            topology_targets[record.relative_path] = record.quarantine_path
        if quarantined_pdfs:
            topology_targets[PurePosixPath("__quarantine_catalog__")] = _QUARANTINE_CATALOG
        build_handle, data_handle, app_handle, backend_handle, destination_directories = (
            _create_retained_destination_topology(
                stage_parent_handle,
                build_name,
                topology_targets,
                resources,
            )
        )
        build_root = build_handle.path
        books_root = build_root / "data" / "books"
        books_handle = destination_directories[PurePosixPath(".")]
        output_bindings = (
            (stage_parent_handle, build_name, build_handle),
            (build_handle, "data", data_handle),
            (data_handle, "books", books_handle),
            (build_handle, "app", app_handle),
            (app_handle, "backend", backend_handle),
            *(
                (
                    destination_directories[relative.parent],
                    relative.name,
                    retained,
                )
                for relative, retained in sorted(
                    destination_directories.items(),
                    key=lambda item: (len(item[0].parts), item[0].as_posix()),
                )
                if relative != PurePosixPath(".")
            ),
        )

        total = len(inventory)
        if on_progress is not None:
            on_progress(_progress("linking-library", 5.0, 0, total, started_at))
        source_records: list[SourceFileRecord] = []
        expected_staged: dict[PurePosixPath, _InventoryEntry] = {}
        for index, entry in enumerate(valid_inventory):
            target_relative = targets[entry.relative]
            destination_parent = destination_directories[target_relative.parent]
            destination = destination_parent.path / target_relative.name
            if _before_link is not None:
                try:
                    _before_link(index, entry.source, destination)
                except OSError as exc:
                    raise StageError(
                        f"source changed during staging: {entry.relative.as_posix()}"
                    ) from exc
            _assert_source_unchanged(entry, is_reparse)
            if _directory_entry_exists(destination_parent, target_relative.name):
                raise StageError(f"staged destination already exists: {destination}")
            _create_hardlink_from_handles(
                entry,
                destination_parent,
                target_relative.name,
            )
            if _link_created is not None:
                _link_created(index, entry.source, destination)
            linked, linked_handle_identity = _staged_file_info(
                destination_parent,
                target_relative.name,
            )
            if (
                (linked.st_dev, linked.st_ino) != (entry.device, entry.file_id)
                or linked_handle_identity != entry.source_handle.handle_identity
            ):
                raise StageError(
                    f"hardlink identity mismatch for: {target_relative.as_posix()}"
                )
            expected_staged[target_relative] = entry
            source_records.append(
                SourceFileRecord(
                    canonical_path=entry.relative,
                    staged_path=target_relative,
                    size=entry.size,
                    mtime_ns=entry.mtime_ns,
                    device=entry.device,
                    file_id=entry.file_id,
                )
            )
            if _after_link is not None:
                try:
                    _after_link(index, entry.source, destination)
                except OSError as exc:
                    raise StageError("staged directory topology changed") from exc
            if on_progress is not None:
                completed = index + 1
                on_progress(
                    _progress(
                        "linking-library",
                        5.0 + (15.0 * completed / total),
                        completed,
                        total,
                        started_at,
                    )
                )

        for offset, record in enumerate(quarantined_pdfs, start=len(valid_inventory)):
            entry = quarantined_entries[record.relative_path]
            target_relative = record.quarantine_path
            destination_parent = destination_directories[target_relative.parent]
            destination = destination_parent.path / target_relative.name
            if _before_link is not None:
                try:
                    _before_link(offset, entry.source, destination)
                except OSError as exc:
                    raise StageError(
                        f"source changed during staging: {entry.relative.as_posix()}"
                    ) from exc
            _assert_source_unchanged(entry, is_reparse)
            if _directory_entry_exists(destination_parent, target_relative.name):
                raise StageError(f"staged destination already exists: {destination}")
            _create_hardlink_from_handles(entry, destination_parent, target_relative.name)
            if _link_created is not None:
                _link_created(offset, entry.source, destination)
            linked, linked_handle_identity = _staged_file_info(
                destination_parent,
                target_relative.name,
            )
            if (
                (linked.st_dev, linked.st_ino) != (entry.device, entry.file_id)
                or linked_handle_identity != entry.source_handle.handle_identity
            ):
                raise StageError(
                    f"quarantine hardlink identity mismatch: {target_relative.as_posix()}"
                )
            expected_staged[target_relative] = entry
            if _after_link is not None:
                try:
                    _after_link(offset, entry.source, destination)
                except OSError as exc:
                    raise StageError("staged directory topology changed") from exc
            if on_progress is not None:
                completed = offset + 1
                on_progress(
                    _progress(
                        "linking-library",
                        5.0 + (15.0 * completed / total),
                        completed,
                        total,
                        started_at,
                    )
                )

        _assert_inventory_unchanged(inventory, resolved_library, is_reparse)
        _validate_staged_mirror(
            stage_parent_handle,
            build_handle,
            data_handle,
            destination_directories,
            expected_staged,
            is_reparse,
            resources,
        )
        quarantine_catalog_sha256: str | None = None
        quarantine_catalog_size = 0
        if quarantined_pdfs:
            catalog_payload = _canonical_json_bytes(
                {
                    "schema_version": 1,
                    "entries": [_catalog_entry(record) for record in quarantined_pdfs],
                }
            )
            catalog_parent = destination_directories[_QUARANTINE_CATALOG.parent]
            catalog_path = catalog_parent.path / _QUARANTINE_CATALOG.name
            try:
                if catalog_parent.windows:
                    with catalog_path.open("xb") as handle:
                        handle.write(catalog_payload)
                        handle.flush()
                        os.fsync(handle.fileno())
                    catalog_info = catalog_path.lstat()
                else:
                    descriptor = os.open(
                        _QUARANTINE_CATALOG.name,
                        os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW,
                        0o600,
                        dir_fd=catalog_parent.raw,
                    )
                    try:
                        with os.fdopen(descriptor, "wb", closefd=False) as handle:
                            handle.write(catalog_payload)
                            handle.flush()
                            os.fsync(handle.fileno())
                    finally:
                        os.close(descriptor)
                    catalog_info = os.stat(
                        _QUARANTINE_CATALOG.name,
                        dir_fd=catalog_parent.raw,
                        follow_symlinks=False,
                    )
            except FileExistsError as exc:
                raise StageError("quarantine catalog destination already exists") from exc
            except OSError as exc:
                raise StageError("cannot publish quarantine catalog") from exc
            _open_locked_file(
                catalog_path,
                _QUARANTINE_CATALOG.name,
                catalog_parent,
                catalog_info,
                resources,
            )
            quarantine_catalog_sha256 = hashlib.sha256(catalog_payload).hexdigest()
            quarantine_catalog_size = len(catalog_payload)
        retained_resources = resources.pop_all()
        try:
            return HardlinkMirrorLease(
                build_root=build_root,
                release_id=release_id,
                book_file_count=total,
                book_bytes=sum(entry.size for entry in inventory),
                ignored_thumbnail_cache_file_count=ignored_cache.file_count,
                ignored_thumbnail_cache_bytes=ignored_cache.logical_bytes,
                renamed_paths=renamed_paths,
                source_files=tuple(source_records),
                _resources=retained_resources,
                _output_bindings=output_bindings,
                _output_directories={
                    "build": build_handle,
                    "data": data_handle,
                    "books": books_handle,
                    "app": app_handle,
                    "backend": backend_handle,
                },
                _quarantined_pdfs=quarantined_pdfs,
                _invalid_pdf_manifest_sha256=invalid_pdf_manifest_sha256,
                _quarantine_catalog_sha256=quarantine_catalog_sha256,
                _quarantine_catalog_size=quarantine_catalog_size,
                _invalid_manifest_file=invalid_manifest_file,
            )
        except BaseException as exc:
            try:
                retained_resources.close()
            except BaseException as cleanup:
                _add_cleanup_note(exc, cleanup)
            raise


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _canonical_json_bytes(value: object) -> bytes:
    return (
        json.dumps(
            value,
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
        )
        + "\n"
    ).encode("utf-8")


def _path_set_digest(paths: set[str]) -> str:
    return hashlib.sha256("\n".join(sorted(paths)).encode("utf-8")).hexdigest()


def _fsync_file(path: Path) -> None:
    with path.open("r+b") as handle:
        handle.flush()
        os.fsync(handle.fileno())


def _fsync_directory(path: Path) -> None:
    """Flush a directory boundary where the host exposes directory fsync."""

    if os.name == "nt":
        # Windows directory handles cannot be opened through os.open(). The
        # no-replace publication below uses MOVEFILE_WRITE_THROUGH; every file
        # written before that boundary is explicitly fsynced here.
        return
    descriptor = os.open(path, os.O_RDONLY)
    try:
        os.fsync(descriptor)
    finally:
        os.close(descriptor)


def _posix_rename_no_replace(source: Path, destination: Path) -> None:
    """Atomically rename without replacement, or fail before any mutation."""

    source_bytes = os.fsencode(source)
    destination_bytes = os.fsencode(destination)
    library = ctypes.CDLL(None, use_errno=True)
    if sys.platform.startswith("linux"):
        renameat2 = getattr(library, "renameat2", None)
        if renameat2 is None:
            raise StageError("atomic no-replace rename is unavailable on this Linux host")
        renameat2.argtypes = (
            ctypes.c_int,
            ctypes.c_char_p,
            ctypes.c_int,
            ctypes.c_char_p,
            ctypes.c_uint,
        )
        renameat2.restype = ctypes.c_int
        result = renameat2(-100, source_bytes, -100, destination_bytes, 1)
    elif sys.platform == "darwin":
        renamex = getattr(library, "renamex_np", None)
        if renamex is None:
            raise StageError("atomic no-replace rename is unavailable on this macOS host")
        renamex.argtypes = (ctypes.c_char_p, ctypes.c_char_p, ctypes.c_uint)
        renamex.restype = ctypes.c_int
        result = renamex(source_bytes, destination_bytes, 0x00000004)
    else:
        raise StageError("atomic no-replace rename is unavailable on this POSIX host")
    if result == 0:
        return
    error = ctypes.get_errno()
    if error in {errno.EEXIST, errno.ENOTEMPTY}:
        raise FileExistsError(error, os.strerror(error), destination)
    if error in {errno.ENOSYS, errno.EINVAL, getattr(errno, "ENOTSUP", errno.EINVAL)}:
        raise StageError("atomic no-replace rename is unsupported by this filesystem")
    raise OSError(error, os.strerror(error), destination)


def _rename_no_clobber(source: Path, destination: Path, label: str) -> None:
    if source.parent != destination.parent:
        raise StageError(f"{label} publication must remain within one directory")
    if _path_lexists(destination):
        raise StageError(f"{label} already exists: {destination}")
    try:
        if os.name == "nt":
            move_file = ctypes.windll.kernel32.MoveFileExW
            move_file.argtypes = (wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.DWORD)
            move_file.restype = wintypes.BOOL
            if not move_file(str(source), str(destination), 0x00000008):
                raise ctypes.WinError(ctypes.get_last_error())
        else:
            _posix_rename_no_replace(source, destination)
    except OSError as exc:
        if _path_lexists(destination):
            raise StageError(f"{label} already exists: {destination}") from exc
        raise StageError(f"cannot publish {label}: {destination}") from exc
    _fsync_directory(destination.parent)


def _temporary_sibling(output: Path) -> Path:
    return output.with_name(f".{output.name}.building-{uuid.uuid4().hex}")


def _sqlite_file_uri(path: Path, *, immutable: bool = True) -> str:
    """Return an encoded absolute SQLite URI with a fixed readonly query."""

    try:
        resolved = Path(path).resolve(strict=True)
    except (OSError, RuntimeError) as exc:
        raise StageError(f"cannot resolve generated database: {path}") from exc
    parameters = [("mode", "ro")]
    if immutable:
        parameters.append(("immutable", "1"))
    return f"{resolved.as_uri()}?{urlencode(parameters)}"


def _sqlite_connection(path: Path) -> sqlite3.Connection:
    try:
        connection = sqlite3.connect(_sqlite_file_uri(path), uri=True)
    except sqlite3.Error as exc:
        raise StageError(f"cannot open generated database: {path}") from exc
    connection.row_factory = sqlite3.Row
    return connection


def _required_tables(
    connection: sqlite3.Connection,
    required: set[str],
    label: str,
) -> set[str]:
    tables = {
        str(row[0])
        for row in connection.execute(
            "SELECT name FROM sqlite_master WHERE type IN ('table', 'view')"
        )
    }
    missing = required - tables
    if missing:
        raise StageError(f"{label} schema is missing tables: {sorted(missing)!r}")
    return tables


def _quick_check(connection: sqlite3.Connection, label: str) -> str:
    try:
        rows = [str(row[0]) for row in connection.execute("PRAGMA quick_check")]
    except sqlite3.Error as exc:
        raise StageError(f"{label} quick_check failed") from exc
    if rows != ["ok"]:
        raise StageError(f"{label} quick_check failed: {rows!r}")
    return "ok"


def _integrity_check(connection: sqlite3.Connection, label: str) -> str:
    try:
        rows = [str(row[0]) for row in connection.execute("PRAGMA integrity_check")]
    except sqlite3.Error as exc:
        raise StageError(f"{label} integrity_check failed") from exc
    if rows != ["ok"]:
        raise StageError(f"{label} integrity_check failed: {rows!r}")
    return "ok"


def _validate_library_database(path: Path, expected_pdfs: set[str]) -> dict:
    label = "library index"
    connection = _sqlite_connection(path)
    try:
        quick = _quick_check(connection, label)
        integrity = _integrity_check(connection, label)
        tables = _required_tables(connection, {"meta", "books", "chapters"}, label)
        rows = connection.execute(
            "SELECT id, title, subtitle, href FROM books ORDER BY id"
        ).fetchall()
        actual = {
            str(row["id"]): (
                str(row["title"]),
                str(row["subtitle"]),
                str(row["href"]),
            )
            for row in rows
        }
        expected = {}
        for relative in expected_pdfs:
            portable = PurePosixPath(relative)
            folder = portable.parent.as_posix()
            expected[relative] = (
                portable.stem,
                "General" if folder == "." else folder,
                f"/library?path={quote(relative)}",
            )
        if len(actual) != len(rows) or actual != expected:
            raise StageError(
                "library index rows are not exact staged-PDF title/path/href associations"
            )
        chapter_count = int(
            connection.execute("SELECT COUNT(*) FROM chapters").fetchone()[0]
        )
        if chapter_count:
            raise StageError(
                "library index contains nonauthoritative chapter entities"
            )
        row_counts = {
            "books": len(rows),
            "chapters": chapter_count,
            "meta": int(connection.execute("SELECT COUNT(*) FROM meta").fetchone()[0]),
        }
        return {
            "quick_check": quick,
            "integrity_check": integrity,
            "tables": sorted(tables),
            "row_counts": row_counts,
            "checks": {
                "book_paths_exact": True,
                "deep_links_exact": True,
            },
        }
    except sqlite3.Error as exc:
        raise StageError(f"{label} semantic validation failed") from exc
    finally:
        connection.close()


def _suggestion_norm(value: str) -> str:
    decomposed = unicodedata.normalize("NFKD", value)
    without_marks = "".join(
        character for character in decomposed if not unicodedata.combining(character)
    )
    normalized = "".join(
        character.casefold() if character.isalnum() else " "
        for character in without_marks
    )
    return re.sub(r"\s+", " ", normalized).strip()


def _unprobed_temp_parent() -> Path:
    """Select the configured/system temp parent without tempfile's write probe."""

    if tempfile.tempdir is not None:
        return Path(os.fsdecode(tempfile.tempdir))
    for variable in ("TMPDIR", "TEMP", "TMP"):
        configured = os.environ.get(variable)
        if configured:
            return Path(configured)
    if os.name == "nt":
        candidates = []
        local_app_data = os.environ.get("LOCALAPPDATA")
        system_root = os.environ.get("SYSTEMROOT")
        if local_app_data:
            candidates.append(Path(local_app_data) / "Temp")
        candidates.append(Path.home() / "AppData" / "Local" / "Temp")
        if system_root:
            candidates.append(Path(system_root) / "Temp")
        candidates.extend((Path("C:/TEMP"), Path("C:/TMP")))
    else:
        candidates = [Path("/tmp"), Path("/var/tmp"), Path("/usr/tmp")]
    for candidate in candidates:
        try:
            info = candidate.lstat()
        except OSError:
            continue
        if stat.S_ISDIR(info.st_mode) and not _is_reparse_point(candidate, info):
            return candidate
    raise StageError("no safe temporary parent is configured or available")


def _validated_fts_temp_parent(forbidden_roots: tuple[Path, ...]) -> Path:
    candidate = _unprobed_temp_parent().expanduser()
    try:
        initial = candidate.lstat()
        resolved = candidate.resolve(strict=True)
    except (OSError, RuntimeError) as exc:
        raise StageError(f"FTS temporary parent is unavailable: {candidate}") from exc
    if _is_reparse_point(candidate, initial):
        raise StageError("FTS temporary parent must not be a symlink or reparse point")
    if not stat.S_ISDIR(initial.st_mode) or not resolved.is_dir():
        raise StageError("FTS temporary parent must be a regular directory")
    if not os.access(resolved, os.W_OK | os.X_OK):
        raise StageError("FTS temporary parent is not writable and searchable")
    for forbidden in forbidden_roots:
        try:
            protected = Path(forbidden).expanduser().resolve(strict=False)
        except (OSError, RuntimeError) as exc:
            raise StageError(f"cannot resolve protected temporary root: {forbidden}") from exc
        if _is_within(resolved, protected) or _is_within(protected, resolved):
            raise StageError(
                f"FTS temporary parent overlaps a protected release root: {resolved}"
            )
    return resolved


def _create_fts_temp_root(
    resources: contextlib.ExitStack,
    forbidden_roots: tuple[Path, ...],
) -> tuple[Path, _LockedDirectory]:
    """Create private scratch storage under a retained, prevalidated parent.

    Windows handles exclude rename/delete while verification runs. As with the
    POSIX release lease, a retained descriptor cannot exclude a same-user rename,
    so POSIX callers must control external writers during this short lifetime.
    """

    parent = _validated_fts_temp_parent(forbidden_roots)
    try:
        parent_info = parent.lstat()
    except OSError as exc:
        raise StageError(f"FTS temporary parent became unavailable: {parent}") from exc
    parent_handle = _open_locked_directory(parent, parent_info, resources)
    temporary_root = Path(
        resources.enter_context(
            tempfile.TemporaryDirectory(
                prefix="medos-fts-verify-",
                dir=parent_handle.path,
            )
        )
    )
    try:
        temporary_info = temporary_root.lstat()
    except OSError as exc:
        raise StageError("FTS temporary directory became unavailable") from exc
    if os.name != "nt" and temporary_info.st_mode & 0o077:
        raise StageError("FTS temporary directory permissions are not private")
    temporary_handle = _open_locked_directory(
        temporary_root,
        temporary_info,
        resources,
        parent=parent_handle,
        name=temporary_root.name,
    )
    return temporary_root, temporary_handle


def _fts_vocab_summary(
    connection: sqlite3.Connection,
    fts_table: str,
    columns: tuple[str, ...],
    expected_rows,
    *,
    forbidden_temp_roots: tuple[Path, ...],
    tokenizer: str | None = None,
) -> tuple[int, str]:
    """Stream-compare actual FTS tokens with a bounded, disk-backed rebuild."""

    database_rows = connection.execute("PRAGMA database_list").fetchall()
    database_file = next(
        (str(row[2]) for row in database_rows if str(row[1]) == "main"),
        "",
    )
    if not database_file:
        raise StageError(f"cannot locate the immutable source for {fts_table}")
    with _PreservingExitStack() as resources:
        temporary_root, temporary_handle = _create_fts_temp_root(
            resources,
            forbidden_temp_roots,
        )
        expected_path = temporary_root / "expected.sqlite"
        if temporary_handle.windows:
            descriptor = os.open(
                expected_path,
                os.O_CREAT | os.O_EXCL | os.O_RDWR,
                0o600,
            )
        else:
            descriptor = os.open(
                expected_path.name,
                os.O_CREAT | os.O_EXCL | os.O_RDWR,
                0o600,
                dir_fd=temporary_handle.raw,
            )
        os.close(descriptor)
        expected_connection = sqlite3.connect(expected_path, uri=True)
        resources.callback(expected_connection.close)
        expected_connection.execute("PRAGMA journal_mode=OFF")
        expected_connection.execute("PRAGMA synchronous=OFF")
        expected_connection.execute("PRAGMA temp_store=FILE")
        source_uri = _sqlite_file_uri(Path(database_file))
        expected_connection.execute("ATTACH DATABASE ? AS stage", (source_uri,))
        quoted_columns = ",".join(f'"{column}"' for column in columns)
        tokenize_clause = f", tokenize='{tokenizer}'" if tokenizer else ""
        expected_connection.execute(
            f"CREATE VIRTUAL TABLE expected_fts USING fts5({quoted_columns}{tokenize_clause})"
        )
        placeholders = ",".join("?" for _ in range(len(columns) + 1))
        insert_sql = (
            f"INSERT INTO expected_fts(rowid,{quoted_columns}) VALUES({placeholders})"
        )
        iterator = iter(expected_rows)
        while True:
            chunk: list[tuple] = []
            for _index in range(512):
                try:
                    chunk.append(tuple(next(iterator)))
                except StopIteration:
                    break
            if not chunk:
                break
            expected_connection.executemany(insert_sql, chunk)
        expected_connection.execute(
            "CREATE VIRTUAL TABLE temp.actual_vocab "
            f"USING fts5vocab('stage', '{fts_table}', 'instance')"
        )
        expected_connection.execute(
            "CREATE VIRTUAL TABLE temp.expected_vocab "
            "USING fts5vocab('main', 'expected_fts', 'instance')"
        )
        actual_cursor = expected_connection.execute(
            "SELECT term,doc,col,offset FROM temp.actual_vocab "
            "ORDER BY term,doc,col,offset"
        )
        expected_cursor = expected_connection.execute(
            "SELECT term,doc,col,offset FROM temp.expected_vocab "
            "ORDER BY term,doc,col,offset"
        )
        digest = hashlib.sha256()
        count = 0
        while True:
            actual_chunk = actual_cursor.fetchmany(1024)
            expected_chunk = expected_cursor.fetchmany(1024)
            normalized_actual = [
                (str(term), int(document), str(column), int(offset))
                for term, document, column, offset in actual_chunk
            ]
            normalized_expected = [
                (str(term), int(document), str(column), int(offset))
                for term, document, column, offset in expected_chunk
            ]
            if normalized_actual != normalized_expected:
                raise StageError(
                    f"{fts_table} indexed tokens differ from authoritative content"
                )
            if not normalized_actual:
                break
            for row in normalized_actual:
                digest.update(_canonical_json_bytes(list(row)))
            count += len(normalized_actual)
        return count, digest.hexdigest()


def _malformed_legacy_book_norms() -> set[str]:
    return {_suggestion_norm(source.stem) for source in LEGACY_BOOK_RENAMES}


def _contains_malformed_legacy_book_form(values) -> bool:
    normalized = _suggestion_norm(" ".join(str(value or "") for value in values))
    padded = f" {normalized} "
    return any(
        malformed and f" {malformed} " in padded
        for malformed in _malformed_legacy_book_norms()
    )


def _validate_chapter_database(
    path: Path,
    expected_pdfs: set[str],
    *,
    forbidden_temp_roots: tuple[Path, ...] = (),
) -> dict:
    label = "chapter index"
    connection = _sqlite_connection(path)
    try:
        quick = _quick_check(connection, label)
        integrity = _integrity_check(connection, label)
        tables = _required_tables(
            connection,
            {"meta", "books", "headings", "heading_fts"},
            label,
        )
        book_rows = connection.execute(
            "SELECT id, title, folder, path, status FROM books ORDER BY id"
        ).fetchall()
        book_paths = {str(row["id"]) for row in book_rows}
        stored_paths = {str(row["path"]) for row in book_rows}
        if book_paths != expected_pdfs or stored_paths != expected_pdfs:
            raise StageError("chapter index does not match the staged PDF path set")
        if any(str(row["status"]) == "failed" for row in book_rows):
            raise StageError("chapter index contains failed PDF rows")
        expected_book_faces = {
            relative: (
                PurePosixPath(relative).stem,
                "General"
                if PurePosixPath(relative).parent.as_posix() == "."
                else PurePosixPath(relative).parent.as_posix(),
            )
            for relative in expected_pdfs
        }
        actual_book_faces = {
            str(row["id"]): (str(row["title"]), str(row["folder"]))
            for row in book_rows
        }
        if len(actual_book_faces) != len(book_rows) or actual_book_faces != expected_book_faces:
            raise StageError("chapter index book-facing titles differ from staged PDF paths")
        library_path = connection.execute(
            "SELECT value FROM meta WHERE key='library_path'"
        ).fetchone()
        if library_path is None or str(library_path[0]) != "data/books":
            raise StageError("chapter index retains a nonportable library root")
        heading_count = int(
            connection.execute("SELECT COUNT(*) FROM headings").fetchone()[0]
        )
        for row in connection.execute(
            "SELECT id,book_id,page,href FROM headings ORDER BY id"
        ):
            book_id = str(row["book_id"])
            page = int(row["page"])
            expected_href = f"/library?path={quote(book_id)}&page={page}"
            if book_id not in expected_pdfs or str(row["href"]) != expected_href:
                raise StageError("chapter index contains a noncanonical deep-link association")
        fts_count = int(
            connection.execute("SELECT COUNT(*) FROM heading_fts_docsize").fetchone()[0]
        )
        if fts_count != heading_count:
            raise StageError("chapter FTS content count does not match headings")
        mapped_targets = tuple(
            target.as_posix() for target in LEGACY_BOOK_RENAMES.values()
        )
        placeholders = ",".join("?" for _ in mapped_targets)
        mapped_heading_rows = connection.execute(
            "SELECT h.title,h.hierarchy,h.search_text,b.title,b.folder "
            "FROM headings h JOIN books b ON b.id=h.book_id "
            f"WHERE h.book_id IN ({placeholders})",
            mapped_targets,
        )
        if any(
            _contains_malformed_legacy_book_form(row)
            for row in mapped_heading_rows
        ):
            raise StageError("chapter index contains a malformed mapped-book form")
        _fts_count, _fts_digest = _fts_vocab_summary(
            connection,
            "heading_fts",
            ("title", "book_title", "folder", "hierarchy", "search_text"),
            connection.execute(
                "SELECT h.id,h.title,b.title,b.folder,h.hierarchy,h.search_text "
                "FROM headings h JOIN books b ON b.id=h.book_id ORDER BY h.id"
            ),
            forbidden_temp_roots=forbidden_temp_roots,
        )
        row_counts = {
            "books": len(book_rows),
            "headings": heading_count,
            "heading_fts": fts_count,
            "meta": int(connection.execute("SELECT COUNT(*) FROM meta").fetchone()[0]),
        }
        return {
            "quick_check": quick,
            "integrity_check": integrity,
            "tables": sorted(tables),
            "row_counts": row_counts,
            "checks": {
                "book_paths_exact": True,
                "deep_links_exact": True,
                "library_root_portable": True,
                "fts_content_exact": True,
                "representative_fts": True,
            },
        }
    except sqlite3.Error as exc:
        raise StageError(f"{label} semantic validation failed") from exc
    finally:
        connection.close()


def _authoritative_global_book_rows(
    library_index: Path,
    chapter_index: Path,
) -> list[dict]:
    rows: list[dict] = []
    library = _sqlite_connection(library_index)
    try:
        books = library.execute(
            "SELECT id,title,subtitle FROM books WHERE title != '' ORDER BY id"
        ).fetchall()
    finally:
        library.close()
    for book in books:
        relative = str(book["id"])
        raw_title = str(book["title"] or PurePosixPath(relative).stem)
        folder = PurePosixPath(relative).parts[0] if "/" in relative else ""
        display = global_search_builder.book_priority.display_title(
            raw_title,
            folder,
            relative,
        )
        authority = global_search_builder.book_priority.base_bonus(
            raw_title,
            folder,
            relative,
        )
        item = global_search_builder.entry(
            "books",
            "book",
            relative,
            display,
            str(book["subtitle"] or "Book"),
            f"/library?path={quote(relative)}",
            " ".join(filter(None, (raw_title, display, folder))),
            220 + authority,
        )
        item["title_norm"] = global_search_builder.norm(item["title"])
        rows.append(item)

    chapters = _sqlite_connection(chapter_index)
    try:
        heading_rows = chapters.execute(
            "SELECT h.id,h.book_id,h.title,h.hierarchy,h.page,b.title AS book_title,b.folder "
            "FROM headings h JOIN books b ON b.id=h.book_id "
            "WHERE h.title != '' ORDER BY h.id"
        ).fetchall()
    finally:
        chapters.close()
    for heading in heading_rows:
        book_id = str(heading["book_id"])
        page = int(heading["page"] or 0) or None
        book_label = global_search_builder.book_priority.display_title(
            str(heading["book_title"] or ""),
            str(heading["folder"] or ""),
            book_id,
        )
        subtitle = global_search_builder.search_router._chapter_subtitle(
            book_label,
            str(heading["hierarchy"] or ""),
            page,
        )
        href = f"/library?path={quote(book_id)}" + (f"&page={page}" if page else "")
        authority = global_search_builder.book_priority.base_bonus(
            str(heading["book_title"] or ""),
            str(heading["folder"] or ""),
            book_id,
        )
        search_text = " ".join(
            str(value or "")
            for value in (
                heading["title"],
                heading["hierarchy"],
                heading["book_title"],
                heading["folder"],
            )
        )
        item = global_search_builder.entry(
            "books",
            "chapter",
            f"chapter:{int(heading['id'])}",
            str(heading["title"]),
            subtitle,
            href,
            search_text,
            270 + authority,
        )
        item["title_norm"] = global_search_builder.norm(item["title"])
        rows.append(item)
    return rows


def _authoritative_abbreviation_suggestions(rows) -> list[tuple[str, str, str, float, str]]:
    """Run the unchanged production contract over validated entry authority."""

    entries = [
        {
            "source": str(row["source"]),
            "title": str(row["title"]),
            "weight": float(row["weight"]),
        }
        for row in rows
    ]
    return global_search_builder.abbreviation_suggestions(entries)


def _exact_sqlite_rows_equal(actual: list[tuple], expected: list[tuple]) -> bool:
    return len(actual) == len(expected) and all(
        len(actual_row) == len(expected_row)
        and all(
            type(actual_value) is type(expected_value)
            and actual_value == expected_value
            for actual_value, expected_value in zip(actual_row, expected_row)
        )
        for actual_row, expected_row in zip(actual, expected)
    )


def _validate_global_database(
    path: Path,
    expected_pdfs: set[str],
    library_index: Path | None = None,
    chapter_index: Path | None = None,
    *,
    forbidden_temp_roots: tuple[Path, ...] = (),
) -> dict:
    label = "global search index"
    if library_index is None:
        library_index = path.parent.parent / "app" / "backend" / "library_index.sqlite3"
    if chapter_index is None:
        chapter_index = path.parent / "book_chapter_index.sqlite"
    expected_book_rows = _authoritative_global_book_rows(library_index, chapter_index)
    connection = _sqlite_connection(path)
    try:
        quick = _quick_check(connection, label)
        integrity = _integrity_check(connection, label)
        tables = _required_tables(
            connection,
            {"meta", "entries", "entries_fts", "suggestions", "abbr_suggestions"},
            label,
        )
        entry_columns = (
            "source",
            "kind",
            "external_id",
            "title",
            "title_norm",
            "subtitle",
            "href",
            "search_text",
            "preview_json",
            "weight",
        )
        actual_book_rows = [
            tuple(row)
            for row in connection.execute(
                f"SELECT {','.join(entry_columns)} FROM entries "
                "WHERE source='books' ORDER BY kind,external_id,title_norm,id"
            ).fetchall()
        ]
        expected_tuples = [
            tuple(row[column] for column in entry_columns)
            for row in expected_book_rows
        ]
        actual_book_rows.sort(key=repr)
        expected_tuples.sort(key=repr)
        if actual_book_rows != expected_tuples:
            raise StageError(
                "global book/chapter rows do not exactly match authoritative indexes"
            )
        book_rows = [row for row in expected_book_rows if row["kind"] == "book"]
        chapter_rows = [row for row in expected_book_rows if row["kind"] == "chapter"]
        if {str(row["external_id"]) for row in book_rows} != expected_pdfs:
            raise StageError("global search authoritative book set is incomplete")

        entry_count = int(
            connection.execute("SELECT COUNT(*) FROM entries").fetchone()[0]
        )
        fts_count = int(
            connection.execute("SELECT COUNT(*) FROM entries_fts_docsize").fetchone()[0]
        )
        if fts_count != entry_count:
            raise StageError("global search FTS row inventory differs from entries")
        _fts_token_count, _fts_digest = _fts_vocab_summary(
            connection,
            "entries_fts",
            ("title", "subtitle", "search_text"),
            connection.execute(
                "SELECT id,title,subtitle,search_text FROM entries ORDER BY id"
            ),
            forbidden_temp_roots=forbidden_temp_roots,
            tokenizer="unicode61 remove_diacritics 2",
        )

        expected_suggestions = global_search_builder.owned_suggestions(
            expected_book_rows
        )
        actual_suggestions = [
            tuple(row)
            for row in connection.execute(
                "SELECT term,term_norm,weight,source FROM suggestions "
                "WHERE source='books' ORDER BY source,term_norm,weight DESC,term"
            ).fetchall()
        ]
        actual_suggestions.sort(key=repr)
        expected_suggestions.sort(key=repr)
        if actual_suggestions != expected_suggestions:
            raise StageError(
                "global book suggestions differ in display, norm, kind/source, or multiplicity"
            )

        actual_abbreviations = [
            tuple(row)
            for row in connection.execute(
            "SELECT abbr_norm,expansion,expansion_norm,weight,source "
            "FROM abbr_suggestions ORDER BY abbr_norm,expansion_norm,weight DESC,source"
            )
        ]
        expected_abbreviations = _authoritative_abbreviation_suggestions(
            connection.execute(
                "SELECT source,title,weight FROM entries ORDER BY id"
            )
        )
        actual_abbreviations.sort(key=repr)
        expected_abbreviations.sort(key=repr)
        if not _exact_sqlite_rows_equal(
            actual_abbreviations,
            expected_abbreviations,
        ):
            raise StageError(
                "global abbreviation rows differ from authoritative production rows"
            )
        abbreviation_count = len(actual_abbreviations)

        mapped_targets = {
            target.as_posix() for target in LEGACY_BOOK_RENAMES.values()
        }
        chapter_connection = _sqlite_connection(chapter_index)
        try:
            mapped_external_ids = {
                f"chapter:{int(row[0])}"
                for row in chapter_connection.execute(
                    "SELECT id FROM headings WHERE book_id IN "
                    f"({','.join('?' for _ in mapped_targets)})",
                    tuple(sorted(mapped_targets)),
                )
            }
        finally:
            chapter_connection.close()
        mapped_external_ids.update(mapped_targets)
        relevant_rows = connection.execute(
            "SELECT title,subtitle,search_text FROM entries "
            "WHERE source='books' AND external_id IN "
            f"({','.join('?' for _ in mapped_external_ids)})",
            tuple(sorted(mapped_external_ids)),
        )
        if any(
            _contains_malformed_legacy_book_form(row)
            for row in relevant_rows
        ):
            raise StageError("global search contains a malformed mapped-book form")

        row_counts = {
            "entries": entry_count,
            "entries_fts": int(
                fts_count
            ),
            "suggestions": int(
                connection.execute("SELECT COUNT(*) FROM suggestions").fetchone()[0]
            ),
            "abbr_suggestions": abbreviation_count,
            "book_entries": len(book_rows),
            "chapter_entries": len(chapter_rows),
            "meta": int(connection.execute("SELECT COUNT(*) FROM meta").fetchone()[0]),
        }
        return {
            "quick_check": quick,
            "integrity_check": integrity,
            "tables": sorted(tables),
            "row_counts": row_counts,
            "checks": {
                "book_paths_exact": True,
                "deep_links_portable": True,
                "fts_content_exact": True,
                "suggestions_complete": True,
                "abbreviations_present": True,
                "legacy_terms_absent": True,
                "representative_fts": True,
            },
        }
    except sqlite3.Error as exc:
        raise StageError(f"{label} semantic validation failed") from exc
    finally:
        connection.close()


def _database_semantics(
    stage_root: Path,
    expected_pdfs: set[str],
    *,
    forbidden_temp_roots: tuple[Path, ...],
) -> dict[str, dict]:
    summaries: dict[str, dict] = {}
    for relative in _DATABASE_PATHS:
        path = stage_root / Path(*PurePosixPath(relative).parts)
        if not path.is_file():
            raise StageError(f"generated database is missing: {relative}")
        if relative == "app/backend/library_index.sqlite3":
            summary = _validate_library_database(path, expected_pdfs)
        elif relative == "data/book_chapter_index.sqlite":
            summary = _validate_chapter_database(
                path,
                expected_pdfs,
                forbidden_temp_roots=forbidden_temp_roots,
            )
        else:
            summary = _validate_global_database(
                path,
                expected_pdfs,
                stage_root / "app" / "backend" / "library_index.sqlite3",
                stage_root / "data" / "book_chapter_index.sqlite",
                forbidden_temp_roots=forbidden_temp_roots,
            )
        summaries[relative] = {
            "size": path.stat().st_size,
            "sha256": _sha256_file(path),
            **summary,
        }
    return summaries


def _fts_forbidden_roots(
    actual_stage_root: Path,
    declared_stage_root: Path,
    source_root: Path,
    library_root: Path,
) -> tuple[Path, ...]:
    candidates = (
        source_root,
        library_root,
        source_root / "app" / "backend",
        source_root / "app" / "backend" / "library_index.sqlite3",
        source_root / "data",
        source_root / "data" / "book_chapter_index.sqlite",
        source_root / "data" / "global_search.sqlite",
        actual_stage_root,
        declared_stage_root,
    )
    return tuple(dict.fromkeys(Path(path) for path in candidates))


def _builder_database_evidence(
    path: Path,
    relative: str,
    expected_pdfs: set[str],
) -> dict:
    """Collect receipt evidence without repeating authoritative semantics."""

    if relative == "app/backend/library_index.sqlite3":
        label = "library index"
        required = {"meta", "books", "chapters"}
        count_tables = {
            "books": "books",
            "chapters": "chapters",
            "meta": "meta",
        }
        checks = {
            "book_paths_exact": True,
            "deep_links_exact": True,
        }
    elif relative == "data/book_chapter_index.sqlite":
        label = "chapter index"
        required = {"meta", "books", "headings", "heading_fts"}
        count_tables = {
            "books": "books",
            "headings": "headings",
            "heading_fts": "heading_fts_docsize",
            "meta": "meta",
        }
        checks = {
            "book_paths_exact": True,
            "deep_links_exact": True,
            "library_root_portable": True,
            "fts_content_exact": True,
            "representative_fts": True,
        }
    else:
        label = "global search index"
        required = {
            "meta",
            "entries",
            "entries_fts",
            "suggestions",
            "abbr_suggestions",
        }
        count_tables = {
            "entries": "entries",
            "entries_fts": "entries_fts_docsize",
            "suggestions": "suggestions",
            "abbr_suggestions": "abbr_suggestions",
            "meta": "meta",
        }
        checks = {
            "book_paths_exact": True,
            "deep_links_portable": True,
            "fts_content_exact": True,
            "suggestions_complete": True,
            "abbreviations_present": True,
            "legacy_terms_absent": True,
            "representative_fts": True,
        }
    connection = _sqlite_connection(path)
    try:
        quick = _quick_check(connection, label)
        integrity = _integrity_check(connection, label)
        tables = _required_tables(connection, required, label)
        row_counts = {
            name: int(
                connection.execute(f'SELECT COUNT(*) FROM "{table}"').fetchone()[0]
            )
            for name, table in count_tables.items()
        }
        if relative == "data/global_search.sqlite":
            row_counts["book_entries"] = int(
                connection.execute(
                    "SELECT COUNT(*) FROM entries "
                    "WHERE source='books' AND kind='book'"
                ).fetchone()[0]
            )
            row_counts["chapter_entries"] = int(
                connection.execute(
                    "SELECT COUNT(*) FROM entries "
                    "WHERE source='books' AND kind='chapter'"
                ).fetchone()[0]
            )
        if row_counts["books" if "books" in row_counts else "book_entries"] != len(
            expected_pdfs
        ):
            raise StageError(f"{label} builder output has an incomplete PDF set")
        if (
            "heading_fts" in row_counts
            and row_counts["heading_fts"] != row_counts["headings"]
        ) or (
            "entries_fts" in row_counts
            and row_counts["entries_fts"] != row_counts["entries"]
        ):
            raise StageError(f"{label} builder output has an incomplete FTS inventory")
        return {
            "size": path.stat().st_size,
            "sha256": _sha256_file(path),
            "quick_check": quick,
            "integrity_check": integrity,
            "tables": sorted(tables),
            "row_counts": row_counts,
            "checks": checks,
        }
    except sqlite3.Error as exc:
        raise StageError(f"{label} builder evidence failed") from exc
    finally:
        connection.close()


def _iter_regular_files(
    root: Path,
    label: str,
    *,
    exclude_root_thumbnail_cache: bool = False,
) -> tuple[tuple[Path, PurePosixPath, os.stat_result], ...]:
    rows: list[tuple[Path, PurePosixPath, os.stat_result]] = []

    def visit(directory: Path) -> None:
        try:
            entries = sorted(os.scandir(directory), key=lambda item: item.name)
        except OSError as exc:
            raise StageError(f"cannot enumerate {label}: {directory}") from exc
        for entry in entries:
            path = directory / entry.name
            try:
                # pathlib's full-path lstat preserves NTFS volume/file IDs;
                # DirEntry.stat() reports zero identities on this Python build.
                info = path.lstat()
            except OSError as exc:
                raise StageError(f"cannot inspect {label}: {path}") from exc
            reparse = _is_reparse_point(path, info)
            if (
                exclude_root_thumbnail_cache
                and directory == root
                and entry.name in _IGNORED_LIBRARY_CACHE_ROOTS
                and (reparse or stat.S_ISDIR(info.st_mode))
            ):
                continue
            if reparse:
                raise StageError(f"{label} contains a symlink or reparse point: {path}")
            if stat.S_ISDIR(info.st_mode):
                visit(path)
            elif stat.S_ISREG(info.st_mode):
                rows.append(
                    (path, PurePosixPath(*path.relative_to(root).parts), info)
                )
            else:
                raise StageError(f"{label} contains a non-regular entry: {path}")

    visit(root)
    return tuple(sorted(rows, key=lambda row: row[1].as_posix()))


def _source_record_dict(record: SourceFileRecord) -> dict:
    return {
        "canonical_path": record.canonical_path.as_posix(),
        "staged_path": record.staged_path.as_posix(),
        "size": record.size,
        "mtime_ns": record.mtime_ns,
        "device": record.device,
        "file_id": record.file_id,
    }


def _source_records_from_receipt(value: object) -> tuple[SourceFileRecord, ...]:
    if not isinstance(value, list):
        raise StageError("receipt source_files must be a list")
    records: list[SourceFileRecord] = []
    for row in value:
        if not isinstance(row, dict) or set(row) != {
            "canonical_path",
            "staged_path",
            "size",
            "mtime_ns",
            "device",
            "file_id",
        }:
            raise StageError("receipt source identity record is malformed")
        for field in ("canonical_path", "staged_path"):
            if type(row[field]) is not str:
                raise StageError(
                    f"receipt source identity {field} requires an exact JSON type"
                )
        integer_limits = {
            "size": (0, (1 << 63) - 1),
            "mtime_ns": (0, (1 << 63) - 1),
            "device": (0, (1 << 64) - 1),
            "file_id": (0, (1 << 64) - 1),
        }
        for field, (minimum, maximum) in integer_limits.items():
            item = row[field]
            if type(item) is not int:
                raise StageError(
                    f"receipt source identity {field} requires an exact JSON type"
                )
            if not minimum <= item <= maximum:
                raise StageError(
                    f"receipt source identity {field} exceeds the exact JSON integer range"
                )
        try:
            canonical = PurePosixPath(row["canonical_path"])
            staged = portable_relative_path(row["staged_path"], "staged book path")
            records.append(
                SourceFileRecord(
                    canonical_path=canonical,
                    staged_path=staged,
                    size=row["size"],
                    mtime_ns=row["mtime_ns"],
                    device=row["device"],
                    file_id=row["file_id"],
                )
            )
        except (TypeError, ValueError, PortablePathError) as exc:
            raise StageError("receipt source identity record is malformed") from exc
    canonical_paths = [record.canonical_path.as_posix() for record in records]
    staged_paths = [record.staged_path.as_posix() for record in records]
    if len(set(canonical_paths)) != len(records) or len(set(staged_paths)) != len(records):
        raise StageError("receipt source identity records contain duplicates")
    return tuple(records)


def _quarantine_records_from_receipt(value: object) -> tuple[QuarantinedPdfRecord, ...]:
    if type(value) is not list:
        raise StageError("release receipt quarantined PDF entries must be a list")
    records: list[QuarantinedPdfRecord] = []
    canonical_keys: set[str] = set()
    quarantine_keys: set[str] = set()
    for row in value:
        if type(row) is not dict or set(row) != {
            "relative_path",
            "quarantine_path",
            "size",
            "sha256",
            "reason",
            "probe_kind",
            "probe_timeout_seconds",
            "diagnostic",
            "mtime_ns",
            "device",
            "file_id",
        }:
            raise StageError("release receipt quarantined PDF record is malformed")
        try:
            relative = portable_relative_path(
                row["relative_path"],
                "release receipt quarantined source path",
            )
            quarantine_path = portable_relative_path(
                row["quarantine_path"],
                "release receipt quarantine path",
            )
        except (TypeError, PortablePathError) as exc:
            raise StageError("release receipt quarantined PDF path is unsafe") from exc
        if (
            relative.as_posix() != row["relative_path"]
            or relative.suffix.lower() != ".pdf"
            or quarantine_path != _quarantine_path(relative)
        ):
            raise StageError("release receipt quarantined PDF path mapping is incorrect")
        canonical_key = portable_path_key(relative)
        quarantine_key = portable_path_key(quarantine_path)
        if canonical_key in canonical_keys or quarantine_key in quarantine_keys:
            raise StageError("release receipt quarantined PDF entries collide")
        canonical_keys.add(canonical_key)
        quarantine_keys.add(quarantine_key)
        if type(row["size"]) is not int or not 0 <= row["size"] <= (1 << 63) - 1:
            raise StageError("release receipt quarantined PDF size is malformed")
        if type(row["sha256"]) is not str or _SHA256_RE.fullmatch(row["sha256"]) is None:
            raise StageError("release receipt quarantined PDF SHA-256 is malformed")
        if (
            type(row["reason"]) is not str
            or not row["reason"].strip()
            or row["reason"] != row["reason"].strip()
        ):
            raise StageError("release receipt quarantined PDF reason is malformed")
        if row["probe_kind"] not in {
            "structural_parse_failure",
            "readability_timeout",
        }:
            raise StageError("release receipt quarantined PDF probe kind is invalid")
        if (
            type(row["probe_timeout_seconds"]) is not int
            or row["probe_timeout_seconds"] != _PDF_READABILITY_TIMEOUT_SECONDS
            or type(row["diagnostic"]) is not str
            or not row["diagnostic"]
        ):
            raise StageError("release receipt quarantined PDF probe evidence is malformed")
        for field, maximum in (
            ("mtime_ns", (1 << 63) - 1),
            ("device", (1 << 64) - 1),
            ("file_id", (1 << 64) - 1),
        ):
            if type(row[field]) is not int or not 0 <= row[field] <= maximum:
                raise StageError("release receipt quarantined PDF identity is malformed")
        records.append(
            QuarantinedPdfRecord(
                relative,
                quarantine_path,
                row["size"],
                row["sha256"],
                row["reason"],
                row["probe_kind"],
                row["probe_timeout_seconds"],
                row["diagnostic"],
                row["mtime_ns"],
                row["device"],
                row["file_id"],
            )
        )
    if records != sorted(records, key=lambda item: item.relative_path.as_posix()):
        raise StageError("release receipt quarantined PDF entries are not ordered")
    if any(record.relative_path in LEGACY_BOOK_RENAMES for record in records):
        raise StageError("release receipt quarantines a mandatory legacy mapping PDF")
    return tuple(records)


def _validate_source_and_staged_inventory(
    library_root: Path,
    stage_root: Path,
    records: tuple[SourceFileRecord, ...],
    quarantined: tuple[QuarantinedPdfRecord, ...],
    *,
    reprobe_quarantine: bool = True,
    rehash_quarantine: bool = True,
) -> tuple[set[str], int, set[str], int]:
    source_rows = _iter_regular_files(
        library_root,
        "canonical library",
        exclude_root_thumbnail_cache=True,
    )
    source_by_path = {relative: (path, info) for path, relative, info in source_rows}
    expected_canonical = {
        *(record.canonical_path for record in records),
        *(record.relative_path for record in quarantined),
    }
    if set(source_by_path) != expected_canonical:
        raise StageError("canonical source inventory differs from the receipt")

    books_root = stage_root / "data" / "books"
    if not books_root.is_dir():
        raise StageError("staged books directory is missing")
    stage_rows = _iter_regular_files(books_root, "staged books")
    staged_by_path = {relative: (path, info) for path, relative, info in stage_rows}
    expected_staged = {
        *(record.staged_path for record in records),
        *(record.quarantine_path for record in quarantined),
    }
    if quarantined:
        expected_staged.add(_QUARANTINE_CATALOG)
    if set(staged_by_path) != expected_staged:
        raise StageError("staged book inventory differs from the receipt")

    for record in records:
        source_path, source_info = source_by_path[record.canonical_path]
        staged_path, staged_info = staged_by_path[record.staged_path]
        expected_identity = (
            record.size,
            record.mtime_ns,
            record.device,
            record.file_id,
        )
        current_source = (
            source_info.st_size,
            source_info.st_mtime_ns,
            source_info.st_dev,
            source_info.st_ino,
        )
        current_staged = (
            staged_info.st_size,
            staged_info.st_mtime_ns,
            staged_info.st_dev,
            staged_info.st_ino,
        )
        if current_source != expected_identity:
            raise StageError(
                "canonical source identity drift: "
                f"{record.canonical_path.as_posix()}; "
                f"expected={expected_identity!r}; current={current_source!r}"
            )
        if current_staged != expected_identity or not os.path.samefile(source_path, staged_path):
            raise StageError(
                f"staged book identity drift: {record.staged_path.as_posix()}"
            )
    sentinel: PdfReadabilityProbe | None = None
    if quarantined and reprobe_quarantine:
        sentinel = _probe_pdf_readability(None, _PDF_READABILITY_TIMEOUT_SECONDS)
        if sentinel.kind != "readable":
            raise StageError("PDF readability helper sentinel failed during verification")
    for record in quarantined:
        source_path, source_info = source_by_path[record.relative_path]
        staged_path, staged_info = staged_by_path[record.quarantine_path]
        expected_identity = (
            record.size,
            record.mtime_ns,
            record.device,
            record.file_id,
        )
        current_source = (
            source_info.st_size,
            source_info.st_mtime_ns,
            source_info.st_dev,
            source_info.st_ino,
        )
        current_staged = (
            staged_info.st_size,
            staged_info.st_mtime_ns,
            staged_info.st_dev,
            staged_info.st_ino,
        )
        if current_source != expected_identity:
            raise StageError(
                f"quarantined canonical source identity drift: {record.relative_path.as_posix()}"
            )
        if current_staged != expected_identity or not os.path.samefile(source_path, staged_path):
            raise StageError(
                f"quarantined staged identity drift: {record.quarantine_path.as_posix()}"
            )
        if rehash_quarantine and _sha256_file(source_path) != record.sha256:
            raise StageError("quarantined PDF bytes differ from the release receipt")
        if reprobe_quarantine:
            result = _probe_pdf_readability(source_path, _PDF_READABILITY_TIMEOUT_SECONDS)
            expected_probe = PdfReadabilityProbe(
                record.probe_kind,
                record.probe_timeout_seconds,
                record.diagnostic,
            )
            current_probe = PdfReadabilityProbe(
                result.kind,
                result.timeout_seconds,
                _sanitize_probe_diagnostic(result.diagnostic),
            )
            if current_probe != expected_probe:
                raise StageError("quarantined PDF readability evidence changed")
    if quarantined:
        catalog_path, catalog_info = staged_by_path[_QUARANTINE_CATALOG]
        catalog_payload = _canonical_json_bytes(
            {
                "schema_version": 1,
                "entries": [_catalog_entry(record) for record in quarantined],
            }
        )
        if catalog_info.st_size != len(catalog_payload) or catalog_path.read_bytes() != catalog_payload:
            raise StageError("quarantine catalog differs from the release receipt")
    valid_paths = {record.staged_path.as_posix() for record in records}
    valid_bytes = sum(record.size for record in records)
    retained_paths = {
        *valid_paths,
        *(record.quarantine_path.as_posix() for record in quarantined),
    }
    total_bytes = valid_bytes + sum(record.size for record in quarantined)
    return valid_paths, valid_bytes, retained_paths, total_bytes


def _build_library_database(books_root: Path, output: Path) -> dict:
    temporary = _temporary_sibling(output)
    build_library_index(books_root, temporary)
    # Task 2 intentionally remains unchanged. Normalize only the new staged
    # database so '&' and other query delimiters in portable book paths cannot
    # truncate shelf deep links.
    connection = sqlite3.connect(temporary)
    try:
        rows = connection.execute("SELECT id FROM books").fetchall()
        connection.executemany(
            "UPDATE books SET href=? WHERE id=?",
            [(f"/library?path={quote(str(row[0]))}", str(row[0])) for row in rows],
        )
        connection.commit()
    finally:
        connection.close()
    expected = {
        relative.as_posix()
        for _path, relative, _info in _iter_regular_files(books_root, "staged books")
        if relative.suffix.lower() == ".pdf"
    }
    _fsync_file(temporary)
    evidence = _builder_database_evidence(
        temporary,
        "app/backend/library_index.sqlite3",
        expected,
    )
    _rename_no_clobber(temporary, output, "library index")
    return evidence


def _build_chapter_database(
    books_root: Path,
    output: Path,
    progress: Callable[[chapter_builder.ChapterBuildProgress], None] | None,
) -> dict:
    temporary = _temporary_sibling(output)
    report = chapter_builder.sync_library(
        library=books_root,
        output=temporary,
        rebuild=True,
        progress=progress,
        portable_paths=True,
    )
    if report.get("status") != "ok" or int(report.get("failed", 0)):
        raise StageError(f"chapter index build failed: {report!r}")
    # The production chapter builder uses WAL for live incremental updates.
    # A release database must be a single self-contained file before its
    # no-clobber rename, so checkpoint all committed pages and persist DELETE
    # journal mode while the temporary sibling is still private.
    connection = sqlite3.connect(temporary)
    try:
        checkpoint = connection.execute("PRAGMA wal_checkpoint(TRUNCATE)").fetchone()
        if checkpoint is None or int(checkpoint[0]) != 0:
            raise StageError(f"chapter index WAL checkpoint failed: {checkpoint!r}")
        mode = str(connection.execute("PRAGMA journal_mode=DELETE").fetchone()[0])
        if mode.lower() != "delete":
            raise StageError(f"chapter index journal finalization failed: {mode}")
        connection.commit()
    finally:
        connection.close()
    expected = {
        relative.as_posix()
        for _path, relative, _info in _iter_regular_files(books_root, "staged books")
        if relative.suffix.lower() == ".pdf"
    }
    if int(report.get("targets", -1)) != len(expected):
        raise StageError("chapter index did not process the complete staged PDF set")
    _fsync_file(temporary)
    evidence = _builder_database_evidence(
        temporary,
        "data/book_chapter_index.sqlite",
        expected,
    )
    _rename_no_clobber(temporary, output, "chapter index")
    return evidence


def _build_global_database(
    output: Path,
    library_index: Path,
    chapter_index: Path,
    books_root: Path,
) -> dict:
    temporary = _temporary_sibling(output)
    inputs = global_search_builder.GlobalSearchBuildInputs(
        output=temporary,
        library_index=library_index,
        book_chapter_index=chapter_index,
    )
    with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
        global_search_builder.rebuild(inputs)
    expected = {
        relative.as_posix()
        for _path, relative, _info in _iter_regular_files(books_root, "staged books")
        if relative.suffix.lower() == ".pdf"
    }
    _fsync_file(temporary)
    evidence = _builder_database_evidence(
        temporary,
        "data/global_search.sqlite",
        expected,
    )
    _rename_no_clobber(temporary, output, "global search index")
    return evidence


def _git_commit() -> str:
    repository = Path(__file__).resolve().parents[2]
    try:
        result = subprocess.run(
            ["git", "rev-parse", "HEAD"],
            cwd=repository,
            check=False,
            capture_output=True,
            text=True,
            encoding="ascii",
            errors="replace",
            timeout=10,
        )
    except (OSError, subprocess.SubprocessError):
        return "unknown"
    commit = result.stdout.strip().lower()
    return commit if re.fullmatch(r"[0-9a-f]{40}", commit) else "unknown"


def _volume_receipt(path: Path) -> dict:
    volume = _stat_volume_identity(path)
    return {
        "identity": str(volume.identity),
        "filesystem": volume.filesystem,
        "mount": volume.mount,
    }


def _legacy_digest_rows(stage_root: Path) -> list[dict]:
    books_root = stage_root / "data" / "books"
    rows: list[dict] = []
    for source, target in LEGACY_BOOK_RENAMES.items():
        target_path = books_root / Path(*target.parts)
        if not target_path.is_file():
            raise StageError(f"renamed staged PDF is missing: {target.as_posix()}")
        rows.append(
            {
                "source": source.as_posix(),
                "target": target.as_posix(),
                "sha256": _sha256_file(target_path),
            }
        )
    return rows


def _receipt_value(
    lease: HardlinkMirrorLease,
    source_root: Path,
    library_root: Path,
    final_stage_root: Path,
    database_summaries: dict[str, dict],
) -> dict:
    valid_staged_paths = {record.staged_path.as_posix() for record in lease.source_files}
    retained_staged_paths = {
        *valid_staged_paths,
        *(record.quarantine_path.as_posix() for record in lease._quarantined_pdfs),
    }
    valid_bytes = sum(record.size for record in lease.source_files)
    valid_pdf_count = sum(
        record.staged_path.suffix.lower() == ".pdf" for record in lease.source_files
    )
    quarantine_entries = [
        {
            **_catalog_entry(record),
            "mtime_ns": record.mtime_ns,
            "device": record.device,
            "file_id": record.file_id,
        }
        for record in lease._quarantined_pdfs
    ]
    return {
        "schema_version": _RECEIPT_SCHEMA_VERSION,
        "release_id": lease.release_id,
        "created_at": datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace(
            "+00:00", "Z"
        ),
        "builder": {
            "version": 2,
            "commit": _git_commit(),
        },
        "roots": {
            "source_root": str(source_root),
            "library_root": str(library_root),
            "stage_root": str(final_stage_root),
            "volume": _volume_receipt(library_root),
        },
        "book_inventory": {
            "file_count": lease.book_file_count,
            "logical_bytes": lease.book_bytes,
            "path_set_sha256": _path_set_digest(retained_staged_paths),
            "valid_file_count": len(lease.source_files),
            "valid_logical_bytes": valid_bytes,
            "valid_pdf_count": valid_pdf_count,
        },
        "ignored_thumbnail_cache": {
            "file_count": lease.ignored_thumbnail_cache_file_count,
            "logical_bytes": lease.ignored_thumbnail_cache_bytes,
        },
        "source_files": [_source_record_dict(record) for record in lease.source_files],
        "invalid_pdf_quarantine": {
            "schema_version": _INVALID_PDF_MANIFEST_SCHEMA_VERSION,
            "manifest_sha256": lease._invalid_pdf_manifest_sha256,
            "catalog_path": (
                _QUARANTINE_CATALOG.as_posix() if quarantine_entries else None
            ),
            "catalog_size": lease._quarantine_catalog_size,
            "catalog_sha256": lease._quarantine_catalog_sha256,
            "file_count": len(quarantine_entries),
            "logical_bytes": sum(record.size for record in lease._quarantined_pdfs),
            "entries": quarantine_entries,
        },
        "legacy_renames": _legacy_digest_rows(lease.build_root),
        "generated_databases": database_summaries,
        "overrides": dict(_OVERRIDE_MAP),
        "macro_phases": list(_MACRO_PHASES),
    }


def _write_receipt(stage_root: Path, value: dict) -> tuple[Path, Path]:
    manifest = stage_root / _RECEIPT_NAME
    sidecar = stage_root / _RECEIPT_SIDECAR_NAME
    if _path_lexists(manifest) or _path_lexists(sidecar):
        raise StageError("release receipt destination already exists")
    payload = _canonical_json_bytes(value)
    with manifest.open("xb") as handle:
        handle.write(payload)
        handle.flush()
        os.fsync(handle.fileno())
    digest = hashlib.sha256(payload).hexdigest()
    with sidecar.open("x", encoding="ascii", newline="\n") as handle:
        handle.write(digest + "\n")
        handle.flush()
        os.fsync(handle.fileno())
    _fsync_directory(stage_root)
    return manifest, sidecar


def _read_receipt(stage_root: Path) -> dict:
    manifest = stage_root / _RECEIPT_NAME
    sidecar = stage_root / _RECEIPT_SIDECAR_NAME
    try:
        payload = manifest.read_bytes()
        sidecar_text = sidecar.read_text(encoding="ascii")
    except (OSError, UnicodeError) as exc:
        raise StageError("release receipt or SHA-256 sidecar is unreadable") from exc
    if not _SHA256_RE.fullmatch(sidecar_text.removesuffix("\n")) or not sidecar_text.endswith(
        "\n"
    ):
        raise StageError("release receipt SHA-256 sidecar is malformed")
    if hashlib.sha256(payload).hexdigest() + "\n" != sidecar_text:
        raise StageError("release receipt SHA-256 mismatch")
    try:
        value = json.loads(payload.decode("utf-8"))
    except (UnicodeError, json.JSONDecodeError) as exc:
        raise StageError("release receipt is not valid UTF-8 JSON") from exc
    if not isinstance(value, dict) or _canonical_json_bytes(value) != payload:
        raise StageError("release receipt is not canonical JSON")
    return value


def _expected_stage_files(
    records: tuple[SourceFileRecord, ...],
    quarantined: tuple[QuarantinedPdfRecord, ...] = (),
) -> set[str]:
    expected = {
        *(f"data/books/{record.staged_path.as_posix()}" for record in records),
        *(
            f"data/books/{record.quarantine_path.as_posix()}"
            for record in quarantined
        ),
        *_DATABASE_PATHS,
        _RECEIPT_NAME,
        _RECEIPT_SIDECAR_NAME,
    }
    if quarantined:
        expected.add(f"data/books/{_QUARANTINE_CATALOG.as_posix()}")
    return expected


def _assert_json_shape(value: object, schema: object, label: str) -> None:
    if isinstance(schema, type):
        if type(value) is not schema:
            raise StageError(f"{label} has a noncanonical exact JSON type")
        return
    if (
        isinstance(schema, tuple)
        and schema
        and all(isinstance(item, type) for item in schema)
    ):
        if type(value) not in schema:
            raise StageError(f"{label} has a noncanonical exact JSON type")
        return
    if isinstance(schema, dict):
        if type(value) is not dict or set(value) != set(schema):
            raise StageError(f"{label} has a noncanonical exact JSON object shape")
        for key, child_schema in schema.items():
            _assert_json_shape(value[key], child_schema, f"{label}.{key}")
        return
    if isinstance(schema, list) and len(schema) == 1:
        if type(value) is not list:
            raise StageError(f"{label} has a noncanonical exact JSON array type")
        for index, item in enumerate(value):
            _assert_json_shape(item, schema[0], f"{label}[{index}]")
        return
    raise RuntimeError(f"unsupported internal JSON schema at {label}")


def _assert_json_integer_ranges(value: object, label: str) -> None:
    if type(value) is int and not 0 <= value <= (1 << 64) - 1:
        raise StageError(f"{label} exceeds the exact JSON integer range")
    if type(value) is dict:
        for key, item in value.items():
            _assert_json_integer_ranges(item, f"{label}.{key}")
    elif type(value) is list:
        for index, item in enumerate(value):
            _assert_json_integer_ranges(item, f"{label}[{index}]")


def _assert_json_exact(value: object, expected: object, label: str) -> None:
    if type(value) is not type(expected):
        raise StageError(f"{label} differs in exact JSON type")
    if type(expected) is dict:
        if set(value) != set(expected):
            raise StageError(f"{label} differs in exact JSON keys")
        for key, expected_item in expected.items():
            _assert_json_exact(value[key], expected_item, f"{label}.{key}")
        return
    if type(expected) is list:
        if len(value) != len(expected):
            raise StageError(f"{label} differs in exact JSON array length")
        for index, expected_item in enumerate(expected):
            _assert_json_exact(value[index], expected_item, f"{label}[{index}]")
        return
    if value != expected:
        raise StageError(f"{label} differs from the exact JSON value")


def _validate_receipt_json_types(value: dict) -> None:
    source_schema = {
        "canonical_path": str,
        "staged_path": str,
        "size": int,
        "mtime_ns": int,
        "device": int,
        "file_id": int,
    }
    quarantine_entry_schema = {
        "relative_path": str,
        "quarantine_path": str,
        "size": int,
        "sha256": str,
        "reason": str,
        "probe_kind": str,
        "probe_timeout_seconds": int,
        "diagnostic": str,
        "mtime_ns": int,
        "device": int,
        "file_id": int,
    }
    database_shapes = {
        "app/backend/library_index.sqlite3": (
            {"books", "chapters", "meta"},
            {"book_paths_exact", "deep_links_exact"},
        ),
        "data/book_chapter_index.sqlite": (
            {"books", "headings", "heading_fts", "meta"},
            {
                "book_paths_exact",
                "deep_links_exact",
                "library_root_portable",
                "fts_content_exact",
                "representative_fts",
            },
        ),
        "data/global_search.sqlite": (
            {
                "entries",
                "entries_fts",
                "suggestions",
                "abbr_suggestions",
                "book_entries",
                "chapter_entries",
                "meta",
            },
            {
                "book_paths_exact",
                "deep_links_portable",
                "fts_content_exact",
                "suggestions_complete",
                "abbreviations_present",
                "legacy_terms_absent",
                "representative_fts",
            },
        ),
    }
    generated_schema = {}
    for relative, (row_count_keys, check_keys) in database_shapes.items():
        generated_schema[relative] = {
            "size": int,
            "sha256": str,
            "quick_check": str,
            "integrity_check": str,
            "tables": [str],
            "row_counts": {key: int for key in row_count_keys},
            "checks": {key: bool for key in check_keys},
        }
    schema = {
        "schema_version": int,
        "release_id": str,
        "created_at": str,
        "builder": {"version": int, "commit": str},
        "roots": {
            "source_root": str,
            "library_root": str,
            "stage_root": str,
            "volume": {
                "identity": str,
                "filesystem": (str, type(None)),
                "mount": (str, type(None)),
            },
        },
        "book_inventory": {
            "file_count": int,
            "logical_bytes": int,
            "path_set_sha256": str,
            "valid_file_count": int,
            "valid_logical_bytes": int,
            "valid_pdf_count": int,
        },
        "ignored_thumbnail_cache": {
            "file_count": int,
            "logical_bytes": int,
        },
        "source_files": [source_schema],
        "invalid_pdf_quarantine": {
            "schema_version": int,
            "manifest_sha256": (str, type(None)),
            "catalog_path": (str, type(None)),
            "catalog_size": int,
            "catalog_sha256": (str, type(None)),
            "file_count": int,
            "logical_bytes": int,
            "entries": [quarantine_entry_schema],
        },
        "legacy_renames": [
            {"source": str, "target": str, "sha256": str}
        ],
        "generated_databases": generated_schema,
        "overrides": {key: str for key in _OVERRIDE_MAP},
        "macro_phases": [str],
    }
    _assert_json_shape(value, schema, "release receipt")
    if len(value["legacy_renames"]) != _EXPECTED_LEGACY_RENAME_COUNT:
        raise StageError("release receipt legacy evidence has an exact JSON length mismatch")
    if len(value["macro_phases"]) != len(_MACRO_PHASES):
        raise StageError("release receipt macro phases have an exact JSON length mismatch")
    _assert_json_integer_ranges(value, "release receipt")


def _validate_receipt_shape(
    value: dict,
    source_root: Path,
    library_root: Path,
    declared_stage_root: Path,
    release_id: str,
) -> tuple[tuple[SourceFileRecord, ...], tuple[QuarantinedPdfRecord, ...]]:
    expected_keys = {
        "schema_version",
        "release_id",
        "created_at",
        "builder",
        "roots",
        "book_inventory",
        "ignored_thumbnail_cache",
        "source_files",
        "invalid_pdf_quarantine",
        "legacy_renames",
        "generated_databases",
        "overrides",
        "macro_phases",
    }
    if set(value) != expected_keys:
        raise StageError("release receipt fields are not the fixed schema")
    _validate_receipt_json_types(value)
    if (
        type(value["schema_version"]) is not int
        or value["schema_version"] != _RECEIPT_SCHEMA_VERSION
    ):
        raise StageError("unsupported release receipt schema version")
    if value["release_id"] != release_id:
        raise StageError("release receipt ID mismatch")
    if not isinstance(value["created_at"], str) or not re.fullmatch(
        r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z", value["created_at"]
    ):
        raise StageError("release receipt creation time is malformed")
    builder = value["builder"]
    if not isinstance(builder, dict) or set(builder) != {"version", "commit"}:
        raise StageError("release receipt builder identity is malformed")
    if type(builder["version"]) is not int or builder["version"] != 2:
        raise StageError("unsupported release stage builder version")
    if not isinstance(builder["commit"], str) or not (
        builder["commit"] == "unknown"
        or re.fullmatch(r"[0-9a-f]{40}", builder["commit"])
    ):
        raise StageError("release receipt builder commit is malformed")

    roots = value["roots"]
    if not isinstance(roots, dict) or set(roots) != {
        "source_root",
        "library_root",
        "stage_root",
        "volume",
    }:
        raise StageError("release receipt roots are malformed")
    if roots["source_root"] != str(source_root):
        raise StageError("release receipt source root mismatch")
    if roots["library_root"] != str(library_root):
        raise StageError("release receipt library root mismatch")
    if roots["stage_root"] != str(declared_stage_root):
        raise StageError("release receipt stage root mismatch")
    _assert_json_exact(
        roots["volume"],
        _volume_receipt(library_root),
        "release receipt volume identity",
    )
    _assert_json_exact(
        value["overrides"],
        _OVERRIDE_MAP,
        "release receipt override map",
    )
    _assert_json_exact(
        value["macro_phases"],
        list(_MACRO_PHASES),
        "release receipt macro phase record",
    )

    records = _source_records_from_receipt(value["source_files"])
    quarantine = value["invalid_pdf_quarantine"]
    if quarantine["schema_version"] != 1:
        raise StageError("unsupported release receipt quarantine schema version")
    quarantined = _quarantine_records_from_receipt(quarantine["entries"])
    if {record.canonical_path for record in records} & {
        record.relative_path for record in quarantined
    }:
        raise StageError("valid and quarantined source inventories overlap")
    expected_manifest_payload = _canonical_json_bytes(
        {
            "schema_version": 1,
            "entries": [
                {
                    "relative_path": record.relative_path.as_posix(),
                    "size": record.size,
                    "sha256": record.sha256,
                    "reason": record.reason,
                }
                for record in quarantined
            ],
        }
    )
    if quarantined:
        expected_quarantine_summary = {
            "schema_version": 1,
            "manifest_sha256": hashlib.sha256(expected_manifest_payload).hexdigest(),
            "catalog_path": _QUARANTINE_CATALOG.as_posix(),
            "catalog_size": quarantine["catalog_size"],
            "catalog_sha256": quarantine["catalog_sha256"],
            "file_count": len(quarantined),
            "logical_bytes": sum(record.size for record in quarantined),
            "entries": quarantine["entries"],
        }
        if (
            type(quarantine["catalog_size"]) is not int
            or quarantine["catalog_size"] <= 0
            or type(quarantine["catalog_sha256"]) is not str
            or _SHA256_RE.fullmatch(quarantine["catalog_sha256"]) is None
        ):
            raise StageError("release receipt quarantine catalog evidence is malformed")
    else:
        expected_quarantine_summary = {
            "schema_version": 1,
            "manifest_sha256": None,
            "catalog_path": None,
            "catalog_size": 0,
            "catalog_sha256": None,
            "file_count": 0,
            "logical_bytes": 0,
            "entries": [],
        }
    _assert_json_exact(
        quarantine,
        expected_quarantine_summary,
        "release receipt invalid-PDF quarantine summary",
    )
    if list(value["source_files"]) != sorted(
        value["source_files"], key=lambda row: str(row["canonical_path"])
    ):
        raise StageError("release receipt source identities are not ordered")
    expected_legacy_sources = set(LEGACY_BOOK_RENAMES)
    observed_legacy_sources: set[PurePosixPath] = set()
    for record in records:
        canonical = record.canonical_path
        if canonical.is_absolute() or any(part in {"", ".", ".."} for part in canonical.parts):
            raise StageError("release receipt canonical source path is unsafe")
        target = LEGACY_BOOK_RENAMES.get(canonical)
        if target is not None:
            observed_legacy_sources.add(canonical)
        else:
            try:
                target = portable_relative_path(canonical, "canonical book path")
            except PortablePathError as exc:
                raise StageError("receipt contains an unapproved nonportable source path") from exc
        if record.staged_path != target:
            raise StageError("receipt source-to-stage path mapping is incorrect")
    if observed_legacy_sources != expected_legacy_sources:
        raise StageError("receipt does not contain all seven legacy mappings")
    return records, quarantined


def _validate_release_contents(
    actual_stage_root: Path,
    declared_stage_root: Path,
    source_root: Path,
    library_root: Path,
    release_id: str,
    value: dict,
    *,
    database_summaries: dict[str, dict] | None = None,
    reprobe_quarantine: bool = True,
    rehash_quarantine: bool = True,
) -> ReleaseStageReport:
    _validate_canonical_library_binding(source_root, library_root)
    records, quarantined = _validate_receipt_shape(
        value,
        source_root,
        library_root,
        declared_stage_root,
        release_id,
    )
    staged_paths, logical_bytes, retained_paths, total_bytes = (
        _validate_source_and_staged_inventory(
        library_root,
        actual_stage_root,
        records,
        quarantined,
        reprobe_quarantine=reprobe_quarantine,
        rehash_quarantine=rehash_quarantine,
        )
    )
    inventory = value["book_inventory"]
    expected_inventory = {
        "file_count": len(records) + len(quarantined),
        "logical_bytes": total_bytes,
        "path_set_sha256": _path_set_digest(retained_paths),
        "valid_file_count": len(records),
        "valid_logical_bytes": logical_bytes,
        "valid_pdf_count": sum(
            record.staged_path.suffix.lower() == ".pdf" for record in records
        ),
    }
    _assert_json_exact(
        inventory,
        expected_inventory,
        "release receipt book inventory summary",
    )

    expected_pdfs = {path for path in staged_paths if PurePosixPath(path).suffix.lower() == ".pdf"}
    if database_summaries is None:
        database_summaries = _database_semantics(
            actual_stage_root,
            expected_pdfs,
            forbidden_temp_roots=_fts_forbidden_roots(
                actual_stage_root,
                declared_stage_root,
                source_root,
                library_root,
            ),
        )
    else:
        for relative, evidence in database_summaries.items():
            database_path = actual_stage_root / Path(*PurePosixPath(relative).parts)
            current_file_evidence = {
                "size": database_path.stat().st_size,
                "sha256": _sha256_file(database_path),
            }
            _assert_json_exact(
                {
                    "size": evidence["size"],
                    "sha256": evidence["sha256"],
                },
                current_file_evidence,
                f"generated database current file evidence for {relative}",
            )
    _assert_json_exact(
        value["generated_databases"],
        database_summaries,
        "release receipt generated database evidence",
    )
    legacy_rows = _legacy_digest_rows(actual_stage_root)
    _assert_json_exact(
        value["legacy_renames"],
        legacy_rows,
        "release receipt renamed-PDF evidence",
    )
    quarantine = value["invalid_pdf_quarantine"]
    if quarantined:
        catalog = actual_stage_root / "data" / "books" / Path(*_QUARANTINE_CATALOG.parts)
        _assert_json_exact(
            {
                "size": quarantine["catalog_size"],
                "sha256": quarantine["catalog_sha256"],
            },
            {
                "size": catalog.stat().st_size,
                "sha256": _sha256_file(catalog),
            },
            "release receipt quarantine catalog evidence",
        )

    actual_files = {
        relative.as_posix()
        for _path, relative, _info in _iter_regular_files(
            actual_stage_root,
            "release stage",
        )
    }
    expected_files = _expected_stage_files(records, quarantined)
    if actual_files != expected_files:
        raise StageError(
            "release stage complete file inventory mismatch; "
            f"missing={sorted(expected_files - actual_files)!r}; "
            f"extra={sorted(actual_files - expected_files)!r}"
        )

    generated_bytes = sum(
        int(database_summaries[relative]["size"]) for relative in _DATABASE_PATHS
    )
    return ReleaseStageReport(
        manifest_path=declared_stage_root / _RECEIPT_NAME,
        stage_root=declared_stage_root,
        release_id=release_id,
        book_file_count=len(records) + len(quarantined),
        book_bytes=total_bytes,
        ignored_thumbnail_cache_file_count=value["ignored_thumbnail_cache"][
            "file_count"
        ],
        ignored_thumbnail_cache_bytes=value["ignored_thumbnail_cache"][
            "logical_bytes"
        ],
        generated_database_bytes=generated_bytes,
        renamed_paths=tuple(LEGACY_BOOK_RENAMES.items()),
        valid_pdf_count=expected_inventory["valid_pdf_count"],
        quarantined_pdf_count=len(quarantined),
        quarantined_pdf_bytes=sum(record.size for record in quarantined),
        quarantined_pdfs=quarantined,
    )


def verify_release_stage(
    source_root: Path,
    library_root: Path,
    stage_root: Path,
    *,
    release_id: str,
) -> ReleaseStageReport:
    """Reverify a finalized fixed-layout release stage before every use."""

    if not isinstance(release_id, str) or _RELEASE_ID_RE.fullmatch(release_id) is None:
        raise StageError("release ID must be a safe lowercase identifier")
    resolved_source = _resolved_directory(source_root, "source root")
    resolved_library = _resolved_directory(library_root, "canonical library")
    _validate_canonical_library_binding(resolved_source, resolved_library)
    resolved_stage = _resolved_directory(stage_root, "release stage")
    if resolved_stage.name != release_id:
        raise StageError("final stage directory name must match the release ID")
    _validate_stage_location(
        resolved_stage,
        resolved_source,
        resolved_library,
        _default_home_roots(),
    )
    library_volume = _stat_volume_identity(resolved_library)
    stage_volume = _stat_volume_identity(resolved_stage)
    for label, volume in (
        ("canonical library", library_volume),
        ("release stage", stage_volume),
    ):
        if volume.filesystem is not None and volume.filesystem.upper() != "NTFS":
            raise StageError(f"{label} must use NTFS, not {volume.filesystem}")
    if library_volume.identity != stage_volume.identity:
        raise StageError("canonical library and release stage must be on the same volume")
    value = _read_receipt(resolved_stage)
    return _validate_release_contents(
        resolved_stage,
        resolved_stage,
        resolved_source,
        resolved_library,
        release_id,
        value,
    )


def _emit_progress(
    callback: Callable[[StageProgress], None] | None,
    phase: str,
    overall_percent: float,
    started_at: float,
    *,
    completed: int = 0,
    total: int = 0,
    rate: float | None = None,
    eta_seconds: float | None = None,
) -> None:
    if callback is None:
        return
    callback(
        StageProgress(
            phase=phase,
            overall_percent=overall_percent,
            completed=completed,
            total=total,
            elapsed_seconds=max(0.0, time.monotonic() - started_at),
            rate=rate,
            eta_seconds=eta_seconds,
        )
    )


def build_release_stage(
    source_root: Path,
    library_root: Path,
    stage_root: Path,
    *,
    release_id: str,
    on_progress: Callable[[StageProgress], None] | None = None,
    invalid_pdf_manifest: Path | None = None,
    _volume_identity: Callable[[Path], object] | None = None,
    _token_factory: Callable[[], object] | None = None,
    _home_roots: tuple[Path, ...] | None = None,
    _before_finalize: Callable[[HardlinkMirrorLease], None] | None = None,
    _after_publish: Callable[[Path], None] | None = None,
    _pdf_readability_probe: Callable[[Path | None, int], PdfReadabilityProbe] | None = None,
) -> ReleaseStageReport:
    """Build, publish, and post-verify the fixed portable release-stage layout."""

    started_at = time.monotonic()
    _emit_progress(on_progress, _MACRO_PHASES[0], 0.0, started_at)
    if not isinstance(release_id, str) or _RELEASE_ID_RE.fullmatch(release_id) is None:
        raise StageError("release ID must be a safe lowercase identifier")
    resolved_source = _resolved_directory(source_root, "source root")
    resolved_library = _resolved_directory(library_root, "canonical library")
    _validate_canonical_library_binding(resolved_source, resolved_library)
    resolved_stage, _resolved_stage_parent = _resolved_stage_root(stage_root)
    if resolved_stage.name != release_id:
        raise StageError("final stage directory name must match the release ID")
    home_roots = _default_home_roots() if _home_roots is None else tuple(
        Path(home).expanduser().resolve(strict=False) for home in _home_roots
    )
    _validate_stage_location(
        resolved_stage,
        resolved_source,
        resolved_library,
        home_roots,
    )

    if _path_lexists(resolved_stage):
        report = verify_release_stage(
            resolved_source,
            resolved_library,
            resolved_stage,
            release_id=release_id,
        )
        if invalid_pdf_manifest is not None:
            with contextlib.ExitStack() as manifest_resources:
                _declarations, manifest_sha256, manifest_file = _load_invalid_pdf_manifest(
                    invalid_pdf_manifest,
                    source_root=resolved_source,
                    library_root=resolved_library,
                    stage_root=resolved_stage,
                    resources=manifest_resources,
                )
                _assert_locked_file_path_binding(manifest_file, "invalid-PDF manifest")
            receipt = _read_receipt(resolved_stage)
            if (
                receipt["invalid_pdf_quarantine"]["manifest_sha256"]
                != manifest_sha256
            ):
                raise StageError("supplied invalid-PDF manifest differs from the finalized stage")
        return report

    _emit_progress(on_progress, _MACRO_PHASES[1], 5.0, started_at)
    lease: HardlinkMirrorLease | None = None
    try:
        lease = build_hardlink_mirror(
            resolved_source,
            resolved_library,
            resolved_stage,
            release_id=release_id,
            _volume_identity=_volume_identity,
            _token_factory=_token_factory,
            _home_roots=home_roots,
            invalid_pdf_manifest=invalid_pdf_manifest,
            _pdf_readability_probe=_pdf_readability_probe,
        )
        _emit_progress(
            on_progress,
            _MACRO_PHASES[1],
            20.0,
            started_at,
            completed=lease.book_file_count,
            total=lease.book_file_count,
            eta_seconds=0.0,
        )
        build_root = lease._output_path("build")
        books_root = lease._output_path("books")
        backend_root = lease._output_path("backend")
        data_root = lease._output_path("data")
        library_index = backend_root / "library_index.sqlite3"
        chapter_index = data_root / "book_chapter_index.sqlite"
        global_index = data_root / "global_search.sqlite"
        database_summaries: dict[str, dict] = {}
        pdf_total = sum(
            record.staged_path.suffix.lower() == ".pdf"
            for record in lease.source_files
        )

        _emit_progress(on_progress, _MACRO_PHASES[2], 25.0, started_at)
        lease._assert_output_topology()
        database_summaries["app/backend/library_index.sqlite3"] = (
            _build_library_database(books_root, library_index)
        )
        lease._assert_output_topology()

        _emit_progress(
            on_progress,
            _MACRO_PHASES[3],
            40.0,
            started_at,
            total=pdf_total,
        )

        last_chapter_completed = 0
        last_chapter_percent = 40.0
        last_chapter_rate: float | None = None
        last_chapter_eta: float | None = None

        def chapter_progress(update: chapter_builder.ChapterBuildProgress) -> None:
            nonlocal last_chapter_completed, last_chapter_eta
            nonlocal last_chapter_percent, last_chapter_rate
            total = pdf_total
            completed = min(total, max(last_chapter_completed, int(update.processed)))
            percent = 40.0 + (25.0 * completed / total if total else 25.0)
            percent = max(last_chapter_percent, percent)
            candidate_rate = update.rate
            if candidate_rate is not None:
                candidate_rate = max(0.0, float(candidate_rate))
                if last_chapter_rate is not None:
                    candidate_rate = max(last_chapter_rate, candidate_rate)
            candidate_eta = update.eta_seconds
            if candidate_eta is not None:
                candidate_eta = max(0.0, float(candidate_eta))
                if last_chapter_eta is not None:
                    candidate_eta = min(last_chapter_eta, candidate_eta)
            _emit_progress(
                on_progress,
                _MACRO_PHASES[3],
                percent,
                started_at,
                completed=completed,
                total=total,
                rate=candidate_rate,
                eta_seconds=candidate_eta,
            )
            last_chapter_completed = completed
            last_chapter_percent = percent
            if candidate_rate is not None:
                last_chapter_rate = candidate_rate
            if candidate_eta is not None:
                last_chapter_eta = candidate_eta

        lease._assert_output_topology()
        database_summaries["data/book_chapter_index.sqlite"] = (
            _build_chapter_database(books_root, chapter_index, chapter_progress)
        )
        lease._assert_output_topology()

        _emit_progress(on_progress, _MACRO_PHASES[4], 70.0, started_at)
        lease._assert_output_topology()
        database_summaries["data/global_search.sqlite"] = _build_global_database(
            global_index,
            library_index,
            chapter_index,
            books_root,
        )
        lease._assert_output_topology()

        _emit_progress(on_progress, _MACRO_PHASES[5], 90.0, started_at)
        expected_pdfs = {
            record.staged_path.as_posix()
            for record in lease.source_files
            if record.staged_path.suffix.lower() == ".pdf"
        }
        lease._assert_output_topology()
        receipt = _receipt_value(
            lease,
            resolved_source,
            resolved_library,
            resolved_stage,
            database_summaries,
        )
        _write_receipt(build_root, receipt)
        lease._assert_output_topology()

        # First validate the complete receipt, path set, source identities and
        # generated semantics while Task 4's caller-owned lease still holds
        # every source/staged guard.
        stored_receipt = _read_receipt(build_root)
        _validate_release_contents(
            build_root,
            resolved_stage,
            resolved_source,
            resolved_library,
            release_id,
            stored_receipt,
            database_summaries=database_summaries,
            reprobe_quarantine=False,
            rehash_quarantine=False,
        )
        lease._assert_output_topology()
        if _before_finalize is not None:
            _before_finalize(lease)
        # This is intentionally the last UUID-stage check before the explicit
        # close/publish transition. It detects deterministic test races and any
        # controlled-writer drift introduced after the first verification.
        authoritative_summaries = _database_semantics(
            build_root,
            expected_pdfs,
            forbidden_temp_roots=_fts_forbidden_roots(
                build_root,
                resolved_stage,
                resolved_source,
                resolved_library,
            ),
        )
        stored_receipt = _read_receipt(build_root)
        _validate_release_contents(
            build_root,
            resolved_stage,
            resolved_source,
            resolved_library,
            release_id,
            stored_receipt,
            database_summaries=authoritative_summaries,
            reprobe_quarantine=False,
            rehash_quarantine=False,
        )
        lease._assert_output_topology()

        _emit_progress(
            on_progress,
            _MACRO_PHASES[6],
            100.0,
            started_at,
            completed=lease.book_file_count,
            total=lease.book_file_count,
            eta_seconds=0.0,
        )
        lease.close()
        _rename_no_clobber(build_root, resolved_stage, "final stage")
        if _after_publish is not None:
            _after_publish(resolved_stage)
        # Never return on the strength of the prepublication check. Reopen the
        # finalized receipt and reverify every file, digest, path and semantic.
        return verify_release_stage(
            resolved_source,
            resolved_library,
            resolved_stage,
            release_id=release_id,
        )
    except BaseException as exc:
        if lease is not None and not lease.closed:
            try:
                lease.close()
            except BaseException as cleanup:
                _add_cleanup_note(exc, cleanup)
        raise


def parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Build or verify the fixed MedOS portable release stage."
    )
    parser.add_argument("mode", choices=("build", "verify"))
    parser.add_argument("--source-root", required=True, type=Path)
    parser.add_argument("--library-root", required=True, type=Path)
    parser.add_argument("--stage-root", required=True, type=Path)
    parser.add_argument("--release-id", required=True)
    parser.add_argument("--invalid-pdf-manifest", type=Path)
    parser.add_argument("--json", action="store_true")
    arguments = parser.parse_args(argv)
    if arguments.mode != "build" and arguments.invalid_pdf_manifest is not None:
        parser.error("--invalid-pdf-manifest is valid only in build mode")
    return arguments


def _report_json(report: ReleaseStageReport) -> dict:
    return {
        "manifest_path": str(report.manifest_path),
        "stage_root": str(report.stage_root),
        "release_id": report.release_id,
        "book_file_count": report.book_file_count,
        "book_bytes": report.book_bytes,
        "ignored_thumbnail_cache_file_count": report.ignored_thumbnail_cache_file_count,
        "ignored_thumbnail_cache_bytes": report.ignored_thumbnail_cache_bytes,
        "generated_database_bytes": report.generated_database_bytes,
        "valid_pdf_count": report.valid_pdf_count,
        "quarantined_pdf_count": report.quarantined_pdf_count,
        "quarantined_pdf_bytes": report.quarantined_pdf_bytes,
        "quarantined_pdfs": [
            {
                **_catalog_entry(record),
                "mtime_ns": record.mtime_ns,
                "device": record.device,
                "file_id": record.file_id,
            }
            for record in report.quarantined_pdfs
        ],
        "renamed_paths": [
            [source.as_posix(), target.as_posix()]
            for source, target in report.renamed_paths
        ],
    }


def main(argv: list[str] | None = None) -> int:
    arguments = parse_args(sys.argv[1:] if argv is None else argv)
    previous_phase: str | None = None

    def show_progress(progress: StageProgress) -> None:
        nonlocal previous_phase
        if arguments.json:
            return
        if progress.phase != previous_phase or progress.phase == _MACRO_PHASES[3]:
            detail = ""
            if progress.phase == _MACRO_PHASES[3] and progress.total:
                rate = f" {progress.rate:.2f}/s" if progress.rate is not None else ""
                eta = (
                    f" ETA {progress.eta_seconds:.1f}s"
                    if progress.eta_seconds is not None
                    else ""
                )
                detail = f" {progress.completed}/{progress.total}{rate}{eta}"
            print(f"[{progress.phase}]{detail}", file=sys.stderr, flush=True)
        previous_phase = progress.phase

    if arguments.mode == "build":
        report = build_release_stage(
            arguments.source_root,
            arguments.library_root,
            arguments.stage_root,
            release_id=arguments.release_id,
            on_progress=show_progress,
            invalid_pdf_manifest=arguments.invalid_pdf_manifest,
        )
    else:
        report = verify_release_stage(
            arguments.source_root,
            arguments.library_root,
            arguments.stage_root,
            release_id=arguments.release_id,
        )
    payload = _report_json(report)
    if arguments.json:
        print(json.dumps(payload, sort_keys=True))
    else:
        print(f"Verified release stage: {report.stage_root}")
    return 0


__all__ = [
    "HardlinkMirrorReport",
    "HardlinkMirrorLease",
    "ReleaseStageReport",
    "QuarantinedPdfRecord",
    "PdfReadabilityProbe",
    "SourceFileRecord",
    "StageError",
    "StageProgress",
    "VolumeInfo",
    "build_hardlink_mirror",
    "build_release_stage",
    "main",
    "parse_args",
    "verify_release_stage",
]


if __name__ == "__main__":
    raise SystemExit(main())
