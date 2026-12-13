#!/usr/bin/env python3
"""Unit tests for scripts/customize_rom.py."""

from __future__ import annotations

import subprocess
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
SCRIPT_PATH = REPO_ROOT / "scripts" / "customize_rom.py"
sys.path.insert(0, str(REPO_ROOT / "scripts"))

import customize_rom  # noqa: E402


COMMON_MK_SAMPLE = """\
$(call inherit-product-if-exists, vendor/extra/product.mk)
PRODUCT_VERSION_MAJOR = 18
PRODUCT_VERSION_MINOR = 1
LINEAGE_VERSION := $(PRODUCT_VERSION_MAJOR).$(PRODUCT_VERSION_MINOR)-$(shell date -u +%Y%m%d)-$(LINEAGE_BUILDTYPE)-$(LINEAGE_BUILD)
LINEAGE_DISPLAY_VERSION := $(LINEAGE_VERSION)
-include $(WORKSPACE)/build_env/image-auto-bits.mk
"""

BACON_MK_SAMPLE = """\
LINEAGE_TARGET_PACKAGE := $(PRODUCT_OUT)/lineage-$(LINEAGE_VERSION).zip
"""

COMMON_MOBILE_MK_SAMPLE = """\
PRODUCT_PACKAGES += \\
    Email \\
    ExactCalculator \\
    Exchange2

PRODUCT_PACKAGES += \\
    Backgrounds \\
    Eleven \\
    Etar \\
    Jelly \\
    Profiles \\
    Seedvault
"""

CRDROID_MK_SAMPLE = """\
PRODUCT_PACKAGES += \\
    crDroidMusic \\
    crDroidThemesStub \\
    ThemePicker \\
    OmniJaws \\
    OmniStyle \\
    MatLog \\
    QuickAccessWallet \\
    StitchImage
"""

KERNEL_DEFCONFIG_SAMPLE = """\
CONFIG_LOCALVERSION="-SIMPLE-KERNEL_V1.0"
# CONFIG_LOCALVERSION_AUTO is not set
CONFIG_IOSCHED_NOOP=y
CONFIG_IOSCHED_CFQ=y
CONFIG_DEFAULT_CFQ=y
# CONFIG_DEFAULT_NOOP is not set
CONFIG_DEFAULT_IOSCHED="cfq"
CONFIG_DEFAULT_TCP_CONG="westwood"
CONFIG_ZRAM=y
CONFIG_ZRAM_LZ4_COMPRESS=y
# CONFIG_BPF_JIT is not set
"""

FSTAB_SAMPLE = """\
/dev/block/platform/13540000.dwmmc0/by-name/SYSTEM    /system    ext4    ro,errors=panic    wait,recoveryonly
/dev/block/platform/13540000.dwmmc0/by-name/USERDATA  /data      ext4    nosuid,nodev,noatime  latemount,wait,check
"""

INIT_RC_SAMPLE = """\
on boot
    setprop ro.hardware.egl mali
    service call SurfaceFlinger 1008 i32 1
"""

INIT_POWER_RC_SAMPLE = """\
on init
    write /sys/devices/system/cpu/cpu0/cpufreq/interactive/boostpulse_duration 80000
    write /sys/devices/system/cpu/cpu0/cpufreq/interactive/go_hispeed_load 50
    write /sys/devices/system/cpu/cpu0/cpufreq/interactive/hispeed_freq 858000
    write /sys/block/mmcblk0/queue/read_ahead_kb 2048

on property:sys.boot_completed=1
    write /sys/devices/system/cpu/cpu0/cpufreq/interactive/boostpulse_duration 0
    write /sys/devices/system/cpu/cpu0/cpufreq/interactive/go_hispeed_load 85
    write /sys/devices/system/cpu/cpu0/cpufreq/interactive/hispeed_freq 858000
    write /sys/devices/system/cpu/cpu4/cpufreq/interactive/boostpulse_duration 0
    write /sys/devices/system/cpu/cpu4/cpufreq/interactive/go_hispeed_load 85
    write /sys/devices/system/cpu/cpu4/cpufreq/interactive/hispeed_freq 858000
    write /sys/block/mmcblk0/queue/read_ahead_kb 1024
    write /sys/block/mmcblk1/queue/read_ahead_kb 1024
"""

