#!/usr/bin/env python3
"""Verify that every external .ko module resolves all __versions symbol CRCs against Pass 1 vmlinux + sibling modules."""

import argparse
from pathlib import Path
import struct
import sys

from elftools.elf.elffile import ELFFile


def load_symvers(path: Path) -> dict[str, int]:
    syms = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        parts = line.split("\t")
        if len(parts) >= 3:
            syms[parts[1]] = int(parts[0], 16)
    return syms


def read_ko_versions(ko_path: Path) -> list[tuple[str, int]]:
    out = []
    with ko_path.open("rb") as f:
        elf = ELFFile(f)
        sec = elf.get_section_by_name("__versions")
        if sec is None:
            raise ValueError(f"{ko_path.name} missing __versions section")
        data = sec.data()
        for off in range(0, len(data), 64):
            chunk = data[off : off + 64]
            if len(chunk) < 64:
                break
            (crc,) = struct.unpack_from("<Q", chunk, 0)
            raw_name = chunk[8:]
            nul = raw_name.find(0)
            name = raw_name[:nul].decode("utf-8") if nul >= 0 else raw_name.decode("utf-8")
            if name:
                out.append((name, crc & 0xFFFFFFFF))
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--vmlinux-symvers", type=Path, required=True, help="Pass 1 /build/out/Module.symvers")
    ap.add_argument("--extra-symvers", type=Path, action="append", default=[], help="Pass 2 Module.symvers for sibling .ko exports")
    ap.add_argument("--modules-dir", type=Path, required=True, help="Directory containing packaged .ko files")
    args = ap.parse_args()

    vmlinux_syms = {}
    for line in args.vmlinux_symvers.read_text(encoding="utf-8").splitlines():
        parts = line.split("\t")
        if len(parts) >= 3 and parts[2] == "vmlinux":
            vmlinux_syms[parts[1]] = int(parts[0], 16)

    sibling_syms = {}
    for p in args.extra_symvers:
        for line in p.read_text(encoding="utf-8").splitlines():
            parts = line.split("\t")
            if len(parts) >= 3 and parts[2] != "vmlinux":
                sibling_syms[parts[1]] = int(parts[0], 16)

    kos = sorted(args.modules_dir.rglob("*.ko"))
    if not kos:
        raise ValueError(f"no .ko files found under {args.modules_dir}")

    errors = []
    total_refs = 0
    for ko in kos:
        for name, crc in read_ko_versions(ko):
            total_refs += 1
            if name in vmlinux_syms:
                if vmlinux_syms[name] != crc:
                    errors.append(f"{ko.name}: vmlinux symbol {name} CRC 0x{crc:08x} != Pass 1 0x{vmlinux_syms[name]:08x}")
            elif name in sibling_syms:
                if sibling_syms[name] != crc:
                    errors.append(f"{ko.name}: sibling symbol {name} CRC 0x{crc:08x} != 0x{sibling_syms[name]:08x}")
            else:
                errors.append(f"{ko.name}: unresolved symbol {name} (0x{crc:08x})")

    print(f"External module ABI check: {len(kos)} .ko modules, {total_refs} versioned symbol refs, {len(errors)} errors")
    for err in errors[:30]:
        print(f"  ERROR: {err}")
    if errors:
        return 1
    print("ALL EXTERNAL .KO MODULE SYMBOLS AND CRCS MATCH PASS 1 VMLINUX.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
