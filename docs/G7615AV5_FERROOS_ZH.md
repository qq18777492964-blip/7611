# FerroOS on ZTE ZXHN G7615AV5（移植与防砖说明）

目标设备：中兴 **ZXHN G7615AV5**（中国移动版 FTTR 主网关，HW V2.0，Product VID 104 / `0x68`），
ZX279133（双核 Cortex-A53，锁 1200 MHz）+ 512 MiB RAM + 256 MiB SPI-NAND，
**1× 2.5GbE（`ZX279201A` + `RTL8226B@MDIO0:1`）+ 3× 1GbE**，MT7916 Wi-Fi 6 DBDC（32 MiB WOE），
双 BoB Combo PON（主 `GN28L95` XG-PON @ `i2c-0` + 辅 `GN25L95` GPON @ `i2c-2` + `AW35710QNR` MUX）+
`ZX279201A` / `UX3326` 下联 FTTR mini-OLT（`i2c-1`）+ 双 USB xHCI + 16 位移位寄存器面板 LED。

> **与 G7611V2 严禁互刷**：两者 VID（104 vs 81）、2.5G PHY、双 BoB 光路 GPIO、按键与 LED（移位寄存器 vs 独立 GPIO）均不同。

## 当前已完成

| 项 | 文件 |
| --- | --- |
| 设备树 | `target/linux/zte/files/arch/arm64/boot/dts/zte/zx279133-zte-g7615av5.dts`（同步上游双 BoB/按键/FTTR，补齐 `i2c1`/`i2c2` aliases、禁用 `opp-1300000000`/`opp-1400000000`、`ubi` 216 MiB + 末尾 1 MiB `bbt_reserved` 只读） |
| 镜像 profile | `target/linux/zte/image/boards/community/zte_g7615av5.mk`（`DEVICE_COMPAT_VERSION := 1.0`、`KERNEL_SIZE := 15360k`、`kmod-leds-zx279133-sr`、`uboot-envtools`） |
| 默认配置 | `configs/g7615av5-ferroos.defconfig` |
| 构建脚本 / CI | `tools/g7615av5/build-ferroos.sh`、`.github/workflows/build-g7615av5.yml` |
| 启动与防砖脚本 | `05_zte_ubi_overlay_prepare`（共享 UBI 防误格白名单纳入 `zte,g7615av5|zte,zxhn-g7615av5`）、`97-g100-zx201-conduit`（校验 `zte,companion-lan`）、`95-g7611v2-defaults`（共用 512M/256M/1200MHz/zRAM/ttyd 首启策略） |
| 纯 Rust 与 Web 适配 | `zte-hal`（`BOARD_G7615AV5`、`lan1` 2.5G）、`zte-ota`（`compat 1.0`）、`zte-npu-ctl`（`FttrBoardId::G7615av5` VID 104）、`zte-sqm-helpers`（Wi-Fi 6 拒开 MLO）、`ferro-apid`（`BoardCapabilities::g7615av5`、型号映射）、`ferro-web`（SVG 徽标、2.5G+3×1G、Wi-Fi 6、无 SFP+） |
| 离线测试 | `tests/fault-injection/test_g7615av5_port.py` 与 `tests/ferroos/test_ferro_web.mjs` G7615AV5 用例 |

## 闪存布局（与原厂校准区零冲突）

| 偏移 | 大小 | 名称 | 属性 |
| --- | ---: | --- | --- |
| `0x00000000` | 2.5 MiB | `u-boot` | 只读（严禁擦写） |
| `0x00280000` | 512 KiB | `u-boot-env` | 可写（原厂 `U-Boot V3.0.6P1N6` 单副本 128 KiB env 位于 `0x280000`，匹配 `zwrt-env-init-cfg`） |
| `0x00300000` | 2 MiB | `others` | 只读 |
| `0x00500000` | 2 MiB | `parameter tags` | 只读（SN/MAC/光模块校准） |
| `0x00700000` | 2 MiB | `wlan` | 只读（MT7916 校准） |
| `0x00900000` | 8 MiB | `usercfg` | 只读 |
| `0x01100000` | 6 MiB | `middle` | 只读 |
| `0x01700000` | 16 MiB | `kernel` | 可写（裸 FIT，硬限 `≤ 15 MiB`） |
| `0x02700000` | 216 MiB | `ubi` | 可写（`rootfs` + `rootfs_data`） |
| `0x0ff00000` | 1 MiB | `bbt_reserved` | 只读 |

## 构建与测试

```sh
./tools/g7615av5/build-ferroos.sh --no-feeds-update -j 4
python3 -B tests/fault-injection/test_g7615av5_port.py -v
node --test tests/ferroos/test_ferro_web.mjs
```

## 安全刷机与首启核验

1. **严禁动原厂 `u-boot` 与前 23 MiB / 末尾 1 MiB 只读区**。
2. 先用 **3.3V USB-TTL**（严禁接 VCC，`115200 8N1`）或已开启的原厂 Telnet 备份 `printenv`、`cat /proc/mtd` 与前 6 个只读分区（建议整片备份）。
3. 推荐先通过 TFTP 纯内存引导 `*-initramfs.itb`（不改 env、不写闪存）：
   - `tftpboot 0x88000000 ferroos-zte-zx279133-zte_g7615av5-initramfs.itb`
   - `bootm 0x88000000`（如需要则 `#config-1`）
4. 进入内存系统后核验：`dmesg | grep -iE 'nand|mtd|ecc|bad'`（若为未验证颗粒如禾扬 `HYF2GQ4UTACAE` 则停在只读备份）、`ip -br link`（`lan1` 2.5G + `lan2..4` 1G，`eth0` 不入桥）、`ls -l /dev/i2c-* /sys/bus/i2c/devices/i2c-*/of_node`（确认 `i2c-0`/`i2c-1`/`i2c-2`）、`iw dev`、`curl -s http://127.0.0.1/api/capabilities`。
5. **免拆机 Telnet 直刷流程（Zero-TTL）**：
   - 先核对 `/proc/capability/flashtype`（已实机验证 `HYF2GQ4UAACAE`，256 B OOB 可读写；`HYF2GQ4UTACAE` 128 B OOB 或未知颗粒严禁写入）与 `/proc/cmdline` 当前运行槽（若运行在 `rootfs2`/`kernel2`，阶段一只能写空闲槽 `kernel1` @ `0x01700000`）。
   - 先使用只读脚本通过 `mtd_debug read` + `tftp -p` 完整备份 `mtd1..mtd11` 及 `env_stock.bin`（`mtd1+0x280000`）到电脑并校验 SHA-256。
   - 再用 `tools/g7615av5/build-transit-itb.sh` 生成 `≤ 15 MiB` 无自动 UBI 挂载的 `*-transit.itb` 与静态 `mtd_write_strict_g7615av5`（硬锁 `mtd1` 仅允许写 `0x280000` 单块），通过一次性自撤防 `bootcmd` 进内存过渡系统验证后，再执行 `ubiformat`、`fw_setenv` 与 `sysupgrade -n`。
