"""Safe destination validation and immutable MedOS installation plans."""

from __future__ import annotations

import os
import stat
from dataclasses import dataclass
from enum import Enum
from pathlib import Path, PurePosixPath
from typing import Callable

from .manifest import ComponentManifest, FileRecord, sha256_file
from .platforms import PlatformInfo, detect_platform


class PlanningError(RuntimeError):
    """Raised when an installation cannot be planned safely."""


class InstallMode(str, Enum):
    FULL = "full"
    SPACE_SAVING = "space-saving"
    PORTABLE = "portable"


class SourceCheck(str, Enum):
    FULL = "full"
    DEFERRED = "deferred"


class PlanAction(str, Enum):
    COPY = "copy"
    SKIP_VERIFIED = "skip-verified"
    PRESERVE_MUTABLE = "preserve-mutable"
    EXTERNAL_DATA = "external-data"
    SKIP_OPTIONAL = "skip-optional"


@dataclass(frozen=True, slots=True)
class PlannedFile:
    record: FileRecord
    source_path: Path
    target_path: Path
    action: PlanAction


@dataclass(frozen=True, slots=True)
class InstallPlan:
    component_id: str
    source_root: Path
    target_root: Path
    mode: InstallMode
    items: tuple[PlannedFile, ...]
    copy_bytes: int
    external_bytes: int
    required_bytes: int

    def action_for(self, target: str | PurePosixPath) -> PlannedFile:
        requested = PurePosixPath(target).as_posix().casefold()
        for item in self.items:
            if item.record.target.as_posix().casefold() == requested:
                return item
        raise KeyError(str(target))


def _common_path(first: Path, second: Path) -> Path | None:
    try:
        return Path(os.path.commonpath((first, second)))
    except ValueError:
        return None


def _is_root(path: Path) -> bool:
    return bool(path.anchor) and path == Path(path.anchor)


def _is_reparse_point(path: Path) -> bool:
    try:
        info = path.lstat()
    except OSError:
        return False
    if stat.S_ISLNK(info.st_mode):
        return True
    attributes = getattr(info, "st_file_attributes", 0)
    reparse_flag = getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0x400)
    return bool(attributes & reparse_flag)


def _existing_destination_has_reparse(path: Path) -> bool:
    candidate = path
    while True:
        if candidate.exists() and _is_reparse_point(candidate):
            return True
        if candidate.parent == candidate:
            return False
        candidate = candidate.parent


def _is_managed_install(path: Path) -> bool:
    state = path / ".medos-install" / "install-state.json"
    if state.is_file():
        return True
    windows_shape = (path / "START.bat").is_file() and (path / "app").is_dir()
    mac_shape = (path / "MedOS.command").is_file() and (path / "app").is_dir()
    return windows_shape or mac_shape


def validate_destination(source_root: Path, target_root: Path, *, home: Path) -> None:
    """Reject broad, overlapping, linked, or foreign installation targets."""

    source = Path(source_root).expanduser().resolve(strict=True)
    target_input = Path(target_root).expanduser()
    target = target_input.resolve(strict=False)
    resolved_home = Path(home).expanduser().resolve(strict=False)
    if _is_root(target):
        raise PlanningError(f"refusing filesystem root destination: {target}")
    if target == resolved_home:
        raise PlanningError("refusing to install over the user home directory")
    overlap = _common_path(source, target)
    if overlap is not None and overlap in {source, target}:
        raise PlanningError("source and destination overlap")
    if target_input.exists() and not target_input.is_dir():
        raise PlanningError("install destination must be a directory")
    if _existing_destination_has_reparse(target_input):
        raise PlanningError("install destination resolves through a link or reparse point")
    if target_input.is_dir():
        try:
            nonempty = next(target_input.iterdir(), None) is not None
        except OSError as error:
            raise PlanningError(f"cannot inspect install destination: {target_input}") from error
        if nonempty and not _is_managed_install(target_input):
            raise PlanningError("refusing non-MedOS non-empty destination")


