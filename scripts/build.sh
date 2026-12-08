#!/usr/bin/env bash
# Reproducible build script for PHT110 (OPPO Find N3 Flip / MT6985) 5.15.197 GKI kernel + external USB wireless/BT modules.
# Run inside the Linux build environment (/build = ext4 build volume, /work = D:\pht110-kernel).
set -euo pipefail

BUILD_ROOT="${BUILD_ROOT:-/build}"
WORK_ROOT="${WORK_ROOT:-/work}"
JOBS="${JOBS:-$(nproc)}"
export PATH="${BUILD_ROOT}/clang-r450784e/bin:${BUILD_ROOT}/kernel-build-tools/linux-x86/bin:${PATH}"

KERNEL_SRC="${BUILD_ROOT}/common"
KSU_SRC="${BUILD_ROOT}/KernelSU"
OUT_MAIN="${BUILD_ROOT}/out"
OUT_WIFI="${BUILD_ROOT}/out-usb-wifi"
DIST_DIR="${WORK_ROOT}/out"

echo "[1/6] Applying zero-drift KABI patch, OPLUS F2FS on-disk compat patch, and KernelSU link..."
git -C "${KERNEL_SRC}" checkout -- .
git -C "${KERNEL_SRC}" clean -fd fs/f2fs
rm -f "${KERNEL_SRC}/drivers/kernelsu" "${KERNEL_SRC}/.scmversion"
git -C "${KERNEL_SRC}" apply "${WORK_ROOT}/patches/0001-kabi-docker-systemd-nftables.patch"
git -C "${KERNEL_SRC}" apply "${WORK_ROOT}/patches/0002-oplus-f2fs-on-disk-compat.patch"
ln -s "${KSU_SRC}/kernel" "${KERNEL_SRC}/drivers/kernelsu"
printf "" > "${KERNEL_SRC}/.scmversion"

echo "[2/6] Configuring and building Pass 1 GKI kernel (Image + vmlinux + USB BT .ko)..."
mkdir -p "${OUT_MAIN}"
(
    cd "${KERNEL_SRC}"
    ARCH=arm64 LLVM=1 LLVM_IAS=1 ./scripts/kconfig/merge_config.sh -m -O "${OUT_MAIN}" \
        "${KERNEL_SRC}/arch/arm64/configs/gki_defconfig" \
        "${WORK_ROOT}/configs/pht110_server_docker_ksu.fragment"
)
make -C "${KERNEL_SRC}" O="${OUT_MAIN}" ARCH=arm64 LLVM=1 LLVM_IAS=1 CROSS_COMPILE=aarch64-linux-gnu- olddefconfig
make -C "${KERNEL_SRC}" O="${OUT_MAIN}" ARCH=arm64 LLVM=1 LLVM_IAS=1 CROSS_COMPILE=aarch64-linux-gnu- -j"${JOBS}" headers_install
make -C "${KERNEL_SRC}" O="${OUT_MAIN}" ARCH=arm64 LLVM=1 LLVM_IAS=1 CROSS_COMPILE=aarch64-linux-gnu- -j"${JOBS}" Image modules

echo "[3/6] Verifying KMI exports, MODVERSIONS CRCs, and BTF struct layouts against stock PHT110..."
python3 "${WORK_ROOT}/scripts/verify_kmi_abi.py" \
    --required-imports "${WORK_ROOT}/reference/vmlinux_required_imports.json" \
    --stock-btf "${WORK_ROOT}/reference/stock_vmlinux.btf" \
    --symvers "${OUT_MAIN}/Module.symvers" \
    --vmlinux "${OUT_MAIN}/vmlinux"

echo "[4/6] Packing Boot Header v4 boot.img with AVB hash footer..."
mkdir -p "${DIST_DIR}"
cp -f "${OUT_MAIN}/arch/arm64/boot/Image" "${DIST_DIR}/Image"
python3 "${WORK_ROOT}/scripts/pack_bootimg.py" \
    --stock-boot "${WORK_ROOT}/reference/stock_boot.img" \
    --image "${DIST_DIR}/Image" \
    --out-lz4 "${DIST_DIR}/Image.lz4" \
    --out-boot "${DIST_DIR}/boot-pht110-5.15.197-maboroshi.img" \
    --lz4-bin lz4 \
    --avbtool "${BUILD_ROOT}/kernel-build-tools/linux-x86/bin/avbtool"

echo "[5/6] Building Pass 2 external USB Wi-Fi .ko modules..."
mkdir -p "${OUT_WIFI}"
(
    cd "${KERNEL_SRC}"
    ARCH=arm64 LLVM=1 LLVM_IAS=1 ./scripts/kconfig/merge_config.sh -m -O "${OUT_WIFI}" \
        "${OUT_MAIN}/.config" \
        "${WORK_ROOT}/configs/pht110_usb_wifi_modules.fragment"
)
make -C "${KERNEL_SRC}" O="${OUT_WIFI}" ARCH=arm64 LLVM=1 LLVM_IAS=1 CROSS_COMPILE=aarch64-linux-gnu- olddefconfig
make -C "${KERNEL_SRC}" O="${OUT_WIFI}" ARCH=arm64 LLVM=1 LLVM_IAS=1 CROSS_COMPILE=aarch64-linux-gnu- -j"${JOBS}" modules

echo "[6/6] Staging, stripping debug DWARF (preserving BTF), verifying CRCs, and running depmod..."
KREL="$(make -s -C "${KERNEL_SRC}" O="${OUT_MAIN}" ARCH=arm64 LLVM=1 LLVM_IAS=1 kernelrelease)"
STAGE="/tmp/pht110_mod_stage"
rm -rf "${STAGE}"
make -s -C "${KERNEL_SRC}" O="${OUT_WIFI}" ARCH=arm64 LLVM=1 LLVM_IAS=1 INSTALL_MOD_PATH="${STAGE}/rootfs" modules_install
rm -f "${STAGE}/rootfs/lib/modules/${KREL}/build" "${STAGE}/rootfs/lib/modules/${KREL}/source"
rm -rf "${STAGE}/rootfs/lib/modules/${KREL}/kernel/drivers/block" "${STAGE}/rootfs/lib/modules/${KREL}/kernel/mm"

find "${STAGE}/rootfs/lib/modules/${KREL}" -name "*.ko" -exec llvm-strip --strip-debug {} +
depmod -b "${STAGE}/rootfs" "${KREL}"

python3 "${WORK_ROOT}/scripts/verify_ext_modules.py" \
    --vmlinux-symvers "${OUT_MAIN}/Module.symvers" \
    --extra-symvers "${OUT_MAIN}/Module.symvers" \
    --extra-symvers "${OUT_WIFI}/Module.symvers" \
    --modules-dir "${STAGE}/rootfs/lib/modules/${KREL}"

rm -rf "${DIST_DIR}/modules"
mkdir -p "${DIST_DIR}/modules"
cp -a "${STAGE}/rootfs/lib" "${DIST_DIR}/modules/"
(
    cd "${DIST_DIR}/modules"
    python3 -m zipfile -c "${DIST_DIR}/pht110-5.15.197-maboroshi-usb-wireless-bt-modules.zip" lib/
)
rm -rf "${STAGE}"

(
    cd "${DIST_DIR}"
    sha256sum boot-pht110-5.15.197-maboroshi.img Image Image.lz4 pht110-5.15.197-maboroshi-usb-wireless-bt-modules.zip > SHA256SUMS
)
echo "Build complete. Artifacts written to ${DIST_DIR}"
