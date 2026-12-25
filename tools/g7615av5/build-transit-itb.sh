#!/usr/bin/env bash
# Build a <= 15 MiB RAM transit FIT for ZTE ZXHN G7615AV5 from the compiled
# kernel Image, existing APK repositories, and a derived no-auto-UBI DTB.
set -euo pipefail

TOPDIR="$(cd "$(dirname "$0")/../.." && pwd)"
OUT="${1:-${TOPDIR}/out-g7615av5/ferroos-zte-zx279133-zte_g7615av5-transit.itb}"
KDIR="${TOPDIR}/build_dir/target-aarch64_cortex-a53_musl/linux-zte_zx279133"
HOST_BIN="${TOPDIR}/staging_dir/host/bin"
STAGING_TARGET="${TOPDIR}/staging_dir/target-aarch64_cortex-a53_musl"

KERNEL_IMG="${KDIR}/Image"
BASE_DTB="${KDIR}/image-zx279133-zte-g7615av5.dtb"
LINUX_DIR="$(ls -d "${KDIR}"/linux-* 2>/dev/null | grep -E '/linux-[0-9]+\.[0-9]+' | head -n1)"
LINUX_VER="${LINUX_DIR#"${KDIR}"/linux-}"
DTC_BIN="${LINUX_DIR}/scripts/dtc/dtc"
if [ ! -x "$DTC_BIN" ]; then
	DTC_BIN="$(command -v dtc)"
fi

[ -f "$KERNEL_IMG" ] || { echo "Missing kernel Image: $KERNEL_IMG" >&2; exit 1; }
[ -f "$BASE_DTB" ] || { echo "Missing base DTB: $BASE_DTB" >&2; exit 1; }
[ -x "$DTC_BIN" ] || { echo "Missing dtc binary" >&2; exit 1; }

WORK="$(mktemp -d)"
trap 'rm -rf "$WORK"' EXIT

# Derive a RAM-transit DTB with ONLY `compatible = "linux,ubi";` removed so
# the NAND UBI partition never auto-attaches while running from RAM.
"$DTC_BIN" -I dtb -O dts -o "$WORK/transit.dts" "$BASE_DTB" 2>/dev/null
python3 - "$WORK/transit.dts" <<'PY'
import re, sys
p = sys.argv[1]
txt = open(p, "r", encoding="utf-8").read()
new_txt, count = re.subn(r'[ \t]*compatible = "linux,ubi";\r?\n', "", txt)
assert count == 1, f"Expected exactly 1 linux,ubi compatible line, removed {count}"
assert "linux,ubi" not in new_txt, "linux,ubi still present after strip"
for needle in (
    'label = "u-boot";',
    'reg = <0x00 0x280000>;',
    'label = "u-boot-env";',
    'reg = <0x280000 0x80000>;',
    'reg = <0x1700000 0x1000000>;',
    'reg = <0x2700000 0xd800000>;',
    'reg = <0xff00000 0x100000>;',
):
    alt = needle.replace("0x00 0x280000", "0x0 0x280000")
    assert needle in new_txt or alt in new_txt, f"Missing expected DTB fragment: {needle}"
open(p, "w", encoding="utf-8").write(new_txt)
PY
DTB_TRANSIT="$WORK/zx279133-zte-g7615av5-transit.dtb"
"$DTC_BIN" -I dts -O dtb -o "$DTB_TRANSIT" "$WORK/transit.dts" 2>/dev/null

# Collect available APK repositories.
REPO_ARGS=()
for cand in \
	"${TOPDIR}/staging_dir/packages/zte/packages.adb" \
	"${TOPDIR}/bin/targets/zte/zx279133/packages/packages.adb" \
	"${TOPDIR}/bin/packages/aarch64_cortex-a53/base/packages.adb" \
	"${TOPDIR}/bin/packages/aarch64_cortex-a53/packages/packages.adb"; do
	if [ -f "$cand" ]; then
		REPO_ARGS+=(--repository "file://${cand}")
	fi
done
[ "${#REPO_ARGS[@]}" -gt 0 ] || { echo "No packages.adb repository found" >&2; exit 1; }
echo "[INFO] Using APK repositories: ${REPO_ARGS[*]}"

ROOT="$WORK/rootfs"
mkdir -p "$ROOT/tmp"

BASE_VER="$(cat "${STAGING_TARGET}/base-files.version")"
LIBC_VER="$(cat "${STAGING_TARGET}/libc.version")"
KERN_VER="$(cat "${STAGING_TARGET}/kernel.version")"

RESCUE_PKGS=(
	"base-files=${BASE_VER}"
	"libc=${LIBC_VER}"
	"kernel=${KERN_VER}"
	busybox
	libgcc
	netifd
	procd
	procd-seccomp
	procd-ujail
	ubus
	ubusd
	uci
	ubox
	logd
	fstools
	fwtool
	jshn
	jsonfilter
	getrandom
	urandom-seed
	urngd
	dropbear
	dnsmasq
	mtd
	ubi-utils
	nand-utils
	uboot-envtools
	kmod-zte-npu
	kmod-zte-direct-ge
	kmod-zte-zx279201
	usign
)

# Optionally include openssh-sftp-server when present in any configured repo.
if "${HOST_BIN}/apk" --no-cache --repositories-file /dev/null --allow-untrusted "${REPO_ARGS[@]}" search -x openssh-sftp-server 2>/dev/null | grep -q '^openssh-sftp-server'; then
	RESCUE_PKGS+=(openssh-sftp-server)
