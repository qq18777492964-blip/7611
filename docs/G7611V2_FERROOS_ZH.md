# FerroOS on ZTE G7611V2（移植说明）

目标设备：中兴 ZXHN G7611V2，硬件版本 V2.0，Product VID 81（0x51），
ZX279133（双核 Cortex-A53）+ 512 MiB RAM + 256 MiB SPI-NAND，
4×1GbE（内部 PHY 0xa–0xd），MT7916 Wi-Fi 6，ZX279201 伴随芯片仅用于
FTTR 下联 mini-OLT（UX3326）。运营商版本（广西移动等）不影响硬件适配。

## 当前已完成

| 项 | 文件 |
| --- | --- |
| 设备树 | `target/linux/zte/files/arch/arm64/boot/dts/zte/zx279133-zte-g7611v2.dts`（含 `i2c1 = &fttr_i2c;`、`zte,miniolt-only`、`zte,companion-port`、`zte,companion-fttr`，以及禁用 `opp-1300000000`/`opp-1400000000` 锁定 1200 MHz 上限） |
| 镜像 profile | `target/linux/zte/image/boards/community/zte_g7611v2.mk`（`DEVICE_COMPAT_VERSION := 1.0`、`KERNEL_SIZE := 15360k`、`uboot-envtools`） |
| 默认配置 | `configs/g7611v2-ferroos.defconfig` |
| 构建脚本 | `tools/g7611v2/build-ferroos.sh`（补充 `zte-fttrd` 与 `zte-wlan-caldata` 校验） |
| Actions 工作流 | `.github/workflows/build-g7611v2.yml`（修复 `CONFIG_TARGET_zte_zx279133_DEVICE_zte_g7611v2` 校验项） |
| 内核独立补丁 | `target/linux/zte/patches-7.3/761-mfd-zx279201-miniolt-only.patch`（保持 `433..761` 全栈 0 fuzz、0 offset；上游 `433`/`737`/`750` 保持原样） |
| 网络与首启脚本 | `base-files/etc/board.d/02_network`（隔离内部 `eth0` 并创建 `zx201_conduit`）、`uci-defaults/97-g100-zx201-conduit`、新增 `uci-defaults/95-g7611v2-defaults`（1200 MHz 上限、zRAM、conntrack、`ttyd` 按需零内存）、`lib/preinit/05_zte_ubi_overlay_prepare`（共享 UBI 防误格白名单纳入 `zte,g7611v2|zte,zxhn-g7611v2`） |
| 纯 Rust 控制层 | `zte-hal`（`BOARD_G7611V2`、`lan1` `LanOrWan`）、`zte-ota`（`zte,g7611v2` `compat 1.0`）、`zte-npu-ctl`（`FttrBoardId::G7611v2`）、`zte-pon-core`（`sample_zx201_into_with_lan` 不覆写原生 `lan1`、`mt7915/mt7916` 温控与 `1G` 标注）、`zte-sqm-helpers`（Wi-Fi 6 拒开 MLO 与温控适配） |
| `ferro-apid` 能力矩阵 | `snapshot.rs` 新增 7 个能力字段（`wifi_chipset`/`wifi_standard`/`wifi_mlo_supported`/`wifi_eht_supported`/`sfp_combo_supported`/`lan_port_count`/`lan1_max_speed_mbps`）；无线 API 拒接 `EHT*`/MLO/MRU；向导走 `HE160`/`HE40` 与纯 WOE 评分；`wan_mode` 过滤/拒接 `lan5`；`interfaces_set` 拒接 `set_sfp_combo`；`pkg_mgr` 保护 `kmod-mt7915e`/`kmod-mt7916-firmware` |
| `ferro-web` 界面适配 | `icons.js`、`overview/index.js`、`wireless/radios.js`、`wan/iptv.js`、`wan/multiwan.js`、`lab/index.js`、`system/setup.js` 按能力矩阵渲染 4×1G、无 SFP+、Wi-Fi 6 双频与 HE 频宽 |
| 离线测试 | `tests/fault-injection/test_g7611v2_port.py` 与 `tests/ferroos/test_ferro_web.mjs` G7611V2 用例 |

