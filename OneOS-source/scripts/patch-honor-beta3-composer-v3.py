#!/usr/bin/env python3
"""Rebuild two EROFS clusters for the pinned HONOR Beta 3 A05 Composer3 V3 image."""

import argparse
import ctypes
import hashlib
import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

BASE = "829516647698a2f1fd5ce1e80950278f3c0fb1f694a22e23e0400faf9c6becd8"
SURFACEFLINGER = "78262f207261c9d610e45b0e94a2b8c7233db6824f0df4bd88781b8360afb0c7"
PATH = "--path=/system/bin/surfaceflinger"
# Only methods absent from Composer3 V3. Each entry has its own frame, and no
# direct branch from elsewhere enters the 64 bytes being replaced.
ENTRIES = {
    0x486F08: "getLuts",
    0x518434: "getMaxLayerPictureProfiles",
    0x518654: "startHdcpNegotiation",
    0x518C68: "getDisplayKnownVsyncSample",
}
# Return EX_UNSUPPORTED (8) before touching Binder or caller-owned outputs.
# NOP-fill the unreachable prefix to fit the original LZ4 cluster allocation.
RETURN_UNSUPPORTED = bytes.fromhex("00018052c0035fd6" + "1f2003d5" * 14)
EXTENTS = re.compile(r"^\s*\d+:\s*(\d+)\.\.\s*(\d+)\s*\|\s*\d+\s*:\s*(\d+)\.\.\s*(\d+)\s*\|", re.M)


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def repack(image, output, dump, fsck):
    if output.exists():
        raise FileExistsError(output)
    if digest(image) != BASE:
        raise ValueError("expected the pinned combined HONOR EROFS")
    elf = subprocess.check_output([dump, "--cat", PATH, image])
    if hashlib.sha256(elf).hexdigest() != SURFACEFLINGER:
        raise ValueError("unexpected SurfaceFlinger SHA-256")
    patched = bytearray(elf)
    for offset in ENTRIES:
        patched[offset:offset + len(RETURN_UNSUPPORTED)] = RETURN_UNSUPPORTED
    layout = subprocess.check_output([dump, "-e", PATH, image], text=True)

    lz4 = ctypes.CDLL("liblz4.so.1")
    changes = []
    covered = set()
    with image.open("rb") as stream:
        for match in EXTENTS.finditer(layout):
            start, end, physical, physical_end = map(int, match.groups())
            entries = {offset for offset in ENTRIES if start <= offset < end}
            if not entries:
                continue
            if max(entries) + len(RETURN_UNSUPPORTED) > end or physical_end - physical != 4096:
                raise ValueError("unexpected EROFS extent geometry")
            stream.seek(physical)
            original = stream.read(4096).lstrip(b"\0")
            decoded = ctypes.create_string_buffer(end - start)
            size = lz4.LZ4_decompress_safe(original, decoded, len(original), len(decoded))
            if size != len(decoded) or decoded.raw != elf[start:end]:
                raise ValueError("extent does not decode to the pinned input")
            compressed = ctypes.create_string_buffer(4096)
            size = lz4.LZ4_compress_HC(bytes(patched[start:end]), compressed, end - start, 4096, 12)
            if not 0 < size <= 4096 or compressed.raw[0] == 0:
                raise ValueError("patched extent does not fit the existing allocation")
            changes.append((physical, compressed.raw[:size].rjust(4096, b"\0")))
            covered.update(entries)
    if covered != ENTRIES.keys() or len(changes) != 2 or len(dict(changes)) != 2:
        raise ValueError("expected four method entries in two distinct clusters")

    with tempfile.TemporaryDirectory(dir=output.parent) as directory:
        rebuilt = Path(directory) / "rebuilt.erofs"
        shutil.copyfile(image, rebuilt)
        with rebuilt.open("r+b") as stream:
            for offset, cluster in changes:
                stream.seek(offset)
                stream.write(cluster)
        subprocess.run([fsck, "--extract", rebuilt], check=True)
        if subprocess.check_output([dump, "--cat", PATH, rebuilt]) != patched:
            raise ValueError("rebuilt SurfaceFlinger differs from the expected binary")
        for offset, name in ENTRIES.items():
            print(f"{offset:#x} {name}: EX_UNSUPPORTED")
        print(f"SurfaceFlinger SHA-256 {hashlib.sha256(patched).hexdigest()}")
        print(f"EROFS {rebuilt.stat().st_size} bytes SHA-256 {digest(rebuilt)}")
        os.link(rebuilt, output)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("image", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--dump", default="dump.erofs")
    parser.add_argument("--fsck", default="fsck.erofs")
    args = parser.parse_args()
    try:
        repack(args.image, args.output, args.dump, args.fsck)
    except (OSError, ValueError, subprocess.CalledProcessError) as exc:
        parser.exit(1, f"Composer3 V3 build failed: {exc}\n")


if __name__ == "__main__":
    main()
