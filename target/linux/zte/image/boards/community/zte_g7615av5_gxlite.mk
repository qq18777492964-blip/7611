# SPDX-License-Identifier: GPL-2.0-only
#
# ZTE ZXHN G7615AV5 (GX-Lite Multi-Account Edition):
#  - Same safe Zero-TTL 256 MiB SPI-NAND single-system UBI layout as zte_g7615av5
#    (16 MiB raw FIT kernel @ 0x01700000 + 216 MiB shared dynamic UBI @ 0x02700000,
#    preserving u-boot/others/parameter tags/wlan/usercfg/middle/bbt_reserved RO).
#  - Strips FTTR, miniOLT, SQM, IPTV, NAS/USB, IPsec, Mesh, LuCI, and FerroOS SPA.
#  - Keeps Combo PON (zte-pon-core), concurrent macvlan PPPoE (gx-multidial),
#    basic MT7916 Wi-Fi 6 management AP, uhttpd CGI console, and dropbear SSH.

define Device/zte_g7615av5_gxlite
  $(Device/zte-xgpon-onu-nand-ubi)
  DEVICE_VENDOR := ZTE
  DEVICE_MODEL := ZXHN G7615AV5 (GX-Lite)
  DEVICE_DTS := zx279133-zte-g7615av5
  DEVICE_COMPAT_VERSION := 1.0
  DEVICE_COMPAT_MESSAGE := 256 MiB NAND single-system UBI layout (GX-Lite Multi-Account Edition)
  KERNEL_SIZE := 15360k
  DEVICE_PACKAGES := \
	kmod-gpio-button-hotplug \
	kmod-zte-direct-ge \
	kmod-zte-npu \
	kmod-zte-npu-pon \
	kmod-zte-fnoffload \
	kmod-zte-zx279201 \
	kmod-leds-zx279133-sr \
	kmod-i2c-gpio \
	kmod-macvlan \
	kmod-zram \
	zram-swap \
	zte-core \
	zte-pon-core \
	jq \
	i2c-tools \
	mdio-tools \
	ppp \
	ppp-mod-pppoe \
	ip-full \
	ip-bridge \
	dnsmasq \
	firewall4 \
	nftables-json \
	odhcp6c \
	odhcpd-ipv6only \
	kmod-mt7915e \
	kmod-mt7916-firmware \
	wpad-openssl \
	iw \
	iwinfo \
	zte-wlan-caldata \
	dropbear \
	uhttpd \
	openssh-sftp-server \
	mtd \
	ubi-utils \
	nand-utils \
	uboot-envtools \
	curl \
	ca-bundle \
	gx-multidial
  SUPPORTED_DEVICES := zte,g7615av5 zte,zxhn-g7615av5
endef
TARGET_DEVICES += zte_g7615av5_gxlite
