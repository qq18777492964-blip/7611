#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Offline contract & syntax tests for G7615AV5 GX-Lite multi-account profile."""

import pathlib
import re
import shutil
import subprocess
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
PKG = ROOT / "package" / "zte" / "gx-multidial"

SHELL_SCRIPTS = [
    PKG / "files" / "etc" / "init.d" / "gx-multidial",
    PKG / "files" / "etc" / "uci-defaults" / "99-gx-lite-web",
    PKG / "files" / "usr" / "lib" / "gx-multidial" / "ip-up",
    PKG / "files" / "usr" / "lib" / "gx-multidial" / "ip-down",
    PKG / "files" / "usr" / "sbin" / "gx-pppoe-ctl",
    PKG / "files" / "usr" / "sbin" / "gx-pon-rotate",
    PKG / "files" / "www" / "gxlite" / "cgi-bin" / "api",
]

ALL_GXLITE_FILES = [
    PKG / "Makefile",
    PKG / "files" / "etc" / "gx-multidial" / "settings.conf",
    PKG / "files" / "etc" / "gx-multidial" / "pppoe_accounts.tsv",
    PKG / "files" / "etc" / "gx-multidial" / "pon_profiles.tsv",
    PKG / "files" / "lib" / "upgrade" / "keep.d" / "gx-multidial",
    PKG / "files" / "www" / "gxlite" / "index.html",
    ROOT / "target" / "linux" / "zte" / "image" / "boards" / "community" / "zte_g7615av5_gxlite.mk",
    ROOT / "configs" / "g7615av5-gx-lite.defconfig",
    ROOT / ".github" / "workflows" / "build-g7615av5-gxlite.yml",
    *SHELL_SCRIPTS,
]

class TestG7615AV5GXLite(unittest.TestCase):
    def test_files_exist_lf_only_and_no_real_credentials(self):
        for p in ALL_GXLITE_FILES:
            self.assertTrue(p.is_file(), f"Missing file: {p}")
            raw = p.read_bytes()
            self.assertNotIn(b"\r", raw, f"CRLF found in {p}")
            text = raw.decode("utf-8")
            if p != pathlib.Path(__file__).resolve():
                # Ensure no non-dummy 11-digit mobile numbers or ZTEG real SNs leak in.
                for m in re.findall(r"\b1[3-9]\d{9}\b", text):
                    self.assertTrue(m.startswith("1380000"), f"Suspicious phone/PPPoE account {m} in {p}")
                for m in re.findall(r"\bZTEG[0-9A-Fa-f]{8}\b", text):
                    self.assertEqual(m, "ZTEG12345678", f"Suspicious SN {m} in {p}")

    def test_shell_scripts_syntax(self):
        sh_bin = shutil.which("sh") or shutil.which("bash")
        if not sh_bin:
            self.skipTest("no sh/bash found on PATH")
        for script in SHELL_SCRIPTS:
            r = subprocess.run([sh_bin, "-n", str(script)], capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, f"Syntax error in {script}: {r.stderr}")

    def test_inline_js_syntax(self):
        node_bin = shutil.which("node")
        if not node_bin:
            self.skipTest("node not found on PATH")
        html = (PKG / "files" / "www" / "gxlite" / "index.html").read_text(encoding="utf-8")
        m = re.search(r"<script>(.*?)</script>", html, re.S)
        self.assertIsNotNone(m, "Missing inline <script> in index.html")
        r = subprocess.run([node_bin, "--check"], input=m.group(1), text=True, capture_output=True)
        self.assertEqual(r.returncode, 0, f"JS syntax error: {r.stderr}")

    def test_board_profile_and_defconfig_invariants(self):
        mk = (ROOT / "target/linux/zte/image/boards/community/zte_g7615av5_gxlite.mk").read_text(encoding="utf-8")
        self.assertIn("define Device/zte_g7615av5_gxlite", mk)
        self.assertIn("$(Device/zte-xgpon-onu-nand-ubi)", mk)
        self.assertIn("DEVICE_DTS := zx279133-zte-g7615av5", mk)
        self.assertIn("KERNEL_SIZE := 15360k", mk)
        self.assertIn("SUPPORTED_DEVICES := zte,g7615av5 zte,zxhn-g7615av5", mk)
        for req in ("gx-multidial", "kmod-macvlan", "kmod-mt7915e", "kmod-mt7916-firmware", "zte-pon-core", "zte-core", "ppp-mod-pppoe", "uhttpd"):
            self.assertIn(req, mk)
        for stripped in ("ferro-web", "zte-fttrd", "zte-miniolt", "strongswan", "zmeshd", "ksmbd-server"):
            self.assertNotIn(f"\t{stripped}", mk)

        cfg = (ROOT / "configs/g7615av5-gx-lite.defconfig").read_text(encoding="utf-8")
        for line in (
            "CONFIG_TARGET_zte_zx279133_DEVICE_zte_g7615av5_gxlite=y",
            "CONFIG_PACKAGE_gx-multidial=y",
            "CONFIG_PACKAGE_kmod-macvlan=y",
            "CONFIG_PACKAGE_kmod-mt7915e=y",
            "CONFIG_PACKAGE_zte-pon-core=y",
            "CONFIG_PACKAGE_zte-core=y",
            "CONFIG_PACKAGE_uhttpd=y",
            "# CONFIG_PACKAGE_ferro-web is not set",
            "# CONFIG_PACKAGE_zte-fttrd is not set",
            "# CONFIG_PACKAGE_strongswan is not set",
            "# CONFIG_PACKAGE_ksmbd-server is not set",
        ):
            self.assertIn(line, cfg)

    def test_workflow_invariants(self):
        wf = (ROOT / ".github/workflows/build-g7615av5-gxlite.yml").read_text(encoding="utf-8")
        self.assertIn("CARGO_BUILD_JOBS: '2'", wf)
        self.assertIn("configs/g7615av5-gx-lite.defconfig", wf)
        self.assertIn("build-transit-itb.sh", wf)
        self.assertIn("mtd_write_strict_g7615av5.c", wf)
        self.assertIn("ferroos-g7615av5-gxlite-zerottl", wf)
        self.assertIn("test_g7615av5_gxlite.py", wf)


if __name__ == "__main__":
    unittest.main()
