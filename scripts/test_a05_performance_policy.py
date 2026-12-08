"""Test the A05 performance policy without Android or real sysfs/mount writes."""
import os
import json
import xml.etree.ElementTree as ET
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "oneos_repo_patches"))
import apply_a05_performance_policy as p
import apply_a05_hardware_policy as h
import a05_overlay_policy as overlay
import a05_frame_hook_policy as frame
import a05_native_pipeline as native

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

    def test_native_sf_cpu_profile_uses_existing_host_group_only(self):
        example = {
            "Profiles": [{"Name": "SFMainPolicy", "Actions": [
                {"Name": "JoinCgroup", "Params": {"Controller": "cpuset", "Path": "foreground"}}]}],
            "AggregateProfiles": [{"Name": "Other", "Profiles": ["SFMainPolicy"]}],
        }
        with tempfile.TemporaryDirectory() as d:
            source = Path(d) / "source.json"
            dest = Path(d) / "out.json"
            source.write_text(json.dumps(example, indent=2) + "\n")
            for group in ("sf", "foreground", "top-app", "system-background"):
                run(native.TASK_PROFILE_FUNCTION + '\na05_add_sf_task_profile "$SRC" "$OUT" "$GROUP"',
                    SRC=str(source), OUT=str(dest), GROUP=group)
                result = json.loads(dest.read_text())
                self.assertEqual(result["Profiles"][0], {
                    "Name": "SFAsyncThreadedPolicy",
                    "Actions": [{"Name": "JoinCgroup", "Params": {"Controller": "cpuset", "Path": group}}],
                })
                self.assertEqual(result["Profiles"][1:], example["Profiles"])
                self.assertEqual(result["AggregateProfiles"], example["AggregateProfiles"])
                self.assertEqual(json.loads(source.read_text()), example)
            for group in ("../host", "l-background", "", 'sf";id'):
                with self.assertRaises(subprocess.CalledProcessError):
                    run(native.TASK_PROFILE_FUNCTION + '\na05_add_sf_task_profile "$SRC" "$OUT" "$GROUP"',
                        SRC=str(source), OUT=str(dest), GROUP=group)
            source.write_text(dest.read_text())
            # Duplicate definitions must not be overwritten.
            source.write_text(json.dumps({"Profiles": [{"Name": "SFAsyncThreadedPolicy"}]}, indent=2))
            with self.assertRaises(subprocess.CalledProcessError):
                run(native.TASK_PROFILE_FUNCTION + '\na05_add_sf_task_profile "$SRC" "$OUT" sf',
                    SRC=str(source), OUT=str(dest))

    def test_native_gpu_features_exact_versions_and_absences(self):
        cap = ("verified\nfeature:android.hardware.vulkan.version=4198400\n"
               "feature:android.hardware.vulkan.level=1\nfeature:android.hardware.opengles.aep")
        lines = run(native.GRAPHICS_FEATURE_FUNCTIONS + "\na05_graphics_feature_lines",
                    ONEOS_A05_NATIVE_GPU_FEATURES=cap)
        root = ET.fromstring("<permissions>" + lines + "</permissions>")
        self.assertEqual({node.attrib["name"]: node.attrib["version"] for node in root.findall("feature")}, {
            "android.hardware.vulkan.version": "4198400",
            "android.hardware.vulkan.level": "1", "android.hardware.opengles.aep": "0",
        })
        self.assertEqual({node.attrib["name"] for node in root.findall("unavailable-feature")}, {
            "android.hardware.vulkan.compute", "android.software.vulkan.deqp.level",
            "android.software.opengles.deqp.level",
        })
        for bad in ("", cap.replace("verified", "unknown"), cap + "\nfeature:android.hardware.vulkan.level=3",
                    cap.replace("4198400", "999999999999"), cap.replace("4198400", "1x")):
            with self.assertRaises(subprocess.CalledProcessError):
                run(native.GRAPHICS_FEATURE_FUNCTIONS + "\na05_graphics_feature_lines",
                    ONEOS_A05_NATIVE_GPU_FEATURES=bad)
        with tempfile.TemporaryDirectory() as d:
            source = Path(d) / "source.xml"; dest = Path(d) / "result.xml"
            source.write_text('<permissions>\n'
                              '  <feature name="android.hardware.vulkan.version" version="4206592" />\n'
                              '  <unavailable-feature name="android.hardware.opengles.aep" />\n'
                              '  <feature name="android.hardware.camera" />\n'
                              '</permissions>\n')
            run(native.GRAPHICS_FEATURE_FUNCTIONS + '\na05_graphics_filter_xml "$SRC" "$OUT"',
                SRC=str(source), OUT=str(dest))
            self.assertEqual(dest.read_text(), '<permissions>\n  <feature name="android.hardware.camera" />\n</permissions>\n')
            for text in ('<permissions>\n  <feature\n    name="android.hardware.vulkan.version" version="1" />\n</permissions>',
                         '<permissions>\n  <feature name="android.hardware.vulkan.version" other="x" />\n</permissions>'):
                source.write_text(text)
                with self.assertRaises(subprocess.CalledProcessError):
                    run(native.GRAPHICS_FEATURE_FUNCTIONS + '\na05_graphics_filter_xml "$SRC" "$OUT"',
                        SRC=str(source), OUT=str(dest))

    def test_native_pipeline_does_not_disable_graphics_or_touch_kernel(self):
        src = p.patch_switch(h.patch_switch((ROOT / "OneOS-source/switcher/assets/oneos_switch.sh").read_text()))
        self.assertLess(src.index("A05 native CPU/GPU pipeline: capture"), src.index('Executing Mount Hierarchy Preparation'))
        self.assertIn('export ONEOS_A05_NATIVE_SF_GROUP ONEOS_A05_NATIVE_GPU_FEATURES', src)
        self.assertIn('persist.graphics.egl debug.sf.enable_hwc_vds', p.GPU_COMPAT_BLOCK)
        self.assertIn('${ONEOS_GUEST_A05_BLUR:-1}', p.GPU_COMPAT_BLOCK)
        self.assertNotIn('echo 1 > /sys', native.PREPARE)
        self.assertNotIn('mkdir /dev/cpuset', native.PREPARE)
        self.assertNotIn('> /dev/cpuset', native.PREPARE)
        self.assertNotIn('chmod 777', native.PREPARE)

    def test_gpu_compat_preserves_native_hardware_and_restores_blur(self):
        fake = r'''
getprop() { [ "$1" = ro.surface_flinger.supports_background_blur ] && echo 1; }
drop_new() {
    awk -v k="$1" 'index($0,k "=")==1 {found=1} END {exit !found}' "$NEW" || return 1
    awk -v k="$1" 'index($0,k "=")!=1' "$NEW" > "$NEW.tmp"; mv "$NEW.tmp" "$NEW"
}
resetprop_mock() { printf '%s=%s\n' "$2" "$3" >> "$WRITES"; }
'''
        donor = ("ro.surface_flinger.default_composition_pixel_format=43\n"
                 "ro.surface_flinger.has_wide_color_display=true\n"
                 "ro.surface_flinger.wcg_composition_pixel_format=43\n"
                 "debug.stagefright.ccodec=1\n"
                 "media.settings.xml=/system/etc/donor_media_profiles.xml\n"
                 "ro.surface_flinger.supports_background_blur=1\n"
                 "unrelated.property=preserve\n")
        with tempfile.TemporaryDirectory() as d:
            tmp = Path(d)
            for profile, image, gpu, blur, host_blur, expect in [
                ("a05-f", "originos7-pd2609ma", "mali", "0", True, True),
                ("a05-m", "originos7-pd2609ma", "mali", "0", False, True),
                ("a05-f", "originos7-pd2609ma", "mali", "1", True, True),
                ("a05-f", "originos7-pd2609ma", "unknown", "0", True, False),
                ("a05-f", "unknown", "mali", "0", True, False),
                ("s24", "originos7-pd2609ma", "mali", "0", True, False),
            ]:
                for name, contents in [("new", donor), ("ovr", ""), ("writes", ""),
                    ("host", "ro.surface_flinger.supports_background_blur\n" if host_blur else "")]:
                    (tmp / name).write_text(contents)
                out = run(fake + p.GPU_COMPAT_BLOCK + '\necho "$A05_GPU_COMPAT_ACTIVE"',
                          ONEOS_PROFILE=profile, A05_DONOR_IMAGE=image, A05_DONOR_VIVO="1",
                          A05_HOST_GPU=gpu, ONEOS_GUEST_A05_BLUR=blur,
                          HOST=str(tmp / "host"), NEW=str(tmp / "new"),
                          OVR=str(tmp / "ovr"), WRITES=str(tmp / "writes"), RP="resetprop_mock")
                self.assertEqual(out.splitlines()[-1], str(int(expect)))
                if expect:
                    props = dict(x.split("=", 1) for x in (tmp / "new").read_text().splitlines())
                    expected = {"unrelated.property": "preserve"}
                    if blur == "1":
                        expected["ro.surface_flinger.supports_background_blur"] = "1"
                    elif not host_blur:
                        expected["ro.surface_flinger.supports_background_blur"] = "0"
                    self.assertEqual(props, expected)
                    if host_blur and blur != "1":
                        self.assertEqual((tmp / "writes").read_text(), "ro.surface_flinger.supports_background_blur=0\n")
                        self.assertEqual((tmp / "ovr").read_text(), "ro.surface_flinger.supports_background_blur=1\n")
                    else:
                        self.assertEqual((tmp / "writes").read_text(), "")
                        self.assertEqual((tmp / "ovr").read_text(), "")
                else:
                    self.assertEqual((tmp / "new").read_text(), donor)
                    self.assertEqual((tmp / "writes").read_text(), "")
                    self.assertEqual((tmp / "ovr").read_text(), "")
        for forbidden in ["debug.sf.disable_hwc", "debug.renderengine.backend", "ro.opengles.version",
                          "ro.hardware.vulkan", "/sys/", "setenforce"]:
            self.assertNotIn(forbidden, p.GPU_COMPAT_BLOCK)

    def test_art_caps_and_host_restore(self):
        fake = r'''
getprop() { awk -v k="$1" 'index($0,k "=")==1 {print substr($0,length(k)+2)}' "$VALUES"; }
drop_new() { awk -v k="$1" 'index($0,k "=")!=1' "$NEW" > "$NEW.tmp"; mv "$NEW.tmp" "$NEW"; }
resetprop_mock() { printf '%s=%s\n' "$2" "$3" >> "$WRITES"; }
'''
        with tempfile.TemporaryDirectory() as d:
            tmp = Path(d)
            (tmp / "data").mkdir()
            artd = tmp / "data/oneos_guest_artd"
            marker = tmp / "data/oneos_a05_native_dexopt"
            artd.touch()
            host = "dalvik.vm.boot-dex2oat-threads\ndalvik.vm.dex2oat-threads\npm.dexopt.bg-dexopt\n"
            values = ("dalvik.vm.boot-dex2oat-threads=8\n"
                      "dalvik.vm.dex2oat-threads=2\n"
                      "pm.dexopt.bg-dexopt=speed\n")
            donor = ("dalvik.vm.background-dex2oat-threads=8\n"
                     "pm.dexopt.bg-dexopt.concurrency=4\n"
                     "unrelated.property=preserve\n")
            for profile, image, vivo, enable, guest_artd, expect in [
                ("a05-f", "originos7-pd2609ma", "1", "1", True, True),
                ("a05-m", "originos7-pd2609ma", "1", "1", True, True),
                ("s24", "originos7-pd2609ma", "1", "1", True, False),
                ("a05-f", "unknown", "1", "1", True, False),
                ("a05-f", "originos7-pd2609ma", "0", "1", True, False),
                ("a05-f", "originos7-pd2609ma", "1", "0", True, False),
                ("a05-f", "originos7-pd2609ma", "1", "1", False, False),
            ]:
                with self.subTest(profile=profile, image=image, vivo=vivo, enabled=enable, artd=guest_artd):
                    marker.unlink(missing_ok=True)
                    artd.unlink(missing_ok=True)
                    if guest_artd:
                        artd.touch()
                    for name, contents in [("host", host), ("values", values), ("new", donor),
                                           ("writes", ""), ("ovr", "")]:
                        (tmp / name).write_text(contents)
                    run(fake + p.ART_BLOCK, ONEOS_PROFILE=profile, A05_DONOR_IMAGE=image,
                        A05_DONOR_VIVO=vivo, ONEOS_GUEST_A05_ART=enable, STAGE=d,
                        HOST=str(tmp / "host"), NEW=str(tmp / "new"), OVR=str(tmp / "ovr"),
                        VALUES=str(tmp / "values"), WRITES=str(tmp / "writes"), RP="resetprop_mock")
                    self.assertEqual(marker.exists(), expect)
                    if expect:
                        self.assertEqual((tmp / "writes").read_text(),
                                         "dalvik.vm.boot-dex2oat-threads=3\npm.dexopt.bg-dexopt=speed-profile\n")
                        self.assertEqual((tmp / "ovr").read_text(),
                                         "dalvik.vm.boot-dex2oat-threads=8\npm.dexopt.bg-dexopt=speed\n")
                        props = dict(x.split("=", 1) for x in (tmp / "new").read_text().splitlines())
                        self.assertEqual(props, {
                            "unrelated.property": "preserve",
                            "dalvik.vm.background-dex2oat-threads": "2",
                            "pm.dexopt.first-boot.concurrency": "1",
                            "pm.dexopt.boot-after-ota.concurrency": "1",
                            "pm.dexopt.boot-after-mainline-update.concurrency": "1",
                            "pm.dexopt.bg-dexopt.concurrency": "1",
                        })
                    else:
                        self.assertEqual((tmp / "new").read_text(), donor)
                        self.assertEqual((tmp / "writes").read_text(), "")
                        self.assertEqual((tmp / "ovr").read_text(), "")

    def test_art_preserves_native_job_constraints(self):
        source = p.patch_prepare(h.patch_prepare(
            (ROOT / "OneOS-source/switcher/assets/guest_prepare.sh").read_text()))
        self.assertIn('[ ! -f /data/oneos_a05_native_dexopt ]; then', source)
        self.assertIn('rm -f "$STAGE/data/oneos_a05_native_dexopt"', source)
        self.assertNotIn("cpu-set", p.ART_BLOCK)
        self.assertNotIn("disable_bg_dexopt", p.ART_BLOCK)
        self.assertNotIn("compile -m speed ", p.ART_BLOCK)
        self.assertNotIn("thermal", p.ART_BLOCK)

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
        self.assertIn("A05_LOG_PREFIX='nice -n 5'", source)
        self.assertIn('"$A05_LOG_PREFIX logcat -b all -v threadtime', source)
        self.assertIn('"$A05_LOG_PREFIX logcat -b main,system,crash,events,radio', source)

    def test_skin_selection_and_warm_limit(self):
        for kernel, hal, expected in [
            ("43.51", "", "43.51 kernel"),
            ("43.51", "38.1", "43.51 kernel"),
            ("41.51", "44.2", "44.2 HAL"),
            ("NaN", "41.9", "41.9 HAL"),
            ("999", "-1", ""),
        ]:
            self.assertEqual(run(p.THERMAL_FUNCTIONS + '\na05_pick_skin "$K" "$H"', K=kernel, H=hal).strip(), expected)
        for skin, warm, hot in [("41.999", False, False), ("42", True, False), ("47.999", True, False), ("48", True, True), ("NaN", False, False)]:
            result = run(p.THERMAL_FUNCTIONS + '\na05_warm "$T" && echo warm; a05_hot "$T" && echo hot; :', T=skin)
            self.assertEqual("warm" in result, warm)
            self.assertEqual("hot" in result, hot)

    def test_fast_charge_check_is_read_only(self):
        with tempfile.TemporaryDirectory() as d:
            battery = Path(d) / "sys/class/power_supply/battery"
            battery.mkdir(parents=True)
            block = p.THERMAL_FUNCTIONS.replace("/sys/", d + "/sys/")
            for status, direct, typ, expected in [
                ("Charging", "1", "PDIC_APDO", True),
                ("Charging", "0", "PDIC_APDO", True),
                ("Charging", "1", "USB", True),
                ("Charging", "0", "USB", False),
                ("Discharging", "1", "PDIC_APDO", False),
                ("Charging", "", "", False),
            ]:
                fields = {"status": status, "direct_charging_status": direct, "charging_type": typ}
                for node, val in fields.items():
                    (battery / node).write_text(val)
                self.assertEqual(run(block + '\nif a05_fast_charging; then echo yes; else echo no; fi').strip(), "yes" if expected else "no")
                for node, val in fields.items():
                    self.assertEqual((battery / node).read_text(), val)

    def test_optional_diagnostic_gate_requires_fresh_cool_sample(self):
        with tempfile.TemporaryDirectory() as d:
            marker = Path(d) / "cool"
            now = int(time.time())
            for profile, snapshot, permit, expected in [
                ("a05-f", "20", str(now), "0"),
                ("a05-m", "40", str(now), "0"),
                ("a05-f", "90", str(now), "1"),
                ("a05-f", "final", str(now), "1"),
                ("a05-f", "90", str(now - 30), "0"),
                ("a05-f", "90", str(now + 60), "0"),
                ("a05-f", "90", "bad", "0"),
                ("a05-f", "90", None, "0"),
                ("s24", "20", None, "1"),
            ]:
                marker.unlink(missing_ok=True)
                if permit is not None:
                    marker.write_text(permit)
                shell = 'sh -c "' + p.embedded_shell(p.DIAG_GATE + '\necho "$a05_run_diag"') + '"'
                self.assertEqual(run(shell, a05_battery_profile=profile, a05_sample_dir=d, dname=snapshot).splitlines()[-1], expected)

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
                "timeout": """if [ "$1" = 2 ]; then shift; exec "$@"; fi; echo called >> "$CALLS"; printf '%s\n' "$TEMPS" """,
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
                ("guest", "200", "41.9", True, "", "", True),
                ("guest", "200", "NaN", True, "", "", True),
                ("guest", "200", "50.608", False, "", "", False),
                ("guest", "200", "42.0", True, "49852", "49.852 kernel", False),
            ]:
                with self.subTest(ns=ns, skin=skin, fresh=fresh, kernel=kernel):
                    for f in (mark / "hot", mark / "cool", tmp / "data/oneos_rec_stop", tmp / "calls"):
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
                    self.assertEqual((mark / "cool").exists(), skin == "41.9")

    def test_battery_snapshot_is_read_only_and_namespace_shell_safe(self):
        with tempfile.TemporaryDirectory() as d:
            battery = Path(d) / "sys/class/power_supply/battery"
            battery.mkdir(parents=True)
            original = {"capacity": "30", "voltage_now": "3671000",
                        "current_now": "-886400", "temp": "350",
                        "status": "Discharging", "health": "Good", "present": "1"}
            for node, val in original.items():
                (battery / node).write_text(val + "\n")
            block = p.BATTERY_SNAPSHOT.replace("/sys/", d + "/sys/")
            for reason in ("host-before-switch", "session", "shutdown-request"):
                command = block + '\na05_battery_snapshot "' + reason + '"'
                out = run('sh -c "' + p.embedded_shell(command) + '"')
                self.assertIn("A05 battery sysfs (" + reason + "):", out)
                for node, val in original.items():
                    self.assertIn(node + "=" + val, out)
                    self.assertEqual((battery / node).read_text(), val + "\n")
                self.assertIn("capacity_level=unavailable", out)
                self.assertIn("charge_counter=unavailable", out)
            # A missing kernel node is not silently converted to 0 or 100.
            (battery / "capacity").unlink()
            self.assertIn("capacity=unavailable", run(block + "\na05_battery_snapshot session"))
            # Failed reads do not invoke any change to power or battery state.
            self.assertIn("read timed out or failed",
                          run('timeout() { return 124; }\n' + block + '\na05_battery_snapshot session'))

    def test_thermal_request_preserves_manual_return(self):
        with tempfile.TemporaryDirectory() as d:
            mark = Path(d)
            (mark / "hot").write_text("49.852 HAL")
            for request, expected in [("", "thermal:a05-skin"), ("keys:volume-up+down", "keys:volume-up+down"),
                                      ("shutdown", "shutdown"), ("ksud:soft-reboot", "thermal:a05-skin")]:
                out = run('sh -c "' + p.embedded_shell(p.THERMAL_REQUEST + '\nprintf "REQ=%s\n" "$req"') + '"',
                          req=request, a05_sample_dir=d)
                self.assertEqual(out.splitlines()[-1], "REQ=" + expected)

    def test_frame_hooks_only_when_native_driver_and_exact_host_library(self):
        with tempfile.TemporaryDirectory() as d:
            tmp = Path(d)
            host = tmp / "host"
            donor = tmp / "guest/lib64"
            donor.mkdir(parents=True)
            (host / "vendor/lib64/egl").mkdir(parents=True)
            (host / "vendor/lib64/egl/libGLES_mali.so").touch()
            (host / "proc").mkdir()
            ged = host / "proc/ged"
            ged.touch()
            hook = donor / "libged_kpi.so"
            hhook = host / "vendor/lib64/libged_kpi.so"
            hook.write_bytes(b"native candidate")
            block = frame.FRAME_HOOK_CHECK
            for name in ("/system_ext/", "/system/", "/vendor/", "/odm/", "/sys/", "/proc/"):
                block = block.replace(name, str(host)+name)
            fake = 'bb() { "$@"; }\n'
            for profile, compatible, driver, expected in [
                ("a05-f",True,True,True), ("a05-m",True,True,True),
                ("a05-f",False,True,False), ("a05-f",True,False,False),
                ("s24",True,True,False),
            ]:
                hhook.write_bytes(b"native candidate" if compatible else b"foreign candidate")
                if driver: ged.touch()
                else: ged.unlink(missing_ok=True)
                out=run(fake+block+'\nif a05_frame_hook_native "$HOOK" libged_kpi.so; then echo KEEP; fi',
                    BB="bb", HOOK=str(hook), ONEOS_PROFILE=profile)
                self.assertEqual("KEEP" in out, expected, out)

    def test_originos_palette_repair_keeps_valid_and_user_overlays(self):
        import xml.etree.ElementTree as ET
        with tempfile.TemporaryDirectory() as d:
            tmp = Path(d)
            (tmp / "data/system").mkdir(parents=True)
            cache = tmp / "data/resource-cache"
            cache.mkdir()
            (tmp / "tmp").mkdir(mode=0o700)
            fw = tmp / "rootfs/system/framework"
            fw.mkdir(parents=True)
            (fw / "vivo-services.jar").touch()
            db = tmp / "data/system/overlays.xml"
            (tmp / ".oneos_stage").write_text('{"schema":"test",\n "image": "originos7-pd2609ma",\n}')
            def row(name, code, **changes):
                attrs = dict(packageName="com.android.systemui", overlayName=name,
                             userId="0", targetPackageName="android", fabricated="true",
                             isStatic="false", baseCodePath="/data/resource-cache/com.android.systemui-" + name + "-" + code + ".frro")
                attrs.update(changes)
                return "    <item " + " ".join(f'{k}="{v}"' for k,v in attrs.items()) + " />\n"
            xml = ('<?xml version="1.0" encoding="utf-8"?>\n<overlays version="4">\n'
                   + row("neutral", "old")
                   + row("dynamic", "old")
                   + row("accent", "valid")
                   + row("neutral", "otheruser", userId="10")
                   + row("neutral", "otherpkg", packageName="other.pkg")
                   + row("neutral", "static", isStatic="true")
                   + row("neutral", "real", fabricated="false")
                   + row("vivo", "valid")
                   + '</overlays>\n')
            # Both files of a valid palette survive; dynamic's FRRO alone
            # also survives but its missing idmap registration is rebuilt.
            for name in ["com.android.systemui-accent-valid.frro", "data@resource-cache@com.android.systemui-accent-valid.frro@idmap",
                         "com.android.systemui-dynamic-old.frro"]:
                (cache / name).write_bytes(b"content")
            mock = tmp / "mock"
            mock.mkdir()
            converters = """#!/usr/bin/env python3
import sys, pathlib, xml.etree.ElementTree as ET
src, dst = map(pathlib.Path, sys.argv[1:])
data = src.read_bytes()
if pathlib.Path(sys.argv[0]).name == 'abx2xml':
    assert data.startswith(b'ABX\\0')
    data = data[4:]
    ET.fromstring(data)
else:
    ET.fromstring(data)
    data = b'ABX\\0' + data
dst.write_bytes(data)
"""
            for name in ["xml2abx", "abx2xml"]:
                f = mock / name
                f.write_text(converters)
                f.chmod(0o755)
            bb = mock / "bb"
            bb.write_text('#!/bin/sh\nexec "$@"\n')
            bb.chmod(0o755)
            stat = mock / "stat"
            stat.write_text('#!/bin/sh\nif [ "$2" = "%u:%a" ]; then echo 0:700; else exec /usr/bin/stat "$@"; fi\n')
            stat.chmod(0o755)
            env = dict(STAGE=str(tmp), ROOTFS=str(tmp / "rootfs"), BB=str(bb), PATH=str(mock)+":"+os.environ["PATH"])
            for profile, format, blocked in [("a05-f","xml",False), ("a05-m","abx",False), ("s24","xml",True)]:
                with self.subTest(profile=profile, format=format):
                    payload = (b"ABX\0" if format=="abx" else b"") + xml.encode()
                    db.write_bytes(payload)
                    out = run(overlay.OVERLAY_REPAIR, ONEOS_PROFILE=profile, **env)
                    if blocked:
                        self.assertEqual(db.read_bytes(), payload)
                        continue
                    self.assertIn("removed 2 stale",out)
                    actual = db.read_bytes()
                    if format=="abx":
                        self.assertTrue(actual.startswith(b"ABX\0"))
                        actual=actual[4:]
                    rows = ET.fromstring(actual).findall("item")
                    self.assertEqual(len(rows),6)
                    self.assertNotIn(b'dynamic-old',actual)
                    self.assertIn(b'accent-valid',actual)
                    self.assertIn(b'otheruser',actual)
                    self.assertEqual((cache/"com.android.systemui-dynamic-old.frro").read_bytes(),b"content")
                    self.assertTrue(any(b.read_bytes()==payload for b in (tmp/"tmp").glob("a05-palette.*/original")))
            # An unfinished AtomicFile transaction or unrecognised schema
            # must never change a single byte.
            for bad, backup in [(xml,True), (xml.replace('version="4"','version="5"'),False)]:
                db.write_text(bad)
                bkp = db.with_suffix(".xml.bak")
                if backup:
                    bkp.touch()
                run(overlay.OVERLAY_REPAIR, ONEOS_PROFILE="a05-f", **env)
                self.assertEqual(db.read_text(),bad)
                bkp.unlink(missing_ok=True)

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
