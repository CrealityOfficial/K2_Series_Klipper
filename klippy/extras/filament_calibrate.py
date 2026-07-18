# Ad-hoc automatic filament calibration with persistent per-filament profiles.
#
# Orchestrates the strain-gauge based dynamic pressure advance detection
# (AUTO_APAX) provided by prtouch_v3 on K2 series printers, and stores the
# measured results in a JSON profile store so they can be listed and
# re-applied per filament without recalibrating.
#
# Copyright (C) 2026
#
# This file may be distributed under the terms of the GNU GPLv3 license.

import os, json, time, logging

try:
    from extras.base_info import base_dir
except Exception:
    base_dir = os.path.expanduser("~")

# Fallback nozzle temperatures per material, used when TEMP is not given
MATERIAL_TEMPS = {
    'PLA': 220., 'PLA-CF': 230., 'PETG': 240., 'PETG-CF': 250.,
    'ABS': 250., 'ASA': 250., 'TPU': 220., 'PET': 260.,
    'PC': 270., 'PA': 280., 'PA-CF': 290., 'PAHT-CF': 290.,
    'HIPS': 240., 'PVA': 215.,
}

PROFILE_FILE_VERSION = 1

class ProfileStore:
    """Small JSON-file backed store for calibration profiles."""
    def __init__(self, path):
        self.path = path
        self.profiles = {}
        self.load()
    def load(self):
        self.profiles = {}
        try:
            if os.path.exists(self.path):
                with open(self.path, 'r') as f:
                    data = json.load(f)
                profiles = data.get('profiles', {})
                if isinstance(profiles, dict):
                    self.profiles = profiles
        except Exception:
            logging.exception("filament_calibrate: unable to load %s",
                              self.path)
    def save(self):
        data = {'version': PROFILE_FILE_VERSION, 'profiles': self.profiles}
        dirname = os.path.dirname(self.path)
        if dirname and not os.path.exists(dirname):
            os.makedirs(dirname)
        tmp_path = self.path + '.tmp'
        with open(tmp_path, 'w') as f:
            json.dump(data, f, indent=2, sort_keys=True)
            f.flush()
            os.fsync(f.fileno())
        os.rename(tmp_path, self.path)

