#!/usr/bin/env python3
"""A05 guest graphics compatibility and low-overhead, hardware-aware diagnostics."""
import argparse
from pathlib import Path
from a05_donor_profile import DONOR_SCAN, HWUI_SELECTION

def replace_once(source, old, new):
    if source.count(old) != 1 or new in source:
        raise ValueError(f"performance patch expected one anchor: {old[:100]!r}, got {source.count(old)}")
    return source.replace(old, new, 1)

# Applied before the guest's property batch, and tracked with the original
# session override/addition lists so return_to_oneui restores the real host.
HWUI_BLOCK = r'''    # A05's Mali-G52 implements GLES 3.2. The host OneOS app previously
    # hit a native Scudo/Skia Vulkan RenderThread abort on this GPU; this
    # guest also initializes Vulkan in SystemUI. Select hardware SkiaGL for
    # HWUI only, not CPU rendering, not SurfaceFlinger, codecs or games.
    A05_HWUI_GL_ACTIVE=0
    case "${ONEOS_PROFILE:-}" in
        a05-f|a05-m)
''' + HWUI_SELECTION + r'''
            if [ "$A05_HWUI_GL_WANTED" = 1 ] &&
               [ -f /vendor/lib64/egl/libGLES_mali.so ] &&
               [ ! -e /sys/class/kgsl/kgsl-3d0/gpu_model ]; then
                for a05_kv in debug.hwui.renderer=skiagl ro.hwui.use_vulkan=false; do
                    key=${a05_kv%%=*}; val=${a05_kv#*=}
                    drop_new "$key" || true
                    if getprop | grep -qF "[$key]: ["; then
                        hv=$(getprop "$key")
                        if [ "$hv" != "$val" ]; then
                            printf '%s=%s\n' "$key" "$hv" >> "$OVR" &&
                                "$RP" -n "$key" "$val" 2>/dev/null
                        fi
                    else
                        printf '%s=%s\n' "$key" "$val" >> "$NEW"
                    fi
                done
                A05_HWUI_GL_ACTIVE=1
            fi
            ;;
    esac
'''

GAMEWATCH_BLOCK = r'''# A05 OriginOS GameWatch is a donor performance monitor, not a game renderer.
# In report 5fed4914e236d0eb it repeatedly called missing IVPerf and tried to
# read vivo's absent /sys/rsc/cpucap_notif. Hide only this standalone package
# before PMS, when the hardware interface is missing. Never fake a HAL.
case "${ONEOS_PROFILE:-}" in
    a05-f|a05-m)
        if [ -f "$ROOTFS/system/framework/vivo-services.jar" ] &&
           [ ! -e /sys/rsc/cpucap_notif ] &&
           debloat_real_dirs /system/app/GameWatch; then
            a05_gw="$ROOTFS/system/app/GameWatch"
            a05_gw_apk="$a05_gw/GameWatch.apk"
            if [ -f "$a05_gw_apk" ] && [ ! -L "$a05_gw_apk" ] &&
               [ "$($BB find "$a05_gw" -maxdepth 1 -type f -name '*.apk' | wc -l)" = 1 ] &&
               $BB unzip -p "$a05_gw_apk" AndroidManifest.xml 2>/dev/null | tr -d '\000' |
                   grep -aq 'com\.vivo\.gamewatch'; then
                if $BB mount -t tmpfs -o ro,size=4k,mode=755 tmpfs "$a05_gw"; then
                    echo "A05 OriginOS: masked unsupported GameWatch vendor monitor (guest only)"
                fi
            fi
        fi
        ;;
esac

'''

# This is plain shell for execution inside the existing quoted diagnostics
# worker. Bounded, read-only and never assumes Qualcomm on a MediaTek host.
GPU_DIAG = r'''gpu_logged=0
if [ -r /sys/class/kgsl/kgsl-3d0/devfreq/cur_freq ]; then
    echo "gpu kgsl cur $(cat /sys/class/kgsl/kgsl-3d0/devfreq/cur_freq 2>/dev/null) max $(cat /sys/class/kgsl/kgsl-3d0/max_gpuclk 2>/dev/null)"
    gpu_logged=1
else
    for gd in /sys/class/devfreq/* /sys/class/misc/mali0/device/devfreq/*; do
        [ -d "$gd" ] && [ -r "$gd/cur_freq" ] || continue
        gn="$(readlink -f "$gd" 2>/dev/null) $(cat "$gd/name" 2>/dev/null)"
        case "$gn" in
            *mali*|*Mali*|*gpu*|*GPU*|*ged*)
                echo "gpu devfreq ${gd##*/} cur $(cat "$gd/cur_freq" 2>/dev/null) max $(cat "$gd/max_freq" 2>/dev/null)"
                gpu_logged=1
                break
                ;;
        esac
    done
    if [ "$gpu_logged" = 0 ]; then
        for gf in /sys/kernel/ged/hal/current_freqency /sys/kernel/ged/hal/current_frequency; do
            [ -r "$gf" ] || continue
            gv=$(cat "$gf" 2>/dev/null)
            [ -n "$gv" ] || continue
            echo "gpu MediaTek GED current $gv"
            gpu_logged=1
            break
        done
    fi
fi
[ "$gpu_logged" = 1 ] || echo "gpu frequency: no readable hardware counter (not a GPU failure)"'''

