#!/system/bin/sh
# Collect only system connectivity binaries for offline ABI comparison, no mounts
# or live network changes. This does not collect accounts, userdata or logcat.
# Run as root from Termux with the absolute path to its debugfs.
set -eu
umask 077
STAGE=/data/local/tmp/oneos
DEBUGFS="${1:-}"
[ "$(id -u)" = 0 ] && [ -x "$DEBUGFS" ] || { echo "Root and Termux debugfs required"; exit 1; }
BB=
for candidate in /data/adb/ksu/bin/busybox /data/adb/ap/bin/busybox /data/adb/magisk/busybox; do
    [ -x "$candidate" ] && { BB="$candidate"; break; }
done
[ -n "$BB" ] || { echo "BusyBox unavailable"; exit 1; }
export LD_LIBRARY_PATH="${DEBUGFS%/bin/*}/lib"
tmp=$("$BB" mktemp -d "$STAGE/originos-abi.XXXXXX")
cleanup() { "$BB" rm -rf "$tmp"; }
trap cleanup EXIT
trap 'exit 1' HUP INT TERM
host=/apex/com.android.tethering
guest="$STAGE/tethering_payload.img"
system="$STAGE/system.raw"
[ -s "$guest" ] && [ -s "$system" ] || { echo "OriginOS images missing"; exit 1; }
"$BB" mkdir -p "$tmp/host/bpf" "$tmp/guest/bpf" "$tmp/host/javalib" "$tmp/guest/javalib" "$tmp/host/lib64" "$tmp/guest/lib64" "$tmp/host/framework" "$tmp/guest/framework"
copy_file() {
    [ -f "$1" ] || return 0
    "$BB" cp "$1" "$2"
}
dump() {
    # debugfs defaults to read-only; never use -w.
    "$DEBUGFS" -R "dump $2 $3" "$1" >> "$tmp/extraction.txt" 2>&1 || true
    [ -s "$3" ] || { "$BB" rm -f "$3"; return 1; }
}
echo "Collecting 14 BPF objects..."
for object in clatd.o dscpPolicy.o dscpPolicy@funcs.o netd.o netd@funcs.o offload.o test.o; do
    copy_file "$host/etc/bpf/mainline/$object" "$tmp/host/bpf/$object"
    dump "$guest" "/etc/bpf/mainline/$object" "$tmp/guest/bpf/$object" || true
done
echo "Collecting connectivity APIs..."
for jar in framework-connectivity-b.jar framework-connectivity-t.jar framework-connectivity.jar framework-tethering.jar service-connectivity.jar vivo-service-connectivity.jar; do
    copy_file "$host/javalib/$jar" "$tmp/host/javalib/$jar"
    dump "$guest" "/javalib/$jar" "$tmp/guest/javalib/$jar" || true
done
for lib in libservice-connectivity.so libcom.android.tethering.connectivity_native.so libnetd_updatable.so; do
    copy_file "$host/lib64/$lib" "$tmp/host/lib64/$lib"
    dump "$guest" "/lib64/$lib" "$tmp/guest/lib64/$lib" || true
done
copy_file "$host/apex_manifest.pb" "$tmp/host/apex_manifest.pb"
dump "$guest" /apex_manifest.pb "$tmp/guest/apex_manifest.pb" || true
# Framework and services are required to investigate the callback API if BPF is
# not equivalent. These are static system code, not user data.
echo "Collecting network-policy framework code..."
for jar in framework.jar services.jar; do
    copy_file "/system/framework/$jar" "$tmp/host/framework/$jar"
    dump "$system" "/system/framework/$jar" "$tmp/guest/framework/$jar" ||
        dump "$system" "/framework/$jar" "$tmp/guest/framework/$jar" || true
done
{
    echo "SDK=$(getprop ro.build.version.sdk)"
    echo "ROM=$(getprop ro.modversion)"
    echo "Kernel=$(uname -r)"
    "$BB" grep -E '"(image|profile)"' "$STAGE/.oneos_stage" || true
    (cd "$tmp"; "$BB" find host guest -type f | "$BB" sort | while IFS= read -r name; do "$BB" sha256sum "$name"; done)
} > "$tmp/manifest.txt"
# Use a fresh temporary output to avoid overwriting an existing user file.
archive=$("$BB" mktemp /sdcard/OriginOS-ABI.XXXXXX)
if "$BB" tar -czf "$archive" -C "$tmp" .; then
    "$BB" mv "$archive" "$archive.tar.gz"
    echo "Created: $archive.tar.gz"
    "$BB" ls -lh "$archive.tar.gz"
else
    "$BB" rm -f "$archive"
    echo "Archive failed"
    exit 1
fi
