#!/usr/bin/env python3
"""Pack an exact HyperOS Global hk r2 policy candidate; only A05F/M matching host ABI."""
import argparse
from pathlib import Path
import re
import shutil
from prepare_originos_a05_experiment import (
    digest, file_hash, replace_once, HOST_FRAMEWORK, HOST_SERVICES, HOST_CONNECTIVITY
)

ORIGINAL = {
    "framework_patched.jar": "b97cd4d84be630d80a7ea4ad10a4cf0d8b4b9b99ba0e697f0799c5dab769ca91",
    "services_patched.jar": "ca212255fcba050baef50249cafd996882630e5889b5b6c13f7d96ea0909a8c1",
    "guards.txt": "82b8fa529aa7a3b767df42ac18b25f2491eb17cb793b605d95042e77b7eb8810",
}
CANDIDATE = {
    "framework_patched.jar": ("framework.jar", "300806c53a243d5b56f4f58dac2f197e11d21005fc716e86e026535fc203635c"),
    "services_patched.jar": ("services.jar", "e285df6cadf07b685cffa6217dc25c6f29443beddd2cf797ba461b5126f5efaa"),
}

# Check before changing any shared host state. An untested M variant is never
# treated as matching simply because it has the same SoC or build fingerprint.
GATE = r'''# HyperOS hk r2 uses the host Tethering APEX's network-policy ABI.
# Verified class-level bridge; only run on the exact audited Android 17 host.
if grep -Eq '"set"[[:space:]]*:[[:space:]]*"hyper-hk"' "$STAGE/.oneos_stage" 2>/dev/null ||
   grep -Fq '@GFW@  framework_patched.jar' "$STAGE/guards.txt" 2>/dev/null ||
   grep -Fq '@GSV@  services_patched.jar' "$STAGE/guards.txt" 2>/dev/null; then
    case "${ONEOS_PROFILE:-}" in a05-f|a05-m) ;; *) refuse "HyperOS Global policy bridge: A05F/M only" ;; esac
    [ "$APP" = 1 ] && [ "$(getprop ro.build.version.sdk)" = 37 ] &&
        grep -Eq '"image"[[:space:]]*:[[:space:]]*"hyperos-hongkong"' "$STAGE/.oneos_stage" &&
        grep -Eq '"set"[[:space:]]*:[[:space:]]*"hyper-hk"' "$STAGE/.oneos_stage" &&
        grep -Eq '"profile"[[:space:]]*:[[:space:]]*"'${ONEOS_PROFILE}'"' "$STAGE/.oneos_stage" ||
        refuse "HyperOS Global: unsupported host or stage; use the exact signed setup"
    hyper_policy_check() {
        [ -f "$1" ] && [ ! -L "$1" ] || refuse "HyperOS Global: missing $1"
        hyper_observed=$("$BB" sha256sum "$1" 2>/dev/null | cut -d' ' -f1)
        if [ "$hyper_observed" != "$2" ]; then
            echo "HyperOS ABI mismatch: $1 observed=$hyper_observed expected=$2"
            refuse "HyperOS Global policy bridge: ABI mismatch; send the observed SHA-256 to the maintainer"
        fi
    }
    hyper_policy_check /system/framework/framework.jar @HFW@
    hyper_policy_check /system/framework/services.jar @HSV@
    hyper_policy_check /apex/com.android.tethering/javalib/service-connectivity.jar @HCO@
    hyper_policy_check "$STAGE/framework_patched.jar" @GFW@
    hyper_policy_check "$STAGE/services_patched.jar" @GSV@
    echo "HyperOS Global: exact A05 host network-policy ABI and guarded stage verified"
    unset hyper_observed
fi

'''
# Existing guest_prepare binds these named, guarded files for HyperOS; do not
# touch camera/IMS/SF or other ROM paths.
def patched_switch(s):
    anchor = 'echo "Preflight passed (ONEOS_APP=$APP, profile ${ONEOS_PROFILE:-none}, busybox $BB, resetprop $RP, mount namespace $SELF_NS)"'
    gate = GATE
    for tag, value in {
        "@HFW@": HOST_FRAMEWORK, "@HSV@": HOST_SERVICES, "@HCO@": HOST_CONNECTIVITY,
        "@GFW@": CANDIDATE["framework_patched.jar"][1], "@GSV@": CANDIDATE["services_patched.jar"][1],
    }.items():
        gate = gate.replace(tag, value)
    return replace_once(s, anchor, gate + anchor, "HyperOS preflight gate")