# A05: read-only extra precaution. HAL reported status NONE while skin reached
# 50.6 C in session aece9e14557c8c88. Return normally instead of releasing
# CPU/GPU caps or overriding thermal status. Do not rely on the diagnostics
# toggle or on the donor name; verify the guest namespace before Binder access.
THERMAL_GUARD = r"""if [ "$a05_thermal_guard" = 1 ] && [ -z "$req" ]; then
    a05_ns=$(cat "$a05_stage/guest_mntns" 2>/dev/null)
    a05_host_ns=$(readlink /proc/1/ns/mnt 2>/dev/null)
    a05_p=""
    if [ -n "$a05_ns" ] && [ -n "$a05_host_ns" ] && [ "$a05_ns" != "$a05_host_ns" ]; then
        for p in $(pidof system_server); do
            [ "$(readlink "/proc/$p/ns/mnt" 2>/dev/null)" = "$a05_ns" ] && { a05_p=$p; break; }
        done
    fi
    if [ -n "$a05_p" ]; then
        a05_skin=$(timeout 4 "$a05_bb" nsenter -t "$a05_p" -m /system/bin/sh /data/oneos_genv.sh /system/bin/dumpsys thermalservice 2>/dev/null |
            sed -n ' /Current temperatures from HAL/,/^[^[:space:]]/p' |
            sed -n 's/.*mValue=\([-0-9.]*\), mType=3, mName=[^,]*,.*/\1/p' |
            sort -nr | head -n 1)
        if printf '%s\n' "$a05_skin" | awk '/^[0-9]+([.][0-9]+)?$/ { if ($1 >= 48 && $1 <= 100) hot=1 } END { exit !hot }'; then
            echo "$(date) A05 thermal precaution: skin sensor $a05_skin C; returning to Android"
            req=thermal:a05-skin
        fi
    fi
fi"""

def embedded_shell(text):
    # Existing diagnostics worker is inside a double-quoted sh -c literal.
    return text.replace("\\", "\\\\").replace('"', '\\"').replace('$', '\\$')

def patch_prepare(source):
    anchor = "# Nothing of the guest on One UI's own partitions (host_part_mounts, top)."
    return replace_once(source, anchor, GAMEWATCH_BLOCK + anchor)

def patch_props(source):
    initial = '    echo "guest_props add: host set $(date +%T)"'
    source = replace_once(source, initial, initial + "\n" + DONOR_SCAN)
    retry = '    if [ ! -e /sys/class/kgsl/kgsl-3d0/gpu_model ] && [ "${ONEOS_GUEST_RE_RETRY:-0}" != 1 ]; then'
    source = replace_once(source, retry, retry[:-6] + ' &&\n       { [ "$A05_DONOR_SCAN" != 1 ] || [ "$A05_DONOR_RETRY" = 1 ]; }; then')
    anchor = '    echo "guest_props add: batch $(date +%T)"'
    source = replace_once(source, anchor, HWUI_BLOCK + anchor)
    after = '    echo "guest_props add: batch done $(date +%T)"'
    return replace_once(source, after, after + r'''
    if [ "$A05_HWUI_GL_ACTIVE" = 1 ]; then
        if [ "$(getprop debug.hwui.renderer)" = skiagl ] &&
           [ "$(getprop ro.hwui.use_vulkan)" = false ]; then
            echo "A05 graphics: HWUI hardware SkiaGL active; compositor and physical mode unchanged"
        else
            echo "!!! A05 graphics: requested HWUI GL properties did not both take"
        fi
    fi''')

