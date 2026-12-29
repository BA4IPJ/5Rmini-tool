# 5Rmini-tool — UV-5R Mini Flashing / Programming / Boot-Splash Tool

Target radio: Baofeng **UV-5R Mini (NRF V0.27 / Hardware V1.7)**.
> ⚠️ Do **not** flash this onto NRFB (V0.04 / V0.05), 0.26 firmware, or hw1.0 hardware. A mismatched base image can brick the radio.

This repository bundles the Chinese firmware, external Chinese font table, and a companion desktop tool (flashing, channel programming, boot splash image) for this radio. The tool is written in Python + Tkinter and shipped as self-contained packages for **macOS (Apple Silicon / arm64)** and **Windows (amd64)** — no Python install required.

- Version: **v0.9.17**
- Signed: by BA4IPJ; thanks to BA4KKG for the firmware localization ideas.

## Credits & Sources

- Flashing protocol, stock-base analysis and update-mode flow are based on the upstream open-source project **Open-UV5R-Mini**: <https://megathelegend.github.io/Open-UV5R-Mini/flash.html>
- The Chinese localization approach follows the **BA4KKG/Open-UV5R-Mini** repository: <https://github.com/BA4KKG/Open-UV5R-Mini>

---

## Download

Go to the [Releases](../../releases) page and grab the archive for your system:

| Platform | Archive | Contents |
| --- | --- | --- |
| macOS (Apple Silicon, arm64, macOS 12+) | `5Rmini-tool-macos-arm64.zip` | `5Rmini-tool.app` + firmware + font table |
| Windows (amd64, Windows 10/11) | `5Rmini-tool-windows-amd64.zip` | `5Rmini-tool.exe` + firmware + font table |

The `firmware/` folder inside the archive holds every firmware and font file the tool uses. Keep the folder structure intact after extracting.

## Files in the package

| File | Description |
| --- | --- |
| `5Rmini-tool.app` / `5Rmini-tool.exe` | Packaged desktop tool (self-contained runtime, no Python install) |
| `firmware/open-uv5r-mini-zh.ufw` | Chinese firmware, MD5 `a0033f6bf17f48f1cfb5a30cba2de248` |
| `firmware/font.bin` | External Chinese font table (7490 glyphs), MD5 `9a8638366b99ae13c7382c6bcbe9ad3d` |
| `firmware/stock-nrf-v0.27-hw1.7.ufw` | Stock base image (used for flashing verification), MD5 `8d6fc07afb18f3492d9454ac47a03e9c` |
| `firmware/stock-flashable-reference.ufw` | Re-packed full flashable reference base image, MD5 `54b0f8bc29a805686faed5e9a9d65d80` |

## Quick start

### macOS

1. Extract `5Rmini-tool-macos-arm64.zip`.
2. Drag `5Rmini-tool.app` to any location (the Applications folder works too).
3. The app is **ad-hoc signed, not notarized**: if macOS says it cannot verify the developer, **right-click the app → Open**, then click Open in the dialog; or go to System Settings → Privacy & Security → Open Anyway.
4. Build is arm64 (Apple Silicon) only; Intel Mac needs a separate package.

### Windows

1. Extract `5Rmini-tool-windows-amd64.zip`.
2. Double-click `5Rmini-tool.exe`. If SmartScreen blocks it, click More info → Run anyway.
3. The onefile build extracts to a temp folder at runtime and does not scan external firmware next to the exe; use the Browse… button in the tool to pick files from `firmware/`.

---

## Flashing

1. Fully charge the radio and connect the programming cable (CH340; macOS port looks like `/dev/cu.usbserial-xxxx`, Windows shows `COMx`).
2. Enter update mode: **power off → hold PTT-A and the `=` key → power on**; release once `UPDATE...` appears on screen.
3. On the **Flash** tab, select the stock base image (defaults to the bundled `firmware/`), the Chinese firmware `open-uv5r-mini-zh.ufw`, and the serial port.
4. Run image verification first; write only after every check is `ok`. Do not power off or unplug during flashing.
5. The `font.bin` Chinese font table is only needed after the first Chinese-firmware flash; radios that already have the font uploaded do not need it again.

### Compatibility gate

