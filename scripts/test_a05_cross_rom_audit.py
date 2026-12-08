"""Regression coverage for cross-ROM policy conflicts; no phone or root needed."""
from pathlib import Path
import subprocess
import tempfile
import unittest
import sys
import json
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/"scripts"),str(ROOT/"oneos_repo_patches")]
import prepare_originos_a05_experiment as origin
import apply_android15_16_17_compat as compat

ANCHOR='echo "Preflight passed (ONEOS_APP=$APP, profile ${ONEOS_PROFILE:-none}, busybox $BB, resetprop $RP, mount namespace $SELF_NS)"'
class CrossRomAudit(unittest.TestCase):
    def gate(self, profile="a05-f", sdk="37", host_ok=True, stage_ok=True, image="originos7-pd2609ma", set_id="originos", oneui="", vivo_ok=True, vivo_present=True):
        with tempfile.TemporaryDirectory() as d:
            d=Path(d);host=d/"host";stage=d/"stage"
            host.mkdir();stage.mkdir()
            (stage/".oneos_stage").write_text(json.dumps({"profile":profile,"image":image,"set":set_id}))
            for name, value in [("framework.jar",origin.HOST_FRAMEWORK if host_ok else "bad"),
                                ("services.jar",origin.HOST_SERVICES),("service-connectivity.jar",origin.HOST_CONNECTIVITY)]:
                (host/name).write_text(value)
            (stage/"framework_patched.jar").write_text(origin.CANDIDATE["framework_patched.jar"][1] if stage_ok else "bad")
            (stage/"services_patched.jar").write_text(origin.CANDIDATE["services_patched.jar"][1])
            if vivo_present:
                (stage/"vivo-services_patched.jar").write_text(origin.CANDIDATE.get("vivo-services_patched.jar", ("", origin.ORIGINAL["vivo-services_patched.jar"]))[1] if vivo_ok else "bad")
            s=origin.patched_switch(ANCHOR).replace("/system/framework/",str(host)+"/").replace("/apex/com.android.tethering/javalib/",str(host)+"/")
            script=f"""STAGE='{stage}'
APP=1
ONEOS_PROFILE='{profile}'
BB=fake_bb
getprop() {{ case "$1" in ro.build.version.sdk) echo '{sdk}' ;; ro.build.version.oneui) echo '{oneui}' ;; esac; }}
fake_bb() {{ [ "$1" = sha256sum ] || return 1; printf '%s  %s\\n' "$(cat "$2")" "$2"; }}
refuse() {{ echo "$*"; exit 2; }}
"""+s
            return subprocess.run(["sh","-c",script],capture_output=True,text=True)
    def test_originos_exact_host_passes_before_shutdown(self):
        r=self.gate()
        self.assertEqual(r.returncode,0,r.stdout+r.stderr)
        self.assertIn("verified before shutdown",r.stdout)
    def test_originos_unknown_host_or_stage_refuses(self):
        for args in ({"profile":"a05-m"},{"sdk":"36"},{"oneui":"90000"},{"host_ok":False},{"stage_ok":False},{"set_id":"other"}):
            with self.subTest(args=args):
                r=self.gate(**args)
                self.assertEqual(r.returncode,2,r.stdout+r.stderr)
                self.assertNotIn("Preflight passed",r.stdout)
    def test_originos_public_replay_requires_exact_vivo_guard(self):
        old = origin.CANDIDATE
        try:
            origin.CANDIDATE = origin.REPLAY_CANDIDATE
            self.assertEqual(self.gate().returncode, 0)
            for args in ({"vivo_ok": False}, {"vivo_present": False}):
                r = self.gate(**args)
                self.assertEqual(r.returncode, 2, r.stdout + r.stderr)
                self.assertNotIn("Preflight passed", r.stdout)
            name = "vivo-services_patched.jar"
            pin = origin.REPLAY_CANDIDATE[name][1]
            self.assertEqual(origin.replace_hashes(f"{origin.ORIGINAL[name]}  {name}\n", {name: pin}), f"{pin}  {name}\n")
            gradle = origin.patched_gradle('                val f = File(dir, n)\n                val publishedBytes = publishedSizes[sum]')
            self.assertIn(f'"{name}"', gradle)
        finally:
            origin.CANDIDATE = old
    def test_other_rom_unchanged(self):
        r=self.gate(profile="a05-m",image="pixelos17-onyx",set_id="pixelos",host_ok=False,stage_ok=False)
        self.assertEqual(r.returncode,0,r.stdout+r.stderr)
        self.assertNotIn("OriginOS A05:",r.stdout)
    def test_verified_originos_keeps_host_tethering(self):
        source=(ROOT/"OneOS-source/switcher/assets/guest_prepare.sh").read_text()
        patched=compat.patch_guest_prepare(source)
        start=patched.index("ORIGINOS_A05_TETHERING=0")
        end=patched.index('mount_payload "crashrecovery"',start)
        block=patched[start:end]
        script="""ONEOS_PROFILE=a05-f
ORIGINOS_A05_POLICY=1
mount_payload() { echo BAD; exit 9; }
"""+block+'\n[ "$ORIGINOS_A05_TETHERING" = 0 ]'
        r=subprocess.run(["sh","-c",script],capture_output=True,text=True)
        self.assertEqual(r.returncode,0,r.stdout+r.stderr)
        self.assertIn("keep host module",r.stdout)
        self.assertNotIn("BAD",r.stdout)
    def test_cache_and_signature_rewrite_are_scoped(self):
        kt=(ROOT/"oneos_repo_patches/YaapInstalldDexPatcher.kt").read_text()
        self.assertIn('cacheKey(derivation, sdk)',kt)
        self.assertIn('"v2_${sdk}_$it"',kt)
        self.assertNotIn('?: if (hostKey != null) readMeta',kt)
        self.assertIn('observed == sha',kt)
        self.assertIn('if (needsSignatureBridge &&',kt)
        self.assertIn('check(!needsSignatureBridge || sigBridged)',kt)
        self.assertIn('check(signatureBridges.isEmpty())',kt)
        self.assertIn('YaapInstalldDexPatcher.cacheKey(derivation, setSdk)',(ROOT/"oneos_repo_patches/apply_android15_16_17_compat.py").read_text())
if __name__=="__main__":unittest.main()
