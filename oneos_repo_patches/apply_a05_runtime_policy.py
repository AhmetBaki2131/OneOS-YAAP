#!/usr/bin/env python3
"""Wire the prebuilt guarded services and mount-free stock-only replay utility into A05 AOSP preflight."""
from pathlib import Path
import argparse

ASSET = "OneOSA05PolicyReplay.jar"
HOST_F = "01309279063858e060192b0fa1a5441a8a0bb0b6b7f5aca19e96ad7c0d367304"
HOST_S = "7b7ce38bb402238953ee12f9315092db9e9b966d2145cac8543a4486d2fa112e"
HOST_C = "69507b486a1e6db77b1a3b4810db5c43753f3a9fe6219638a0d58c3067ce8c70"
BLOCK = r'''# A05: reconstruct a network-policy-only bridge from the guest's OWN
# framework (not Samsung's guarded camera framework). The helper and both
# input files are already covered by the signed stage checks above.
# No host service stops, changes to partitions or writable image mounts.
A05_RUNTIME_POLICY_READY=0
A05_RUNTIME_POLICY_SET=''
A05_RUNTIME_POLICY_DIR=''
A05_RUNTIME_STOCK_SHA=''
A05_RUNTIME_FRAMEWORK_SHA=''
A05_RUNTIME_SERVICES_SHA=''
case "${ONEOS_PROFILE:-}" in
a05-f|a05-m)
    a05_set=''
    for a05_id in x9u-in-1105-sultra nothing-a pixelos oneui95; do
        if grep -Eq '"set"[[:space:]]*:[[:space:]]*"'"$a05_id"'"' "$STAGE/.oneos_stage"; then
            a05_set=$a05_id
            break
        fi
    done
    if [ "$APP" = 1 ] && [ "$a05_set" = oneui95 ] && [ "$(getprop ro.build.version.sdk)" != 37 ]; then
        refuse "A05 policy: One UI 9.5 requires reviewed Android 17 host"
    fi
    if [ "$APP" = 1 ] && [ -n "$a05_set" ] && [ "$(getprop ro.build.version.sdk)" = 37 ]; then
        a05_sha() { "$BB" sha256sum "$1" 2>/dev/null | cut -d' ' -f1; }
        a05_hf=$(a05_sha /system/framework/framework.jar)
        a05_hs=$(a05_sha /system/framework/services.jar)
        a05_hc=$(a05_sha /apex/com.android.tethering/javalib/service-connectivity.jar)
        echo "A05 policy: checking $a05_set on ${ONEOS_PROFILE}; host ABI $a05_hf $a05_hs $a05_hc"
        if [ "$a05_hf" = @HF@ ] && [ "$a05_hs" = @HS@ ] && [ "$a05_hc" = @HC@ ]; then
            if [ "$a05_set" = oneui95 ]; then
                [ -f "$STAGE/samsung.lifeguard_payload.img" ] &&
                    [ "$(a05_sha "$STAGE/samsung.lifeguard_payload.img")" = a34476a1ddd596b3fc070be118b3bc3736100ab7f9ae9b671b07d8cae70f168d ] &&
                    awk '$2 == "samsung.lifeguard_payload.img" {f=1} END {exit !f}' "$SUMS" ||
                    refuse "A05 policy: missing verified One UI 9.5 LifeGuard; prepare again"
                [ -f "$STAGE/samsung.media.imagecodec.system_payload.img" ] && [ ! -L "$STAGE/samsung.media.imagecodec.system_payload.img" ] &&
                    [ "$(a05_sha "$STAGE/samsung.media.imagecodec.system_payload.img")" = 4bfedaacd58cc8eb3d11d99fdc3995a703bd1dd7c4a07517e956297af394ddbe ] &&
                    awk '$2 == "samsung.media.imagecodec.system_payload.img" {f=1} END {exit !f}' "$SUMS" ||
                    refuse "A05 policy: missing verified One UI 9.5 ImageCodec; prepare again"
                [ "$(a05_sha "$STAGE/framework_patched.jar")" = 6e1fd904e961bc3d93b6b7890d20c7ca287dfbec9858de2217104b1dc586fbab ] ||
                    refuse "A05 policy: unreviewed One UI 9.5 framework guard"
                a05_sv_guard=$(awk '$2=="services_patched.jar" {print $1}' "$STAGE/guards.txt")
                [ "$a05_sv_guard" = 5aa6f0b1ba34db2cffb8f2b6df824ac97d46ec07496eb06c0fd564b89ad94e7a ] &&
                    [ "$(a05_sha "$STAGE/services_patched.jar")" = "$a05_sv_guard" ] ||
                    refuse "A05 policy: staged service guard mismatch (expected audited runtime-coded One UI 9.5 services)"
                # Stage preflight has already validated the unchanged raw image identity.
                [ "$(awk 'NR == 1 {print $2}' "$STAGE/system.raw.id")" = b3056a4613afe4584bb1f9ee40561a98f70e0898ceeafec2b4d156c0a59f6523 ] ||
                    refuse "A05 policy: unreviewed One UI 9.5 system image"
            fi
            # Stages from an older app cannot run an unlisted helper.
            awk '$2 == "OneOSA05PolicyReplay.jar" { f=1 } END { exit !f }' "$SUMS" ||
                refuse "A05 policy: signed replay tool missing; prepare again"
            [ -f "$STAGE/OneOSA05PolicyReplay.jar" ] && [ ! -L "$STAGE/OneOSA05PolicyReplay.jar" ] &&
                root_only "$STAGE/OneOSA05PolicyReplay.jar" || refuse "A05 policy: invalid replay tool"
            [ ! -L "$STAGE/tmp" ] && mkdir -p "$STAGE/tmp" &&
                root_only "$STAGE/tmp" || refuse "A05 policy: invalid work folder"
            # Delete only known, inert files from earlier replay workdirs.
            # Nothing is removed recursively and a mounted directory is skipped.
            for a05_old in "$STAGE"/tmp/a05-policy.*; do
                [ -d "$a05_old" ] && [ ! -L "$a05_old" ] && root_only "$a05_old" || continue
                awk -v p="$a05_old" '$5 == p || index($5,p "/") == 1 { f=1 } END { exit !f }' /proc/self/mountinfo && continue
                rm -f "$a05_old"/framework.jar "$a05_old"/services.jar "$a05_old"/framework.base.dex "$a05_old"/framework.patch.dex "$a05_old"/services.base.dex "$a05_old"/services.patch.dex "$a05_old"/preimage.dex "$a05_old"/rebuilt.dex "$a05_old"/stock.sha "$a05_old"/replay.step "$a05_old"/runner.dex "$a05_old"/services.sha256 "$a05_old"/framework.sha256 "$a05_old"/stock-framework.jar "$a05_old"/libcamera_client.so "$a05_old"/libcameracompatbilityinfo.so
                rmdir "$a05_old"/image "$a05_old" 2>/dev/null || true
            done
            A05_RUNTIME_POLICY_DIR=$("$BB" mktemp -d "$STAGE/tmp/a05-policy.XXXXXX") ||
                refuse "A05 policy: could not create work folder"
            chmod 700 "$A05_RUNTIME_POLICY_DIR" || refuse "A05 policy: unsafe work folder"
            # The signed raw image is verified above. Read it as a normal
            # file, without kernel loop nodes, mount permissions or journal
            # replay. This is safe while the host is still fully running.
            printf '%s\n' extract > "$A05_RUNTIME_POLICY_DIR/replay.step"
            "$BB" sh -s -- "$BB" "$STAGE" "$A05_RUNTIME_POLICY_DIR" "$a05_set" <<'A05POLICY'
set -eu
bb=$1; stage=$2; work=$3; set_id=$4
checkpoint() { printf '%s\n' "$1" > "$work/replay.step"; echo "A05 policy: $1 ($set_id)"; }
checkpoint extract
if [ "$set_id" = oneui95 ]; then
    # The large guarded JARs are constructed and audited on CI, not on this host.
    "$bb" unzip -p "$stage/OneOSA05PolicyReplay.jar" oneui95-stock-reader.dex > "$work/runner.dex"
    "$bb" unzip -p "$stage/OneOSA05PolicyReplay.jar" ready/oneui95/services.jar > "$work/services.jar"
    "$bb" unzip -p "$stage/OneOSA05PolicyReplay.jar" ready/oneui95/services.sha256 > "$work/services.sha256"
    awk 'NF == 2 && length($1) == 64 && $1 !~ /[^0-9a-f]/ && $2 == "services.jar" { ok=1 } END { exit !ok || NR != 1 }' "$work/services.sha256"
    (cd "$work" && "$bb" sha256sum -c services.sha256)
    "$bb" unzip -p "$stage/OneOSA05PolicyReplay.jar" ready/oneui95/framework.jar > "$work/framework.jar"
    "$bb" unzip -p "$stage/OneOSA05PolicyReplay.jar" ready/oneui95/framework.sha256 > "$work/framework.sha256"
    awk 'NF == 2 && length($1) == 64 && $1 !~ /[^0-9a-f]/ && $2 == "framework.jar" { ok=1 } END { exit !ok || NR != 1 }' "$work/framework.sha256"
    (cd "$work" && "$bb" sha256sum -c framework.sha256)
    for name in libcamera_client.so libcameracompatbilityinfo.so; do
        "$bb" unzip -p "$stage/OneOSA05PolicyReplay.jar" "ready/oneui95/$name" > "$work/$name"
    done
    (cd "$work" && printf '%s\n'         '093216e748eb55f47442ee8a5f909f1b7546eac938e2904a57d7b6811ba7bde1  libcamera_client.so'         '720014ae5f57472b16183a563e1761798df3369a9dabe48a834158a5e2a9ce40  libcameracompatbilityinfo.so' | "$bb" sha256sum -c -)
    chmod 444 "$work/libcamera_client.so" "$work/libcameracompatbilityinfo.so"
else
    "$bb" unzip -p "$stage/OneOSA05PolicyReplay.jar" classes.dex > "$work/runner.dex"
fi
[ -s "$work/runner.dex" ] || exit 3
chmod 444 "$work/runner.dex"
if [ "$set_id" != oneui95 ]; then
    "$bb" unzip -p "$stage/OneOSA05PolicyReplay.jar" "ready/$set_id/services.jar" > "$work/services.jar"
    "$bb" unzip -p "$stage/OneOSA05PolicyReplay.jar" "ready/$set_id/services.sha256" > "$work/services.sha256"
    awk 'NF == 2 && length($1) == 64 && $1 !~ /[^0-9a-f]/ && $2 == "services.jar" { ok=1 } END { exit !ok || NR != 1 }' "$work/services.sha256"
    (cd "$work" && "$bb" sha256sum -c services.sha256)
fi
checkpoint runtime-start
[ -x /system/bin/app_process64 ] || exit 3
if [ "$set_id" = oneui95 ]; then
    checkpoint health-callback-observation
    # Observe only; the original capability gate remains mandatory below.
    if CLASSPATH="$work/runner.dex:/system/framework/services.jar" "$bb" timeout -s TERM 20 /system/bin/app_process64 -Xmx32m -Djava.io.tmpdir="$work" /system/bin OneOSHealthCallbackProbe; then
        echo "A05 health: callback observation completed"
    else
        echo "A05 health: callback observation unavailable (diagnostic only)"
    fi
    checkpoint health-capability
    # Do not switch off the working host if the guest requires a missing HAL extension.
    CLASSPATH="$work/runner.dex:/system/framework/services.jar" "$bb" timeout -s TERM 20 /system/bin/app_process64 -Xmx32m -Djava.io.tmpdir="$work" /system/bin OneOSHealthCapabilityProbe
    checkpoint image-read
    # No dexlib, DEX rewriting or large Java heap here.
    CLASSPATH="$work/runner.dex" "$bb" timeout -s TERM 180 /system/bin/app_process64 -Xmx32m -Djava.io.tmpdir="$work" /system/bin OneOSExt4Framework "$stage/system.raw" "$work/stock-framework.jar"
    stock=06f7334e2c1e6cfe8ce2c215a4233656be4adace008c0b13b081f1ad519ea95e
    printf '%s  %s\n' "$stock" "$work/stock-framework.jar" | "$bb" sha256sum -c -
    printf '%s\n' "$stock" > "$work/stock.sha"
    rm -f "$work/stock-framework.jar"
    echo "A05 policy: exact prebuilt services and framework verified; no on-device DEX replay"
else
    CLASSPATH="$work/runner.dex" "$bb" timeout -s TERM 180 /system/bin/app_process64 -Xmx512m -Djava.io.tmpdir="$work" /system/bin OneOSA05PolicyReplay "$stage/OneOSA05PolicyReplay.jar" "$set_id" "$stage/system.raw" "$stage/services_patched.jar" "$work" image-framework-only
fi
rm -f "$work/runner.dex"
checkpoint outputs
[ -s "$work/framework.jar" ] && [ -s "$work/services.jar" ] && [ -s "$work/stock.sha" ] || exit 3
chmod 444 "$work/framework.jar" "$work/services.jar" "$work/stock.sha"
checkpoint complete
A05POLICY
            a05_rc=$?
            a05_step=$(cat "$A05_RUNTIME_POLICY_DIR/replay.step" 2>/dev/null)
            [ "$a05_rc" = 0 ] && [ "$a05_step" = complete ] ||
                refuse "A05 policy: stock replay rejected at $a05_step (exit $a05_rc); host Android remains running"
            A05_RUNTIME_STOCK_SHA=$(cat "$A05_RUNTIME_POLICY_DIR/stock.sha")
            A05_RUNTIME_FRAMEWORK_SHA=$(a05_sha "$A05_RUNTIME_POLICY_DIR/framework.jar")
            A05_RUNTIME_SERVICES_SHA=$(a05_sha "$A05_RUNTIME_POLICY_DIR/services.jar")
            for a05_hash in "$A05_RUNTIME_STOCK_SHA" "$A05_RUNTIME_FRAMEWORK_SHA" "$A05_RUNTIME_SERVICES_SHA"; do
                case "$a05_hash" in *[!0-9a-f]*|'') refuse "A05 policy: invalid replay digest" ;; esac
                [ "${#a05_hash}" = 64 ] || refuse "A05 policy: incomplete replay"
            done
            A05_RUNTIME_POLICY_SET=$a05_set
            A05_RUNTIME_POLICY_READY=1
            echo "A05 policy: READY ($a05_set) verified framework and guarded services ready before host stop"
        else
            echo "A05 policy: SKIPPED ($a05_set) host ABI differs from reviewed Android 17 build"
            [ "$a05_set" != oneui95 ] && [ "$a05_hc" != @HC@ ] || refuse "A05 policy: host ABI differs from reviewed Android 17 build"
        fi
    fi
    ;;
esac
export A05_RUNTIME_POLICY_READY A05_RUNTIME_POLICY_SET A05_RUNTIME_POLICY_DIR A05_RUNTIME_STOCK_SHA A05_RUNTIME_FRAMEWORK_SHA A05_RUNTIME_SERVICES_SHA

'''.replace("@HF@",HOST_F).replace("@HS@",HOST_S).replace("@HC@",HOST_C)

