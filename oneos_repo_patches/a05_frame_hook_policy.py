"""Keep optional MTK frame hooks only if native host support and ABI are proven."""

# Upstream's mask was designed for a Qualcomm host without the GED driver.
# A05 has real Mali/GED, but G52 is not the same GPU as newer Dimensity phones.
# A donor library with the exact same bytes as the phone's own implementation
# can be retained; an unknown donor ioctl ABI must never reach the kernel.
FRAME_HOOK_CHECK = r'''a05_frame_hook_native() {
    case "${ONEOS_PROFILE:-}" in a05-f|a05-m) ;; *) return 1 ;; esac
    [ -f /vendor/lib64/egl/libGLES_mali.so ] &&
        [ ! -e /sys/class/kgsl/kgsl-3d0/gpu_model ] || return 1
    case "$2" in
        libged_kpi.so) [ -e /proc/ged ] || { echo "A05 graphics: no native GED device; optional GED hook stays masked"; return 1; } ;;
        libdisp_dejitter.so) ;;
        *) return 1 ;;
    esac
    case "${1%/*}" in */lib64) a05_libdir=lib64 ;; */lib) a05_libdir=lib ;; *) return 1 ;; esac
    a05_hook_size=$(stat -c %s "$1" 2>/dev/null)
    case "$a05_hook_size" in ''|*[!0-9]*) return 1 ;; esac
    [ "$a05_hook_size" -gt 0 ] && [ "$a05_hook_size" -le 8388608 ] || return 1
    a05_hook_hash=$($BB sha256sum "$1" 2>/dev/null | cut -d' ' -f1)
    [ "${#a05_hook_hash}" = 64 ] || return 1
    for a05_host_hook in "/system_ext/$a05_libdir/$2" "/system/$a05_libdir/$2" "/vendor/$a05_libdir/$2" "/odm/$a05_libdir/$2"; do
        [ -f "$a05_host_hook" ] && [ ! -L "$a05_host_hook" ] || continue
        a05_host_size=$(stat -c %s "$a05_host_hook" 2>/dev/null)
        case "$a05_host_size" in ''|*[!0-9]*) continue ;; esac
        [ "$a05_host_size" -gt 0 ] && [ "$a05_host_size" -le 8388608 ] || continue
        a05_host_hash=$($BB sha256sum "$a05_host_hook" 2>/dev/null | cut -d' ' -f1)
        if [ "$a05_host_hash" != "$a05_hook_hash" ]; then
            echo "A05 graphics: native $a05_host_hook sha256=$a05_host_hash differs from donor"
            continue
        fi
        echo "A05 graphics: retaining $2 ($a05_libdir); byte-identical native host implementation $a05_host_hook"
        return 0
    done
    echo "A05 graphics: $2 ($a05_libdir) donor sha256=$a05_hook_hash; no identical native ABI, optional hook remains masked"
    return 1
}
'''

def patch_prepare(source):
    anchor = 'if [ -e "$ROOTFS/system/framework/vivo-services.jar" ] && [ "${ONEOS_GUEST_MTK_FRAME_HOOKS:-0}" != 1 ]; then'
    if source.count(anchor) != 1 or FRAME_HOOK_CHECK in source:
        raise ValueError("A05 frame hook policy anchor mismatch")
    source = source.replace(anchor, FRAME_HOOK_CHECK + anchor, 1)
    anchor = '''            [ -f "$d/$l" ] && [ ! -L "$d/$l" ] || continue
            $BB umount -l "$d/$l" 2>/dev/null || true
            $BB mount --bind "$STAGE/oneos_empty_lib" "$d/$l" && echo "Hid guest ${d#"$ROOTFS"/}/$l (MediaTek frame hook without its driver)"'''
    if source.count(anchor) != 1:
        raise ValueError("A05 frame hook mask anchor mismatch")
    return source.replace(anchor, anchor.replace(
        '            $BB umount', '            a05_frame_hook_native "$d/$l" "$l" && continue\n            $BB umount', 1), 1)
