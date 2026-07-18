# Ad-hoc automatic filament calibration with persistent per-filament profiles.
#
# Two calibrations are provided, both using only stock K2 series hardware:
#
# - CALIBRATE_FILAMENT: orchestrates the strain-gauge based dynamic
#   pressure advance detection (AUTO_APAX) provided by prtouch_v3.
# - CALIBRATE_MAX_FLOW: ramps volumetric flow while watching the hotend
#   thermal response (temperature sag / heater power saturation) to find
#   the maximum sustainable volumetric flow for the loaded filament.
#
# Results are stored in a JSON profile store so they can be listed and
# re-applied per filament without recalibrating. Max flow runs also save
# their raw samples as CSV for offline analysis.
#
# Copyright (C) 2026
#
# This file may be distributed under the terms of the GNU GPLv3 license.

import os, json, math, time, logging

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
    def update(self, name, fields):
        # Merge so a profile accumulates results from several calibrations
        profile = dict(self.profiles.get(name, {}))
        profile.update(fields)
        self.profiles[name] = profile
        self.save()
        return profile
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
        default_runs = os.path.join(os.path.dirname(self.profile_path),
                                    "filament_calibration_runs")
        self.runs_path = os.path.expanduser(
            config.get('runs_path', default_runs))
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
        # Max flow ramp defaults
        self.flow_step_time = config.getfloat('flow_step_time', 4.,
                                              minval=1., maxval=30.)
        self.flow_temp_drop = config.getfloat('flow_temp_drop', 6.,
                                              minval=2., maxval=30.)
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
            'CALIBRATE_MAX_FLOW', self.cmd_CALIBRATE_MAX_FLOW,
            desc=self.cmd_CALIBRATE_MAX_FLOW_help)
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
    def _check_can_run(self, gcmd, need_apax):
        if self.busy:
            raise gcmd.error("A filament calibration is already running")
        print_stats = self.printer.lookup_object('print_stats', None)
        if print_stats is not None:
            eventtime = self.reactor.monotonic()
            state = print_stats.get_status(eventtime).get('state', 'standby')
            if state in ('printing', 'paused'):
                raise gcmd.error(
                    "Cannot run filament calibration while a print is %s"
                    % (state,))
        if need_apax and 'AUTO_APAX' not in self.gcode.ready_gcode_handlers:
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
    def _prepare(self, temp, bed_temp, prime_length):
        # Common sequence: home, park over the chute, heat, prime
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
    def _finish(self, gcmd, clean, cooldown, bed_temp):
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
    def _save_profile(self, gcmd, name, fields):
        try:
            self.store.update(name, fields)
        except Exception as e:
            logging.exception("filament_calibrate: unable to save profiles")
            raise gcmd.error(
                "Calibration succeeded but saving '%s' failed: %s"
                % (self.profile_path, e))
        gcmd.respond_info(
            "Saved profile '%s' to %s. Re-apply later with:"
            " FILAMENT_PROFILE_APPLY NAME=%s"
            % (name, self.profile_path, name))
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
    # Pressure advance calibration
    cmd_CALIBRATE_FILAMENT_help = (
        "Run automatic filament calibration (strain-gauge based dynamic"
        " pressure advance detection) and optionally save the result as a"
        " named profile. Usage: CALIBRATE_FILAMENT [NAME=<profile>]"
        " [MATERIAL=PLA] [TEMP=<C>] [BED_TEMP=<C>] [RUN_TYPE=1|2]"
        " [CUT_CONT=<n>] [PRIME_LENGTH=<mm>] [WAVE=0] [SAVE=1] [CLEAN=1]"
        " [COOLDOWN=0]")
    def cmd_CALIBRATE_FILAMENT(self, gcmd):
        self._check_can_run(gcmd, need_apax=True)
        material = gcmd.get('MATERIAL', 'PLA')
        temp = self._resolve_temp(gcmd, material)
        bed_temp = gcmd.get_float('BED_TEMP', None, minval=0., maxval=120.)
        run_type = gcmd.get_int('RUN_TYPE', self.run_type, minval=1,
                                maxval=2)
        cut_cont = gcmd.get_int('CUT_CONT', None, minval=0)
        prime_length = gcmd.get_float('PRIME_LENGTH', self.prime_length,
                                      minval=0., maxval=200.)
        wave = gcmd.get_int('WAVE', 0, minval=0, maxval=1)
        save = gcmd.get_int('SAVE', 1, minval=0, maxval=1)
        clean = gcmd.get_int('CLEAN', 1, minval=0, maxval=1)
        cooldown = gcmd.get_int('COOLDOWN', 0, minval=0, maxval=1)
        default_name = "%s_%d" % (material.lower(), int(temp))
        name = gcmd.get('NAME', default_name).strip()
        if not name:
            raise gcmd.error("NAME must not be empty")
        if wave and 'WAVE_APAX' not in self.gcode.ready_gcode_handlers:
            raise gcmd.error("WAVE=1 requested but the WAVE_APAX command is"
                             " not available")
        self.busy = True
        try:
            gcmd.respond_info(
                "Filament calibration started: profile '%s' (%s @ %.0fC)"
                % (name, material, temp))
            self._prepare(temp, bed_temp, prime_length)
            status_before = self._extruder_status()
            pa_before = status_before.get('pressure_advance', 0.)
            apax_cmd = "AUTO_APAX RUN_TYPE=%d" % (run_type,)
            if cut_cont is not None:
                apax_cmd += " CUT_CONT=%d" % (cut_cont,)
            if wave:
                # Stream the pressure waveform via UDP to the host set by
                # the prtouch_v3 prth_dbg_ippt option while detecting
                self._run_script("WAVE_APAX RUN=1")
            try:
                self._run_script(apax_cmd + "\nM400")
                pa_after = self._wait_pa_change(pa_before)
            finally:
                if wave:
                    self._run_script("WAVE_APAX RUN=0")
            status_after = self._extruder_status()
            smooth_time = status_after.get('smooth_time', 0.)
            self._finish(gcmd, clean, cooldown, bed_temp)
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
                self._save_profile(gcmd, name, result)
        finally:
            self.busy = False
    # Max volumetric flow calibration
    def _filament_area(self):
        extruder = self.printer.lookup_object('extruder')
        diameter = getattr(extruder, 'filament_diameter', None)
        if diameter is None:
            filament_area = getattr(extruder, 'filament_area', None)
            if filament_area is not None:
                return filament_area
            diameter = 1.75
        return math.pi * (diameter * .5) ** 2
    def _sample_flow_step(self, heater, duration, temp_limit):
        # Sample the hotend while the queued extrusion move executes.
        # Returns (tripped, samples) where samples are (t, temp, power).
        samples = []
        start = self.reactor.monotonic()
        end = start + duration
        tripped = False
        while True:
            now = self.reactor.monotonic()
            if now >= end:
                break
            status = heater.get_status(now)
            samples.append((now - start, status['temperature'],
                            status['power']))
            if status['temperature'] < temp_limit:
                tripped = True
                break
            self.reactor.pause(min(now + 0.25, end))
        return tripped, samples
    def _write_flow_run_csv(self, name, rows):
        if not os.path.exists(self.runs_path):
            os.makedirs(self.runs_path)
        fname = "maxflow_%s_%s.csv" % (
            name, time.strftime("%Y%m%d_%H%M%S"))
        path = os.path.join(self.runs_path, fname)
        with open(path, 'w') as f:
            f.write("flow_mm3_s,time_s,temperature_c,heater_power\n")
            for flow, t, temp, power in rows:
                f.write("%.2f,%.2f,%.2f,%.3f\n" % (flow, t, temp, power))
        return path
    cmd_CALIBRATE_MAX_FLOW_help = (
        "Find the maximum sustainable volumetric flow for the loaded"
        " filament by ramping flow while monitoring the hotend thermal"
        " response. Usage: CALIBRATE_MAX_FLOW [NAME=<profile>]"
        " [MATERIAL=PLA] [TEMP=<C>] [BED_TEMP=<C>] [START_FLOW=5]"
        " [END_FLOW=30] [STEP=2] [STEP_TIME=<s>] [TEMP_DROP=<C>]"
        " [PRIME_LENGTH=<mm>] [SAVE=1] [CLEAN=1] [COOLDOWN=0]")
    def cmd_CALIBRATE_MAX_FLOW(self, gcmd):
        self._check_can_run(gcmd, need_apax=False)
        material = gcmd.get('MATERIAL', 'PLA')
        temp = self._resolve_temp(gcmd, material)
        bed_temp = gcmd.get_float('BED_TEMP', None, minval=0., maxval=120.)
        start_flow = gcmd.get_float('START_FLOW', 5., above=0., maxval=50.)
        end_flow = gcmd.get_float('END_FLOW', 30., above=0., maxval=60.)
        step = gcmd.get_float('STEP', 2., above=0., maxval=10.)
        step_time = gcmd.get_float('STEP_TIME', self.flow_step_time,
                                   minval=1., maxval=30.)
        temp_drop = gcmd.get_float('TEMP_DROP', self.flow_temp_drop,
                                   minval=2., maxval=30.)
        prime_length = gcmd.get_float('PRIME_LENGTH', self.prime_length,
                                      minval=0., maxval=200.)
        save = gcmd.get_int('SAVE', 1, minval=0, maxval=1)
        clean = gcmd.get_int('CLEAN', 1, minval=0, maxval=1)
        cooldown = gcmd.get_int('COOLDOWN', 0, minval=0, maxval=1)
        if end_flow <= start_flow:
            raise gcmd.error("END_FLOW must be greater than START_FLOW")
        default_name = "%s_%d" % (material.lower(), int(temp))
        name = gcmd.get('NAME', default_name).strip()
        if not name:
            raise gcmd.error("NAME must not be empty")
        filament_area = self._filament_area()
        extruder = self.printer.lookup_object('extruder')
        heater = extruder.get_heater()
        toolhead = self.printer.lookup_object('toolhead')
        self.busy = True
        try:
            gcmd.respond_info(
                "Max flow calibration started: profile '%s' (%s @ %.0fC),"
                " ramp %.1f -> %.1f mm3/s in %.1f mm3/s steps"
                % (name, material, temp, start_flow, end_flow, step))
            self._prepare(temp, bed_temp, prime_length)
            temp_limit = temp - temp_drop
            self._run_script("SAVE_GCODE_STATE NAME=_FILAMENT_CAL\nM83")
            flow_test = []
            raw_rows = []
            last_ok_flow = None
            tripped_flow = None
            total_length = 0.
            try:
                flow = start_flow
                while flow <= end_flow + 1e-6:
                    e_speed = flow / filament_area          # mm/s
                    e_length = e_speed * step_time          # mm
                    total_length += e_length
                    self._run_script("G1 E%.3f F%.1f"
                                     % (e_length, e_speed * 60.))
                    tripped, samples = self._sample_flow_step(
                        heater, step_time, temp_limit)
                    for t, temp_c, power in samples:
                        raw_rows.append((flow, t, temp_c, power))
                    min_temp = min([s[1] for s in samples], default=temp)
                    avg_power = (sum([s[2] for s in samples])
                                 / len(samples)) if samples else 0.
                    flow_test.append({
                        'flow': round(flow, 2),
                        'min_temp': round(min_temp, 2),
                        'avg_power': round(avg_power, 3),
                        'tripped': tripped,
                    })
                    gcmd.respond_info(
                        "  flow %.1f mm3/s: min temp %.1fC, heater power"
                        " %.0f%%%s"
                        % (flow, min_temp, avg_power * 100.,
                           " - LIMIT REACHED" if tripped else ""))
                    if tripped:
                        tripped_flow = flow
                        break
                    last_ok_flow = flow
                    flow += step
            finally:
                toolhead.wait_moves()
                self._run_script(
                    "RESTORE_GCODE_STATE NAME=_FILAMENT_CAL\nM400")
            # Let the hotend recover before wiping
            self._run_script(
                "TEMPERATURE_WAIT SENSOR=extruder MINIMUM=%.1f"
                % (temp - self.temp_tolerance,))
            self._finish(gcmd, clean, cooldown, bed_temp)
            csv_path = None
            try:
                csv_path = self._write_flow_run_csv(name, raw_rows)
            except Exception:
                logging.exception(
                    "filament_calibrate: unable to write flow run csv")
            limited = tripped_flow is not None
            if last_ok_flow is None:
                raise gcmd.error(
                    "Hotend could not sustain even %.1f mm3/s at %.0fC -"
                    " check temperature and filament" % (start_flow, temp))
            recommended = round(last_ok_flow * 0.9, 1)
            result = {
                'name': name,
                'material': material,
                'nozzle_temp': temp,
                'max_volumetric_flow': round(last_ok_flow, 1),
                'recommended_volumetric_flow': recommended,
                'flow_limited': limited,
                'flow_test': flow_test,
                'flow_run_csv': csv_path,
                'filament_used_mm': round(total_length, 1),
                'flow_timestamp': time.strftime("%Y-%m-%d %H:%M:%S"),
            }
            self.last_result = result
            if limited:
                gcmd.respond_info(
                    "Max flow calibration finished: sustained %.1f mm3/s,"
                    " limit hit at %.1f mm3/s. Suggested slicer max"
                    " volumetric speed: %.1f mm3/s (used %.0fmm of"
                    " filament)"
                    % (last_ok_flow, tripped_flow, recommended,
                       total_length))
            else:
                gcmd.respond_info(
                    "Max flow calibration finished: sustained %.1f mm3/s"
                    " without reaching a limit - the true maximum is"
                    " higher. Re-run with a larger END_FLOW to find it"
                    " (used %.0fmm of filament)"
                    % (last_ok_flow, total_length))
            if csv_path:
                gcmd.respond_info("Raw samples saved to %s" % (csv_path,))
            if save:
                self._save_profile(gcmd, name, result)
        finally:
            self.busy = False
    # Profile management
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
        applied = []
        if pa is not None:
            smooth_time = profile.get('smooth_time')
            script = "SET_PRESSURE_ADVANCE ADVANCE=%.5f" % (pa,)
            if smooth_time:
                script += " SMOOTH_TIME=%.5f" % (smooth_time,)
            self._run_script(script)
            applied.append("pressure_advance=%.5f" % (pa,))
        if gcmd.get_int('SET_TEMP', 0, minval=0, maxval=1):
            nozzle_temp = profile.get('nozzle_temp')
            if nozzle_temp:
                self._run_script(
                    "SET_HEATER_TEMPERATURE HEATER=extruder TARGET=%.1f"
                    % (nozzle_temp,))
                applied.append("nozzle_temp=%.0f" % (nozzle_temp,))
            bed_temp = profile.get('bed_temp')
            if bed_temp:
                self._run_script(
                    "SET_HEATER_TEMPERATURE HEATER=heater_bed TARGET=%.1f"
                    % (bed_temp,))
                applied.append("bed_temp=%.0f" % (bed_temp,))
        if not applied:
            raise gcmd.error(
                "Filament profile '%s' has no applicable values" % (name,))
        max_flow = profile.get('recommended_volumetric_flow')
        flow_note = ""
        if max_flow:
            flow_note = (". Suggested slicer max volumetric speed: %.1f"
                         " mm3/s" % (max_flow,))
        gcmd.respond_info(
            "Applied filament profile '%s': %s (%s)%s"
            % (name, ", ".join(applied),
               profile.get('material', 'unknown material'), flow_note))
    cmd_FILAMENT_PROFILE_LIST_help = "List saved filament calibration profiles"
    def cmd_FILAMENT_PROFILE_LIST(self, gcmd):
        if not self.store.profiles:
            gcmd.respond_info(
                "No saved filament profiles. Run CALIBRATE_FILAMENT or"
                " CALIBRATE_MAX_FLOW to create one.")
            return
        lines = ["Saved filament profiles (%s):" % (self.profile_path,)]
        for name in sorted(self.store.profiles):
            p = self.store.profiles[name]
            parts = ["material=%s" % (p.get('material', '?'),),
                     "temp=%s" % (p.get('nozzle_temp', '?'),)]
            if 'pressure_advance' in p:
                parts.append("pa=%s" % (p['pressure_advance'],))
            if 'max_volumetric_flow' in p:
                parts.append("max_flow=%smm3/s" % (p['max_volumetric_flow'],))
            parts.append("calibrated=%s"
                         % (p.get('timestamp',
                                  p.get('flow_timestamp', '?')),))
            lines.append("  %s: %s" % (name, " ".join(parts)))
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
