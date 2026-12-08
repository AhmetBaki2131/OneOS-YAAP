#!/usr/bin/env python3
"""Prepare a PRIVATE, opt-in A05 OriginOS experiment in an isolated build copy.

Run after the regular custom-ROM build patches. Requires the audited pair; never
downloads ROM binaries or changes a device. Production builds do not call this.
The existing APK signer and all staging/guard verification remain mandatory.
"""
from __future__ import annotations
import argparse
import hashlib
from pathlib import Path
import re
import shutil

STOCK_FRAMEWORK = "ed41413d7ec4b8e43bfc9424a451dfc6d8922e4b5a4e35745129224ae600c29a"
STOCK_SERVICES = "92b124462bc0a177dda7e87ebcb400d2d87f64688b4a0efeb1ca1f48f05cf57a"
HOST_FRAMEWORK = "01309279063858e060192b0fa1a5441a8a0bb0b6b7f5aca19e96ad7c0d367304"
HOST_SERVICES = "7b7ce38bb402238953ee12f9315092db9e9b966d2145cac8543a4486d2fa112e"
HOST_CONNECTIVITY = "69507b486a1e6db77b1a3b4810db5c43753f3a9fe6219638a0d58c3067ce8c70"
ORIGINAL = {
    "framework_patched.jar": "1ce25f4cc744de26b47209919878b1bd514de1346ab879d3ab385c2897ebaf9c",
    "services_patched.jar": "f1f8eaf66dbfe6702b320612c7157fec6b5da3d5e74d1b5df05b95270827a6ea",
    "vivo-services_patched.jar": "da6f0085daff3a9a146d31bee7c0b09db5004c3a0c31861b189b11b93d6cce0e",
    "guards.txt": "36dd95fa014854a856478d465bd11e1e4cfd1012863c6daec0cb1d752b5f7557",
}
CANDIDATE = {
    "framework_patched.jar": ("framework.jar", "87f94e1a2dd13ec9a7989d13fcc21eb2492d610096e45f5457eef23180436df1"),
    "services_patched.jar": ("services.jar", "35803e21abc23570ed60126e4ae62f2e34517abb4905048454c4372db15a7bbc"),
}

REPLAY_CANDIDATE = {
    "framework_patched.jar": ("framework.jar", "f110fd285631e7db0cb73de92dcf58dd5ce67eac345d3dec4a0173434437e9be"),
    "services_patched.jar": ("services.jar", "1f8a5316efd62152cbeae663a71c5c3a67e66b73f74e4a9df93df55bce102ade"),
    "vivo-services_patched.jar": ("vivo-services.jar", "5e6b5dda6410f5bd147b66738e10ce85baf54f861f7bdf5318cf12b0c4269012"),
}

def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()

