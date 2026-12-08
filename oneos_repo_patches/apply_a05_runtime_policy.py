#!/usr/bin/env python3
"""Wire signed, audited prebuilt policy JARs into A05 AOSP preflight."""
from pathlib import Path
import argparse

ASSET = "OneOSA05PolicyBundle.zip"
HOST_F = "01309279063858e060192b0fa1a5441a8a0bb0b6b7f5aca19e96ad7c0d367304"
HOST_S = "7b7ce38bb402238953ee12f9315092db9e9b966d2145cac8543a4486d2fa112e"
HOST_C = "69507b486a1e6db77b1a3b4810db5c43753f3a9fe6219638a0d58c3067ce8c70"
BLOCK = r'''# Signed prebuilt policy bridge: no ART helper, image loop mount or
# guest code execution while the host is still up.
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
            # All stage files have already been checked against files.sha256.
            # Never try old staged scripts, or an unlisted compatibility bundle.
            awk '$2 == "OneOSA05PolicyBundle.zip" { f=1 } END { exit !f }' "$SUMS" ||
                refuse "A05 policy: signed bundle missing; prepare this ROM again"
            [ -f "$STAGE/OneOSA05PolicyBundle.zip" ] && [ ! -L "$STAGE/OneOSA05PolicyBundle.zip" ] &&
                root_only "$STAGE/OneOSA05PolicyBundle.zip" || refuse "A05 policy: invalid bundle"
            [ ! -L "$STAGE/tmp" ] && mkdir -p "$STAGE/tmp" &&
                root_only "$STAGE/tmp" || refuse "A05 policy: invalid work folder"
            # Remove inert artifacts from past runs only; never follow links or
            # remove a mounted directory, and never recursively delete anything.
            for a05_old in "$STAGE"/tmp/a05-policy.*; do
                [ -d "$a05_old" ] && [ ! -L "$a05_old" ] && root_only "$a05_old" || continue
                awk -v p="$a05_old" '$5 == p || index($5,p "/") == 1 { f=1 } END { exit !f }' /proc/self/mountinfo && continue
                rm -f "$a05_old"/framework.jar "$a05_old"/services.jar "$a05_old"/framework.base.dex "$a05_old"/framework.patch.dex "$a05_old"/services.base.dex "$a05_old"/services.patch.dex "$a05_old"/preimage.dex "$a05_old"/rebuilt.dex "$a05_old"/stock.sha "$a05_old"/guard.sha "$a05_old"/output.sha256
                rmdir "$a05_old"/image "$a05_old" 2>/dev/null || true
            done
            A05_RUNTIME_POLICY_DIR=$("$BB" mktemp -d "$STAGE/tmp/a05-policy.XXXXXX") ||
                refuse "A05 policy: could not create work folder"
            chmod 700 "$A05_RUNTIME_POLICY_DIR" || refuse "A05 policy: unsafe work folder"
            echo "A05 policy: extracting verified $a05_set files before host stop"
            for a05_f in framework.jar services.jar stock.sha guard.sha output.sha256; do
                "$BB" unzip -p "$STAGE/OneOSA05PolicyBundle.zip" "$a05_set/$a05_f" >"$A05_RUNTIME_POLICY_DIR/$a05_f" ||
                    refuse "A05 policy: extraction failed ($a05_f)"
                [ -s "$A05_RUNTIME_POLICY_DIR/$a05_f" ] || refuse "A05 policy: empty output ($a05_f)"
            done
            # Check the manifest (fixed names only), then the exact input and output digests.
            a05_sums="$A05_RUNTIME_POLICY_DIR/output.sha256"
            awk 'NF != 2 || length($1) != 64 || $1 ~ /[^0-9a-f]/ ||
                $2 !~ /^(framework.jar|services.jar|stock.sha|guard.sha)$/ || seen[$2]++ { bad=1 }
                END { exit bad || NR != 4 }' "$a05_sums" ||
                refuse "A05 policy: invalid compatibility manifest"
            (cd "$A05_RUNTIME_POLICY_DIR" && "$BB" sha256sum -c output.sha256) ||
                refuse "A05 policy: output checksum mismatch"
            A05_RUNTIME_STOCK_SHA=$(cat "$A05_RUNTIME_POLICY_DIR/stock.sha")
            A05_RUNTIME_FRAMEWORK_SHA=$(a05_sha "$A05_RUNTIME_POLICY_DIR/framework.jar")
            A05_RUNTIME_SERVICES_SHA=$(a05_sha "$A05_RUNTIME_POLICY_DIR/services.jar")
            a05_guard=$(cat "$A05_RUNTIME_POLICY_DIR/guard.sha")
            for a05_hash in "$A05_RUNTIME_STOCK_SHA" "$A05_RUNTIME_FRAMEWORK_SHA" "$A05_RUNTIME_SERVICES_SHA" "$a05_guard"; do
                case "$a05_hash" in *[!0-9a-f]*|'') refuse "A05 policy: invalid bundle digest" ;; esac
                [ "${#a05_hash}" = 64 ] || refuse "A05 policy: incomplete bundle"
            done
            [ "$(a05_sha "$STAGE/services_patched.jar")" = "$a05_guard" ] ||
                refuse "A05 policy: guarded services input differs; prepare this ROM again"
            chmod 444 "$A05_RUNTIME_POLICY_DIR/"* || refuse "A05 policy: output permissions failed"
            A05_RUNTIME_POLICY_READY=1
            echo "A05 policy: READY ($a05_set) verified framework and services before host stop"
        else
            echo "A05 policy: SKIPPED ($a05_set) host ABI differs from reviewed Android 17 build"
            # Known incompatible tethering ABI with a different host framework:
            # do not silently retry its known missing-class crash.
            [ "$a05_hc" != @HC@ ] || refuse "A05 policy: host ABI differs from reviewed Android 17 build"
        fi
    fi
    ;;
esac
export A05_RUNTIME_POLICY_READY A05_RUNTIME_POLICY_DIR A05_RUNTIME_STOCK_SHA A05_RUNTIME_FRAMEWORK_SHA A05_RUNTIME_SERVICES_SHA

'''.replace("@HF@",HOST_F).replace("@HS@",HOST_S).replace("@HC@",HOST_C)

