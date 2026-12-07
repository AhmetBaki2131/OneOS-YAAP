#!/usr/bin/env python3
"""Apply validated ROM-independent fixes after the legacy patches; no device writes."""
from pathlib import Path
import argparse
MODEL = "app-android/core/model/src/main/kotlin/com/fahadali/oneos/core/model/"
def transform(root):
    edits = {}
    def edit(name, old, new, count=1):
        text = edits.get(name, (root / name).read_text(encoding="utf-8"))
        if text.count(old) != count:
            raise ValueError(f"{name}: expected {count} anchors, found {text.count(old)}: {old[:100]}")
        edits[name] = text.replace(old, new)
    switch = "switcher/assets/oneos_switch.sh"
    prepare = "switcher/assets/guest_prepare.sh"
    props = "switcher/assets/guest_props.sh"
    # rect_px/hole_px are SVG paths, not Oplus's x,y:x,y property.
    edit(switch, 'echo "rect_px=328,0:392,58"; echo "hole_px=328,0:392,58"',
         'echo "rect_px=M -32,0 L -32,58 L 32,58 L 32,0 Z"; echo "hole_px=M -32,0 L -32,58 L 32,58 L 32,0 Z"')
    edit(switch, '''    *a05m*)
        { echo "spec=M -32,0 L -32,58 L 32,58 L 32,0 Z";''',
         '''    *a05m*)
        # Preserve measured geometry; fallback only for the known A05 panel.
        if [ ! -s "$STAGE/host_statusbar" ] && [ "$(cat "$STAGE/host_panel_size" 2>/dev/null)" = "720 1600" ]; then
        { echo "spec=M -32,0 L -32,58 L 32,58 L 32,0 Z";''')
    edit(switch, 'echo "Host status bar: A05 fixed cutout written" ;;',
         'echo "Host status bar: A05 fallback cutout written"\n        fi ;;')
    edit(switch, r'if [ \"$GUEST_AOSP_SYSUI$GUEST_MIUI\" != 00 ] && [ $GUEST_FOLD_FORM = 0 ] && [ -f $STAGE/data/oneos_overlay_dimen.dex ]; then',
         r'if [ $GUEST_FOLD_FORM = 0 ] && [ -f $STAGE/data/oneos_overlay_dimen.dex ]; then')
    edit(prepare, '${ONEOS_GUEST_COLOROS_LITE:-1}', '${ONEOS_GUEST_COLOROS_LITE:-0}')
    edit(switch, 'if [ "${MT:-9999999}" -lt 5000000 ]; then',
         'if [ "${ONEOS_GUEST_COLOROS_LITE:-0}" = 1 ] && [ "${MT:-9999999}" -lt 5000000 ]; then')
    edit(switch, r'''            # Prevent early screen-off sleep crash (OplusDisplayPowerControllerExtImpl.onGoToSleepFinish NPE)
            $BB nsenter -t \$PID -m /system/bin/sh /data/oneos_genv.sh /system/bin/settings put system screen_off_timeout 600000 2>/dev/null
            $BB nsenter -t \$PID -m /system/bin/sh /data/oneos_genv.sh /system/bin/svc power stayon true 2>/dev/null
''', '''            # Respect the user's screen timeout and charging sleep policy.
''')
    edit(props, '''        for kv in sys.gcsupression.optimize.enable=false persist.sys.oplus.anim_level=2 \\
                  dalvik.vm.dex2oat-threads=2 dalvik.vm.background-dex2oat-threads=1 \\
                  log.tag.ANDR-PERF-CLIENT-SYS=S log.tag.UAH_CLIENT=S; do''',
         '''        # Keep diagnostics visible; limit background compilation on low-memory hosts.
        CO_PERF="sys.gcsupression.optimize.enable=false"
        CO_MEM=$(awk '/MemTotal/ {print $2}' /proc/meminfo)
        case "$CO_MEM" in
            ''|*[!0-9]*) ;;
            *) [ "$CO_MEM" -ge 5000000 ] || CO_PERF="$CO_PERF dalvik.vm.background-dex2oat-threads=1" ;;
        esac
        for kv in $CO_PERF; do''')
    edit(props, 'echo "guest_props: ColorOS Lite props set (sys.gcsupression.optimize.enable=false, dex2oat-threads=2, ANDR-PERF-CLIENT-SYS/UAH_CLIENT silenced)"',
         'echo "guest_props: ColorOS compatibility props: $CO_PERF (diagnostic logs retained)"')
    # Feature XML removes unavailable hardware before guest services start.
    # Only disable known IR frontends, in a verified guest mount namespace;
    # don't uninstall Samsung Camera, wallet, NFC resources or core packages.
    edit(switch, '''sleep 3
# SIM: host radio''', '''sleep 3
if grep -Eq '^  "profile": "a05-[fm]",$' "$STAGE/.oneos_stage"; then
    for p in com.oplus.consumerIRApp com.duokan.phone.remotecontroller; do
        a05_ns=$(readlink "/proc/$PID/ns/mnt" 2>/dev/null)
        [ -n "$a05_ns" ] && [ "$a05_ns" != "$(readlink /proc/1/ns/mnt)" ] &&
            [ "$a05_ns" = "$(cat "$STAGE/guest_mntns" 2>/dev/null)" ] || break
        if timeout 5 "$BB" nsenter -t "$PID" -m /system/bin/sh /data/oneos_genv.sh /system/bin/pm path "$p" 2>/dev/null | grep -q '^package:'; then
            timeout 5 "$BB" nsenter -t "$PID" -m /system/bin/sh /data/oneos_genv.sh /system/bin/pm disable-user --user 0 "$p" 2>/dev/null &&
                echo "A05 hardware: disabled IR frontend $p (guest user only)"
        fi
    done
    # Record whether PackageManager honored the early guest feature exclusions.
    # This also distinguishes a missing feature XML mount from a donor service
    # that ignores the Android feature API.
    a05_ns=$(readlink "/proc/$PID/ns/mnt" 2>/dev/null)
    if [ -n "$a05_ns" ] && [ "$a05_ns" != "$(readlink /proc/1/ns/mnt)" ] &&
       [ "$a05_ns" = "$(cat "$STAGE/guest_mntns" 2>/dev/null)" ] &&
       a05_seen=$(timeout 8 "$BB" nsenter -t "$PID" -m /system/bin/sh /data/oneos_genv.sh /system/bin/pm list features 2>/dev/null); then
        a05_remaining=''
        for a05_feature in $ONEOS_A05_ABSENT_FEATURES; do
            if printf '%s\n' "$a05_seen" | cut -d= -f1 | grep -qxF "feature:$a05_feature"; then
                a05_remaining="$a05_remaining $a05_feature"
            fi
        done
        echo "A05 hardware: unsupported features still advertised: ${a05_remaining:-none}"
    fi
fi
# SIM: host radio''')
    # WingCam passes a component name to AppOps on ColorOS (live A05 evidence).
    edit(prepare, 'if [ -f "$WCAPK" ] && [ -d "$WCMP" ]',
         'if [ "${ONEOS_GUEST_WINGCAM:-0}" = 1 ] && [ -f "$WCAPK" ] && [ -d "$WCMP" ]')
    edit(prepare, '|| [ -f /system/priv-app/WingCam-N28/WingCam-N28.apk ]; }; then',
         '|| { [ "${ONEOS_GUEST_WINGCAM:-0}" = 1 ] && [ -f /system/priv-app/WingCam-N28/WingCam-N28.apk ]; }; }; then')
    # SAMCAM also exists on custom-ROM hosts. Only use it to replace the Oplus
    # camera on a real One UI host; ColorOS otherwise keeps its native camera.
    edit(prepare,
         '[ "$SAMCAM" = 1 ] || [ "$A17_ON_A16" = 1 ] || { [ "${ONEOS_GUEST_WINGCAM:-0}" = 1 ] && [ -f /system/priv-app/WingCam-N28/WingCam-N28.apk ]; }',
         '{ [ "$SAMCAM" = 1 ] && [ -f /system/priv-app/imsservice/imsservice.apk ]; } || [ "$A17_ON_A16" = 1 ] || { [ "${ONEOS_GUEST_WINGCAM:-0}" = 1 ] && [ -f /system/priv-app/WingCam-N28/WingCam-N28.apk ]; }')
    edit(prepare, '''    # A copy installed from /data would shadow the system app.
    rm -rf "$STAGE"/data/app/*/com.sec.android.app.camera-* 2>/dev/null''',
         '''    # Preserve installed user cameras and Android's normal update precedence.''')
    edit(switch, '''# WingCam permissions.
n=0;''', '''# Optional WingCam only; permissions cannot repair an attribution/ABI mismatch.
if [ "${ONEOS_GUEST_WINGCAM:-0}" = 1 ]; then
n=0;''')
    edit(switch, '''    echo "WingCam permissions granted"
fi
# SD card:''', '''    echo "WingCam permissions requested; camera operation not verified"
fi
fi
# SD card:''')
    edit(switch, '''# RAM on 4 GB phones.
MT=$(awk '/MemTotal/ {print $2}' /proc/meminfo)''', '''# Charging is negotiated by the host kernel. Report the negotiated profile and
# never force voltage/current beyond what the charger and A05 PMIC advertise.
CHG_TYPE=$(cat /sys/class/power_supply/usb/real_type 2>/dev/null)
CHG_CUR=$(cat /sys/class/power_supply/usb/current_max 2>/dev/null)
CHG_VOLT=$(cat /sys/class/power_supply/usb/voltage_max 2>/dev/null)
CHG_INPUT=$(cat /sys/class/power_supply/primary_chg/input_current_limit 2>/dev/null)
CHG_NOW=$(cat /sys/class/power_supply/battery/current_now 2>/dev/null)
case "$CHG_TYPE" in USB_PD|USB_PD_PPS|PD|PD_PPS|USB_HVDCP|USB_HVDCP_3) FAST=1 ;; *) FAST=0 ;; esac
G /system/bin/setprop sys.oneos.fast_charging "$FAST"
echo "charger: type=${CHG_TYPE:-unknown} current_max=${CHG_CUR:-unknown}uA voltage_max=${CHG_VOLT:-unknown}uV input_limit=${CHG_INPUT:-unknown}uA battery_current=${CHG_NOW:-unknown}uA fast=$FAST (host negotiated; no forced limits)"
# RAM on 4 GB phones.
MT=$(awk '/MemTotal/ {print $2}' /proc/meminfo)''')
    edit(MODEL + "CustomRom.kt", "Custom AOSP host (experimental YAAP mode)", "Custom Android host (experimental)")
    edit(MODEL + "CustomRom.kt", "Switching requires YAAP-matched host_installd and HAL checks.",
         "Switching requires a verified host installd table and compatible camera, sensor and graphics HALs.")
    edit(MODEL + "InstalldTable.kt", '''        val byName = derived.methods.associateBy { it.name }
        val exact =''', '''        if (!derived.ok) return false
        val byName = derived.methods.associateBy { it.name }
        if (byName.size != derived.methods.size) return false
        if (derived.methods.map { it.code }.toSet().size != derived.methods.size) return false
        val exact =''')
    edit(MODEL + "InstalldTable.kt",
         '''            got.signature == want.second && (got.code == want.first || (yaapShift != null && got.code == yaapShift.first))''',
         '''            got.signature == want.second && got.code == (yaapShift?.first ?: want.first)''')
    edit(MODEL + "InstalldTable.kt",
         '''        if (derived == null || !derived.ok) return false
        val byName = derived.methods.associateBy { it.name }
        return byName["createFsveritySetupAuthToken"]?.code == 52''',
         '''        if (derived == null || !allowedSubsetCompatible(derived)) return false
        val byName = derived.methods.associateBy { it.name }
        return byName["createFsveritySetupAuthToken"]?.code == 52''')
    return edits
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", type=Path, required=True)
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()
    for name, content in transform(args.root).items():
        if not args.check:
            (args.root / name).write_text(content, encoding="utf-8", newline="\n")
        print(("CHECK " if args.check else "PATCH ") + name)
if __name__ == "__main__":
    main()

