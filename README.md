# Maboroshi Kernel PHT110

面向 `OPPO Find N3 Flip`（`PHT110` / MediaTek Dimensity 9200 `MT6985`）构建的 `5.15.197-android13-8-maboroshi` GKI 双栖内核与外置 USB 无线/蓝牙驱动模块套件，同时兼容 **ColorOS 17（Android 17，`PHT110_17.0.0.100(CN01)`）** 与 **纯 Linux Rootfs（`systemd` / Debian / Ubuntu / Alpine / Kali + Docker）**。

## 1. 内核特色

- **原厂 KMI ABI 零偏移兼容**
  - 基线对齐 AOSP `android13-5.15.197_r00` 与 `Clang 14.0.7 (r450784e)`，完整保留 `CONFIG_CFI_CLANG=y`、`CONFIG_CFI_CLANG_SHADOW=y`、`CONFIG_SHADOW_CALL_STACK=y`、`CONFIG_MODVERSIONS=y`、`CONFIG_DEBUG_INFO_BTF=y`。
  - 通过 `ANDROID_KABI_RESERVE` 预留槽位与 `struct ext_net` 扩展无损承载 `CONFIG_SYSVIPC`、`CONFIG_FANOTIFY`、`CONFIG_BRIDGE_NETFILTER` 与 `CONFIG_NF_TABLES`，补齐 OPLUS `binder` / `mm` 4 项 `android_vh_*` vendor hook，保持全机 530+ 原厂模块导入符号、`MODVERSIONS` CRC 与 25 个核心 BTF 结构体字段偏移零漂移，内置 `MT6639` Wi-Fi 7、蓝牙、基带、相机、快充与外屏驱动全部原样加载。
- **ColorOS 17 `/data` 私有 F2FS 磁盘格式无损直启**
  - 完整集成 OPLUS `fs/f2fs` 磁盘格式扩展：`CONFIG_F2FS_FS_COMPRESSION_FIXED_OUTPUT=y`（`.odex`/`.vdex` 定长输出 LZ4 簇布局与 `lz4armv8` NEON 汇编加速解压）、`CONFIG_F2FS_FS_DEDUP=y`（`F2FS_FEATURE_DEDUP` 双层去重 inode `i_inner_ino` / `i_dedup_flags` 及 36 字节扩展 `i_extra_isize`）、`CONFIG_F2FS_APPBOOST=y`（`FI_MERGED_FILE` 合并预读）与 `STATX_ATTR_NOCOMPR`，无需格式化 `/data` 即可直接读写现有 ColorOS 分区。
- **解锁态 AVB / `dm-verity` 原生直通（免刷空 `vbmeta`）**
  - 针对 `PHT110` 的 `lk` 在解锁状态下未同步 `/proc/bootconfig` 中 `androidboot.verifiedbootstate` 的行为，在 `fs/proc/bootconfig.c` 中依据硬件解锁状态自动规范化为 AOSP 标准的 `"orange"`，无需刷写禁用校验的 `vbmeta` 即可引导自定义 `boot.img`，同时完整保留 `/system`、`/vendor`、`/product`、`/odm` 等系统分区的原厂 `dm-verity` 校验。
  - 默认解除 `printk` 对 `/dev/kmsg` 的早期突发限流（`DEVKMSG_LOG_MASK_ON`），确保 `pstore` 完整记录早期 `init` 日志。
- **内置官方 KernelSU（`CONFIG_KSU=y`）**
  - 内置官方 `tiann/KernelSU`（含 `preinit` 早期引导器），直接配合原厂未修补 `init_boot` 分区与 `/data/adb/ksud`、`me.weishu.kernelsu` 工作。
- **全功能 Docker、容器网络与 `nftables` 防火墙**
  - 命名空间与 IPC：`PID_NS`、`IPC_NS`、`USER_NS`、`NET_NS`、`UTS_NS`、`TIME_NS`、cgroup v2 namespace、`SYSVIPC`、`POSIX_MQUEUE`。
  - 控制组与存储：cgroup v2（`CGROUP_BPF`、`MEMCG`、`CPUSETS`、`BLK_CGROUP`、`CGROUP_FREEZER`、`CGROUP_SCHED`）、`OVERLAY_FS`、`BTRFS_FS`（含 POSIX ACL）、`SQUASHFS`（`ZSTD` / `XZ` / `LZ4` / `LZO` / `ZLIB` + XATTR）。
  - 网络虚拟化与防火墙：`BRIDGE`、`BRIDGE_NETFILTER`、`BRIDGE_VLAN_FILTERING`、IPv4/IPv6 `NAT` / `MASQUERADE` / `REDIRECT`、`XT_MATCH_ADDRTYPE`、`XT_MATCH_CONNTRACK`、`XT_TARGET_CHECKSUM`、全量 `NF_TABLES`（`inet` / `ipv4` / `ipv6` / `arp` / `bridge` / `netdev`、`nft_nat`、`nft_masq`、`nft_redir`、`nft_compat`、`nft_ct`、`nft_connlimit`、`nft_fib`、`nft_socket`、`nft_osf`、`nft_tproxy`、`nft_tunnel`、`nft_dup_netdev`、`nft_fwd_netdev`）、`VXLAN`、`MACVLAN`、`MACVTAP`、`IPVLAN`、`VETH`。
