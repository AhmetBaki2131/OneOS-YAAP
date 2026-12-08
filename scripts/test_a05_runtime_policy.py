import importlib.util
from pathlib import Path
import subprocess
import unittest

ROOT=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location("runtime", ROOT/"oneos_repo_patches"/"apply_a05_runtime_policy.py")
runtime=importlib.util.module_from_spec(spec)
spec.loader.exec_module(runtime)

class RuntimePolicyTests(unittest.TestCase):
    def test_preflight_read_only(self):
        b=runtime.BLOCK
        for x in ["a05-f|a05-m","x9u-in-1105-sultra nothing-a pixelos","= 37",runtime.HOST_F,runtime.HOST_S,runtime.HOST_C,
                  'unshare -m','--make-rprivate /','losetup -r','ro,noload,nodev,nosuid,noexec','/sys/dev/block/','-Xmx512m','timeout -s TERM 180']:
            self.assertIn(x,b)
        self.assertLess(b.index('losetup -r'),b.index('attached=1'))
        self.assertNotIn('imsservice.apk', b)
        self.assertNotIn('chcon', b)
        self.assertIn('ready/$set_id/services.jar', b)
        self.assertIn('sha256sum -c services.sha256', b)
        self.assertLess(b.index('chmod 444 "$work/runner.dex"'), b.index('CLASSPATH="$work/runner.dex"'))
        self.assertIn('framework-only', b)
        self.assertIn('app_process64', b)
        self.assertIn('"$a05_step" = complete', b)
        for step in ['loop-device','image-mount','stock-framework','extract','runner','outputs','cleanup','complete']:
            self.assertIn('checkpoint '+step, b)
        self.assertIn('if [ "$attached" = 1 ]; then', b)
        self.assertLess(b.index('a05_rc=$?'),b.index('A05_RUNTIME_POLICY_READY=1'))
        self.assertIn('host Android remains running',b)
        subprocess.run(["bash","-n"],input=b,text=True,check=True)
    def test_mount_requires_output_identity(self):
        for x in ["A05_RUNTIME_STOCK_SHA","A05_RUNTIME_FRAMEWORK_SHA","A05_RUNTIME_SERVICES_SHA","0:700","0:444"]:
            self.assertIn(x,runtime.SERVICE)
        self.assertLess(runtime.SERVICE.index("A05_RUNTIME_SERVICES_SHA"),runtime.SERVICE.index('guarded_services="$A05_RUNTIME_POLICY_DIR/services.jar"'))
        self.assertIn('stat -c %d:%i',runtime.FRAMEWORK)
        self.assertIn('APPLIED',runtime.FRAMEWORK)
        self.assertIn('chcon',runtime.SERVICE)
    def test_only_three_reviewed_sets(self):
        pins=ROOT/"scripts"/"a05-runtime-policy-delta"/"pins.txt"
        rows=[line.split() for line in pins.read_text().splitlines()]
        self.assertEqual({(r[0],r[1]) for r in rows},{(s,t) for s in ("x9u-in-1105-sultra","nothing-a","pixelos") for t in ("framework","services")})
        for r in rows:
            self.assertEqual(len(r),7)
            for h in r[2:6]: self.assertRegex(h,r"^[0-9a-f]{64}$")
            self.assertEqual(r[6],"sets-2" if r[0] in ("x9u-in-1105-sultra","pixelos") and r[1]=="services" else "sets-1")
if __name__=="__main__":unittest.main()
