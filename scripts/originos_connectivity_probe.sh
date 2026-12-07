#!/system/bin/sh
# Diagnostic only: compare the actual staged guest and active host connectivity.
# Run from the YAAP host, never during a OneOS guest session. No BPF writes.
STAGE=/data/local/tmp/oneos
BB=
for c in /data/adb/ksu/bin/busybox /data/adb/ap/bin/busybox /data/adb/magisk/busybox; do
    [ -x "$c" ] && { BB=$c; break; }
done
[ -n "$BB" ] || { echo "No root-manager busybox"; exit 1; }
[ "$(id -u)" = 0 ] || { echo "Run with root"; exit 1; }
if [ "$1" != --inside ]; then
    exec "$BB" unshare -m /system/bin/sh "$0" --inside
fi
# Never mount anything if the mount namespace could not be isolated.
ns=$($BB readlink /proc/$$/ns/mnt)
initns=$($BB readlink /proc/1/ns/mnt)
[ -n "$ns" ] && [ -n "$initns" ] && [ "$ns" != "$initns" ] || { echo "Private mount namespace unavailable"; exit 1; }
"$BB" mount --make-rprivate / || exit 1
tmp=$("$BB" mktemp -d "$STAGE/originos-probe.XXXXXX") || exit 1
loops=""
cleanup() {
    for mountpoint in "$tmp/system" "$tmp/guest"; do
        "$BB" umount "$mountpoint" 2>/dev/null || true
    done
    for loop in $loops; do "$BB" losetup -d "$loop" 2>/dev/null || true; done
    "$BB" rm -f "$tmp/host.bpf" "$tmp/guest.bpf" "$tmp/dex"
    "$BB" rmdir "$tmp/system" "$tmp/guest" "$tmp" 2>/dev/null || true
}
trap cleanup EXIT
trap 'exit 1' HUP INT TERM
"$BB" mkdir "$tmp/system" "$tmp/guest" || exit 1
# Use byte signatures rather than native-endian words, and verify loop identity.
magic() {
    "$BB" od -An -tx1 -j "$2" -N "$3" "$1" 2>/dev/null | "$BB" tr -d ' \n'
}
fs_type() {
    if [ "$(magic "$1" 1024 4)" = e2e1f5e0 ]; then echo erofs
    elif [ "$(magic "$1" 1080 2)" = 53ef ]; then echo ext4
    else echo unknown; fi
}
mount_errors() {
    /system/bin/dmesg 2>/dev/null | "$BB" tail -n 150 | "$BB" grep -iE 'loop[0-9]+|EXT4-fs|erofs|I/O error|Buffer I/O|blk_update_request' | "$BB" tail -n 35 || true
}
attach_image() {
    img="$1"; dest="$2"
    echo "== Mount $(basename "$img")"
    [ -s "$img" ] || { echo "Missing or empty image: $img"; return 1; }
    "$BB" stat -c 'Image bytes: %s' "$img"
    kind=$(fs_type "$img")
    echo "Image filesystem: $kind; EROFS magic: $(magic "$img" 1024 4); ext4 magic: $(magic "$img" 1080 2)"
    if [ "$kind" = unknown ]; then
        echo "Unsupported/unreadable filesystem header (will not mount)"
        return 1
    fi
    loop=$("$BB" losetup -f) || return 1
    "$BB" losetup -r "$loop" "$img" || return 1
    loops="$loop $loops"
    "$BB" losetup "$loop" || true
    nums=$("$BB" stat -L -c '%t %T' "$loop") || return 1
    set -- $nums
    [ "$#" = 2 ] || return 1
    sys="/sys/dev/block/$(printf '%d:%d' "0x$1" "0x$2")"
    ro=$("$BB" cat "$sys/ro" 2>/dev/null)
    backing=$("$BB" cat "$sys/loop/backing_file" 2>/dev/null)
    echo "Loop: $loop; sysfs: $sys; read-only: $ro; backing: $backing"
    [ "$ro" = 1 ] || { echo "Read-only loop not confirmed"; return 1; }
    [ "$backing" = "$img" ] || { echo "Wrong/unreadable loop backing"; return 1; }
    block_kind=$(fs_type "$loop")
    echo "Loop filesystem: $block_kind; device EROFS magic: $(magic "$loop" 1024 4); ext4 magic: $(magic "$loop" 1080 2)"
    [ "$block_kind" = "$kind" ] || { echo "Loop cannot read image header"; mount_errors; return 1; }
    case "$kind" in
        erofs) "$BB" mount -t erofs -o ro "$loop" "$dest" ;;
        ext4) "$BB" mount -t ext4 -o ro,noload "$loop" "$dest" ;;
    esac
    result=$?
    if [ "$result" != 0 ]; then mount_errors; return 1; fi
    echo "Mounted read-only"
}
descriptor='Landroid/net/NetworkPolicyManager$AllowedTransportsCallback;'
jar_probe() {
    label="$1"; jar="$2"
    if [ -f "$jar" ]; then
        echo "== $label"
        "$BB" sha256sum "$jar"
        if "$BB" unzip -p "$jar" > "$tmp/dex" && [ -s "$tmp/dex" ]; then
            if "$BB" grep -aFq "$descriptor" "$tmp/dex"; then
                echo "Callback descriptor: present (class definition or reference)"
            else
                echo "Callback descriptor: absent"
            fi
        else
            echo "Cannot read jar"
        fi
    else
        echo "$label: missing"
    fi
}
bpf_probe() {
    dir="$1"; out="$2"
    [ -d "$dir/etc/bpf" ] || { echo "Missing BPF tree: $dir"; return 1; }
    (cd "$dir/etc/bpf" && "$BB" find . -type f | "$BB" sort | while IFS= read -r f; do "$BB" sha256sum "$f" || exit 1; done) > "$out"
    [ -s "$out" ] || return 1
    cat "$out"
}
echo "Host SDK: $(getprop ro.build.version.sdk); One UI: $(getprop ro.build.version.oneui)"
echo "Stage image/profile:"
"$BB" grep -E '"(image|profile)"' "$STAGE/.oneos_stage" 2>/dev/null || true
echo "Active host tethering: $("$BB" readlink -f /apex/com.android.tethering)"
host=/apex/com.android.tethering
echo "== HOST BPF"
bpf_probe "$host" "$tmp/host.bpf" || true
jar_probe "Host ConnectivityService" "$host/javalib/service-connectivity.jar"
jar_probe "Host framework" /system/framework/framework.jar
jar_probe "Staged patched guest framework" "$STAGE/framework_patched.jar"
echo "== Staged guest tethering integrity"
"$BB" grep -E '[[:space:]]tethering_payload\.img$' "$STAGE/files.sha256" 2>/dev/null || true
if [ -f "$STAGE/tethering_payload.img" ]; then
    (cd "$STAGE" && "$BB" sha256sum tethering_payload.img)
