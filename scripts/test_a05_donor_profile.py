"""Donor GPU and CPU evidence tests; never access real phone paths."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "oneos_repo_patches"))
from a05_donor_profile import DONOR_SCAN, HWUI_SELECTION
import apply_a05_performance_policy as perf
import apply_a05_soc_policy as soc

class DonorPolicyTest(unittest.TestCase):
    def sample(self, props, image="other", markers=(), escape_props=None, profile="a05-f", kgsl=False, manual="auto"):
        with tempfile.TemporaryDirectory() as d:
            base=Path(d)
            root=base/"guest"; (root/"system/framework").mkdir(parents=True)
            (root/"system/build.prop").write_text(props)
            (base/"mali").touch()
            if kgsl: (base/"kgsl").touch()
            for m in markers: (root/"system/framework"/m).touch()
            if escape_props is not None:
                outside=base/"host.prop"; outside.write_text(escape_props)
                (root/"system/system_ext/etc").mkdir(parents=True)
                (root/"system/system_ext/etc/build.prop").symlink_to(outside)
            stage=base/"stage"; stage.mkdir()
            (stage/".oneos_stage").write_text('{"schema":"oneos.session/1",\n  "image": "'+image+'",\n  "set": "test"\n}\n')
            scan=DONOR_SCAN.replace("/vendor/lib64/egl/libGLES_mali.so",str(base/"mali")).replace(
                "/sys/class/kgsl/kgsl-3d0/gpu_model",str(base/"kgsl"))
            script=scan+HWUI_SELECTION+'''
echo "RESULT $A05_DONOR_CPU $A05_DONOR_GPU $A05_HOST_GPU $A05_DONOR_RETRY $A05_HWUI_GL_WANTED"
'''
            ret=subprocess.run(["sh","-c",script],text=True,capture_output=True,check=True,
                env=dict(os.environ,ROOTFS=str(root),STAGE=str(stage),ONEOS_PROFILE=profile,ONEOS_GUEST_A05_HWUI_GL=manual))
            return ret.stdout.splitlines()[-1].split()[1:]

    def test_independent_cpu_and_gpu_labels(self):
        cases=[
            ("ro.soc.manufacturer=QTI\nro.hardware.egl=adreno\n","qualcomm","adreno"),
            ("ro.board.platform=mt6989\nro.hardware.egl=mali\n","mediatek","mali"),
            ("ro.soc.model=s5e9945\nro.hardware.vulkan=xclipse\n","exynos","xclipse"),
            ("ro.soc.model=gs201\nro.hardware.egl=mali\n","tensor","mali"),
            ("ro.mi.os.soc.vendor=xring\nro.hardware.egl=mali\n","xring","mali"),
            ("ro.board.platform=ums9230\nro.hardware.egl=powervr\n","unisoc","powervr"),
            ("ro.soc.manufacturer=MediaTek\n","mediatek","unknown"),
            ("ro.hardware.egl=angle\n","unknown","unknown"),
            ("ro.soc.manufacturer=QTI\nro.board.platform=mt6989\nro.hardware.egl=adreno\nro.hardware.vulkan=mali\n","mixed","mixed"),
        ]
        for p,c,g in cases:
            for prof in ("a05-f","a05-m"):
                self.assertEqual(self.sample(p,profile=prof),[c,g,"mali","0","0"])

    def test_real_independent_policies_not_image_brand_guess(self):
        # Two Oplus images with different properties are kept distinct. The
        # known Oplus render-engine retry workaround is independent of HWUI.
        for props,expected in [("ro.board.platform=kalama\n","qualcomm"),("ro.board.platform=mt6989\n","mediatek")]:
            self.assertEqual(self.sample(props,"coloros17-findn6",("oplus-services.jar",)),
                [expected,"unknown","mali","1","0"])
        self.assertEqual(self.sample("ro.hardware.egl=adreno\n","nothingos5-metroid"),
                         ["unknown","adreno","mali","0","0"])
        self.assertEqual(self.sample("","originos7-pd2609ma",("vivo-services.jar",)),
                         ["unknown","unknown","mali","0","1"])
        self.assertEqual(self.sample("","originos7-pd2609ma"),["unknown","unknown","mali","0","0"])
        self.assertEqual(self.sample("","originos7-other",("vivo-services.jar",)),
                         ["unknown","unknown","mali","0","0"])
        self.assertEqual(self.sample("persist.sys.renderengine.retry=true\n"),
                         ["unknown","unknown","mali","1","0"])

    def test_no_read_outside_stage_or_guess_unknown(self):
        self.assertEqual(self.sample("",escape_props="ro.soc.manufacturer=QTI\nro.hardware.egl=adreno\n"),
                         ["unknown","unknown","mali","0","0"])
        self.assertEqual(self.sample("",kgsl=True),["unknown","unknown","unknown","0","0"])
        self.assertEqual(self.sample("",profile="s24"),["unknown","unknown","unknown","0","0"])

    def test_full_patch_chain_syntax(self):
        text=(ROOT/"OneOS-source/switcher/assets/guest_props.sh").read_text()
        patched=soc.patch_props(perf.patch_props(text))
        subprocess.run(["bash","-n"],text=True,input=patched,check=True)
        self.assertIn('A05_DONOR_RETRY',patched)
        self.assertIn('hwui_gl_trial=',patched)
        self.assertIn('A05_DONOR_GPU',patched)
        self.assertNotIn("setenforce",DONOR_SCAN)
        self.assertNotIn("resetprop",DONOR_SCAN)

if __name__ == "__main__":
    unittest.main()
