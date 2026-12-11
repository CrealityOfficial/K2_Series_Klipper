# K2 Pro error codes — what they actually mean

Built by reading the firmware source in this repo (Creality's `K2_Series_Klipper`, latest commit `bc0a5207`, Oct 2025), plus strings pulled out of the compiled `.so` modules Creality ships without source.

## How to read the number on the screen

In the firmware every error is raised as `{"code":"keyNNN", "msg":"..."}`. The screen / Creality Cloud shows it as:

**letter prefix + (2000 + NNN)**

So `TE2509` = firmware `key509`, `FR2849` = `key849`, `CB2565` = `key565`. Creality's own published tables confirm this mapping.

| Prefix | Module |
|---|---|
| `T` | Toolhead (E = extruder/nozzle, F = fan, R = filament sensor, C = cutter) |
| `C` | Controller (X/Y/Z axes, B = bed, T = chamber sensor, P = chamber heater/PTC, M = motor, A = belt tensioner, L = leveling) |
| `B` | Board (M = MCU, S = system/SOC) |
| `F` | CFS (R = feed/retract, S = system, B = buffer, O = odometer/flow, H = humidity, M = motor) |
| `X` | Linux/AP side (network, USB, files) |
| `A` | AI camera / lidar |

Codes starting `0xxx` (e.g. `CM0115`, `AC0101`) are prompts/notices from the screen and AI software, not from this firmware, so they're in the "not in this source" section at the end.

**How the descriptions show up:** the firmware on this branch leaves every error message exactly as Creality sends it, and prints the description as an extra console line straight after it, e.g. `// TE2564 (key564): Nozzle not heating at the expected rate...`

**`x` in a screen code** means the code exists in firmware but I haven't confirmed which letter prefix the screen puts in front of it; the number is what matters.

**Legend for the Source column:** `src` = read in Python source · `bin` = found in a compiled module · `CR` = meaning only from Creality's published table (the code that raises it isn't in this repo).

---

## Temperatures & heaters