fi

echo "[INFO] Installing ${#RESCUE_PKGS[@]} minimal transit packages into $ROOT..."
IPKG_INSTROOT="$ROOT" "${HOST_BIN}/fakeroot" "${HOST_BIN}/apk" \
	--root "$ROOT" \
	--keys-dir "$TOPDIR" \
	--no-logfile \
	--preserve-env \
	add --no-cache --initdb --no-scripts --arch aarch64_cortex-a53 \
	--repositories-file /dev/null \
	"${REPO_ARGS[@]}" \
	--allow-untrusted \
	"${RESCUE_PKGS[@]}"

rm -rf "$ROOT/run"
mkdir -p "$ROOT/etc/rc.d" "$ROOT/var/lock"

echo "[INFO] Running OpenWrt prepare_rootfs post-install & rc.d enable..."
(
	cd "$ROOT"
	if [ -f ./lib/apk/db/scripts.tar.gz ]; then
		"${HOST_BIN}/gzip" -d ./lib/apk/db/scripts.tar.gz
		"${HOST_BIN}/tar" -C ./lib/apk/db/ -xf ./lib/apk/db/scripts.tar --wildcards "*.post-install" 2>/dev/null || true
		for script in ./lib/apk/db/*.post-install; do
			[ -e "$script" ] || continue
			IPKG_INSTROOT="$ROOT" bash "$script"
			"${HOST_BIN}/tar" --delete -f ./lib/apk/db/scripts.tar "$(basename "$script")" || true
		done
		"${HOST_BIN}/gzip" -f -9n -S ".gz" ./lib/apk/db/scripts.tar
	fi
	for script in ./etc/init.d/*; do
		[ -f "$script" ] || continue
		grep -q "#!/bin/sh /etc/rc.common" "$script" || continue
		IPKG_INSTROOT="$ROOT" bash ./etc/rc.common "$script" enable
	done
)

cp -a "${TOPDIR}/target/linux/generic/other-files/init" "$ROOT/init"
chmod 0755 "$ROOT/init"
if [ -f "$ROOT/usr/sbin/zwrt-env-init-cfg" ]; then
	chmod 0755 "$ROOT/usr/sbin/zwrt-env-init-cfg"
fi

# Clean transient build artifacts
rm -rf "$ROOT/boot" "$ROOT/tmp"/* "$ROOT/lib/apk/db"/*.post-install* "$ROOT/var/lock"/*.lock

for req in \
	init sbin/init bin/sh \
	usr/sbin/dropbear usr/sbin/dnsmasq \
	sbin/sysupgrade sbin/mtd usr/sbin/flash_erase usr/sbin/nandwrite usr/sbin/nanddump \
	usr/sbin/ubiformat usr/sbin/fw_setenv usr/sbin/fw_printenv usr/bin/usign \
	usr/sbin/zwrt-env-init-cfg \
	etc/board.d/02_network \
	"lib/modules/${LINUX_VER}/spi-zx279133-ssp.ko" \
	"lib/modules/${LINUX_VER}/zx279201.ko" \
	"lib/modules/${LINUX_VER}/npu.ko"; do
	[ -e "$ROOT/$req" ] || { echo "[ERROR] Missing required transit file: /$req" >&2; exit 1; }
done
ls "$ROOT/etc/rc.d"/S*dropbear* "$ROOT/etc/rc.d"/S*network* "$ROOT/etc/rc.d"/S*dnsmasq* >/dev/null

echo "[INFO] Transit rootfs uncompressed size: $(du -sh "$ROOT" | awk '{print $1}')"

(cd "$ROOT" && find . | LC_ALL=C sort | "${HOST_BIN}/cpio" --reproducible -o -H newc -R 0:0 > "$WORK/initrd.cpio")
"${HOST_BIN}/xz" --check=crc32 --lzma2=dict=1MiB -T0 -f -c "$WORK/initrd.cpio" > "$WORK/initrd.cpio.xz"
"${HOST_BIN}/libdeflate-gzip" -12 -c "$KERNEL_IMG" > "$WORK/kernel.gz"

"${TOPDIR}/scripts/mkits.sh" \
	-D "zte_g7615av5-transit" \
	-o "$WORK/transit.its" \
	-k "$WORK/kernel.gz" \
	-C gzip \
	-d "$DTB_TRANSIT" \
	-i "$WORK/initrd.cpio.xz" \
	-a 0x80200000 -e 0x80200000 \
	-c config-1 \
	-A arm64 -v "$LINUX_VER"

PATH="${LINUX_DIR}/scripts/dtc:${HOST_BIN}:${PATH}" \
	"${HOST_BIN}/mkimage" -f "$WORK/transit.its" "$WORK/transit.itb" >/dev/null

RESCUE_SZ="$(stat -c%s "$WORK/transit.itb")"
echo "[INFO] Built $OUT: ${RESCUE_SZ} bytes (limit 15728640)"
if [ "$RESCUE_SZ" -gt 15728640 ]; then
	echo "[ERROR] Transit FIT exceeds 15 MiB ceiling!" >&2
	exit 1
fi

mkdir -p "$(dirname "$OUT")"
cp -f "$WORK/transit.itb" "$OUT"
"${HOST_BIN}/mkimage" -l "$OUT"
