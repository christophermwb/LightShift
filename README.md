# LightShift

f.lux-style screen warming for **KDE Plasma 6.5+ on Wayland**, where System Settings
no longer offers custom times or a transition duration.

LightShift is a settings front-end, not a colour daemon. KWin still performs every
colour change through its own Wayland pipeline — correct per-output handling, HDR
awareness, no second process fighting for the gamma ramp. LightShift only writes the
configuration that KDE already reads and that nothing else exposes.

![LightShift](docs/screenshot.png)

*Custom times — a schedule KDE's own settings page cannot express. The marker shows
the current time partway through the evening ramp.*

## Why this exists

Plasma 6.5 moved Night Light's scheduling out of KWin into a separate component,
**KNightTime**. The settings did not disappear — they moved to `~/.config/knighttimerc`,
and no System Settings page exposes them. So the Night Light page offers only
*Always on*, *Always off*, and *Sunrise and sunset*, with a ramp length fixed to
civil twilight at your latitude (about 29 minutes at 40°N).

The setting that unlocks everything is `[General] Source=Times`. With it, you get
arbitrary start times and a transition duration of up to six hours.

Full details, and how each claim was verified on a live session, are in
[docs/FINDINGS.md](docs/FINDINGS.md).

### Note for anyone arriving from a "use gammastep/wlsunset/sunsetr" answer

Those cannot work on KWin. They bind `zwlr_gamma_control_manager_v1`, and KWin
advertises no gamma-control protocol at all. This is not a compatibility risk to test
around — there is nothing for them to bind to.

## What it does

- **Day and night temperature**, with a preview button for each (~15 s, then it returns).
- **Custom schedule** — choose when warming starts, when cooling starts, and how long the
  ramp takes, from 1 minute to 4 hours.
- **Sunrise/sunset schedule**, with automatic or manual coordinates.
- **A curve for the whole day**, tinted with the colour each temperature actually
  produces, with a marker for the current time. It redraws as you drag, so you see the
  effect of a change before you commit it.
- **Live readout** of what KWin currently has on screen.

Edits are staged. Nothing is written until you press Apply, and Revert restores what
was on disk.

## Requirements

Plasma 6.5 or newer on Wayland, and PySide6. On CachyOS/Arch everything is already
present in a standard Plasma install:

```bash
sudo pacman -S --needed pyside6 kirigami kirigami-addons breeze-icons
```

## Running

From the checkout, without installing anything:

```bash
./run.sh
```

## Installing

```bash
./install.sh
```

That puts a launcher in `~/.local/bin` and a desktop entry in
`~/.local/share/applications`, both pointing at the checkout. Afterwards
LightShift appears in the application launcher, or run `lightshift`.

There is no virtualenv and no `pip` step on purpose. PySide6 and Kirigami come
from your distribution's packages, and matching the system Qt version matters
here — a pip-installed PySide6 that disagrees with the system Qt will fail to
load the Kirigami QML modules. On Arch and derivatives `pip install --user`
would refuse anyway, since the system Python is marked externally managed
(PEP 668).

To uninstall, delete the two files the installer names.

## The settings it writes

| File | Group | Key | Meaning |
|------|-------|-----|---------|
| `kwinrc` | `NightColor` | `Active` | Master switch |
| | | `Mode` | `DarkLight` (scheduled) or `Constant` |
| | | `DayTemperature` | Kelvin |
| | | `NightTemperature` | Kelvin |
| `knighttimerc` | `General` | `Source` | `Location` or `Times` |
| | `Location` | `Automatic` | Geolocate, or use the coordinates below |
| | | `Latitude` / `Longitude` | |
| | `Times` | `SunsetStart` | When warming begins, `HH:MM:SS` |
| | | `SunriseStart` | When cooling begins, `HH:MM:SS` |
| | | `TransitionDuration` | Ramp length **in seconds** |

Both files are plain KDE config, so nothing here is irreversible — you can inspect or
undo any of it with `kwriteconfig6`, or by editing the files and running:

```bash
kwriteconfig6 --file knighttimerc --group General --key Source --notify Location
```

### Two things worth knowing if you script this yourself

**`--notify` is mandatory.** KWin and `knighttimed` both watch for the
`org.kde.kconfig.notify` D-Bus signal, not for file changes. A write without `--notify`
lands on disk and is completely ignored by the running session. `kwin --replace` or
`org.kde.KWin.reconfigure` will not substitute for it.

**Deleting a key does not restore the default.** The daemon keeps its cached value, so
the file and the live behaviour silently diverge. Always write the value you want.
LightShift never deletes keys for this reason.

## Layout

```
lightshift/
  config.py    read/write both config files
  bridge.py    live state over D-Bus; the KNightTime schedule
  curve.py     the day's temperature curve
  model.py     staged edits exposed to QML
  app.py       entry point
  qml/         Kirigami interface
docs/
  FINDINGS.md  how the platform actually behaves, and how that was verified
```

## Licence

MIT — see [LICENSE](LICENSE). Use it, change it, ship it; just keep the
copyright notice attached.

PySide6 and Kirigami are used under their LGPL terms and are not redistributed
here: LightShift imports them at runtime from your distribution's packages.

## Status

Written and tested against Plasma 6.7.4 / KWin 6.7.4 / Qt 6.11.2 on CachyOS.
The config schema was recovered from the shipped `.kcfg` and from `knighttimed`'s
symbols; KDE could rename these keys in a future release, in which case the
Findings document explains how to re-derive them.
