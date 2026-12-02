# GRAZ HBF Launcher (Beta)

A small desktop launcher for **GRAZ HBF**. It installs the game, updates it and starts it, on Windows and Linux.

- PySide6 / Qt Quick UI in the game's style: in-game stills, film grain, power flicker, the menu theme, DE/EN
- Installs and updates from **GitHub Releases** of one repository, and verifies every download with SHA-256
- Without a release it starts the local developer build (the `Tools/play_menu.sh` from a project checkout)
- It talks only to `api.github.com` and `github.com`, and collects no telemetry and no player data

## Run it (development)
```bash
python3 Launcher/graz_launcher.py          # or: Tools/launcher.sh
```
Needs Python ≥ 3.10 and PySide6 (`pip install -r Launcher/requirements.txt`; on Arch: `pyside6`).

## Build the executables
GitHub Actions (`.github/workflows/launcher.yml`) builds `GrazHbfLauncher-Win64.zip` and
`GrazHbfLauncher-Linux.tar.gz` with PyInstaller. It runs when you push a tag `launcher-v*`, or by hand from the Actions tab.
To build locally, run the PyInstaller command from that workflow inside `Launcher/`.

## Point it at your repository
Set `"github_repo": "owner/name"` in `launcher_config.json`. Players can also enter it under **Settings**.
The launcher reads the newest non-draft release, so pre-releases count. That is the beta channel.

### Release assets the launcher expects
| Asset | Content |
|---|---|
| `GrazHbf-<version>-Win64.zip` | packaged Windows build (folder containing `GrazHbf.exe`) |
| `GrazHbf-<version>-Linux.tar.gz` (or `.zip`) | packaged Linux build (folder containing `GrazHbf.sh`) |
| `SHA256SUMS.txt` | `sha256sum` output for the files above (strongly recommended) |

The release title and notes (Markdown) appear in the launcher's news panel. Only assets whose names start with
`GrazHbf-` count as game builds, so the launcher's own `GrazHbfLauncher-*` downloads are never picked up by mistake.
