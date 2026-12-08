"""Offline regressions for A05 guest feature masking; no real Android commands or mounts."""
import os
import sys
from pathlib import Path
import subprocess
import tempfile
import unittest
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "oneos_repo_patches"))
from apply_a05_hardware_policy import patch_switch, patch_prepare, patch_start, ORIGINOS_START
SWITCH = patch_switch((ROOT / "OneOS-source/switcher/assets/oneos_switch.sh").read_text())
PREPARE = patch_prepare((ROOT / "OneOS-source/switcher/assets/guest_prepare.sh").read_text())
START = patch_start((ROOT / "OneOS-source/switcher/assets/guest_start.sh").read_text())
PATCH = (ROOT / "oneos_repo_patches/apply_multirom_patches.py").read_text()
POLICY = SWITCH.split("# A05 hardware policy:", 1)[1].split(
    "# Every ColorOS set", 1
)[0].split("\n", 1)[1]
MASK = PREPARE.split("# Suppress donor feature declarations", 1)[1].split(
    "# Nothing of the guest on One UI's own partitions", 1
)[0].split("\n", 1)[1]
REAL_DIRS = "debloat_real_dirs() {" + PREPARE.split("debloat_real_dirs() {", 1)[1].split("\nDB_PKGS=", 1)[0]
IMAGES = [
    "coloros17-findx9u-in-1105", "oxygenos16-cph2745", "infinityx41-findx9u",
    "lineage24-infiniti", "hyperos-lhasa", "hyperos-hongkong",
    "nothingos5-asteroids", "pixelos17-onyx", "evox17-garnet",
    "originos7-pd2609ma", "oneui95-s948b",
]
BASE = {
    "android.hardware.nfc", "android.hardware.consumerir", "android.hardware.uwb",
    "android.hardware.fingerprint", "android.hardware.telephony.euicc",
    "android.hardware.sensor.hinge_angle",
}
KEEP = {
    "android.hardware.sensor.accelerometer", "android.hardware.sensor.light",
    "android.hardware.sensor.proximity", "android.hardware.camera",
    "android.hardware.telephony", "android.hardware.wifi", "android.hardware.bluetooth",
}