### 闪存布局

沿用同 PCB 的 G7615V2 / FerroOS 单系统布局：

| 偏移 | 大小 | 名称 | 属性 |
| --- | ---: | --- | --- |
| 0x00000000 | 3 MiB | u-boot | 只读 |
| 0x00300000 | 2 MiB | others | 只读 |
| 0x00500000 | 2 MiB | parameter tags | 只读 |
| 0x00700000 | 2 MiB | wlan | 只读 |
| 0x00900000 | 8 MiB | usercfg | 只读 |
| 0x01100000 | 6 MiB | middle | 只读 |
| 0x01700000 | 16 MiB | kernel | 可写（FIT） |
| 0x02700000 | 216 MiB | ubi | 可写（rootfs + rootfs_data） |
| 0x0ff00000 | 1 MiB | bbt_reserved | 只读 |

OEM 的 kernel1/kernel2/osgi1/osgi2/plugin_data 区域合并为 kernel + ubi。
首次从原厂迁移前必须完整备份原厂全片或至少上表只读分区和各 OEM 分区，
并准备 3.3V TTL（115200 8N1）救砖路径。

## 构建

### GitHub Actions（推荐）

1. 把本仓库推送到自己的 GitHub 仓库。
2. Actions 页面手动运行 **Build FerroOS for ZTE G7611V2**。
3. 构建完成后下载 `ferroos-g7611v2` artifact，里面包含
   `*-sysupgrade.bin`、`*-initramfs.itb` 和 `sha256sums`。

工作流使用新生成的 APK 签名密钥构建，不依赖原项目私有签名；产物只用于
本地测试，OTA 升级与官方在线软件源不通用。

### 本地 Linux 构建

Ubuntu 24.04 / Debian 12，仓库根目录：

```sh
./tools/g7611v2/build-ferroos.sh --deps -j4
```

产物在 `out-g7611v2/`。

### 离线单元测试（Linux / CI）

```sh
# Rust 工作空间离线锁死单测（需在含 Rust 工具链的 Linux / CI 环境执行）
cargo test --manifest-path package/zte/zte-rs/Cargo.toml --workspace --offline --locked

# G7611V2 移植契约、DTS、02_network 与 433..761 零偏移补丁栈校验
python3 -B tests/fault-injection/test_g7611v2_port.py -v

# ferro-web 能力矩阵渲染测试
node --test tests/ferroos/test_ferro_web.mjs
```

## 首次实机上机核验清单

通过 initramfs 或首次 sysupgrade 启动进入串口控制台后，按顺序核验：

```sh
cat /proc/device-tree/compatible; echo
cat /proc/mtd
ip -br link
uci show network | grep -E 'br-lan|zx201_conduit|eth0|lan[1-5]'
ls -l /dev/i2c-* /sys/bus/i2c/devices/i2c-*/of_node
cat /sys/bus/spi/devices/spi*.0/ethernet_links 2>/dev/null
iw dev
cat /proc/interrupts | grep -E 'pon|mt7915|woe'
curl -s http://127.0.0.1/api/capabilities
curl -s http://127.0.0.1/api/wireless/fttr
sysupgrade --test /tmp/ferroos-zte-zx279133-zte_g7611v2-squashfs-sysupgrade.bin
```

预期要点：
- `/proc/mtd` 含 `kernel`（16 MiB）与 `ubi`（216 MiB），其余原厂/校准/BBT 分区保持只读；
- `br-lan` 仅含 `lan1..lan4`（`eth0` 不入桥，`zx201_conduit` 将 `eth0` 维持 `UP`）；
- `ethernet_links` 末尾输出 `miniolt_only=1` 且无 `rj45_phy_error`；
- `/dev/i2c-1` 指向 `i2c-fttr-bob`（UX3326 下行 BOSA）；
- `/api/capabilities` 返回 `board_id=g7611v2`、`board_vid=81`、`non_cma_ram_mib=407.44`、`wifi_mlo_supported=false`、`wifi_eht_supported=false`、`sfp_combo_supported=false`、`lan_port_count=4`、`lan1_max_speed_mbps=1000`。

