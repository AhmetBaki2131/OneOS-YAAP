#!/system/bin/sh
# OriginOS A05: read EXT4 images directly, no loop devices, mounts or BPF writes.
# Requires Termux e2fsprogs (debugfs). Run while the host ROM is active.
STAGE=/data/local/tmp/oneos
DEBUGFS="$1"
[ "$(id -u)" = 0 ] && [ -x "$DEBUGFS" ] || {
    echo "Usage: root shell with absolute path to Termux debugfs"; exit 1;
}
BB=
for c in /data/adb/ksu/bin/busybox /data/adb/ap/bin/busybox /data/adb/magisk/busybox; do
    [ -x "$c" ] && { BB=$c; break; }
done
[ -n "$BB" ] || { echo "Root-manager BusyBox missing"; exit 1; }
# mktemp creates a directory owned by root; all extracted files stay private.
umask 077
tmp=$("$BB" mktemp -d "$STAGE/originos-ext4.XXXXXX") || exit 1
cleanup() { "$BB" rm -rf "$tmp"; }
trap cleanup EXIT
trap 'exit 1' HUP INT TERM
export LD_LIBRARY_PATH="${DEBUGFS%/bin/*}/lib"
descriptor='Landroid/net/NetworkPolicyManager$AllowedTransportsCallback;'
jar_probe() {
    echo "== $1"
    [ -s "$2" ] || { echo "JAR unavailable"; return 1; }
    "$BB" sha256sum "$2"
    if "$BB" unzip -p "$2" > "$tmp/dex" && [ -s "$tmp/dex" ]; then
        if "$BB" grep -aFq "$descriptor" "$tmp/dex"; then
            echo "Callback descriptor: present (definition or reference)"
        else
            echo "Callback descriptor: absent"
        fi
    else
        echo "JAR has no readable ZIP data"
    fi
}
bpf_probe() {
    echo "== $1 BPF"
    [ -d "$2" ] || { echo "BPF unavailable"; return 1; }
    (
        cd "$2" || exit 1
        "$BB" find . -type f > "$tmp/list" || exit 1
        "$BB" sort "$tmp/list" > "$tmp/sorted" || exit 1
        [ -s "$tmp/sorted" ] || exit 1
        while IFS= read -r f; do "$BB" sha256sum "$f" || exit 1; done < "$tmp/sorted"
    ) > "$3" || return 1
    "$BB" cat "$3"
}
read_ext4() {
    # debugfs opens read-only by default. Never pass -w or filesystem repair options.
    "$DEBUGFS" -R "$2" "$1" 2>&1
}
echo "Host SDK: $(getprop ro.build.version.sdk)"
echo "Host build: $(getprop ro.build.display.id)"
echo "Host ROM: $(getprop ro.modversion) $(getprop ro.lineage.version) $(getprop ro.projectx.version)"
echo "Host kernel: $(uname -r)"
echo "Stage:"
"$BB" grep -E '"(image|profile)"' "$STAGE/.oneos_stage" 2>/dev/null
host=/apex/com.android.tethering
guest="$STAGE/tethering_payload.img"
bpf_probe Host "$host/etc/bpf" "$tmp/host.bpf" || true
jar_probe "Host connectivity" "$host/javalib/service-connectivity.jar"
jar_probe "Staged patched guest framework" "$STAGE/framework_patched.jar"
echo "== Guest payload hash"
"$BB" grep -E '[[:space:]]tethering_payload\.img$' "$STAGE/files.sha256" 2>/dev/null
(cd "$STAGE" && "$BB" sha256sum tethering_payload.img)
echo "== Debugfs version"
"$DEBUGFS" -V 2>&1
echo "== Guest payload root"
read_ext4 "$guest" "ls -l /"
echo "== Extract guest BPF (private temp directory)"
"$BB" mkdir "$tmp/guest" || exit 1
read_ext4 "$guest" "rdump /etc/bpf $tmp/guest"
bpf_probe Guest "$tmp/guest/bpf" "$tmp/guest.bpf" || true
if [ -s "$tmp/guest.bpf" ] && [ -s "$tmp/host.bpf" ]; then
    if "$BB" cmp -s "$tmp/host.bpf" "$tmp/guest.bpf"; then
        echo "BPF packaged files: IDENTICAL"
    else
        echo "BPF packaged files: DIFFERENT"
        "$BB" diff -u "$tmp/host.bpf" "$tmp/guest.bpf" || true
    fi
else
    echo "BPF comparison unavailable"
fi
read_ext4 "$guest" "dump /javalib/service-connectivity.jar $tmp/guest-connectivity.jar"
jar_probe "Guest connectivity" "$tmp/guest-connectivity.jar"
for dir in app priv-app javalib; do
    echo "== Guest $dir"
    read_ext4 "$guest" "ls -l /$dir"
    echo "== Host $dir"
    "$BB" ls -1 "$host/$dir" 2>/dev/null || true
done
echo "== Original guest framework"
for p in /system/framework/framework.jar /framework/framework.jar; do
    "$BB" rm -f "$tmp/framework.jar"
    read_ext4 "$STAGE/system.raw" "dump $p $tmp/framework.jar"
    if [ -s "$tmp/framework.jar" ]; then
        jar_probe "Original guest framework" "$tmp/framework.jar"
        break
    fi
done
echo "Finished. No loop mounts or live BPF changes."
