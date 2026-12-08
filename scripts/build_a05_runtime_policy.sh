#!/usr/bin/env bash
# Reconstruct the reviewed class-only deltas and the Android DEX replay tool.
set -euo pipefail
export TZ=UTC
HERE=$(cd "$(dirname "$0")" && pwd)
D="$HERE/a05-runtime-policy-delta"
WORK=$(mktemp -d)
trap 'rm -rf "$WORK"' EXIT
OUT=$1
SDK=$2
BASES="${3:-}"
mkdir -p "$WORK/deps" "$WORK/classes" "$WORK/tool" "$WORK/dex" "$WORK/ready"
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
javac --release 11 -cp "$CP" -d "$WORK/tool" "$HERE/OneOSA05PolicyReplay.java" "$HERE/OneOSExt4Framework.java"
"$SDK/build-tools/36.0.0/d8" --min-api 35 --output "$WORK/dex" $(find "$WORK/tool" -name '*.class' | sort) "$WORK"/deps/*.jar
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
    dex=list((w/"dex").glob("classes*.dex"))
    if [f.name for f in dex] != ["classes.dex"]: raise ValueError("runner must have one DEX")
    for f in dex+sorted((w/"policy").rglob("*.dex")):
        name=f.name if f.parent.name=="dex" else f.relative_to(w).as_posix()
        e=zipfile.ZipInfo(name,(2009,1,1,0,0,0))
        z.writestr(e,f.read_bytes(),compress_type=zipfile.ZIP_STORED if name=="classes.dex" else zipfile.ZIP_DEFLATED)
ZIP
"$SDK/build-tools/36.0.0/zipalign" -f 4 "$WORK/tool.jar" "$WORK/aligned.jar"
for set_id in x9u-in-1105-sultra nothing-a pixelos; do
    orig="$WORK/$set_id"
    result="$WORK/result-$set_id"
    mkdir "$result"
    java -Xmx512m -cp "$WORK/tool:$CP" OneOSA05PolicyReplay "$WORK/aligned.jar" "$set_id" "$orig/framework.jar" "$orig/services.jar" "$result"
    for typ in framework services; do "$SDK/build-tools/36.0.0/zipalign" -c 4 "$result/$typ.jar"; done
    java -Xmx3g -cp "$CP" OriginOsGuardAudit "$orig/framework.jar" "$orig/services.jar" "$result"
    mkdir "$WORK/ready/$set_id"
    mv "$result/services.jar" "$WORK/ready/$set_id/"
    (cd "$WORK/ready/$set_id"; sha256sum services.jar > services.sha256)
    rm -rf "$result"
done
# Intentional negative tests: a rejected mismatched input is a PASS, not a
# GitHub Actions error annotation. Capture stderr only in these tests and
# require the precise expected exception and ordinary Java failure status.
# An unexpected exception, crash, timeout or accepted bad input still fails CI.
expect_rejection() {
    local reason=$1 log=$2 rc=0
    shift 2
    "$@" > "$log" 2>&1 || rc=$?
    if [ "$rc" -ne 1 ] ||
       ! grep -Fxq "Exception in thread \"main\" java.lang.IllegalStateException: $reason" "$log"; then
        echo "ERROR: negative test did not reject for the expected reason ($reason; exit $rc)" >&2
        cat "$log" >&2
        return 1
    fi
    echo "PASS: expected rejection ($reason)"
}
mkdir "$WORK/rejected-services" "$WORK/rejected-framework"
expect_rejection "guarded service hash mismatch" "$WORK/reject-services.log" \
    java -Xmx512m -cp "$WORK/tool:$CP" OneOSA05PolicyReplay "$WORK/aligned.jar" pixelos "$WORK/nothing-a/framework.jar" "$WORK/nothing-a/services.jar" "$WORK/rejected-services"
test -z "$(ls -A "$WORK/rejected-services")"
expect_rejection "stock network-policy bodies differ from reviewed input" "$WORK/reject-framework.log" \
    java -Xmx512m -cp "$WORK/tool:$CP" OneOSA05PolicyReplay "$WORK/aligned.jar" pixelos "$WORK/nothing-a/framework.jar" "$WORK/pixelos/services.jar" "$WORK/rejected-framework"
test ! -e "$WORK/rejected-framework/framework.jar" && test ! -e "$WORK/rejected-framework/services.jar"
mkdir -p "$(dirname "$OUT")"
# Precompute the guarded service JARs. Never package the guarded framework:
# it may carry Samsung camera adaptations that the stock AOSP guest lacks.
python3 - "$WORK" <<'ZIP'
import pathlib,sys,zipfile,shutil
w=pathlib.Path(sys.argv[1])
with zipfile.ZipFile(w/"tool.jar","a",compression=zipfile.ZIP_DEFLATED,compresslevel=6) as z:
    for f in sorted((w/"ready").rglob("*")):
        if not f.is_file(): continue
        e=zipfile.ZipInfo(f.relative_to(w).as_posix(),(2009,1,1,0,0,0))
        e.compress_type=zipfile.ZIP_DEFLATED
        with f.open("rb") as src,z.open(e,"w") as dest:
            shutil.copyfileobj(src,dest,1024*1024)
    if z.testzip() is not None: raise ValueError("corrupt compatibility archive")
ZIP
"$SDK/build-tools/36.0.0/zipalign" -f 4 "$WORK/tool.jar" "$OUT"
test "$(stat -c %s "$OUT")" -lt 268435456
# Also exercise the exact stock-only mode and mount-free raw-image path that the phone executes.
mkdir "$WORK/framework-only"
java -Xmx512m -cp "$WORK/tool:$CP" OneOSA05PolicyReplay "$OUT" x9u-in-1105-sultra "$WORK/x9u-in-1105-sultra/framework.jar" "$WORK/x9u-in-1105-sultra/services.jar" "$WORK/framework-only" framework-only
"$SDK/build-tools/36.0.0/zipalign" -c 4 "$WORK/framework-only/framework.jar"
test ! -e "$WORK/framework-only/services.jar"
# The runner must extract exactly the stock framework from an actual ext4 image.
mkdir -p "$WORK/fixture/system/framework" "$WORK/image-output"
cp "$WORK/x9u-in-1105-sultra/framework.jar" "$WORK/fixture/system/framework/framework.jar"
truncate -s 256M "$WORK/system.raw"
mke2fs -q -F -t ext4 -b 4096 -d "$WORK/fixture" "$WORK/system.raw"
before=$(sha256sum "$WORK/system.raw")
java -Xmx512m -cp "$WORK/tool:$CP" OneOSA05PolicyReplay "$OUT" x9u-in-1105-sultra "$WORK/system.raw" "$WORK/x9u-in-1105-sultra/services.jar" "$WORK/image-output" image-framework-only
test "$before" = "$(sha256sum "$WORK/system.raw")"
test "$(cat "$WORK/image-output/stock.sha")" = "$(sha256sum "$WORK/x9u-in-1105-sultra/framework.jar" | cut -d' ' -f1)"
cmp "$WORK/image-output/framework.jar" "$WORK/framework-only/framework.jar"
test ! -e "$WORK/image-output/stock-framework.jar"
echo "PASS: prebuilt services and mount-free stock-only runner; three fixture replays and raw ext4 extraction audited; ART device test pending"

