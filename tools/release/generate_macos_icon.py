"""Build the committed minimal ICNS asset from MedOS's 256px ICO PNG."""

from __future__ import annotations

import struct
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / "medos.ico"
OUTPUTS = (
    ROOT / "medos.icns",
    ROOT / "setup_center" / "assets" / "MedOS.icns",
)


def extract_largest_png(ico: bytes) -> bytes:
    reserved, kind, count = struct.unpack_from("<HHH", ico, 0)
    if reserved != 0 or kind != 1 or count < 1:
        raise ValueError("invalid ICO header")
    candidates: list[tuple[int, bytes]] = []
    for index in range(count):
        offset = 6 + index * 16
        width, height, _, _, _, _, size, data_offset = struct.unpack_from(
            "<BBBBHHII", ico, offset
        )
        payload = ico[data_offset : data_offset + size]
        if len(payload) != size or not payload.startswith(b"\x89PNG\r\n\x1a\n"):
            continue
        pixel_width = 256 if width == 0 else width
        pixel_height = 256 if height == 0 else height
        candidates.append((pixel_width * pixel_height, payload))
    if not candidates:
        raise ValueError("ICO has no PNG icon frame")
    return max(candidates, key=lambda item: item[0])[1]


def main() -> None:
    png = extract_largest_png(SOURCE.read_bytes())
    chunk = b"ic08" + struct.pack(">I", len(png) + 8) + png
    output = b"icns" + struct.pack(">I", len(chunk) + 8) + chunk
    for target in OUTPUTS:
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(output)


if __name__ == "__main__":
    main()
