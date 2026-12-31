# Unreleased

- Security: helper processes no longer import Python modules from the current
  directory. Starting LinuxShare inside a folder with a planted `uuid.py` or
  `gi/` ran that file as you. Login autostart now uses the installed launcher.
- Security: TURN relay credentials are sent only after the host approves the
  guest. A rejected guest used to keep working relay credentials for an hour.
- Security: two addresses could lock everyone out of the calls server by opening
  WebSockets, and one IPv6 subscriber could fill the rate-limit table. Limits now
  apply per IPv4 address or IPv6 /64, and live calls have their own.
- Calls server: read the proxy's own `X-Forwarded-For` line when there are
  several; refuse the published example secrets and a reused secret; answer 400
  instead of 500 to an unknown charset; send opener and resource policy headers.
- Calls page: a guest can no longer replace the host's preview with their video.
- Deployment: stricter systemd sandbox; the TURN example blocks IPv4-mapped,
  NAT64, 6to4 and other internal ranges and names the coturn version to use.
- `install.sh` installs the audited dependency versions, not the newest ones.
- Ignore an empty or relative `XDG_CONFIG_HOME`; add timeouts to helper tools.
- CI: pin actions to commits and run ShellCheck.
- Security: require aiohttp 3.14.4 for the calls server. 3.14.3 has 17
  published advisories (PYSEC-2026-4365 to -4400); redeploy existing servers.
- Calls server: rate-limit per client behind a reverse proxy (`--behind-proxy`,
  enabled in the supplied systemd unit). Previously every visitor shared one
  bucket, so a single client could lock everyone out.
- Virtual camera: cap output at 1080p by default (`--max-height`, `0` = native)
  and always emit even frame sizes, which odd-sized X11 windows could break.
- CLI: add `--window ID` for X11 window capture, matching the GUI.
- Remove the unused `sudo -n modprobe` helpers; module loading stays manual.
- Capture and call helpers now stop if their parent lifeline breaks with an error.
- Remove a stray `.abacus.donotdelete` tool file from the repository.
- Docs: README, CLI guide, man page and deployment guide cover the new
  options; repository links point to `whySh1n/lss`.

# Changes in 0.2.0

- Add one-to-one browser-link calls with screen sharing and two-way voice.
- Add host approval, expiring single-use invitations, role-scoped tokens,
  end-call revocation, disconnect leases and media cleanup.
- Add HTTPS/TURN deployment templates and a loopback-only demonstration launcher.
- Add protocol/security tests and real Chromium WebRTC tests using synthetic media.
- Keep existing virtual-camera mode available separately.

# Changes in 0.1.1

- Implement Wayland ScreenCast consent, authorized PipeWire FD transfer and cancellation.
- Capture explicit X11 window IDs; reject missing sources and invalid devices/FPS.
- Drain bounded diagnostics, supervise capture children and stop on close or parent exit.
- Recover GUI capture state after backend failures; keep kernel modules administrator-managed.
- Validate and atomically save settings; isolate the optional GTK3 tray from GTK4.
- Correct dependency checks and packaging; add a user-local installer and CI.

# Changelog

All notable changes to this project are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

## [0.1.0] - 2026-08-19

### Added
- CLI tool `linuxshare-cli`:
  - Auto-detection of X11 vs Wayland via `$XDG_SESSION_TYPE`.
  - X11 capture with `ffmpeg -f x11grab`.
  - Wayland capture via `xdg-desktop-portal` + PipeWire (GStreamer pipeline).
  - Automatic `v4l2loopback` load/unload with graceful fallback messaging.
  - Flags: `--display`, `--device`, `--fps`, `--list-displays`, `--check`,
    `--version`, `--verbose`.
  - Dependency checker with distro-specific install hints.
  - Clean SIGINT/SIGTERM shutdown.
- GTK4 GUI `linuxshare-gui`:
  - Monitor picker with selectable cards.
  - X11 window list (Wayland uses the portal picker).
  - Start/stop control and status bar.
  - System tray icon (AppIndicator with graceful fallback).
  - Settings dialog (FPS, device, autostart) saved to
    `~/.config/linuxshare/config.json`.
  - About dialog.
- Packaging: Arch `PKGBUILD`, Debian packaging files.
- Documentation: README, install/usage/troubleshooting guides, man page.
- Desktop entry and SVG icon.
- Unit tests and GitHub Actions CI (tests + lint).

[Unreleased]: https://github.com/whySh1n/lss/compare/v0.1.0...HEAD
[0.1.0]: https://github.com/whySh1n/lss/releases/tag/v0.1.0
