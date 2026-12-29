"""Verified Android transfer kits and guarded optional ADB operations."""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import zipfile
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Any, Callable, Mapping, Protocol, Sequence

from .manifest import canonical_json_bytes, sha256_file


_SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
_PACKAGE_RE = re.compile(r"^[A-Za-z][A-Za-z0-9_]*(?:\.[A-Za-z][A-Za-z0-9_]*)+$")
_SERIAL_RE = re.compile(r"^[A-Za-z0-9._:-]+$")
_MAX_MANIFEST_BYTES = 1024 * 1024
_MAX_DATA_FILES = 250_000
_MAX_DATA_BYTES = 32 * 1024 * 1024 * 1024
_MAX_ENTRY_BYTES = 16 * 1024 * 1024 * 1024
_MAX_COMPRESSION_RATIO = 500


class AndroidError(RuntimeError):
    """Raised when an Android kit or device action is unsafe or invalid."""


@dataclass(frozen=True, slots=True)
class CommandResult:
    returncode: int
    stdout: str
    stderr: str


class Runner(Protocol):
    def run(
        self,
        arguments: Sequence[str],
        *,
        cwd: Path | None,
        timeout_seconds: float,
    ) -> CommandResult: ...


class SubprocessRunner:
    def __init__(self, *, environment_overrides: Mapping[str, str] | None = None) -> None:
        self.environment = None
        if environment_overrides:
            self.environment = os.environ.copy()
            self.environment.update(
                {str(key): str(value) for key, value in environment_overrides.items()}
            )

    def run(
        self,
        arguments: Sequence[str],
        *,
        cwd: Path | None,
        timeout_seconds: float,
    ) -> CommandResult:
        try:
            completed = subprocess.run(
                [str(value) for value in arguments],
                cwd=cwd,
                capture_output=True,
                text=True,
                errors="replace",
                timeout=timeout_seconds,
                check=False,
                shell=False,
                env=self.environment,
            )
        except (OSError, subprocess.TimeoutExpired) as error:
            return CommandResult(1, "", str(error))
        return CommandResult(completed.returncode, completed.stdout, completed.stderr)


@dataclass(frozen=True, slots=True)
class ApkMetadata:
    package: str
    version_name: str
    version_code: int
    certificate_sha256: str
    signature_schemes: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class AndroidArtifact:
    kind: str
    path: Path
    size: int
    sha256: str


@dataclass(frozen=True, slots=True)
class AndroidKitReport:
    kit_root: Path
    ready: bool
    metadata: ApkMetadata
    artifacts: tuple[AndroidArtifact, ...]
    data_file_count: int
    data_uncompressed_bytes: int
    warnings: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class AdbDevice:
    serial: str
    state: str
    description: str