Neither the flash nor programming protocol exposes a version query command, so the PC cannot read the radio's hardware version, firmware version, or NRF type (same as the upstream official web tool) — verify manually against the radio's **MENU → Radio Info**.
The Flash tab has a manual compatibility check: pick hardware version, stock firmware version, and radio model. The three items show red/green; only **Hardware V1.7 + NRF V0.27** fully green enables **Start Flash** and **Write Chinese Font**. Other combinations are disabled in red. The programming (CPS) feature is not gated.

## Channel programming

1. Return to the main screen, keep the cable connected, select the serial port on the **CPS** tab → Read Radio.
2. Edit in the local table: name / frequency / tone / power / bandwidth (Wide 25kHz / Narrow 12.5kHz) / scan / PTT-ID / group call code (0–255) / squelch (0–9) / step / modulation (Auto/FM/AM/USB). **Add Channel** appends to the next empty slot; **Move Up / Down** reorders; **Sort by Frequency** sorts by RX frequency; **Clear Selection** marks deletion. Edits stay local and are not written to the radio.
3. When ready, click **Write Radio**; only changed slots are written, followed by a second-session read-back verification. Unchanged slots are not rewritten.
4. Channel names are stored as UTF-8, 12 bytes per slot — **at most 4 Chinese characters**.

## Boot splash image

The **Splash Image** tab: pick the serial port, open an image (PNG/JPG/BMP/GIF, …), preview at 128×128. The image is auto cropped/scaled and quantized to the firmware's **128×128 RGB565 little-endian raw bitmap** (stored in external flash `0x0C0000`, 32 KB); mismatched size/bit depth are converted automatically.

- **Import to Radio**: writes in blocks, reconnects, and verifies byte-by-byte on read-back, with a progress bar and percentage; the splash shows after reboot.
- **Read Radio**: reads the current splash back over the `Q` command and previews it; if the area is all FF (no saved splash), the UI shows an empty notice. The read image can be re-imported directly.
- **Save Image**: export as a 128×128 PNG (re-openable later) or a raw RGB565 `.bin` (exact flash image backup).

---

## Run from source (optional)

Requires Python 3 and the serial library:

```bash
pip3 install pyserial pillow
```

Launch:

```bash
cd tool
python3 uv5r_tool.py
```

### Repository layout

```
├── tool/
│   ├── uv5r_tool.py        # Main tool (Tkinter GUI: flash + CPS + splash)
│   ├── codeplug.py         # CPS protocol encode/decode (UTF-8 channel names)
│   ├── uv5r_tool.spec      # macOS build config (onedir + BUNDLE, arm64)
│   ├── uv5r_tool_win.spec  # Windows build config (onefile)
│   ├── vendor/             # Upstream flashing protocol modules (uv5r_flasher + deps)
│   └── assets/             # App icon, badge logo
└── firmware/               # Stock base images, Chinese firmware, Chinese font table
```

## Changelog

- **v0.9.17** Renamed the packaged app from `UV5R-Tool` to `5Rmini-tool` (bundle name, executable name, display name); window title text unchanged; macOS-arm64 and Windows-amd64 packages both published.
- **v0.9.16** Flash-tab "Firmware .ufw" field changed from a dropdown to a plain text entry, matching the stock-base row above.
- **v0.9.15** Logo height auto-follows the text block, aligned to the first/last line, more spacing, right aligned.
- **v0.9.14** Logo replaced with the transparent BA4IPJ CRAC badge (callsign included).
- **v0.9.13** CRAC round badge logo placed beside the description text on the Flash tab.
- **v0.9.12** Splash tab can save the preview as PNG or raw RGB565 `.bin`.
- **v0.9.11** Splash tab can Read Radio to fetch the current splash (empty notice when all FF).
- **v0.9.10** Added the Splash Image tab: auto-convert to 128×128 RGB565 and write in blocks with verification.
- **v0.9.09** Removed the "Read radio info" button; uniform button widths; new app icon.
- **v0.9.08** Flash-tab manual compatibility gate (all green before flashing / writing font).
- **v0.9.04 – v0.9.07** Local-edit + batch-save CPS; extended channel fields; CPS tab refactor; removed unsupported scan-group / DTMF / FHSS switches.
- **v0.9.02 – v0.9.03** CPS link hardening (DTR/RTS, retries, non-blocking read, block throughput).

## Disclaimer

This tool and Chinese firmware are homemade by amateur radio enthusiasts for study and personal use only. Flashing carries risk; back up the full radio flash before proceeding. You are responsible for any damage caused by a mismatched base image, power loss, or incorrect operation. Observe your local radio regulations and transmit only on authorized frequencies.
