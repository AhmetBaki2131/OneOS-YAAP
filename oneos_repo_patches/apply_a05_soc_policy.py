#!/usr/bin/env python3
"""Keep A05F/M MediaTek host ABI distinct from donor ROM hardware tuning."""
import argparse
from pathlib import Path


def replace_once(source, old, new):
    if source.count(old) != 1 or new in source:
        raise ValueError(f"A05 SoC policy expected one anchor: {old[:100]!r}, got {source.count(old)}")
    return source.replace(old, new, 1)


# Only imported guest props are filtered. This does not mutate the kernel,
# vendor HAL, platform identity, CPU topology, Vulkan capabilities or ABI.
# In particular, retain real host values, even when they are intentionally
# absent or empty on an AOSP host.
SOC_PROPERTY_FILTER = r'''            if (a05 ~ /^a05-[fm]$/) {
                # ART instruction-set variants and compilation CPU sets come
                # from the actual host, not an unrelated donor boot image.
                if (key ~ /^(ro\.)?dalvik\.vm\.isa\.(arm|arm64)\.(variant|features)$/ || key ~ /^dalvik\.vm\.([a-z]+-)?dex2oat-cpu-set$/) next
                # The key itself identifies a foreign low-level driver.
                # Do not import its tuning even if the donor CPU is unknown.
                # Native Mali settings from the host are retained. Donor Mali
                # tuning is not portable between Mali driver generations.
                if (key ~ /^(debug|persist\.sys|persist\.vendor|ro\.vendor|vendor)\.(adreno|kgsl|xclipse|amdgpu|powervr|pvr|immortalis|mali)\./) next
                if (key ~ /^(ro\.soc\.|ro\.board\.platform$|ro\.hardware($|\.)|ro\.product\.cpu\.|ro\.cpu\.|ro\.arch$|ro\.mediatek\.|ro\.vendor\.mediatek\.|ro\.vendor\.soc\.|(ro\.|persist\.)?vendor\.(qti|qcom|qualcomm)\.|persist\.sys\.(qti|qcom|qualcomm)\.|ro\.vendor\.radio\.modem\.provider$|ro\.vendor\.extension_library$|ro\.vendor\.perf\.|vendor\.perf\.|persist\.vendor\.perf\.|ro\.qcom\.|ro\.qualcomm\.|ro\.gfx\.driver\.|ro\.opengles\.version$|ro\.vulkan\.)/) next
            }
'''

RETRY_BLOCK = r'''    # A05 never has an Adreno/KGSL GPU. A missing property still has to
    # be explicitly false: some Oplus builds default the retry to enabled.
    case "${ONEOS_PROFILE:-}" in
        a05-f|a05-m)
            if [ "${A05_DONOR_RETRY:-0}" = 1 ] &&
               [ "${ONEOS_GUEST_RE_RETRY:-0}" != 1 ] &&
               [ -f /vendor/lib64/egl/libGLES_mali.so ] &&
               [ ! -e /sys/class/kgsl/kgsl-3d0/gpu_model ]; then
                RR=persist.sys.renderengine.retry
                drop_new "$RR" || true
                if grep -qxF "$RR" "$HOST"; then
                    hv=$(getprop "$RR")
                    if [ "$hv" != 0 ]; then
                        grep -q "^persist\.sys\.renderengine\.retry=" "$OVR" 2>/dev/null || echo "$RR=$hv" >> "$OVR"
                        "$RP" -n "$RR" 0 2>/dev/null || echo "!!! A05 did not set $RR"
                    fi
                else
                    echo "$RR=0" >> "$NEW"
                fi
                echo "A05 SoC: Adreno render-engine retry disabled; native MediaTek/Mali drivers retained"
            fi
            ;;
    esac
'''


# Upstream's A34 OxygenOS path chooses Vulkan to avoid its Adreno-only GL
# retry hang. A16 4G also boots ColorOS with Vulkan, but those are different
# Mali generations (G57 vs A05 G52). Select the A05 Oplus OxygenOS backend
# from the *current host* SurfaceFlinger evidence, not the reference model.
# Do not change Vulkan capability, application HWUI or any physical mode.
OXYGEN_BACKEND = r'''    case "${ONEOS_PROFILE:-}" in
        a05-f|a05-m)
            if [ "${A05_DONOR_IMAGE:-}" = oxygenos16-cph2745 ] &&
               [ "${A05_DONOR_OPLUS:-0}" = 1 ] &&
               [ "${A05_HOST_GPU:-}" = mali ] &&
               [ "${ONEOS_GUEST_RE_RETRY:-0}" != 1 ] &&
               grep -Eq '^[[:space:]]*"set":[[:space:]]*"oxygen16"[[:space:]]*,?[[:space:]]*$' "$STAGE/.oneos_stage" 2>/dev/null; then
                # The current switch captured this before stopping the host.
                # GL evidence is explicit; a flag alone is not a Vulkan test.
                a05_sf="$STAGE/display_sf_host.txt"
                if [ -f "$a05_sf" ] && [ ! -L "$a05_sf" ] &&
                   grep -Eq '^GLES:.*Mali-G52.*OpenGL ES' "$a05_sf" &&
                   grep -Eq '^[[:space:]]*vulkan_renderengine: false[[:space:]]*$' "$a05_sf"; then
                    REV=skiaglthreaded
                    echo "A05 OxygenOS: reuse working host Mali-G52 hardware GL rendering (upstream non-Adreno retry workaround retained)"
                else
                    # G99/A34 working Vulkan is not proof for the G52.
                    # Preserve the donor's choice when host evidence is absent.
                    REV=""
                    echo "A05 OxygenOS: no verified current host GL backend; donor choice retained"
                fi
            fi
            ;;
    esac
'''


