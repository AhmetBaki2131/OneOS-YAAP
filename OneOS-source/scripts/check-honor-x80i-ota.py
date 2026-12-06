#!/usr/bin/env python3
"""Check a locally obtained X80i Android 17 OTA before extracting it."""

import argparse
import hashlib
import hmac
import re
import struct
import zipfile
from pathlib import Path


def metadata_fields(raw):
    fields = {}
    for line in raw.decode("utf-8").splitlines():
        key, sep, value = line.partition("=")
        if not sep or not key or key in fields:
            raise ValueError("invalid or duplicate OTA metadata field")
        fields[key] = value
    return fields


def check_ota(path, expected_sha256):
    with path.open("rb") as source:
        digest = hashlib.file_digest(source, "sha256").hexdigest()
        if not hmac.compare_digest(digest, expected_sha256):
            raise ValueError("archive SHA-256 differs from the trusted digest")
        source.seek(0)
        with zipfile.ZipFile(source) as archive:
            entries = archive.namelist()
            for name in ("META-INF/com/android/metadata", "payload.bin"):
                if entries.count(name) != 1:
                    raise ValueError(f"expected one {name} entry")
            with archive.open("META-INF/com/android/metadata") as metadata:
                raw = metadata.read(65537)
                if len(raw) > 65536:
                    raise ValueError("OTA metadata exceeds 64 KiB")
            fields = metadata_fields(raw)
            if fields.get("ota-type") != "AB":
                raise ValueError("expected an A/B OTA")
            if fields.keys() & {"pre-build", "pre-build-incremental"}:
                raise ValueError("OTA metadata requires a source build")
            if fields.get("post-sdk-level") != "37":
                raise ValueError("OTA metadata does not declare SDK 37")
            post_build = fields.get("post-build", "")
            for fingerprint in post_build.split("|"):
                identity, sep, build = fingerprint.partition(":")
                if (
                    not sep
                    or identity.lower().split("/")[:2] != ["honor", "lna-an00"]
                    or build.split("/", 1)[0] != "17"
                ):
                    raise ValueError("post-build does not identify HONOR LNA-AN00 / Android 17")
            with archive.open("payload.bin") as payload:
                magic, version, manifest_size, signatures_size = struct.unpack(
                    ">4sQQI", payload.read(24)
                )
                if (
                    magic != b"CrAU"
                    or version != 2
                    or manifest_size == 0
                    or 24 + manifest_size + signatures_size > archive.getinfo("payload.bin").file_size
                ):
                    raise ValueError("invalid A/B payload header")
        print(f"Archive SHA-256: {digest}")
        print(f"Archive bytes: {source.seek(0, 2)}")
        print(f"OTA post-build: {post_build}")
        print(f"OTA post-build-incremental: {fields.get('post-build-incremental', '')}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("ota", type=Path)
    parser.add_argument("--sha256", required=True, help="digest from a trusted source")
    args = parser.parse_args()
    if not re.fullmatch(r"[a-fA-F0-9]{64}", args.sha256):
        parser.error("--sha256 must contain 64 hexadecimal digits")
    try:
        check_ota(args.ota, args.sha256.lower())
    except (OSError, ValueError, RuntimeError, zipfile.BadZipFile, struct.error) as exc:
        parser.exit(1, f"OTA check failed: {exc}\n")


if __name__ == "__main__":
    main()
