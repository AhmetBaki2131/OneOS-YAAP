#!/usr/bin/env python3
"""A05F/M guest-only hardware/service policy, applied after existing patches."""
import argparse
from pathlib import Path

SWITCH_ANCHOR = 'echo "Preflight passed (ONEOS_APP=$APP, profile ${ONEOS_PROFILE:-none}, busybox $BB, resetprop $RP, mount namespace $SELF_NS)"\n\n'
PREPARE_ANCHOR = "# Nothing of the guest on One UI's own partitions (host_part_mounts, top)."

SWITCH_BLOCK = r"""# A05 hardware policy: before stopping the host framework, snapshot its actual
# feature list. Never infer the sensor set from the donor phone or guest props.
# All values passed to the guest are fixed feature identifiers, not host output.
ONEOS_A05_ABSENT_FEATURES=''
case "${ONEOS_PROFILE:-}" in
    a05-f|a05-m)
        # Both A05 variants lack physical NFC/IR/UWB/fingerprint/eSIM hardware.
        # Keep real proximity, light and accelerometer; leave camera/radio/audio intact.
        ONEOS_A05_ABSENT_FEATURES="android.hardware.nfc android.hardware.nfc.hce android.hardware.nfc.hcef android.hardware.nfc.any android.hardware.nfc.beam android.hardware.nfc.ese android.hardware.nfc.uicc android.hardware.consumerir android.hardware.uwb android.hardware.fingerprint android.hardware.telephony.euicc android.hardware.telephony.euicc.mep android.hardware.sensor.hinge_angle"
        if A05_HOST_FEATURES=$(timeout 8 /system/bin/pm list features 2>/dev/null) &&
           printf '%s\n' "$A05_HOST_FEATURES" | cut -d= -f1 | grep -qx 'feature:android.hardware.touchscreen'; then
            for a05_feature in android.hardware.biometrics.face android.hardware.sensor.gyroscope \
                android.hardware.sensor.compass android.hardware.sensor.barometer \
                android.hardware.sensor.relative_humidity android.hardware.sensor.ambient_temperature \
                android.hardware.sensor.heart_rate android.hardware.sensor.heart_rate.ecg \
                android.hardware.sensor.hifi_sensors android.hardware.sensor.dynamic.head_tracker \
                android.hardware.sensor.accelerometer_limited_axes android.hardware.sensor.gyroscope_limited_axes; do
                if ! printf '%s\n' "$A05_HOST_FEATURES" | cut -d= -f1 | grep -qxF "feature:$a05_feature"; then
                    ONEOS_A05_ABSENT_FEATURES="$ONEOS_A05_ABSENT_FEATURES $a05_feature"
                fi
            done
            echo "A05 hardware: host feature probe succeeded (existing sensors retained)"
        else
            echo "A05 hardware: host feature probe unavailable; fixed hardware exclusions only"
        fi
        unset A05_HOST_FEATURES
        # These are optional OneOS donor-specific bridges, not host HAL services.
        export ONEOS_GUEST_FORM=phone ONEOS_GUEST_FOLD=off ONEOS_COVER_TSP=0
        export ONEOS_GUEST_FOLD_CONTINUE=0 ONEOS_GUEST_UNFOLD_PORTRAIT=0
        export ONEOS_GUEST_COMPACT_WINDOW=0 ONEOS_GUEST_WALLPAPER_GRID=0
        export ONEOS_GUEST_FOLD_CUTOUT=0 ONEOS_GUEST_VIVO_FOLD=0
        export ONEOS_GUEST_BIOMETRICS=0 ONEOS_GUEST_FP_OWN=0
        export ONEOS_GUEST_NFC_APP=0 ONEOS_GUEST_ESIM_MANAGER=0
        export ONEOS_GUEST_REVERSE_WIRELESS=0 ONEOS_GUEST_CHARGING_BRIDGE=0
        export ONEOS_GUEST_AOD=0 ONEOS_GUEST_PANORAMIC_AOD=0 ONEOS_GUEST_DT2W_AOD=0 ONEOS_GUEST_VIVO_AOD=0
        export ONEOS_GUEST_HOVER_PROX=0 ONEOS_GUEST_CAM_SENSORS=0
        # The A05 is LTE-only, has no separate Essential Key, UDFPS,
        # or OLED always-on screen. Do not load those optional donor paths.
        export ONEOS_GUEST_5G=0 ONEOS_GUEST_DUAL_5G=0
        export ONEOS_GUEST_ESSENTIAL_KEY=0 ONEOS_GUEST_NT_ESSENTIAL_KEY=0
        export ONEOS_GUEST_GLYPH=0 ONEOS_GUEST_FP_SEH_NOLHBM=0
        export ONEOS_GUEST_FP_TOUCHWATCH=0 ONEOS_GUEST_FP_WAVE=0
        export ONEOS_GUEST_DOZE=0
        # Do not start the extra injected sound-effect process on this host.
        # Native audio, MusicFX, speakers and Bluetooth remain available.
        export ONEOS_GUEST_DOLBY=0 ONEOS_GUEST_DUAL_SPK=0
        case " $ONEOS_A05_ABSENT_FEATURES " in
            *" android.hardware.biometrics.face "*) export ONEOS_GUEST_FACE_HAL_CAMERA=0 ;;
        esac
        # NT_GLYPH deliberately stays unchanged: its simulation prevents a
        # tight retry loop even without any physical Glyph light hardware.
        # 0.5.103 A05 session: AnimationServer.INSTANCE null caused launcher stalls.
        # Restore native transitions with a bounded retry policy, not GPU/blur changes.
        export ONEOS_GUEST_VIVO_NRT=1 ONEOS_GUEST_VIVO_BLUR=0
        export ONEOS_GUEST_VIVO_NRT_ATTEMPTS=3 ONEOS_GUEST_VIVO_NRT_RETRY=5
        # Samsung stereo amplifier is absent on the A05; its probe scanned
        # vendor libraries at a full CPU core during the same session.
        # Keep upstream's proven exclusions of donor-only algorithm daemons
        # and Qualcomm rendering extensions; leave normal HWUI/GLES intact.
        export ONEOS_GUEST_VIVO_EXTRAS=0 ONEOS_GUEST_OEM_NFC=0
        export ONEOS_GUEST_UNIRENDER=0 ONEOS_GUEST_WINGCAM=0
        # On a custom AOSP host the optional Samsung camera payload expects
        # One UI's different camera binder ABI. Keep the guest's native camera.
        if [ ! -f /system/priv-app/imsservice/imsservice.apk ]; then
            export ONEOS_GUEST_SAMSUNG_CAMERA=0
            echo "A05 hardware: optional Samsung camera injection disabled on AOSP"
        fi
        echo "A05 hardware: unsupported donor features:$ONEOS_A05_ABSENT_FEATURES"
        ;;
esac
export ONEOS_A05_ABSENT_FEATURES

"""
PREPARE_BLOCK = r"""
# Suppress donor feature declarations before PackageManager/SystemServer runs.
# SystemConfig processes unavailable-feature after all feature XML.
# The base image, original host permissions and all HAL binaries stay untouched.
case "${ONEOS_PROFILE:-}" in
    a05-f|a05-m)
        # OriginOS 7 PD2609: com.pemPieProcess (com.vivo.pem) continually
        # crashes on a Samsung kernel. Mask only its verified standalone APK.
        if [ -f "$ROOTFS/system/framework/vivo-services.jar" ] &&
           debloat_real_dirs /system/app/PowerEffectManager; then
            a05_pem="$ROOTFS/system/app/PowerEffectManager"
            a05_pem_apk="$a05_pem/PowerEffectManager.apk"
            if [ -f "$a05_pem_apk" ] && [ ! -L "$a05_pem_apk" ] &&
               [ "$($BB find "$a05_pem" -maxdepth 1 -type f -name '*.apk' | wc -l)" = 1 ] &&
               $BB unzip -p "$a05_pem_apk" AndroidManifest.xml 2>/dev/null | tr -d '\000' |
                   grep -aq 'com\.vivo\.pem'; then
                if $BB mount -t tmpfs -o ro,size=4k,mode=755 tmpfs "$a05_pem"; then
                    echo "A05 OriginOS: masked crashing donor PowerEffectManager (guest only)"
                fi
            fi
        fi
        # 0.5.106 A05 report: the recurring com.pemPieProcess is
        # actually com.vivo.pie in Libra.apk, not PowerEffectManager.
        # The process is a donor performance monitor; it crashed four times
        # reading the missing Vivo kernel counters. Mask that exact APK.
        if [ -f "$ROOTFS/system/framework/vivo-services.jar" ] &&
           debloat_real_dirs /system/app/Libra; then
            a05_pie="$ROOTFS/system/app/Libra"
            a05_pie_apk="$a05_pie/Libra.apk"
            if [ -f "$a05_pie_apk" ] && [ ! -L "$a05_pie_apk" ] &&
               [ "$($BB find "$a05_pie" -maxdepth 1 -type f -name '*.apk' | wc -l)" = 1 ] &&
               $BB unzip -p "$a05_pie_apk" AndroidManifest.xml 2>/dev/null | tr -d '\000' |
                   grep -aq 'com\.vivo\.pie'; then
                if $BB mount -t tmpfs -o ro,size=4k,mode=755 tmpfs "$a05_pie"; then
                    echo "A05 OriginOS: masked crashing Libra (com.vivo.pie, guest only)"
                fi
            fi
        fi
        # OxygenOS's persistent NfcNci is a confirmed donor-HAL crash loop.
        # Apply the same read-only hide on A05 across other donors, but only
        # to standalone NFC/IR packages, never an APEX or a shared folder.
        for a05_partition in /system /system_ext /system/system_ext /product /system/product /my_product; do
            for a05_kind in app priv-app; do
                for a05_app in NfcNci NfcNciApex ConsumerIRApp MiRemote MiRemoteController RemoteController; do
                    a05_path="$a05_partition/$a05_kind/$a05_app"
                    debloat_real_dirs "$a05_path" || continue
                    a05_dir="$ROOTFS$a05_path"
                    a05_count=$($BB find "$a05_dir" -maxdepth 1 -type f -name '*.apk' | wc -l)
                    [ "$a05_count" = 1 ] || continue
                    for a05_apk in "$a05_dir"/*.apk; do
                        [ -f "$a05_apk" ] && [ ! -L "$a05_apk" ] || continue
                        $BB unzip -p "$a05_apk" AndroidManifest.xml 2>/dev/null | tr -d '\000' |
                            grep -aqE 'com\.android\.nfc|com\.oplus\.consumerIRApp|com\.duokan\.phone\.remotecontroller' || continue
                        if $BB mount -t tmpfs -o ro,size=4k,mode=755 tmpfs "$a05_dir"; then
                            echo "A05 hardware: hid standalone unsupported NFC/IR package $a05_path"
                        fi
                    done
                done
            done
        done
        # Apply the confirmed OriginOS PD2609 component policy during
        # package scanning, not after persistent apps have already crashed.
        # SystemConfig's component-override is consumed by ScanPackageUtils
        # before those services can start; no modified APK or signature.
        a05_camera=0; a05_video=0
        a05_exact_manifest() {
            debloat_real_dirs "$1" || return 1
            a05_manifest_apk="$ROOTFS$1/$2"
            [ -f "$a05_manifest_apk" ] && [ ! -L "$a05_manifest_apk" ] || return 1
            a05_manifest=$($BB unzip -p "$a05_manifest_apk" AndroidManifest.xml 2>/dev/null | tr -d '\000')
            # AXML can use a relative or an absolute component name.
            printf '%s' "$a05_manifest" | grep -aqF "$3" || return 1
            printf '%s' "$a05_manifest" | grep -aqF "$4"
        }
        if [ -f "$ROOTFS/system/framework/vivo-services.jar" ] &&
           [ -f "$STAGE/.oneos_stage" ] && [ ! -L "$STAGE/.oneos_stage" ] &&
           grep -Eq '^  "image": "originos7-pd2609ma",$' "$STAGE/.oneos_stage"; then
            if a05_exact_manifest /system/app/VivoDaemonService VivoDaemonService.apk com.vivo.daemonService .cameraaction.server.CameraActionService; then
                a05_camera=1
            else
                echo "!!! A05 OriginOS: CameraAction manifest not verified; preboot override skipped"
            fi
            if a05_exact_manifest /system/app/LiveWallpaperBox LiveWallpaperBox.apk com.vivo.livewallpaper.box .wallpaper.KeyguardSlide &&
               debloat_real_dirs /system/media/wallpaper/PD2609 &&
               "$BB" find "$ROOTFS/system/media/wallpaper/PD2609" -maxdepth 1 -type f -name '*.jpg' | grep -q .; then
                a05_video=1
            else
                echo "!!! A05 OriginOS: KeyguardSlide manifest or static wallpaper not verified; preboot override skipped"
            fi
            unset a05_manifest
        fi
        A05_PERM="$ROOTFS/system/etc/permissions"
        A05_XML=oneos-a05-unavailable.xml
        if [ -n "${ONEOS_A05_ABSENT_FEATURES:-}" ] &&
           debloat_real_dirs /system/etc/permissions &&
           [ ! -e "$A05_PERM/$A05_XML" ] && [ ! -L "$A05_PERM/$A05_XML" ]; then
            A05_WORK=$(mktemp -d "$STAGE/tmp/a05-features.XXXXXX")
            if [ -n "$A05_WORK" ] && [ -d "$A05_WORK" ]; then
                {
                    printf '%s\n' '<?xml version="1.0" encoding="utf-8"?>' '<permissions>'
                    for a05_feature in $ONEOS_A05_ABSENT_FEATURES; do
                        case "$a05_feature" in
                            android.hardware.*)
                                case "$a05_feature" in *[!a-zA-Z0-9._]*) continue ;; esac
                                printf '    <unavailable-feature name="%s" />\n' "$a05_feature" ;;
                        esac
                    done
                    if [ "$a05_camera" = 1 ]; then
                        printf '%s\n' '    <component-override package="com.vivo.daemonService">' \
                            '        <component class="com.vivo.daemonService.cameraaction.server.CameraActionService" enabled="false" />' \
                            '    </component-override>'
                    fi
                    if [ "$a05_video" = 1 ]; then
                        printf '%s\n' '    <component-override package="com.vivo.livewallpaper.box">' \
                            '        <component class="com.vivo.livewallpaper.box.wallpaper.KeyguardSlide" enabled="false" />' \
                            '    </component-override>'
                    fi
                    printf '%s\n' '</permissions>'
                } > "$A05_WORK/$A05_XML"
                if chmod 644 "$A05_WORK/$A05_XML" &&
                   $BB chcon u:object_r:system_file:s0 "$A05_WORK/$A05_XML" &&
                   farm_dir "$A05_PERM" "$A05_WORK/permissions" "$A05_XML" &&
                   $BB mount --bind "$A05_WORK/$A05_XML" "$A05_PERM/$A05_XML" &&
                   cmp -s "$A05_WORK/$A05_XML" "$A05_PERM/$A05_XML"; then
                    echo "A05 hardware: unavailable-feature XML mounted in the guest only"
                    if [ "$a05_camera$a05_video" != 00 ]; then
                        echo "A05 OriginOS: preboot component XML verified (camera=$a05_camera video=$a05_video)"
                    fi
                else
                    echo "!!! A05 hardware: unable to mount feature exclusions; check mount diagnostics"
                fi
            else
                echo "!!! A05 hardware: could not create feature overlay work directory"
            fi
        else
            echo "!!! A05 hardware: feature snapshot or real guest permissions folder unavailable"
        fi
        ;;
esac

"""