SERVICE = r'''# The dynamic candidate inherits the signed original guarded services JAR.
# Check that the real mounted stock framework is the one from preflight,
# and that both generated files still match preflight's verified outputs.
if [ "${A05_RUNTIME_POLICY_READY:-0}" = 1 ]; then
    case "$A05_RUNTIME_POLICY_DIR" in "$STAGE"/tmp/a05-policy.*) ;; *) exit 3 ;; esac
    [ -d "$A05_RUNTIME_POLICY_DIR" ] && [ ! -L "$A05_RUNTIME_POLICY_DIR" ] &&
        [ "$(stat -c %u:%a "$A05_RUNTIME_POLICY_DIR")" = 0:700 ] || exit 3
    for a05_f in framework.jar services.jar; do
        [ -f "$A05_RUNTIME_POLICY_DIR/$a05_f" ] && [ ! -L "$A05_RUNTIME_POLICY_DIR/$a05_f" ] &&
            [ "$(stat -c %u:%a "$A05_RUNTIME_POLICY_DIR/$a05_f")" = 0:444 ] || exit 3
    done
    [ ! -L "$ROOTFS/system" ] && [ ! -L "$ROOTFS/system/framework" ] &&
        [ ! -L "$ROOTFS/system/framework/framework.jar" ] || exit 3
    [ "$($BB sha256sum "$ROOTFS/system/framework/framework.jar" | cut -d' ' -f1)" = "$A05_RUNTIME_STOCK_SHA" ] &&
        [ "$($BB sha256sum "$A05_RUNTIME_POLICY_DIR/framework.jar" | cut -d' ' -f1)" = "$A05_RUNTIME_FRAMEWORK_SHA" ] &&
        [ "$($BB sha256sum "$A05_RUNTIME_POLICY_DIR/services.jar" | cut -d' ' -f1)" = "$A05_RUNTIME_SERVICES_SHA" ] || exit 3
    /system/bin/chcon u:object_r:system_file:s0 "$A05_RUNTIME_POLICY_DIR/framework.jar" "$A05_RUNTIME_POLICY_DIR/services.jar" ||
        { echo "ERROR: A05 policy: cannot label verified policy JARs"; exit 3; }
    guarded_services="$A05_RUNTIME_POLICY_DIR/services.jar"
    echo "A05 policy: verified prebuilt services selected"
fi
'''
FRAMEWORK = r'''if [ "${A05_RUNTIME_POLICY_READY:-0}" = 1 ]; then
    $BB umount -l "$ROOTFS/system/framework/framework.jar" 2>/dev/null || true
    $BB mount --bind "$A05_RUNTIME_POLICY_DIR/framework.jar" "$ROOTFS/system/framework/framework.jar" || exit 3
    [ "$(stat -c %d:%i "$ROOTFS/system/framework/framework.jar")" = "$(stat -c %d:%i "$A05_RUNTIME_POLICY_DIR/framework.jar")" ] || exit 3
    echo "A05 policy: APPLIED; verified framework and guarded services mounted"
elif [ "$ORIGINOS_A05_POLICY" = 1 ]; then'''

