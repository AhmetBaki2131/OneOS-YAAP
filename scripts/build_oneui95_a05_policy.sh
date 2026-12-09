#!/usr/bin/env bash
# Append only the exact A05/One UI 9.5 bridge to the signed AOSP runner.
# Samsung stock framework remains on phone. No ROM is started or image mounted.
set -euo pipefail
export TZ=UTC
HERE=$(cd "$(dirname "$0")" && pwd)
D="$HERE/oneui95-policy-delta"
WORK=$(mktemp -d)
trap 'rm -rf "$WORK"' EXIT
OUT=$(realpath "$1")
SDK=$2
BASES=${3:-}
mkdir -p "$WORK"/{deps,src,classes,tool,dex,oneui95,ready/oneui95}
get() {
    local hash=$1 path=$2 url=$3
    curl -fLsS --retry 2 --max-time 180 "$url" -o "$path" || return 1
    echo "$hash  $path" | sha256sum -c -
}
dep() { get "$1" "$WORK/deps/$(basename "$2")" "$3/$2"; }
GOOGLE=https://dl.google.com/dl/android/maven2
MAVEN=https://repo.maven.apache.org/maven2
dep 688dee6a46962a4dd1774b64be926534b0b6504bfd5d5c9f89c0f5af284f50c1 com/android/tools/smali/smali-dexlib2/3.0.10/smali-dexlib2-3.0.10.jar "$GOOGLE"
dep a42edc9cab792e39fe39bb94f3fca655ed157ff87a8af78e1d6ba5b07c4a00ab com/google/guava/guava/31.1-jre/guava-31.1-jre.jar "$MAVEN"
dep a171ee4c734dd2da837e4b16be9df4661afab72a41adaf31eb84dfdaf936ca26 com/google/guava/failureaccess/1.0.1/failureaccess-1.0.1.jar "$MAVEN"
dep 766ad2a0783f2687962c8ad74ceecc38a28b9f72a2d085ee438b7813e928d0c7 com/google/code/findbugs/jsr305/3.0.2/jsr305-3.0.2.jar "$MAVEN"
# DEX 041 is a multi-logical-DEX container; use the newer reader but 039 for
# canonical standalone DEX files. Do not change the other ROMs' old runner.
for f in OriginOsNetworkPolicyBridge OneOSA05PolicyReplay OriginOsGuardAudit; do
    sed 's/Opcodes.forApi(35)/Opcodes.forDexVersion(39)/g' "$HERE/$f.java" > "$WORK/src/$f.java"
done
cp "$HERE"/OneUi95{Extract,Build,PolicyReplay,AbiCheck}.java "$HERE"/{OneOSExt4Framework,A05RomAbiAudit,OneOSAudit,CameraReplayTest}.java "$WORK/src/"
CP="$WORK/classes:$(find "$WORK/deps" -name '*.jar' | sort | paste -sd:)"
javac -cp "$CP" -d "$WORK/classes" "$WORK/src/"*.java
# Only the small ext4 reader and read-only Health HAL diagnostic run on the device. DEX replay stays in CI.
javac --release 11 -d "$WORK/tool" "$WORK/src/OneOSExt4Framework.java"
javac --release 11 -d "$WORK/tool" "$HERE/OneOSHealthCapabilityProbe.java" "$HERE/OneOSHealthBridge.java" "$HERE/A05HealthKernelObservation.java"
# Use fixture ABI declarations solely as compile-time stubs, never as DEX inputs.
mkdir -p "$WORK/health-stubs"
javac --release 11 -d "$WORK/health-stubs" $(find "$HERE/health-bridge-tests/android" -name '*.java' | sort)
jar cf "$WORK/health-stubs.jar" -C "$WORK/health-stubs" .
javac --release 11 -cp "$WORK/tool:$WORK/health-stubs.jar" -d "$WORK/tool" \
    "$HERE/health-bridge-prototype/StandardHealthSubscription.java" \
    "$HERE/OneOSHealthCallbackProbe.java"
test ! -d "$WORK/tool/android"
"$SDK/build-tools/36.0.0/d8" --min-api 35 --classpath "$WORK/health-stubs.jar" --output "$WORK/dex" $(find "$WORK/tool" -name '*.class' | sort)
"$SDK/build-tools/36.0.0/dexdump" -f "$WORK/dex/classes.dex" > "$WORK/reader-dexdump.txt"
grep -q "Class descriptor.*LOneOSHealthCallbackProbe;" "$WORK/reader-dexdump.txt"
if grep -q "Class descriptor.*Landroid/" "$WORK/reader-dexdump.txt"; then
    echo "Unexpected Android fixture class in device DEX" >&2; exit 1
fi
test "$(stat -c %s "$WORK/dex/classes.dex")" -lt 65536
test "$(find "$WORK/dex" -name 'classes*.dex' | wc -l)" -eq 1
FILES=https://github.com/fahadalijaved/OneOS-files/releases/download
while read -r type original base delta patch; do
    case "$type" in framework|services) ;; *) exit 1 ;; esac
    orig="$WORK/$type.jar"
    if [ -n "$BASES" ]; then
        cp "$BASES/$type.jar" "$orig"
    else
        get "$original" "$orig" "$FILES/sets-1/$original" ||
            get "$original" "$orig" "$FILES/sets-2/$original"
    fi
    echo "$original  $orig" | sha256sum -c -
    java -Xmx1g -cp "$CP" OneUi95Extract "$orig" "$D/$type.classes.txt" "$WORK/oneui95/$type.base.dex"
    echo "$base  $WORK/oneui95/$type.base.dex" | sha256sum -c -
    base64 -d "$D/$type.delta.zst.b64" > "$WORK/$type.zst"
    echo "$delta  $WORK/$type.zst" | sha256sum -c -
    zstd -q -d --patch-from="$WORK/oneui95/$type.base.dex" "$WORK/$type.zst" -o "$WORK/oneui95/$type.patch.dex"
    echo "$patch  $WORK/oneui95/$type.patch.dex" | sha256sum -c -
