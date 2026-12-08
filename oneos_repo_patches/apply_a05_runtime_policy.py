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
A05_RUNTIME_POLICY_DIR=''
A05_RUNTIME_STOCK_SHA=''
A05_RUNTIME_FRAMEWORK_SHA=''
A05_RUNTIME_SERVICES_SHA=''
case "${ONEOS_PROFILE:-}" in
a05-f|a05-m)
    a05_set=''
    for a05_id in x9u-in-1105-sultra nothing-a pixelos; do
        if grep -Eq '"set"[[:space:]]*:[[:space:]]*"'"$a05_id"'"' "$STAGE/.oneos_stage"; then
            a05_set=$a05_id
            break
        fi
    done
    if [ "$APP" = 1 ] && [ -n "$a05_set" ] && [ "$(getprop ro.build.version.sdk)" = 37 ]; then
        a05_sha() { "$BB" sha256sum "$1" 2>/dev/null | cut -d' ' -f1; }
        a05_hf=$(a05_sha /system/framework/framework.jar)
        a05_hs=$(a05_sha /system/framework/services.jar)
        a05_hc=$(a05_sha /apex/com.android.tethering/javalib/service-connectivity.jar)
        echo "A05 policy: checking $a05_set on ${ONEOS_PROFILE}; host ABI $a05_hf $a05_hs $a05_hc"
        if [ "$a05_hf" = @HF@ ] && [ "$a05_hs" = @HS@ ] && [ "$a05_hc" = @HC@ ]; then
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
                rm -f "$a05_old"/framework.jar "$a05_old"/services.jar "$a05_old"/framework.base.dex "$a05_old"/framework.patch.dex "$a05_old"/services.base.dex "$a05_old"/services.patch.dex "$a05_old"/preimage.dex "$a05_old"/rebuilt.dex "$a05_old"/stock.sha "$a05_old"/replay.step "$a05_old"/runner.dex "$a05_old"/services.sha256 "$a05_old"/stock-framework.jar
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
"$bb" unzip -p "$stage/OneOSA05PolicyReplay.jar" classes.dex > "$work/runner.dex"
[ -s "$work/runner.dex" ] || exit 3
chmod 444 "$work/runner.dex"
"$bb" unzip -p "$stage/OneOSA05PolicyReplay.jar" "ready/$set_id/services.jar" > "$work/services.jar"
"$bb" unzip -p "$stage/OneOSA05PolicyReplay.jar" "ready/$set_id/services.sha256" > "$work/services.sha256"
awk 'NF == 2 && length($1) == 64 && $1 !~ /[^0-9a-f]/ && $2 == "services.jar" { ok=1 } END { exit !ok || NR != 1 }' "$work/services.sha256"
(cd "$work" && "$bb" sha256sum -c services.sha256)
checkpoint runtime-start
[ -x /system/bin/app_process64 ] || exit 3
CLASSPATH="$work/runner.dex" "$bb" timeout -s TERM 180 /system/bin/app_process64 -Xmx512m -Djava.io.tmpdir="$work" /system/bin OneOSA05PolicyReplay "$stage/OneOSA05PolicyReplay.jar" "$set_id" "$stage/system.raw" "$stage/services_patched.jar" "$work" image-framework-only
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
            A05_RUNTIME_POLICY_READY=1
            echo "A05 policy: READY ($a05_set) stock framework and prebuilt guarded services verified before host stop"
        else
            echo "A05 policy: SKIPPED ($a05_set) host ABI differs from reviewed Android 17 build"
            [ "$a05_hc" != @HC@ ] || refuse "A05 policy: host ABI differs from reviewed Android 17 build"
        fi
    fi
    ;;
esac
export A05_RUNTIME_POLICY_READY A05_RUNTIME_POLICY_DIR A05_RUNTIME_STOCK_SHA A05_RUNTIME_FRAMEWORK_SHA A05_RUNTIME_SERVICES_SHA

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
    echo "A05 policy: APPLIED; stock framework and prebuilt guarded services mounted"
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
         '    verdict_seconds=90\n    case "$M_PROFILE:$M_SET" in\n        a05-f:x9u-in-1105-sultra|a05-m:x9u-in-1105-sultra|a05-f:nothing-a|a05-m:nothing-a|a05-f:pixelos|a05-m:pixelos) verdict_seconds=240 ;;\n    esac\n    verdict=$(switch_verdict "$sid" "$STAGE/takeover_app.log" "$verdict_seconds")')
    edit(gradle,'    "OneOSEdmStub.dex" to File(repoRoot, "switcher/assets/OneOSEdmStub.dex"),',
        '    "OneOSEdmStub.dex" to File(repoRoot, "switcher/assets/OneOSEdmStub.dex"),\n    "'+ASSET+'" to File(repoRoot, "switcher/assets/'+ASSET+'"),')
    edit(test,'"OneOSEdmStub.dex", "OneOSOverlayDimen.dex"','"OneOSEdmStub.dex", "'+ASSET+'", "OneOSOverlayDimen.dex"')
    anchor='echo "Preflight passed (ONEOS_APP=$APP, profile ${ONEOS_PROFILE:-none}, busybox $BB, resetprop $RP, mount namespace $SELF_NS)"'
    edit(switch,anchor,BLOCK+anchor)
    edit(prepare,'guarded_services="$STAGE/services_patched.jar"\n','guarded_services="$STAGE/services_patched.jar"\n'+SERVICE)
    edit(prepare,'if [ "$ORIGINOS_A05_POLICY" = 1 ]; then\n    [ -f "$ROOTFS/system/framework/framework.jar" ]',FRAMEWORK+'\n    [ -f "$ROOTFS/system/framework/framework.jar" ]')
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

