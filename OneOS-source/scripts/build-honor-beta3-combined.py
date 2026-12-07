#!/usr/bin/env python3
"""Assemble the pinned HONOR Beta 3 partitions into a local EROFS candidate."""

import argparse
import hashlib
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

SOURCES = {
    "system": ("bkq-n49-beta3-system.img", "5f2063fe3eab591ebde8544041d299684d56ed5ef13ac0953f87d4cb90099e35"),
    "system_ext": ("bkq-n49-beta3-a05-system_ext-v1.erofs", "15a0fc7688852a94bf8dda7124ec54e8c4ef4dc5bc6167e85d8678cce7346be0"),
    "product": ("bkq-n49-beta3-product.img", "6e035d01dc4fea4c8ca53562eed0fe3929b50330eff1bfc8c8be69257372ae37"),
}
PATCH = "78262f207261c9d610e45b0e94a2b8c7233db6824f0df4bd88781b8360afb0c7"
ORIGINAL = "77e7608a29d6dca803669b92b21b275557dfbf8f0e3bcef7eeb37712d08f057d"


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def check(path, expected):
    if digest(path) != expected:
        raise ValueError(f"SHA-256 does not match the pinned build: {path}")


def merge_metadata(work, suffix):
    table = {}
    for partition, (filename, _) in SOURCES.items():
        stem = Path(filename).stem
        mount = "" if partition == "system" else partition
        for line in (work / "config" / f"{stem}_{suffix}").read_text().splitlines():
            fields = line.split(maxsplit=1)
            if len(fields) != 2:
                continue
            path, metadata = fields
            leading = path.startswith("/")
            path = path.lstrip("/")
            if not path and mount:
                continue
            root, _, tail = path.partition("/")
            if root and root != stem:
                raise ValueError(f"unexpected EROFS metadata path: {path}")
            target = "/".join(filter(None, (mount, tail)))
            if target.split("/")[0] in {"vendor", "odm"} and "/" in target:
                continue
            table[("/" if leading or not target else "") + target] = metadata
    destination = work / suffix
    destination.write_text("".join(f"{path} {value}\n" for path, value in table.items()))
    return destination


def build(inputs, surfaceflinger, output, tools, work_dir):
    if output.exists():
        raise FileExistsError(output)
    for filename, expected in SOURCES.values():
        check(inputs / filename, expected)
    check(surfaceflinger, PATCH)
    extract = tools / "extract.erofs"
    with (tempfile.TemporaryDirectory(dir=work_dir) as directory,
          tempfile.TemporaryDirectory(dir=output.parent) as output_temp):
        work = Path(directory)
        for filename, _ in SOURCES.values():
            subprocess.run([extract, "-s", "-x", "-i", inputs / filename, "-o", work],
                           stdout=subprocess.DEVNULL, check=True)
        tree = work / Path(SOURCES["system"][0]).stem
        for partition in ("system_ext", "product"):
            mount = tree / partition
            mount.rmdir()
            (work / Path(SOURCES[partition][0]).stem).rename(mount)
        for partition in ("odm", "vendor"):
            mount = tree / partition
            for entry in mount.iterdir():
                if not entry.is_symlink():
                    raise ValueError(f"unexpected donor hardware file: {entry}")
                entry.unlink()
        target = tree / "system/bin/surfaceflinger"
        check(target, ORIGINAL)
        shutil.copyfile(surfaceflinger, target)
        users = merge_metadata(work, "fs_config")
        contexts = merge_metadata(work, "file_contexts")
        image = Path(output_temp) / "candidate.erofs"
        subprocess.run([tools / "mkfs.erofs", "--quiet", "-b4096", "-zlz4hc", "-T0",
                        f"--fs-config-file={users}", f"--file-contexts={contexts}", image, tree],
                       stdout=subprocess.DEVNULL, check=True)
        verification = work / "verify"
        verification.mkdir()
        subprocess.run([extract, "-s", "-i", image, "-X", "/system/bin/surfaceflinger",
                        "-o", verification], stdout=subprocess.DEVNULL, check=True)
        check(verification / "candidate/system/bin/surfaceflinger", PATCH)
        listing = subprocess.run([extract, "-i", image, "-p"], capture_output=True,
                                 text=True, check=True).stdout
        for path in ("/system/build.prop", "/system_ext/etc/build.prop", "/product/etc/build.prop"):
            if f"fsConfig=[{path} " not in listing:
                raise ValueError(f"missing merged path: {path}")
        if any(marker in listing for marker in ("pre_shaders_cache_opengles_qcom", "pre_shaders_cache_vulkan_qcom",
                                                "fsConfig=[/vendor/", "fsConfig=[/odm/")):
            raise ValueError("rebuilt image contains excluded donor paths")
        os.link(image, output)
    print(f"{output.stat().st_size} bytes, SHA-256 {digest(output)}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("inputs", "surfaceflinger", "output", "tools"):
        parser.add_argument(f"--{name}", type=Path, required=True)
    parser.add_argument("--work-dir", type=Path, help="separate volume for the extracted tree")
    args = parser.parse_args()
    try:
        build(args.inputs.resolve(), args.surfaceflinger.resolve(),
              args.output.resolve(), args.tools.resolve(), args.work_dir)
    except (OSError, ValueError, subprocess.CalledProcessError) as exc:
        parser.exit(1, f"Combined build failed: {exc}\n")


if __name__ == "__main__":
    main()
