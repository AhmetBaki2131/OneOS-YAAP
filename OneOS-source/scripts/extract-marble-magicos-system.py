#!/usr/bin/env python3
"""Extract the raw EXT4 system_a from the MagicOS marble distribution for offline analysis."""

import argparse
import hashlib
import io
import os
import re
import shutil
import sys
import tempfile
import zipfile
from pathlib import Path

METADATA_BYTES = 1024 * 1024
BLOCK_BYTES = 1024 * 1024
SUPER_ENTRY = "images/super.img"


def extract(archive_path, destination, expected_sha256, read_lp_metadata):
    with archive_path.open("rb") as archive_file:
        sha256 = hashlib.file_digest(archive_file, "sha256").hexdigest()
        if expected_sha256 and sha256 != expected_sha256:
            raise ValueError("archive SHA-256 mismatch")
        print(f"Archive bytes: {os.fstat(archive_file.fileno()).st_size}")
        print(f"Archive SHA-256: {sha256}")
        archive_file.seek(0)
        with zipfile.ZipFile(archive_file) as archive:
            if archive.namelist().count(SUPER_ENTRY) != 1:
                raise ValueError(f"expected exactly one {SUPER_ENTRY}")
            info = archive.getinfo(SUPER_ENTRY)
            with archive.open(info) as source:
                partitions = read_lp_metadata(io.BytesIO(source.read(METADATA_BYTES)))
                if not partitions or "system_a" not in partitions:
                    raise ValueError("valid LP metadata with system_a is required")
                part = partitions["system_a"]
                if len(part.extents) != 1:
                    raise ValueError("expected one contiguous system_a extent")
                extent = part.extents[0]
                if (
                    extent.target_type != 0
                    or extent.target_source != 0
                    or extent.file_offset < METADATA_BYTES
                    or extent.num_bytes < 2048
                    or extent.file_offset + extent.num_bytes > info.file_size
                ):
                    raise ValueError("system_a extent is outside the supported raw super layout")
                if shutil.disk_usage(destination.parent).free < extent.num_bytes:
                    raise OSError(f"system_a requires {extent.num_bytes} bytes of free disk")
                source.seek(extent.file_offset)
                header = source.read(2048)
                if len(header) != 2048 or header[1080:1082] != b"\x53\xef":
                    raise ValueError("system_a does not have an EXT4 superblock")
                with tempfile.TemporaryDirectory(dir=destination.parent) as scratch:
                    staged = Path(scratch) / "system_a.ext4"
                    image_hash = hashlib.sha256(header)
                    with staged.open("wb") as output:
                        output.write(header)
                        remaining = extent.num_bytes - len(header)
                        while remaining:
                            block = source.read(min(BLOCK_BYTES, remaining))
                            if not block:
                                raise ValueError("truncated system_a")
                            output.write(block)
                            image_hash.update(block)
                            remaining -= len(block)
                    # Reading the rest of the ZIP member verifies its CRC.
                    while source.read(BLOCK_BYTES):
                        pass
                    os.link(staged, destination)
                print(f"System bytes: {extent.num_bytes}")
                print(f"System SHA-256: {image_hash.hexdigest()}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("destination", type=Path)
    parser.add_argument("--mysticgsi", required=True, type=Path)
    parser.add_argument("--sha256", help="compare against a separately obtained archive SHA-256")
    args = parser.parse_args()
    if args.sha256 and not re.fullmatch(r"[a-fA-F0-9]{64}", args.sha256):
        parser.error("--sha256 must contain 64 hexadecimal digits")
    sys.path.insert(0, str(args.mysticgsi.resolve()))
    try:
        from tools.extractor.formats.super import read_lp_metadata

        extract(args.archive, args.destination, (args.sha256 or "").lower(), read_lp_metadata)
    except (ImportError, OSError, ValueError, zipfile.BadZipFile) as exc:
        parser.exit(1, f"Extraction failed: {exc}\n")


if __name__ == "__main__":
    main()
