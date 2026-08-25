# LightShift — Platform Research

Empirically verified on **CachyOS · Plasma 6.7.4 · KWin 6.7.4 · Wayland · Qt 6.11.2** (2026-08-25).
Every claim below was tested on a live session, not read from documentation.

## Summary

KDE did not remove f.lux-style scheduling from Plasma. In 6.5 it was **moved out of KWin**
into a separate component, **KNightTime** (`knighttimed`), whose settings live in
`~/.config/knighttimerc`. No System Settings page exposes them. They work fine.

LightShift is a front-end for those settings plus KWin's remaining temperature settings.

## The two config files

### `~/.config/kwinrc` — what colour (owned by KWin)

Schema: `/usr/share/config.kcfg/nightlightsettings.kcfg`. The whole group is four keys:

| Key                | Type | Default   | Notes |
|--------------------|------|-----------|-------|
| `Active`           | bool | `false`   | Night Light master switch |
| `Mode`             | enum | `DarkLight` | `Constant` (0) or `DarkLight` (1) |
| `DayTemperature`   | int  | `6500`    | Kelvin |
| `NightTemperature` | int  | `4500`    | Kelvin |

`Mode=Constant` applies **`NightTemperature`**, verified by inversion: with
`Day=3500/Night=6500` target became 6500; with `Day=6500/Night=3500` target became 3500.

> The shipped `org.kde.KWin.NightLight.xml` documents `mode` as
> "0 - automatic, 1 - location, 2 - timings, 3 - constant". **That comment is stale.**
> The `.kcfg` enum is authoritative: `Constant=0`, `DarkLight=1`. Live readings confirm it.

### `~/.config/knighttimerc` — when (owned by `knighttimed`)

No `.kcfg` ships for this; the schema below was recovered from `KDarkLightSettings`
symbols in `/usr/lib/knighttimed` and confirmed by writing values and observing the
schedule change over D-Bus.

| Group       | Key                  | Type   | Notes |
|-------------|----------------------|--------|-------|
| `General`   | `Source`             | enum   | `Location` (default) or `Times` |
| `Location`  | `Automatic`          | bool   | Geolocate vs. manual coordinates |
| `Location`  | `Latitude`           | double | |
| `Location`  | `Longitude`          | double | |
| `Times`     | `SunriseStart`       | time   | `HH:MM:SS`, when the morning ramp begins |
| `Times`     | `SunsetStart`        | time   | `HH:MM:SS`, when the evening ramp begins |
| `Times`     | `TransitionDuration` | int    | **seconds** — 7200 = 2 hours |

**`Source=Times` is the key that unlocks everything.** Writing the `[Times]` group alone
changes nothing; the source must be switched. This is the single fact that makes
f.lux behaviour possible on Plasma 6.7.

## Verified working configuration

This produces "6500 K until 18:00, warm gradually over 2 hours to 3300 K, hold
overnight, warm back to 6500 K between 07:00 and 09:00":

```ini
# ~/.config/kwinrc
[NightColor]
Active=true
Mode=DarkLight
DayTemperature=6500
NightTemperature=3300

# ~/.config/knighttimerc
[General]
Source=Times

[Times]
SunriseStart=07:00:00
SunsetStart=18:00:00
TransitionDuration=7200
```

Resulting schedule read back from `org.kde.NightTime.Manager`:

```
morning: 07:00:00 → 09:00:00   (120.0 min)
evening: 18:00:00 → 20:00:00   (120.0 min)
```

Compare the location-derived default at roughly 40°N: a 28.6 minute evening ramp.
That duration is civil twilight at the configured latitude — not a setting, which is
why it appears fixed and uncontrollable.

## Writing config: `--notify` is mandatory

The KWin nightlight plugin and `knighttimed` both use `KConfigWatcher`, which reacts to
the `org.kde.kconfig.notify` D-Bus signal — **not** to file modification.

- `kwriteconfig6 --file kwinrc --group NightColor --key DayTemperature 4000` → written to
  disk, **completely ignored** by the running session.
- Same command with `--notify` → `targetTemperature` changes immediately and KWin eases
  `currentTemperature` to it over ~2 s.

Calling `org.kde.KWin.reconfigure` does **not** substitute for `--notify`; it did not
reload NightColor settings in testing.

### Deleting a key does not reset the daemon

Removing a key (or restoring a backup file) leaves the daemon holding its cached value.
Restoring a backed-up `knighttimerc` left `knighttimed` still serving the `Times`
schedule until `Source=Location` was written **explicitly with `--notify`**.

**Rule: LightShift always writes explicit values. It never deletes keys to restore a default.**

## Live state: `org.kde.KWin.NightLight`

`org.kde.KWin` at `/org/kde/KWin/NightLight`. All properties read-only, `emits-change`.

`currentTemperature`, `targetTemperature`, `enabled`, `running`, `available`,
`inhibited`, `daylight`, `mode`, and the four `previous/scheduledTransition*` values.

Methods: `preview(u)`, `stopPreview()`, `inhibit() → cookie`, `uninhibit(cookie)`.

**`preview()` behaviour, measured:** ramps to the target over ~2 s, holds ~13 s, ramps
back over ~2 s — 15 s total. Works even when `Active=false`. Good for a momentary
"what does 3300 K look like" button; unsuitable as a control mechanism.

## Schedule: `org.kde.NightTime.Manager`

`org.kde.NightTime` at `/org/kde/NightTime/Manager`. `Subscribe(a{sv}) → a{sv}` returns
`Cookie` (u) and `Schedule` `(sv)`. Type is `"dynamic"`, payload `a(xxxxx)`: 8 days of
`(noon, morning-start, morning-end, evening-start, evening-end)` as millisecond Unix
timestamps. A `Refreshed` signal follows changes. Call `Unsubscribe(cookie)` when done.

LightShift reads its curve from here rather than reimplementing solar math, so the
preview always matches what KDE will actually do.

## Ruled out

**wlsunset / gammastep / sunsetr / redshift cannot work on KWin.** Not a compatibility
risk — an impossibility. They bind `zwlr_gamma_control_manager_v1`; KWin advertises no
gamma-control protocol at all. Its colour interfaces are `wp_color_manager_v1`,
`frog_color_management_factory_v1`, `wp_color_representation_manager_v1`.

**`plasma-manager`'s NightColor keys are stale.** `EveningBeginFixed`, `MorningBeginFixed`,
`TransitionTime`, `LatitudeFixed`, `LongitudeFixed`, and modes `Automatic`/`Location`/`Times`
do not exist in KWin 6.7.4. Writing them to `kwinrc` is a silent no-op.