def _record_applies(record: FileRecord, info: PlatformInfo) -> bool:
    if record.platform == "all":
        return True
    if record.platform == info.system:
        return True
    return record.platform == f"{info.system}-{info.architecture}"


def _contained_source_file(source_root: Path, relative: PurePosixPath) -> Path:
    root = source_root.resolve(strict=True)
    candidate_input = root / Path(*relative.parts)
    try:
        candidate = candidate_input.resolve(strict=True)
    except OSError as error:
        raise FileNotFoundError(str(candidate_input)) from error
    common = _common_path(root, candidate)
    if common != root:
        raise PlanningError(f"source path escapes source root: {relative}")
    if not candidate.is_file() or _is_reparse_point(candidate_input):
        raise PlanningError(f"source is not a contained regular file: {relative}")
    return candidate


def _contained_target_path(target_root: Path, relative: PurePosixPath) -> Path:
    root = target_root.resolve(strict=False)
    candidate_input = root / Path(*relative.parts)
    candidate = candidate_input.resolve(strict=False)
    if _common_path(root, candidate) != root:
        raise PlanningError(f"target path escapes destination: {relative}")
    if candidate_input.exists() and _is_reparse_point(candidate_input):
        raise PlanningError(f"target path is a link or reparse point: {relative}")
    return candidate_input


def _verify_source(
    record: FileRecord,
    source_root: Path,
    hash_file: Callable[[Path], str],
) -> Path | None:
    try:
        path = _contained_source_file(source_root, record.source)
    except FileNotFoundError:
        if record.required:
            raise PlanningError(f"required source is missing: {record.source}") from None
        return None
    try:
        size = path.stat().st_size
    except OSError as error:
        raise PlanningError(f"cannot inspect source: {record.source}") from error
    if size != record.size:
        raise PlanningError(
            f"source size mismatch for {record.source}: expected {record.size}, got {size}"
        )
    try:
        digest = hash_file(path)
    except OSError as error:
        raise PlanningError(f"cannot hash source: {record.source}") from error
    if digest != record.sha256:
        raise PlanningError(f"source hash mismatch for {record.source}")
    return path


def _deferred_source_candidate(source_root: Path, relative: PurePosixPath) -> Path:
    candidate = source_root / Path(*relative.parts)
    if _common_path(source_root, candidate) != source_root:
        raise PlanningError(f"source path escapes source root: {relative}")
    return candidate


def resolve_copy_source(record: FileRecord, source_root: Path) -> Path:
    """Resolve and structurally verify one source immediately before copying it."""

    try:
        root = Path(source_root).expanduser().resolve(strict=True)
    except OSError as error:
        raise PlanningError(f"cannot inspect source root: {source_root}") from error
    candidate = _deferred_source_candidate(root, record.source)
    current = root
    try:
        for part in record.source.parts:
            current = current / part
            info = current.lstat()
            attributes = getattr(info, "st_file_attributes", 0)
            reparse_flag = getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0x400)
            if stat.S_ISLNK(info.st_mode) or attributes & reparse_flag:
                raise PlanningError(
                    f"source is not a contained regular file: {record.source}"
                )
        if not stat.S_ISREG(info.st_mode):
            raise PlanningError(f"source is not a contained regular file: {record.source}")
    except FileNotFoundError:
        message = (
            "required source is missing" if record.required else "optional source is missing"
        )
        raise PlanningError(f"{message}: {record.source}") from None
    except NotADirectoryError:
        raise PlanningError(f"source is not a contained regular file: {record.source}") from None
    except OSError as error:
        raise PlanningError(f"cannot inspect source: {record.source}") from error
    if info.st_size != record.size:
        raise PlanningError(
            f"source size mismatch for {record.source}: expected {record.size}, got {info.st_size}"
        )
    return candidate


def _target_is_verified(
    path: Path,
    record: FileRecord,
    hash_file: Callable[[Path], str],
) -> bool:
    if not path.exists():
        return False
    if not path.is_file() or _is_reparse_point(path):
        raise PlanningError(f"managed target is not a regular file: {record.target}")
    try:
        if path.stat().st_size != record.size:
            return False
        return hash_file(path) == record.sha256
    except OSError as error:
        raise PlanningError(f"cannot inspect managed target: {record.target}") from error


