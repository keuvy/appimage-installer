# AppImage Installer

GTK4 + libadwaita app that installs AppImage files as native Linux applications.

It can:

- Open or drag-and-drop an AppImage
- Read the bundled name, icon, comment, version, and categories without launching the file
- Install into `~/Applications` with a menu entry and icon
- List, search, recategorize, launch, and uninstall managed apps
- Check GitHub/zsync update information embedded in the AppImage
- Optionally wrap launches with bubblewrap (network and home access toggles)

## Requirements

Fedora:

```bash
sudo dnf install python3 python3-gobject gtk4 libadwaita 7zip bubblewrap
```

`7zip` is used to read SquashFS metadata. `bubblewrap` is only needed for sandboxing.

## Run from this repo

```bash
PYTHONPATH=src python3 -m appimage_installer
```

Or install the package:

```bash
pip install -e .
appimage-installer
```

## Tests

```bash
PYTHONPATH=src python3 -m unittest discover -s tests
```

## What install does

User-local only (no root):

- AppImage → `~/Applications/<id>.AppImage`
- Launcher → `~/.local/share/applications/<id>.desktop`
- Icon → `~/.local/share/icons/hicolor/...`
- Wrapper → `~/.local/share/io.github.keuvy.AppImageInstaller/wrappers/<id>.sh`

Only desktop files marked `X-AppImageInstaller-Managed=true` are listed or uninstalled.
