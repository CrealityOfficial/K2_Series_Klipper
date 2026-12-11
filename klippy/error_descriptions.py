# Plain-English descriptions for Creality "keyNNN" error codes.
#
# The screen shows these errors as <letter prefix> + (2000 + NNN), for
# example key564 -> TE2564. See ERROR_CODES.md at the top of the repo for the full list.
#
# The original error message is never modified: describe() only returns a
# separate line of text, which gcode.py prints to the console as an extra
# "// ..." info line after the error. Anything the screen or cloud parses
# stays byte-for-byte what Creality's firmware sends.
#
# This file may be distributed under the terms of the GNU GPLv3 license.
import re

# code -> (screen prefix, description). The prefix is left blank where
# Creality's published tables don't confirm which letters the screen shows.
DESCRIPTIONS = {
    # Startup / generic
    0: ("", "Could not connect to a control board at startup. See the text after the code for the cause."),
    1: ("", "Printer shut down. See the text after the code for the cause."),
    3: ("", "Printer is still starting up. Wait a moment and retry."),
    70: ("", "Emergency stop (M112)."),
    72: ("", "Printer not ready yet, or it is in an error state."),

    # Temperatures and heaters
    92: ("", "A temperature reading went out of its safe range. Heaters turned off."),
    111: ("", "Tried to extrude while the nozzle is below the minimum extrusion temperature (about 170C)."),
    339: ("", "Requested fan temperature is outside the allowed range."),
    340: ("", "Requested heater temperature is outside the allowed range."),
    509: ("TE", "Nozzle temperature sensor open circuit (reads below 0C). Check the toolhead thermistor cable and connector."),
    510: ("CB", "Bed temperature sensor open circuit (reads below 0C). Check the bed thermistor wiring."),
    511: ("CT", "Chamber temperature sensor open circuit. Check its wiring."),
    512: ("BM", "Mainboard temperature sensor open circuit or out of range."),
    515: ("TE", "Nozzle temperature sensor shorted (reads above 500C). Check the thermistor and its cable for damage."),
    516: ("CB", "Bed temperature sensor shorted (reads above 500C). Check the bed thermistor wiring."),
    517: ("CT", "Chamber temperature sensor shorted."),
    518: ("", "Mainboard temperature sensor shorted."),
    519: ("CP", "Chamber heater fan stopped, so the chamber heater was switched off for safety."),
    558: ("", "A heater is not heating at the expected rate. Heaters turned off."),
    559: ("CP", "Chamber heater not heating at the expected rate. Check the chamber heater and its fan."),
    564: ("TE", "Nozzle not heating at the expected rate. Check the heater cartridge and thermistor are seated and connected, and that the silicone sock is fitted."),
    565: ("CB", "Bed not heating at the expected rate. Check the bed heater connection and power."),

    # Communication / boards
    90: ("", "Control board shutdown: Timer too close. The host fell behind; often a cable or overload problem. Restart the printer."),
    91: ("", "Control board shutdown: missed scheduling of the next event. Restart the printer."),
    93: ("", "Control board shutdown: rescheduled timer in the past. Restart the printer."),
    94: ("", "Control board shutdown: command request. Restart the printer."),
    294: ("", "Timed out waiting for a reply from a control board. Check board cables."),
    295: ("", "Restarting a control board failed."),
    296: ("", "A control board is still running an older config than printer.cfg. Klipper restarts the board automatically; if it keeps happening, power cycle the printer. No re-flash needed."),
    299: ("", "Unable to configure a control board."),
    300: ("", "A control board reported an error during setup."),
    301: ("", "Automatic reset of a control board failed. Power cycle the printer."),
    302: ("", "A control board reported too few move slots for this config. Restart the printer; if it persists, report it to Creality."),
    353: ("", "Control board shutdown: stepper timing lost (stepper too far in past). Restart the printer."),
    354: ("", "Control board shutdown: an output stayed on longer than its safety limit."),
    355: ("", "Control board shutdown: missed an output event. Often an extruder board communication problem."),
    356: ("", "Control board shutdown: output update was not valid. Restart the printer."),
    505: ("", "Stepper motor driver reported a fault (overheat, short, open coil or reset). The message names the motor. Check its cable."),
    560: ("", "Lost communication with the mainboard."),
    561: ("", "Lost communication with the toolhead board. Check the toolhead cable."),
    562: ("", "Lost communication with the leveling board."),
    563: ("", "Lost communication with the host control process."),
    570: ("", "Could not write to a stepper motor driver. Check motor driver wiring."),

    # Motion, homing, range
    4: ("", "Homing stopped because the printer shut down."),
    5: ("", "Probing stopped because the printer shut down."),
    20: ("", "Error during a homing move."),
    21: ("", "Communication timeout during homing."),
    22: ("", "Axis moved its full length without the endstop triggering. Check for obstructions and the endstop or sensor."),
    23: ("", "Endstop still triggered after moving away from it. Check for a stuck switch or sensor."),
    96: ("", "Printer must be homed before probing."),
    243: ("", "Move out of range: the print asked to go past the axis limits. Check the slicer printer profile."),
    573: ("CX", "X axis homing failed: limit not triggered."),
    577: ("CY", "Y axis homing failed."),
    581: ("CZ", "Z axis homing failed."),
    585: ("CX", "Move out of range on X. Check the slicer printer profile and model placement."),
    586: ("CY", "Move out of range on Y. Check the slicer printer profile and model placement."),
    # Creality also uses 587 for out-of-range moves on any axis in gcode_move.py.
    587: ("CZ", "Move out of range (usually Z). Check the model height, placement and slicer printer profile."),
    588: ("CZ", "Z offset is beyond its allowed limit."),

    # Bed leveling / Z probe
    15: ("", "horizontal_move_z is lower than the probe z_offset."),
    43: ("", "Bed mesh min and max points are too close together."),
    348: ("", "Z tilt: error while moving the Z motors."),
    349: ("", "Z tilt aborted: the bed error got worse with each retry."),
    350: ("", "Z tilt: too many retries."),
    351: ("", "Z align: timed out moving Z down."),
    352: ("", "Z align: too many retries, could not get the bed level."),
    357: ("", "Z optical switch state abnormal, or the bed is tilted too much."),
    501: ("", "Bed shape changed a lot since the last mesh, so printing was stopped. Re-run leveling."),
    502: ("", "Could not read Z motor status while probing."),
    503: ("", "Could not read the bed pressure sensor, or the Z motor lost steps during leveling. Restart and retry."),
    504: ("", "Bed mesh data invalid, or Z homing failed. Put the printer on a stable surface and do not touch the bed while homing."),
    555: ("", "Bed mesh min and max points are too close together."),
    761: ("TE", "Nozzle leveling sensor failure."),
    762: ("TE", "Nozzle leveling sensor problem."),
    768: ("CZ", "Z homing interference: something touched the nozzle or bed while homing."),

    # Belt tensioners (odd/even = one per belt)
    710: ("CA", "Belt tension module abnormal."),
    711: ("CA", "Automatic belt tensioning failed."),
    712: ("", "Lost communication with belt tension module 1."),
    713: ("", "Lost communication with belt tension module 2."),
    714: ("", "Belt tension module 1 strain gauge not calibrated or reading invalid."),
    715: ("", "Belt tension module 2 strain gauge not calibrated or reading invalid."),
    716: ("", "Belt 1 tension is out of range."),
    717: ("", "Belt 2 tension is out of range."),
    718: ("", "Belt 1 tensioning timed out."),
    719: ("", "Belt 2 tensioning timed out."),
    720: ("", "Belt tension module 1 strain gauge calibration value is zero."),
    721: ("", "Belt tension module 2 strain gauge calibration value is zero."),

    # Servo motors
    781: ("CM", "Motor speed limit exceeded."),
    782: ("CM", "Step-servo motor hardware fault."),
    783: ("CM", "Motor hit an obstacle while moving (position tracking error)."),
    790: ("CM", "Motor identification error."),
    798: ("CM", "Could not connect to a step-servo motor."),
    799: ("", "Motor control: failed to set initial pin state."),
    800: ("", "Motor control: failed to restore pin state."),
    801: ("", "Failed to set Z motor stall detection."),
    802: ("", "Failed to set extruder motor stall detection."),
    803: ("", "Failed to write a motor parameter."),

    # Cutter
    841: ("TC", "Cutter did not spring back: it may be jammed."),
    854: ("TC", "Filament was still present when the cutter fired."),
    855: ("TC", "Cutter position error: cutter calibration failed."),
    856: ("TC", "No cutter detected: it may be jammed or missing."),
    866: ("", "No cutter detected: it may be jammed or missing."),

    # CFS
    831: ("FS", "Lost communication with the CFS. Check its cable."),
    832: ("FR", "CFS retract problem: check for filament or spool jams."),
    833: ("FR", "CFS feed problem: check for filament or spool jams."),
    834: ("FS", "CFS received a bad command (system error)."),
    835: ("FR", "CFS feed error: filament stuck at the CFS outlet."),
    836: ("FR", "CFS feed error: blockage between the hub and the toolhead filament sensor. Check the PTFE tube."),
    837: ("FO", "CFS feed error: blockage between the filament sensor and the extruder gears."),
    838: ("FO", "Filament reached the toolhead but is not extruding."),
    839: ("FR", "No filament at the CFS slot: the spool has run out."),
    840: ("FS", "CFS was busy or in the wrong state for this command."),
    843: ("FS", "Spool RFID tag could not be read."),
    844: ("FB", "PTFE tube coupler abnormal: the tube may have come loose."),
    845: ("FO", "Nozzle appears to be clogged."),
    846: ("FB", "Printing with no filament: CFS feeds slower than the extruder pulls."),
    847: ("FB", "Printing with no filament: filament may be tangled on the spool."),
    848: ("FR", "Filament may have broken inside the CFS or its tubes."),
    849: ("FR", "CFS retract error: filament stuck at the hub."),
    850: ("FR", "CFS retract error: more than one filament detected in the hub."),
    851: ("FR", "CFS retract error: buffer did not reach its empty position."),
    852: ("TR", "Toolhead and CFS filament sensors disagree: possible broken filament or an external spool still loaded."),
    853: ("FH", "CFS humidity or temperature sensor fault."),
    857: ("FM", "CFS feed motor overloaded."),
    858: ("FS", "CFS memory (EEPROM) error."),
    859: ("FO", "CFS filament measuring wheel error."),
    860: ("FB", "CFS buffer error."),
    861: ("FS", "CFS left RFID reader board error."),
    862: ("FS", "CFS right RFID reader board error."),
    863: ("TR", "Filament still detected in the toolhead after retract: a piece may have broken off inside the extruder."),
    864: ("FB", "CFS feed error: buffer did not reach its full position."),
    865: ("", "CFS retract error: filament stuck at the hub."),

    # Print job / files / G-code
    7: ("", "PID calibration was interrupted."),
    16: ("", "Resume pressed but the print is not paused."),
    60: ("", "Internal error while running a command."),
    61: ("", "Unknown G-code command."),
    69: ("", "Invalid value for a G-code parameter."),
    112: ("", "Move extrudes too much plastic at once. Check slicer line width and flow."),
    113: ("", "Extruder not configured."),
    121: ("", "Could not open the print file."),
    164: ("", "Error loading a G-code macro."),
    165: ("", "Error running a G-code macro."),
    170: ("", "A macro requested a shutdown."),
    171: ("", "Could not read a G-code parameter value."),
    172: ("", "A macro called itself."),
    211: ("", "Print is already paused."),
    251: ("", "G-code command is missing a required parameter."),
    272: ("", "Invalid speed in a move command."),
    273: ("", "Could not read a move command."),
    513: ("", "Malformed G-code command."),
    514: ("", "Malformed G-code command arguments."),
    571: ("XD", "Print file is corrupted. Re-slice and upload it again."),
    572: ("", "Print file is corrupted. Re-slice and upload it again."),
}

