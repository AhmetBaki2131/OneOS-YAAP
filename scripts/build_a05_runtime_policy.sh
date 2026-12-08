#!/usr/bin/env bash
# Reconstruct the reviewed class-only deltas and package audited, ready-to-bind JARs.
set -euo pipefail
export TZ=UTC
HERE=$(cd "$(dirname "$0")" && pwd)
D="$HERE/a05-runtime-policy-delta"
WORK=$(mktemp -d)
trap 'rm -rf "$WORK"' EXIT
OUT=$1
SDK=$2
BASES="${3:-}"
mkdir -p "$WORK/deps" "$WORK/classes" "$WORK/tool" "$WORK/ready"
test ! -e "$OUT"
get() {
    local sha=$1 path=$2 url=$3
    if [ ! -s "$path" ]; then curl --fail --location --retry 2 --silent --show-error --max-time 180 "$url" --output "$path"; fi
    echo "$sha  $path" | sha256sum -c -
}
dep() {
    local hash=$1 rel=$2 repo=$3 name
    name=$(basename "$rel")
    local target="$WORK/deps/$name"
    local source="$SDK/cmdline-tools/latest/lib/external/$rel"
    if [ -f "$source" ] && [ "$(sha256sum "$source" | cut -d' ' -f1)" = "$hash" ]; then cp "$source" "$target"; fi
    get "$hash" "$target" "$repo/$rel"
}
GOOGLE=https://dl.google.com/dl/android/maven2
MAVEN=https://repo.maven.apache.org/maven2
dep 11cc5e7b75b23feb65e41e28e5c225b4a77dbf7210d6cedd4bdb3f04c1f6ea24 com/android/tools/smali/smali-dexlib2/3.0.3/smali-dexlib2-3.0.3.jar "$GOOGLE"
dep a42edc9cab792e39fe39bb94f3fca655ed157ff87a8af78e1d6ba5b07c4a00ab com/google/guava/guava/31.1-jre/guava-31.1-jre.jar "$MAVEN"
dep a171ee4c734dd2da837e4b16be9df4661afab72a41adaf31eb84dfdaf936ca26 com/google/guava/failureaccess/1.0.1/failureaccess-1.0.1.jar "$MAVEN"
dep 766ad2a0783f2687962c8ad74ceecc38a28b9f72a2d085ee438b7813e928d0c7 com/google/code/findbugs/jsr305/3.0.2/jsr305-3.0.2.jar "$MAVEN"
CP="$WORK/classes:$(find "$WORK/deps" -name '*.jar' | sort | paste -sd:)"
javac -cp "$CP" -d "$WORK/classes" "$HERE/OriginOsNetworkPolicyBridge.java" "$HERE/ReplayOriginOsBridge.java" "$HERE/OriginOsGuardAudit.java"
javac --release 11 -cp "$CP" -d "$WORK/tool" "$HERE/OneOSA05PolicyReplay.java"
FILES=https://github.com/fahadalijaved/OneOS-files/releases/download
while read -r set_id typ original base delta patch bucket; do
    case "$bucket" in sets-1|sets-2) ;; *) echo "Unrecognized source bucket"; exit 1 ;; esac
    orig="$WORK/$set_id/$typ.jar"
    dest="$WORK/policy/$set_id"
    mkdir -p "$(dirname "$orig")" "$dest"
    if [ -n "$BASES" ]; then cp "$BASES/$set_id/$typ.jar" "$orig"; fi
    get "$original" "$orig" "$FILES/$bucket/$original"
    java -Xmx2g -cp "$CP" ReplayOriginOsBridge extract "$orig" "$D/$set_id/$typ.classes.txt" "$dest/$typ.base.dex"
    echo "$base  $dest/$typ.base.dex" | sha256sum -c -
    base64 -d "$D/$set_id/$typ.delta.zst.b64" > "$WORK/delta.zst"
    echo "$delta  $WORK/delta.zst" | sha256sum -c -
    zstd -q -d --patch-from="$dest/$typ.base.dex" "$WORK/delta.zst" -o "$dest/$typ.patch.dex"
    echo "$patch  $dest/$typ.patch.dex" | sha256sum -c -
    rm "$WORK/delta.zst"