## 首次刷入思路（防砖红线）

1. **严禁触碰原厂 `u-boot` 本体与校准区**：ZX279133 为 133s Secure Boot，前 23 MiB（`u-boot`/`others`/`parameter tags`/`wlan`/`usercfg`/`middle`）与末尾 1 MiB（`bbt_reserved`）严禁擦写。
2. **先纯内存启动验证（零写闪存）**：拆机接 3.3V USB-TTL（只接 TX、RX、GND，**严禁接 VCC**），波特率 `115200 8N1`。上电中断进原厂 U-Boot 后**先 `printenv` 备份全部环境变量**（重点看 `bootcmd`、`mtdparts`、`ipaddr`、`serverip`）。
3. 电脑网线接 LAN 口设固定 IP `192.168.1.100/24`（按 `serverip` 调整），TFTP 服务端放 `*-initramfs.itb`，执行（**不要 `saveenv`**）：
   - `tftpboot 0x88000000 <initramfs.itb>`
   - `bootm 0x88000000`（若提示缺少 config 名则改用 `bootm 0x88000000#config-1`）
4. 进入 initramfs 后核对：
   - `cat /proc/mtd` 与 `dmesg | grep -iE 'nand|mtd|ecc|bad'`（确认闪存颗粒型号、页大小、OOB/ECC 与坏块；**若为未验证颗粒如禾扬 `HYF2GQ4UTACAE` 则停在只读备份，禁止落盘**）；
   - 全量备份 `u-boot`、`others`、`parameter tags`、`wlan`、`usercfg`、`middle`（建议整片备份）回电脑并校验 SHA-256。
5. **拿到实机 `printenv` 与闪存信息后再决定落盘**：原厂 `bootcmd=zxboot` 无法直接启动裸 FIT 内核，直接写 `sysupgrade.bin` 会重启无法开机。可选：
   - 方案 A（推荐）：配合社区 `czghzh/BootWeb`（仅占 `middle` 分区 `0x01100000`，保留原厂签名 `u-boot` 与网页救砖）；
   - 方案 B：参照 `docs/INSTALL_GUIDE_ZH.md`，先用**一次性自撤防 `bootcmd`**（先恢复 `bootcmd=zxboot` 并 `saveenv`，再试启 `nand read 0x88000000 0x1700000 0xf00000; bootm 0x88000000#config-1`）确认原厂 U-Boot 能读取 Linux 写入的 NAND 内核，再正式落盘 `kernel`（≤15 MiB）+ `ubi`（216 MiB）。

## 已知限制

- 尚未经过 G7611V2 实机验证，首次实机启动需准备串口日志并按上方核验清单逐项确认。
- Rust 工作空间改动（`zte-hal`/`zte-ota`/`zte-npu-ctl`/`zte-pon-core`/`zte-sqm-helpers`/`ferro-apid`）需在含 `cargo` 的 Linux/CI 环境执行一次完整编译与 `cargo test --workspace --offline --locked`。
- ZX279201 采用 `miniolt-only` 路径（跳过不存在的 RJ45 PHY，默认关闭激光），FTTR 下联链路、UX3326 DDM 校准读取与子光猫纳管仍需实机验证。
- `wlan` 分区提取 MT7916 校准数据与 `mt7915_phy0/1` 或 `mt7916_phy0/1` hwmon 节点名待首次串口启动实测核对。
- `95-g100s-17n3-defaults` 已通过 `compatible` 判断跳过，由独立的 `95-g7611v2-defaults` 接管首启参数。
