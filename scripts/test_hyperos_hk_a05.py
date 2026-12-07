import json
from pathlib import Path
import subprocess
import tempfile
import unittest
import sys
sys.path.insert(0, str(Path(__file__).resolve().parent))
import prepare_hyperos_hk_a05_experiment as p

ANCHOR = 'echo "Preflight passed (ONEOS_APP=$APP, profile ${ONEOS_PROFILE:-none}, busybox $BB, resetprop $RP, mount namespace $SELF_NS)"'

class GateTest(unittest.TestCase):
    def run_gate(self, *, profile="a05-m", sdk="37", host=True, stage=True, image="hyperos-hongkong", set_id="hyper-hk", corrupt_candidate=False):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            host_dir = root / "host"
            stage_dir = root / "stage"
            host_dir.mkdir()
            stage_dir.mkdir()
            (stage_dir / ".oneos_stage").write_text(json.dumps({"profile": profile, "image": image, "set": set_id}))
            for name, sum_ in [
                ("framework.jar", p.HOST_FRAMEWORK if host else "bad"),
                ("services.jar", p.HOST_SERVICES), ("service-connectivity.jar", p.HOST_CONNECTIVITY)]:
                (host_dir / name).write_text(sum_)
            if stage:
                (stage_dir / "framework_patched.jar").write_text("bad" if corrupt_candidate else p.CANDIDATE["framework_patched.jar"][1])
                (stage_dir / "services_patched.jar").write_text(p.CANDIDATE["services_patched.jar"][1])
            script = p.patched_switch(ANCHOR)
            script = script.replace("/system/framework/", str(host_dir) + "/").replace("/apex/com.android.tethering/javalib/", str(host_dir) + "/")
            prefix = f'''STAGE='{stage_dir}'
ONEOS_PROFILE='{profile}'
APP=1
BB=fake_bb
getprop() {{ printf '%s\\n' '{sdk}'; }}
fake_bb() {{ [ "$1" = sha256sum ] || return 1; printf '%s  %s\\n' "$(cat "$2")" "$2"; }}
refuse() {{ echo "$*"; exit 2; }}
'''
            return subprocess.run(["bash", "-c", prefix + script], capture_output=True, text=True)
    def test_two_variants(self):
        for profile in ("a05-f", "a05-m"):
            r = self.run_gate(profile=profile)
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            self.assertIn("exact A05 host", r.stdout)
    def test_abi_mismatch(self):
        r = self.run_gate(host=False)
        self.assertEqual(r.returncode, 2)
        self.assertIn("ABI mismatch", r.stdout)
    def test_candidate_mismatch(self):
        self.assertEqual(self.run_gate(corrupt_candidate=True).returncode, 2)
        self.assertEqual(self.run_gate(stage=False).returncode, 2)
    def test_wrong_profile_sdk_image(self):
        for args in ({"profile": "a36"}, {"sdk": "36"}, {"image": "wrong"}):
            self.assertEqual(self.run_gate(**args).returncode, 2, str(args))
    def test_china_scope(self):
        saved = (p.SET_ID, p.IMAGE_ID, p.LABEL, p.ORIGINAL, p.CANDIDATE)
        try:
            p.configure_china()
            self.assertEqual(p.SET_ID, "hyper-f8u")
            good = {"image": "hyperos-lhasa", "set_id": "hyper-f8u"}
            self.assertEqual(self.run_gate(**good).returncode, 0)
            self.assertEqual(self.run_gate(**good, host=False).returncode, 2)
            self.assertEqual(self.run_gate(**good, corrupt_candidate=True).returncode, 2)
            self.assertEqual(self.run_gate(image="hyperos-hongkong", set_id="hyper-f8u").returncode, 2)
        finally:
            p.SET_ID, p.IMAGE_ID, p.LABEL, p.ORIGINAL, p.CANDIDATE = saved
    def test_other_sets_not_changed(self):
        r = self.run_gate(profile="a36", sdk="36", host=False, stage=False, image="originos7-pd2609ma", set_id="originos")
        self.assertEqual(r.returncode, 0)
        self.assertNotIn("exact A05 host", r.stdout)

if __name__ == "__main__":
    unittest.main()
