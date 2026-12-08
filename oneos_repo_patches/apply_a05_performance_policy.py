#!/usr/bin/env python3
"""A05 guest graphics compatibility and low-overhead, hardware-aware diagnostics."""
import argparse
import shlex
from pathlib import Path
from a05_donor_profile import DONOR_SCAN, HWUI_SELECTION
from a05_overlay_policy import patch_prepare as patch_overlay_prepare
from a05_frame_hook_policy import patch_prepare as patch_frame_hooks
import a05_native_pipeline as native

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

# Report aadd77dd5a62bba9: native Mali-G52 / SkiaGL worked, but
# client composition stalled for up to 1.6 seconds. Also reject donor
# display/codec format settings: the native gralloc rejected RGBA_1010102
# with encoder usage, while MediaTek AVC/HEVC components were available.
# Keep native HWC, GL/Vulkan capabilities, vendor codecs and actual panel mode.
GPU_COMPAT_BLOCK = r'''    A05_GPU_COMPAT_ACTIVE=0
    case "${ONEOS_PROFILE:-}" in
        a05-f|a05-m)
            if [ "$A05_DONOR_IMAGE" = originos7-pd2609ma ] &&
               [ "$A05_DONOR_VIVO" = 1 ] &&
               [ "$A05_HOST_GPU" = mali ]; then
                # These describe physical hardware, not the guest's UI.
                # Host values are already excluded from NEW by the importer.
                # If the host leaves a value absent, use the native default;
                # never import another panel/codec's advertised capabilities.
                for key in ro.surface_flinger.has_wide_color_display \
                           ro.surface_flinger.has_HDR_display \
                           ro.surface_flinger.default_composition_dataspace \
                           ro.surface_flinger.default_composition_pixel_format \
                           ro.surface_flinger.wcg_composition_dataspace \
                           ro.surface_flinger.wcg_composition_pixel_format \
                           debug.stagefright.ccodec debug.stagefright.omx_default_rank \
                           debug.stagefright.omx_default_rank.sw-audio media.settings.xml \
                           persist.graphics.egl debug.sf.enable_hwc_vds; do
                    if drop_new "$key"; then
                        echo "A05 GPU/media: ignored donor-only hardware setting $key"
                    fi
                done
                if [ "${ONEOS_GUEST_A05_BLUR:-1}" != 1 ]; then
                    key=ro.surface_flinger.supports_background_blur
                    drop_new "$key" || true
                    if grep -qxF "$key" "$HOST"; then
                        hv=$(getprop "$key")
                        if [ "$hv" != 0 ] && [ "$hv" != false ]; then
                            printf '%s=%s\n' "$key" "$hv" >> "$OVR" &&
                                "$RP" -n "$key" 0 2>/dev/null
                        fi
                    else
                        printf '%s=0\n' "$key" >> "$NEW"
                    fi
                fi
                A05_GPU_COMPAT_ACTIVE=1
            fi
            ;;
    esac
'''
GPU_COMPAT_VERIFY = r'''    if [ "$A05_GPU_COMPAT_ACTIVE" = 1 ]; then
        echo "A05 GPU/media: background blur=$(getprop ro.surface_flinger.supports_background_blur) composition format=$(getprop ro.surface_flinger.default_composition_pixel_format) wide gamut=$(getprop ro.surface_flinger.has_wide_color_display) codec2=$(getprop debug.stagefright.ccodec); host Mali/HWC and MediaTek codecs retained"
    fi
'''

