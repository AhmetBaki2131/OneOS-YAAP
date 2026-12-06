#!/usr/bin/env python3
"""Audit a candidate system off-device and optionally build OneOS overlays."""

import argparse
import hashlib
import importlib.util
import json
import os
import re
import shutil
import struct
import subprocess
import xml.etree.ElementTree as ET
from pathlib import Path

GUEST = ("system", "system_ext", "product")
HOST = ("vendor", "odm")
AARCH64 = (2, 1, 183)
ARM = (1, 1, 40)


def aligned_size(value, block_size):
    return (value + block_size - 1) // block_size * block_size


def capacity(system_bytes, guest_data_bytes, available_bytes, block_size, overlay_bytes=0):
    required = sum(
        aligned_size(size, block_size)
        for size in (system_bytes, guest_data_bytes, overlay_bytes)
    )
    return {
        "system_bytes": system_bytes,
        "guest_data_bytes": guest_data_bytes,
        "overlay_bytes": overlay_bytes,
        "minimum_free_bytes": required,
        "available_bytes": available_bytes,
        "fits": required <= available_bytes,
    }


def ext4_geometry(path):
    with path.open("rb") as image:
        image.seek(1024)
        header = image.read(1024)
        size = os.fstat(image.fileno()).st_size
        if len(header) != 1024 or header[56:58] != b"\x53\xef":
            raise ValueError("expected a raw EXT filesystem image")
        incompat = struct.unpack_from("<I", header, 96)[0]
        if not incompat & 0x40:
            raise ValueError("expected an EXT4 image with extent support")
        log_block_size = struct.unpack_from("<I", header, 24)[0]
        if log_block_size > 6:
            raise ValueError("invalid EXT block size")
        block_size = 1024 << log_block_size
        blocks = struct.unpack_from("<I", header, 4)[0]
        if incompat & 0x80:
            blocks |= struct.unpack_from("<I", header, 336)[0] << 32
        filesystem_bytes = blocks * block_size
        if not blocks or filesystem_bytes > size:
            raise ValueError("invalid or truncated EXT filesystem")
        image.seek(0)
        digest = hashlib.file_digest(image, "sha256").hexdigest()
    return {"image_bytes": size, "filesystem_bytes": filesystem_bytes, "sha256": digest}


def files(root):
    for folder, subdirs, names in os.walk(root, followlinks=False):
        subdirs[:] = sorted(d for d in subdirs if not (Path(folder) / d).is_symlink())
        for name in sorted(names):
            path = Path(folder) / name
            if not path.is_symlink() and path.is_file():
                yield path


def elf_arch(path):
    with path.open("rb") as binary:
        header = binary.read(20)
    if header[:4] != b"\x7fELF":
        return None
    if len(header) != 20 or header[5] not in (1, 2):
        raise ValueError(f"invalid ELF header in {path}")
    return header[4], header[5], int.from_bytes(header[18:20], ("little", "big")[header[5] - 1])


def scan_elf(guest_roots, host_roots, readelf, find_cpu_features):
    libraries = set()
    records = []
    for name, root in (*guest_roots.items(), *host_roots.items()):
        for path in files(root):
            if name in HOST and not re.search(r"\.so(?:\.|$)", path.name):
                continue
            arch = elf_arch(path)
            if arch is None:
                continue
            dynamic = subprocess.run(
                [readelf, "-dW", str(path)], check=True, capture_output=True, text=True
            ).stdout
            soname = re.search(r"\(SONAME\).*?\[([^\]]+)\]", dynamic)
            libraries.add((arch, soname[1] if soname else path.name))
            if name not in GUEST:
                continue
            features = find_cpu_features(path) if arch == AARCH64 else []
            if features is None:
                raise ValueError(f"could not inspect ARM64 executable segments: {path}")
            records.append({
                "path": f"/{name}/{path.relative_to(root)}",
                "arch": "arm64" if arch == AARCH64 else "arm" if arch == ARM else str(arch),
                "feature_matches": sorted(features),
                "needed": re.findall(r"\(NEEDED\).*?\[([^\]]+)\]", dynamic),
                "arch_key": arch,
            })
    for record in records:
        arch = record.pop("arch_key")
        record["not_found_in_scanned_trees"] = [
            lib for lib in record["needed"] if (arch, lib) not in libraries
        ]
    return records


