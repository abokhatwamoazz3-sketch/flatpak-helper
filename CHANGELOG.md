# Changelog

## 0.1.0 (2026-12-28)

- `fph updates`: installed and new version for each pending update, user and
  system, apps and runtimes shown separately (flatpak/flatpak#3685).
- `fph args set/show/clear`: permanent launch options through a marked
  `.desktop` override in `~/.local/share/applications` (flatpak/flatpak#2913).
- `fph gl [--remove] [-y] [names]`: list NVIDIA GL runtimes as current or old
  against the running driver, remove old ones after confirmation
  (flatpak/flatpak#2718).
- `fph alias add/list/remove/all`: `~/.local/bin` wrappers for
  `flatpak run <app>` that refuse names already on PATH (flatpak/flatpak#4109).
- `fph doctor`: read-only summary.