class FilamentCalibrate:
    def __init__(self, config):
        self.printer = config.get_printer()
        self.reactor = self.printer.get_reactor()
        self.gcode = self.printer.lookup_object('gcode')
        default_path = os.path.join(
            base_dir, "creality/userdata/config/filament_profiles.json")
        self.profile_path = os.path.expanduser(
            config.get('profile_path', default_path))
        self.default_temp = config.getfloat('default_temp', 220.,
                                            minval=170., maxval=350.)
        self.temp_tolerance = config.getfloat('temp_tolerance', 3.,
                                              minval=1., maxval=20.)
        self.prime_length = config.getfloat('prime_length', 15., minval=0.,
                                            maxval=200.)
        self.prime_speed = config.getfloat('prime_speed', 3., above=0.,
                                           maxval=20.)
        self.retract_length = config.getfloat('retract_length', 0.5,
                                              minval=0., maxval=10.)
        self.detect_timeout = config.getfloat('detect_timeout', 180.,
                                              minval=10., maxval=1800.)
        self.run_type = config.getint('run_type', 1, minval=1, maxval=2)
        # Machine specific positioning/cleanup hooks (e.g. move to the
        # waste chute before purging, wipe the nozzle afterwards)
        self.prepare_gcode = config.get('prepare_gcode', '')
        self.finish_gcode = config.get('finish_gcode', '')
        self.store = ProfileStore(self.profile_path)
        self.busy = False
        self.last_result = {}
        self.gcode.register_command(
            'CALIBRATE_FILAMENT', self.cmd_CALIBRATE_FILAMENT,
            desc=self.cmd_CALIBRATE_FILAMENT_help)
        self.gcode.register_command(
            'FILAMENT_PROFILE_APPLY', self.cmd_FILAMENT_PROFILE_APPLY,
            desc=self.cmd_FILAMENT_PROFILE_APPLY_help)
        self.gcode.register_command(
            'FILAMENT_PROFILE_LIST', self.cmd_FILAMENT_PROFILE_LIST,
            desc=self.cmd_FILAMENT_PROFILE_LIST_help)
        self.gcode.register_command(
            'FILAMENT_PROFILE_DELETE', self.cmd_FILAMENT_PROFILE_DELETE,
            desc=self.cmd_FILAMENT_PROFILE_DELETE_help)
    # Helpers
    def get_status(self, eventtime):
        return {'busy': self.busy,
                'last_result': dict(self.last_result),
                'profiles': dict(self.store.profiles)}
    def _run_script(self, script):
        self.gcode.run_script_from_command(script)
    def _extruder_status(self):
        eventtime = self.reactor.monotonic()
        extruder = self.printer.lookup_object('extruder')
        return extruder.get_status(eventtime)
    def _check_can_run(self, gcmd):
        if self.busy:
            raise gcmd.error("CALIBRATE_FILAMENT is already running")
        print_stats = self.printer.lookup_object('print_stats', None)
        if print_stats is not None:
            eventtime = self.reactor.monotonic()
            state = print_stats.get_status(eventtime).get('state', 'standby')
            if state in ('printing', 'paused'):
                raise gcmd.error(
                    "Cannot run filament calibration while a print is %s"
                    % (state,))
        if 'AUTO_APAX' not in self.gcode.ready_gcode_handlers:
            raise gcmd.error(
                "AUTO_APAX command not available - automatic filament"
                " calibration requires the prtouch_v3 nozzle pressure"
                " sensor support on this printer")
    def _home_if_needed(self):
        eventtime = self.reactor.monotonic()
        toolhead = self.printer.lookup_object('toolhead')
        homed_axes = toolhead.get_status(eventtime)['homed_axes']
        if not all(axis in homed_axes for axis in 'xyz'):
            self._run_script("G28")
    def _resolve_temp(self, gcmd, material):
        temp = gcmd.get_float('TEMP', None, minval=170., maxval=350.)
        if temp is None:
            temp = MATERIAL_TEMPS.get(material.upper(), self.default_temp)
        return temp
    def _wait_pa_change(self, pa_before):
        # AUTO_APAX applies its result via SET_PRESSURE_ADVANCE. Wait a
        # bounded amount of time for the detection to conclude in case any
        # part of it completes outside the immediate command flow.
        deadline = self.reactor.monotonic() + self.detect_timeout
        while self.reactor.monotonic() < deadline:
            pa_now = self._extruder_status().get('pressure_advance',
                                                 pa_before)
            if abs(pa_now - pa_before) > 1e-6:
                return pa_now
            self.reactor.pause(self.reactor.monotonic() + 1.)
        return self._extruder_status().get('pressure_advance', pa_before)
    # Commands
    cmd_CALIBRATE_FILAMENT_help = (
        "Run automatic filament calibration (strain-gauge based dynamic"
        " pressure advance detection) and optionally save the result as a"
        " named profile. Usage: CALIBRATE_FILAMENT [NAME=<profile>]"
        " [MATERIAL=PLA] [TEMP=<C>] [BED_TEMP=<C>] [RUN_TYPE=1|2]"
        " [CUT_CONT=<n>] [PRIME_LENGTH=<mm>] [SAVE=1] [CLEAN=1]"
        " [COOLDOWN=0]")
    def cmd_CALIBRATE_FILAMENT(self, gcmd):
        self._check_can_run(gcmd)
        material = gcmd.get('MATERIAL', 'PLA')
        temp = self._resolve_temp(gcmd, material)
        bed_temp = gcmd.get_float('BED_TEMP', None, minval=0., maxval=120.)
        run_type = gcmd.get_int('RUN_TYPE', self.run_type, minval=1,
                                maxval=2)
        cut_cont = gcmd.get_int('CUT_CONT', None, minval=0)
        prime_length = gcmd.get_float('PRIME_LENGTH', self.prime_length,
                                      minval=0., maxval=200.)
        save = gcmd.get_int('SAVE', 1, minval=0, maxval=1)
        clean = gcmd.get_int('CLEAN', 1, minval=0, maxval=1)
        cooldown = gcmd.get_int('COOLDOWN', 0, minval=0, maxval=1)
        default_name = "%s_%d" % (material.lower(), int(temp))
        name = gcmd.get('NAME', default_name).strip()
        if not name:
            raise gcmd.error("NAME must not be empty")
        self.busy = True
        try:
            gcmd.respond_info(
                "Filament calibration started: profile '%s' (%s @ %.0fC)"
                % (name, material, temp))
            self._home_if_needed()
            if self.prepare_gcode:
                self._run_script(self.prepare_gcode)
            if bed_temp is not None:
                self._run_script(
                    "SET_HEATER_TEMPERATURE HEATER=heater_bed TARGET=%.1f"
                    % (bed_temp,))
            self._run_script(
                "SET_HEATER_TEMPERATURE HEATER=extruder TARGET=%.1f\n"
                "TEMPERATURE_WAIT SENSOR=extruder MINIMUM=%.1f"
                % (temp, temp - self.temp_tolerance))
            if prime_length > 0.:
                self._run_script(
                    "SAVE_GCODE_STATE NAME=_FILAMENT_CAL\n"
                    "M83\n"
                    "G1 E%.3f F%.0f\n"
                    "RESTORE_GCODE_STATE NAME=_FILAMENT_CAL\n"
                    "M400"
                    % (prime_length, self.prime_speed * 60.))
            status_before = self._extruder_status()
            pa_before = status_before.get('pressure_advance', 0.)
            apax_cmd = "AUTO_APAX RUN_TYPE=%d" % (run_type,)
            if cut_cont is not None:
                apax_cmd += " CUT_CONT=%d" % (cut_cont,)
            self._run_script(apax_cmd + "\nM400")
            pa_after = self._wait_pa_change(pa_before)
            status_after = self._extruder_status()
            smooth_time = status_after.get('smooth_time', 0.)
            if self.retract_length > 0.:
                self._run_script(
                    "SAVE_GCODE_STATE NAME=_FILAMENT_CAL\n"
                    "M83\n"
                    "G1 E-%.3f F1800\n"
                    "RESTORE_GCODE_STATE NAME=_FILAMENT_CAL\n"
                    "M400" % (self.retract_length,))
            if clean and self.finish_gcode:
                self._run_script(self.finish_gcode)
            if cooldown:
                self._run_script(
                    "SET_HEATER_TEMPERATURE HEATER=extruder TARGET=0")
                if bed_temp is not None:
                    self._run_script(
                        "SET_HEATER_TEMPERATURE HEATER=heater_bed TARGET=0")
            detected = abs(pa_after - pa_before) > 1e-6
            result = {
                'name': name,
                'material': material,
                'nozzle_temp': temp,
                'bed_temp': bed_temp,
                'run_type': run_type,
                'pressure_advance': round(pa_after, 5),
                'smooth_time': round(smooth_time, 5),
                'pa_before': round(pa_before, 5),
                'detected': detected,
                'timestamp': time.strftime("%Y-%m-%d %H:%M:%S"),
            }
            self.last_result = result
            if detected:
                gcmd.respond_info(
                    "Filament calibration finished: pressure_advance"
                    " %.5f -> %.5f" % (pa_before, pa_after))
            else:
                gcmd.respond_info(
                    "Filament calibration finished: pressure_advance"
                    " unchanged at %.5f (detection may have confirmed the"
                    " current value)" % (pa_after,))
            if save:
                self.store.profiles[name] = result
                try:
                    self.store.save()
                except Exception as e:
                    logging.exception(
                        "filament_calibrate: unable to save profiles")
                    raise gcmd.error(
                        "Calibration succeeded but saving '%s' failed: %s"
                        % (self.profile_path, e))
                gcmd.respond_info(
                    "Saved profile '%s' to %s. Re-apply later with:"
                    " FILAMENT_PROFILE_APPLY NAME=%s"
                    % (name, self.profile_path, name))
        finally:
            self.busy = False
    cmd_FILAMENT_PROFILE_APPLY_help = (
        "Apply a saved filament calibration profile. Usage:"
        " FILAMENT_PROFILE_APPLY NAME=<profile> [SET_TEMP=0]")
    def cmd_FILAMENT_PROFILE_APPLY(self, gcmd):
        name = gcmd.get('NAME')
        profile = self.store.profiles.get(name)
        if profile is None:
            raise gcmd.error(
                "Unknown filament profile '%s' (see FILAMENT_PROFILE_LIST)"
                % (name,))
        pa = profile.get('pressure_advance')
        if pa is None:
            raise gcmd.error(
                "Filament profile '%s' has no pressure_advance value"
                % (name,))
        smooth_time = profile.get('smooth_time')
        script = "SET_PRESSURE_ADVANCE ADVANCE=%.5f" % (pa,)
        if smooth_time:
            script += " SMOOTH_TIME=%.5f" % (smooth_time,)
        self._run_script(script)
        if gcmd.get_int('SET_TEMP', 0, minval=0, maxval=1):
            nozzle_temp = profile.get('nozzle_temp')
            if nozzle_temp:
                self._run_script(
                    "SET_HEATER_TEMPERATURE HEATER=extruder TARGET=%.1f"
                    % (nozzle_temp,))
            bed_temp = profile.get('bed_temp')
            if bed_temp:
                self._run_script(
                    "SET_HEATER_TEMPERATURE HEATER=heater_bed TARGET=%.1f"
                    % (bed_temp,))
        gcmd.respond_info(
            "Applied filament profile '%s': pressure_advance=%.5f (%s,"
            " calibrated %s)"
            % (name, pa, profile.get('material', 'unknown material'),
               profile.get('timestamp', 'unknown time')))
    cmd_FILAMENT_PROFILE_LIST_help = "List saved filament calibration profiles"
    def cmd_FILAMENT_PROFILE_LIST(self, gcmd):
        if not self.store.profiles:
            gcmd.respond_info(
                "No saved filament profiles. Run CALIBRATE_FILAMENT to"
                " create one.")
            return
        lines = ["Saved filament profiles (%s):" % (self.profile_path,)]
        for name in sorted(self.store.profiles):
            p = self.store.profiles[name]
            lines.append(
                "  %s: pa=%s material=%s temp=%s calibrated=%s"
                % (name, p.get('pressure_advance', '?'),
                   p.get('material', '?'), p.get('nozzle_temp', '?'),
                   p.get('timestamp', '?')))
        gcmd.respond_info("\n".join(lines))
    cmd_FILAMENT_PROFILE_DELETE_help = (
        "Delete a saved filament calibration profile. Usage:"
        " FILAMENT_PROFILE_DELETE NAME=<profile>")
    def cmd_FILAMENT_PROFILE_DELETE(self, gcmd):
        name = gcmd.get('NAME')
        if name not in self.store.profiles:
            raise gcmd.error("Unknown filament profile '%s'" % (name,))
        del self.store.profiles[name]
        try:
            self.store.save()
        except Exception as e:
            logging.exception("filament_calibrate: unable to save profiles")
            raise gcmd.error("Unable to update '%s': %s"
                             % (self.profile_path, e))
        gcmd.respond_info("Deleted filament profile '%s'" % (name,))

def load_config(config):
    return FilamentCalibrate(config)