def isa_scanner(checkout):
    path = checkout / "tools/isa.py"
    spec = importlib.util.spec_from_file_location("mysticgsi_isa", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.find_cpu_features


def partition_roots(root, names, required):
    result = {}
    for name in names:
        path = root / name
        if path.is_dir() and not path.is_symlink():
            result[name] = path.resolve()
        elif name in required or path.is_symlink():
            raise ValueError(f"expected a real directory at {path}")
    return result


def system_identity(system):
    path = system / "build.prop"
    if path.is_symlink():
        raise ValueError(f"expected a real file at {path}")
    props = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        key, separator, value = line.strip().partition("=")
        if separator and not key.startswith("#"):
            props[key] = value
    return {
        "release": props.get("ro.build.version.release"),
        "sdk": props.get("ro.build.version.sdk"),
        "fingerprint": props.get("ro.system.build.fingerprint", props.get("ro.build.fingerprint")),
    }


def hal_inventory(roots):
    records = []
    for partition, root in roots.items():
        vintf_dir = root / "etc/vintf"
        if any(p.is_symlink() for p in (root / "etc", vintf_dir)):
            raise ValueError(f"expected a real directory at {vintf_dir}")
        for path in files(vintf_dir):
            if path.suffix != ".xml":
                continue
            doc = ET.parse(path).getroot()
            for hal in doc.findall("hal"):
                name = hal.findtext("name")
                if name:
                    records.append({
                        "source": f"/{partition}/{path.relative_to(root)}",
                        "schema": doc.tag,
                        "name": name,
                        "format": hal.get("format", "hidl"),
                        "versions": [node.text for node in hal.findall("version")],
                        "fqnames": [node.text for node in hal.findall("fqname")],
                        "interfaces": [
                            {"name": interface.findtext("name"),
                             "instances": [node.text for node in interface.findall("instance")],
                             "regex_instances": [
                                 node.text for node in interface.findall("regex-instance")
                             ]}
                            for interface in hal.findall("interface")
                        ],
                    })
    return records


def run_audit(args):
    guest = partition_roots(args.guest, GUEST, {"system"})
    host = partition_roots(args.host, HOST, {"vendor"})
    identity = system_identity(guest["system"])
    geometry = ext4_geometry(args.image)
    budget = capacity(geometry["image_bytes"], args.data_bytes, args.available_bytes,
                      args.allocation_block_size, args.overlay_bytes)
    records = scan_elf(guest, host, args.readelf, isa_scanner(args.mysticgsi))
    command = [args.checkvintf, "--check-compat"]
    for name, path in (guest | host).items():
        command += ["--dirmap", f"/{name}:{path}"]
    for prop in args.property:
        command += ["--property", prop]
    if args.kernel:
        command += ["--kernel", args.kernel]
    vintf = subprocess.run(command, capture_output=True, text=True)
    report = {
        "image": geometry,
        "guest_identity": identity,
        "host_kernel_input": args.kernel,
        "hal_declarations": hal_inventory(guest | host),
        "capacity": budget,
        "vintf": {"exit_code": vintf.returncode, "stdout": vintf.stdout, "stderr": vintf.stderr},
        "elf": records,
        "apex_archives_not_scanned": [
            f"/{name}/{path.relative_to(root)}"
            for name, root in guest.items()
            for path in files(root)
            if path.suffix in {".apex", ".capex"}
        ],
    }
    args.report.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    has_arm64 = any(row["arch"] == "arm64" for row in records)
    foreign_elf = any(row["arch"] not in {"arm", "arm64"} for row in records)
    if (
        not budget["fits"]
        or vintf.returncode
        or not has_arm64
        or foreign_elf
        or identity["sdk"] != "37"
        or identity["release"] != "17"
    ):
        return 1
    if args.build_overlays:
        if args.build_overlays.exists():
            raise ValueError("choose a fresh overlay output directory")
        script = Path(__file__).resolve().with_name("make-overlays.sh")
        subprocess.run(["sh", str(script), str(args.image.resolve()),
                        str(args.build_overlays.resolve())], check=True)
    return 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("image", "guest", "host", "mysticgsi", "report"):
        parser.add_argument(f"--{name}", required=True, type=Path)
    for name in ("available-bytes", "data-bytes", "allocation-block-size"):
        parser.add_argument(f"--{name}", required=True, type=int)
    parser.add_argument("--overlay-bytes", required=True, type=int)
    parser.add_argument("--kernel", help="checkvintf VERSION:CONFIG from the A05 host")
    parser.add_argument("--property", action="append", default=[], help="checkvintf host NAME=VALUE")
    parser.add_argument("--readelf", default=shutil.which("readelf") or "readelf")
    parser.add_argument("--checkvintf", default="checkvintf")
    parser.add_argument("--build-overlays", type=Path)
    args = parser.parse_args()
    if args.allocation_block_size <= 0 or min(args.available_bytes, args.data_bytes, args.overlay_bytes) < 0:
        parser.error("capacity sizes must be non-negative and block size must be positive")
    try:
        raise SystemExit(run_audit(args))
    except (OSError, ValueError, ET.ParseError, subprocess.CalledProcessError) as exc:
        parser.exit(2, f"Audit failed: {exc}\n")


if __name__ == "__main__":
    main()