- **纯 Linux Rootfs / `systemd` 服务器运行支持**
  - 开启 `DEVTMPFS=y`（`DEVTMPFS_MOUNT=n`，避免干扰 Android 第一阶段 `init` 挂载 `/dev`）、`FHANDLE=y`、`FANOTIFY=y`、`FANOTIFY_ACCESS_PERMISSIONS=y`、`AUTOFS_FS=y`、`BINFMT_MISC=y`，支持通过 `chroot` / `unshare` 或 `switch_root` 运行完整 `systemd` Linux 发行版。
- **Type-C 高速有线网卡、USB Gadget 与 41 个外置无线/蓝牙驱动模块**
  - **内置 Type-C 有线网卡（`=y`）**：`r8152`（2.5GbE）、`aqc111`（5GbE）、`ax88179_178a`、`ax8817x`、`smsc75xx`、`smsc95xx`、`rtl8150`、`cdc_ether`、`cdc_ncm`、`cdc_eem`、`rndis_host`。
  - **内置 NetHunter USB Gadget（`=y`）**：ConfigFS `F_HID`、`RNDIS`、`ECM`、`ECM_SUBSET`、`NCM`、`EEM`、`MASS_STORAGE`、`ACM`、`SERIAL`、`F_FS`。
  - **外置 USB 蓝牙模块（`.ko`）**：`btusb.ko`（含 Broadcom / MediaTek / Realtek 支持）、`btintel.ko`、`btrtl.ko`、`ath3k.ko`，链接主内核内置 `CONFIG_BT=y`，可与内置蓝牙及内置 `MT6639` Wi-Fi 7 同时运行。
  - **外置 USB 无线网卡模块（`.ko`）**：独立 5.15 `cfg80211.ko` + `mac80211.ko` 及 `rt2800usb` / `rt73usb` / `rt2500usb`、`mt7601u` / `mt76x0u` / `mt76x2u` / `mt7663u`、`ath9k_htc` / `carl9170` / `ath6kl_usb`、`rtl8187` / `rtl8192cu` / `rtl8xxxu`、`zd1211rw`。主内核保持 `# CONFIG_CFG80211 is not set`，确保 ColorOS 17 默认加载 `vendor_boot` 中的 MediaTek Wi-Fi 7 backports `cfg80211.ko` 与内置 `MT6639` 驱动。

## 2. 目录结构

- `configs/`
  - `pht110_server_docker_ksu.fragment`：主内核配置片段（叠加于 `arch/arm64/configs/gki_defconfig`）。
  - `pht110_usb_wifi_modules.fragment`：外置 USB 无线网卡模块包配置片段。
- `patches/`
  - `0001-kabi-docker-systemd-nftables.patch`：零偏移 KABI 适配、OPLUS vendor hook 导出、解锁态 `/proc/bootconfig` `orange` 规范化、`/dev/kmsg` 早期日志免限流与 KernelSU 构建集成补丁。
  - `0002-oplus-f2fs-on-disk-compat.patch`：OPLUS F2FS 磁盘格式兼容补丁（`FIXED_OUTPUT` / `DEDUP` / `APPBOOST` / `lz4armv8`）。
- `reference/`
  - 原厂 `5.15.197` 提取的 `.config`、`.BTF`、全机模块 `vmlinux` 导入符号表及无线栈 `symvers` 基线（用于构建期离线 KMI ABI 校验）。
- `scripts/`
  - `build.sh`：一键复现构建、ABI 校验、Boot v4 AVB 打包与 `depmod` 模块归档脚本。
  - `verify_kmi_abi.py`：原厂模块导入符号、`MODVERSIONS` CRC 与核心 BTF 结构体字段偏移校验器。
  - `verify_ext_modules.py`：外置 `.ko` 模块与主内核 `vmlinux` 符号 CRC 一致性校验器。
  - `pack_bootimg.py`：Boot Header v4（Legacy LZ4 + AVB Hash Footer）64 MiB 镜像打包工具。
- `out/`（构建输出与 GitHub Releases 产物）
  - `boot-pht110-5.15.197-maboroshi.img`：可直接刷入 `boot_a` / `boot_b` 的 64 MiB 分区镜像。
  - `Image` / `Image.lz4`：未压缩与 Legacy LZ4 压缩内核本体。
  - `pht110-5.15.197-maboroshi-usb-wireless-bt-modules.zip`：标准 `lib/modules/5.15.197-android13-8-maboroshi/` 模块树（含 `depmod` 生成的 `modules.dep` / `modules.alias`）。
  - `SHA256SUMS`：产物 SHA-256 校验清单。

