"""A05 SoC import and fallback policy tests; no actual phone or HAL calls."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "oneos_repo_patches"))
import apply_a05_soc_policy as s
import apply_a05_hardware_policy as h
import apply_a05_performance_policy as p


class SocPolicyTest(unittest.TestCase):
    def test_patch_chain(self):
        base = ROOT / "OneOS-source/switcher/assets"
        for name, old, new in (
            ("guest_props.sh", p.patch_props, s.patch_props),
            ("guest_start.sh", h.patch_start, s.patch_start),
        ):
            patched = new(old((base / name).read_text()))
            subprocess.run(["bash", "-n"], input=patched, text=True, check=True)
            with self.assertRaises(ValueError):
                new(patched)

    def test_actual_import_awk_filters_only_a05(self):
        patched = s.patch_props((ROOT / "OneOS-source/switcher/assets/guest_props.sh").read_text())
        start = patched.index("    awk -v hostfile=\"$HOST\" -v a05=")
        tail = patched.index("    # The guest's own FRP block", start)
        awk = patched[start:tail]
        bad = {
            "ro.soc.manufacturer": "QTI", "ro.soc.model": "SM8750", "ro.board.platform": "kalama",
            "ro.hardware": "qcom", "ro.hardware.egl": "adreno",
            "ro.product.cpu.abilist": "arm64-v8a", "ro.arch": "arm64",
            "ro.vendor.qti.foo": "1", "persist.vendor.qcom.foo": "1",
            "ro.vendor.extension_library": "libqti-perfd-client.so",
            "ro.vendor.radio.modem.provider": "qcom", "ro.vendor.perf.foo": "1",
            "ro.gfx.driver.0": "com.qualcomm.qti.gpudrivers", "ro.opengles.version": "196610",
            "debug.adreno.foo": "1", "persist.vendor.xclipse.foo": "1",
            "debug.pvr.foo": "1", "ro.vendor.mali.foo": "1",
            "dalvik.vm.isa.arm64.variant": "cortex-x4",
            "dalvik.vm.isa.arm64.features": "sve2",
            "dalvik.vm.dex2oat-cpu-set": "8,9",
            "dalvik.vm.image-dex2oat-cpu-set": "8,9",
        }
        good = {"ro.oplus.animationlevel": "3", "ro.miui.ui.version.code": "17",
                "ro.product.system.brand": "vivo", "ro.vivo.version": "7"}
        with tempfile.TemporaryDirectory() as d:
            host, new = Path(d) / "host", Path(d) / "new"
            host.write_text("ro.product.system.brand\n")
            data = "".join(f"{k}={v}\n" for k,v in {**bad,**good}.items())
            for profile in ("a05-f","a05-m","s24",""):
                subprocess.run(["sh", "-c", awk], input=data, text=True,
                    env=dict(os.environ, HOST=str(host), NEW=str(new), ONEOS_PROFILE=profile), check=True)
                out = dict(line.split("=",1) for line in new.read_text().splitlines())
                for key in bad:
                    self.assertEqual(key in out, not profile.startswith("a05") and key != "ro.hardware.egl", key)
                for key in good.keys() - {"ro.product.system.brand"}:
                    self.assertIn(key,out)
                self.assertNotIn("ro.product.system.brand",out)

    def test_adreno_retry_host_and_absent(self):
        with tempfile.TemporaryDirectory() as d:
            t=Path(d); (t/"mali").touch()
            block=s.RETRY_BLOCK.replace("/vendor/lib64/egl/libGLES_mali.so",str(t/"mali")).replace(
                "/sys/class/kgsl/kgsl-3d0/gpu_model",str(t/"kgsl"))
            k="persist.sys.renderengine.retry"
            stub = """
drop_new() { sed -i "/^persist\\.sys\\.renderengine\\.retry=/d" "$NEW"; }
getprop() { echo "$VALUE"; }
rp() { printf '%s=%s\\n' "$2" "$3" >> "$WRITES"; }
"""
            for prof, present, kgsl in [("a05-f",True,False),("a05-m",False,False),
                    ("a05-m",True,True),("s24",True,False)]:
                for n in ("new","ovr","writes","host"):
                    (t/n).write_text("")
                (t/"new").write_text(k+"=1\n")
                (t/"host").write_text(k+"\n" if present else "")
                if kgsl: (t/"kgsl").touch()
                elif (t/"kgsl").exists(): (t/"kgsl").unlink()
                subprocess.run(["sh","-c",stub+block],text=True,check=True,
                    env=dict(os.environ,ONEOS_PROFILE=prof,VALUE="1",RP="rp",A05_DONOR_RETRY="1",
                    **{n.upper():str(t/n) for n in ("new","ovr","writes","host")}),capture_output=True)
                enabled=prof.startswith("a05") and not kgsl
                self.assertEqual((t/"writes").read_text(), k+"=0\n" if enabled and present else "")
                self.assertEqual((t/"ovr").read_text(), k+"=1\n" if enabled and present else "")
                self.assertEqual((t/"new").read_text(), "" if enabled and present else k+("=0\n" if enabled else "=1\n"))

    def test_qti_worker_gate(self):
        src=s.patch_start((ROOT/"OneOS-source/switcher/assets/guest_start.sh").read_text())
        start=src.index("A05_QTI_CALL_WORKER=1")
        end=src.index('if [ "$A05_QTI_CALL_WORKER"',start)
        code=src[start:end]+'\necho "$A05_QTI_CALL_WORKER"'
        for profile,expected in [("a05-f","0"),("a05-m","0"),("s24","1")]:
            result=subprocess.check_output(["sh","-c",code],text=True,env=dict(os.environ,ONEOS_PROFILE=profile))
            self.assertEqual(result.splitlines()[-1],expected)
        self.assertIn('case "${ONEOS_PROFILE:-}" in a05-f|a05-m) A2F=0',src)
        self.assertIn('case "${ONEOS_PROFILE:-}" in a05-f|a05-m) bt_mtk=1',src)

if __name__ == "__main__":
    unittest.main()
