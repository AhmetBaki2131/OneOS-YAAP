#!/system/bin/sh
# Read the selected ROM image without mounting it or switching the phone.
# Only two static system JARs and their hashes; no accounts or userdata.
set -eu
umask 077
STAGE=/data/local/tmp/oneos
DEBUGFS="${1:-}"
[ "$(id -u)" = 0 ] && [ -x "$DEBUGFS" ] || { echo "Root and Termux debugfs required"; exit 1; }
[ -f "$STAGE/system.raw" ] && [ ! -L "$STAGE/system.raw" ] && [ -s "$STAGE/system.raw" ] || { echo "Prepare the ROM first; do not launch it"; exit 1; }
[ -f "$STAGE/.oneos_stage" ] && [ ! -L "$STAGE/.oneos_stage" ] || { echo "Stage metadata missing"; exit 1; }
BB=
for candidate in /data/adb/ksu/bin/busybox /data/adb/ap/bin/busybox /data/adb/magisk/busybox; do
    [ -x "$candidate" ] && { BB="$candidate"; break; }
done
[ -n "$BB" ] || { echo "BusyBox unavailable"; exit 1; }
export LD_LIBRARY_PATH="${DEBUGFS%/bin/*}/lib"
tmp=$("$BB" mktemp -d "$STAGE/stock-abi.XXXXXX")
cleanup() { "$BB" rm -rf "$tmp"; }
trap cleanup EXIT
trap 'exit 1' HUP INT TERM
mkdir -p "$tmp/guest/framework"
for jar in framework.jar services.jar; do
    dest="$tmp/guest/framework/$jar"
    for prefix in /system/framework /framework; do
        # No -w: debugfs reads the selected staged image only.
        "$DEBUGFS" -R "dump $prefix/$jar $dest" "$STAGE/system.raw" 2>/dev/null || true
        [ -s "$dest" ] && break
    done
    [ -s "$dest" ] || { echo "Missing $jar"; exit 1; }
    "$BB" unzip -l "$dest" 2>/dev/null | grep -q 'classes.dex' || { echo "Not a DEX-bearing archive: $jar"; exit 1; }
done
{
    grep -E '"(image|set|profile)"' "$STAGE/.oneos_stage"
    (cd "$tmp"; "$BB" sha256sum guest/framework/*.jar)
} > "$tmp/manifest.txt"
archive=$("$BB" mktemp /sdcard/OneOS-stock-ABI.XXXXXX)
if "$BB" tar -czf "$archive" -C "$tmp" .; then
    "$BB" mv "$archive" "$archive.tar.gz"
    echo "Created: $archive.tar.gz"
else
    "$BB" rm -f "$archive"
    exit 1
fi
