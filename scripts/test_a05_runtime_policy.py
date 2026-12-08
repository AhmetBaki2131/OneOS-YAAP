import importlib.util
from pathlib import Path
import hashlib
import subprocess
import tempfile
import unittest
import zipfile

ROOT=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location("runtime", ROOT/"oneos_repo_patches"/"apply_a05_runtime_policy.py")
runtime=importlib.util.module_from_spec(spec)
spec.loader.exec_module(runtime)

class RuntimePolicyTests(unittest.TestCase):
    def test_preflight_does_not_run_android_code_or_mount_stock(self):
        b=runtime.BLOCK
        for x in ["a05-f|a05-m","x9u-in-1105-sultra nothing-a pixelos","= 37",runtime.HOST_F,runtime.HOST_S,runtime.HOST_C,
                  'unzip -p','sha256sum -c output.sha256','guard.sha','READY','SKIPPED']:
            self.assertIn(x,b)
        for forbidden in ['app_process','losetup','unshare -m','mount -t','imsservice.apk','chcon']:
            self.assertNotIn(forbidden,b)
        self.assertLess(b.index('sha256sum -c output.sha256'),b.index('A05_RUNTIME_POLICY_READY=1'))
        subprocess.run(["bash","-n"],input=b,text=True,check=True)
    def test_mount_requires_output_identity(self):
        for x in ["A05_RUNTIME_STOCK_SHA","A05_RUNTIME_FRAMEWORK_SHA","A05_RUNTIME_SERVICES_SHA","0:700","0:444"]:
            self.assertIn(x,runtime.SERVICE)
        self.assertLess(runtime.SERVICE.index('A05_RUNTIME_SERVICES_SHA'),runtime.SERVICE.index('guarded_services="$A05_RUNTIME_POLICY_DIR/services.jar"'))
        self.assertIn('stat -c %d:%i',runtime.FRAMEWORK)
        self.assertIn("APPLIED",runtime.FRAMEWORK)
    def test_only_three_reviewed_sets(self):
        pins=ROOT/"scripts"/"a05-runtime-policy-delta"/"pins.txt"
        rows=[line.split() for line in pins.read_text().splitlines()]
        self.assertEqual({(r[0],r[1]) for r in rows},{(s,t) for s in ("x9u-in-1105-sultra","nothing-a","pixelos") for t in ("framework","services")})
        for r in rows:
            self.assertEqual(len(r),7)
            for h in r[2:6]: self.assertRegex(h,r"^[0-9a-f]{64}$")
            self.assertEqual(r[6],"sets-2" if r[0] in ("x9u-in-1105-sultra","pixelos") and r[1]=="services" else "sets-1")
    def test_shell_success_and_refusal(self):
        # Exercise the actual shell block with synthetic host ABI and stage files.
        # No root actions, guest execution or mounts on the build machine.
        with tempfile.TemporaryDirectory() as tmp:
            stage=Path(tmp)
            (stage/".oneos_stage").write_text('{"set":"x9u-in-1105-sultra"}')
            guard=b"original guarded services"
            (stage/"services_patched.jar").write_bytes(guard)
            def sha(b): return hashlib.sha256(b).hexdigest()
            payload={"framework.jar":b"new framework","services.jar":b"new services",
                     "stock.sha":(sha(b"stock")+"\n").encode(),"guard.sha":(sha(guard)+"\n").encode()}
            manifests="".join(sha(b)+"  "+n+"\n" for n,b in payload.items()).encode()
            bundle=stage/runtime.ASSET
            def make(corrupt=False):
                with zipfile.ZipFile(bundle,"w") as z:
                    for n,b in payload.items():
                        z.writestr("x9u-in-1105-sultra/"+n,b+b"tamper" if corrupt and n=="framework.jar" else b)
                    z.writestr("x9u-in-1105-sultra/output.sha256",manifests)
                (stage/"files.sha256").write_text(sha(bundle.read_bytes())+"  "+runtime.ASSET+"\n")
            bb=stage/"bb"
            bb.write_text('#!/bin/sh\ncase "$1:$2" in\n'
                          'sha256sum:/system/framework/framework.jar) echo "'+runtime.HOST_F+'  dummy";;\n'
                          'sha256sum:/system/framework/services.jar) echo "'+runtime.HOST_S+'  dummy";;\n'
                          'sha256sum:/apex/com.android.tethering/javalib/service-connectivity.jar) echo "'+runtime.HOST_C+'  dummy";;\n'
                          '*) exec "$@";;\nesac\n')
            bb.chmod(0o755)
            setup='APP=1; ONEOS_PROFILE=a05-m; STAGE="$1"; BB="$STAGE/bb"; SUMS="$STAGE/files.sha256"\ngetprop(){ echo 37; }; root_only(){ return 0; }; refuse(){ echo "REFUSED: $*"; exit 2; }\n'
            for corrupt in (False,True):
                make(corrupt)
                r=subprocess.run(["bash","-s","--",tmp],input=setup+runtime.BLOCK+'\necho "FINAL=$A05_RUNTIME_POLICY_READY"\n',text=True,capture_output=True)
                if corrupt:
                    self.assertEqual(2,r.returncode,r.stdout+r.stderr)
                    self.assertIn("output checksum mismatch",r.stdout)
                    self.assertNotIn("FINAL=1",r.stdout)
                else:
                    self.assertEqual(0,r.returncode,r.stdout+r.stderr)
                    self.assertIn("FINAL=1",r.stdout)
if __name__=="__main__":unittest.main()
