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
    curl -fLsS --retry 2 --max-time 180 "$url" -o "$path"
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
cp "$HERE"/OneUi95{Extract,Build,PolicyReplay,AbiCheck}.java "$HERE"/{OneOSExt4Framework,A05RomAbiAudit,OneOSAudit}.java "$WORK/src/"
CP="$WORK/classes:$(find "$WORK/deps" -name '*.jar' | sort | paste -sd:)"
javac -cp "$CP" -d "$WORK/classes" "$WORK/src/"*.java
javac --release 11 -cp "$CP" -d "$WORK/tool" "$WORK/src/"{OneUi95PolicyReplay,OneOSA05PolicyReplay,OneOSExt4Framework}.java
"$SDK/build-tools/36.0.0/d8" --min-api 35 --output "$WORK/dex" $(find "$WORK/tool" -name '*.class' | sort) "$WORK"/deps/*.jar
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
for type in framework services; do
    "$SDK/build-tools/36.0.0/zipalign" -c 4 "$WORK/ready/oneui95/$type.jar"
    (cd "$WORK/ready/oneui95"; sha256sum "$type.jar" > "$type.sha256")
done
cp "$WORK/dex/classes.dex" "$WORK/oneui95-runner.dex"
# Preserve alignment of the primary runner by realigning the resulting archive.
cp "$OUT" "$WORK/combined.jar"
python3 - "$WORK" <<'PY'
import pathlib,sys,zipfile
w=pathlib.Path(sys.argv[1])
with zipfile.ZipFile(w/"combined.jar", "a", compression=zipfile.ZIP_DEFLATED) as z:
    files=[w/"oneui95-runner.dex"]+sorted((w/"ready/oneui95").glob("*"))
    for f in files:
        e=zipfile.ZipInfo(f.relative_to(w).as_posix(),(2009,1,1,0,0,0))
        assert e.filename not in z.namelist()
        z.writestr(e,f.read_bytes(),compress_type=zipfile.ZIP_STORED if f.name=="oneui95-runner.dex" else zipfile.ZIP_DEFLATED)
    assert z.testzip() is None
PY
"$SDK/build-tools/36.0.0/zipalign" -f 4 "$WORK/combined.jar" "$WORK/aligned.jar"
"$SDK/build-tools/36.0.0/zipalign" -c 4 "$WORK/aligned.jar"
test "$(stat -c %s "$WORK/aligned.jar")" -lt 268435456
mv "$WORK/aligned.jar" "$OUT"
echo "PASS: One UI 9.5 class-only bridge and prebuilt services; both guarded jars prebuilt; exact stock SHA required; device ART not tested"
