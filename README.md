# Mic Mute

Mic Mute is a local desktop utility for macOS and Windows that provides one global microphone shortcut, push-to-talk, and a visible microphone state. The core workflow does not record audio, upload data, require an account, install an audio driver, or use a hosted service.

## Features

- Global configurable shortcut; default: **Ctrl+Alt+M** (**Control+Option+M** on macOS).
- Toggle, push-to-talk, and hold-to-mute modes.
- Compact, square macOS menu-bar icon using SF Symbols: microphone for **LIVE**, crossed-out microphone for **MUTED**, and distinct **UNKNOWN** and **UNSUPPORTED** symbols. The exact status text appears at the top of the icon's menu.
- The macOS status item is owned by the system status bar and remains available while switching applications or workspaces without a floating overlay.
- Windows notification-area controls and a movable status indicator with distinct live, muted, unknown, and unsupported colors; dragging it does not toggle mute.
- Select multiple active input devices or exclude devices.
- Optional sound cues, restore-on-exit, and per-user start-at-login settings.
- Local JSON settings with device identifiers only; no audio or meeting content is stored.
- Periodic state reconciliation when another app, the OS, or hardware changes device state.
- Read-only CLI device discovery and status reporting.

## Platforms and audio behavior

### macOS

- Requires **macOS 14 or newer** for the packaged app.
- Uses Core Audio for device discovery and writable device controls.
- If the default input device has no writable Core Audio control, Mic Mute uses the built-in macOS sound-settings interface and restores the previous input level on unmute.
- Non-default devices without a writable Core Audio control are marked **unsupported**, never silently reported as muted.
- The status is integrated into the native macOS menu bar. The floating indicator and its settings checkbox are not used on macOS.
- Global shortcuts use native Carbon events and do not require the previous `pynput` accessibility permission. Start at login may require System Events automation permission.

### Windows

- Targets Windows 10 and 11 through active Core Audio capture endpoints and `pycaw`.
- Runs as a standard user; no administrator service or virtual audio driver is used.
- The Start at login setting writes only the current user's Run registry value.

Device-level mute and a meeting app's own mute button are different states. A meeting app may continue to display its own unmuted icon while the device is muted. If any selected device is live, unsupported, or unreadable, the aggregate status does not claim that all microphones are muted.

## Run from source

Requires Python 3.11 or newer.

```bash
cd microphone-mute
python3 -m venv .venv
.venv/bin/python -m pip install -e '.[dev]'       # macOS/Linux shell
# .venv\Scripts\python -m pip install -e '.[dev]' # Windows
```

Launch the desktop app:

```bash
.venv/bin/micmute
```

Read-only public CLI checks:

```bash
.venv/bin/micmute --list-devices
.venv/bin/micmute --list-devices --json
.venv/bin/micmute --status --json
.venv/bin/micmute --smoke-test
```

On first launch, the desktop app selects the controllable default microphone when one is available. If a saved microphone disconnects, the app falls back to the current controllable default. Open **Settings** to control additional devices or change the shortcut and mode.

## Download website

The static download site is in `website/`. macOS buttons point to the GitHub Release asset `Mic-Mute-0.1.0-macOS.dmg`; Windows has an explicit coming-soon state.

```bash
.venv/bin/python -m http.server 8765 --directory website
```

Open `http://localhost:8765/`.

### Publish the installer

The DMG is intentionally excluded from Git because it exceeds GitHub's 100 MB file limit. Upload `dist/Mic-Mute-0.1.0-macOS.dmg` as the `v0.1.0` GitHub Release asset before enabling public downloads.

### Deploy to Vercel

The root `vercel.json` serves `website/` as a static output directory and adds basic security headers. From the repository root, after signing in to Vercel:

```bash
npx vercel@latest link --yes
npx vercel@latest --prod --yes
```

A free `*.vercel.app` subdomain includes HTTPS and is suitable for the initial public site. A custom domain is optional and normally purchased separately. Configure that domain in the Vercel project after deployment.

## Tests

```bash
QT_QPA_PLATFORM=offscreen .venv/bin/python -m pytest -q  # headless macOS/Linux
# .venv\Scripts\python -m pytest -q                     # Windows
```

The suite covers controller safety, aggregate status, verified writes, push-to-talk and hold-to-mute transitions, external state changes, macOS and Windows adapter contracts, settings, Carbon and Windows hotkeys, stale-device fallback, login items, native menu-bar presentation and actions, CLI behavior, offscreen UI behavior, and website/download integrity. Platform fakes exercise Windows logic on non-Windows hosts; they are not a substitute for a physical Windows audio test.

## Build and package

Uses BeeWare Briefcase.

### macOS

```bash
.venv/bin/briefcase create --no-input
.venv/bin/briefcase build --no-input
.venv/bin/briefcase run --no-update -- --smoke-test
.venv/bin/briefcase package -p dmg --adhoc-sign --no-notarize --no-input
```

The ad-hoc DMG is for local testing only. Redistribution requires a Developer ID signature and Apple notarization:

```bash
.venv/bin/briefcase package -p dmg --identity "Developer ID Application: …" --no-input
```

### Windows

Run Briefcase on a Windows development machine to create and package the native app/MSIX target:

```powershell
.venv\Scripts\briefcase create windows --no-input
.venv\Scripts\briefcase build windows --no-input
.venv\Scripts\briefcase package windows --no-input
```

Sign the MSIX with a trusted code-signing certificate before distribution. Windows packaging and hardware behavior cannot be produced or verified on a macOS host.

## Verification status and limitations

- The macOS app and DMG can be built and launched locally.
- Real macOS device enumeration and a reversible default-microphone mute/unmute cycle are supported.
- Broad Bluetooth, USB, virtual-device, meeting-app, sleep/wake, and global-shortcut testing still requires a manual compatibility pass.
- Windows adapter behavior has automated contract tests but still requires execution on a physical Windows machine with real microphones.
- Dictation, Siri, meeting apps, hardware buttons, and drivers may change audio state independently. Mic Mute displays external changes but does not continuously force a device to remain muted.
