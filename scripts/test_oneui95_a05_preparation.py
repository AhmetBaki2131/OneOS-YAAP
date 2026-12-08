import base64
import hashlib
import importlib.util
from pathlib import Path
import subprocess
import tempfile
import unittest
ROOT=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location("runtime",ROOT/"oneos_repo_patches"/"apply_a05_runtime_policy.py")
runtime=importlib.util.module_from_spec(spec)
spec.loader.exec_module(runtime)
class OneUi95PreparationTests(unittest.TestCase):
    def test_exact_preflight_pins(self):
        b=runtime.BLOCK
        for s in ('oneui95','image-prebuilt','oneui95-runner.dex','samsung.lifeguard_payload.img','ready/oneui95/framework.jar','sha256sum -c framework.sha256','host ABI differs','6e1fd904e961bc3d93b6b7890d20c7ca287dfbec9858de2217104b1dc586fbab'):
            self.assertIn(s,b)
        self.assertLess(b.index('missing verified One UI 9.5 LifeGuard'),b.index('a05_rc=$?'))
        for s in ('losetup -r','mount -t','setenforce','mknod','reboot'):
            self.assertNotIn(s,b)
        subprocess.run(['bash','-n'],input=b,text=True,check=True)
    def test_stage_specific_services_preserved(self):
        b=runtime.BLOCK
        self.assertIn('a05_sv_guard=',b)
        self.assertIn('if [ "$set_id" != oneui95 ]; then',b)
        self.assertIn('staged service guard mismatch',b)
        r=(ROOT/"scripts"/"OneUi95PolicyReplay.java").read_text()
        self.assertIn('if(!prebuilt)need(OneOSA05PolicyReplay.sha(sv).equals(SV)',r)
        self.assertIn('OneOSA05PolicyReplay.replay(sv,b.toFile(),p.toFile(),SERVICE',r)
        self.assertIn('OneOSInstalldProxy',r)
    def test_deltas(self):
        p=ROOT/"scripts"/"oneui95-policy-delta"
        rows=[r.split() for r in (p/"pins.txt").read_text().splitlines()]
        self.assertEqual({r[0] for r in rows},{"framework","services"})
        for typ,original,base,delta,patch in rows:
            for h in (original,base,delta,patch):self.assertRegex(h,r'^[0-9a-f]{64}$')
            self.assertEqual(hashlib.sha256(base64.b64decode((p/(typ+".delta.zst.b64")).read_bytes())).hexdigest(),delta)
    def test_camera_pinned_delta(self):
        d=ROOT/"scripts"/"oneui95-policy-delta"
        base,delta,patch=(d/"camera.pins.txt").read_text().split()
        for h in (base,delta,patch):self.assertRegex(h,r'^[0-9a-f]{64}$')
        self.assertEqual(hashlib.sha256(base64.b64decode((d/"camera.delta.zst.b64").read_bytes())).hexdigest(),delta)
        self.assertEqual(len((d/"camera.classes.txt").read_text().splitlines()),2)
        self.assertIn('libcameracompatbilityinfo.so',runtime.BLOCK)
        self.assertIn('093216e748eb55f47442ee8a5f909f1b7546eac938e2904a57d7b6811ba7bde1',runtime.BLOCK)
        self.assertIn('CameraReplayTest',(ROOT/"scripts"/"build_oneui95_a05_policy.sh").read_text())
    def test_camera_replay_explicit_manifest(self):
        # Exercise the exact CI invocation with separate source and work directories.
        # The previous failure looked in the reconstructed DEX directory, which
        # correctly contains no checked-in camera.classes.txt file.
        build=(ROOT/"scripts"/"build_oneui95_a05_policy.sh").read_text()
        invocations=[line for line in build.splitlines() if line.startswith("java ") and " CameraReplayTest " in line]
        self.assertEqual(len(invocations),1)
        runner=(ROOT/"scripts"/"CameraReplayTest.java").read_text()
        self.assertIn("Files.readAllLines(Path.of(a[3]))",runner)
        self.assertNotIn('delta.resolve("camera.classes.txt")',runner)
        with tempfile.TemporaryDirectory() as tmp:
            work=Path(tmp)
            (work/"oneui95").mkdir()
            self.assertFalse((work/"oneui95"/"camera.classes.txt").exists())
            cmd=r"""
set -eu
D=$1; WORK=$2; CP=unused
java() {
    test "$#" -eq 8
    test "$4" = CameraReplayTest
    test -f "$8"
    test "$8" = "$D/camera.classes.txt"
    test "$6" = "$WORK/oneui95"
    test ! -e "$6/camera.classes.txt"
}
"""
            subprocess.run(["bash","-c",cmd+"\n"+invocations[0],"test",
                            str(ROOT/"scripts"/"oneui95-policy-delta"),str(work)],check=True)
    def test_lifeguard_root_allowlist_matches_base_set(self):
        source=(ROOT/"oneos_repo_patches"/"apply_a05_runtime_policy.py").read_text()
        old='oneui95) echo "$SET_ONEUI framework_patched_oneui95.jar" ;;'
        new='oneui95) echo "$SET_ONEUI framework_patched_oneui95.jar samsung.lifeguard_payload.img" ;;'
        self.assertIn("edit(rootsh,"+repr(old)+",",source)
        self.assertIn(repr(new),source)
        root=ROOT/"OneOS-source/app-android/app/src/full/assets/root/oneos_root.sh"
        before=root.read_text()
        after=runtime.once(before,old,new)
        self.assertEqual(after.count(new),1)
        for row in ('oneui95-f8) echo "$SET_FOLDONEUI" ;;',
                    'oneui95-a16) echo "$SET_ONEUIEIGHT" ;;'):
            self.assertIn(row,before)
            self.assertIn(row,after)
        subprocess.run(["bash","-n"],input=after,text=True,check=True)
    def test_real_module_classpath(self):
        s=(ROOT/"oneos_repo_patches"/"apply_a05_runtime_policy.py").read_text()
        for proof in ('mount_payload samsung.lifeguard com.samsung.android.lifeguard','framework-lifeguard.jar','service-lifeguard.jar','bootclasspath.pb','systemserverclasspath.pb','LIFEGUARD95','- LIFEGUARD95'):
            self.assertIn(proof,s)
    def test_build_not_launch(self):
        s=(ROOT/"scripts"/"build_oneui95_a05_policy.sh").read_text()
        self.assertIn('OneUi95AbiCheck',s)
        self.assertIn('OneUi95Build',s)
        self.assertIn('zipalign" -c',s)
        self.assertNotIn('adb shell',s)
        self.assertNotIn('reboot',s)
if __name__=="__main__":unittest.main()