def replace_once(source, anchor, replacement):
    if source.count(anchor) != 1 or replacement in source:
        raise ValueError("A05 hardware policy expected one unpatched anchor: " + anchor[:80])
    return source.replace(anchor, replacement)

def patch_switch(source):
    result = replace_once(source, SWITCH_ANCHOR, SWITCH_ANCHOR + SWITCH_BLOCK)
    # Do not produce an empty success file if the comma-separated buffer
    # option is rejected by a host logcat. Use separate buffer arguments,
    # record stderr and fall back to the crash buffer. The return remains bounded.
    old = 'timeout 15 logcat -b main,system,crash -d -t 6000 > $STAGE/guest_death_logcat.log 2>/dev/null'
    new = (r'timeout 8 logcat -b crash -b system -b main -d -t 6000 > $STAGE/guest_death_logcat.log 2>$STAGE/guest_death_capture.log'
           '\n                    [ -s $STAGE/guest_death_logcat.log ] || timeout 4 logcat -b crash -d -t 1000 > $STAGE/guest_death_logcat.log 2>>$STAGE/guest_death_capture.log')
    return replace_once(result, old, new)

def patch_prepare(source):
    result = replace_once(source, PREPARE_ANCHOR, PREPARE_BLOCK + PREPARE_ANCHOR)
    # Existing upstream code adds feature declarations but never removes the
    # original donor's LTE-incompatible NR declarations. Filter only exact
    # self-closing tags from the guest copy, not unrelated Oplus features.
    anchor = r'''    { grep -v '</oplus-config>' "$FEAT"
      for f in $ADDED; do echo "    <oplus-feature name=\"$f\"/>"; done'''
    replacement = r'''    { case "${ONEOS_PROFILE:-}" in
          a05-f|a05-m)
              sed -e '/<\/oplus-config>/d' \
                  -e '/^[[:space:]]*<oplus-feature name="oplus\.software\.radio\.support_5g"[[:space:]]*\/>[[:space:]]*$/d' \
                  -e '/^[[:space:]]*<oplus-feature name="oplus\.software\.radio\.support_dual_nr"[[:space:]]*\/>[[:space:]]*$/d' "$FEAT"
              ;;
          *) grep -v '</oplus-config>' "$FEAT" ;;
      esac
      for f in $ADDED; do echo "    <oplus-feature name=\"$f\"/>"; done'''
    result = replace_once(result, anchor, replacement)
    # Hash original guest files before the first framework/services bind.
    # Setup logs contain just static binary fingerprints, not user data.
    before_services = 'guarded_services="$STAGE/services_patched.jar"'
    snapshot = r'''# A05 static ABI fingerprints before the guarded framework/services overlays.
case "${ONEOS_PROFILE:-}" in
    a05-f|a05-m)
        if [ -d "$ROOTFS/system/framework" ] && [ ! -L "$ROOTFS/system" ] &&
           [ ! -L "$ROOTFS/system/framework" ]; then
            for a05_jar in framework.jar services.jar; do
                a05_file="$ROOTFS/system/framework/$a05_jar"
                if [ -f "$a05_file" ] && [ ! -L "$a05_file" ]; then
                    echo "A05 original guest ABI: $($BB sha256sum "$a05_file" 2>/dev/null)"
                fi
            done
        fi
        ;;
esac
'''
    return replace_once(result, before_services, snapshot + before_services)