def patch_switch(source):
    # Type 3 is Android Thermal HAL SKIN; MediaTek's real label is mtktsAP.
    # Read the hottest valid type-3 value. Never use CPU temperature as skin.
    # The two diagnostic readers only; leave other devices' heat worker alone.
    old = r"sed -n 's/.*mValue=\([-0-9.]*\), mType=[0-9]*, mName=SKIN,.*/\1/p' | head -n 1"
    new = r"sed -n 's/.*mValue=\([-0-9.]*\), mType=3, mName=[^,]*,.*/\1/p' | sort -nr | head -n 1"
    if source.count(old) != 3:
        raise ValueError("expected 3 exact thermal temperature readers")
    source = source.replace(old, new, 2)

    # The original heat worker interprets a cold sensor as permission to
    # release existing kernel/host caps and resets them to max at return.
    # On MTK A05 defer both frequency control and thermal status to the real
    # vendor/kernel (no writes, fake NONE status or disabled thermal HAL).
    anchor = 'if [ $HEAT_CAP = 1 ] || [ $GUEST_THERMAL_MAP = 1 ]; then'
    source = replace_once(source, anchor, r'''case "${ONEOS_PROFILE:-}" in
    a05-f|a05-m)
        HEAT_CAP=0; GUEST_THERMAL_MAP=0
        echo "A05 thermal policy: native HAL/kernel limits retained; no OneOS frequency or status override"
        ;;
esac
''' + anchor)

    # Never run the legacy performance handover worker on A05: it can lift
    # existing CPU/GPU limits. Native thermal and power HALs stay active.
    old = 'if [ "${ONEOS_HEAT_CAP:-1}" != 1 ]; then\n    STAGE="$STAGE" BB="$BB"'
    new = 'if [ "${ONEOS_HEAT_CAP:-1}" != 1 ] && ! case "${ONEOS_PROFILE:-}" in a05-f|a05-m) true ;; *) false ;; esac; then\n    STAGE="$STAGE" BB="$BB"'
    source = replace_once(source, old, new)
    # Read-only guest temperature guard inside the existing return watcher.
    anchor = 'SESSION_MAX="${ONEOS_SESSION_MAX:-0}"'
    source = replace_once(source, anchor, anchor + r"""
A05_THERMAL_GUARD=0
case "${ONEOS_PROFILE:-}" in a05-f|a05-m) A05_THERMAL_GUARD=1 ;; esac
""")
    anchor = r"""        t=0; total=0; dead=0; sfgone=0; prev_failed=0; homebase=0; wmbase=0; wmseen=0; sui=0"""
    source = replace_once(source, anchor, '        a05_thermal_guard=$A05_THERMAL_GUARD; a05_stage=$STAGE; a05_bb=$BB\n' + anchor)
    anchor = r"""            req=\$(getprop oneos.guest.powerctl)"""
    source = replace_once(source, anchor, anchor + "\n" + "\n".join("            " + line for line in embedded_shell(THERMAL_GUARD).splitlines()))
    # Keep full diagnostics when requested, but on a small host avoid
    # forcing a heavyweight WindowManager dump every 30 s.
    anchor = '# 0.5.51 (owner: "Disable all logs when we are talking live"): not with Full session logs off.'
    source = replace_once(source, anchor, anchor + r'''
A05_SAMPLE_INTERVAL=30; A05_TOP_PREFIX=''
case "${ONEOS_PROFILE:-}" in a05-f|a05-m) A05_SAMPLE_INTERVAL=60; A05_TOP_PREFIX='nice -n 10' ;; esac''')
    old = r'''            bl=\$(timeout 10 $BB nsenter -t \$P -m /system/bin/sh /data/oneos_genv.sh /system/bin/dumpsys window windows 2>/dev/null | grep -m 1 -o 'mBlurEnabled=[a-z]*' | sed 's/.*=//')'''
    source = replace_once(source, old, '            if [ $A05_SAMPLE_INTERVAL = 30 ]; then\n' + old + '\n            fi')
    source = replace_once(source, r'''        TOP=\$(timeout 10 top -b -n 1 -d 1 -m 6 -s 1 -o %CPU,PID,NAME 2>/dev/null)''',
        r'''        TOP=\$(timeout 10 $A05_TOP_PREFIX top -b -n 1 -d 1 -m 6 -s 1 -o %CPU,PID,NAME 2>/dev/null)
        if [ $A05_SAMPLE_INTERVAL = 60 ]; then
            echo \"\$(date +%T) memory_kB \$(grep -E '^(MemAvailable|MemTotal|SwapTotal|SwapFree):' /proc/meminfo | tr '\\n' ' ')\" >> \$T
            for a05_psi in cpu memory io; do
                [ -r /proc/pressure/\$a05_psi ] && echo \"\$(date +%T) PSI \$a05_psi \$(head -n 1 /proc/pressure/\$a05_psi)\" >> \$T
            done
        fi''')
    source = replace_once(source, r'''        s=\$((t0 + 30 - \$(date +%s))); [ \$s -gt 0 ] || s=1''',
        r'''        s=\$((t0 + $A05_SAMPLE_INTERVAL - \$(date +%s))); [ \$s -gt 0 ] || s=1''')
    source = source.replace("Session sampler: every 30 s to", "Session sampler: every $A05_SAMPLE_INTERVAL s to")
    source = source.replace("OneOS session sampler: every 30 s,", "OneOS session sampler: every $A05_SAMPLE_INTERVAL s,")
    source = source.replace("OneOS session sampler, one line every 30 s:", "OneOS session sampler, one line every $A05_SAMPLE_INTERVAL s:")

    old = r'''                      echo \"gpu cur \$(cat /sys/class/kgsl/kgsl-3d0/devfreq/cur_freq 2>&1) max \$(cat /sys/class/kgsl/kgsl-3d0/max_gpuclk 2>&1)\"'''
    source = replace_once(source, old, "\n".join("                      " + line for line in embedded_shell(GPU_DIAG).splitlines()))
    return source

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--root", type=Path, required=True)
    p.add_argument("--check", action="store_true")
    a = p.parse_args()
    out = []
    for n, f in (("oneos_switch.sh", patch_switch), ("guest_prepare.sh", patch_prepare), ("guest_props.sh", patch_props)):
        path = a.root / "switcher/assets" / n
        out.append((path, f(path.read_text())))
    for path, content in out:
        if not a.check:
            path.write_text(content, encoding="utf-8", newline="\n")
        print(("CHECK " if a.check else "PATCH ") + str(path))

if __name__ == "__main__":
    main()