SYSTEM_PROP_SAMPLE = """\
persist.service.adb.enable=1
persist.service.debuggable=1
ro.adb.secure=0
ro.surface_flinger.supports_background_blur=false
"""

LINEAGE_ON7XELTE_MK_SAMPLE = """\
$(call inherit-product, device/samsung/on7xelte/device.mk)
$(call inherit-product, vendor/lineage/config/common_full_phone.mk)
PRODUCT_NAME := lineage_on7xelte
PRODUCT_MODEL := Samsung Galaxy J7 Prime
"""

BOARD_CONFIG_MK_SAMPLE = """\
LOCAL_PATH := device/samsung/on7xelte
TARGET_KERNEL_ARCH := arm64
WITH_DEXPREOPT := true
"""

OVERLAY_CONFIG_XML_SAMPLE = """\
<?xml version="1.0" encoding="utf-8"?>
<resources xmlns:xliff="urn:oasis:names:tc:xliff:document:1.2">
    <bool name="config_showNavigationBar">true</bool>
</resources>
"""


def create_mock_rom_tree(root: Path) -> dict[str, Path]:
    """Create a minimal mock crDroid 11 + on7xelte tree for testing."""
    files = {
        "common_mk": root / "vendor" / "lineage" / "config" / "common.mk",
        "bacon_mk": root / "vendor" / "lineage" / "build" / "tasks" / "bacon.mk",
        "common_mobile_mk": root / "vendor" / "lineage" / "config" / "common_mobile.mk",
        "crdroid_mk": root / "vendor" / "lineage" / "config" / "crdroid.mk",
        "defconfig": root
        / "kernel"
        / "samsung"
        / "exynos7870"
        / "arch"
        / "arm64"
        / "configs"
        / "exynos7870-on7xelteswa_defconfig",
        "fstab": root / "device" / "samsung" / "on7xelte" / "ramdisk" / "fstab.samsungexynos7870",
        "init_rc": root / "device" / "samsung" / "on7xelte" / "ramdisk" / "init.samsungexynos7870.rc",
        "init_power_rc": root / "device" / "samsung" / "on7xelte" / "ramdisk" / "init.power.rc",
        "system_prop": root / "device" / "samsung" / "on7xelte" / "system.prop",
        "lineage_mk": root / "device" / "samsung" / "on7xelte" / "lineage_on7xelte.mk",
        "board_config": root / "device" / "samsung" / "on7xelte" / "BoardConfig.mk",
        "overlay_xml": root
        / "device"
        / "samsung"
        / "on7xelte"
        / "overlay"
        / "frameworks"
        / "base"
        / "core"
        / "res"
        / "res"
        / "values"
        / "config.xml",
    }
    contents = {
        "common_mk": COMMON_MK_SAMPLE,
        "bacon_mk": BACON_MK_SAMPLE,
        "common_mobile_mk": COMMON_MOBILE_MK_SAMPLE,
        "crdroid_mk": CRDROID_MK_SAMPLE,
        "defconfig": KERNEL_DEFCONFIG_SAMPLE,
        "fstab": FSTAB_SAMPLE,
        "init_rc": INIT_RC_SAMPLE,
        "init_power_rc": INIT_POWER_RC_SAMPLE,
        "system_prop": SYSTEM_PROP_SAMPLE,
        "lineage_mk": LINEAGE_ON7XELTE_MK_SAMPLE,
        "board_config": BOARD_CONFIG_MK_SAMPLE,
        "overlay_xml": OVERLAY_CONFIG_XML_SAMPLE,
    }
    for key, path in files.items():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(contents[key], encoding="utf-8", newline="\n")
    return files