# The 0.5.118 A05 report had 33 boot dex2oat invocations with -j8 and
# CPU PSI above 80%. Bound ART concurrency, not kernel clocks or CPU masks.
# Keep Android's native profile-guided background job and its idle/charging
# constraints. No forced speed compilation, cache deletion or fake cpusets.
ART_BLOCK = r'''    A05_ART_ACTIVE=0
    case "${ONEOS_PROFILE:-}" in
        a05-f|a05-m)
            if [ "$A05_DONOR_IMAGE" = originos7-pd2609ma ] &&
               [ "$A05_DONOR_VIVO" = 1 ] &&
               [ "${ONEOS_GUEST_A05_ART:-1}" = 1 ] &&
               [ -f "$STAGE/data/oneos_guest_artd" ]; then
                a05_art_prop() {
                    local key="$1" val="$2" mode="$3" hv current
                    # Host list reflects the original pre-guest properties.
                    # Guest-only entries are staged in NEW and restored by ADDED.
                    if grep -qxF "$key" "$HOST"; then
                        hv=$(getprop "$key")
                        current=$hv
                    else
                        hv=''
                        current=$(awk -v k="$key" 'index($0,k "=")==1 {v=substr($0,length(k)+2)} END {print v}' "$NEW")
                    fi
                    if [ "$mode" = cap ]; then
                        # Keep an already lower positive value; do not raise it.
                        case "$current" in
                            1|2|3) [ "$current" -le "$val" ] && val=$current ;;
                        esac
                    fi
                    if grep -qxF "$key" "$HOST"; then
                        [ "$hv" = "$val" ] && return 0
                        # Do not overwrite a key already tracked by another policy.
                        if [ -f "$OVR" ] && awk -v k="$key" 'index($0,k "=")==1 {found=1} END {exit !found}' "$OVR"; then
                            echo "A05 ART: $key already overridden, kept"
                            return 0
                        fi
                        printf '%s=%s\n' "$key" "$hv" >> "$OVR" || return 1
                        "$RP" -n "$key" "$val" 2>/dev/null
                    else
                        drop_new "$key" || true
                        printf '%s=%s\n' "$key" "$val" >> "$NEW"
                    fi
                }
                a05_art_prop dalvik.vm.boot-dex2oat-threads 3 cap
                a05_art_prop dalvik.vm.dex2oat-threads 3 cap
                a05_art_prop dalvik.vm.background-dex2oat-threads 2 cap
                a05_art_prop pm.dexopt.first-boot.concurrency 1 cap
                a05_art_prop pm.dexopt.boot-after-ota.concurrency 1 cap
                a05_art_prop pm.dexopt.boot-after-mainline-update.concurrency 1 cap
                a05_art_prop pm.dexopt.bg-dexopt.concurrency 1 cap
                a05_art_prop pm.dexopt.bg-dexopt speed-profile filter
                # Even an explicit legacy enable file must not trigger a full
                # speed pass on this profile; let Android own scheduling.
                touch "$STAGE/data/oneos_a05_native_dexopt"
                A05_ART_ACTIVE=1
            fi
            ;;
    esac
'''
ART_VERIFY = r'''    if [ "$A05_ART_ACTIVE" = 1 ]; then
        echo "A05 ART: boot threads=$(getprop dalvik.vm.boot-dex2oat-threads) normal=$(getprop dalvik.vm.dex2oat-threads) background=$(getprop dalvik.vm.background-dex2oat-threads) background concurrency=$(getprop pm.dexopt.bg-dexopt.concurrency) filter=$(getprop pm.dexopt.bg-dexopt)"
    fi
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

# Only read real SKIN (type 3) observations. The report showed HAL
# status NONE at 49.852 C. A return request must not depend on log settings,
# system_server having the parent mount namespace, or a fast Binder reply.
THERMAL_FUNCTIONS = r"""a05_hal_skin() {
    sed -n '/^[[:space:]]*Current temperatures from HAL/,/^[^[:space:]]/p' |
        sed -n 's/.*mValue=\([-0-9.]*\), mType=3, mName=[^,]*,.*/\1/p' |
        awk '/^[0-9]+([.][0-9]+)?$/ && $1 <= 100 {if (!seen || $1>max) max=$1; seen=1} END {if (seen) print max}'
}
a05_hot() {
    printf '%s\n' "$1" | awk '/^[0-9]+([.][0-9]+)?$/ && $1 >= 48 && $1 <= 100 {hot=1} END {exit !hot}'
}
a05_warm() {
    printf '%s\n' "$1" | awk '/^[0-9]+([.][0-9]+)?$/ && $1 >= 42 && $1 <= 100 {warm=1} END {exit !warm}'
}
a05_pick_skin() {
    # Preserve the hottest verified reading even when the other source is
    # absent or its Binder query fails. Output the value and its provenance.
    awk -v k="$1" -v h="$2" 'BEGIN {
        vk=(k ~ /^[0-9]+([.][0-9]+)?$/ && k+0 <= 100)
        vh=(h ~ /^[0-9]+([.][0-9]+)?$/ && h+0 <= 100)
        if (vk && (!vh || k+0 >= h+0)) print k, "kernel"
        else if (vh) print h, "HAL"
    }'
}
a05_fast_charging() {
    # Read-only Samsung charger state; never change the charger or its limits.
    a05_chg=/sys/class/power_supply/battery
    [ "$(timeout 2 cat "$a05_chg/status" 2>/dev/null)" = Charging ] || return 1
    [ "$(timeout 2 cat "$a05_chg/direct_charging_status" 2>/dev/null)" = 1 ] ||
        [ "$(timeout 2 cat "$a05_chg/charging_type" 2>/dev/null)" = PDIC_APDO ]
}
a05_kernel_skin() {
    # MediaTek A05 HAL identified mtktsAP as SKIN. Only use the exact
    # matching Linux thermal-zone type, if present, in millidegrees C.
    for a05_z in /sys/class/thermal/thermal_zone*; do
        [ -r "$a05_z/type" ] && [ -r "$a05_z/temp" ] || continue
        [ "$(cat "$a05_z/type" 2>/dev/null)" = mtktsAP ] || continue
        cat "$a05_z/temp" 2>/dev/null
    done | awk '/^[0-9]+$/ && $1 <= 100000 {if (!seen || $1>max) max=$1; seen=1} END {if (seen) printf "%.3f\n",max/1000}'
}
"""

THERMAL_SAMPLE = r"""a05_guest_skin() {
    a05_p=""
    # Takeover's recorded namespace is the strongest match. Some zygote
    # children have their own mount namespace; require the distinct guest
    # root device as well as a non-host namespace in that case.
    for a05_candidate in "$a05_takeover" $(pidof surfaceflinger 2>/dev/null) $(pidof system_server 2>/dev/null); do
        case "$a05_candidate" in ''|*[!0-9]*) continue ;; esac
        a05_candidate_ns=$(readlink "/proc/$a05_candidate/ns/mnt" 2>/dev/null)
        [ -n "$a05_candidate_ns" ] && [ "$a05_candidate_ns" != "$a05_host_ns" ] || continue
        if [ "$a05_candidate_ns" = "$a05_ns" ] ||
           { [ -n "$a05_rootdev" ] && [ -n "$a05_hostdev" ] && [ "$a05_rootdev" != "$a05_hostdev" ] &&
             [ "$(stat -L -c %d "/proc/$a05_candidate/root/" 2>/dev/null)" = "$a05_rootdev" ]; }; then
            a05_p=$a05_candidate
            break
        fi
    done
    [ -n "$a05_p" ] || return 0
    timeout 8 "$a05_bb" nsenter -t "$a05_p" -m /system/bin/sh /data/oneos_genv.sh /system/bin/dumpsys -t 5 thermalservice 2>/dev/null | a05_hal_skin
}
"""

# Read the actual host battery; never substitute missing values, change a
# cutoff, or intercept a real shutdown. Raw sysfs units are intentional:
# vendor drivers may differ, so the report preserves the original values.
BATTERY_READ = r"""a05_battery_read() (
    a05_battery_fields=''
    for a05_node in capacity voltage_now current_now temp status health present capacity_level charge_counter; do
        a05_path="/sys/class/power_supply/battery/$a05_node"
        a05_val=''
        if [ -r "$a05_path" ] && IFS= read -r a05_val < "$a05_path" 2>/dev/null && [ -n "$a05_val" ]; then
            a05_battery_fields="$a05_battery_fields $a05_node=$a05_val"
        else
            a05_battery_fields="$a05_battery_fields $a05_node=unavailable"
        fi
    done
    printf '%s A05 battery sysfs (%s):%s\n' "$(date '+%F %T')" "$1" "$a05_battery_fields"
)
"""

# Bound the whole snapshot, not each node. A delayed vendor sysfs read must
# never hold up the thermal watcher or the shutdown handover indefinitely.
BATTERY_SNAPSHOT = (
    'a05_battery_snapshot() {\n    timeout 2 sh -c ' +
    shlex.quote(BATTERY_READ + '\na05_battery_read "$1"') +
    ' battery "$1" || printf "%s A05 battery sysfs (%s): read timed out or failed\\n" "$(date +%T)" "$1"\n}\n'
)

THERMAL_WORKER = THERMAL_FUNCTIONS + THERMAL_SAMPLE + BATTERY_SNAPSHOT + r"""
a05_stage=$1; a05_bb=$2; a05_takeover=$3; a05_sample_dir=$4
echo $$ > /sys/fs/cgroup/cgroup.procs 2>/dev/null
a05_ns=$(cat "$a05_stage/guest_mntns" 2>/dev/null)
a05_host_ns=$(readlink /proc/1/ns/mnt 2>/dev/null)
a05_rootdev=$(cat "$a05_stage/guest_rootdev" 2>/dev/null)
a05_hostdev=$(stat -L -c %d /proc/1/root/ 2>/dev/null)
[ -n "$a05_ns" ] && [ -n "$a05_host_ns" ] && [ "$a05_ns" != "$a05_host_ns" ] || exit 0
a05_session_live() {
    [ ! -e "$a05_stage/data/oneos_rec_stop" ] &&
    [ "$(cat "$a05_stage/tmp/a05_thermal_session" 2>/dev/null)" = "$a05_sample_dir" ] &&
    [ "$(cat "$a05_stage/guest_mntns" 2>/dev/null)" = "$a05_ns" ]
}
while a05_session_live; do
    # A snapshot may run only on a positively cool observation. Invalidate
    # the previous permit before reading, not after a possibly slow HAL call.
    rm -f "$a05_sample_dir/cool"
    a05_k=$(a05_kernel_skin)
    a05_h=''
    if ! a05_hot "$a05_k"; then
        a05_h=$(a05_guest_skin)
    fi
    a05_observation=$(a05_pick_skin "$a05_k" "$a05_h")
    a05_skin=${a05_observation%% *}
    a05_session_live || exit 0
    if a05_hot "$a05_skin"; then
        # Unique per-session root-only directory. No property writes or
        # competing return script; the one existing watcher owns teardown.
        printf '%s\n' "$a05_observation" > "$a05_sample_dir/hot.tmp" &&
            mv "$a05_sample_dir/hot.tmp" "$a05_sample_dir/hot"
        exit 0
    fi
    a05_fast=0; a05_fast_charging && a05_fast=1
    a05_session_live || exit 0
    printf '%s A05 skin monitor: %s fast_charging=%s\n' "$(date '+%F %T')" "${a05_observation:-unavailable}" "$a05_fast" >> "$a05_stage/auto_return.log"
    if [ -n "$a05_observation" ] && ! a05_warm "$a05_skin" && [ "$a05_fast" = 0 ]; then
        date +%s > "$a05_sample_dir/cool.tmp" &&
            mv "$a05_sample_dir/cool.tmp" "$a05_sample_dir/cool"
    fi
    a05_battery_snapshot session >> "$a05_stage/auto_return.log"
    sleep 10
done
"""

THERMAL_REQUEST = r"""if { [ -z "$req" ] || [ "$req" = ksud:soft-reboot ]; } && [ -n "$a05_sample_dir" ] && [ -f "$a05_sample_dir/hot" ]; then
    echo "$(date) A05 thermal precaution: skin $(cat "$a05_sample_dir/hot") C; returning to Android"
    req=thermal:a05-skin
fi"""

DIAG_GATE = r"""a05_run_diag=1
case "$a05_battery_profile" in
    a05-f|a05-m)
        a05_checked=''
        [ -n "$a05_sample_dir" ] && a05_checked=$(cat "$a05_sample_dir/cool" 2>/dev/null)
        # Never trust an old permit, including one left by a failed monitor.
        a05_now=$(date +%s)
        case "$a05_checked" in
            ''|*[!0-9]*) a05_checked=0 ;;
        esac
        if { [ "$dname" != 90 ] && [ "$dname" != final ]; } ||
           [ "$a05_checked" -gt "$a05_now" ] ||
           [ "$a05_checked" -lt "$((a05_now - 25))" ]; then
            a05_run_diag=0
            [ -z "$dname" ] || echo "$(date) A05: skipped optional diagnostic snapshot $dname (early boot or not confirmed cool)"
        fi ;;
esac"""

def embedded_shell(text):
    # Existing diagnostics worker is inside a double-quoted sh -c literal.
    return text.replace("\\", "\\\\").replace('"', '\\"').replace('$', '\\$')

def patch_prepare(source):
    anchor = "# Nothing of the guest on One UI's own partitions (host_part_mounts, top)."
    source = replace_once(source, anchor, GAMEWATCH_BLOCK + native.PREPARE + anchor)
    # The legacy optional all-app pass starts after two minutes even while
    # actively using the phone. For this measured profile use ART Service's
    # native scheduler instead; do not touch other phones or guest images.
    marker = 'cat > "$STAGE/data/local/tmp/app_storage_loop.sh" <<\'APPLOOP\''
    source = replace_once(source, marker, 'rm -f "$STAGE/data/oneos_a05_native_dexopt"\n' + marker)
    legacy = 'if [ $up -eq 12 ] && [ -f /data/oneos_dexopt.enable ]; then'
    source = replace_once(source, legacy, r'''if [ $up -eq 12 ] && [ -f /data/oneos_dexopt.enable ] &&
       [ ! -f /data/oneos_a05_native_dexopt ]; then''')
    return patch_frame_hooks(patch_overlay_prepare(source))

def patch_props(source):
    initial = '    echo "guest_props add: host set $(date +%T)"'
    source = replace_once(source, initial, initial + "\n" + DONOR_SCAN)
    retry = '    if [ ! -e /sys/class/kgsl/kgsl-3d0/gpu_model ] && [ "${ONEOS_GUEST_RE_RETRY:-0}" != 1 ]; then'
    source = replace_once(source, retry, retry[:-6] + ' &&\n       { [ "$A05_DONOR_SCAN" != 1 ] || [ "$A05_DONOR_RETRY" = 1 ]; }; then')
    anchor = '    echo "guest_props add: batch $(date +%T)"'
    # Do not force enable blur before the A05 lightweight policy below.
    blur = '    if [ "${ONEOS_GUEST_BLUR:-1}" = 1 ]; then'
    source = replace_once(source, blur, r'''    A05_FORCE_BLUR=1
    case "${ONEOS_PROFILE:-}" in
        a05-f|a05-m)
            if [ "$A05_DONOR_IMAGE" = originos7-pd2609ma ] &&
               [ "$A05_DONOR_VIVO" = 1 ] && [ "$A05_HOST_GPU" = mali ] &&
               [ "${ONEOS_GUEST_A05_BLUR:-1}" != 1 ]; then
                A05_FORCE_BLUR=0
            fi
            ;;
    esac
    if [ "$A05_FORCE_BLUR" = 1 ] && [ "${ONEOS_GUEST_BLUR:-1}" = 1 ]; then''')
    source = replace_once(source, anchor, HWUI_BLOCK + GPU_COMPAT_BLOCK + ART_BLOCK + anchor)
    after = '    echo "guest_props add: batch done $(date +%T)"'
    return replace_once(source, after, after + '\n' + GPU_COMPAT_VERIFY + ART_VERIFY + r'''
    if [ "$A05_HWUI_GL_ACTIVE" = 1 ]; then
        if [ "$(getprop debug.hwui.renderer)" = skiagl ] &&
           [ "$(getprop ro.hwui.use_vulkan)" = false ]; then
            echo "A05 graphics: HWUI hardware SkiaGL active; compositor and physical mode unchanged"
        else
            echo "!!! A05 graphics: requested HWUI GL properties did not both take"
        fi
    fi''')

def patch_switch(source):
    native_anchor = 'echo "Preflight passed (ONEOS_APP=$APP, profile ${ONEOS_PROFILE:-none}, busybox $BB, resetprop $RP, mount namespace $SELF_NS)"'
    source = replace_once(source, native_anchor, native_anchor + "\n" + native.HOST_CAPTURE)
    # Keep explicit full logs, but let foreground graphics and services win
    # CPU contention during the A05's expensive guest startup. nice execs
    # logcat, so the existing exact process-match/cleanup remains valid.
    source = replace_once(source, 'LOGCAT_HEAD=0', r'''LOGCAT_HEAD=0
