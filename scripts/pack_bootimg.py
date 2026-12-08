#!/usr/bin/env python3
"""Pack an arm64 Linux Image into an OPPO Find N3 Flip (PHT110) Boot Header v4 boot.img with AVB footer."""

import argparse
from pathlib import Path
import struct
import subprocess
import sys

BOOT_MAGIC = b"ANDROID!"
PAGE_SIZE = 4096
PARTITION_SIZE = 67_108_864  # 64 MiB boot_a / boot_b on PHT110
DEFAULT_OS_VERSION = 0x1A0001AB  # Android 13.0.0, security patch 2026-11
BOOT_HEADER_V4_SIZE = 1584
LZ4_LEGACY_MAGIC = bytes.fromhex("02214c18")


def align_up(n: int, page: int = PAGE_SIZE) -> int:
    return (n + page - 1) // page * page


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--stock-boot", type=Path, default=None, help="Optional reference stock PHT110 boot.img")
    ap.add_argument("--image", type=Path, required=True, help="Uncompressed arm64 Image")
    ap.add_argument("--out-lz4", type=Path, required=True, help="Output legacy LZ4 kernel path")
    ap.add_argument("--out-boot", type=Path, required=True, help="Output 64 MiB boot.img path")
    ap.add_argument("--lz4-bin", default="lz4", help="lz4 binary supporting -l legacy framing")
    ap.add_argument("--avbtool", default="avbtool", help="AOSP avbtool path")
    args = ap.parse_args()

    if args.stock_boot and args.stock_boot.is_file():
        stock = args.stock_boot.read_bytes()
        if stock[:8] != BOOT_MAGIC:
            raise ValueError("stock boot.img missing ANDROID! magic")
        _, _, os_version, header_size = struct.unpack_from("<IIII", stock, 8)
        (header_version,) = struct.unpack_from("<I", stock, 40)
        if header_version != 4 or header_size < BOOT_HEADER_V4_SIZE:
            raise ValueError(f"unexpected boot header v{header_version} (size={header_size})")
        header = bytearray(stock[:header_size])
    else:
        os_version = DEFAULT_OS_VERSION
        header_size = BOOT_HEADER_V4_SIZE
        header_version = 4
        header = bytearray(header_size)
        header[:8] = BOOT_MAGIC
        struct.pack_into("<II", header, 16, os_version, header_size)
        struct.pack_into("<I", header, 40, header_version)

    args.out_lz4.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        [args.lz4_bin, "-f", "-l", "-12", "--favor-decSpeed", str(args.image), str(args.out_lz4)],
        check=True,
    )
    kernel_lz4 = args.out_lz4.read_bytes()
    if kernel_lz4[:4] != LZ4_LEGACY_MAGIC:
        raise ValueError(f"unexpected LZ4 magic {kernel_lz4[:4].hex()}, expected {LZ4_LEGACY_MAGIC.hex()}")

    struct.pack_into("<II", header, 8, len(kernel_lz4), 0)  # kernel_size, ramdisk_size=0
    struct.pack_into("<I", header, 1580, 0)  # v4 signature_size=0

    raw_img = bytearray()
    raw_img.extend(header)
    raw_img.extend(b"\x00" * (align_up(len(raw_img)) - len(raw_img)))
    raw_img.extend(kernel_lz4)
    raw_img.extend(b"\x00" * (align_up(len(raw_img)) - len(raw_img)))

    args.out_boot.parent.mkdir(parents=True, exist_ok=True)
    args.out_boot.write_bytes(raw_img)

    subprocess.run(
        [
            args.avbtool,
            "add_hash_footer",
            "--image",
            str(args.out_boot),
            "--partition_name",
            "boot",
            "--partition_size",
            str(PARTITION_SIZE),
            "--algorithm",
            "NONE",
            "--prop",
            "com.android.build.boot.os_version:13",
            "--prop",
            "com.android.build.boot.fingerprint:alps/hal_mgvi_64_armv82/mgvi_64_armv82:13/TP1A.220905.001/1793691911545:user/release-keys",
            "--prop",
            "com.android.build.boot.security_patch:2026-11-01",
        ],
        check=True,
    )

    final_size = args.out_boot.stat().st_size
    if final_size != PARTITION_SIZE:
        raise ValueError(f"packed boot.img size {final_size} != {PARTITION_SIZE}")

    print(
        f"Packed {args.out_boot} ({final_size} bytes): Boot v{header_version}, "
        f"os_version=0x{os_version:08x}, Image.lz4={len(kernel_lz4)} bytes"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
