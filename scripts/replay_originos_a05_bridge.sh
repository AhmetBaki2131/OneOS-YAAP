#!/usr/bin/env bash
# Reconstruct the audited test candidates from public OneOS overlay inputs.
set -euo pipefail
export TZ=UTC
HERE=$(cd "$(dirname "$0")" && pwd)
D="$HERE/originos-a05-delta"
WORK=$(mktemp -d)
trap 'rm -rf "$WORK"' EXIT
OUT=$1
SDK=$2
BASES="${3:-}"
mkdir -p "$OUT"
test ! -e "$OUT/framework.jar" && test ! -e "$OUT/services.jar" && test ! -e "$OUT/vivo-services.jar"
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
javac -cp "$CP" -d "$WORK/classes" "$HERE/OriginOsNetworkPolicyBridge.java" "$HERE/ReplayOriginOsBridge.java" "$HERE/OriginOsGuardAudit.java" "$HERE/OriginOsSensorTransitionGuard.java" "$HERE/OriginOsVivoProxGuard.java" "$HERE/OriginOsStoragePathGuard.java" "$HERE/OriginOsBatteryHalGuard.java"
java_replay() { java -Duser.timezone=UTC -Xmx3g -cp "$CP" ReplayOriginOsBridge "$@"; }
FILES=https://github.com/fahadalijaved/OneOS-files/releases/download
if [ -n "$BASES" ]; then
    cp "$BASES/framework_patched.jar" "$WORK/framework.jar"
    cp "$BASES/services_patched.jar" "$WORK/services.jar"
    if [ -f "$BASES/vivo-services_patched.jar" ]; then cp "$BASES/vivo-services_patched.jar" "$WORK/vivo-services.jar"; fi
fi
get 1ce25f4cc744de26b47209919878b1bd514de1346ab879d3ab385c2897ebaf9c "$WORK/framework.jar" "$FILES/sets-2/1ce25f4cc744de26b47209919878b1bd514de1346ab879d3ab385c2897ebaf9c"
get f1f8eaf66dbfe6702b320612c7157fec6b5da3d5e74d1b5df05b95270827a6ea "$WORK/services.jar" "$FILES/sets-1/f1f8eaf66dbfe6702b320612c7157fec6b5da3d5e74d1b5df05b95270827a6ea"
rebuild() {
    local n=$1 oldsha=$2 patchsha=$3 outsha=$4
    java_replay extract "$WORK/$n.jar" "$D/$n.classes.txt" "$WORK/$n.base.dex"
    echo "$oldsha  $WORK/$n.base.dex" | sha256sum -c -
    zstd -q -d --patch-from="$WORK/$n.base.dex" "$D/$n.delta.zst" -o "$WORK/$n.patch.dex"
    echo "$patchsha  $WORK/$n.patch.dex" | sha256sum -c -
    local mode=replay
    if [ "$n" = framework ]; then mode=replay-vivo-guarded; fi
    java_replay "$mode" "$WORK/$n.jar" "$WORK/$n.patch.dex" "$OUT/$n.jar" "$D/$n.classes.txt" "$D/$n.remove.txt" "$SDK/build-tools/36.0.0/zipalign"
    echo "$outsha  $OUT/$n.jar" | sha256sum -c -
}
rebuild framework 9402010086e4be1d71467649816543bd30952872f5cfa985d18915b1bf21f444 9d34be78e14d4d0242c1f430e27af7b05038f5878879a0cfba55e368da62671b f110fd285631e7db0cb73de92dcf58dd5ce67eac345d3dec4a0173434437e9be
rebuild services 67409615776f1000d83387d6197d1989c5fb49130ca66fa5e03fbeee14d096b1 4f8b7b803f33b36baee4f419e123d64ab9ced8cf16e865a08ab15af382c1bf09 33b5b3883c9987fd852d5284103b2d7741afdf0e1b04f5b7d8b7d4978de2058e
# The exact replay above is pinned before the narrow sensor null guard.
mv "$OUT/services.jar" "$WORK/services-replayed.jar"
java -Duser.timezone=UTC -Xmx3g -cp "$CP" OriginOsSensorTransitionGuard "$WORK/services-replayed.jar" "$OUT/services.jar" "$SDK/build-tools/36.0.0/zipalign"
echo "d5ab66ebf11d79721ae27bba43d078f7177280ade7ece808f18940aa403234a1  $OUT/services.jar" | sha256sum -c -
# AOSP installd accepts absolute code paths, not Vivo's encoded cache key.
mv "$OUT/services.jar" "$WORK/services-sensor-guarded.jar"
java -Duser.timezone=UTC -Xmx3g -cp "$CP" OriginOsStoragePathGuard "$WORK/services-sensor-guarded.jar" "$OUT/services.jar" "$SDK/build-tools/36.0.0/zipalign"
echo "1f8a5316efd62152cbeae663a71c5c3a67e66b73f74e4a9df93df55bce102ade  $OUT/services.jar" | sha256sum -c -
# A05's standard Health HAL exposes physical charging values, not Vivo flags.
mv "$OUT/services.jar" "$WORK/services-storage-guarded.jar"
java -Duser.timezone=UTC -Xmx3g -cp "$CP" OriginOsBatteryHalGuard "$WORK/services-storage-guarded.jar" "$OUT/services.jar" "$SDK/build-tools/36.0.0/zipalign"
echo "fa1721c160cf408574ee37e429b130df7a14721b2142765786acd0a269a086fe  $OUT/services.jar" | sha256sum -c -
# Exact donor Vivo service: skip only the absent SceneRecognize boot callback.
get da6f0085daff3a9a146d31bee7c0b09db5004c3a0c31861b189b11b93d6cce0e "$WORK/vivo-services.jar" "$FILES/sets-1/da6f0085daff3a9a146d31bee7c0b09db5004c3a0c31861b189b11b93d6cce0e"
java -Duser.timezone=UTC -Xmx3g -cp "$CP" OriginOsVivoProxGuard "$WORK/vivo-services.jar" "$OUT/vivo-services.jar" "$SDK/build-tools/36.0.0/zipalign"
echo "5e6b5dda6410f5bd147b66738e10ce85baf54f861f7bdf5318cf12b0c4269012  $OUT/vivo-services.jar" | sha256sum -c -
echo "Verified deterministic framework and both guarded services JARs; Vivo transition and proximity boot callback null guards; A05 Health HAL metadata guard."