def patched_gradle(s):
    old = '                val f = File(dir, n)\n                val publishedBytes = publishedSizes[sum]'
    new = '''                if (id == "hyper-hk" && n in setOf("framework_patched.jar", "services_patched.jar", "guards.txt")) {
                    val privateFile = File(packages.get().asFile, "a05-hyper-hk-private/$n")
                    if (!privateFile.isFile || privateFile.length() !in 1L..receiveMax || sha(privateFile) != sum) {
                        problems += "$n: exact HyperOS Global A05 bridge input missing or modified"
                    } else put(privateFile, sum)
                    continue
                }
''' + old
    return replace_once(s, old, new, "HyperOS verified private assets")

def patched_app(s):
    old = '        val files = channel?.files?.associate { it.name to it.sha256 } ?: base\n'
    new = old + '''        if (set.id == "hyper-hk") {
            if (profile !in setOf("a05-f", "a05-m")) throw Broken("Experimental HyperOS Global bridge is for A05F/M only")
            if (files != base) throw Broken("Experimental HyperOS Global bridge does not accept channel changes")
        }
'''
    return replace_once(s, old, new, "HyperOS app scope")

def manifest_updates(raw, sums):
    s = raw
    for name, sha in sums.items():
        s = replace_once(s, f"{ORIGINAL[name]}  {name}\n", f"{sha}  {name}\n", name)
    return s

def prepare(root, candidate, check):
    pkg = root / "app-android/packages"
    private = pkg / "a05-hyper-hk-private"
    if private.exists():
        raise ValueError("Use a fresh isolated build copy")
    gfile = pkg / "hyper-hk.guards.txt"
    sfile = pkg / "hyper-hk.sha256"
    raw = gfile.read_bytes()
    if digest(raw) != ORIGINAL["guards.txt"]:
        raise ValueError("Unrecognized HyperOS guard manifest")
    for name, (filename, sha) in CANDIDATE.items():
        p = candidate / filename
        if not p.is_file() or p.is_symlink() or file_hash(p) != sha:
            raise ValueError("Unrecognized candidate " + name)
    sums = {n: v[1] for n, v in CANDIDATE.items()}
    guards = manifest_updates(raw.decode(), sums)
    guards += "# A05F/M: exact host NetworkPolicyManager bridge; original guarded Xiaomi classes retained.\n"
    sums["guards.txt"] = digest(guards.encode())
    manifest = manifest_updates(sfile.read_text(), sums)
    def entries(t):
        return {n: h for h, n in re.findall(r"^([0-9a-f]{64})  (\S+)$", t, re.M)}
    if entries(guards) != {n: sums.get(n, h) for n, h in entries(raw.decode()).items()}:
        raise ValueError("Unrelated guard changed")
    changes = {
        root / "switcher/assets/oneos_switch.sh": patched_switch,
        root / "app-android/app/build.gradle.kts": patched_gradle,
        root / "app-android/app/src/full/kotlin/com/fahadali/oneos/session/AppAssets.kt": patched_app,
    }
    output = {p: fn(p.read_text()) for p, fn in changes.items()}
    if check:
        print("PASS: HyperOS exact candidate pins, all guard entries, source anchors (no writes)")
        return
    private.mkdir()
    for name, (filename, _) in CANDIDATE.items():
        shutil.copyfile(candidate / filename, private / name)
    (private / "guards.txt").write_text(guards)
    gfile.write_text(guards)
    sfile.write_text(manifest)
    fixtures = root / "app-android/core/model/src/test/resources/packages"
    if fixtures.is_dir():
        (fixtures / "hyper-hk.guards.txt").write_text(guards)
        (fixtures / "hyper-hk.sha256").write_text(manifest)
    for p, content in output.items():
        p.write_text(content)
    print("Prepared exact HyperOS Global A05F/M prerelease; no device boot verification.")

if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--root", required=True, type=Path)
    p.add_argument("--candidate-dir", required=True, type=Path)
    p.add_argument("--check", action="store_true")
    a = p.parse_args()
    prepare(a.root, a.candidate_dir, a.check)
