#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Offline verification suite for the ZTE ZXHN G7611V2 FerroOS port."""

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
        # Prefer Git's POSIX sh over WSL shim on Windows if needed.
        if os.name == "nt" and name == "sh" and "system32" in found.lower():
            pass
        else:
            return found
    if os.name == "nt":
        cand = pathlib.Path(r"C:\Program Files\Git\usr\bin") / f"{name}.exe"
        if cand.is_file():
            return str(cand)
    raise RuntimeError(f"Required host tool not found: {name}")


class G7611V2PortTests(unittest.TestCase):
    def test_dts_invariants(self):
        dts = (REPO_ROOT / "target/linux/zte/files/arch/arm64/boot/dts/zte/zx279133-zte-g7611v2.dts").read_text(encoding="utf-8")
        for needle in (
            'compatible = "zte,g7611v2"',
            "board_info_id = <0x51>;",
            "i2c1 = &fttr_i2c;",
            "zte,miniolt-only;",
            "zte,companion-port;",
            "zte,companion-fttr;",
            "reg = <0x01700000 0x01000000>;",
            "reg = <0x02700000 0x0d800000>;",
            "reg = <0x0ff00000 0x00100000>;",
        ):
            self.assertIn(needle, dts, f"missing DTS invariant: {needle}")
        self.assertNotIn("zte,companion-lan", dts)

        # Ensure factory/calibration/BBT partitions remain read-only.
        for label in ("u-boot", "others", "parameter tags", "wlan", "usercfg", "middle", "bbt_reserved"):
            m = re.search(rf'label = "{re.escape(label)}";\s*reg = <[^>]+>;\s*([^}}]+)', dts)
            self.assertIsNotNone(m, f"missing partition {label}")
            self.assertIn("read-only;", m.group(1), f"partition {label} must stay read-only")

        # Ensure 1300/1400 MHz CPU OPPs are disabled (1200 MHz hard ceiling).
        for opp in ("opp-1300000000", "opp-1400000000"):
            m = re.search(rf'{opp}\s*\{{\s*status = "disabled";\s*\}};', dts)
            self.assertIsNotNone(m, f"CPU OPP {opp} must stay disabled")

    def test_zx279201_patch_stack_zero_fuzz_zero_offset(self):
        patch_bin = _find_git_tool("patch")
        patches_dir = REPO_ROOT / "target/linux/zte/patches-7.3"
        patches = sorted(patches_dir.glob("*.patch"))
        rx = re.compile(
            r"--- (?:a/drivers/mfd/zx279201\.c|/dev/null)\n\+\+\+ b/drivers/mfd/zx279201\.c\n(?:(?!^--- |^diff --git ).*\n)*",
            re.M,
        )
        applied = []
        with tempfile.TemporaryDirectory(prefix="g7611v2_patch_") as td:
            for p in patches:
                txt = p.read_text(encoding="utf-8", errors="ignore").replace("\r\n", "\n")
                m = rx.search(txt)
                if not m:
                    continue
                res = subprocess.run(
                    [patch_bin, "-p1", "-f", "-F", "0", "--binary"],
                    input=m.group(0).encode("utf-8"),
                    cwd=td,
                    capture_output=True,
                )
                so = res.stdout.decode("utf-8", "replace")
                se = res.stderr.decode("utf-8", "replace")
                self.assertEqual(res.returncode, 0, f"{p.name} failed:\n{so}\n{se}")
                self.assertNotIn("offset", (so + se).lower(), f"{p.name} applied with offset:\n{so}\n{se}")
                self.assertNotIn("fuzz", (so + se).lower(), f"{p.name} applied with fuzz:\n{so}\n{se}")
                self.assertNotIn("failed", (so + se).lower(), f"{p.name} failed hunk:\n{so}\n{se}")
                applied.append(p.name)

            patched_c = (pathlib.Path(td) / "drivers/mfd/zx279201.c").read_text(encoding="utf-8")
            self.assertIn("bool miniolt_only;", patched_c)
            self.assertIn("phy_interface_t rj45_iface = PHY_INTERFACE_MODE_NA;", patched_c)
            self.assertIn('miniolt_only=1\\n', patched_c)
            self.assertIn("bus->miniolt_only = miniolt_only;", patched_c)
            self.assertIn("if (!miniolt_only) {", patched_c)
            self.assertIn("en_serdes = miniolt_serdes > 0 && !miniolt_only;", patched_c)

        # Verify every @@ hunk header count in 761 matches the actual hunk body lines.
        p761_lines = (patches_dir / "761-mfd-zx279201-miniolt-only.patch").read_text(encoding="utf-8").splitlines()
        i = 0
        hunk_count = 0
        while i < len(p761_lines):
            hm = re.match(r"^@@ -(\d+),(\d+) \+(\d+),(\d+) @@", p761_lines[i])
            if hm:
                _, oc, _, nc = map(int, hm.groups())
                j = i + 1
                old_c = new_c = 0
                while j < len(p761_lines) and not p761_lines[j].startswith("@@"):
                    ch = p761_lines[j][:1]
                    if ch == " ":
                        old_c += 1
                        new_c += 1
                    elif ch == "-":
                        old_c += 1
                    elif ch == "+":
                        new_c += 1
                    j += 1
                self.assertEqual((oc, nc), (old_c, new_c), f"761 hunk header mismatch at line {i+1}")
                hunk_count += 1
                i = j
            else:
                i += 1
        self.assertEqual(hunk_count, 6)

        self.assertIn("761-mfd-zx279201-miniolt-only.patch", applied)
        self.assertGreaterEqual(len(applied), 10)

    def test_shell_scripts_syntax_and_02_network_topology(self):
        sh_bin = _find_git_tool("sh")
        scripts = [
            "target/linux/zte/zx279133/base-files/etc/board.d/02_network",
            "target/linux/zte/zx279133/base-files/etc/uci-defaults/95-g7611v2-defaults",
            "target/linux/zte/zx279133/base-files/etc/uci-defaults/97-g100-zx201-conduit",
            "target/linux/zte/zx279133/base-files/lib/preinit/05_zte_ubi_overlay_prepare",
            "tools/g7611v2/build-ferroos.sh",
        ]
        for rel in scripts:
            p = REPO_ROOT / rel
            self.assertTrue(p.is_file(), f"missing script {rel}")
            res = subprocess.run([sh_bin, "-n", str(p)], capture_output=True, text=True)
            self.assertEqual(res.returncode, 0, f"sh -n failed for {rel}: {res.stderr}")

        net_script = (REPO_ROOT / "target/linux/zte/zx279133/base-files/etc/board.d/02_network").read_text(encoding="utf-8")
        # Extract discover_direct_ports and test both G7611V2 and G100 companion DT layouts.
        with tempfile.TemporaryDirectory(prefix="g7611v2_net_") as td:
            def run_case(flags, ge_ports, nppt_label="eth0"):
                dt = pathlib.Path(td) / "nppt"
                shutil.rmtree(dt, ignore_errors=True)
                (dt / "ge-ports").mkdir(parents=True)
                (dt / "label").write_bytes(nppt_label.encode("ascii") + b"\x00")
                for fl in flags:
                    (dt / fl).write_bytes(b"")
                for reg, lbl in ge_ports.items():
                    pd = dt / "ge-ports" / f"port@{reg}"
                    pd.mkdir()
                    (pd / "label").write_bytes(lbl.encode("ascii") + b"\x00")
                dt_posix = dt.as_posix()
                snippet = (
                    net_script.split("board_config_update")[0]
                    .replace(". /lib/functions/uci-defaults.sh\n", "")
                    .replace(". /lib/functions/system.sh\n", "")
                    .replace(
                        'NPPT_DT="/proc/device-tree/soc/ethernet@19000000"',
                        f'NPPT_DT="{dt_posix}"',
                    )
                )
                snippet += '\ndiscover_direct_ports\necho ""\n'
                env = os.environ.copy()
                env["PATH"] = str(pathlib.Path(sh_bin).parent) + os.pathsep + env.get("PATH", "")
                r = subprocess.run([sh_bin, "-c", snippet], env=env, capture_output=True, text=True)
                self.assertEqual(r.returncode, 0, r.stderr)
                return r.stdout.strip()

            g7611_out = run_case(
                ["zte,direct-multi-port", "zte,companion-port", "zte,companion-fttr", "zte,companion-miniolt"],
                {0: "lan1", 1: "lan2", 2: "lan3", 3: "lan4"},
            )
            self.assertEqual(g7611_out, "|lan1 lan2 lan3 lan4")

            g100_out = run_case(
                ["zte,direct-multi-port", "zte,companion-lan", "zte,companion-port", "zte,companion-fttr"],
                {0: "lan5", 1: "lan2", 2: "lan3", 3: "lan4"},
            )
            self.assertEqual(g100_out, "|lan1 lan2 lan3 lan4 lan5")

        self.assertIn('zte,companion-port" ] || [ -e "$NPPT_DT/zte,companion-fttr"', net_script)
        conduit = (REPO_ROOT / "target/linux/zte/zx279133/base-files/etc/uci-defaults/97-g100-zx201-conduit").read_text(encoding="utf-8")
        self.assertIn("zte,g7611v2|zte,zxhn-g7611v2", conduit)
        ubi_guard = (REPO_ROOT / "target/linux/zte/zx279133/base-files/lib/preinit/05_zte_ubi_overlay_prepare").read_text(encoding="utf-8")
        self.assertIn("zte,g7611v2|zte,zxhn-g7611v2", ubi_guard)

    def test_build_ci_defconfig_and_mk_consistency(self):
        wf = (REPO_ROOT / ".github/workflows/build-g7611v2.yml").read_text(encoding="utf-8")
        sh = (REPO_ROOT / "tools/g7611v2/build-ferroos.sh").read_text(encoding="utf-8")
        cfg = (REPO_ROOT / "configs/g7611v2-ferroos.defconfig").read_text(encoding="utf-8")
        mk = (REPO_ROOT / "target/linux/zte/image/boards/community/zte_g7611v2.mk").read_text(encoding="utf-8")
        pon_mk = (REPO_ROOT / "target/linux/zte/image/pon-onus.mk").read_text(encoding="utf-8")

        self.assertNotIn("TARGET_DEVICE_zte_zx279133_DEVICE_zte_g7611v2", wf)
        self.assertIn("TARGET_zte_zx279133_DEVICE_zte_g7611v2", wf)
        self.assertIn("CONFIG_TARGET_zte_zx279133_DEVICE_zte_g7611v2=y", cfg)
        self.assertIn("CONFIG_TARGET_zte_zx279133_DEVICE_zte_g7611v2=y", sh)

        for pkg in ("kmod-mt7915e", "kmod-mt7916-firmware", "kmod-zte-zx279201", "zte-miniolt"):
            self.assertIn(f"PACKAGE_{pkg}", wf)
            self.assertIn(f"CONFIG_PACKAGE_{pkg}=y", cfg)
            self.assertIn(pkg, mk)
        # zte-fttrd is inherited via ZTE_ONU_COMMON_PACKAGES ($(Device/zte-xgpon-onu-nand-ubi)).
        self.assertIn("PACKAGE_zte-fttrd", wf)
        self.assertIn("CONFIG_PACKAGE_zte-fttrd=y", cfg)
        self.assertIn("CONFIG_PACKAGE_zte-fttrd=y", sh)
        self.assertIn("zte-fttrd", pon_mk)
        # zte-wlan-caldata is selected via DEVICE_PACKAGES in zte_g7611v2.mk during make defconfig.
        self.assertIn("PACKAGE_zte-wlan-caldata", wf)
        self.assertIn("CONFIG_PACKAGE_zte-wlan-caldata=y", sh)
        self.assertIn("zte-wlan-caldata", mk)
        # Anti-brick image metadata and read-only env inspection tools.
        self.assertIn("DEVICE_COMPAT_VERSION := 1.0", mk)
        self.assertIn("KERNEL_SIZE := 15360k", mk)
        self.assertIn("uboot-envtools", mk)

    def test_rust_source_contracts(self):
        checks = {
            "package/zte/zte-rs/crates/zte-hal/src/boards.rs": [
                "pub const BOARD_G7611V2",
                "default_role: PortRole::LanOrWan",
                "fn g7611v2_board_profile_matches_dts_hardware()",
            ],
            "package/zte/zte-rs/crates/zte-ota/src/board.rs": [
                '"zte,g7611v2" => "ZTE ZXHN G7611V2"',
                '"{} MiB UBI layout (G7611V2, compat 1.0)"',
            ],
            "package/zte/zte-rs/crates/zte-npu-ctl/src/fttr.rs": [
                "G7611v2,",
                'Self::G7611v2 => "g7611v2"',
                "FttrBoardId::G7611v2 => Self::build_17n3(FttrBoardId::G7611v2, 81, true)",
            ],
            "package/zte/zte-rs/crates/zte-pon-core/src/pon_shm/samplers.rs": [
                "pub fn sample_zx201_into_with_lan(",
                "if companion_lan {",
            ],
            "package/zte/zte-rs/crates/zte-pon-core/src/pon_shm/engine.rs": [
                "sample_zx201_into_with_lan(",
                '"mt7996_phy0.0" | "mt7915_phy0" | "mt7916_phy0"',
                'let lan1_cap = if is_g7611v2 { "1G" } else { "2.5G" };',
            ],
            "package/zte/zte-rs/crates/ferro-apid/src/snapshot.rs": [
                "pub wifi_mlo_supported: bool,",
                "non_cma_ram_mib: 407.44,",
                "FttrBoardId::G7611v2",
                "lan_port_count: 4,",
                "lan1_max_speed_mbps: 1000,",
                "fn detect_g7611v2_reports_honest_wifi6_4x1g_and_fttr_capabilities()",
            ],
            "package/zte/zte-rs/crates/ferro-apid/src/setup_wizard/optimize.rs": [
                "pub(super) fn plan_wifi_optimize_ops_with_eht(",
                'if wifi_eht_supported { "EHT160" } else { "HE160" }',
            ],
            "package/zte/zte-rs/crates/ferro-apid/src/domains_net/wan/interfaces_set.rs": [
                '"SFP_COMBO_UNSUPPORTED"',
            ],
        }
        for rel, needles in checks.items():
            txt = (REPO_ROOT / rel).read_text(encoding="utf-8")
            for n in needles:
                self.assertIn(n, txt, f"{rel} missing {n!r}")

    def test_hw_capabilities_yaml_keeps_g100_three_board_contract(self):
        hw = (REPO_ROOT / "docs/ferroos/hw-capabilities.yaml").read_text(encoding="utf-8")
        self.assertNotIn("g7611v2:", hw)


if __name__ == "__main__":
    unittest.main()
