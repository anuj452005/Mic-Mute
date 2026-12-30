<p align="center">
  <img src="website/assets/mic.svg" alt="Mic Mute icon" width="72" height="72">
</p>

<h1 align="center">Mic Mute</h1>

<p align="center">
  <strong>One key. Every app. Muted.</strong><br>
  Local-first microphone control for macOS and Windows.
</p>

<p align="center">
  <a href="https://microphone-mute.vercel.app/">Website</a> ·
  <a href="https://github.com/anuj452005/Mic-Mute/releases/download/v0.1.0/Mic-Mute-0.1.0-macOS.dmg">Download macOS</a> ·
  <a href="https://github.com/anuj452005/Mic-Mute/issues">Report an issue</a>
</p>

---

Mic Mute gives you one consistent microphone shortcut across meeting apps, browsers, voice chat, and games. A native menu-bar or tray indicator shows whether your microphone is live, muted, unknown, or unsupported.

The core workflow runs locally. It does **not** record audio, upload data, require an account, install an audio driver, or depend on a hosted service.

## Download

| Platform | Status | Download |
| --- | --- | --- |
| **macOS 14+** | Preview available | [Mic-Mute-0.1.0-macOS.dmg](https://github.com/anuj452005/Mic-Mute/releases/download/v0.1.0/Mic-Mute-0.1.0-macOS.dmg) |
| **Windows 10/11** | In development | Coming after packaging and physical-device verification |

> **Preview software:** The macOS build is ad-hoc signed and is not Apple notarized. macOS may display a security prompt. No unsigned or placeholder Windows installer is offered.

### Install on macOS

1. Open the downloaded DMG.
2. Drag **Mic Mute** to **Applications**.
3. Launch Mic Mute and look for the microphone icon in the menu bar.
4. Open **Settings** to choose microphones, change the shortcut, or select a mode.

## Features

- **Global shortcut** that works without bringing the meeting window to the front.
- **Toggle, push-to-talk, and hold-to-mute** modes.
- **Native macOS menu-bar status** using recognizable SF Symbols.
- **Windows tray and floating status** with distinct visual states.
- **Multiple microphone selection** and per-device exclusions.
- **Safe failure states** when a device is unreadable or unsupported—never a false “muted” confirmation.
- **Automatic default-device fallback** when the saved microphone disconnects.
- **External state reconciliation** when another app, the OS, or hardware changes the microphone.
- **Optional sound cues**, restore-on-exit, and per-user start-at-login settings.
- **Read-only CLI** for device discovery and status checks.

## Shortcuts

| Platform | Default shortcut |
| --- | --- |
| macOS | **Control + Option + M** |
| Windows | **Ctrl + Alt + M** |

| Mode | Press | Release |
| --- | --- | --- |
| **Toggle** | Switch between live and muted | No action |
| **Push to talk** | Open the microphone while held | Mute again |
| **Hold to mute** | Mute during an interruption | Return to live |

You can change both the shortcut and its mode in **Settings**.

## Platform notes

### macOS

- Requires **macOS 14 or newer** for the packaged app.
- Uses Core Audio for device discovery and writable device controls.
- Falls back to the built-in sound-settings interface for the default microphone when Core Audio controls are unavailable.
- Uses native Carbon global shortcuts; the previous `pynput` accessibility permission is not required.
- Uses a compact native `NSStatusItem` instead of a floating overlay.
- Start at login may require System Events automation permission.

### Windows

- Targets Windows 10 and 11 through active Core Audio capture endpoints and `pycaw`.
- Runs as a standard user—no administrator service or virtual audio driver.
- Uses `pynput` for global keyboard shortcuts.
- Start at login writes only the current user's Run registry value.
- Adapter contracts have automated tests, but a physical Windows application and hardware verification are still pending.

> Device-level mute and a meeting app's internal mute button are different. A meeting app may continue to show its own unmuted icon while the device is muted.

## Privacy

Mic Mute is designed to work without collecting your work or audio:

- No audio recording in the core workflow.
- No cloud account or telemetry.
- No meeting content or browsing history collection.
- No custom audio driver.
- Shortcut and device preferences stay in a local JSON settings file.
- Device discovery and status commands are read-only.

## Run from source

Requires **Python 3.11+**.

```bash
git clone https://github.com/anuj452005/Mic-Mute.git
cd Mic-Mute
python3 -m venv .venv
.venv/bin/python -m pip install -e '.[dev]'
.venv/bin/micmute
```

On Windows, use `.venv\Scripts\python` and `.venv\Scripts\micmute`.

Useful read-only commands:

```bash
.venv/bin/micmute --list-devices
.venv/bin/micmute --list-devices --json
.venv/bin/micmute --status --json
.venv/bin/micmute --smoke-test
```

## Tests

```bash
QT_QPA_PLATFORM=offscreen .venv/bin/python -m pytest -q
node --check website/script.js
```

Current local suite: **94 tests**.

Coverage includes controller safety, verified mute writes, state transitions, external changes, macOS and Windows audio adapters, Carbon and Windows hotkeys, settings, login items, native menu-bar behavior, CLI behavior, offscreen UI behavior, and website/download integrity.

Platform fakes exercise Windows logic on other hosts; they do not replace testing with physical Windows audio devices.

## Project structure

```text
src/micmute/
├── app.py                 # Public CLI and desktop entry point
├── controller.py          # Verified mute behavior and aggregate state
├── audio/                 # macOS and Windows audio adapters
├── hotkeys.py             # Shortcut parsing and Windows listener
├── hotkeys_macos.py       # Native Carbon shortcut listener
├── status_macos.py        # Native menu-bar status item
├── settings.py            # Local settings persistence
├── autostart.py           # Per-user login items
└── ui.py                  # Shared desktop UI and lifecycle

tests/                     # Automated behavior and integration tests
website/                   # Static download website
vercel.json                # Static Vercel output and security headers
```

## Build packages

Uses [BeeWare Briefcase](https://briefcase.readthedocs.io/).

### macOS app and DMG

```bash
.venv/bin/briefcase create --no-input
.venv/bin/briefcase build --no-input
.venv/bin/briefcase run --no-update -- --smoke-test
.venv/bin/briefcase package -p dmg --adhoc-sign --no-notarize --no-input
```

The ad-hoc DMG is for local testing. Redistribution requires a Developer ID signature and Apple notarization:

```bash
.venv/bin/briefcase package -p dmg --identity "Developer ID Application: …" --no-input
```

### Windows app and MSIX

Run on a Windows development machine:

```powershell
.venv\Scripts\briefcase create windows --no-input
.venv\Scripts\briefcase build windows --no-input
.venv\Scripts\briefcase package windows --no-input
```

Sign the MSIX with a trusted code-signing certificate before distribution.

## Website

The production site is [microphone-mute.vercel.app](https://microphone-mute.vercel.app/) and includes a six-second 1080p/30 fps product preview built from macOS interface imagery, with accessible playback controls and a reduced-motion fallback.

Preview the static site locally:

```bash
.venv/bin/python -m http.server 8765 --directory website
```

Then open `http://localhost:8765/`.

Deploy the current site to Vercel:

```bash
npx vercel@latest --prod --yes
```

The root `vercel.json` explicitly selects a static deployment, serves `website/`, and adds basic security headers. Automatic GitHub deployment requires authorizing the Vercel GitHub App for this repository; manual CLI deployment does not.

## Release notes

Installers are distributed through **GitHub Releases**, not committed to Git. The DMG exceeds GitHub's 100 MB file limit for ordinary repository files.

For a new release:

1. Build and verify the platform installer.
2. Create a new Git tag and GitHub Release.
3. Upload the installer as a release asset.
4. Update the website's download links.
5. Deploy the website and verify every public download URL.

## Current limitations

- The macOS app remains an early, ad-hoc-signed preview.
- Broad USB, Bluetooth, virtual-device, meeting-app, and sleep/wake testing needs a manual compatibility pass.
- Physical keyboard testing is still required on macOS and Windows.
- Windows packaging and physical-device verification are not complete.
- Dictation, Siri, meeting apps, hardware buttons, and drivers may change audio state independently. Mic Mute displays those changes but does not continuously force a device to remain muted.

## License

Proprietary. See the package metadata in `pyproject.toml`.