fi
if attach_image "$STAGE/tethering_payload.img" "$tmp/guest"; then
    guest="$tmp/guest"
    echo "== GUEST BPF"
    bpf_probe "$guest" "$tmp/guest.bpf" || true
    if [ -s "$tmp/host.bpf" ] && [ -s "$tmp/guest.bpf" ] && "$BB" cmp -s "$tmp/host.bpf" "$tmp/guest.bpf"; then
        echo "BPF packaged files: IDENTICAL"
    else
        echo "BPF packaged files: NOT IDENTICAL or unavailable"
    fi
    jar_probe "Guest ConnectivityService" "$guest/javalib/service-connectivity.jar"
    for dir in app priv-app; do
        echo "== Host $dir"; "$BB" ls -1 "$host/$dir" 2>/dev/null
        echo "== Guest $dir"; "$BB" ls -1 "$guest/$dir" 2>/dev/null
    done
else
    echo "Guest tethering mount failed; continuing independent checks"
fi
if attach_image "$STAGE/system.raw" "$tmp/system"; then
    for dir in "$tmp/system/system" "$tmp/system"; do
        [ -f "$dir/framework/framework.jar" ] || continue
        jar_probe "Original guest framework" "$dir/framework/framework.jar"
        echo "== Original guest tethering APEX files"
        "$BB" ls -l "$dir"/apex/*tethering* 2>/dev/null || true
        break
    done
else
    echo "Guest system mount failed"
fi
echo "Probe complete (no live BPF changes)."
