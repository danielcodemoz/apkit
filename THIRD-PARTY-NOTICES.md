# Third-party notices / Avisos de terceiros

APKit (© 2026 Daniel Marcos) uses the open-source software below. Thank you to
their authors. / O APKit usa o software de código aberto abaixo. Obrigado aos autores.

## scrcpy — Apache License 2.0

- Project / Projecto: **scrcpy** by Genymobile and Romain Vimont — <https://github.com/Genymobile/scrcpy>
- Version bundled / Versão incluída: **5.0.1** (Windows x64 release, SHA-256
  `b12a2c4ee8be317422451fc7dcf8ee20a71b5ea7ef9ad73ddd825a25316227a5`, verified at build time)
- Copyright (C) 2018 Genymobile; Copyright (C) 2018-2026 Romain Vimont
- Licence: Apache License, Version 2.0 — <https://www.apache.org/licenses/LICENSE-2.0>.
  The full text is in [`third_party/licenses/scrcpy-LICENSE-Apache-2.0.txt`](third_party/licenses/scrcpy-LICENSE-Apache-2.0.txt)
  (also shipped as `licenses/scrcpy-LICENSE-Apache-2.0.txt` in the release zip and shown in the *About* dialog).
- scrcpy upstream does not ship a separate `NOTICE` file in v5.0.1; its copyright lines are reproduced above and in `NOTICE`.
- **Changes:** APKit does **not modify** scrcpy. The unmodified official release binaries are downloaded during the
  build from the URL pinned in [`third_party/scrcpy.json`](third_party/scrcpy.json), their SHA-256 checksum is
  verified, and they are packaged as-is. APKit starts `scrcpy.exe` as a separate process (command line options only)
  and embeds its window inside the APKit window.
- Source code of scrcpy: <https://github.com/Genymobile/scrcpy/tree/v5.0.1>.

## adb (Android Debug Bridge) — Android SDK Platform-Tools

- Included inside the scrcpy release package (`adb.exe`, `AdbWinApi.dll`, `AdbWinUsbApi.dll`).
- Copyright (C) The Android Open Source Project, licensed under the **Apache License 2.0**
  (<https://android.googlesource.com/platform/system/adb/>). The Windows USB DLLs are part of the same project.
- The Android SDK Platform-Tools are also distributed under the **Android Software Development Kit License
  Agreement** — <https://developer.android.com/studio/terms>. By using APKit with the bundled `adb` you accept these
  terms; if you prefer, install the official Platform-Tools yourself and APKit will use them when the bundled copy is absent.
- "Android" is a trademark of Google LLC.

## Libraries shipped inside the scrcpy package / Bibliotecas dentro do pacote scrcpy

These DLLs are redistributed unmodified, exactly as published by the scrcpy project, as dynamically linked libraries:

| File | Project | Licence |
|------|---------|---------|
| `avcodec-*.dll`, `avformat-*.dll`, `avutil-*.dll`, `swresample-*.dll` | FFmpeg — <https://ffmpeg.org> | LGPL 2.1 or later (shared build; source at <https://ffmpeg.org/download.html>) |
| `SDL3.dll` | Simple DirectMedia Layer — <https://libsdl.org> | zlib licence |
| `libusb-1.0.dll` | libusb — <https://libusb.info> | LGPL 2.1 or later |

Because these libraries are separate DLLs, you can replace them with your own builds. Their licence texts and sources are
available at the links above.

## Python packages used by APKit (bundled in `APKit.exe` by PyInstaller)

| Package | Licence |
|---------|---------|
| customtkinter (Tom Schimansky) | MIT |
| tkinterdnd2 (Eliav2 / TkinterDnD2) and tkdnd | MIT / BSD-style |
| Pillow | HPND (MIT-CMU) |
| Python and Tcl/Tk | PSF / Tcl licence |
| PyInstaller (build tool, bootloader exception to GPL) | GPL-2.0 with bootloader exception |

---

APKit is not affiliated with, endorsed by, or sponsored by Genymobile, Google or the other projects listed.
