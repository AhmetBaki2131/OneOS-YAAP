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
attach_image() {
    img="$1"; dest="$2"
    [ -s "$img" ] || { echo "Missing image: $img"; return 1; }
    loop=$("$BB" losetup -f) || return 1
    "$BB" losetup -r "$loop" "$img" || return 1
    loops="$loop $loops"
    if [ "$("$BB" od -An -tx4 -j1024 -N4 "$img" | "$BB" tr -d ' ')" = e0f5e1e2 ]; then
        "$BB" mount -t erofs -o ro "$loop" "$dest"
    else
        "$BB" mount -t ext4 -o ro,noload "$loop" "$dest"
    fi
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
echo "Active host tethering: $("$BB" readlink -f /apex/com.android.tethering)"
host=/apex/com.android.tethering
attach_image "$STAGE/tethering_payload.img" "$tmp/guest" || exit 1
guest="$tmp/guest"
echo "== HOST BPF"
bpf_probe "$host" "$tmp/host.bpf" || true
echo "== GUEST BPF"
bpf_probe "$guest" "$tmp/guest.bpf" || true
if [ -s "$tmp/host.bpf" ] && [ -s "$tmp/guest.bpf" ] && "$BB" cmp -s "$tmp/host.bpf" "$tmp/guest.bpf"; then
    echo "BPF packaged files: IDENTICAL"
else
    echo "BPF packaged files: NOT IDENTICAL or unavailable"
fi
jar_probe "Host ConnectivityService" "$host/javalib/service-connectivity.jar"
jar_probe "Guest ConnectivityService" "$guest/javalib/service-connectivity.jar"
jar_probe "Host framework" /system/framework/framework.jar
jar_probe "Staged patched guest framework" "$STAGE/framework_patched.jar"
for dir in app priv-app; do
    echo "== Host $dir"; "$BB" ls -1 "$host/$dir" 2>/dev/null
    echo "== Guest $dir"; "$BB" ls -1 "$guest/$dir" 2>/dev/null
done
if attach_image "$STAGE/system.raw" "$tmp/system"; then
    for dir in "$tmp/system/system" "$tmp/system"; do
        [ -f "$dir/framework/framework.jar" ] || continue
        jar_probe "Original guest framework" "$dir/framework/framework.jar"
        break
    done
fi
echo "Probe complete (no live BPF changes)."