done < "$D/pins.txt"
python3 - "$WORK" <<'ZIP'
import pathlib,sys,zipfile
w=pathlib.Path(sys.argv[1])
with zipfile.ZipFile(w/"tool.jar","w") as z:
    for f in sorted((w/"policy").rglob("*.dex")):
        name=f.relative_to(w).as_posix()
        e=zipfile.ZipInfo(name,(2009,1,1,0,0,0))
        z.writestr(e,f.read_bytes(),compress_type=zipfile.ZIP_DEFLATED)
ZIP

for set_id in x9u-in-1105-sultra nothing-a pixelos; do
    orig="$WORK/$set_id"
    result="$WORK/result-$set_id"
    mkdir "$result"
    java -Xmx512m -cp "$WORK/tool:$CP" OneOSA05PolicyReplay "$WORK/tool.jar" "$set_id" "$orig/framework.jar" "$orig/services.jar" "$result"
    for typ in framework services; do "$SDK/build-tools/36.0.0/zipalign" -c 4 "$result/$typ.jar"; done
    java -Xmx3g -cp "$CP" OriginOsGuardAudit "$orig/framework.jar" "$orig/services.jar" "$result"
    mkdir "$WORK/ready/$set_id"
    mv "$result/framework.jar" "$result/services.jar" "$WORK/ready/$set_id/"
    sha256sum "$orig/framework.jar" | cut -d' ' -f1 > "$WORK/ready/$set_id/stock.sha"
    sha256sum "$orig/services.jar" | cut -d' ' -f1 > "$WORK/ready/$set_id/guard.sha"
    (cd "$WORK/ready/$set_id"; sha256sum framework.jar services.jar stock.sha guard.sha > output.sha256)
    rmdir "$result"
done
# Wrong set / service digest must be rejected before any JAR is created.
mkdir "$WORK/rejected"
if java -Xmx512m -cp "$WORK/tool:$CP" OneOSA05PolicyReplay "$WORK/tool.jar" pixelos "$WORK/nothing-a/framework.jar" "$WORK/nothing-a/services.jar" "$WORK/rejected"; then
    echo "ERROR: wrong service accepted"; exit 1
fi
test -z "$(ls -A "$WORK/rejected")"
if java -Xmx512m -cp "$WORK/tool:$CP" OneOSA05PolicyReplay "$WORK/tool.jar" pixelos "$WORK/nothing-a/framework.jar" "$WORK/pixelos/services.jar" "$WORK/rejected"; then
    echo "ERROR: wrong framework accepted"; exit 1
fi
test ! -e "$WORK/rejected/framework.jar" && test ! -e "$WORK/rejected/services.jar"
mkdir -p "$(dirname "$OUT")"
python3 - "$WORK/ready" "$OUT" <<'ZIP'
import pathlib,sys,zipfile,shutil
root=pathlib.Path(sys.argv[1])
with zipfile.ZipFile(sys.argv[2],"x",compression=zipfile.ZIP_DEFLATED,compresslevel=6) as z:
    for f in sorted(root.rglob("*")):
        if not f.is_file(): continue
        e=zipfile.ZipInfo(f.relative_to(root).as_posix(),(2009,1,1,0,0,0))
        e.compress_type=zipfile.ZIP_DEFLATED
        with f.open("rb") as src,z.open(e,"w") as dest:
            shutil.copyfileobj(src,dest,1024*1024)
    if z.testzip() is not None: raise ValueError("corrupt compatibility archive")
ZIP
test "$(stat -c %s "$OUT")" -lt 268435456
echo "PASS: prebuilt signed-stage policy bundle; all three fixture replays audited; phone boot test pending"
