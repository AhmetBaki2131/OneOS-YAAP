import base64
import hashlib
import importlib.util
from pathlib import Path
import subprocess
import tempfile
import unittest
import zipfile
import os
import shutil
ROOT=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location("runtime",ROOT/"oneos_repo_patches"/"apply_a05_runtime_policy.py")
runtime=importlib.util.module_from_spec(spec)
spec.loader.exec_module(runtime)
class OneUi95PreparationTests(unittest.TestCase):
    def test_exact_preflight_pins(self):
        b=runtime.BLOCK
        for s in ('oneui95','oneui95-stock-reader.dex','samsung.lifeguard_payload.img','ready/oneui95/framework.jar','sha256sum -c framework.sha256','host ABI differs','6e1fd904e961bc3d93b6b7890d20c7ca287dfbec9858de2217104b1dc586fbab'):
            self.assertIn(s,b)
        self.assertLess(b.index('missing verified One UI 9.5 LifeGuard'),b.index('a05_rc=$?'))
        for s in ('losetup -r','mount -t','setenforce','mknod','reboot'):
            self.assertNotIn(s,b)
        subprocess.run(['bash','-n'],input=b,text=True,check=True)
    def test_prebuilt_runtime_coded_services(self):
        b=runtime.BLOCK
        for proof in ('a05_sv_guard=', 'staged service guard mismatch',
                      '5aa6f0b1ba34db2cffb8f2b6df824ac97d46ec07496eb06c0fd564b89ad94e7a',
                      'b3056a4613afe4584bb1f9ee40561a98f70e0898ceeafec2b4d156c0a59f6523',
                      'ready/oneui95/services.jar','ready/oneui95/services.sha256',
                      '-Xmx32m','OneOSExt4Framework "$stage/system.raw"',
                      '06f7334e2c1e6cfe8ce2c215a4233656be4adace008c0b13b081f1ad519ea95e'):
            self.assertIn(proof,b)
        self.assertNotIn('OneUi95PolicyReplay "$stage',b)
        self.assertLess(b.index('sha256sum -c services.sha256'),b.index('checkpoint runtime-start'))
        build=(ROOT/"scripts"/"build_oneui95_a05_policy.sh").read_text()
        self.assertIn('w/"ready/oneui95/services.jar"',build)
        self.assertIn('w/"ready/oneui95/services.sha256"',build)
        self.assertIn('javac --release 11 -d "$WORK/tool" "$WORK/src/OneOSExt4Framework.java"',build)
        self.assertNotIn('oneui95/services.base.dex",w/',build)
        self.assertIn("public final class OneOSExt4Framework",(ROOT/"scripts"/"OneOSExt4Framework.java").read_text())
        ci=(ROOT/"scripts"/"OneUi95AbiCheck.java").read_text()
        self.assertIn('OneOSInstalldCodes',ci)
        self.assertIn('createFsveritySetupAuthToken","enableFsverity',ci)
        self.assertIn('mr.getName().equals("code")',ci)
        self.assertIn('OriginOsGuardAudit.verify', (ROOT/"scripts"/"OneUi95Build.java").read_text())
    def test_low_memory_preflight_executes_and_fails_closed(self):
        if not shutil.which("unzip") or not shutil.which("sha256sum"):
            self.skipTest("host unzip and sha256sum required")
        # Run the real shell preflight body with a fixture-only reader shim.
        # No root commands or Android processes run in this test.
        body=runtime.BLOCK.split("<<'A05POLICY'\n",1)[1].split("\nA05POLICY",1)[0]
        original=b"fixture original framework"
        stock=hashlib.sha256(original).hexdigest()
        body=body.replace("06f7334e2c1e6cfe8ce2c215a4233656be4adace008c0b13b081f1ad519ea95e",stock)
        body=body.replace("/system/bin/app_process64","/bin/sh")
        bb_code=r"""#!/bin/bash
set -eu
command="$1"
shift
case "$command" in
    unzip|sha256sum) exec "$command" "$@" ;;
    timeout)
        test "$5" = "-Xmx32m"
        if [ "$8" = OneOSHealthCallbackProbe ]; then
            test "$#" = 8
            echo "fixture callback observation"
            exit 0
        fi
        if [ "$8" = OneOSHealthCapabilityProbe ]; then
            test "$#" = 8
            test "${MOCK_HEALTH_MISSING:-0}" = 0 || exit 3
            exit 0
        fi
        test "$8" = "OneOSExt4Framework"
        test "$#" = 10
        test "${MOCK_KILL:-0}" = 0 || exit 137
        cp "$9" "${10}" ;;
    *) exit 9 ;;
esac
"""
        for mode in ("ok","bad-services","bad-stock","killed","missing-health"):
            with self.subTest(mode=mode), tempfile.TemporaryDirectory() as tmp:
                d=Path(tmp);stage=d/"stage";work=d/"work";stage.mkdir();work.mkdir()
                bb=d/"bb";bb.write_text(bb_code);bb.chmod(0o700)
                (stage/"system.raw").write_bytes(original if mode!="bad-stock" else b"wrong")
                # Test the same extraction and checksum structure; camera hashes
                # are pinned in production and replaced only for fixture bytes.
                fw=b"prebuilt framework";sv=b"prebuilt services"
                cam=b"camera";info=b"camera compatibility"
                script=body.replace("093216e748eb55f47442ee8a5f909f1b7546eac938e2904a57d7b6811ba7bde1",hashlib.sha256(cam).hexdigest())
                script=script.replace("720014ae5f57472b16183a563e1761798df3369a9dabe48a834158a5e2a9ce40",hashlib.sha256(info).hexdigest())
                with zipfile.ZipFile(stage/"OneOSA05PolicyReplay.jar","w") as z:
                    z.writestr("oneui95-stock-reader.dex",b"reader fixture")
                    for name,data in (("framework",fw),("services",sv)):
                        z.writestr(f"ready/oneui95/{name}.jar",b"tampered" if name=="services" and mode=="bad-services" else data)
                        z.writestr(f"ready/oneui95/{name}.sha256",f"{hashlib.sha256(data).hexdigest()}  {name}.jar\n")
                    z.writestr("ready/oneui95/libcamera_client.so",cam)
                    z.writestr("ready/oneui95/libcameracompatbilityinfo.so",info)
                result=subprocess.run(["bash","-s","--",str(bb),str(stage),str(work),"oneui95"],
                                      input=script,text=True,capture_output=True,
                                      env={**os.environ,"MOCK_KILL":"1" if mode=="killed" else "0",
                                           "MOCK_HEALTH_MISSING":"1" if mode=="missing-health" else "0"})
                self.assertEqual(result.returncode==0,mode=="ok",result.stdout+result.stderr)
                self.assertEqual((work/"replay.step").read_text().strip()=="complete",mode=="ok")
                if mode=="ok":
                    self.assertEqual((work/"services.jar").read_bytes(),sv)
                    self.assertEqual((work/"stock.sha").read_text().strip(),stock)
                    self.assertFalse((work/"stock-framework.jar").exists())
                if mode=="missing-health":
                    self.assertEqual(result.returncode,3)
                    self.assertEqual((work/"replay.step").read_text().strip(),"health-capability")
                    self.assertFalse((work/"stock-framework.jar").exists())
                if mode=="killed":
                    self.assertEqual(result.returncode,137)
                    self.assertIn("image-read",(work/"replay.step").read_text())
    def test_health_bridge_is_compiled_before_extension_check(self):
        scripts=ROOT/"scripts"
        build=(scripts/"build_oneui95_a05_policy.sh").read_text()
        probe=(scripts/"OneOSHealthCapabilityProbe.java").read_text()
        self.assertIn('"$HERE/OneOSHealthBridge.java"',build)
        self.assertLess(probe.index("OneOSHealthBridge.read()"),probe.index('getMethod("getExtension")'))
        self.assertIn("Samsung extension unavailable",probe)
        self.assertIn("System.exit(3)",probe)
        self.assertIn("diagnostic only",probe)
        self.assertIn('CLASSPATH="$work/runner.dex:/system/framework/services.jar"',runtime.BLOCK)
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
        new='oneui95) echo "$SET_ONEUI framework_patched_oneui95.jar samsung.lifeguard_payload.img samsung.media.imagecodec.system_payload.img" ;;'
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
    def test_imagecodec_manifest_and_guest_linker(self):
        source=(ROOT/"oneos_repo_patches"/"apply_a05_runtime_policy.py").read_text()
        self.assertIn("4bfedaacd58cc8eb3d11d99fdc3995a703bd1dd7c4a07517e956297af394ddbe",runtime.BLOCK)
        self.assertIn("samsung.media.imagecodec.system_payload.img",runtime.BLOCK)
        self.assertIn("mount_payload samsung.media.imagecodec.system com.samsung.android.media.imagecodec.system",source)
        self.assertIn("libimagecodec.media.quram.so",source)
        self.assertIn("IMAGECODEC95",source)
        self.assertIn("- LIFEGUARD95 - IMAGECODEC95",source)
        self.assertIn('mount --make-rprivate "$ROOTFS/linkerconfig"',source)
        self.assertIn('namespace\\.default\\.search\\.paths',source)
        self.assertIn('in_system = ($0 == "[system]")',source)
    def test_imagecodec_linker_fixture(self):
        if not shutil.which("awk"):
            self.skipTest("awk unavailable")
        source=(ROOT/"oneos_repo_patches"/"apply_a05_runtime_policy.py").read_text()
        program=source.split('$BB awk -v dir="$codec_path" \'\n',1)[1].split("\n    ' \"$GLD\"",1)[0]
        path="/apex/com.samsung.android.media.imagecodec.system/lib64"
        fixture="[system]\nnamespace.default.search.paths = /system/lib64\n[vendor]\nnamespace.default.search.paths = /vendor/lib64\n"
        result=subprocess.run(["awk","-v","dir="+path,program],input=fixture,text=True,capture_output=True,check=True)
        self.assertEqual(result.stdout,fixture.replace("/system/lib64","/system/lib64:"+path))
        repeat=subprocess.run(["awk","-v","dir="+path,program],input=result.stdout,text=True,capture_output=True,check=True)
        self.assertEqual(repeat.stdout,result.stdout)
        missing=subprocess.run(["awk","-v","dir="+path,program],input="[vendor]\nnamespace.default.search.paths = /vendor/lib64\n",text=True,capture_output=True)
        self.assertNotEqual(missing.returncode,0)
    def test_build_not_launch(self):
        s=(ROOT/"scripts"/"build_oneui95_a05_policy.sh").read_text()
        self.assertIn('OneUi95AbiCheck',s)
        self.assertIn('OneUi95Build',s)
        self.assertIn('zipalign" -c',s)
        self.assertNotIn('adb shell',s)
        self.assertNotIn('reboot',s)
if __name__=="__main__":unittest.main()
