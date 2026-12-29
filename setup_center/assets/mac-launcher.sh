#!/bin/sh
set -eu

EXPECTED_DRIVE_ID="__MEDOS_DRIVE_ID__"
SCRIPT_DIR=$(/usr/bin/dirname "$0")
CONTENTS=$(CDPATH= cd "$SCRIPT_DIR/.." && /bin/pwd -P)
RESOURCES="$CONTENTS/Resources"

show_error() {
  MESSAGE=$1
  /bin/echo "MedOS Setup: $MESSAGE" >&2
  case "$MESSAGE" in
    "More than one MedOS Setup Drive"*)
      /usr/bin/osascript -e 'display dialog "More than one MedOS Setup Drive is connected. Disconnect the extra drive and open MedOS Setup again." buttons {"OK"} default button "OK" with icon stop' >/dev/null 2>&1 || true
      ;;
    *)
      /usr/bin/osascript -e 'display dialog "MedOS Setup could not continue. Reconnect the MedOS Setup Drive and try again. See START HERE - README.html for recovery steps." buttons {"OK"} default button "OK" with icon stop' >/dev/null 2>&1 || true
      ;;
  esac
}

PROCESS_ARCH=$(/usr/bin/uname -m)
case "$PROCESS_ARCH" in
  arm64|aarch64)
    PHYSICAL_ARCH=arm64
    ;;
  x86_64|amd64)
    TRANSLATED=$(/usr/sbin/sysctl -in sysctl.proc_translated 2>/dev/null || /usr/bin/printf '0')
    if [ "$TRANSLATED" = "1" ]; then
      PHYSICAL_ARCH=arm64
    else
      PHYSICAL_ARCH=x64
    fi
    ;;
  *)
    show_error "This Mac architecture is not supported: $PROCESS_ARCH"
    exit 2
    ;;
esac

if [ "$PHYSICAL_ARCH" = "arm64" ]; then
  RUNTIME_ORDER="arm64 x64"
else
  RUNTIME_ORDER="x64"
fi
RUNTIME_ARCH=""
SOURCE_RUNTIME=""
SOURCE_PYTHON=""
for CANDIDATE_ARCH in $RUNTIME_ORDER; do
  CANDIDATE_RUNTIME="$RESOURCES/runtime/$CANDIDATE_ARCH/mac-tools"
  CANDIDATE_PYTHON="$CANDIDATE_RUNTIME/python/bin/python3"
  if [ -x "$CANDIDATE_PYTHON" ]; then
    RUNTIME_ARCH=$CANDIDATE_ARCH
    SOURCE_RUNTIME=$CANDIDATE_RUNTIME
    SOURCE_PYTHON=$CANDIDATE_PYTHON
    break
  fi
done
if [ -z "$SOURCE_PYTHON" ]; then
  show_error "No bundled installer runtime is complete for this Mac."
  exit 2
fi

MATCH_COUNT=0
DRIVE_ROOT=""
for MARKER in /Volumes/*/setup-drive.json; do
  [ -f "$MARKER" ] || continue
  if "$SOURCE_PYTHON" -B -E -s -c 'import json, os, sys
path, expected = sys.argv[1:]
if os.path.getsize(path) > 1048576:
    raise SystemExit(1)
try:
    with open(path, "r", encoding="utf-8") as source:
        value = json.load(source)
except (OSError, UnicodeError, ValueError):
    raise SystemExit(1)
raise SystemExit(0 if isinstance(value, dict) and value.get("drive_id") == expected else 1)' "$MARKER" "$EXPECTED_DRIVE_ID"; then
    MATCH_COUNT=$((MATCH_COUNT + 1))
    DRIVE_ROOT=${MARKER%/setup-drive.json}
  fi
done

if [ "$MATCH_COUNT" -eq 0 ]; then
  show_error "The matching MedOS Setup Drive was not found."
  exit 2
fi
if [ "$MATCH_COUNT" -gt 1 ]; then
  show_error "More than one MedOS Setup Drive matches this installer."
  exit 2
fi

CACHE_PARENT="$HOME/Library/Caches/MedOSSetup"
CACHE_ROOT="$CACHE_PARENT/$EXPECTED_DRIVE_ID"
/bin/mkdir -p "$CACHE_ROOT"
/usr/bin/ditto "$RESOURCES/setup_center" "$CACHE_ROOT/setup_center"
/usr/bin/ditto "$SOURCE_RUNTIME" "$CACHE_ROOT/runtime"

CACHED_PYTHON="$CACHE_ROOT/runtime/python/bin/python3"
if [ ! -x "$CACHED_PYTHON" ]; then
  show_error "The cached installer runtime could not be prepared."
  exit 2
fi

MEDOS_INTERNAL_FORWARD_TOKEN=$("$CACHED_PYTHON" -B -E -s -c 'import secrets; print(secrets.token_hex(32))')
if [ "${#MEDOS_INTERNAL_FORWARD_TOKEN}" -ne 64 ]; then
  show_error "A secure network session could not be created."
  exit 2
fi
case "$MEDOS_INTERNAL_FORWARD_TOKEN" in
  *[!0-9a-f]*)
    show_error "A secure network session could not be created."
    exit 2
    ;;
esac
MEDOS_NETWORK_ACCESS_SETTINGS="$HOME/Library/Application Support/MedOS/network-access.json"
export MEDOS_INTERNAL_FORWARD_TOKEN MEDOS_NETWORK_ACCESS_SETTINGS
export NODE_ENV=production

CDPATH= cd "$CACHE_ROOT"
exec "$CACHED_PYTHON" -B -E -s -m setup_center serve --drive-root "$DRIVE_ROOT"