def _duplicates_rejected(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise AndroidError(f"duplicate Android manifest key: {key}")
        result[key] = value
    return result


def _load_manifest(path: Path) -> dict[str, Any]:
    try:
        if path.stat().st_size > _MAX_MANIFEST_BYTES:
            raise AndroidError("Android manifest is too large")
        value = json.loads(
            path.read_text(encoding="utf-8"),
            object_pairs_hook=_duplicates_rejected,
        )
    except AndroidError:
        raise
    except (OSError, UnicodeError, json.JSONDecodeError) as error:
        raise AndroidError("cannot read Android kit manifest") from error
    if not isinstance(value, dict):
        raise AndroidError("Android manifest root must be an object")
    expected = {
        "schema_version",
        "package",
        "version_name",
        "version_code",
        "certificate_sha256",
        "signature_schemes",
        "artifacts",
    }
    if set(value) != expected:
        raise AndroidError("Android manifest fields are incomplete or unsupported")
    if value["schema_version"] != 1:
        raise AndroidError("unsupported Android manifest schema")
    return value


def _metadata(value: dict[str, Any]) -> ApkMetadata:
    package = value["package"]
    version_name = value["version_name"]
    version_code = value["version_code"]
    certificate = value["certificate_sha256"]
    schemes = value["signature_schemes"]
    if not isinstance(package, str) or _PACKAGE_RE.fullmatch(package) is None:
        raise AndroidError("Android package name is invalid")
    if not isinstance(version_name, str) or not version_name or len(version_name) > 128:
        raise AndroidError("Android version name is invalid")
    if isinstance(version_code, bool) or not isinstance(version_code, int) or version_code < 1:
        raise AndroidError("Android version code is invalid")
    if not isinstance(certificate, str) or _SHA256_RE.fullmatch(certificate) is None:
        raise AndroidError("Android signing certificate digest is invalid")
    if (
        not isinstance(schemes, list)
        or not schemes
        or any(scheme not in {"v1", "v2", "v3", "v3.1", "v4"} for scheme in schemes)
        or len(set(schemes)) != len(schemes)
    ):
        raise AndroidError("Android signature schemes are invalid")
    if not any(scheme in {"v2", "v3", "v3.1", "v4"} for scheme in schemes):
        raise AndroidError("Android APK must use a modern signature scheme")
    return ApkMetadata(package, version_name, version_code, certificate, tuple(schemes))


def _artifact_records(kit: Path, value: dict[str, Any]) -> tuple[AndroidArtifact, ...]:
    raw = value["artifacts"]
    if not isinstance(raw, list) or not raw:
        raise AndroidError("Android artifacts must be a non-empty array")
    records: list[AndroidArtifact] = []
    names: set[str] = set()
    kinds: set[str] = set()
    for index, item in enumerate(raw):
        if not isinstance(item, dict) or set(item) != {"kind", "file", "size", "sha256"}:
            raise AndroidError(f"Android artifact {index} fields are invalid")
        kind, filename, size, digest = (
            item["kind"],
            item["file"],
            item["size"],
            item["sha256"],
        )
        if kind not in {"apk", "data", "guide"} or kind in kinds:
            raise AndroidError("Android artifact kinds must be unique apk, data, and guide")
        if (
            not isinstance(filename, str)
            or not filename
            or filename != Path(filename).name
            or any(character in filename for character in ("/", "\\", "\x00", ":"))
        ):
            raise AndroidError("Android artifact filename is unsafe")
        folded = filename.casefold()
        if folded in names:
            raise AndroidError("Android artifact filename collision")
        if isinstance(size, bool) or not isinstance(size, int) or size < 0:
            raise AndroidError("Android artifact size is invalid")
        if not isinstance(digest, str) or _SHA256_RE.fullmatch(digest) is None:
            raise AndroidError("Android artifact hash is invalid")
        path = kit / filename
        try:
            resolved = path.resolve(strict=True)
            resolved.relative_to(kit)
        except (OSError, ValueError) as error:
            raise AndroidError(f"Android artifact is missing or unsafe: {filename}") from error
        if not resolved.is_file() or path.is_symlink():
            raise AndroidError(f"Android artifact is not a regular file: {filename}")
        actual_size = resolved.stat().st_size
        if actual_size != size:
            raise AndroidError(f"Android artifact size mismatch: {filename}")
        if sha256_file(resolved) != digest:
            raise AndroidError(f"Android artifact hash mismatch: {filename}")
        records.append(AndroidArtifact(kind, resolved, size, digest))
        names.add(folded)
        kinds.add(kind)
    if kinds != {"apk", "data", "guide"}:
        raise AndroidError("Android kit requires one APK, one data ZIP, and one guide")
    return tuple(records)


def _verify_sidecar(artifact: AndroidArtifact) -> AndroidArtifact:
    sidecar = artifact.path.with_name(artifact.path.name + ".sha256")
    expected = f"{artifact.sha256}  {artifact.path.name}\n"
    try:
        content = sidecar.read_text(encoding="ascii")
    except (OSError, UnicodeError) as error:
        raise AndroidError(f"Android checksum sidecar is missing: {sidecar.name}") from error
    if content != expected:
        raise AndroidError(f"Android checksum sidecar is invalid: {sidecar.name}")
    return AndroidArtifact("checksum", sidecar.resolve(), sidecar.stat().st_size, sha256_file(sidecar))


def _validate_apk(path: Path) -> None:
    try:
        with zipfile.ZipFile(path) as archive:
            names = set(archive.namelist())
            if "AndroidManifest.xml" not in names or not any(
                re.fullmatch(r"classes(?:\d+)?\.dex", name) for name in names
            ):
                raise AndroidError("APK structure is incomplete")
            if archive.testzip() is not None:
                raise AndroidError("APK failed ZIP checksum verification")
    except AndroidError:
        raise
    except (OSError, zipfile.BadZipFile) as error:
        raise AndroidError("APK is not a valid archive") from error


def _safe_zip_name(name: str) -> tuple[str, ...]:
    if not name or "\\" in name or "\x00" in name or name.startswith("/"):
        raise AndroidError(f"unsafe phone data ZIP entry: {name!r}")
    parts = tuple(name.rstrip("/").split("/"))
    if not parts or any(part in {"", ".", ".."} or ":" in part for part in parts):
        raise AndroidError(f"unsafe phone data ZIP entry: {name!r}")
    path = PurePosixPath(*parts)
    if path.is_absolute() or parts[0] != "data":
        raise AndroidError("every phone data ZIP entry must be below data/")
    return parts


def _inspect_data_zip(path: Path) -> tuple[int, int]:
    try:
        with zipfile.ZipFile(path) as archive:
            infos = archive.infolist()
    except (OSError, zipfile.BadZipFile) as error:
        raise AndroidError("phone data ZIP is invalid") from error
    if len(infos) > _MAX_DATA_FILES:
        raise AndroidError("phone data ZIP contains too many entries")
    seen: set[str] = set()
    files = 0
    total = 0
    for info in infos:
        _safe_zip_name(info.filename)
        folded = info.filename.rstrip("/").casefold()
        if folded in seen:
            raise AndroidError("phone data ZIP contains a case-insensitive path collision")
        seen.add(folded)
        if info.flag_bits & 0x1:
            raise AndroidError("encrypted phone data ZIP entries are unsupported")
        if info.compress_type not in {zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED}:
            raise AndroidError("phone data ZIP compression is unsupported on Android")
        if info.is_dir():
            continue
        if len(PurePosixPath(info.filename).parts) < 2:
            raise AndroidError("phone data ZIP file is not below a data group")
        if info.file_size > _MAX_ENTRY_BYTES:
            raise AndroidError("phone data ZIP entry is too large")
        if info.file_size and info.compress_size == 0:
            raise AndroidError("phone data ZIP has an invalid compression ratio")
        if (
            info.file_size >= 1024 * 1024
            and info.file_size / max(1, info.compress_size) > _MAX_COMPRESSION_RATIO
        ):
            raise AndroidError("phone data ZIP has a suspicious compression ratio")
        files += 1
        total += info.file_size
        if total > _MAX_DATA_BYTES:
            raise AndroidError("phone data ZIP declared expansion is too large")
    if files == 0:
        raise AndroidError("phone data ZIP contains no files below data/")
    return files, total


def _version_key(path: Path) -> tuple[int, ...]:
    try:
        return tuple(int(part) for part in path.name.split("."))
    except ValueError:
        return ()


def _find_android_tools() -> tuple[Path, Path] | None:
    candidates: list[Path] = []
    local = os.environ.get("LOCALAPPDATA")
    if local:
        candidates.append(Path(local) / "Android" / "Sdk")
    sdk_environment = os.environ.get("ANDROID_SDK_ROOT") or os.environ.get("ANDROID_HOME")
    if sdk_environment:
        candidates.append(Path(sdk_environment))
    for sdk in candidates:
        build_tools = sdk / "build-tools"
        versions = sorted(
            (item for item in build_tools.iterdir() if item.is_dir()),
            key=_version_key,
            reverse=True,
        ) if build_tools.is_dir() else []
        apksigner = next(
            (
                candidate
                for version in versions
                for candidate in (version / "apksigner.bat", version / "apksigner")
                if candidate.is_file()
            ),
            None,
        )
        analyzer = next(
            (
                candidate
                for candidate in (
                    sdk / "cmdline-tools" / "latest" / "bin" / "apkanalyzer.bat",
                    sdk / "cmdline-tools" / "latest" / "bin" / "apkanalyzer",
                )
                if candidate.is_file()
            ),
            None,
        )
        if apksigner is not None and analyzer is not None:
            return apksigner, analyzer
    return None


def _find_java_home() -> Path | None:
    configured = os.environ.get("JAVA_HOME")
    candidates: list[Path] = []
    if configured:
        candidates.append(Path(configured))
    program_files = os.environ.get("ProgramFiles")
    if program_files:
        studio = Path(program_files) / "Android" / "Android Studio"
        candidates.extend((studio / "jbr", studio / "jre"))
    local = os.environ.get("LOCALAPPDATA")
    if local:
        studio = Path(local) / "Programs" / "Android Studio"
        candidates.extend((studio / "jbr", studio / "jre"))
    executable_name = "java.exe" if os.name == "nt" else "java"
    for candidate in candidates:
        if (candidate / "bin" / executable_name).is_file():
            return candidate.resolve(strict=True)
    return None


def inspect_apk_metadata(
    apk: Path,
    *,
    runner: Runner | None = None,
) -> ApkMetadata | None:
    tools = _find_android_tools()
    if tools is None:
        return None
    apksigner, analyzer = tools
    if runner is None:
        java_home = _find_java_home()
        overrides = {"JAVA_HOME": str(java_home)} if java_home is not None else None
        command_runner = SubprocessRunner(environment_overrides=overrides)
    else:
        command_runner = runner
    signature = command_runner.run(
        (str(apksigner), "verify", "--verbose", "--print-certs", str(apk)),
        cwd=apk.parent,
        timeout_seconds=60,
    )
    if signature.returncode != 0 or "Verifies" not in signature.stdout:
        raise AndroidError("APK signature verification failed")
    certificate_match = re.search(
        r"certificate SHA-256 digest:\s*([0-9a-fA-F]{64})",
        signature.stdout,
    )
    if certificate_match is None:
        raise AndroidError("APK signing certificate could not be read")
    schemes = tuple(
        match.group(1)
        for match in re.finditer(
            r"Verified using (v(?:1|2|3(?:\.1)?|4)) scheme[^:]*:\s*true",
            signature.stdout,
        )
    )
    if not schemes:
        raise AndroidError("APK has no verified signature scheme")

    def analyze(field: str) -> str:
        result = command_runner.run(
            (str(analyzer), "manifest", field, str(apk)),
            cwd=apk.parent,
            timeout_seconds=60,
        )
        value = result.stdout.strip()
        if result.returncode != 0 or not value or "\n" in value:
            raise AndroidError(f"APK {field} could not be read")
        return value

    version_code_text = analyze("version-code")
    try:
        version_code = int(version_code_text)
    except ValueError as error:
        raise AndroidError("APK version code is invalid") from error
    return ApkMetadata(
        package=analyze("application-id"),
        version_name=analyze("version-name"),
        version_code=version_code,
        certificate_sha256=certificate_match.group(1).lower(),
        signature_schemes=schemes,
    )


def _compare_metadata(expected: ApkMetadata, observed: ApkMetadata) -> None:
    for field in ("package", "version_name", "version_code", "certificate_sha256"):
        if getattr(expected, field) != getattr(observed, field):
            raise AndroidError(f"APK {field.replace('_', ' ')} does not match the kit manifest")
    if tuple(expected.signature_schemes) != tuple(observed.signature_schemes):
        raise AndroidError("APK signature schemes do not match the kit manifest")


def verify_android_kit(
    kit_root: Path,
    *,
    expected_package: str = "com.example.myapplication",
    metadata_inspector: Callable[[Path], ApkMetadata] | bool | None = None,
) -> AndroidKitReport:
    """Verify hashes, sidecars, APK identity, and safe data-ZIP inventory."""

    try:
        kit = Path(kit_root).expanduser().resolve(strict=True)
    except OSError as error:
        raise AndroidError("Android kit folder is unavailable") from error
    if not kit.is_dir() or kit.is_symlink():
        raise AndroidError("Android kit must be a regular directory")
    value = _load_manifest(kit / "android-manifest.json")
    metadata = _metadata(value)
    if metadata.package != expected_package:
        raise AndroidError("Android package does not match the expected MedOS app")
    artifacts = _artifact_records(kit, value)
    by_kind = {artifact.kind: artifact for artifact in artifacts}
    checksums = (
        _verify_sidecar(by_kind["apk"]),
        _verify_sidecar(by_kind["data"]),
    )
    _validate_apk(by_kind["apk"].path)
    data_files, data_bytes = _inspect_data_zip(by_kind["data"].path)
    warnings: list[str] = []
    if metadata_inspector is False:
        observed = None
    elif callable(metadata_inspector):
        observed = metadata_inspector(by_kind["apk"].path)
    else:
        observed = inspect_apk_metadata(by_kind["apk"].path)
    if observed is None:
        warnings.append(
            "Android SDK metadata tools are unavailable; recorded identity is hash-protected but was not re-inspected."
        )
    else:
        _compare_metadata(metadata, observed)
    return AndroidKitReport(
        kit_root=kit,
        ready=True,
        metadata=metadata,
        artifacts=artifacts + checksums,
        data_file_count=data_files,
        data_uncompressed_bytes=data_bytes,
        warnings=tuple(warnings),
    )


def build_android_kit(
    kit_root: Path,
    *,
    apk: Path,
    data_zip: Path,
    metadata: ApkMetadata | None = None,
    artifact_copier: Callable[[Path, Path], object] | None = None,
) -> AndroidKitReport:
    """Materialize a new Android transfer kit in an empty staging directory."""

    destination = Path(kit_root).expanduser().resolve(strict=False)
    if destination.exists() and (not destination.is_dir() or next(destination.iterdir(), None) is not None):
        raise AndroidError("Android kit staging directory must be empty")
    source_apk = Path(apk).expanduser().resolve(strict=True)
    source_data = Path(data_zip).expanduser().resolve(strict=True)
    observed = metadata or inspect_apk_metadata(source_apk)
    if observed is None:
        raise AndroidError("Android SDK metadata tools are required to prepare the kit")
    _validate_apk(source_apk)
    _inspect_data_zip(source_data)
    destination.mkdir(parents=True, exist_ok=True)
    target_apk = destination / "MedOS.apk"
    target_data = destination / "medos-phone-data.zip"
    copier = artifact_copier or shutil.copyfile
    copier(source_apk, target_apk)
    copier(source_data, target_data)
    apk_digest = sha256_file(target_apk)
    data_digest = sha256_file(target_data)
    template = (Path(__file__).with_name("templates") / "android-guide.html").read_text(
        encoding="utf-8"
    )
    replacements = {
        "{{APK_FILE}}": target_apk.name,
        "{{APK_SHA256}}": apk_digest,
        "{{DATA_FILE}}": target_data.name,
        "{{DATA_SHA256}}": data_digest,
        "{{PACKAGE}}": observed.package,
        "{{VERSION_NAME}}": observed.version_name,
        "{{VERSION_CODE}}": str(observed.version_code),
        "{{CERTIFICATE_SHA256}}": observed.certificate_sha256,
    }
    for placeholder, replacement in replacements.items():
        template = template.replace(placeholder, replacement)
    guide = destination / "START HERE - ANDROID.html"
    guide.write_text(template, encoding="utf-8", newline="\n")
    records: list[dict[str, Any]] = []
    for kind, path in (("apk", target_apk), ("data", target_data), ("guide", guide)):
        records.append(
            {
                "kind": kind,
                "file": path.name,
                "size": path.stat().st_size,
                "sha256": sha256_file(path),
            }
        )
    for path, digest in ((target_apk, apk_digest), (target_data, data_digest)):
        path.with_name(path.name + ".sha256").write_text(
            f"{digest}  {path.name}\n", encoding="ascii", newline="\n"
        )
    manifest = {
        "schema_version": 1,
        "package": observed.package,
        "version_name": observed.version_name,
        "version_code": observed.version_code,
        "certificate_sha256": observed.certificate_sha256,
        "signature_schemes": list(observed.signature_schemes),
        "artifacts": records,
    }
    (destination / "android-manifest.json").write_bytes(canonical_json_bytes(manifest))
    return verify_android_kit(destination, metadata_inspector=lambda _: observed)


def parse_adb_devices(output: str) -> tuple[AdbDevice, ...]:
    """Parse `adb devices -l` without accepting daemon chatter or duplicates."""

    devices: list[AdbDevice] = []
    seen: set[str] = set()
    for line in output.replace("\r", "").split("\n"):
        stripped = line.strip()
        if not stripped or stripped.startswith("List of devices attached") or stripped.startswith("*"):
            continue
        parts = stripped.split(None, 2)
        if len(parts) < 2:
            continue
        serial, state = parts[0], parts[1]
        if _SERIAL_RE.fullmatch(serial) is None:
            raise AndroidError("adb returned an unsafe device serial")
        if serial in seen:
            raise AndroidError(f"adb returned duplicate device serial: {serial}")
        seen.add(serial)
        devices.append(AdbDevice(serial, state, parts[2] if len(parts) > 2 else ""))
    return tuple(devices)


def select_adb_device(
    devices: Sequence[AdbDevice],
    requested_serial: str | None,
) -> AdbDevice:
    if requested_serial is not None:
        if _SERIAL_RE.fullmatch(requested_serial) is None:
            raise AndroidError("requested adb serial is invalid")
        selected = next((item for item in devices if item.serial == requested_serial), None)
        if selected is None:
            raise AndroidError("requested Android device is not connected")
        if selected.state != "device":
            raise AndroidError("requested Android device is not authorized and ready")
        return selected
    ready = tuple(item for item in devices if item.state == "device")
    if not ready:
        raise AndroidError("no authorized Android device is connected")
    if len(ready) > 1:
        raise AndroidError("more than one authorized Android device is connected; choose a serial")
    return ready[0]


def _validate_device_action(adb: Path, device: AdbDevice) -> Path:
    executable = Path(adb).expanduser().resolve(strict=True)
    if not executable.is_file() or executable.is_symlink():
        raise AndroidError("adb executable is unavailable or unsafe")
    if device.state != "device" or _SERIAL_RE.fullmatch(device.serial) is None:
        raise AndroidError("Android device is not authorized and ready")
    return executable


def install_apk_update(
    adb: Path,
    device: AdbDevice,
    apk: Path,
    runner: Runner,
) -> None:
    """Install with `-r` only, preserving app-private data and signing continuity."""

    executable = _validate_device_action(adb, device)
    package = Path(apk).expanduser().resolve(strict=True)
    if not package.is_file() or package.is_symlink():
        raise AndroidError("APK file is unavailable or unsafe")
    result = runner.run(
        (str(executable), "-s", device.serial, "install", "-r", str(package)),
        cwd=package.parent,
        timeout_seconds=180,
    )
    if result.returncode != 0:
        raise AndroidError("APK update install failed; no uninstall or data clearing was attempted")


def push_phone_data(
    adb: Path,
    device: AdbDevice,
    packer: Path,
    runner: Runner,
    *,
    medos_root: Path,
    replace_managed_data: bool,
    powershell: Path = Path("pwsh"),
    package: str = "com.example.myapplication",
) -> None:
    """Invoke the existing data packer only after explicit replacement approval."""

    executable = _validate_device_action(adb, device)
    script = Path(packer).expanduser().resolve(strict=True)
    root = Path(medos_root).expanduser().resolve(strict=True)
    if not script.is_file() or script.is_symlink():
        raise AndroidError("phone data packer is unavailable or unsafe")
    if not replace_managed_data:
        raise AndroidError(
            "phone data push would replace only carried managed data groups; explicit replace approval is required"
        )
    if _PACKAGE_RE.fullmatch(package) is None:
        raise AndroidError("Android package name is invalid")
    command = (
        str(powershell),
        "-NoProfile",
        "-File",
        str(script),
        "-Mode",
        "adb",
        "-Device",
        device.serial,
        "-Adb",
        str(executable),
        "-Package",
        package,
        "-MedOSRoot",
        str(root),
    )
    result = runner.run(command, cwd=script.parent, timeout_seconds=4 * 60 * 60)
    if result.returncode != 0:
        raise AndroidError("managed phone data push failed")
    for refresh in (
        (str(executable), "-s", device.serial, "shell", "am", "force-stop", package),
        (str(executable), "-s", device.serial, "shell", "monkey", "-p", package, "1"),
    ):
        refreshed = runner.run(refresh, cwd=root, timeout_seconds=30)
        if refreshed.returncode != 0:
            raise AndroidError("phone data was copied but MedOS could not be restarted for refresh")


__all__ = [
    "AdbDevice",
    "AndroidArtifact",
    "AndroidError",
    "AndroidKitReport",
    "ApkMetadata",
    "CommandResult",
    "Runner",
    "SubprocessRunner",
    "build_android_kit",
    "inspect_apk_metadata",
    "install_apk_update",
    "parse_adb_devices",
    "push_phone_data",
    "select_adb_device",
    "verify_android_kit",
]