# These exact components were confirmed from a successful 0.5.103 OriginOS
# boot. Do not disable the camera app, SystemUI, all wallpaper providers,
# hardware codec services, or host packages. Android's package monitor
# falls back to the default wallpaper when its selected service disappears.
ORIGINOS_START = r"""# A05 OriginOS: bound the optional donor crash loops after guest PMS appears.
case "${ONEOS_PROFILE:-}" in
    a05-f|a05-m)
        if [ -f /system/framework/vivo-services.jar ] &&
           [ -f /system/etc/permissions/oneos-a05-unavailable.xml ] &&
           grep -q "<component-override" /system/etc/permissions/oneos-a05-unavailable.xml; then
            export ONEOS_BB="$BB"
            "$BB" sh -c '
                # The host can begin returning while a worker waits. Check
                # that system_server belongs to this mount namespace each
                # time before making a Binder package-manager request.
                guest_ns=$(readlink /proc/self/ns/mnt)
                echo "[A05 OriginOS] component worker started: namespace $guest_ns"
                guest_pms() {
                    host_ns=$(readlink /proc/1/ns/mnt 2>/dev/null)
                    [ -n "$guest_ns" ] && [ -n "$host_ns" ] && [ "$guest_ns" != "$host_ns" ] || return 1
                    # Verify the service owner itself, not just any system_server.
                    p=$(timeout 4 /system/bin/sh /data/oneos_genv.sh /system/bin/dumpsys --pid package 2>/dev/null)
                    case "$p" in ""|*[!0-9]*) return 1 ;; esac
                    [ "$(readlink /proc/$p/ns/mnt 2>/dev/null)" = "$guest_ns" ] &&
                    [ "$(cat /proc/$p/comm 2>/dev/null)" = system_server ]
                }
                disable_component() {
                    guest_pms || return 1
                    c="$1"
                    # The exact component is already known. Avoid a
                    # separate PMS path request during heavy boot load.
                    r=$(timeout 15 /system/bin/sh /data/oneos_genv.sh /system/bin/pm disable --user 0 "$c" 2>&1)
                    rc=$?
                    echo "[A05 OriginOS] $c: rc=$rc $r"
                    [ "$rc" = 0 ] && printf "%s" "$r" | grep -qi "disabled"
                }
                retry_component() {
                    tries=0
                    until disable_component "$1"; do
                        tries=$((tries + 1))
                        [ "$tries" -lt 8 ] || { echo "[A05 OriginOS] component not confirmed: $1"; return 1; }
                        sleep 2
                    done
                }
                n=0
                until guest_pms; do
                    n=$((n + 1)); [ "$n" -lt 90 ] || { echo "[A05 OriginOS] guest PMS never verified; no component writes"; exit 0; }
                    sleep 2
                done
                # CameraAction uses absent Vivo/GPU-specific classes. Other
                # camera functions and daemon components remain installed.
                grep -qF "com.vivo.daemonService.cameraaction.server.CameraActionService" /system/etc/permissions/oneos-a05-unavailable.xml &&
                    retry_component com.vivo.daemonService/com.vivo.daemonService.cameraaction.server.CameraActionService &
                # This default video wallpaper repeatedly recreates a
                # failing c2.mtk.hevc.decoder. Preserve the wallpaper APK,
                # other static/live providers and user files; disable only
                # the demonstrated failing service, where stock JPGs exist.
                if grep -qF "com.vivo.livewallpaper.box.wallpaper.KeyguardSlide" /system/etc/permissions/oneos-a05-unavailable.xml &&
                   [ -d /system/media/wallpaper/PD2609 ] &&
                   "$ONEOS_BB" find /system/media/wallpaper/PD2609 -maxdepth 1 -type f -name "*.jpg" | grep -q .; then
                    retry_component com.vivo.livewallpaper.box/com.vivo.livewallpaper.box.wallpaper.KeyguardSlide &
                else
                    echo "[A05 OriginOS] stock static wallpaper unavailable; video component left alone"
                fi
                wait
                # Diagnostics for the next report (not the wallpaper image).
                guest_pms && timeout 8 /system/bin/sh /data/oneos_genv.sh /system/bin/dumpsys wallpaper |
                    grep -E "mWallpaperComponent|mNextWallpaperComponent|wallpaperComponent|ImageWallpaper" |
                    head -n 16
            ' </dev/null 2>&1 &
        fi
        ;;
esac
"""