def build_install_plan(
    component: ComponentManifest,
    source_root: Path,
    target_root: Path,
    mode: InstallMode,
    *,
    free_bytes: int,
    reserve_bytes: int,
    hash_file: Callable[[Path], str] = sha256_file,
    platform_info: PlatformInfo | None = None,
    source_check: SourceCheck = SourceCheck.FULL,
    checkpoint: Callable[[], None] | None = None,
) -> InstallPlan:
    """Build a verified immutable plan without changing source or destination."""

    if isinstance(free_bytes, bool) or not isinstance(free_bytes, int) or free_bytes < 0:
        raise PlanningError("free_bytes must be a non-negative integer")
    if isinstance(reserve_bytes, bool) or not isinstance(reserve_bytes, int) or reserve_bytes < 0:
        raise PlanningError("reserve_bytes must be a non-negative integer")
    try:
        install_mode = mode if isinstance(mode, InstallMode) else InstallMode(mode)
    except ValueError as error:
        raise PlanningError(f"unsupported install mode: {mode}") from error
    try:
        check = source_check if isinstance(source_check, SourceCheck) else SourceCheck(source_check)
    except ValueError as error:
        raise PlanningError(f"unsupported source check: {source_check}") from error
    info = platform_info or detect_platform()
    source = Path(source_root).expanduser().resolve(strict=True)
    target = Path(target_root).expanduser().resolve(strict=False)
    if install_mode is InstallMode.PORTABLE:
        if source != target:
            raise PlanningError("portable mode requires the source and destination to be identical")
    else:
        validate_destination(source, target, home=info.home)

    items: list[PlannedFile] = []
    copy_bytes = 0
    external_bytes = 0
    for record in component.files:
        if checkpoint is not None:
            checkpoint()
        if not _record_applies(record, info):
            continue
        if check is SourceCheck.FULL:
            source_path = _verify_source(record, source, hash_file)
        else:
            source_path = _deferred_source_candidate(source, record.source)
        target_path = _contained_target_path(target, record.target)
        if source_path is None:
            items.append(
                PlannedFile(
                    record=record,
                    source_path=source / Path(*record.source.parts),
                    target_path=target_path,
                    action=PlanAction.SKIP_OPTIONAL,
                )
            )
            continue
        if install_mode is InstallMode.PORTABLE:
            action = PlanAction.SKIP_VERIFIED
        elif install_mode is InstallMode.SPACE_SAVING and record.role == "data":
            action = PlanAction.EXTERNAL_DATA
            external_bytes += record.size
        elif record.mutable and target_path.exists():
            action = PlanAction.PRESERVE_MUTABLE
        elif _target_is_verified(target_path, record, hash_file):
            action = PlanAction.SKIP_VERIFIED
        else:
            action = PlanAction.COPY
            copy_bytes += record.size
        items.append(
            PlannedFile(
                record=record,
                source_path=source_path,
                target_path=target_path,
                action=action,
            )
        )
    items.sort(key=lambda item: item.record.role in {"data", "model"})
    required_bytes = 0 if install_mode is InstallMode.PORTABLE else copy_bytes + reserve_bytes
    if free_bytes < required_bytes:
        raise PlanningError(
            f"insufficient free space: need {required_bytes} bytes, have {free_bytes} bytes"
        )
    return InstallPlan(
        component_id=component.component_id,
        source_root=source,
        target_root=target,
        mode=install_mode,
        items=tuple(items),
        copy_bytes=copy_bytes,
        external_bytes=external_bytes,
        required_bytes=required_bytes,
    )


__all__ = [
    "InstallMode",
    "InstallPlan",
    "PlanAction",
    "PlannedFile",
    "PlanningError",
    "SourceCheck",
    "build_install_plan",
    "resolve_copy_source",
    "validate_destination",
]