## 3. 备份与刷入流程

> `PHT110` 的 `lk` bootloader 不支持 `fastboot boot` 内存引导，刷入前请先备份当前活动槽位的 `init_boot` 与 `boot` 分区，并仅刷入当前活动槽位（保留另一槽位原厂镜像以便随时通过 `fastboot --set-active` 回退）。

本内核已内置 `CONFIG_KSU=y`。若当前活动槽位的 `init_boot` 曾由 `ksud` 修补注入过 LKM `kernelsu.ko`，需一并刷回同固件版本的**原厂未修补 `init_boot`**，防止 ramdisk 内的 LKM 与内置 KernelSU 冲突（日常也切勿在 KernelSU 管理器内执行“直接安装”，否则会把 LKM 重新写入 `init_boot`）：

```powershell
fastboot getvar current-slot
# 确认当前活动槽位（例如 b）后，将原厂未修补 init_boot 与 Maboroshi boot 刷入该槽位：
fastboot flash init_boot_b init_boot_original.img
fastboot flash boot_b boot-pht110-5.15.197-maboroshi.img
fastboot reboot
```

开机后确认 Wi-Fi、移动网络、蓝牙、KernelSU 管理器及 `uname -r`（`5.15.197-android13-8-maboroshi`）均正常。

## 4. 双环境使用说明

### 4.1 Android 环境下运行 Docker 与外置 USB 设备

- **Docker 守护进程**：在 root 命名空间挂载完整 cgroup v2（如 `/sys/fs/cgroup`）后启动 `dockerd --exec-opt native.cgroupdriver=cgroupfs --storage-driver=overlay2`（或 `btrfs`）。若 Android `ip rule` 策略路由拦截网桥转发，按常规为网桥添加高优先级路由表规则：`ip rule add pref 100 from all lookup main`。
- **Type-C 有线网卡**：驱动已内置于 `vmlinux`，插入 RTL8153 / RTL8156 (2.5GbE) / AQC111 (5GbE) / AX88179 扩展坞即可直接识别 `eth0`。
- **外置 USB 蓝牙适配器**：解压模块包后按依赖顺序 `insmod`（可与手机内置蓝牙/Wi-Fi 并存）：
  ```sh
  MODDIR=/data/local/modules/lib/modules/5.15.197-android13-8-maboroshi/kernel
  insmod "$MODDIR/drivers/bluetooth/btrtl.ko"
  insmod "$MODDIR/drivers/bluetooth/btintel.ko"
  insmod "$MODDIR/drivers/bluetooth/btusb.ko"
  ```
- **外置监听模式 USB 无线网卡（NetHunter）**：ColorOS 17 默认在 `vendor_boot` 加载 MediaTek Wi-Fi 7 backports 版 `cfg80211.ko`/`mac80211.ko`。在 Android 下切换使用外置 USB 无线网卡时，先关闭系统 Wi-Fi 并卸载内置无线模块（`rmmod wlan_drv_gen4m_6985_6639 mac80211 cfg80211`），再加载模块包中的 5.15 `cfg80211.ko`、`mac80211.ko` 及对应 USB 网卡驱动（如 `rt2800usb.ko`、`mt76x2u.ko`、`ath9k_htc.ko`）；恢复内置 Wi-Fi 时反向卸载并重新加载原厂模块即可。

### 4.2 纯 Linux Rootfs（`systemd` 服务器环境）

1. 将 `pht110-5.15.197-maboroshi-usb-wireless-bt-modules.zip` 解压到 Linux rootfs 根目录，使其位于 `/lib/modules/5.15.197-android13-8-maboroshi/`（包内已含 `depmod` 生成的依赖与 USB alias 索引）。
2. 在引导脚本切换 rootfs 时挂载基础伪文件系统：
   ```sh
   mount -t devtmpfs devtmpfs /newroot/dev
   mount -t proc proc /newroot/proc
   mount -t sysfs sysfs /newroot/sys
   mount -t cgroup2 none /newroot/sys/fs/cgroup
   exec switch_root /newroot /sbin/init
   ```
3. 进入 `systemd` 后，`systemd-udevd` 与 `kmod` 会根据 USB VID/PID 自动按需加载外置 USB 无线网卡与蓝牙 `.ko` 模块，Docker / `containerd` / `nftables` / `systemd-networkd` 可直接原生运行。

## 5. 复现构建

准备包含 AOSP `clang-r450784e`、`kernel-build-tools`、AOSP `common`（`android13-5.15.197_r00`）与 `tiann/KernelSU`（`kernel/`）的 Linux 构建环境（挂载于 `/build`，本仓库挂载于 `/work`），执行：

```bash
bash /work/scripts/build.sh
```
