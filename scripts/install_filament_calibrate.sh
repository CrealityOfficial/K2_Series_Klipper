#!/bin/sh
# Install the filament_calibrate module onto a Creality K2 series printer
# over SSH. Run from the repository root on your PC:
#
#   scripts/install_filament_calibrate.sh <printer-ip> [user]
#
# The script auto-detects the Klipper installation directory and the live
# printer.cfg from the running klippy process, copies
# klippy/extras/filament_calibrate.py into place, appends the
# [filament_calibrate] config section if it is not already present (after
# backing up printer.cfg), and restarts Klipper.
#
# Requirements: ssh/scp on this machine, root access enabled on the
# printer (Settings -> Root account on the touchscreen).

set -eu

MODULE="klippy/extras/filament_calibrate.py"
FALLBACK_KLIPPER_DIR="/usr/share/klipper"
FALLBACK_CONFIG="/mnt/UDISK/printer_data/config/printer.cfg"

usage() {
    echo "Usage: $0 <printer-ip> [user]" >&2
    exit 1
}

[ $# -ge 1 ] || usage
HOST="$1"
USER="${2:-root}"
TARGET="$USER@$HOST"

# Reuse one authenticated connection for every ssh/scp below so the
# password is asked at most once (requires OpenSSH; harmlessly ignored
# by clients that lack ControlMaster support). Tip: install a key with
# 'ssh-copy-id root@<printer-ip>' to skip passwords entirely.
CTRL_PATH="${TMPDIR:-/tmp}/fcal_ssh_$$"
SSH_OPTS="${SSH_OPTS:-} -o ControlMaster=auto -o ControlPath=$CTRL_PATH -o ControlPersist=60"
cleanup() {
    ssh $SSH_OPTS -O exit "$TARGET" 2>/dev/null || true
}
trap cleanup EXIT

SSH="ssh $SSH_OPTS $TARGET"

if [ ! -f "$MODULE" ]; then
    echo "Error: $MODULE not found - run this script from the repository" \
         "root" >&2
    exit 1
fi

echo "==> Connecting to $TARGET and locating the running klippy..."
# BusyBox ps may truncate lines without 'w'
KLIPPY_LINE=$($SSH "ps w 2>/dev/null || ps" \
    | grep 'klippy\.py' | grep -v grep | head -n1 || true)

parse_klippy_path() {
    echo "$1" | tr ' ' '\n' | grep 'klippy\.py$' | head -n1
}
parse_config_path() {
    echo "$1" | tr ' ' '\n' | grep '\.cfg$' | head -n1
}

KLIPPY_PY=""
CONFIG=""
if [ -n "$KLIPPY_LINE" ]; then
    KLIPPY_PY=$(parse_klippy_path "$KLIPPY_LINE")
    CONFIG=$(parse_config_path "$KLIPPY_LINE")
fi
if [ -n "$KLIPPY_PY" ]; then
    KLIPPER_DIR=$(dirname "$(dirname "$KLIPPY_PY")")
else
    echo "    klippy process not found - using fallback paths"
    KLIPPER_DIR="$FALLBACK_KLIPPER_DIR"
fi
[ -n "$CONFIG" ] || CONFIG="$FALLBACK_CONFIG"

echo "    Klipper directory: $KLIPPER_DIR"
echo "    Printer config:    $CONFIG"

$SSH "[ -d '$KLIPPER_DIR/klippy/extras' ]" || {
    echo "Error: $KLIPPER_DIR/klippy/extras does not exist on the" \
         "printer" >&2
    exit 1
}
$SSH "[ -f '$CONFIG' ]" || {
    echo "Error: $CONFIG does not exist on the printer" >&2
    exit 1
}

echo "==> Installing $MODULE..."
if ! scp ${SSH_OPTS:-} "$MODULE" \
        "$TARGET:$KLIPPER_DIR/klippy/extras/" 2>/dev/null; then
    echo "    Copy failed - remounting filesystem read-write and retrying"
    $SSH "mount -o remount,rw / 2>/dev/null || true"
    scp ${SSH_OPTS:-} "$MODULE" "$TARGET:$KLIPPER_DIR/klippy/extras/"
fi

echo "==> Checking for [filament_calibrate] section in printer.cfg..."
if $SSH "grep -q '^\[filament_calibrate\]' '$CONFIG'"; then
    echo "    Section already present - leaving config untouched"
else
    STAMP=$(date +%Y%m%d_%H%M%S)
    echo "    Backing up config to $CONFIG.bak.$STAMP"
    $SSH "cp '$CONFIG' '$CONFIG.bak.$STAMP'"
    echo "    Appending [filament_calibrate] section"
    $SSH "cat >> '$CONFIG'" <<'EOF'

[filament_calibrate]
# Ad-hoc automatic filament calibration using the nozzle strain gauge
# (prtouch_v3 AUTO_APAX dynamic pressure advance detection).
# Run with: CALIBRATE_FILAMENT [NAME=..] [MATERIAL=..] [TEMP=..]
# Max flow: CALIBRATE_MAX_FLOW [NAME=..] [END_FLOW=..]
prepare_gcode:
  BOX_GO_TO_EXTRUDE_POS
finish_gcode:
  BOX_NOZZLE_CLEAN
EOF
fi

echo "==> Restarting Klipper..."
$SSH "/etc/init.d/klipper restart 2>/dev/null || \
      /etc/init.d/klipper_service restart 2>/dev/null" || {
    echo "    Could not restart the Klipper service automatically -" \
         "power-cycle the printer to finish the install"
}

echo "==> Done. Verify from the console with: FILAMENT_PROFILE_LIST"
echo "    Then calibrate with e.g.: CALIBRATE_FILAMENT MATERIAL=PLA"
