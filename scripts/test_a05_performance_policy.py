"""Test the A05 performance policy without Android or real sysfs/mount writes."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "oneos_repo_patches"))
import apply_a05_performance_policy as p
import apply_a05_hardware_policy as h

def run(script, **env):
    return subprocess.run(["sh", "-c", script], text=True, capture_output=True,
                          env=dict(os.environ, **env), check=True).stdout

class PerformanceTest(unittest.TestCase):
    def test_script_anchors_and_shell_syntax(self):
        base = ROOT / "OneOS-source/switcher/assets"
        for name, f, prior in [
            ("oneos_switch.sh", p.patch_switch, h.patch_switch),
            ("guest_prepare.sh", p.patch_prepare, h.patch_prepare),
            ("guest_props.sh", p.patch_props, lambda x: x),
            ("return_to_oneui.sh", p.patch_return, lambda x: x),
        ]:
            patched = f(prior((base / name).read_text()))
            subprocess.run(["bash", "-n"], input=patched, text=True, check=True)
            with self.assertRaises(ValueError):
                f(patched)
        self.assertNotIn("debug.renderengine.backend", p.HWUI_BLOCK)
        self.assertNotIn("setenforce", p.HWUI_BLOCK)

    def test_hwui_props_and_host_restore_records(self):
        fake = r'''
getprop() {
    if [ $# = 0 ]; then
        printf '%s\n' '[debug.hwui.renderer]: [skiavk]' '[ro.hwui.use_vulkan]: [true]'
    elif [ "$1" = debug.hwui.renderer ]; then echo skiavk
    elif [ "$1" = ro.hwui.use_vulkan ]; then echo true
    fi
}
drop_new() { sed -i "/^$1=/d" "$NEW"; }
resetprop_mock() { echo "$2=$3" >> "$WRITES"; }
'''
        with tempfile.TemporaryDirectory() as d:
            tmp = Path(d)
            mali = tmp / "mali"
            mali.touch()
            block = p.HWUI_BLOCK.replace("/vendor/lib64/egl/libGLES_mali.so", str(mali)).replace(
                "/sys/class/kgsl/kgsl-3d0/gpu_model", str(tmp / "kgsl"))
            for profile, enabled, expect in [("a05-f", "1", True), ("a05-m", "1", True), ("s24", "1", False), ("a05-f", "0", False)]:
                for name in ("new", "ovr", "writes"):
                    (tmp / name).write_text("debug.hwui.renderer=skiavk\n" if name == "new" else "")
                run(fake + block, ONEOS_PROFILE=profile, ONEOS_GUEST_A05_HWUI_GL=enabled,
                    NEW=str(tmp / "new"), OVR=str(tmp / "ovr"), WRITES=str(tmp / "writes"), RP="resetprop_mock")
                if expect:
                    self.assertEqual((tmp / "new").read_text(), "")
                    self.assertEqual((tmp / "ovr").read_text(), "debug.hwui.renderer=skiavk\nro.hwui.use_vulkan=true\n")
                    self.assertEqual((tmp / "writes").read_text(), "debug.hwui.renderer=skiagl\nro.hwui.use_vulkan=false\n")
                else:
                    self.assertEqual((tmp / "writes").read_text(), "")
                    self.assertEqual((tmp / "ovr").read_text(), "")
            # Absent props must be in NEW (and then normal ADDED list), not OVR.
            for name in ("new", "ovr", "writes"):
                (tmp / name).write_text("")
            run(fake + '\ngetprop() { :; }\n' + block, ONEOS_PROFILE="a05-f",
                NEW=str(tmp / "new"), OVR=str(tmp / "ovr"), WRITES=str(tmp / "writes"), RP="resetprop_mock",
                A05_DONOR_IMAGE="originos7-pd2609ma", A05_DONOR_VIVO="1")
            self.assertEqual((tmp / "new").read_text(), "debug.hwui.renderer=skiagl\nro.hwui.use_vulkan=false\n")
            self.assertEqual((tmp / "ovr").read_text(), "")

    def test_gpu_read_only_and_fallbacks(self):
        with tempfile.TemporaryDirectory() as d:
            tmp = Path(d)
            block = p.GPU_DIAG.replace("/sys/", str(tmp) + "/")
            gpu = tmp / "class/devfreq/13000000.mali"
            gpu.mkdir(parents=True)
            (gpu / "cur_freq").write_text("650000000\n")
            (gpu / "max_freq").write_text("1000000000\n")
            other = tmp / "class/devfreq/other"
            other.mkdir()
            (other / "cur_freq").write_text("123\n")
            self.assertIn("gpu devfreq 13000000.mali cur 650000000 max 1000000000", run(block))
            (gpu / "cur_freq").unlink()
            ged = tmp / "kernel/ged/hal/current_freqency"
            ged.parent.mkdir(parents=True)
            ged.write_text("700000\n")
            self.assertIn("gpu MediaTek GED current 700000", run(block))
            ged.unlink()
            self.assertIn("no readable hardware counter", run(block))
            kgsl = tmp / "class/kgsl/kgsl-3d0/devfreq/cur_freq"
            kgsl.parent.mkdir(parents=True)
            kgsl.write_text("500000000\n")
            self.assertIn("gpu kgsl cur 500000000", run(block))
            # Also test the exact escaped text after the outer sh -c expansion.
            self.assertIn("gpu kgsl cur 500000000", run('sh -c "' + p.embedded_shell(block) + '"'))

    def test_thermal_sampler_is_type_aware_not_cpu_temp(self):
        source = p.patch_switch((ROOT / "OneOS-source/switcher/assets/oneos_switch.sh").read_text())
        temps = """Current temperatures from HAL:
    Temperature{mValue=64.600006, mType=0, mName=mtktscpu, mStatus=0}
    Temperature{mValue=42.373, mType=3, mName=mtktsAP, mStatus=0}
    Temperature{mValue=44.08, mType=3, mName=mtktsAP, mStatus=0}
