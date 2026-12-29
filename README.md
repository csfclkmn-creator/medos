# MedOS (code only)

Application code extracted from the MedOS 1.1.4 universal desktop release
(Telegram channel: @MedicalOperatingSystem).

## What is included

- `app/backend/` — Python backend (readers, routers, sync, auth)
- `app/medos_server.mjs`, `app/package.json` — Node/Next.js server shell
- `setup_center/` — installer / setup tooling
- Start/stop scripts for Windows, macOS and Linux

## What is NOT included

- The medical library / question-bank data (tens of GB) — not redistributed here
- `node_modules/`, bundled Python/Node runtimes, the prebuilt frontend (`.next/`),
  Android data/APK, images, 3D models and databases

The frontend source was not part of the release package (only a prebuilt
build), so it is not in this repository either.

To run MedOS you still need the library data from the original distribution,
placed where the installer expects it.