done < "$D/pins.txt"
java -Xmx1g -cp "$CP" OneUi95Build "$WORK" "$WORK/oneui95" "$WORK/ready/oneui95"
java -Xmx1g -cp "$CP" OneUi95AbiCheck "$WORK" "$WORK/ready/oneui95"
read -r cam_base cam_delta cam_patch < "$D/camera.pins.txt"
java -Xmx512m -cp "$CP" OneUi95Extract "$WORK/framework.jar" "$D/camera.classes.txt" "$WORK/oneui95/camera.base.dex"
echo "$cam_base  $WORK/oneui95/camera.base.dex" | sha256sum -c -
base64 -d "$D/camera.delta.zst.b64" > "$WORK/camera.zst"
echo "$cam_delta  $WORK/camera.zst" | sha256sum -c -
zstd -q -d --patch-from="$WORK/oneui95/camera.base.dex" "$WORK/camera.zst" -o "$WORK/oneui95/camera.patch.dex"
echo "$cam_patch  $WORK/oneui95/camera.patch.dex" | sha256sum -c -
java -Xmx1g -cp "$CP" CameraReplayTest "$WORK/ready/oneui95/framework.jar" "$WORK/oneui95" "$WORK/camera-ready" "$D/camera.classes.txt"
mv "$WORK/camera-ready/framework.jar" "$WORK/ready/oneui95/framework.jar"
# Native marshaling and Java dispatch must agree. The original guarded
# five-field compatibility parcel already matches this AOSP host.
for filename in libcamera_client.so libcameracompatbilityinfo.so; do
    case "$filename" in
        libcamera_client.so) hash=fa8e9a30492053683100eb30103c8dc872234b759e113c549ac11abd01fc2476 ;;
        *) hash=720014ae5f57472b16183a563e1761798df3369a9dabe48a834158a5e2a9ce40 ;;
    esac
    if [ -n "$BASES" ]; then cp "$BASES/$filename" "$WORK/$filename"; else
        get "$hash" "$WORK/$filename" "$FILES/sets-1/$hash" ||
            get "$hash" "$WORK/$filename" "$FILES/sets-2/$hash"
    fi
    echo "$hash  $WORK/$filename" | sha256sum -c -
done
python3 "$HERE/patch_oneui95_camera_native.py" "$HERE/../OneOS-source/switcher/patches/pixel_camera_native.py" "$D/host_camera_a05.txt" "$WORK/libcamera_client.so" "$WORK/ready/oneui95/libcamera_client.so"
echo "093216e748eb55f47442ee8a5f909f1b7546eac938e2904a57d7b6811ba7bde1  $WORK/ready/oneui95/libcamera_client.so" | sha256sum -c -
cp "$WORK/libcameracompatbilityinfo.so" "$WORK/ready/oneui95/"
(cd "$WORK/ready/oneui95"; sha256sum libcamera_client.so libcameracompatbilityinfo.so > camera.sha256)

for type in framework services; do
    "$SDK/build-tools/36.0.0/zipalign" -c 4 "$WORK/ready/oneui95/$type.jar"
    (cd "$WORK/ready/oneui95"; sha256sum "$type.jar" > "$type.sha256")
done
cp "$WORK/dex/classes.dex" "$WORK/oneui95-stock-reader.dex"
# Preserve alignment of the primary runner by realigning the resulting archive.
cp "$OUT" "$WORK/combined.jar"
python3 - "$WORK" <<'PY'
import pathlib,sys,zipfile
w=pathlib.Path(sys.argv[1])
with zipfile.ZipFile(w/"combined.jar", "a", compression=zipfile.ZIP_DEFLATED) as z:
    files=[w/"oneui95-stock-reader.dex",w/"ready/oneui95/services.jar",w/"ready/oneui95/services.sha256",w/"ready/oneui95/framework.jar",w/"ready/oneui95/framework.sha256",w/"ready/oneui95/libcamera_client.so",w/"ready/oneui95/libcameracompatbilityinfo.so",w/"ready/oneui95/camera.sha256"]
    for f in files:
        e=zipfile.ZipInfo(f.relative_to(w).as_posix(),(2009,1,1,0,0,0))
        assert e.filename not in z.namelist()
        z.writestr(e,f.read_bytes(),compress_type=zipfile.ZIP_STORED if f.name=="oneui95-stock-reader.dex" else zipfile.ZIP_DEFLATED)
    assert z.testzip() is None
PY
"$SDK/build-tools/36.0.0/zipalign" -f 4 "$WORK/combined.jar" "$WORK/aligned.jar"
"$SDK/build-tools/36.0.0/zipalign" -c 4 "$WORK/aligned.jar"
test "$(stat -c %s "$WORK/aligned.jar")" -lt 268435456
mv "$WORK/aligned.jar" "$OUT"
echo "PASS: One UI 9.5 prebuilt framework and runtime-coded guarded services audited; tiny stock reader only on device; device ART not tested"