| Screen | Key | What it means | Source |
|---|---|---|---|
| TE2509 | 509 | Nozzle thermistor reads below 0 °C, which in practice means it's **open circuit / unplugged / broken wire**. Heaters are switched off. | src `mcu.py` |
| CB2510 | 510 | Bed thermistor reads below 0 °C, so it's **open circuit**. | src `mcu.py` |
| CT2511 | 511 | Chamber temperature sensor **open circuit**. | src `mcu.py` |
| BM2512 | 512 | Mainboard (MCU) temperature sensor **open circuit / out of range**. | src `mcu.py` |
| TE2515 | 515 | Nozzle thermistor reads above 500 °C, so it's **shorted**. | src `mcu.py` |
| CB2516 | 516 | Bed thermistor reads above 500 °C, so it's **shorted**. | src `mcu.py` |
| CT2517 | 517 | Chamber sensor **shorted** (>500 °C). | src `mcu.py` |
| x2518 | 518 | Mainboard temp sensor **shorted** (>500 °C). | src `mcu.py` |
| CP2519 | 519 | Chamber heater (PTC) fan reads 0 RPM, so the PTC heater has been shut off to stop it cooking itself. | src `heaters.py` |
| CP2559 | 559 | **Chamber heater not heating at the expected rate.** | src `verify_heater.py` |
| TE2564 | 564 | **Nozzle not heating at the expected rate.** Usually a loose heater cartridge or thermistor, a draft or missing sock, or a failing heater. All heaters are turned off and the printer shuts down. | src `verify_heater.py` |
| CB2565 | 565 | **Bed not heating at the expected rate.** Same check as above, for the bed. | src `verify_heater.py` |
| x2558 | 558 | Some *other* heater not heating at the expected rate (fallback when it isn't nozzle/bed/chamber). | src `verify_heater.py` |
| x2111 | 111 | Tried to extrude below the minimum temperature (`min_extrude_temp`, ~170 °C). | src `toolhead.py` |
| x2340 | 340 | Requested heater temperature is outside the allowed min/max. | src `heaters.py` |
| x2339 | 339 | Requested temperature for a temperature-controlled fan is out of range. | src `temperature_fan.py` |
| x2092 | 92 | MCU reported "ADC out of range": a temperature reading went outside its safety window (generic form of 509–512). | src `mcu.py` |

## Communication / mainboard

| Screen | Key | What it means | Source |
|---|---|---|---|
| x2000 | 0 | **Couldn't connect to an MCU at startup.** Catch-all; the real cause is in the text after it. | src `klippy.py` |
| x2001 | 1 | **Generic shutdown**: any shutdown that didn't come with its own code. Read the attached text. | src `klippy.py` |
| x2560 | 560 | **Lost communication with the main MCU** (mainboard). | src `mcu.py` |
| x2561 | 561 | **Lost communication with the nozzle MCU** (toolhead board). Check the toolhead cable. | src `mcu.py` |
| x2562 | 562 | Lost communication with the leveling MCU. | src `mcu.py` |
| x2563 | 563 | Lost communication with the host-side "rpi" MCU process. | src `mcu.py` |
| x2090 | 90 | MCU shutdown: **"Timer too close"**. The host couldn't keep up with the MCU, usually from overload or a bad USB/serial link. | src `mcu.py` |
| x2091 | 91 | MCU shutdown: "Missed scheduling of next event". Same family as 90. | src `mcu.py` |
| x2093 | 93 | MCU shutdown: "Rescheduled timer in the past". | src `mcu.py` |
| x2094 | 94 | MCU shutdown: "Command request". | src `mcu.py` |
| x2353 | 353 | MCU shutdown: "Stepper too far in past". Motion timing lost. | src `mcu.py` |
| x2354 | 354 | MCU shutdown: a digital output was on longer than its max allowed duration (safety watchdog on heaters etc.). | src `mcu.py` |
| x2355 | 355 | MCU shutdown: missed scheduling of next digital out event. (Creality's site lists "Error 2355" as extruder communication abnormal.) | src `mcu.py` |
| x2356 | 356 | MCU shutdown: update_digital_out not valid with active queue. | src `mcu.py` |
| x2294 | 294 | Timed out waiting for a response from an MCU (also used for extruder board retries). | src `mcu.py` |
| x2295 | 295 | Tried to restart an MCU and it failed. | src `mcu.py` |
| x2296 | 296 | A control board is still running an older config than `printer.cfg` (config CRC mismatch). Klipper restarts the board automatically; if it keeps happening, power-cycle. **No re-flash needed.** | src `mcu.py` |
| x2299 | 299 | Unable to configure an MCU. | src `mcu.py` |
| x2300 | 300 | MCU reported an error during config. | src `mcu.py` |
| x2301 | 301 | Automatic reset of an MCU failed. | src `mcu.py` |
| x2302 | 302 | A control board reported too few move slots for this config (board firmware build limit). Restart; if it persists, report it to Creality. | src `mcu.py` |
| x2570 | 570 | Couldn't write to a TMC stepper driver over UART. Driver comms problem. | src `tmc_uart.py` |
| x2505 | 505 | **TMC stepper driver reported a fault** (over-temp, short to ground, open load, or a driver reset). The message names which stepper. | src `tmc.py` |

## Motion, homing & range

| Screen | Key | What it means | Source |
|---|---|---|---|
| CX2585 | 585 | **Move out of range on X**: a move asked to go past the X limits. Usually a slicer/bed-size mismatch or a bad G-code file. | src `toolhead.py` |
| CY2586 | 586 | Move out of range on **Y**. | src `toolhead.py` |
| CZ2587 | 587 | Move out of range on **Z**. | src `toolhead.py`, `gcode_move.py` |
| x2243 | 243 | Move out of range (generic, used when the axis can't be identified). | src `toolhead.py` |
| x2020 | 20 | Error during a homing move. | src `homing.py` |
| x2021 | 21 | Communication timeout during homing. | src `homing.py` |
| x2022 | 22 | **No trigger after full movement**: the axis travelled its full length and the endstop/sensor never fired. | src `homing.py` |
| x2023 | 23 | Endstop still triggered after retracting away from it (stuck switch / sensor). | src `homing.py` |
| x2004 | 4 | Homing aborted because the printer shut down. | src `homing.py` |
| x2005 | 5 | Probing aborted because the printer shut down. | src `homing.py` |
| x2096 | 96 | Must home before probing. | src `probe.py` |
| CX2573 | 573 | X homing abnormal, limit not triggered. | CR |
| CY2577 | 577 | Y homing abnormal. | CR |
| CZ2581 | 581 | Z homing abnormal. | CR |
| CZ2588 | 588 | Z offset exceeds limit. | CR |

## Bed leveling / Z probe (strain-gauge "PRTouch")

| Screen | Key | What it means | Source |
|---|---|---|---|
| x2501 | 501 | Bed mesh check failed: **bed shape has changed a lot** since the mesh, so it won't print. | src `prtouch.py` |
| x2502 | 502 | Couldn't get Z stepper status while probing. | src `prtouch.py` |
| x2503 | 503 | Two meanings in the code: **can't read the Z-touch (pressure sensor) data**, or **Z motor lost steps during G29** (restart and retry). | src `hx711s.py`, `prtouch.py` |
| x2504 | 504 | Two meanings: **bed mesh data invalid**, or **Z homing failed**. Put the printer on a stable surface and don't touch the bed while it homes. | src `prtouch.py` |
| x2555 | 555 | Bed mesh min/max points too close together (bed test command). | bin `prtouch_v1` |
| TE2761–CZ2768 | 761–768 | Nozzle pressure-sensor leveling (PRTouch v3) errors. Code only ships compiled. The binary holds exactly 7 codes (761–766, 768) and 7 named errors: G28 Z detection timeout, sync-pin test failed, region-G29 file read failure, pressure channel not sensed, tilt too large / `horizontal_move_z` too small, need to re-home XYZ, and G28 accuracy check failed. Creality publishes **TE2761 = nozzle leveling sensor failure**, **TE2762 = nozzle leveling sensor issue**, **CZ2768 = Z homing interference** (something touched the bed/nozzle while homing). I can't pin the rest one-to-one without disassembling. | bin + CR |
| x2520–x2533 | 520–533 | Same idea for the older PRTouch v1/v2 modules (compiled only, messages not recoverable). Probably not used on the K2 Pro. | bin |
| x2357 | 357 | (Chinese message) **Optical Z switch state abnormal, or the bed is tilted too much** during Z alignment. | src `z_align.py` |
| x2351 | 351 | Z-align: Z-down timed out. | src `z_align.py` |
| x2352 | 352 | Z-align: too many retries, bed couldn't be brought level within tolerance. | src `z_align.py` |
| x2349 | 349 | Z-tilt retries aborted because the error is getting *worse*. | src `z_tilt.py` |
| x2350 | 350 | Z-tilt: too many retries. | src `z_tilt.py` |
| x2348 | 348 | Z-tilt: error while moving the Z steppers. | src `z_tilt.py` |
| x2043 | 43 | Bed mesh min/max points too close together. | src `bed_mesh.py` |
| x2015 | 15 | `horizontal_move_z` is less than the probe's z_offset. | src `probe.py` |

## Belt auto-tensioner (CA)

Odd and even codes are the same error on the two belt tensioners (one per belt). Creality only publishes the CA prefix for 2710/2711, so the others are marked `x`.

| Screen | Key | What it means | Source |
|---|---|---|---|
| x2712 / 2713 | 712/713 | **Lost RS-485 communication with the belt tensioner module.** | src `belt_mdl.py` |
| x2714 / 2715 | 714/715 | Belt tensioner **strain gauge not calibrated / reading invalid**. | src `belt_mdl.py` |
| x2716 / 2717 | 716/717 | **Abnormal belt tension**: reading out of the acceptable range. | src `belt_mdl.py` |
| x2718 / 2719 | 718/719 | **Belt tensioning timed out**: couldn't reach target tension. | src `belt_mdl.py` |
| x2720 / 2721 | 720/721 | Strain gauge calibration value is zero. | src `belt_mdl.py` |
| CA2710 / 2711 | 710/711 | Belt tension module abnormal / auto-tension failure. | CR |

## Servo motors (CM) & cutter

| Screen | Key | What it means | Source |
|---|---|---|---|
| CM2798 | 798 | **Couldn't connect to a step-servo motor** after max retries. | bin `motor_control` |
| x2799 | 799 | Motor control: failed to set initial IO pin state. | bin |
| x2800 | 800 | Motor control: failed to restore IO pin state. | bin |
| x2801 | 801 | Failed to set Z motor stall-detection mode. | bin |
| x2802 | 802 | Failed to set extruder motor stall-detection mode. | bin |
| x2803 | 803 | Failed to write a motor parameter after max retries. | bin |
| CM2781–2797 | 781–797 | Servo motor fault codes, read from the motor's own error register. The binary carries these fault names: peak over-current, continuous over-current, hardware over-current, supply voltage too low, phase not connected, phase resistance mismatch, value abnormal, unstable, encoder read error, encoder jump, position tracking error too large, position command jump, position feedback over limit, speed over limit, MCU overheating, communication error, other. Creality publishes **2781 = speed limit exceeded**, **2782 = hardware fault**, **2783 = obstacle hit (tracking error)**, **2790 = motor identification error**. | bin + CR |
| TC2854 | 854 | **Filament still present when the cutter fired** (cutter calibration). | bin |
| TC2855 | 855 | **Cutter position error** (cutter calibration failed). | bin |
| TC2856 / x2866 | 856/866 | **No cutter detected**: cutter jammed or missing. | bin |
| TC2841 | 841 | Cutter sensor not triggered / **cutter didn't spring back** (jammed). | bin `box` |

## CFS (multi-material box, F)

| Screen | Key | What it means | Source |
|---|---|---|---|
| FS2831 | 831 | **CFS RS-485 communication timeout**: box not talking to the printer. | bin `box` |
| FR2832 | 832 | Retract problem, filament or spool jam. | CR |
| FR2833 | 833 | Feed problem, filament or spool jam. | CR |
| FS2834 | 834 | Bad parameters sent to the CFS (system error). | bin |
| FR2835 | 835 | **Feed error: stuck at the CFS outlet/connector.** | bin |
| FR2836 | 836 | **Feed error: blockage between the hub/connector and the toolhead filament sensor** (check the PTFE run). | bin |
| FO2837 | 837 | **Feed error: blockage between the filament sensor and the extruder gears.** | bin |
| FO2838 | 838 | Filament got through the connectors but **isn't extruding**. | bin |
| FR2839 | 839 | **No filament** at the box's feed position: spool ran out. | bin |
| FS2840 | 840 | CFS was in the wrong state for the command (command not supported right now). | bin |
| FS2843 | 843 | **RFID read error** on the spool tag. | bin |
| FB2844 | 844 | **Pneumatic/PTFE coupler abnormal**: tube may have popped out. | bin |
| FO2845 | 845 | **Nozzle is blocked** (clog). | bin |
| FB2846 | 846 | **Printing with no filament**: the CFS feeds slower than the extruder pulls (buffer signal abnormal). | bin |
| FB2847 | 847 | **Printing with no filament**: filament is tangled on the spool. | bin |
| FR2848 | 848 | **Filament may have snapped** at the connectors. | bin |
| FR2849 | 849 | **Retract error**: filament wouldn't come back out of the connector/hub. | bin |
| FR2850 | 850 | Retract error: **more than one filament detected in the hub**. | bin |
| FR2851 | 851 | Retract error: retracted but the buffer "empty" limit never triggered. | bin |
| TR2852 | 852 | **Toolhead filament sensor and CFS sensors disagree**, e.g. a broken strand or an external spool still loaded. | bin |
| FH2853 | 853 | **Humidity / temperature sensor fault** in the CFS. | bin |
| FM2857 | 857 | **CFS feed motor overloaded.** | bin |
| FS2858 | 858 | CFS **EEPROM error**. | bin |
| FO2859 | 859 | **Measuring wheel (odometer) error**. | bin |
| FB2860 | 860 | **Buffer error**. | bin |
| FS2861 | 861 | **Left RFID reader board error**. | bin |
| FS2862 | 862 | **Right RFID reader board error**. | bin |
| TR2863 | 863 | Retract "succeeded" but the **toolhead filament sensor still sees filament**, so a piece probably snapped off inside the extruder. | bin |
| FB2864 | 864 | Feed error: fed but the buffer "full" limit never triggered. | bin |
| x2865 | 865 | Retract error: failed to exit connectors (second variant of 849). | bin |
| — | 842 | Not present in this build. | — |

## Print job / files / G-code

| Screen | Key | What it means | Source |
|---|---|---|---|
| XD2571 / x2572 | 571/572 | **Print file is corrupted**: not valid UTF-8 text. Re-slice / re-upload. | src `virtual_sdcard.py` |
| x2121 | 121 | Unable to open the print file. | src `virtual_sdcard.py` |
| x2016 | 16 | Resume pressed but the print isn't paused. | src `pause_resume.py` |
| x2211 | 211 | Pause pressed but the print is already paused. | src `pause_resume.py` |
| x2112 | 112 | Move exceeds max extrusion cross-section. Usually a slicer setting (line width/flow) is too high. | src `toolhead.py` |
| x2113 | 113 | Extruder not configured. | src `extruder.py` |
| x2061 | 61 | **Unknown G-code command** in the file or console. | src `gcode.py` |
| x2060 | 60 | Internal error while running a command. | src `gcode.py` |
| x2513 / 2514 | 513/514 | Malformed G-code command / arguments. | src `gcode.py` |
| x2272 / 2273 | 272/273 | Invalid speed in a move / unable to parse a move. | src `gcode_move.py` |
| x2171 | 171 | Couldn't parse a G-code parameter value. | src `gcode.py` |
| x2251 | 251 | G-code command missing a required parameter. | src `gcode.py` |
| x2069 | 69 | Invalid value for a G-code parameter. | src `gcode.py` |
| x2070 | 70 | **Emergency stop** (M112). | src `gcode.py` |
| x2072 | 72 | Printer not ready (still starting or in error state). | src `gcode.py` |
| x2003 | 3 | Printer not ready, Klipper host still connecting. Wait and retry. | src `klippy.py` |
| x2172 | 172 | A macro called itself recursively. | src `gcode_macro.py` |
| x2164 / 2165 | 164/165 | Error loading / evaluating a G-code macro template. | src `gcode_macro.py` |
| x2170 | 170 | Shutdown requested by a macro (`action_emergency_stop`). | src `gcode_macro.py` |
| x2007 | 7 | PID calibration interrupted. | src `pid_calibrate.py` |

## Status notifications (not errors)

These are progress reports the firmware sends to the screen and cloud. They're never shown as faults.

| Key | Meaning |
|---|---|
| 601 | Print paused |
| 602 | Print resumed |
| 603 | Print cancelled |
| 608 | Print ended (finished, cancelled or errored): tells the camera to stop; carries the print ID |
| 609 | AI camera image report |
| 701 | Print job summary/history record |

## Codes Creality lists that aren't raised by this source

These come from the screen UI, the AI camera service, or closed parts of the firmware: `CM0115` power-loss recovery found an unfinished job · `TR0116` filament runout · `TF0501` heat-break fan too slow · `TF0526` part-cooling fan too slow · `BM0110/0111/0112` mainboard / nozzle / bed connection abnormal · `BS0508` storage nearly full · `FR0121/0122` CFS vs external spool conflict · `FO0528` dry printing · `CA0120` belt tension abnormal · `CL2536` leveling sensor hardware failure · `XS2000/2001/2060/2093/3000-3002` system error, restart · `AC01xx/05xx` AI camera detections (spaghetti, foreign object, missing plate, PA/flow calibration).

## Appendix: config & developer errors

These fire when `printer.cfg` or a macro is wrong, or for hardware the K2 Pro doesn't use. You'd normally only see them after editing config. Message is the firmware's own text (`%s` = filled in at runtime).

| Screen | Key | Firmware message | Where |
|---|---|---|---|
| x2009 | 9 | Invalid adxl345 axes_map parameter | `klippy/extras/adxl345.py:322` |
| x2024 | 24 | Unsupported shaper type: %s | `klippy/extras/input_shaper.py:19` |
| x2025 | 25 | Failed to configure shaper(s) %s with given parameters | `klippy/extras/input_shaper.py:147` |
| x2026 | 26 | duplicate value | `klippy/extras/adc_temperature.py:57` |
| x2027 | 27 | need at least two samples | `klippy/extras/adc_temperature.py:67` |
| x2028 | 28 | adc_temperature %s in heater %s | `klippy/extras/adc_temperature.py:105` |
| x2031 | 31 | Unknown stepper %s | `klippy/extras/force_move.py:57` |
| x2040 | 40 | multi_pin %s not configured | `klippy/extras/multi_pin.py:24` |
| x2055 | 55 | Invalid NAME parameter | `klippy/extras/resonance_tester.py:251` |
| x2056 | 56 | accelerometer '%s' measured no data | `klippy/extras/resonance_tester.py:205` |
| x2057 | 57 | gcode command %s already registered | `klippy/gcode.py:141` |
| x2058 | 58 | mux command %s %s %s may have only one key (%s) | `klippy/gcode.py:159` |
| x2059 | 59 | mux command %s %s %s already registered (%s) | `klippy/gcode.py:163` |
| x2064 | 64 | Invalid adxl345 NAME parameter | `klippy/extras/adxl345.py:225` |
| x2065 | 65 | Failed to set ADXL345 register [0x%x] to 0x%x: got 0x%x. This is generally indicative of connection problems (e.g. faulty wiring) or a faulty adxl345 chip. | `klippy/extras/adxl345.py:374` |
| x2066 | 66 | One or more of these steppers are unknown: %s (valid steppers are: %s) | `klippy/extras/controller_fan.py:40` |
| x2067 | 67 | One or more of these steppers are unknown: %s | `klippy/extras/homing_heaters.py:40` |
| x2068 | 68 | One or more of these heaters are unknown: %s | `klippy/extras/homing_heaters.py:31` |
| x2073 | 73 | Invalid M204 command | `klippy/toolhead.py:772` |
| x2075 | 75 | Unable to infer homing_positive_dir in section '%s' | `klippy/stepper.py:356` |
| x2076 | 76 | Pinter rail %s shared endstop pin %s must specify the same pullup/invert settings | `klippy/stepper.py:418` |
| x2098 | 98 | Need at least %d probe points for %s | `klippy/extras/probe.py:414` |
| x2115 | 115 | Unknown value '%s' in enumeration '%s' | `klippy/msgproto.py:91` |
| x2116 | 116 | Invalid output format for '%s' | `klippy/msgproto.py:152` |
| x2117 | 117 | Extra data at end of message | `klippy/msgproto.py:289` |
| x2118 | 118 | Unable to query adxl345 fifo | `klippy/extras/adxl345.py:425` |
| x2119 | 119 | Invalid adxl345 id (got %x vs %x).This is generally indicative of connection problems(e.g. faulty wiring) or a faulty adxl345 chip. | `klippy/extras/adxl345.py:458` |
| x2122 | 122 | Unknown config object '%s' | `klippy/klippy.py:93` |
| x2123 | 123 | Printer object '%s' already created | `klippy/klippy.py:87` |
| x2124 | 124 | Unable to load module '%s' | `klippy/klippy.py:116` |
| x2157 | 157 | Invalid trigger_phase '%s' | `klippy/extras/endstop_phase.py:74` |
| x2158 | 158 | Endstop for %s is not accurate enough for stepper phase adjustment | `klippy/extras/endstop_phase.py:91` |
| x2161 | 161 | Endstop %s incorrect phase (got %d vs %d) | `klippy/extras/endstop_phase.py:119` |
| x2166 | 166 | Name of section '%s' contains illegal whitespace | `klippy/extras/gcode_macro.py:127` |
| x2167 | 167 | G-Code macro rename of different types ('%s' vs '%s') | `klippy/extras/gcode_macro.py:144` |
| x2169 | 169 | Existing command '%s' not found in gcode_macro rename | `klippy/extras/gcode_macro.py:169` |
| x2176 | 176 | Only permitted in SD file. | `klippy/extras/sdcard_loop.py:28` |
| x2177 | 177 | Only permitted outside of a SD file.. | `klippy/extras/sdcard_loop.py:36` |
| x2178 | 178 | Invalid request type | `klippy/webhooks.py:52` |
| x2179 | 179 | Missing Argument [%s] | `klippy/webhooks.py:62` |
| x2180 | 180 | Invalid Argument Type [%s] | `klippy/webhooks.py:65` |
| x2182 | 182 | mux endpoint %s %s %s may have only one key (%s) / mux endpoint %s %s %s already registered (%s) | `klippy/webhooks.py:327` |
| x2183 | 183 | The value '%s' is not valid for %s | `klippy/webhooks.py:342` |
| x2184 | 184 | webhooks: No registered callback for path '%s' | `klippy/webhooks.py:394` |
| x2185 | 185 | Remote method '%s' not registered | `klippy/webhooks.py:409` |
| x2186 | 186 | No active connections for method '%s' | `klippy/webhooks.py:421` |
| x2187 | 187 | Invalid argument | `klippy/webhooks.py:534` |
| x2188 | 188 | vref and vssa must be on same mcu | `klippy/extras/adc_scaled.py:48` |
| x2189 | 189 | adc_scaled only supports adc pins | `klippy/extras/adc_scaled.py:64` |
| x2198 | 198 | No endstop for this manual stepper | `klippy/extras/manual_stepper.py:78` |
| x2213 | 213 | Need exactly 4 probe points for quad_gantry_level | `klippy/extras/quad_gantry_level.py:35` |
| x2214 | 214 | quad_gantry_level requires at least two gantry_corners | `klippy/extras/quad_gantry_level.py:42` |
| x2215 | 215 | Aborting quad_gantry_level required adjustment %0.6f is greater than max_adjust %0.6f | `klippy/extras/quad_gantry_level.py:105` |
| x2216 | 216 | pca9685 does not support hardware_pwm parameter | `klippy/extras/replicape.py:41` |
| x2231 | 231 | %s spi pins must be on same mcu | `klippy/extras/bus.py:128` |
| x2232 | 232 | No adxl345 measurements found | `klippy/extras/adxl345.py:244` |
| x2245 | 245 | Invalid rate parameter: %d | `klippy/extras/adxl345.py:326` |
| x2252 | 252 | Error on '%s': %s must have minimum of %s | `klippy/configfile.py:51` |
| x2253 | 253 | Error on '%s': %s must have maximumof %s | `klippy/configfile.py:54` |
| x2254 | 254 | Error on '%s': %s must be above %s | `klippy/configfile.py:57` |
| x2255 | 255 | Error on '%s': %s must be below %s | `klippy/configfile.py:60` |
| x2274 | 274 | Unknown g-code state: %s | `klippy/extras/gcode_move.py:638` |
| x2276 | 276 | Pin type not supported on replicape | `klippy/extras/replicape.py:21` |
| x2277 | 277 | Static pin can not have shutdown value | `klippy/extras/replicape.py:47` |
| x2278 | 278 | Replicape virtual enable pin can not be invertede | `klippy/extras/replicape.py:98` |
| x2279 | 279 | Replicape unable to determine pwmchip | `klippy/extras/replicape.py:133` |
| x2281 | 281 | Error on 'z_offset': 'touch' must have minimum of %s | `klippy/configfile.py:47` |
| x2282 | 282 | Unable to parse option '%s' in section '%s' | `klippy/configfile.py:41` |
| x2283 | 283 | (message built at runtime) | `klippy/extras/gcode_move.py:660` |
| x2284 | 284 | (message built at runtime) | `klippy/extras/save_variables.py:32` |
| x2285 | 285 | Unable to parse '%s' as a literal | `klippy/extras/save_variables.py:43` |
| x2286 | 286 | Unable to save variable | `klippy/extras/save_variables.py:56` |
| x2287 | 287 | Multi-mcu homing not supported on multi-mcu shared axis | `klippy/mcu.py:162` |
| x2288 | 288 | Static pin can not have shutdown value | `klippy/mcu.py:248` |
| x2289 | 289 | Pin with max duration must have start value equal to shutdown value | `klippy/mcu.py:258` |
| x2290 | 290 | Digital pin max duration too large | `klippy/mcu.py:262` |
| x2291 | 291 | shutdown value must be 0.0 or 1.0 on soft pwm | `klippy/mcu.py:349` |
| x2292 | 292 | PWM pin cycle time too large | `klippy/mcu.py:355` |
| x2293 | 293 | PWM cycle time too large | `klippy/mcu.py:393` |
| x2297 | 297 | Pin '%s' is not a valid pin name on mcu '%s' | `klippy/mcu.py:841` |
| x2298 | 298 | Can not update MCU %s config as it is shutdown | `klippy/mcu.py:855` |
| x2303 | 303 | pin type %s not supported on mcu | `klippy/mcu.py:959` |
| x2304 | 304 | Invalid format of axiss '%s' | `klippy/extras/resonance_tester.py:40` |
| x2305 | 305 | Unable to parse axis direction '%s' | `klippy/extras/resonance_tester.py:46` |
| x2306 | 306 | Unsupported output '%s', only 'resonances' and 'raw_data' are supported | `klippy/extras/resonance_tester.py:246` |
| x2307 | 307 | No output specified, at least one of 'resonances' or 'raw_data' must be set in OUTPUT parameter | `klippy/extras/resonance_tester.py:248` |
| x2309 | 309 | RESPOND TYPE '%s' is invalid. Must be one of 'echo', 'command', or 'error' | `klippy/extras/respond.py:45` |
| x2310 | 310 | Must specify %s on mcu '%s' | `klippy/extras/bus.py:22` |
| x2311 | 311 | Unknown %s '%s' | `klippy/extras/bus.py:25` |
| x2312 | 312 | Error in remote calculation: %s | `klippy/extras/shaper_calibrate.py:146` |
| x2313 | 313 | Internal error processing accelerometer data %s | `klippy/extras/shaper_calibrate.py:223` |
| x2314 | 314 | Error writing to file '%s': %s | `klippy/extras/shaper_calibrate.py:474` |
| x2315 | 315 | skew_correction: improperly formatted entry for plane [%s] %s | `klippy/extras/skew_correction.py:112` |
| x2335 | 335 | Option '%s' in section '%s' must be specified | `klippy/configfile.py:33` |
| x2336 | 336 | File contains no section headers. %s | `klippy/klippy.py:217` |
| x2337 | 337 | File contains parsing errors:%s %s | `klippy/klippy.py:225` |
| x2341 | 341 | Section '%s' is not a valid config section | `klippy/configfile.py:308` |
| x2342 | 342 | Option '%s' is not valid in section '%s' | `klippy/configfile.py:312` |
| x2346 | 346 | %s z_positions needs exactly %d items | `klippy/extras/z_tilt.py:23` |
| x2347 | 347 | %s requires multiple z steppers | `klippy/extras/z_tilt.py:26` |