# Ranges whose individual meanings only exist in compiled modules.
RANGES = [
    (520, 533, "", "Bed pressure sensor (leveling) error."),
    (763, 767, "", "Nozzle pressure sensor or Z homing error during leveling."),
    (781, 797, "CM", "Step-servo motor fault (overcurrent, voltage, encoder, phase or tracking error)."),
]

# Only match the code field at the very start of the JSON message (after an
# optional "!! " console prefix), so text inside "msg" can never be mistaken
# for the code.
_CODE_RE = re.compile(r'''^\s*(?:!!\s*)?\{\s*["']code["']\s*:\s*["'](?:key)?(\d{1,4})["']''')


def lookup(num):
    """Return (screen_code, description) for a numeric key, or None."""
    entry = DESCRIPTIONS.get(num)
    if entry is None:
        for lo, hi, prefix, text in RANGES:
            if lo <= num <= hi:
                entry = (prefix, text)
                break
    if entry is None:
        return None
    prefix, text = entry
    return "%s%d" % (prefix, 2000 + num), text


def describe(msg):
    """Return a one-line description such as
    "TE2564 (key564): Nozzle not heating at the expected rate. ..."
    for an error message, or None if it has no known code. Never raises."""
    try:
        if not isinstance(msg, str):
            return None
        m = _CODE_RE.match(msg)
        if m is None:
            return None
        num = int(m.group(1))
        found = lookup(num)
        if found is None:
            return None
        screen_code, text = found
        return "%s (key%d): %s" % (screen_code, num, text)
    except Exception:
        return None