A05_LOG_PREFIX=''
case "$ONEOS_PROFILE" in a05-f|a05-m) A05_LOG_PREFIX='nice -n 5' ;; esac''')
    for buffers in ("all", "main,system,crash,events,radio"):
        old = f'"logcat -b {buffers} -v threadtime -f $LOGS/boot.log'
        source = replace_once(source, old, f'"$A05_LOG_PREFIX logcat -b {buffers} -v threadtime -f $LOGS/boot.log')
    source = replace_once(source, '$BB setsid logcat -b all -v threadtime -f $LOGS/boot.log',
                          '$BB setsid $A05_LOG_PREFIX logcat -b all -v threadtime -f $LOGS/boot.log')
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
    # Refuse a hot switch before shutting down any host services. No
    # synthetic temperatures, and an unavailable sensor is not a hot result.
    anchor = 'echo "Preflight passed (ONEOS_APP=$APP, profile ${ONEOS_PROFILE:-none}, busybox $BB, resetprop $RP, mount namespace $SELF_NS)"'
    source = replace_once(source, anchor, THERMAL_FUNCTIONS + r"""
case "${ONEOS_PROFILE:-}" in
    a05-f|a05-m)
        # 1acc6d242de69294: while PPS charging, the guest reached 48.063 C
        # in four minutes and had to return via a reboot. Don't start a
        # demanding takeover on a warm device or during active fast charge.
        if a05_fast_charging; then
            refuse "A05 thermal precaution: fast charging is active. Unplug and let the phone cool before switching."
        fi
        a05_pre_k=$(a05_kernel_skin)
        a05_pre_h=''
        if ! a05_hot "$a05_pre_k"; then
            a05_pre_h=$(timeout 8 /system/bin/dumpsys -t 5 thermalservice 2>/dev/null | a05_hal_skin)
        fi
        a05_pre_observation=$(a05_pick_skin "$a05_pre_k" "$a05_pre_h")
        a05_pre_skin=${a05_pre_observation%% *}
        if [ -z "$a05_pre_observation" ]; then
            refuse "A05 thermal precaution: skin sensor unavailable. Can't verify that the phone is cool."
        fi
        if a05_warm "$a05_pre_skin"; then
            refuse "A05 thermal precaution: skin $a05_pre_skin C. Let the phone cool before switching."
        fi
        ;;
esac
""" + anchor)
    # Snapshot before Android services are stopped. Use the same published
    # last-session log even when optional full session logging is disabled.
    anchor = 'echo "preflight: switch start $(date +%T)"'
    source = replace_once(source, anchor, BATTERY_SNAPSHOT + r"""
case "${ONEOS_PROFILE:-}" in
    a05-f|a05-m)
        a05_battery_snapshot host-before-switch >> "$STAGE/auto_return.log"
        a05_host_battery=$(timeout 2 /system/bin/dumpsys -t 1 battery 2>/dev/null |
            sed -n -E 's/^ *([A-Za-z]+ powered: (true|false)|present: (true|false)|(status|health|level|scale|voltage|temperature|Charge counter|charge counter|capacity level): [-0-9]+)$/\1/p' |
            head -n 20 | tr '\n' ' ')
        printf 'A05 Android battery service before switch: %s\n' "${a05_host_battery:-no answer}" >> "$STAGE/auto_return.log"
        ;;
esac
""" + anchor)
    anchor = 'if [ "$RETURN_MAX" -gt 0 ]; then'
    source = replace_once(source, anchor, r"""
A05_THERMAL_DIR=""
case "${ONEOS_PROFILE:-}" in
    a05-f|a05-m)
        # Keep a safe return watcher even for command-line sessions.
        [ "$RETURN_MAX" -gt 0 ] || RETURN_MAX=600
        A05_THERMAL_DIR=$($BB mktemp -d "$STAGE/tmp/a05-thermal.XXXXXX")
        if [ -n "$A05_THERMAL_DIR" ] && [ -d "$A05_THERMAL_DIR" ]; then
            printf '%s\n' "$A05_THERMAL_DIR" > "$STAGE/tmp/a05_thermal_session"
            $BB sh -c "
""" + embedded_shell(THERMAL_WORKER) + r"""
" a05-thermal "$STAGE" "$BB" "$TAKEOVER_PID" "$A05_THERMAL_DIR" </dev/null >/dev/null 2>&1 &
            echo "A05 thermal precaution: independent skin monitor armed (48 C)"
        else
            echo "!!! A05 thermal precaution: could not create monitor state"
        fi
        ;;
esac
""" + anchor)
    anchor = r"""        t=0; total=0; dead=0; sfgone=0; prev_failed=0; homebase=0; wmbase=0; wmseen=0; sui=0"""
    source = replace_once(source, anchor,
        embedded_shell(BATTERY_SNAPSHOT) + '        a05_sample_dir=$A05_THERMAL_DIR\n' +
        '        a05_battery_profile=${ONEOS_PROFILE:-none}\n' + anchor)
    anchor = r"""                    shutdown*)
                        lit=0"""
    source = replace_once(source, anchor, r"""                    shutdown*)
                        case \"\$a05_battery_profile\" in
                            a05-f|a05-m) a05_battery_snapshot shutdown-request ;;
                        esac
                        lit=0""")
    # Expand the existing filtered dump, not a second Binder call. Include
    # absent/critical health evidence, charger state, and charge counter.
    source = replace_once(source,
        r"([A-Za-z]+ powered: true|(status|health|level|voltage|temperature): [-0-9]+)" + r"\$/\1/p' | head -n 12 |",
        r"([A-Za-z]+ powered: (true|false)|present: (true|false)|(status|health|level|scale|voltage|temperature|Charge counter|charge counter|capacity level): [-0-9]+)" + r"\$/\1/p' | head -n 20 |")
    # Capture battery-specific reasons already present in existing logcat reads.
    anchor = "                WHO='ShutdownThread|ShutdownActivity|GlobalActions|RescueParty|PowerManagerService.*([Rr]eboot|[Ss]hutdown|goToSleep)|[Ss]hut ?down|[Pp]ower ?[Oo]ff|[Oo]verheat|[Hh]igh ?[Tt]emp|[Ll]ow ?[Bb]att'"
    source = replace_once(source, anchor, anchor + r"""
                case \"\$a05_battery_profile\" in
                    a05-f|a05-m) WHO=\"\$WHO|[Bb]attery.*([Cc]ritical|[Vv]oltage|[Ss]hut.?down)|[Cc]apacity[Ll]evel|mChgShutVbat\" ;;
                esac""")
    anchor = r"""            while [ \$i -lt 10 ] && [ -z \"\$(getprop oneos.guest.powerctl)\" ]; do"""
    source = replace_once(source, anchor, anchor + r"""
                [ -n \"\$a05_sample_dir\" ] && [ -f \"\$a05_sample_dir/hot\" ] && break""")
    anchor = r"""            req=\$(getprop oneos.guest.powerctl)"""
    source = replace_once(source, anchor, anchor + "\n" + "\n".join("            " + line for line in embedded_shell(THERMAL_REQUEST).splitlines()) + r"""
            if [ \"\$req\" = thermal:a05-skin ]; then
                # Skip extra logcat and Binder dumps on a hot return.
                exec /system/bin/sh $STAGE/return_to_oneui.sh a05-thermal
            fi""")
    # Keep the optional multi-service snapshots from competing with A05's
    # boot/thermal handover. The regular capture (when requested) and the
    # independent read-only temperature and battery monitor are unaffected.
    anchor = embedded_shell(r'''            if [ -n "$dname" ]; then (
                SFP=$(pidof surfaceflinger | awk '{print $1}')''')
    source = replace_once(source, anchor,
        "\n".join("            " + line for line in embedded_shell(DIAG_GATE).splitlines()) +
        "\n" + embedded_shell(r'''            if [ -n "$dname" ] && [ "$a05_run_diag" = 1 ]; then (
                SFP=$(pidof surfaceflinger | awk '{print $1}')'''))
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

def patch_return(source):
    anchor = '# Hold the panel awake before its framework is removed, not only once Gate A'
    source = replace_once(source, anchor, r'''if [ "$1" = a05-thermal ]; then
    touch "$S/data/oneos_rec_stop" 2>/dev/null
fi
''' + anchor)
    anchor = 'DR=$S/diag_return'
    source = replace_once(source, anchor, 'if [ "$1" != a05-thermal ]; then\n' + anchor)
    anchor = '# servicemanager logs to the kernel log, not logcat:'
    source = replace_once(source, anchor, 'else\n    echo "A05 thermal return: skipping optional return-time diagnostics"\nfi\n\n' + anchor)
    return source

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--root", type=Path, required=True)
    p.add_argument("--check", action="store_true")
    a = p.parse_args()
    out = []
    for n, f in (("oneos_switch.sh", patch_switch), ("guest_prepare.sh", patch_prepare), ("guest_props.sh", patch_props), ("return_to_oneui.sh", patch_return)):
        path = a.root / "switcher/assets" / n
        out.append((path, f(path.read_text())))
    for path, content in out:
        if not a.check:
            path.write_text(content, encoding="utf-8", newline="\n")
        print(("CHECK " if a.check else "PATCH ") + str(path))

if __name__ == "__main__":
    main()