def patch_start(source):
    old = 'while [ ! -f /data/oneos_nrt_stop ] && [ $n -lt 30 ]; do'
    new = 'while [ ! -f /data/oneos_nrt_stop ] && [ "$n" -lt "${ONEOS_GUEST_VIVO_NRT_ATTEMPTS:-30}" ]; do'
    source = replace_once(source, old, new)
    old = 'n=$((n + 1)); sleep 1\n        done\' </dev/null >> /data/vivo_nrt.log'
    new = 'n=$((n + 1)); [ "$n" -lt "${ONEOS_GUEST_VIVO_NRT_ATTEMPTS:-30}" ] || break\n            sleep "${ONEOS_GUEST_VIVO_NRT_RETRY:-1}"\n        done\' </dev/null >> /data/vivo_nrt.log'
    source = replace_once(source, old, new)
    anchor = "# vivo's setup skipped (guest_prepare.sh hides vivo's setup wizard,"
    return replace_once(source, anchor, ORIGINOS_START + anchor)

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    outputs = []
    for rel, fn in (("switcher/assets/oneos_switch.sh", patch_switch),
                    ("switcher/assets/guest_prepare.sh", patch_prepare),
                    ("switcher/assets/guest_start.sh", patch_start)):
        path = args.root / rel
        outputs.append((path, fn(path.read_text(encoding="utf-8"))))
    for path, content in outputs:
        if not args.check:
            path.write_text(content, encoding="utf-8", newline="\n")
        print(("CHECK " if args.check else "PATCH ") + str(path))
if __name__ == "__main__":
    main()