SERVICE = r'''# Exact stock source and signed prebuilt outputs must still match.
# All the original storage/installd/vold guards are retained by the audited
# class replay. Do not replace the host framework or camera ABI.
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
        [ "$($BB sha256sum "$A05_RUNTIME_POLICY_DIR/services.jar" | cut -d' ' -f1)" = "$A05_RUNTIME_SERVICES_SHA" ] || {
            echo "ERROR: A05 policy: stock or output hash mismatch; refusing guest startup"
            exit 3
        }
    # Label files in the same guest preparation phase as the other overlays.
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
    echo "A05 policy: APPLIED; stock framework network policy and guarded services mounted"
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
    # New audited bundle included in the same signed script manifest.
    edit(model,'"OneOSEdmStub.dex", "oneos_btaudio"','"OneOSEdmStub.dex", "'+ASSET+'", "oneos_btaudio"')
    edit(rootsh,'OneOSEdmStub.dex oneos_btaudio','OneOSEdmStub.dex '+ASSET+' oneos_btaudio')
    # Do not allow an old archive to survive set transitions as an untracked file.
    edit(rootsh, '*_patched*|*_payload.img|*.apk|*.jar|*.so|*.sh|*.tar|Fold8AngleRelay.dex',
         '*_patched*|*_payload.img|*.apk|*.jar|*.so|*.sh|*.tar|OneOSA05PolicyBundle.zip|Fold8AngleRelay.dex')
    # Allow bundle extraction to finish before the launch UI receives a verdict.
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
         '                    "host abi differs" in p -> "This Android build needs a different compatibility patch."\n'
         '                    "extraction failed" in p || "empty output" in p -> "Extracting the verified patch files failed."\n'
         '                    "checksum" in p || "digest" in p || "manifest" in p -> "The patch files failed integrity checks."\n'
         '                    else -> "The verified patch files could not be prepared."\n'
         '                }, FixAction.SEND_REPORT, defaultLabel(FixAction.SEND_REPORT))\n'
         '            else -> PlainMessage("Couldn\'t switch", "Something didn\'t check out.')
    edit(plain_test,'        // The started switch\'s own refusal, passed on by root since 0.4.96.',
         '        val policy = r("A05 policy: extraction failed (framework.jar)")\n'
         '        assertEquals("A05 compatibility patch failed", policy.title)\n'
         '        assertTrue(policy.line, "Extracting" in policy.line)\n'
         '        assertEquals(FixAction.SEND_REPORT, policy.action)\n'
         '        check(policy, Images.FIND_N6, "A05 patch extraction")\n'
         '        val abi = r("A05 policy: host ABI differs from reviewed Android 17 build")\n'
         '        assertTrue(abi.line, "different compatibility patch" in abi.line)\n'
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
