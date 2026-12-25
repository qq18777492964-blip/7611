# SPDX-License-Identifier: GPL-2.0-only
#
# ZTE ZXHN G7611V2 (HW V2.0, Product VID 81):
#  - ZX279133 (dual Cortex-A53), 512 MiB DDR, 256 MiB SPI-NAND.
#  - 16 MiB raw FIT kernel @ 0x01700000 + 216 MiB shared dynamic UBI
#    @ 0x02700000; factory/BOSA/WLAN calibration partitions and the top
#    1 MiB SPI-NAND BBT region stay read-only.
#  - 4x internal 1GbE PHYs (MDIO0 0x0a..0x0d) -> lan1..lan4.
#  - MediaTek MT7916 DBDC Wi-Fi 6 via native mac80211/mt76.
#  - ZX279201 companion is an internal FTTR conduit only (mini-OLT-only
#    topology, UX3326 downstream BOSA on i2c-gpio).

define Device/zte_g7611v2
  $(Device/zte-xgpon-onu-nand-ubi)
  DEVICE_VENDOR := ZTE
  DEVICE_MODEL := ZXHN G7611V2
  DEVICE_DTS := zx279133-zte-g7611v2
  DEVICE_COMPAT_VERSION := 1.0
  DEVICE_COMPAT_MESSAGE := 256 MiB NAND single-system UBI layout (kernel 16 MiB @ 0x1700000 + ubi 216 MiB @ 0x2700000)
  KERNEL_SIZE := 15360k
  DEVICE_PACKAGES += \
	kmod-zte-zx279201 \
	zte-miniolt \
	kmod-mt7915e \
	kmod-mt7916-firmware \
	wpad-openssl \
	iw \
	iwinfo \
	uboot-envtools \
	zte-wlan-caldata \
	zte-roam-runtime \
	$(G100_BUILTIN_PACKAGES)
  SUPPORTED_DEVICES := zte,g7611v2 zte,zxhn-g7611v2
endef
TARGET_DEVICES += zte_g7611v2