def once(s,a,b):
    if s.count(a)!=1: raise ValueError("runtime policy anchor mismatch: "+a[:80])
    return s.replace(a,b)

def transform(root):
    changes={}
    def edit(path,anchor,replacement):
        p=root/path
        changes[p]=once(changes.get(p,p.read_text()),anchor,replacement)
    model="app-android/core/root/src/main/kotlin/com/fahadali/oneos/core/root/RootScript.kt"
    rootsh="app-android/app/src/full/assets/root/oneos_root.sh"
    gradle="app-android/app/build.gradle.kts"
    test="app-android/core/root/src/test/kotlin/com/fahadali/oneos/core/root/StageAuditTest.kt"
    switch="switcher/assets/oneos_switch.sh"
    prepare="switcher/assets/guest_prepare.sh"
    # New read-only helper included in the same signed script manifest.
    edit(model,'"OneOSEdmStub.dex", "oneos_btaudio"','"OneOSEdmStub.dex", "'+ASSET+'", "oneos_btaudio"')
    edit(rootsh,'OneOSEdmStub.dex oneos_btaudio','OneOSEdmStub.dex '+ASSET+' oneos_btaudio')
    # Allow the bounded replay to finish before the launch UI receives a verdict.
    edit(rootsh,'    verdict=$(switch_verdict "$sid" "$STAGE/takeover_app.log" 90)',
         '    verdict_seconds=90\n    case "$M_PROFILE:$M_SET" in\n        a05-f:x9u-in-1105-sultra|a05-m:x9u-in-1105-sultra|a05-f:nothing-a|a05-m:nothing-a|a05-f:pixelos|a05-m:pixelos|a05-f:oneui95|a05-m:oneui95) verdict_seconds=240 ;;\n    esac\n    verdict=$(switch_verdict "$sid" "$STAGE/takeover_app.log" "$verdict_seconds")')
    edit(gradle,'    "OneOSEdmStub.dex" to File(repoRoot, "switcher/assets/OneOSEdmStub.dex"),',
        '    "OneOSEdmStub.dex" to File(repoRoot, "switcher/assets/OneOSEdmStub.dex"),\n    "'+ASSET+'" to File(repoRoot, "switcher/assets/'+ASSET+'"),')
    edit(test,'"OneOSEdmStub.dex", "OneOSOverlayDimen.dex"','"OneOSEdmStub.dex", "'+ASSET+'", "OneOSOverlayDimen.dex"')
    anchor='echo "Preflight passed (ONEOS_APP=$APP, profile ${ONEOS_PROFILE:-none}, busybox $BB, resetprop $RP, mount namespace $SELF_NS)"'
    edit(switch,anchor,BLOCK+anchor)
    edit(prepare,'guarded_services="$STAGE/services_patched.jar"\n','guarded_services="$STAGE/services_patched.jar"\n'+SERVICE)
    edit(prepare,'if [ "$ORIGINOS_A05_POLICY" = 1 ]; then\n    [ -f "$ROOTFS/system/framework/framework.jar" ]',FRAMEWORK+'\n    [ -f "$ROOTFS/system/framework/framework.jar" ]')

    # Exact Samsung donor module needed by SystemServiceRegistry and system_server.
    life_hash="a34476a1ddd596b3fc070be118b3bc3736100ab7f9ae9b671b07d8cae70f168d"
    codec_hash="4bfedaacd58cc8eb3d11d99fdc3995a703bd1dd7c4a07517e956297af394ddbe"
    # Keep root's exact staged file allowlist aligned with PackageSets.ONEUI95.
    # Fold8 and Android 16 have separate lists, and do not inherit this addition.
    edit(rootsh,'oneui95) echo "$SET_ONEUI framework_patched_oneui95.jar" ;;',
         'oneui95) echo "$SET_ONEUI framework_patched_oneui95.jar samsung.lifeguard_payload.img samsung.media.imagecodec.system_payload.img" ;;')
    modelset="app-android/core/model/src/main/kotlin/com/fahadali/oneos/core/model/PackageSets.kt"
    modeltest="app-android/core/model/src/test/kotlin/com/fahadali/oneos/core/model/PackageSetsTest.kt"
    edit(modelset,'    val ONEUI95 = PackageSet(', '    private val LIFEGUARD95 = PackageFile("samsung.lifeguard_payload.img", FileRole.APEX_PAYLOAD)\n    private val IMAGECODEC95 = PackageFile("samsung.media.imagecodec.system_payload.img", FileRole.APEX_PAYLOAD)\n\n    val ONEUI95 = PackageSet(')
    edit(modelset,'+ CAM95_FW + SHELL95,','+ CAM95_FW + SHELL95 + LIFEGUARD95 + IMAGECODEC95,')
    edit(modelset,'+ 58981151L + 372_736L,','+ 58981151L + 372_736L + 274_432L + 13_148_160L,')
    edit(modelset,'(ONEUI95.files - CAM95_FW.toSet()),','(ONEUI95.files - CAM95_FW.toSet() - LIFEGUARD95 - IMAGECODEC95),')
    edit(modelset,'ONEUI95.approxBytes + 333_304_867L','ONEUI95.approxBytes - 274_432L - 13_148_160L + 333_304_867L')
    edit(modelset,'(ONEUI95.files - CAM95_FW.toSet() - SHELL95)','(ONEUI95.files - CAM95_FW.toSet() - SHELL95 - LIFEGUARD95 - IMAGECODEC95)')
    edit(modelset,'ONEUI95.approxBytes - 372_736L','ONEUI95.approxBytes - 274_432L - 13_148_160L - 372_736L')
    edit(modeltest,'assertEquals(41, oneui.files.size)','assertEquals(43, oneui.files.size)')
    edit(modeltest,'assertEquals(23, oneui.files.count { it.role == FileRole.APEX_PAYLOAD })','assertEquals(25, oneui.files.count { it.role == FileRole.APEX_PAYLOAD })\n        assertEquals(FileRole.APEX_PAYLOAD, oneui.file("samsung.lifeguard_payload.img")?.role)\n        assertEquals(FileRole.APEX_PAYLOAD, oneui.file("samsung.media.imagecodec.system_payload.img")?.role)')
    for manifest in ("app-android/packages/oneui95.sha256","app-android/core/model/src/test/resources/packages/oneui95.sha256"):
        p=root/manifest
        source=p.read_text()
        if "samsung.lifeguard_payload.img" in source: raise ValueError("duplicate LifeGuard manifest entry")
        changes[p]=source.rstrip()+"\n"+life_hash+"  samsung.lifeguard_payload.img\n"+codec_hash+"  samsung.media.imagecodec.system_payload.img\n"
    edit(prepare,"# One UI guests: One UI's carrier configuration",
         '''# A05 One UI 9.5 requires the exact donor LifeGuard APEX, not a fake initializer.
case "${ONEOS_PROFILE:-}" in
    a05-f|a05-m)
        if [ "$ONEUI95_IMAGE" = 1 ] && [ "$A17_ON_A16" != 1 ]; then
            [ -f "$STAGE/samsung.lifeguard_payload.img" ] || { echo "ERROR: A05 LifeGuard payload missing"; exit 3; }
            mount_payload samsung.lifeguard com.samsung.android.lifeguard
            lg="$ROOTFS/apex/com.samsung.android.lifeguard"
            [ -r "$lg/javalib/framework-lifeguard.jar" ] &&
                [ -r "$lg/javalib/service-lifeguard.jar" ] &&
                [ -r "$lg/etc/classpaths/bootclasspath.pb" ] &&
                [ -r "$lg/etc/classpaths/systemserverclasspath.pb" ] &&
                grep -q "^com.samsung.android.lifeguard " "$STAGE/payload_loops" ||
                { echo "ERROR: A05 verified LifeGuard module not mounted"; exit 3; }
            echo "A05 One UI 9.5: exact LifeGuard APEX staged"
            # The donor libsimba.media.samsung.so requires this system APEX.
            [ -f "$STAGE/samsung.media.imagecodec.system_payload.img" ] || exit 3
            mount_payload samsung.media.imagecodec.system com.samsung.android.media.imagecodec.system || exit 3
            codec="$ROOTFS/apex/com.samsung.android.media.imagecodec.system"
            [ -r "$codec/lib64/libimagecodec.media.quram.so" ] &&
                grep -q "^com.samsung.android.media.imagecodec.system " "$STAGE/payload_loops" ||
                { echo "ERROR: A05 verified ImageCodec module not mounted"; exit 3; }
            echo "A05 One UI 9.5: exact ImageCodec APEX staged"
        fi ;;
esac
# One UI guests: One UI's carrier configuration''')
    edit(prepare, '# 0.5.45 (Tab S9 FE+', '''# Exact A05 camera ABI; generic Samsung camera libraries are intentionally
# not mounted by the custom-host path. These two reviewed files are.
if [ "${A05_RUNTIME_POLICY_READY:-0}" = 1 ] && [ "${A05_RUNTIME_POLICY_SET:-}" = oneui95 ]; then
    for cam in libcamera_client.so libcameracompatbilityinfo.so; do
        case "$cam" in
            libcamera_client.so) expect=093216e748eb55f47442ee8a5f909f1b7546eac938e2904a57d7b6811ba7bde1 ;;
            *) expect=720014ae5f57472b16183a563e1761798df3369a9dabe48a834158a5e2a9ce40 ;;
        esac
        src="$A05_RUNTIME_POLICY_DIR/$cam"
        dst="$ROOTFS/system/lib64/$cam"
        [ -f "$src" ] && [ ! -L "$src" ] && [ -f "$dst" ] && [ ! -L "$dst" ] &&
            [ "$(stat -c %u:%a "$src")" = 0:444 ] &&
            [ "$($BB sha256sum "$src" | cut -d' ' -f1)" = "$expect" ] || exit 3
        /system/bin/chcon u:object_r:system_file:s0 "$src" || exit 3
        $BB umount -l "$dst" 2>/dev/null || true
        $BB mount --bind "$src" "$dst" || exit 3
        [ "$(stat -c %d:%i "$src")" = "$(stat -c %d:%i "$dst")" ] || exit 3
    done
    echo "A05 One UI 9.5: verified native camera ABI mounted"
fi
# 0.5.45 (Tab S9 FE+''')
    edit(prepare,"# Wi-Fi (run 41): Pixel's wifi module uses the mainline supplicant",r'''# A05 One UI 9.5: resolve the donor ImageCodec from the guest's system
# default namespace. Retain the host's APEX namespaces and normal search order.
if [ "$A05_RUNTIME_POLICY_READY" = 1 ] && [ "$A05_RUNTIME_POLICY_SET" = oneui95 ]; then
    codec_path=/apex/com.samsung.android.media.imagecodec.system/lib64
    [ -r "$ROOTFS$codec_path/libimagecodec.media.quram.so" ] && [ -f "$GLD" ] || exit 3
    $BB mount --make-rprivate "$ROOTFS/linkerconfig" || exit 3
    codec_cfg="$STAGE/ld.config.oneui95-codec.txt"
    [ ! -L "$codec_cfg" ] || exit 3
    $BB awk -v dir="$codec_path" '
        /^\[[^]]+\]$/ { in_system = ($0 == "[system]") }
        in_system && /^namespace\.default\.search\.paths[[:space:]]*=/ {
            if (index($0,dir)==0) $0=$0 ":" dir
            count++
        }
        { print }
        END { if (count!=1) exit 3 }
    ' "$GLD" > "$codec_cfg" || { echo "ERROR: A05 ImageCodec system linker search path absent"; exit 3; }
    chmod 644 "$codec_cfg" || exit 3
    /system/bin/chcon "$(ls -Z "$GLD" | $BB awk '{print $1}')" "$codec_cfg" || exit 3
    $BB mount --bind "$codec_cfg" "$GLD" || exit 3
    [ "$(stat -c %d:%i "$GLD")" = "$(stat -c %d:%i "$codec_cfg")" ] || exit 3
    echo "A05 One UI 9.5: ImageCodec guest system linker path added"
fi
'''+"# Wi-Fi (run 41): Pixel's wifi module uses the mainline supplicant")
    start="switcher/assets/guest_start.sh"
    edit(start,'# OneOS: every guest process, not just zygote, needs the guest class paths:',
         '''# A05 One UI 9.5: require real donor class paths before zygote, instead of crashing Android.
case "${ONEOS_PROFILE:-}" in
    a05-f|a05-m)
        if grep -qx 'ro.build.PDA=S948BXXU6ZZKU' /system/build.prop; then
            case ":${BOOTCLASSPATH:-}:" in
                *:/apex/com.samsung.android.lifeguard/javalib/framework-lifeguard.jar:*) ;;
                *) echo "ERROR: A05 LifeGuard boot class path absent"; exit 3 ;;
            esac
            case ":${SYSTEMSERVERCLASSPATH:-}:${STANDALONE_SYSTEMSERVER_JARS:-}:" in
                *:/apex/com.samsung.android.lifeguard/javalib/service-lifeguard.jar:*) ;;
                *) echo "ERROR: A05 LifeGuard server class path absent"; exit 3 ;;
            esac
        fi ;;
esac
# OneOS: every guest process, not just zygote, needs the guest class paths:''')
    plain="app-android/core/model/src/main/kotlin/com/fahadali/oneos/core/model/Plain.kt"
    plain_test="app-android/core/model/src/test/kotlin/com/fahadali/oneos/core/model/PlainTest.kt"
    edit(plain,'            else -> PlainMessage("Couldn\'t switch", "Something didn\'t check out.',
         '            "a05 policy:" in p -> PlainMessage("A05 compatibility patch failed",\n'
         '                "Android is still running. " + when {\n'
         '                    "host abi differs" in p -> "This Android build needs a different patch."\n'
         '                    "originos needs a reviewed" in p -> "This OriginOS patch needs the exact reviewed A05F/M Android build."\n' 
         '                    "at namespace" in p -> "The private preparation environment could not start."\n'
         '                    "at loop-device" in p || "at image-mount" in p -> "The ROM image could not be read."\n'
         '                    "at stock-framework" in p || "at image-read" in p -> "The original ROM framework could not be read."\n'
         '                    "at extract" in p -> "Extracting the verified patch files failed."\n'
         '                    "exit 137" in p -> "Android terminated the patch process. Send the report so its memory use can be checked."\n'
         '                    "at runner" in p || "at runtime-start" in p -> "The ROM framework patch could not run."\n'
         '                    "at outputs" in p || "at cleanup" in p -> "The prepared patch could not be verified."\n'
         '                    else -> "The verified patch files could not be prepared."\n'
         '                }, FixAction.SEND_REPORT, defaultLabel(FixAction.SEND_REPORT))\n'
         '            "hyperos" in p && ("policy bridge:" in p || "unsupported host or stage" in p || "abi mismatch" in p) -> PlainMessage(\n'
         '                "HyperOS compatibility check failed", "Android is still running. This system needs the exact supported host and verified patch files.",\n'
         '                FixAction.SEND_REPORT, defaultLabel(FixAction.SEND_REPORT))\n'
         '            else -> PlainMessage("Couldn\'t switch", "Something didn\'t check out.')
    # The fork adds two explicit A05 regional profiles. Keep the inherited
    # independent phone-count assertion in sync, rather than skipping PlainTest.
    edit(plain_test,
         '"OneOS works on 72 Galaxy phones and tablets so far:',
         '"OneOS works on 74 Galaxy phones and tablets so far:')
    edit(plain_test,'        // The started switch\'s own refusal, passed on by root since 0.4.96.',
         '        val policy = r("A05 policy: stock replay rejected at runner (exit 1); host Android remains running")\n'
         '        assertEquals("A05 compatibility patch failed", policy.title)\n'
         '        assertTrue(policy.line, "framework patch could not run" in policy.line)\n'
         '        assertEquals(FixAction.SEND_REPORT, policy.action)\n'
         '        check(policy, Images.FIND_N6, "A05 patch runner")\n'
         '        val abi = r("A05 policy: host ABI differs from reviewed Android 17 build")\n'
         '        assertTrue(abi.line, "different patch" in abi.line)\n'
         '        val hyper = r("HyperOS China policy bridge: ABI mismatch; send the observed SHA-256 to the maintainer")\n'
         '        assertEquals("HyperOS compatibility check failed", hyper.title)\n'
         '        assertEquals(FixAction.SEND_REPORT, hyper.action)\n'
         '        // The started switch\'s own refusal, passed on by root since 0.4.96.')
    splash="app-android/app/src/full/res/values/strings_splash.xml"
    edit(splash,'<string name="splash_shutdown">Shutting down One UI</string>',
         '<string name="splash_shutdown">Checking and switching systems</string>')
    return changes
if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--root",required=True,type=Path)
    p.add_argument("--check",action="store_true")
    a=p.parse_args()
    for path,source in transform(a.root).items():
        if not a.check:path.write_text(source)
        print("CHECK" if a.check else "PATCH",path)