def file_hash(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()

def replace_once(s: str, old: str, new: str, name: str) -> str:
    if s.count(old) != 1:
        raise ValueError(f"{name}: expected exactly one source anchor")
    return s.replace(old, new, 1)

def replace_hashes(s: str, new: dict[str, str]) -> str:
    for name, sha in new.items():
        s = replace_once(s, f"{ORIGINAL[name]}  {name}\n", f"{sha}  {name}\n", name)
    return s

def patched_switch(s: str) -> str:
    # The late guest guard is retained, but refuse an incompatible host or
    # signed pair before stopping anything on the running Android.
    anchor = 'echo "Preflight passed (ONEOS_APP=$APP, profile ${ONEOS_PROFILE:-none}, busybox $BB, resetprop $RP, mount namespace $SELF_NS)"'
    gate = r'''# OriginOS A05: exact class bridge is selected before host shutdown.
if grep -Eq '"image"[[:space:]]*:[[:space:]]*"originos7-pd2609ma"' "$STAGE/.oneos_stage" 2>/dev/null ||
   grep -Fq '@GFW@  framework_patched.jar' "$STAGE/guards.txt" 2>/dev/null ||
   grep -Fq '@GSV@  services_patched.jar' "$STAGE/guards.txt" 2>/dev/null; then
    case "${ONEOS_PROFILE:-}" in a05-f|a05-m) ;; *) refuse "A05 policy: OriginOS requires an A05F/M profile" ;; esac
    [ "$APP" = 1 ] &&
        [ "$(getprop ro.build.version.sdk)" = 37 ] &&
        case "$(getprop ro.build.version.oneui)" in ''|0) true ;; *) false ;; esac &&
        grep -Eq '"profile"[[:space:]]*:[[:space:]]*"'${ONEOS_PROFILE}'"' "$STAGE/.oneos_stage" &&
        grep -Eq '"image"[[:space:]]*:[[:space:]]*"originos7-pd2609ma"' "$STAGE/.oneos_stage" &&
        grep -Eq '"set"[[:space:]]*:[[:space:]]*"originos"' "$STAGE/.oneos_stage" ||
        refuse "A05 policy: OriginOS needs a reviewed A05F/M Android 17 host and exact signed stage"
    origin_policy_check() {
        [ -f "$1" ] && [ ! -L "$1" ] || refuse "A05 policy: OriginOS missing $1"
        origin_observed=$("$BB" sha256sum "$1" 2>/dev/null | cut -d' ' -f1)
        if [ "$origin_observed" != "$2" ]; then
            echo "OriginOS ABI mismatch: $1 observed=$origin_observed expected=$2"
            refuse "A05 policy: host ABI differs or signed OriginOS stage hash mismatch"
        fi
    }
    origin_policy_check /system/framework/framework.jar @HFW@
    origin_policy_check /system/framework/services.jar @HSV@
    origin_policy_check /apex/com.android.tethering/javalib/service-connectivity.jar @HCO@
    origin_policy_check "$STAGE/framework_patched.jar" @GFW@
    origin_policy_check "$STAGE/services_patched.jar" @GSV@
    origin_policy_check "$STAGE/vivo-services_patched.jar" @GVS@
    echo "OriginOS A05: host and signed class bridge verified before shutdown"
    unset origin_observed
fi

'''
    for tag,value in {"@HFW@": HOST_FRAMEWORK, "@HSV@": HOST_SERVICES,
                      "@HCO@": HOST_CONNECTIVITY, "@GFW@": CANDIDATE["framework_patched.jar"][1],
                      "@GSV@": CANDIDATE["services_patched.jar"][1],
                      "@GVS@": CANDIDATE.get("vivo-services_patched.jar", ("", ORIGINAL["vivo-services_patched.jar"]))[1]}.items():
        gate = gate.replace(tag,value)
    return replace_once(s,anchor,gate+anchor,"OriginOS early policy gate")

def patched_guest_prepare(s: str) -> str:
    # Run before even binding the guarded service JAR, not after boot.
    anchor = 'guarded_services="$STAGE/services_patched.jar"'
    gate = r'''# PRIVATE A05/Infinity-X OriginOS 7 experiment. Do not use on other hosts.
ORIGINOS_A05_POLICY=0
if grep -Eq '"image"[[:space:]]*:[[:space:]]*"originos7-pd2609ma"' "$STAGE/.oneos_stage" 2>/dev/null ||
   [ "$($BB sha256sum "$STAGE/services_patched.jar" 2>/dev/null | cut -d' ' -f1)" = "@CANDIDATE_S@" ] ||
   [ "$($BB sha256sum "$STAGE/framework_patched.jar" 2>/dev/null | cut -d' ' -f1)" = "@CANDIDATE_F@" ]; then
    oneos_policy_hash() {
        [ -f "$1" ] && [ ! -L "$1" ] &&
        [ "$($BB sha256sum "$1" | cut -d' ' -f1)" = "$2" ]
    }
    case "${ONEOS_PROFILE:-}" in a05-f|a05-m) ;; *) echo "ERROR: OriginOS A05 profile mismatch"; exit 3 ;; esac
    if [ "${ONEOS_APP:-0}" != 1 ] ||
       [ "$CAM_OUI" != 0 ] || [ "$(getprop ro.build.version.sdk)" != 37 ] ||
       ! grep -Eq '"profile"[[:space:]]*:[[:space:]]*"'${ONEOS_PROFILE}'"' "$STAGE/.oneos_stage" ||
       ! grep -Eq '"image"[[:space:]]*:[[:space:]]*"originos7-pd2609ma"' "$STAGE/.oneos_stage" ||
       ! oneos_policy_hash /system/framework/framework.jar @HOST_F@ ||
       ! oneos_policy_hash /system/framework/services.jar @HOST_S@ ||
       ! oneos_policy_hash /apex/com.android.tethering/javalib/service-connectivity.jar @HOST_C@ ||
       ! oneos_policy_hash "$ROOTFS/system/framework/framework.jar" @STOCK_F@ ||
       ! oneos_policy_hash "$ROOTFS/system/framework/services.jar" @STOCK_S@ ||
       ! oneos_policy_hash "$STAGE/framework_patched.jar" @CANDIDATE_F@ ||
       ! oneos_policy_hash "$STAGE/services_patched.jar" @CANDIDATE_S@ ||
       ! oneos_policy_hash "$STAGE/vivo-services_patched.jar" @CANDIDATE_V@; then
        echo "ERROR: experimental OriginOS A05 policy bridge input mismatch; refusing guest startup"
        exit 3
    fi
    ORIGINOS_A05_POLICY=1
fi
'''
    pins = {"@HOST_F@": HOST_FRAMEWORK, "@HOST_S@": HOST_SERVICES,
            "@HOST_C@": HOST_CONNECTIVITY, "@STOCK_F@": STOCK_FRAMEWORK,
            "@STOCK_S@": STOCK_SERVICES, "@CANDIDATE_F@": CANDIDATE["framework_patched.jar"][1],
            "@CANDIDATE_S@": CANDIDATE["services_patched.jar"][1],
            "@CANDIDATE_V@": CANDIDATE.get("vivo-services_patched.jar", ("", ORIGINAL["vivo-services_patched.jar"]))[1]}
    for tag, value in pins.items():
        gate = gate.replace(tag, value)
    s = replace_once(s, anchor, gate + anchor, "services bind gate")
    anchor = '''if [ -f "$STAGE/$CAM_FW" ] && { [ -f /system/priv-app/imsservice/imsservice.apk ] || [ -e "$GUEST_SYSTEM_EXT/framework/miui-services.jar" ] || [ -e "$ROOTFS/system_ext/framework/miui-services.jar" ]; }; then'''
    s = replace_once(s, anchor,
        '''if [ "$ORIGINOS_A05_POLICY" = 1 ]; then
    [ -f "$ROOTFS/system/framework/framework.jar" ] && [ ! -L "$ROOTFS/system/framework/framework.jar" ] &&
        [ ! -L "$ROOTFS/system/framework" ] || exit 3
    $BB mount --bind "$STAGE/framework_patched.jar" "$ROOTFS/system/framework/framework.jar" || exit 3
    [ "$(stat -c %d:%i "$ROOTFS/system/framework/framework.jar")" = "$(stat -c %d:%i "$STAGE/framework_patched.jar")" ] || exit 3
    echo "A05 OriginOS: network-policy bridge mounted; original AOSP camera ABI retained"
elif ''' + anchor[3:], "framework bind")
    return s

def patched_gradle(s: str) -> str:
    # Only the pinned local candidate files and guard manifest may replace remote assets.
    # Existing signed BuildConfig list pins and the finished-APK verification
    # still check them; no remote mapping is invented.
    old = '                val f = File(dir, n)\n                val publishedBytes = publishedSizes[sum]'
    new = '''                if (id == "originos" && n in setOf(@LOCAL_FILES@)) {
                    val privateFile = File(packages.get().asFile, "a05-originos-private/$n")
                    if (!privateFile.isFile || privateFile.length() !in 1L..receiveMax || sha(privateFile) != sum) {
                        problems += "$n: exact private A05 experiment input missing or modified"
                    } else put(privateFile, sum)
                    continue
                }
''' + old
    local_files = ', '.join(f'"{name}"' for name in [*CANDIDATE, 'guards.txt'])
    new = new.replace('@LOCAL_FILES@', local_files)
    return replace_once(s, old, new, "verified private assets")

def patched_app(s: str) -> str:
    old = '        val files = channel?.files?.associate { it.name to it.sha256 } ?: base\n'
    new = old + '''        if (set.id == "originos") {
            if (profile !in setOf("a05-f", "a05-m")) throw Broken("Experimental OriginOS network-policy test is for A05F/M with the verified Infinity-X ABI only")
            if (files != base) throw Broken("Experimental OriginOS test does not accept channel changes")
        }
'''
    return replace_once(s, old, new, "app profile restriction")

def prepare(root: Path, candidate: Path, check: bool) -> None:
    pkg = root / "app-android/packages"
    private = pkg / "a05-originos-private"
    if private.exists():
        raise ValueError("Already prepared: use a fresh isolated build copy")
    gfile = pkg / "originos.guards.txt"
    sfile = pkg / "originos.sha256"
    graw = gfile.read_bytes()
    if digest(graw) != ORIGINAL["guards.txt"]:
        raise ValueError("Unsupported guards manifest")
    for name, (filename, sha) in CANDIDATE.items():
        path = candidate / filename
        if not path.is_file() or path.is_symlink() or file_hash(path) != sha:
            raise ValueError(f"Unsupported candidate {filename}")
    sums = {n: v[1] for n, v in CANDIDATE.items()}
    guards = replace_hashes(graw.decode(), sums)
    guards += "# PRIVATE A05/Infinity-X network-policy bridge; camera Binder ABI is the stock guest ABI. Published Vivo feature, config and multi-window guards retained in public replay.\n"
    sums["guards.txt"] = digest(guards.encode())
    manifest = replace_hashes(sfile.read_text(), sums)
    manifest += "# PRIVATE experiment: do not publish or use on another device.\n"
    changes = {
        root / "switcher/assets/guest_prepare.sh": patched_guest_prepare,
        root / "switcher/assets/oneos_switch.sh": patched_switch,
        root / "app-android/app/build.gradle.kts": patched_gradle,
        root / "app-android/app/src/full/kotlin/com/fahadali/oneos/session/AppAssets.kt": patched_app,
    }
    output = {p: fn(p.read_text()) for p, fn in changes.items()}
    # Verify every original guard is still present. Only candidate hashes and the
    # explanatory note may differ; the source entries were exact-hash checked.
    old_entries = re.findall(r"^([0-9a-f]{64})  (\S+)$", graw.decode(), re.M)
    new_entries = dict((n, h) for h, n in re.findall(r"^([0-9a-f]{64})  (\S+)$", guards, re.M))
    assert new_entries == {n: sums.get(n, h) for h, n in old_entries}
    if check:
        print("PASS: exact candidate pins, manifest and source anchors; no files modified")
        return
    private.mkdir()
    for name, (filename, _) in CANDIDATE.items():
        shutil.copyfile(candidate / filename, private / name)
    (private / "guards.txt").write_text(guards)
    gfile.write_text(guards)
    sfile.write_text(manifest)
    fixtures = root / "app-android/core/model/src/test/resources/packages"
    if fixtures.is_dir():
        (fixtures / "originos.guards.txt").write_text(guards)
        (fixtures / "originos.sha256").write_text(manifest)
    for p, content in output.items():
        p.write_text(content)
    print("Prepared isolated private build copy. Sign with existing project key and run APK staging checks. NOT boot-tested; do not publish.")

if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--root", type=Path, required=True)
    p.add_argument("--candidate-dir", type=Path, required=True)
    p.add_argument("--check", action="store_true")
    p.add_argument("--public-replay", action="store_true", help="Use audited deterministic replay outputs")
    args = p.parse_args()
    if args.public_replay:
        CANDIDATE = REPLAY_CANDIDATE
    prepare(args.root, args.candidate_dir, args.check)