Cooling devices:
    Temperature{mValue=90, mType=3, mName=ignored,mStatus=0}
"""
        self.assertEqual(run(p.THERMAL_FUNCTIONS + '\nprintf "%s" "$TEMP" | a05_hal_skin', TEMP=temps).strip(), "44.08")
        # A05 keeps real thermal controller rather than rewriting its clocks.
        self.assertIn("HEAT_CAP=0; GUEST_THERMAL_MAP=0", source)
        self.assertIn("native HAL/kernel limits retained", source)

    def test_thermal_worker_verified_session_and_actual_nested_shell(self):
        with tempfile.TemporaryDirectory() as d:
            tmp = Path(d)
            (tmp / "guest_mntns").write_text("guest")
            (tmp / "guest_rootdev").write_text("200")
            (tmp / "data").mkdir()
            (tmp / "tmp").mkdir()
            mark = tmp / "tmp/monitor"
            mark.mkdir()
            # Use real subprocesses to exercise the escaped worker as deployed.
            mock = tmp / "bin"
            mock.mkdir()
            for name, content in {
                "readlink": """case "$1" in /proc/1/ns/mnt) echo host ;; /proc/42/ns/mnt) echo "$NS" ;; esac""",
                "stat": """case "$4" in /proc/1/root/) echo 100 ;; /proc/42/root/) echo "$DEV" ;; esac""",
                "pidof": "echo 42",
                "timeout": """echo called >> "$CALLS"; printf '%s\n' "$TEMPS" """,
                "sleep": """touch "$STAGE_FOR_TEST/data/oneos_rec_stop" """,
            }.items():
                f = mock / name
                f.write_text("#!/bin/sh\n" + content + "\n")
                f.chmod(0o755)
            # Tests must never touch real sysfs or cgroups.
            worker = p.THERMAL_WORKER.replace("/sys/", str(tmp) + "/sys/")
            zone = tmp / "sys/class/thermal/thermal_zone0"
            zone.mkdir(parents=True)
            (zone / "type").write_text("mtktscpu\n")
            (zone / "temp").write_text("95000\n")
            for ns, dev, skin, fresh, kernel, expect, calls in [
                ("guest", "200", "49.852", True, "", "49.852 HAL", True),
                ("child", "200", "50.608", True, "", "50.608 HAL", True),
                ("child", "100", "50.608", True, "", "", False),
                ("host", "200", "50.608", True, "", "", False),
                ("guest", "200", "47.9", True, "", "", True),
                ("guest", "200", "NaN", True, "", "", True),
                ("guest", "200", "50.608", False, "", "", False),
                ("guest", "200", "42.0", True, "49852", "49.852 kernel", False),
            ]:
                with self.subTest(ns=ns, skin=skin, fresh=fresh, kernel=kernel):
                    for f in (mark / "hot", tmp / "data/oneos_rec_stop", tmp / "calls"):
                        f.unlink(missing_ok=True)
                    (tmp / "tmp/a05_thermal_session").write_text(str(mark) if fresh else "different-session")
                    (zone / "type").write_text("mtktsAP\n" if kernel else "mtktscpu\n")
                    (zone / "temp").write_text(kernel or "95000")
                    temps = ("Current temperatures from HAL:\n"
                             "    Temperature{mValue=78.0, mType=0, mName=cpu, mStatus=0}\n"
                             f"    Temperature{{mValue={skin}, mType=3, mName=mtktsAP, mStatus=0}}\n"
                             "Cooling devices:\n")
                    shell = 'sh -c "' + p.embedded_shell(worker) + '" thermal "$STAGE_FOR_TEST" bb 42 "$MARK"'
                    run(shell, NS=ns, DEV=dev, TEMPS=temps, STAGE_FOR_TEST=str(tmp), MARK=str(mark),
                        CALLS=str(tmp / "calls"), PATH=str(mock) + ":" + os.environ["PATH"])
                    self.assertEqual((mark / "hot").read_text().strip() if (mark / "hot").exists() else "", expect)
                    self.assertEqual((tmp / "calls").exists(), calls)

    def test_thermal_request_preserves_manual_return(self):
        with tempfile.TemporaryDirectory() as d:
            mark = Path(d)
            (mark / "hot").write_text("49.852 HAL")
            for request, expected in [("", "thermal:a05-skin"), ("keys:volume-up+down", "keys:volume-up+down"),
                                      ("shutdown", "shutdown"), ("ksud:soft-reboot", "thermal:a05-skin")]:
                out = run('sh -c "' + p.embedded_shell(p.THERMAL_REQUEST + '\nprintf "REQ=%s\n" "$req"') + '"',
                          req=request, a05_sample_dir=d)
                self.assertEqual(out.splitlines()[-1], "REQ=" + expected)

    def test_gamewatch_only_when_missing_donor_node_and_correct_apk(self):
        with tempfile.TemporaryDirectory() as d:
            tmp = Path(d)
            guest = tmp / "guest"
            gw = guest / "system/app/GameWatch"
            gw.mkdir(parents=True)
            (guest / "system/framework").mkdir()
            (guest / "system/framework/vivo-services.jar").touch()
            (gw / "GameWatch.apk").touch()
            bb = tmp / "bb"
            bb.write_text("""#!/bin/sh
case "$1" in
find) shift; exec find "$@" ;;
unzip) echo "$PKG" ;;
mount) echo MOUNTED ;;
esac
""")
            bb.chmod(0o755)
            node = tmp / "cpucap_notif"
            block = p.GAMEWATCH_BLOCK.replace("/sys/rsc/cpucap_notif", str(node))
            for prof, pkg, valid in [("a05-f","com.vivo.gamewatch",True), ("a05-m","com.vivo.gamewatch",True), ("f8","com.vivo.gamewatch",False), ("a05-f","com.unknown",False)]:
                out = run("debloat_real_dirs() { return 0; }\n" + block,
                          ONEOS_PROFILE=prof, ROOTFS=str(guest), BB=str(bb), PKG=pkg)
                self.assertEqual("MOUNTED" in out, valid)
            node.touch()
            self.assertNotIn("MOUNTED", run("debloat_real_dirs() { return 0; }\n" + block,
                                            ONEOS_PROFILE="a05-f", ROOTFS=str(guest), BB=str(bb), PKG="com.vivo.gamewatch"))

if __name__ == "__main__":
    unittest.main()
