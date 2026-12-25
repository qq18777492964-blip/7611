#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Offline verification suite for the ZTE ZXHN G7615AV5 FerroOS port."""

import os
import pathlib
import re
import shutil
import subprocess
import tempfile
import unittest

REPO_ROOT = pathlib.Path(__file__).resolve().parents[2]


def _find_git_tool(name: str) -> str:
    found = shutil.which(name)
    if found:
        if os.name == "nt" and name == "sh" and "system32" in found.lower():
            pass
        else:
            return found
    if os.name == "nt":
        cand = pathlib.Path(r"C:\Program Files\Git\usr\bin") / f"{name}.exe"
        if cand.is_file():
            return str(cand)
    raise RuntimeError(f"Required host tool not found: {name}")


class G7615AV5PortTests(unittest.TestCase):
    def test_dts_invariants(self):
        dts = (
            REPO_ROOT / "target/linux/zte/files/arch/arm64/boot/dts/zte/zx279133-zte-g7615av5.dts"
        ).read_text(encoding="utf-8")
        for needle in (
            'compatible = "zte,g7615av5"',
            "board_info_id = <0x68>;",
            "i2c1 = &fttr_i2c;",
            "i2c2 = &pon_gpon_i2c;",
            "xgpon-apd-gpios = <&gpio2 4 GPIO_ACTIVE_HIGH>;",
            "gpon-txp-gpios = <&gpio4 3 GPIO_ACTIVE_LOW>;",
            "gpon-mux-gpios = <&gpio3 6 GPIO_ACTIVE_HIGH>;",
            "zte,pri-i2c = <&pon_i2c>;",
            "zte,gpon-i2c = <&pon_gpon_i2c>;",
            "zte,companion-lan = <&zx201_lan>;",
            "zte,companion-miniolt;",
            "zte,companion-fttr;",
            "reg = <0x00000000 0x00280000>;",
            'label = "u-boot-env";',
            "reg = <0x00280000 0x00080000>;",
            'linux,default-trigger = "phy0radio";',
            "reg = <0x01700000 0x01000000>;",
            "reg = <0x02700000 0x0d800000>;",
            "reg = <0x0ff00000 0x00100000>;",
        ):
            self.assertIn(needle, dts, f"missing DTS invariant: {needle}")
        self.assertNotIn("zte,miniolt-only", dts)
        self.assertNotIn("phy0tpt", dts)

        # Ensure factory/calibration/BBT partitions remain read-only.
        for label in ("u-boot", "others", "parameter tags", "wlan", "usercfg", "middle", "bbt_reserved"):
            m = re.search(rf'label = "{re.escape(label)}";\s*reg = <[^>]+>;\s*([^}}]+)', dts)
            self.assertIsNotNone(m, f"missing partition {label}")
            self.assertIn("read-only;", m.group(1), f"partition {label} must stay read-only")

        # Ensure 1300/1400 MHz CPU OPPs are disabled (1200 MHz hard ceiling).
        for opp in ("opp-1300000000", "opp-1400000000"):
            m = re.search(rf'{opp}\s*\{{\s*status = "disabled";\s*\}};', dts)
            self.assertIsNotNone(m, f"CPU OPP {opp} must stay disabled")

    def test_shell_scripts_syntax_and_02_network_topology(self):
        sh_bin = _find_git_tool("sh")
        scripts = [
            "target/linux/zte/zx279133/base-files/etc/board.d/02_network",
            "target/linux/zte/zx279133/base-files/etc/uci-defaults/95-g7611v2-defaults",
            "target/linux/zte/zx279133/base-files/etc/uci-defaults/97-g100-zx201-conduit",
            "target/linux/zte/zx279133/base-files/lib/preinit/05_zte_ubi_overlay_prepare",
            "tools/g7615av5/build-ferroos.sh",
        ]
        for rel in scripts:
            p = REPO_ROOT / rel
            self.assertTrue(p.is_file(), f"missing script {rel}")
            res = subprocess.run([sh_bin, "-n", str(p)], capture_output=True, text=True)
            self.assertEqual(res.returncode, 0, f"sh -n failed for {rel}: {res.stderr}")

        bash_bin = _find_git_tool("bash")
        for rel in ["tools/g7615av5/build-transit-itb.sh"]:
            p = REPO_ROOT / rel
            self.assertTrue(p.is_file(), f"missing bash script {rel}")
            res = subprocess.run([bash_bin, "-n", str(p)], capture_output=True, text=True)
            self.assertEqual(res.returncode, 0, f"bash -n failed for {rel}: {res.stderr}")

        net_script = (
            REPO_ROOT / "target/linux/zte/zx279133/base-files/etc/board.d/02_network"
        ).read_text(encoding="utf-8")
        with tempfile.TemporaryDirectory(prefix="g7615av5_net_") as td:
            dt = pathlib.Path(td) / "nppt"
            (dt / "ge-ports").mkdir(parents=True)
            (dt / "label").write_bytes(b"eth0\x00")
            for fl in ("zte,direct-multi-port", "zte,companion-port", "zte,companion-lan", "zte,companion-miniolt", "zte,companion-fttr"):
                (dt / fl).write_bytes(b"")
            for reg, lbl in {1: "lan2", 2: "lan3", 3: "lan4"}.items():
                pd = dt / "ge-ports" / f"port@{reg}"
                pd.mkdir()
                (pd / "label").write_bytes(lbl.encode("ascii") + b"\x00")
            snippet = (
                net_script.split("board_config_update")[0]
                .replace(". /lib/functions/uci-defaults.sh\n", "")
                .replace(". /lib/functions/system.sh\n", "")
                .replace(
                    'NPPT_DT="/proc/device-tree/soc/ethernet@19000000"',
                    f'NPPT_DT="{dt.as_posix()}"',
                )
            )
            snippet += '\ndiscover_direct_ports\necho ""\n'
            env = os.environ.copy()
            env["PATH"] = str(pathlib.Path(sh_bin).parent) + os.pathsep + env.get("PATH", "")
            r = subprocess.run([sh_bin, "-c", snippet], env=env, capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertEqual(r.stdout.strip(), "|lan1 lan2 lan3 lan4")

        ubi_guard = (
            REPO_ROOT / "target/linux/zte/zx279133/base-files/lib/preinit/05_zte_ubi_overlay_prepare"
        ).read_text(encoding="utf-8")
        self.assertIn("zte,g7615av5|zte,zxhn-g7615av5", ubi_guard)
        conduit = (
            REPO_ROOT / "target/linux/zte/zx279133/base-files/etc/uci-defaults/97-g100-zx201-conduit"
        ).read_text(encoding="utf-8")
        self.assertIn("zte,g7615av5|zte,zxhn-g7615av5", conduit)
        defaults = (
            REPO_ROOT / "target/linux/zte/zx279133/base-files/etc/uci-defaults/95-g7611v2-defaults"
        ).read_text(encoding="utf-8")
        self.assertIn("g7615av5", defaults)

    def test_build_ci_defconfig_and_mk_consistency(self):
        wf = (REPO_ROOT / ".github/workflows/build-g7615av5.yml").read_text(encoding="utf-8")
        sh = (REPO_ROOT / "tools/g7615av5/build-ferroos.sh").read_text(encoding="utf-8")
        cfg = (REPO_ROOT / "configs/g7615av5-ferroos.defconfig").read_text(encoding="utf-8")
        mk = (REPO_ROOT / "target/linux/zte/image/boards/community/zte_g7615av5.mk").read_text(encoding="utf-8")
        pon_mk = (REPO_ROOT / "target/linux/zte/image/pon-onus.mk").read_text(encoding="utf-8")

        self.assertIn("TARGET_zte_zx279133_DEVICE_zte_g7615av5", wf)
        self.assertIn("CONFIG_TARGET_zte_zx279133_DEVICE_zte_g7615av5=y", cfg)
        self.assertIn("CONFIG_TARGET_zte_zx279133_DEVICE_zte_g7615av5=y", sh)

        for pkg in (
            "kmod-mt7915e",
            "kmod-mt7916-firmware",
            "kmod-zte-zx279201",
            "kmod-leds-zx279133-sr",
            "zte-miniolt",
            "uboot-envtools",
        ):
            self.assertIn(f"PACKAGE_{pkg}", wf)
            self.assertIn(f"CONFIG_PACKAGE_{pkg}=y", cfg)
            self.assertIn(pkg, mk)
        self.assertIn("PACKAGE_zte-fttrd", wf)
        self.assertIn("CONFIG_PACKAGE_zte-fttrd=y", cfg)
        self.assertIn("zte-fttrd", pon_mk)
        self.assertIn("PACKAGE_zte-wlan-caldata", wf)
        self.assertIn("CONFIG_PACKAGE_zte-wlan-caldata=y", sh)
        self.assertIn("zte-wlan-caldata", mk)
        self.assertIn("DEVICE_COMPAT_VERSION := 1.0", mk)
        self.assertIn("KERNEL_SIZE := 15360k", mk)

    def test_rust_source_contracts(self):
        checks = {
            "package/zte/zte-rs/crates/zte-hal/src/boards.rs": [
                "pub const BOARD_G7615AV5",
                "fn g7615av5_board_profile_matches_dts_hardware()",
            ],
            "package/zte/zte-rs/crates/zte-ota/src/board.rs": [
                '"zte,g7615av5" => "ZTE ZXHN G7615AV5"',
                '"{} MiB UBI layout (G7615AV5, compat 1.0)"',
            ],
            "package/zte/zte-rs/crates/zte-npu-ctl/src/fttr.rs": [
                "G7615av5,",
                'Self::G7615av5 => "g7615av5"',
                "FttrBoardId::G7615av5 => Self::build_17n3(FttrBoardId::G7615av5, 104, true)",
            ],
            "package/zte/zte-rs/crates/ferro-apid/src/snapshot.rs": [
                "pub fn g7615av5() -> Self",
                "FttrBoardId::G7615av5",
                "lan1_max_speed_mbps: 2500,",
                "fn detect_g7615av5_reports_honest_wifi6_2p5g_4port_and_fttr_capabilities()",
            ],
        }
        for rel, needles in checks.items():
            txt = (REPO_ROOT / rel).read_text(encoding="utf-8")
            for n in needles:
                self.assertIn(n, txt, f"{rel} missing {n!r}")

    def test_hw_capabilities_yaml_keeps_g100_three_board_contract(self):
        hw = (REPO_ROOT / "docs/ferroos/hw-capabilities.yaml").read_text(encoding="utf-8")
        self.assertNotIn("g7615av5:", hw)


if __name__ == "__main__":
    unittest.main()
