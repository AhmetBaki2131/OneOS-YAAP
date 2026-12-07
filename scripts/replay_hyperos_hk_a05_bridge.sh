#!/usr/bin/env bash
# Reconstruct the exact HyperOS Global hk r2 A05 policy bridge.
set -euo pipefail
export TZ=UTC
HERE=$(cd "$(dirname "$0")" && pwd)
D="$HERE/hyperos-hk-a05-delta"
WORK=$(mktemp -d)
trap 'rm -rf "$WORK"' EXIT
OUT=$1
SDK=$2
BASES="${3:-}"
VARIANT="${4:-global}"
case "$VARIANT" in global|china) ;; *) echo "Unknown HyperOS variant"; exit 2 ;; esac
mkdir -p "$OUT"
test ! -e "$OUT/framework.jar" && test ! -e "$OUT/services.jar"
mkdir -p "$WORK/deps" "$WORK/classes"
# Use exact dexlib dependencies from the audited Android SDK, falling back to
# the upstream Maven repositories if this runner carries a different SDK.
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
javac -cp "$CP" -d "$WORK/classes" "$HERE/OriginOsNetworkPolicyBridge.java" "$HERE/ReplayOriginOsBridge.java" "$HERE/OriginOsGuardAudit.java" "$HERE/OneOSAudit.java"
java_replay() { java -Duser.timezone=UTC -Xmx3g -cp "$CP" ReplayOriginOsBridge "$@"; }
FILES=https://github.com/fahadalijaved/OneOS-files/releases/download/sets-1
if [ -n "$BASES" ]; then
    cp "$BASES/framework_patched.jar" "$WORK/framework.jar"
    cp "$BASES/services_patched.jar" "$WORK/services.jar"
fi
if [ "$VARIANT" = china ]; then
    FW=039050a9c018cc98dd515c82e8d7f2a8731d0fc4b8c96a19d3f7c893036aeef9
    SV=c268cf92195bfca7792cbe4562217eaf99beba5c2b24fe1a77bed04005b3ccb8
else
    FW=b97cd4d84be630d80a7ea4ad10a4cf0d8b4b9b99ba0e697f0799c5dab769ca91
    SV=ca212255fcba050baef50249cafd996882630e5889b5b6c13f7d96ea0909a8c1
fi
get "$FW" "$WORK/framework.jar" "$FILES/$FW"
get "$SV" "$WORK/services.jar" "$FILES/$SV"
rebuild() {
    local n=$1 oldsha=$2 deltasha=$3 patchsha=$4 outsha=$5
    java_replay extract "$WORK/$n.jar" "$D/$n.classes.txt" "$WORK/$n.base.dex"
    echo "$oldsha  $WORK/$n.base.dex" | sha256sum -c -
    base64 -d "$D/$n.delta.zst.b64" > "$WORK/$n.delta.zst"
    echo "$deltasha  $WORK/$n.delta.zst" | sha256sum -c -
    zstd -q -d --patch-from="$WORK/$n.base.dex" "$WORK/$n.delta.zst" -o "$WORK/$n.patch.dex"
    echo "$patchsha  $WORK/$n.patch.dex" | sha256sum -c -
    java_replay replay "$WORK/$n.jar" "$WORK/$n.patch.dex" "$OUT/$n.jar" "$D/$n.classes.txt" /dev/null "$SDK/build-tools/36.0.0/zipalign"
    echo "$outsha  $OUT/$n.jar" | sha256sum -c -
}
if [ "$VARIANT" = china ]; then
    rebuild framework 04275255d4ae7d270d998d0c3ce787b9c2db12431efb68e982032d96746b80c8 e98933a65f2a1db959e496e21d6d6258ac4fb3c6cb59660f36a0e2c0e9331c07 8ad34f05f97043d25f171a8c6638d9de1f6f022ae35cacb4f39543e9ab72d7c1 0656c8a14e88300e00d6548a2c7215f9967121efd0b619eb5a876d9c82b6d9c8
    D="$HERE/hyperos-cn-a05-delta"
    rebuild services 2a17ae864068888fea2216de47696871999776853a4367b6d9805104121cd396 d647b2150b2a5ef630ddb6eca6d569205006fa4f0e49ebf88dbe884b34aea5e8 7e96c4107cbb03ef44db7d93b87a34ca97af80497cf2cc2dffcbcd1b7ade89af 022e41fa9e714b9e7f1a56dfd49ad2c2774bff8a586399afaba3916c3c55eafe
else
    rebuild framework 04275255d4ae7d270d998d0c3ce787b9c2db12431efb68e982032d96746b80c8 e98933a65f2a1db959e496e21d6d6258ac4fb3c6cb59660f36a0e2c0e9331c07 8ad34f05f97043d25f171a8c6638d9de1f6f022ae35cacb4f39543e9ab72d7c1 300806c53a243d5b56f4f58dac2f197e11d21005fc716e86e026535fc203635c
    rebuild services d079f524e70bb9c5339f0dc03d737f23759eed7a116a1a49051de7b48c8bcfa8 c32c611e79bfee3141a72c460d10aea85fc0affd91e9cc1f23db5f85e0686ee0 04f46635e2fd794a4b1456162b62ffb6066444b002770f25623c5a0175f17bf4 e285df6cadf07b685cffa6217dc25c6f29443beddd2cf797ba461b5126f5efaa
fi
java -Xmx3g -cp "$CP" OriginOsGuardAudit "$WORK/framework.jar" "$WORK/services.jar" "$OUT"
java -Xmx2g -cp "$CP" OneOSAudit "$WORK" "$OUT"
echo "PASS: exact HyperOS hk bridge and all unrelated guards verified (ART runtime not tested)"
