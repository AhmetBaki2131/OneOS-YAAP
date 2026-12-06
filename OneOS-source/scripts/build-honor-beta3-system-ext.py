#!/usr/bin/env python3
"""Build a local EROFS system_ext candidate without Qualcomm shader caches."""

import argparse
import hashlib
import os
import re
import subprocess
import tempfile
import uuid
from pathlib import Path

SOURCE_SHA256 = "beb491eac13d74c3056b1570369c75d571379dbe387f361d46e7cfe61ea2041c"
CACHES = {
    "etc/SystemUI/com.android.skia.pre_shaders_cache_opengles_qcom",
    "etc/SystemUI/com.android.skia.pre_shaders_cache_vulkan_qcom",
}


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def run(command):
    result = subprocess.run(command, capture_output=True, text=True)
    if result.returncode:
        raise RuntimeError(f"{command[0]} failed: {result.stderr[-2800:]}")
    return result.stdout


def inventory(extractor, image):
    output = run([extractor, "-i", image, "-p"])
    entries = {}
    for line in output.splitlines():
        match = re.fullmatch(r"Extract: type=(\w+) dataLayout=\w+ fsConfig=\[(/.*?)\](.*)", line)
        if match:
            kind, config, attributes = match.groups()
            path = config.rsplit(" ", 3)[0].lstrip("/")
            entries[path] = kind, config, attributes
    if not entries:
        raise ValueError("EROFS extractor returned no file inventory")
    return entries


def content(root, entries):
    result = {}
    for name, (kind, _, _) in entries.items():
        path = root / name
        if kind == "LINK":
            result[name] = os.readlink(path)
        elif kind == "FILE":
            result[name] = digest(path)
    return result


def build(source, output, tools):
    if digest(source) != SOURCE_SHA256:
        raise ValueError("source partition SHA-256 mismatch")
    if output.exists():
        raise FileExistsError(output)
    extractor = tools / "extract.erofs"
    mkfs = tools / "mkfs.erofs"
    original = inventory(extractor, source)
    if not CACHES <= original.keys():
        raise ValueError("expected both Qualcomm cache files")
    expected = {path: entry for path, entry in original.items() if path not in CACHES}
    with tempfile.TemporaryDirectory(dir=output.parent) as directory:
        work = Path(directory)
        src = work / "src"
        src.mkdir()
        run([extractor, "-s", "-x", "-i", source, "-o", src])
        name = source.stem
        tree = src / name
        for cache in CACHES:
            (tree / cache).unlink()
        # Translate extract.erofs's synthetic root name to the guest mount point.
        fs_config = work / "fs_config"
        contexts = work / "file_contexts"
        for suffix, destination, prefix in (
            ("fs_config", fs_config, ""),
            ("file_contexts", contexts, "/"),
        ):
            text = (src / "config" / f"{name}_{suffix}").read_text()
            destination.write_text(re.sub(
                rf"^{prefix}{re.escape(name)}(?=/|\s)", f"{prefix}system_ext", text,
                flags=re.MULTILINE,
            ))
        image = work / "system_ext.img"
        image_uuid = uuid.uuid5(uuid.NAMESPACE_OID, SOURCE_SHA256 + ":a05-shaders-v1")
        run([mkfs, "--quiet", "-b4096", "-zlz4hc", "-T0", f"-U{image_uuid}", "--mount-point=/system_ext",
             f"--fs-config-file={fs_config}", f"--file-contexts={contexts}", image, tree])
        actual = inventory(extractor, image)
        if actual != expected:
            raise ValueError("rebuilt filesystem entries, permissions or security labels differ")
        roundtrip = work / "roundtrip"
        roundtrip.mkdir()
        run([extractor, "-s", "-x", "-i", image, "-o", roundtrip])
        if content(tree, expected) != content(roundtrip / image.stem, actual):
            raise ValueError("rebuilt file content or symlink targets differ")
        os.link(image, output)
    print(f"{output}: {output.stat().st_size} bytes, SHA-256 {digest(output)}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--tools", required=True, type=Path, help="directory with MysticGSI EROFS tools")
    args = parser.parse_args()
    try:
        build(args.source.resolve(), args.output.resolve(), args.tools.resolve())
    except (OSError, RuntimeError, ValueError) as exc:
        parser.exit(1, f"Build failed: {exc}\n")


if __name__ == "__main__":
    main()