class CustomizeRomTests(unittest.TestCase):
    def test_full_patch_and_idempotency(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            files = create_mock_rom_tree(root)

            cmd = [
                sys.executable,
                str(SCRIPT_PATH),
                "--rom-root",
                str(root),
                "--rom-name",
                "NovaOS",
                "--rom-version",
                "1.0",
                "--kernel-tag",
                "NovaKernel-7870",
                "--maintainer",
                "nhut",
                "--with-gapps",
                "true",
                "--debloat",
                "true",
                "--dexpreopt-mode",
                "boot_and_system_server",
            ]
            res1 = subprocess.run(cmd, capture_output=True, text=True, check=True)
            self.assertEqual(res1.returncode, 0)

            snapshot = {k: p.read_text(encoding="utf-8") for k, p in files.items()}
            extra_mk = root / "vendor" / "extra" / "product.mk"
            self.assertTrue(extra_mk.is_file())
            extra_text = extra_mk.read_text(encoding="utf-8")
            self.assertIn("ro.novaos.name=NovaOS", extra_text)
            self.assertIn("ro.novaos.version=NovaOS-11.0-v1.0", extra_text)
            self.assertIn("ro.novaos.maintainer=nhut", extra_text)
            self.assertIn("ro.adb.secure=1", extra_text)

            # Branding checks
            self.assertIn("LINEAGE_VERSION := NovaOS-11.0-", snapshot["common_mk"])
            self.assertIn("-v1.0", snapshot["common_mk"])
            self.assertIn("LINEAGE_DISPLAY_VERSION := NovaOS-11.0-", snapshot["common_mk"])
            self.assertIn("LINEAGE_TARGET_PACKAGE := $(PRODUCT_OUT)/$(LINEAGE_VERSION).zip", snapshot["bacon_mk"])

            # Kernel checks
            self.assertIn('CONFIG_LOCALVERSION="-NovaKernel-7870"', snapshot["defconfig"])
            self.assertIn("# CONFIG_DEFAULT_CFQ is not set", snapshot["defconfig"])
            self.assertIn("CONFIG_DEFAULT_NOOP=y", snapshot["defconfig"])
            self.assertIn('CONFIG_DEFAULT_IOSCHED="noop"', snapshot["defconfig"])
            self.assertIn("CONFIG_BPF_JIT=y", snapshot["defconfig"])

            # Ramdisk & sysprops
            self.assertIn("/dev/block/zram0", snapshot["fstab"])
            self.assertIn("zramsize=1610612736,max_comp_streams=4", snapshot["fstab"])
            self.assertIn("persist.novaos.init_tuned", snapshot["init_rc"])
            self.assertIn("write /sys/block/mmcblk0/queue/scheduler noop", snapshot["init_rc"])

            # Only boot_completed section in init.power.rc should be patched
            prefix, boot = snapshot["init_power_rc"].split("on property:sys.boot_completed=1")
            self.assertIn("boostpulse_duration 80000", prefix)
            self.assertIn("read_ahead_kb 2048", prefix)
            self.assertEqual(boot.count("boostpulse_duration 40000"), 2)
            self.assertEqual(boot.count("go_hispeed_load 70"), 2)
            self.assertEqual(boot.count("hispeed_freq 1144000"), 2)
            self.assertEqual(boot.count("read_ahead_kb 128"), 2)

            self.assertIn("# persist.service.adb.enable=1", snapshot["system_prop"])
            self.assertIn("ro.adb.secure=1", snapshot["system_prop"])
            self.assertIn("ro.lmk.kill_heaviest_task=true", snapshot["system_prop"])
            self.assertIn("debug.sf.latch_unsignaled=1", snapshot["system_prop"])

            # Device makefiles
            self.assertIn("common_mini_phone.mk", snapshot["lineage_mk"])
            self.assertIn("PRODUCT_MODEL := SM-G610F", snapshot["lineage_mk"])
            self.assertIn("TARGET_DISABLE_BLUR := true", snapshot["lineage_mk"])
            self.assertIn("TARGET_EXCLUDES_AUDIOFX := true", snapshot["lineage_mk"])
            self.assertIn("PRODUCT_SHIPPING_API_LEVEL := 23", snapshot["lineage_mk"])
            self.assertIn("vendor/gapps/arm/arm-vendor.mk", snapshot["lineage_mk"])

            self.assertIn("TARGET_KERNEL_CLANG_COMPILE := false", snapshot["board_config"])
            self.assertIn("WITH_DEXPREOPT_BOOT_IMG_AND_SYSTEM_SERVER_ONLY := true", snapshot["board_config"])

            # Overlay XML valid & populated
            ET.fromstring(snapshot["overlay_xml"])
            self.assertIn("config_navBarInteractionMode", snapshot["overlay_xml"])
            self.assertIn("config_useRoundIcon", snapshot["overlay_xml"])
            self.assertIn("config_icon_mask", snapshot["overlay_xml"])

            # Debloat checks & no dangling backslashes
            self.assertNotIn("Email", snapshot["common_mobile_mk"])
            self.assertNotIn("Seedvault", snapshot["common_mobile_mk"])
            self.assertIn("ExactCalculator", snapshot["common_mobile_mk"])
            self.assertIn("Profiles", snapshot["common_mobile_mk"])
            self.assertNotIn("crDroidMusic", snapshot["crdroid_mk"])
            self.assertNotIn("MatLog", snapshot["crdroid_mk"])
            self.assertIn("ThemePicker", snapshot["crdroid_mk"])
            self.assertIn("StitchImage", snapshot["crdroid_mk"])

            for mk_key in ("common_mobile_mk", "crdroid_mk"):
                lines = snapshot[mk_key].splitlines()
                for idx, line in enumerate(lines):
                    if line.rstrip().endswith("\\"):
                        self.assertTrue(
                            idx + 1 < len(lines) and lines[idx + 1].strip(),
                            f"Dangling backslash in {mk_key} line {idx + 1}",
                        )

            # Run 2: strict idempotency
            res2 = subprocess.run(cmd, capture_output=True, text=True, check=True)
            self.assertEqual(res2.returncode, 0)
            for k, p in files.items():
                self.assertEqual(p.read_text(encoding="utf-8"), snapshot[k], f"{k} changed on 2nd run")
            self.assertEqual(extra_mk.read_text(encoding="utf-8"), extra_text)

    def test_no_gapps_no_debloat_and_dexpreopt_modes(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            files = create_mock_rom_tree(root)

            customize_rom.patch_device_makefiles(
                root / "device" / "samsung" / "on7xelte",
                with_gapps=False,
                dexpreopt_mode="off",
            )
            mk_text = files["lineage_mk"].read_text(encoding="utf-8")
            self.assertNotIn("vendor/gapps", mk_text)
            board_text = files["board_config"].read_text(encoding="utf-8")
            self.assertIn("WITH_DEXPREOPT := false", board_text)
            self.assertIn("WITH_DEXPREOPT_BOOT_IMG_AND_SYSTEM_SERVER_ONLY := false", board_text)

            # Switch dexpreopt_mode to full and verify clean update
            customize_rom.patch_device_makefiles(
                root / "device" / "samsung" / "on7xelte",
                with_gapps=False,
                dexpreopt_mode="full",
            )
            board_text_full = files["board_config"].read_text(encoding="utf-8")
            self.assertNotIn("WITH_DEXPREOPT := false", board_text_full)
            self.assertIn("Full dexpreopt enabled", board_text_full)

            # Verify --debloat false skips common_mobile.mk & crdroid.mk
            res = subprocess.run(
                [
                    sys.executable,
                    str(SCRIPT_PATH),
                    "--rom-root",
                    str(root),
                    "--with-gapps",
                    "false",
                    "--debloat",
                    "false",
                ],
                capture_output=True,
                text=True,
                check=True,
            )
            self.assertEqual(res.returncode, 0)
            self.assertIn("Email", files["common_mobile_mk"].read_text(encoding="utf-8"))
            self.assertIn("crDroidMusic", files["crdroid_mk"].read_text(encoding="utf-8"))

    def test_missing_anchor_raises_error(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            files = create_mock_rom_tree(root)
            files["defconfig"].write_text('CONFIG_LOCALVERSION="-OLD"\n', encoding="utf-8")
            with self.assertRaises(RuntimeError):
                customize_rom.patch_kernel_defconfig(
                    root / "kernel" / "samsung" / "exynos7870", "NovaKernel-7870"
                )


if __name__ == "__main__":
    unittest.main()
