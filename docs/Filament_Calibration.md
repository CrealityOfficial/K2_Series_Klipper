# Automatic Filament Calibration (K2 series)

The K2 series toolhead contains strain-gauge pressure sensors behind the
nozzle (used by `prtouch_v3` for probing). The same sensors are used by the
firmware's dynamic pressure advance detection engine (`AUTO_APAX`), which
measures extrusion pressure synchronized with extruder steps and computes
the optimal `pressure_advance` value for the loaded filament.

The `[filament_calibrate]` module makes this available as an ad-hoc,
one-command calibration and saves the measured result as a named,
per-filament profile that survives restarts.

## Configuration

```
[filament_calibrate]
#profile_path:
#   Where calibration profiles are stored as JSON. The default is
#   <base_dir>/creality/userdata/config/filament_profiles.json.
#default_temp: 220
#   Nozzle temperature used when neither TEMP nor a known MATERIAL is given.
#temp_tolerance: 3
#   Allowed temperature undershoot when waiting for the nozzle to heat.
#prime_length: 15
#   Filament length (mm) purged before detection to prime the nozzle.
#prime_speed: 3
#   Priming speed in mm/s.
#retract_length: 0.5
#   Retraction (mm) performed after calibration.
#detect_timeout: 180
#   Maximum time (s) to wait for the detection result to be applied.
#run_type: 1
#   Default AUTO_APAX mode: 1 = extruder-only detection at the purge
#   position, 2 = detection with XYZE motion.
#prepare_gcode:
#   G-Code run after homing, before heating/purging. On the K2 this should
#   move the head over the waste chute (BOX_GO_TO_EXTRUDE_POS).
#finish_gcode:
#   G-Code run after calibration, e.g. a nozzle wipe (BOX_NOZZLE_CLEAN).
```

## Commands

### CALIBRATE_FILAMENT

`CALIBRATE_FILAMENT [NAME=<profile>] [MATERIAL=<PLA|PETG|ABS|...>]
[TEMP=<C>] [BED_TEMP=<C>] [RUN_TYPE=1|2] [CUT_CONT=<n>]
[PRIME_LENGTH=<mm>] [SAVE=1] [CLEAN=1] [COOLDOWN=0]`

Runs the full calibration sequence:

1. Homes the printer if needed and runs `prepare_gcode` (moves over the
   waste chute on the K2).
2. Heats the nozzle to `TEMP` (or a default for `MATERIAL`) and primes
   `PRIME_LENGTH` mm of filament.
3. Runs the strain-gauge based `AUTO_APAX` pressure advance detection and
   waits for the detected value to be applied.
4. Retracts, runs `finish_gcode` (nozzle wipe), and optionally turns the
   heaters off (`COOLDOWN=1`).
5. Saves the result (`SAVE=1`, the default) as profile `NAME` (default
   `<material>_<temp>`, e.g. `pla_220`).

Examples:

```
CALIBRATE_FILAMENT MATERIAL=PETG
CALIBRATE_FILAMENT NAME=sunlu_pla_black MATERIAL=PLA TEMP=215
CALIBRATE_FILAMENT NAME=test_run SAVE=0 COOLDOWN=1
```

The calibration must be started with filament loaded to the nozzle. It is
refused while a print is active.

### FILAMENT_PROFILE_APPLY

`FILAMENT_PROFILE_APPLY NAME=<profile> [SET_TEMP=0]`

Applies a saved profile's `pressure_advance` (and smooth time) via
`SET_PRESSURE_ADVANCE`. With `SET_TEMP=1` the profile's nozzle/bed
temperatures are also set. Typical use is in a print start macro or after
loading a known filament:

```
FILAMENT_PROFILE_APPLY NAME=sunlu_pla_black
```

### FILAMENT_PROFILE_LIST

Lists all saved profiles with their measured values.

### FILAMENT_PROFILE_DELETE

`FILAMENT_PROFILE_DELETE NAME=<profile>` removes a saved profile.

## Status

The module exposes `printer.filament_calibrate` with:

- `busy`: whether a calibration is currently running
- `last_result`: the most recent calibration result
- `profiles`: all saved profiles

so UIs and macros can display saved filament profiles, e.g.:

```
{% set pa = printer.filament_calibrate.profiles['pla_220'].pressure_advance %}
```
