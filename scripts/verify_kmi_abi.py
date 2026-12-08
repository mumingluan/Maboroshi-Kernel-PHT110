#!/usr/bin/env python3
"""Verify candidate vmlinux KMI exports, MODVERSIONS CRCs, and BTF struct layouts against stock PHT110."""

import argparse
from collections import defaultdict
import json
from pathlib import Path
import struct
import sys

from elftools.elf.elffile import ELFFile

# Exported by stripped vendor_dlkm modules (mediatek-drm.ko, kpie.ko) rather than vmlinux.
VENDOR_MODULE_EXPORTS = {
    "mtk_drm_gateic_set_backlight",
    "kpie_other2core_notify_sched_wakeup",
}

CORE_KMI_STRUCTS = (
    "task_struct",
    "cred",
    "mm_struct",
    "vm_area_struct",
    "nsproxy",
    "css_set",
    "cgroup",
    "task_group",
    "user_struct",
    "sk_buff",
    "sock",
    "net_device",
    "net",
    "file",
    "inode",
    "super_block",
    "request_queue",
    "device",
    "page",
    "f2fs_super_block",
    "f2fs_inode",
    "f2fs_checkpoint",
    "f2fs_sb_info",
    "f2fs_inode_info",
    "f2fs_mount_info",
)


class Btf:
    def __init__(self, data: bytes):
        magic, ver, _, header, offset, length, strings, slen = struct.unpack_from("<HBBIIIII", data, 0)
        if (magic, ver) != (0xEB9F, 1):
            raise ValueError("unexpected BTF header")
        self.data = data
        self.strings = data[header + strings : header + strings + slen]
        self.records = []
        self.structs = defaultdict(list)
        pos, end = header + offset, header + offset + length
        fixed = {1: 4, 2: 0, 3: 12, 7: 0, 8: 0, 9: 0, 10: 0, 11: 0, 12: 0, 14: 4, 16: 0, 17: 4, 18: 0}
        variable = {4: 12, 5: 12, 6: 8, 13: 8, 15: 12, 19: 12}
        while pos < end:
            name, info, size = struct.unpack_from("<III", data, pos)
            kind, count = (info >> 24) & 31, info & 0xFFFF
            pos += 12
            tid = 1 + len(self.records)
            if kind == 4 and name and size > 0:
                self.structs[self.string(name)].append(tid)
            self.records.append((kind, name, size, pos, count, info >> 31))
            pos += variable[kind] * count if kind in variable else fixed[kind]
        if pos != end:
            raise ValueError("invalid BTF record boundary")

    def string(self, offset: int) -> str:
        return self.strings[offset : self.strings.index(0, offset)].decode("utf-8", "replace")

    def resolved(self, tid: int):
        while tid:
            rec = self.records[tid - 1]
            if rec[0] not in (8, 9, 10, 11, 18):
                return rec
            tid = rec[2]
        raise ValueError("unexpected void aggregate")

    def layout(self, tid: int):
        kind, _, size, pos, count, flag = self.resolved(tid)
        fields = {}
        for i in range(count):
            n, member, bits = struct.unpack_from("<III", self.data, pos + i * 12)
            offset = bits & 0xFFFFFF if flag else bits
            width = bits >> 24 if flag else 0
            if n:
                fields[self.string(n)] = (offset, width)
            else:
                inner = self.resolved(member)
                if inner[0] in (4, 5):
                    for key, (nested, w) in self.layout(member)[1].items():
                        fields[key] = (offset + nested, w)
        return size, fields

    def primary_struct(self, name: str):
        tids = self.structs.get(name, [])
        if not tids:
            return None
        best = max(tids, key=lambda t: (self.records[t - 1][4], self.records[t - 1][2]))
        return self.layout(best)


def load_symvers(path: Path) -> dict[str, int]:
    out = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        parts = line.split("\t")
        if len(parts) >= 3 and parts[2] == "vmlinux":
            out[parts[1]] = int(parts[0], 16)
    return out


def extract_vmlinux_btf(vmlinux_path: Path) -> bytes:
    with vmlinux_path.open("rb") as f:
        elf = ELFFile(f)
        sec = elf.get_section_by_name(".BTF")
        if sec is None:
            raise ValueError(f"{vmlinux_path} has no .BTF section")
        return sec.data()


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--required-imports", type=Path, required=True)
    ap.add_argument("--stock-btf", type=Path, required=True)
    ap.add_argument("--symvers", type=Path, required=True)
    ap.add_argument("--vmlinux", type=Path, required=True)
    args = ap.parse_args()

    required = json.loads(args.required_imports.read_text(encoding="utf-8"))
    candidate_syms = load_symvers(args.symvers)

    missing = []
    crc_mismatch = []
    checked = 0
    for sym, meta in sorted(required.items()):
        if sym in VENDOR_MODULE_EXPORTS:
            continue
        checked += 1
        want_crc = int(meta["crc"], 16)
        got_crc = candidate_syms.get(sym)
        if got_crc is None:
            missing.append((sym, meta["sample_users"]))
        elif got_crc != want_crc:
            crc_mismatch.append((sym, hex(want_crc), hex(got_crc), meta["sample_users"]))

    print(f"KMI symbol check: {checked} required vmlinux imports checked, "
          f"{len(missing)} missing, {len(crc_mismatch)} CRC mismatches")
    for sym, users in missing[:20]:
        print(f"  MISSING: {sym} (used by {users})")
    for sym, want, got, users in crc_mismatch[:30]:
        print(f"  CRC MISMATCH: {sym} stock={want} candidate={got} (used by {users})")

    stock_btf = Btf(args.stock_btf.read_bytes())
    cand_btf = Btf(extract_vmlinux_btf(args.vmlinux))

    btf_errors = []
    for sname in CORE_KMI_STRUCTS:
        s_lay = stock_btf.primary_struct(sname)
        c_lay = cand_btf.primary_struct(sname)
        if s_lay is None or c_lay is None:
            continue
        s_size, s_fields = s_lay
        c_size, c_fields = c_lay
        if s_size != c_size:
            btf_errors.append(f"{sname}: struct size changed {s_size} -> {c_size}")
        for fname, (s_off, s_w) in s_fields.items():
            if fname.startswith("android_kabi_reserved"):
                continue
            if fname not in c_fields:
                btf_errors.append(f"{sname}.{fname}: missing in candidate (was bit_off={s_off})")
            elif c_fields[fname] != (s_off, s_w):
                btf_errors.append(
                    f"{sname}.{fname}: bit offset/width drifted {(s_off, s_w)} -> {c_fields[fname]}"
                )

    print(f"BTF core struct layout check: {len(CORE_KMI_STRUCTS)} structs checked, {len(btf_errors)} layout drifts")
    for err in btf_errors[:40]:
        print(f"  LAYOUT DRIFT: {err}")

    if missing or crc_mismatch or btf_errors:
        return 1
    print("ALL KMI SYMBOL, MODVERSIONS CRC, AND BTF STRUCT OFFSET CHECKS PASSED.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
