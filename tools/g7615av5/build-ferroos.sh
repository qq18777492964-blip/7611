#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-only
#
# Local Linux build of FerroOS for ZTE ZXHN G7615AV5 (ZX279133, VID 104).
# Run on Ubuntu 24.04 / Debian 12 from the repository root:
#
#   ./tools/g7615av5/build-ferroos.sh [--deps] [--no-feeds-update] [-j N]
#
# Output: out-g7615av5/ containing the sysupgrade image and initramfs FIT.
set -euo pipefail

TOPDIR="$(cd "$(dirname "$0")/../.." && pwd)"
cd "$TOPDIR"

JOBS="$(nproc)"
DO_DEPS=0
FEEDS_UPDATE=1
while [ $# -gt 0 ]; do
	case "$1" in
		--deps) DO_DEPS=1 ;;
		--no-feeds-update) FEEDS_UPDATE=0 ;;
		-j) shift; JOBS="$1" ;;
		*) echo "unknown arg $1" >&2; exit 2 ;;
	esac
	shift
done

DEV="zte_g7615av5"
OUT="$TOPDIR/out-g7615av5"
GO_BOOT="${GO_BOOT:-/opt/go-bootstrap}"

if [ "$DO_DEPS" -eq 1 ]; then
	sudo apt-get update
	sudo apt-get install -y \
		ack antlr3 asciidoc autoconf automake autopoint binutils bison build-essential \
		bzip2 ccache clang cmake cpio curl device-tree-compiler file flex gawk gettext \
		git gnutls-dev gperf haveged help2man intltool kmod libelf-dev libglib2.0-dev \
		libgmp3-dev libltdl-dev libmpc-dev libmpfr-dev libncurses-dev libpython3-dev \
		libreadline-dev libssl-dev libtool libyaml-dev libz-dev lld llvm mkisofs \
		ninja-build openssl p7zip p7zip-full patch pkgconf python3 python3-nacl libjson-c-dev \
		python3-pip python3-ply python3-docutils python3-pyelftools qemu-utils re2c rsync \
		scons squashfs-tools subversion swig texinfo uglifyjs upx-ucl unzip wget xmlto \
		xxd xz-utils zlib1g-dev zstd
	if [ ! -x "$GO_BOOT/bin/go" ]; then
		GO_VER=1.24.6
		ARCH=$(dpkg --print-architecture)
		curl -fsSL "https://go.dev/dl/go${GO_VER}.linux-${ARCH}.tar.gz" -o /tmp/go.tar.gz
		sudo mkdir -p "$GO_BOOT"
		sudo tar -C "$GO_BOOT" --strip-components=1 -xzf /tmp/go.tar.gz
		rm -f /tmp/go.tar.gz
	fi
fi
[ -x "$GO_BOOT/bin/go" ] || { echo "Missing Go bootstrap at $GO_BOOT (run with --deps)" >&2; exit 1; }

[ "$FEEDS_UPDATE" -eq 1 ] && ./scripts/feeds update -a
./scripts/feeds install -a
python3 -B scripts/zwrt/prepare-ksmbd.py --root "$PWD"
tools/g100s-17n3/prepare-cpufreq.sh
# LuCI is disabled for this target; skip the G100 LuCI feed patches.
tools/g100s-17n3/prepare-ttyd.sh

cp configs/g7615av5-ferroos.defconfig .config
printf 'CONFIG_GOLANG_EXTERNAL_BOOTSTRAP_ROOT="%s"\n' "$GO_BOOT" >> .config
make defconfig

grep -q '^CONFIG_TARGET_zte_zx279133_DEVICE_zte_g7615av5=y$' .config
grep -q '^CONFIG_USE_APK=y$' .config
grep -q '^CONFIG_SIGNED_PACKAGES=y$' .config
grep -q '^CONFIG_PACKAGE_kmod-leds-zx279133-sr=y$' .config
grep -q '^CONFIG_PACKAGE_kmod-mt7915e=y$' .config
grep -q '^CONFIG_PACKAGE_kmod-mt7916-firmware=y$' .config
grep -q '^CONFIG_PACKAGE_zte-fttrd=y$' .config
grep -q '^CONFIG_PACKAGE_zte-wlan-caldata=y$' .config
grep -q '^CONFIG_PACKAGE_uboot-envtools=y$' .config

make -j"$JOBS" download
make -j"$JOBS" || make -j1 V=s

BIN="$TOPDIR/bin/targets/zte/zx279133"
rm -rf "$OUT"
mkdir -p "$OUT"
for f in "$BIN"/*g7615av5*; do
	[ -f "$f" ] && cp -a "$f" "$OUT/"
done
[ -n "$(ls -A "$OUT")" ] || { echo "No G7615AV5 images found in $BIN" >&2; exit 1; }

(cd "$OUT" && sha256sum * > SHA256SUMS.txt)
echo
echo "Build OK -> $OUT"
ls -lh "$OUT"