class HardwarePolicyTest(unittest.TestCase):
    def probe(self, profile, image="", features=(), ok=True):
        script = POLICY.replace("timeout 8 /system/bin/pm list features", "fake_pm")
        fake = "fake_pm() { " + (
            "printf '%s\\n' \"$TEST_FEATURES\"" if ok else "return 1"
        ) + "; }\n"
        env = dict(os.environ, ONEOS_PROFILE=profile, TEST_IMAGE=image,
                   TEST_FEATURES="\n".join("feature:" + f for f in features))
        result = subprocess.run(
            ["sh", "-c", fake + script + '\nprintf "\\nMASK=%s\\n" "$ONEOS_A05_ABSENT_FEATURES"; env | grep "^ONEOS_GUEST_" || true'],
            env=env, capture_output=True, text=True, check=True,
        ).stdout
        mask = set(next(x for x in result.splitlines() if x.startswith("MASK="))[5:].split())
        knobs = dict(x.split("=", 1) for x in result.splitlines() if x.startswith("ONEOS_GUEST_"))
        return mask, knobs, result

    def test_each_a05_rom_uses_same_real_hardware_policy(self):
        for profile in ("a05-f", "a05-m"):
            for image in IMAGES:
                with self.subTest(profile=profile, image=image):
                    mask, knobs, _ = self.probe(profile, image, KEEP | {"android.hardware.touchscreen", "android.hardware.sensor.gyroscope=1"})
                    self.assertTrue(BASE <= mask)
                    self.assertFalse(KEEP & mask)
                    self.assertNotIn("android.hardware.sensor.gyroscope", mask)
                    self.assertIn("android.hardware.sensor.compass", mask)
                    self.assertIn("android.hardware.sensor.barometer", mask)
                    for key in ("BIOMETRICS", "FP_OWN", "NFC_APP", "ESIM_MANAGER", "REVERSE_WIRELESS",
                                "CHARGING_BRIDGE", "AOD", "PANORAMIC_AOD", "DUAL_SPK", "VIVO_EXTRAS",
                                "HOVER_PROX", "CAM_SENSORS", "WINGCAM", "UNIRENDER", "VIVO_FOLD",
                                "5G", "DUAL_5G", "ESSENTIAL_KEY", "NT_ESSENTIAL_KEY", "GLYPH",
                                "FP_SEH_NOLHBM", "FP_TOUCHWATCH", "FP_WAVE", "DOZE", "DOLBY", "SAMSUNG_CAMERA"):
                        self.assertEqual(knobs["ONEOS_GUEST_" + key], "0", key)
                    self.assertNotIn("ONEOS_GUEST_NT_GLYPH", knobs)
                    self.assertEqual(knobs["ONEOS_GUEST_VIVO_NRT"], "1")
                    self.assertEqual(knobs["ONEOS_GUEST_VIVO_NRT_ATTEMPTS"], "3")
                    self.assertEqual(knobs["ONEOS_GUEST_VIVO_NRT_RETRY"], "5")
                    self.assertEqual(knobs["ONEOS_GUEST_FACE_HAL_CAMERA"], "0")
                    self.assertEqual(knobs["ONEOS_GUEST_FORM"], "phone")
                    self.assertEqual(knobs["ONEOS_GUEST_FOLD"], "off")

    def test_failed_or_incomplete_probe_never_invents_sensor_absence(self):
        for features, ok in [((), False), (["android.hardware.sensor.light"], True)]:
            mask, _, log = self.probe("a05-f", features=features, ok=ok)
            self.assertTrue(BASE <= mask)
            self.assertFalse(KEEP & mask)
            self.assertNotIn("android.hardware.sensor.gyroscope", mask)
            self.assertIn("probe unavailable", log)

    def test_host_face_feature_is_preserved(self):
        mask, knobs, _ = self.probe("a05-f", features=KEEP | {
            "android.hardware.touchscreen", "android.hardware.biometrics.face"
        })
        self.assertNotIn("android.hardware.biometrics.face", mask)
        self.assertNotIn("ONEOS_GUEST_FACE_HAL_CAMERA", knobs)

    def test_oplus_radio_filter(self):
        script = PREPARE.split('    { case "${ONEOS_PROFILE:-}" in', 1)[1]
        script = 'case "${ONEOS_PROFILE:-}" in' + script.split("      esac", 1)[0] + "      esac"
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "features.xml"
            f.write_text('<oplus-config>\n'
                         '  <oplus-feature name="oplus.software.radio.support_5g"/>\n'
                         '  <oplus-feature name="oplus.software.radio.support_dual_nr" />\n'
                         '  <oplus-feature name="oplus.software.radio.support_5g_widget"/>\n'
                         '  <oplus-feature name="oplus.software.radio.volte"/>\n</oplus-config>\n')
            for profile in ("a05-f", "a05-m", "a36"):
                result = subprocess.run(["sh", "-c", script], env=dict(os.environ,
                    ONEOS_PROFILE=profile, FEAT=str(f)), text=True, capture_output=True, check=True).stdout
                self.assertIn('name="oplus.software.radio.volte"', result)
                self.assertIn('name="oplus.software.radio.support_5g_widget"', result)
                self.assertEqual('name="oplus.software.radio.support_5g"' in result, profile == "a36")
                self.assertEqual('name="oplus.software.radio.support_dual_nr"' in result, profile == "a36")

    def test_other_device_not_changed(self):
        mask, knobs, _ = self.probe("f8u", features=KEEP)
        self.assertFalse(mask)
        self.assertNotIn("ONEOS_GUEST_FORM", knobs)

    def test_feature_xml_and_package_hiding(self):
        self.check_feature_xml("a05-m", "originos7-pd2609ma", True)
        self.check_feature_xml("a05-f", "originos7-pd2609ma", False)
        self.check_feature_xml("a05-f", "originos7-pd2609ma", True, manifest_ok=False)
        self.check_feature_xml("a05-f", "hyperos-lhasa", True)
        self.check_feature_xml("f8u", "originos7-pd2609ma", True)

    def check_feature_xml(self, profile, image, static_wallpaper, manifest_ok=True):
        with tempfile.TemporaryDirectory() as raw:
            d = Path(raw)
            guest = d / "guest"
            perms = guest / "system/etc/permissions"
            nfc = guest / "system/priv-app/NfcNci"
            camera = guest / "system/priv-app/Camera"
            ir = guest / "product/app/MiRemote"
            pem = guest / "system/app/PowerEffectManager"
            pie = guest / "system/app/Libra"
            daemon = guest / "system/app/VivoDaemonService"
            video = guest / "system/app/LiveWallpaperBox"
            wallpapers = guest / "system/media/wallpaper/PD2609"
            framework = guest / "system/framework"
            for folder in (perms, nfc, camera, ir, pem, pie, daemon, video, wallpapers, framework, d / "stage/tmp"):
                folder.mkdir(parents=True)
            for f in (nfc / "NfcNci.apk", camera / "Camera.apk", ir / "MiRemote.apk"):
                f.write_text("fixture")
            (pem / "PowerEffectManager.apk").write_text("fixture")
            (pie / "Libra.apk").write_text("fixture")
            (framework / "vivo-services.jar").write_text("fixture")
            (daemon / "VivoDaemonService.apk").write_text("fixture")
            (video / "LiveWallpaperBox.apk").write_text("fixture")
            if static_wallpaper:
                (wallpapers / "stock.jpg").write_text("fixture")
            (d / "stage/.oneos_stage").write_text(f'{{\n  "image": "{image}",\n  "set": "test"\n}}')
            (perms / "platform.xml").write_text("<permissions/>")
            bb = d / "bb"
            bb.write_text("""#!/bin/sh
case "$1" in
find) shift; exec find "$@" ;;
unzip) case "$3" in *NfcNci.apk) echo com.android.nfc ;; *MiRemote.apk) echo com.duokan.phone.remotecontroller ;; *PowerEffectManager.apk) echo com.vivo.pem ;; *Libra.apk) echo com.vivo.pie ;; *VivoDaemonService.apk) [ "$MANIFEST_OK" = 1 ] && echo "com.vivo.daemonService .cameraaction.server.CameraActionService" ;; *LiveWallpaperBox.apk) [ "$MANIFEST_OK" = 1 ] && echo "com.vivo.livewallpaper.box .wallpaper.KeyguardSlide" ;; esac ;;
chcon) exit 0 ;;
mount) if [ "$2" = --bind ]; then cp "$3" "$4"; else echo "hide:$7" >> "$CALLS"; fi ;;
*) exit 1 ;;
esac
""")
            bb.chmod(0o755)
            env = dict(os.environ, ONEOS_PROFILE=profile, ROOTFS=str(guest), STAGE=str(d / "stage"),
                       BB=str(bb), CALLS=str(d / "calls"), MANIFEST_OK=str(int(manifest_ok)),
                       ONEOS_A05_ABSENT_FEATURES=" ".join(sorted(BASE)) + " android.hardware.bad<xml")
            fake_farm = 'farm_dir() { touch "$1/$3"; }\n'
            output = subprocess.run(["sh", "-c", REAL_DIRS + "\n" + fake_farm + MASK],
                                    env=env, text=True, capture_output=True, check=True).stdout
            if profile == "f8u":
                self.assertFalse((perms / "oneos-a05-unavailable.xml").exists())
                self.assertEqual(output, "")
                return
            xml = ET.parse(perms / "oneos-a05-unavailable.xml")
            self.assertEqual({item.get("name") for item in xml.findall("unavailable-feature")}, BASE)
            overrides = {item.get("package"): item.find("component").attrib for item in xml.findall("component-override")}
            expected = {}
            if image == "originos7-pd2609ma" and manifest_ok:
                expected["com.vivo.daemonService"] = {"class": "com.vivo.daemonService.cameraaction.server.CameraActionService", "enabled": "false"}
                if static_wallpaper:
                    expected["com.vivo.livewallpaper.box"] = {"class": "com.vivo.livewallpaper.box.wallpaper.KeyguardSlide", "enabled": "false"}
                self.assertIn("preboot component XML verified", output)
            self.assertEqual(overrides, expected)
            self.assertTrue((daemon / "VivoDaemonService.apk").exists())
            self.assertTrue((video / "LiveWallpaperBox.apk").exists())
            self.assertIn("hid standalone unsupported NFC/IR package /system/priv-app/NfcNci", output)
            self.assertIn("hid standalone unsupported NFC/IR package /product/app/MiRemote", output)
            self.assertIn("masked crashing donor PowerEffectManager", output)
            self.assertIn("masked crashing Libra", output)
            self.assertNotIn("hid standalone unsupported NFC/IR package /system/priv-app/Camera", output)
            self.assertEqual((perms / "platform.xml").read_text(), "<permissions/>")
            self.assertEqual((camera / "Camera.apk").read_text(), "fixture")

    def test_start_syntax_and_nrt_limit(self):
        subprocess.run(["bash", "-n"], input=START, text=True, check=True)
        worker = START.split('while [ ! -f /data/oneos_nrt_stop ]', 1)[1].split("done' </dev/null >> /data/vivo_nrt.log", 1)[0]
        self.assertIn('ONEOS_GUEST_VIVO_NRT_ATTEMPTS:-30', worker)
        self.assertIn('ONEOS_GUEST_VIVO_NRT_RETRY:-1', worker)
        # Run the actual loop without touching /data or launching Android.
        loop = ('while [ ! -f /data/oneos_nrt_stop ]' + worker + 'done').replace(
            '/data/oneos_nrt_stop', '/nonexistent-oneos-test'
        ).replace('$ONEOS_BB setuidgid system /system/bin/vivonrtservice', 'echo ATTEMPT').replace(
            'sleep "${ONEOS_GUEST_VIVO_NRT_RETRY:-1}"', ':')
        out = subprocess.run(["sh", "-c", "n=0; " + loop], text=True,
            env=dict(os.environ, ONEOS_GUEST_VIVO_NRT_ATTEMPTS="3"), capture_output=True, check=True).stdout
        self.assertEqual(out.count("ATTEMPT"), 3)

    def test_originos_worker_namespace_and_scope(self):
        # Extract the exact child worker, with fake readlink/timeout/pm.
        worker = ORIGINOS_START.split("\"$BB\" sh -c '", 1)[1].split("\n            ' </dev/null", 1)[0]
        with tempfile.TemporaryDirectory() as d:
            image = Path(d) / "stock"
            image.mkdir()
            (image / "default.jpg").write_text("fixture")
            config = Path(d) / "policy.xml"
            config.write_text("com.vivo.daemonService.cameraaction.server.CameraActionService\ncom.vivo.livewallpaper.box.wallpaper.KeyguardSlide")
            worker = worker.replace("/system/etc/permissions/oneos-a05-unavailable.xml", str(config)).replace("/system/media/wallpaper/PD2609", str(image)).replace(
                '[ "$n" -lt 90 ]', '[ "$n" -lt 2 ]').replace('sleep 2', ':')
            fake = r"""
readlink() {
  case "$1" in /proc/self/ns/mnt) echo guest ;; /proc/1/ns/mnt) echo host ;; /proc/42/ns/mnt) echo "$SERVER_NS" ;; esac
}
cat() { case "$1" in /proc/42/comm) echo system_server ;; *) command cat "$@" ;; esac; }
timeout() {
  case "$*" in
    *"dumpsys --pid package"*) echo "${SERVICE_PID:-42}" ;;
    *"pm path"*) echo "package:/fixture.apk" ;;
    *"pm disable --user 0"*) echo "DISABLED ${!#}" ;;
    *"dumpsys wallpaper"*) echo "mWallpaperComponent=ImageWallpaper" ;;
  esac
}
"""
            # bash provides ${!#}; the production worker itself is POSIX sh.
            bb = Path(d) / "bb"
            bb.write_text('#!/bin/sh\nexec "$@"\n')
            bb.chmod(0o755)
            for ns, pid in (("guest", "42"), ("host", "42"), ("guest", "99"), ("guest", "not-a-pid")):
                result = subprocess.run(["bash", "-c", fake + worker], text=True,
                    env=dict(os.environ, SERVER_NS=ns, SERVICE_PID=pid, ONEOS_BB=str(bb)),
                    capture_output=True, check=True).stdout
                self.assertEqual(result.count("DISABLED"), 2 if ns == "guest" and pid == "42" else 0)
                if ns == "guest" and pid == "42":
                    self.assertIn("CameraActionService", result)
                    self.assertIn("KeyguardSlide", result)
                    self.assertNotIn("com.android.systemui", result)
            (image / "default.jpg").unlink()
            result = subprocess.run(["bash", "-c", fake + worker], text=True,
                env=dict(os.environ, SERVER_NS="guest", ONEOS_BB=str(bb)),
                capture_output=True, check=True).stdout
            self.assertEqual(result.count("DISABLED"), 1)
            self.assertIn("static wallpaper unavailable", result)
            self.assertNotIn("pm clear", ORIGINOS_START)
            self.assertNotIn("rm -", ORIGINOS_START)
            self.assertNotIn("pm uninstall", ORIGINOS_START)

    def test_no_destructive_package_uninstall(self):
        self.assertNotIn("pm uninstall --user 0", PATCH)
        self.assertIn('pm disable-user --user 0 "$p"', PATCH)
        self.assertIn('cat "$STAGE/guest_mntns"', PATCH)
        self.assertNotIn("com.coloros.onekeylockscreen", PATCH)

if __name__ == "__main__":
    unittest.main()
