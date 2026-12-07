#!/usr/bin/env python3
"""Offline guard tests; these are not a device boot test."""
import importlib.util
from pathlib import Path
import subprocess
import tempfile
import unittest
import zipfile

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location(
    "compat", ROOT / "oneos_repo_patches/apply_android15_16_17_compat.py"
)
COMPAT = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(COMPAT)


class OriginosConnectivityTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.host = self.root / "host"
        self.guest = self.root / "guest"
        self.stage = self.root / "stage"
        self.stage.mkdir()
        for mod in (self.host, self.guest):
            (mod / "etc/bpf").mkdir(parents=True)
            (mod / "etc/bpf/netd.o").write_bytes(b"synthetic BPF object")
        (self.guest / "javalib").mkdir()
        self.jar = self.guest / "javalib/service-connectivity.jar"
        self.make_jar(b"dex synthetic class")
        original = (ROOT / "OneOS-source/switcher/assets/guest_prepare.sh").read_text()
        patched = COMPAT.patch_guest_prepare(original)
        self.assertEqual(COMPAT.patch_guest_prepare(patched), patched)
        self.assertEqual(patched.count("ORIGINOS_A05_TETHERING=0"), 1)
        start = patched.index("originos_tethering_check() (")
        end = patched.index('case "$ONEOS_PROFILE" in', start)
        self.script = self.root / "check.sh"
        self.script.write_text(patched[start:end])
        subprocess.run(["sh", "-n", str(self.script)], check=True)

    def make_jar(self, data):
        with zipfile.ZipFile(self.jar, "w") as z:
            z.writestr("classes.dex", data)

    def check(self, expected):
        p = subprocess.run(
            ["sh", "-c", '. "$1"; BB=""; STAGE="$2"; originos_tethering_check "$3" "$4"',
             "sh", str(self.script), str(self.stage), str(self.host), str(self.guest)],
            capture_output=True, text=True,
        )
        self.assertEqual(p.returncode == 0, expected, p.stdout + p.stderr)
        self.assertEqual(list(self.stage.iterdir()), [])

    def test_match(self):
        self.check(True)

    def test_different_object(self):
        (self.guest / "etc/bpf/netd.o").write_bytes(b"different")
        self.check(False)

    def test_extra_object(self):
        (self.guest / "etc/bpf/extra.o").write_bytes(b"x")
        self.check(False)

    def test_callback_reference(self):
        self.make_jar(b"Landroid/net/NetworkPolicyManager$AllowedTransportsCallback;")
        self.check(False)

    def test_missing_jar(self):
        self.jar.unlink()
        self.check(False)

    def test_symlink(self):
        (self.guest / "etc/bpf/link").symlink_to("netd.o")
        self.check(False)


if __name__ == "__main__":
    unittest.main()
