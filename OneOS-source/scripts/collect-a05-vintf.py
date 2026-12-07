#!/usr/bin/env python3
"""Collect read-only VINTF inputs from an already authorized Galaxy A05."""

import argparse
import gzip
import json
import subprocess
import tempfile
from pathlib import Path

PROPERTIES = (
    "ro.product.model", "ro.product.vendor.model", "ro.product.device", "ro.board.platform",
    "ro.build.version.release", "ro.build.version.sdk", "ro.product.cpu.abilist",
    "ro.vendor.build.fingerprint", "ro.bootloader", "ro.product.first_api_level",
    "ro.board.first_api_level", "ro.boot.product.hardware.sku", "ro.boot.product.vendor.sku",
    "ro.boot.product.odm.sku",
)
SERVICE_CONTEXT_FILES = (
    "/system/etc/selinux/plat_service_contexts",
    "/system_ext/etc/selinux/system_ext_service_contexts",
    "/product/etc/selinux/product_service_contexts",
    "/vendor/etc/selinux/vendor_service_contexts",
    "/odm/etc/selinux/odm_service_contexts",
)
VOLD_SERVICES = {"gvld", "vold", "android.system.vold.IVold/default", "*"}


def vold_service_contexts(run):
    files_read = []
    entries = []
    for path in SERVICE_CONTEXT_FILES:
        result = run("exec-out", "cat", path)
        if result.returncode:
            continue
        files_read.append(path)
        for line in result.stdout.decode().splitlines():
            fields = line.split()
            if len(fields) >= 2 and fields[0] in VOLD_SERVICES:
                entries.append({"file": path, "service": fields[0], "context": fields[1]})
    return {"readable_files": files_read, "entries": entries}


def collect(adb, output):
    def run(*command):
        return subprocess.run([*adb, *command], capture_output=True, check=False)

    def read(*command):
        result = run("exec-out", *command)
        if result.returncode:
            raise RuntimeError(f"ADB read failed: {' '.join(command)}")
        return result.stdout

    properties = {key: read("getprop", key).decode().strip() for key in PROPERTIES}
    supported_models = {"SM-A055F", "SM-A055F/DS"}
    if not any(properties[key] in supported_models for key in ("ro.product.model", "ro.product.vendor.model")):
        raise ValueError("connected device does not identify as Galaxy A05 SM-A055F")
    if output.exists():
        raise FileExistsError(output)
    with tempfile.TemporaryDirectory(dir=output.parent) as scratch:
        stage = Path(scratch) / "host"
        stage.mkdir()
        sources = []
        for partition in ("vendor", "odm"):
            for relative in ("etc/vintf", "etc/manifest.xml", "manifest.xml", "compatibility_matrix.xml"):
                remote = f"/{partition}/{relative}"
                if run("shell", "test", "-e", remote).returncode:
                    continue
                local = stage / partition / relative
                local.parent.mkdir(parents=True, exist_ok=True)
                result = run("pull", remote, str(local))
                if result.returncode:
                    raise RuntimeError(f"ADB pull failed: {remote}")
                sources.append(remote)
        if not any(path.startswith("/vendor/") for path in sources):
            raise RuntimeError("could not read vendor VINTF declarations")
        kernel = read("uname", "-r").decode().strip()
        selinux = read("getenforce").decode().strip()
        services = run("exec-out", "service", "list")
        if services.returncode == 0:
            (stage / "aidl-services.txt").write_bytes(services.stdout)
        hidl = run("exec-out", "lshal", "--types=binderized", "--neat", "-i")
        if hidl.returncode == 0:
            (stage / "hidl-services.txt").write_bytes(hidl.stdout)
        config = run("exec-out", "cat", "/proc/config.gz")
        has_config = config.returncode == 0 and config.stdout.startswith(b"\x1f\x8b")
        if has_config:
            (stage / "kernel.config").write_bytes(gzip.decompress(config.stdout))
        (stage / "host-facts.json").write_text(json.dumps({
            "properties": properties,
            "kernel": kernel,
            "selinux": selinux,
            "vold_service_contexts": vold_service_contexts(run),
            "vintf_sources": sources,
            "kernel_config_collected": has_config,
            "aidl_services_collected": services.returncode == 0,
            "hidl_services_collected": hidl.returncode == 0,
        }, indent=2) + "\n", encoding="utf-8")
        stage.rename(output)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--adb", default="adb")
    parser.add_argument("--serial", help="select one already authorized device")
    args = parser.parse_args()
    adb = [args.adb, "-s", args.serial] if args.serial else [args.adb]
    try:
        collect(adb, args.output.resolve())
    except (OSError, ValueError, RuntimeError) as exc:
        parser.exit(1, f"Collection failed: {exc}\n")


if __name__ == "__main__":
    main()