def patch_props(source):
    source = replace_once(source, '    awk -v hostfile="$HOST" \'',
        '    awk -v hostfile="$HOST" -v a05="${ONEOS_PROFILE:-}" \'')
    source = replace_once(source, '            if (key ~ /_for_attestation$/) next\n',
        '            if (key ~ /_for_attestation$/) next\n' + SOC_PROPERTY_FILTER)
    # Use the signed OxygenOS ID (upstream's legacy "oxygenos" check misses
    # oxygenos16-cph2745). Apply after upstream policy, before explicit override.
    anchor = '    REV=${ONEOS_GUEST_RE_BACKEND-$REV}'
    source = replace_once(source, anchor, OXYGEN_BACKEND + anchor)
    # Host platform props may be empty on Infinity-X. Do not invent a SoC
    # value or allow the donor to supply one; use the verified device profile
    # to select the existing MediaTek Bluetooth recovery/quirk paths.
    source = replace_once(source, '        case "${ONEOS_GUEST_BT_ORIGIN:-auto}:$soc" in',
        '        case "${ONEOS_PROFILE:-}" in a05-f|a05-m) bt_mtk=1 ;; esac\n'
        '        case "${ONEOS_GUEST_BT_ORIGIN:-auto}:$soc" in')
    # Keep the boot-only QPerformance compatibility bridge for Oplus
    # Zygote (its boot image may require JNI registration). Do not trigger
    # it on unrelated A05 ROMs merely because an unused .so is present.
    anchor = '    if [ -f "$ROOTFS/system/system_ext/lib64/libqti_performance.so" ]; then'
    source = replace_once(source, anchor, r'''    A05_QPERF_BOOT=1
    case "${ONEOS_PROFILE:-}" in
        a05-f|a05-m)
            if [ ! -f "$ROOTFS/system/framework/oplus-services.jar" ] &&
               [ ! -f "$ROOTFS/system/framework/QPerformance.jar" ] &&
               [ ! -f "$ROOTFS/system/system_ext/framework/QPerformance.jar" ] &&
               [ ! -f "$ROOTFS/system_ext/framework/QPerformance.jar" ]; then
                A05_QPERF_BOOT=0
            fi
            ;;
    esac
    if [ "$A05_QPERF_BOOT" = 1 ] && [ -f "$ROOTFS/system/system_ext/lib64/libqti_performance.so" ]; then''')
    anchor = '    echo "guest_props add: batch $(date +%T)"'
    return replace_once(source, anchor, RETRY_BLOCK + anchor)


def patch_start(source):
    # l_a2dp_format uses an explicitly QTI-only parcel; the MTK audio HAL
    # cannot decode it. Do not send it even if a stale module override exists.
    anchor = '    case "$A2F" in ""|*[!0-9]*) A2F=0 ;; esac'
    source = replace_once(source, anchor, anchor + r'''
    case "${ONEOS_PROFILE:-}" in a05-f|a05-m) A2F=0 ;; esac''')
    # This worker is a Qualcomm VSID state machine (including AHAL_Telephony_QTI
    # log parsing and raw QTI binder transactions), not Android telephony itself.
    # MTK's RIL/voice HAL keeps routing calls via its native path.
    anchor = 'if [ -f /data/guest_audio.flag ] && [ "${ONEOS_GUEST_CALL_SIM:-1}" != 0 ]; then'
    source = replace_once(source, anchor, r'''A05_QTI_CALL_WORKER=1
case "${ONEOS_PROFILE:-}" in
    a05-f|a05-m)
        A05_QTI_CALL_WORKER=0
        echo "[Pivoted Root] A05: QTI VSID keeper skipped; native MediaTek call routing retained"
        ;;
esac
if [ "$A05_QTI_CALL_WORKER" = 1 ] && [ -f /data/guest_audio.flag ] && [ "${ONEOS_GUEST_CALL_SIM:-1}" != 0 ]; then''')
    anchor = 'if [ "$bt_mtk" = 1 ] && [ "${ONEOS_GUEST_BT_RECOVER:-1}" = 1 ]; then'
    return replace_once(source, anchor, 'case "${ONEOS_PROFILE:-}" in a05-f|a05-m) bt_mtk=1 ;; esac\n' + anchor)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--check", action="store_true")
    a = parser.parse_args()
    out = []
    for name, fn in (("guest_props.sh", patch_props), ("guest_start.sh", patch_start)):
        path = a.root / "switcher/assets" / name
        out.append((path, fn(path.read_text())))
    for path, content in out:
        if not a.check:
            path.write_text(content, encoding="utf-8", newline="\n")
        print(("CHECK " if a.check else "PATCH ") + str(path))


if __name__ == "__main__":
    main()
