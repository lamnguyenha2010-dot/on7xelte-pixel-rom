#!/usr/bin/env python3
"""Idempotent NovaOS 11 customizer for SM-G610F (on7xelte) on crDroid 7 / Android 11."""

from __future__ import annotations

import argparse
from pathlib import Path
import re
import sys
import xml.etree.ElementTree as ET


DEXPREOPT_MODES = ("boot_and_system_server", "off", "full")


def parse_bool(value: str) -> bool:
    """Parse boolean CLI arguments strictly."""
    normalized = value.strip().lower()
    if normalized in {"true", "1", "yes", "y"}:
        return True
    if normalized in {"false", "0", "no", "n"}:
        return False
    raise argparse.ArgumentTypeError(f"Expected true/false boolean, got: {value!r}")


def read_lf(path: Path) -> str:
    """Read UTF-8 file normalized to LF line endings."""
    if not path.is_file():
        raise FileNotFoundError(f"Expected file not found: {path}")
    return path.read_text(encoding="utf-8").replace("\r\n", "\n")


def write_lf(path: Path, content: str) -> None:
    """Write UTF-8 text using Unix LF line endings."""
    path.parent.mkdir(parents=True, exist_ok=True)
    if not content.endswith("\n"):
        content += "\n"
    path.write_text(content, encoding="utf-8", newline="\n")


def replace_line_exact(
    text: str, pattern: str, replacement: str, description: str, path: Path
) -> tuple[str, bool]:
    """Replace a line matching pattern unless replacement is already active."""
    if re.search(rf"^{re.escape(replacement)}$", text, flags=re.MULTILINE):
        return text, False
    updated, count = re.subn(pattern, replacement, text, count=1, flags=re.MULTILINE)
    if count != 1:
        raise RuntimeError(f"Expected 1 match for {description} in {path}, found {count}")
    return updated, True


def patch_rom_branding(
    rom_root: Path, rom_name: str, rom_version: str, maintainer: str
) -> None:
    """Apply NovaOS branding in vendor/lineage/config/common.mk, bacon.mk, and vendor/extra/product.mk."""
    common_mk = rom_root / "vendor" / "lineage" / "config" / "common.mk"
    text = read_lf(common_mk)

    if "LINEAGE_VERSION" not in text or "LINEAGE_DISPLAY_VERSION" not in text:
        raise RuntimeError(f"Expected LINEAGE_VERSION & LINEAGE_DISPLAY_VERSION in {common_mk}")

    branding_block = (
        "# NovaOS Custom Branding\n"
        f"LINEAGE_VERSION := {rom_name}-11.0-$(shell date -u +%Y%m%d)-$(LINEAGE_BUILD)-v{rom_version}\n"
        f"LINEAGE_DISPLAY_VERSION := {rom_name}-11.0-$(LINEAGE_BUILD)-v{rom_version}\n"
        "# End NovaOS Custom Branding"
    )
    block_re = re.compile(
        r"# NovaOS Custom Branding\n.*?# End NovaOS Custom Branding",
        flags=re.DOTALL,
    )
    match = block_re.search(text)
    if match:
        if match.group(0) != branding_block:
            text = block_re.sub(branding_block, text, count=1)
            write_lf(common_mk, text)
            print(f"[OK] Updated NovaOS branding block in {common_mk.name}")
        else:
            print(f"[SKIP] NovaOS branding already applied in {common_mk.name}")
    else:
        anchor = "-include $(WORKSPACE)/build_env/image-auto-bits.mk"
        if anchor in text:
            text = text.replace(anchor, branding_block + "\n\n" + anchor, 1)
        else:
            text = text.rstrip("\n") + "\n\n" + branding_block + "\n"
        write_lf(common_mk, text)
        print(f"[OK] Patched NovaOS branding block in {common_mk.name}")

    bacon_mk = rom_root / "vendor" / "lineage" / "build" / "tasks" / "bacon.mk"
    if bacon_mk.is_file():
        bacon_text = read_lf(bacon_mk)
        old_pkg = "LINEAGE_TARGET_PACKAGE := $(PRODUCT_OUT)/lineage-$(LINEAGE_VERSION).zip"
        new_pkg = "LINEAGE_TARGET_PACKAGE := $(PRODUCT_OUT)/$(LINEAGE_VERSION).zip"
        if old_pkg in bacon_text:
            bacon_text = bacon_text.replace(old_pkg, new_pkg, 1)
            write_lf(bacon_mk, bacon_text)
            print(f"[OK] Patched custom ZIP filename in {bacon_mk.name}")
        else:
            print(f"[SKIP] Custom ZIP filename already set in {bacon_mk.name}")

    extra_mk = rom_root / "vendor" / "extra" / "product.mk"
    extra_content = (
        "# NovaOS custom identity & security overrides (highest priority)\n"
        "PRODUCT_SYSTEM_DEFAULT_PROPERTIES += \\\n"
        "    ro.adb.secure=1 \\\n"
        f"    ro.novaos.name={rom_name} \\\n"
        f"    ro.novaos.version={rom_name}-11.0-v{rom_version} \\\n"
        f"    ro.novaos.maintainer={maintainer}\n"
    )
    if extra_mk.is_file() and read_lf(extra_mk) == extra_content:
        print(f"[SKIP] {extra_mk} already up to date")
    else:
        write_lf(extra_mk, extra_content)
        print(f"[OK] Wrote {extra_mk}")


def patch_kernel_defconfig(kernel_dir: Path, kernel_tag: str) -> None:
    """Tune Exynos 7870 kernel defconfig: LOCALVERSION, NOOP default I/O, BPF JIT."""
    path = kernel_dir / "arch" / "arm64" / "configs" / "exynos7870-on7xelteswa_defconfig"
    text = read_lf(path)

    required_configs = [
        "CONFIG_ZRAM=y",
        "CONFIG_ZRAM_LZ4_COMPRESS=y",
        "CONFIG_IOSCHED_NOOP=y",
        'CONFIG_DEFAULT_TCP_CONG="westwood"',
    ]
    for cfg in required_configs:
        if not re.search(rf"^{re.escape(cfg)}$", text, flags=re.MULTILINE):
            raise RuntimeError(f"Missing required kernel config {cfg!r} in {path}")

    changed = False
    text, c1 = replace_line_exact(
        text,
        r"^CONFIG_LOCALVERSION=.*$",
        f'CONFIG_LOCALVERSION="-{kernel_tag}"',
        "CONFIG_LOCALVERSION",
        path,
    )
    text, c2 = replace_line_exact(
        text,
        r"^CONFIG_DEFAULT_CFQ=y$",
        "# CONFIG_DEFAULT_CFQ is not set",
        "CONFIG_DEFAULT_CFQ",
        path,
    )
    text, c3 = replace_line_exact(
        text,
        r"^# CONFIG_DEFAULT_NOOP is not set$",
        "CONFIG_DEFAULT_NOOP=y",
        "CONFIG_DEFAULT_NOOP",
        path,
    )
    text, c4 = replace_line_exact(
        text,
        r'^CONFIG_DEFAULT_IOSCHED=.*$',
        'CONFIG_DEFAULT_IOSCHED="noop"',
        "CONFIG_DEFAULT_IOSCHED",
        path,
    )
    text, c5 = replace_line_exact(
        text,
        r"^# CONFIG_BPF_JIT is not set$",
        "CONFIG_BPF_JIT=y",
        "CONFIG_BPF_JIT",
        path,
    )
    changed = any((c1, c2, c3, c4, c5))

    if not changed:
        print(f"[SKIP] Kernel defconfig already tuned in {path.name}")
        return

    write_lf(path, text)
    print(f"[OK] Patched kernel defconfig ({kernel_tag}, noop I/O, BPF JIT) in {path.name}")


def patch_fstab(device_dir: Path) -> None:
    """Enable 1.5 GB ZRAM swap entry in fstab.samsungexynos7870."""
    path = device_dir / "ramdisk" / "fstab.samsungexynos7870"
    text = read_lf(path)
    if "/dev/block/zram0" in text:
        print(f"[SKIP] ZRAM entry already present in {path.name}")
        return

    zram_block = (
        "\n# ZRAM (1.5 GB LZ4 for 3 GB RAM smoothness)\n"
        "/dev/block/zram0                                   none         swap    "
        "defaults                                                                          "
        "zramsize=1610612736,max_comp_streams=4\n"
    )
    write_lf(path, text.rstrip("\n") + "\n" + zram_block)
    print(f"[OK] Patched ZRAM entry in {path.name}")


def patch_init_rc(device_dir: Path) -> None:
    """Configure ZRAM LZ4, VM parameters, eMMC noop scheduler, and 0.75x animations."""
    path = device_dir / "ramdisk" / "init.samsungexynos7870.rc"
    text = read_lf(path)

    sf_anchor = "service call SurfaceFlinger 1008 i32 1"
    if sf_anchor not in text:
        raise RuntimeError(
            f"Missing required SurfaceFlinger anchor ({sf_anchor!r}) in {path}"
        )

    marker = "# NovaOS Exynos 7870 Smoothness Tuning"
    if marker in text:
        print(f"[SKIP] NovaOS init tuning already present in {path.name}")
        return

    tuning_block = (
        f"\n{marker}\n"
        "on boot\n"
        "    write /sys/block/zram0/comp_algorithm lz4\n"
        "    write /proc/sys/vm/page-cluster 0\n"
        "    write /proc/sys/vm/swappiness 100\n"
        "    write /proc/sys/vm/vfs_cache_pressure 80\n"
        "\n"
        "on property:sys.boot_completed=1\n"
        "    swapon_all /vendor/etc/fstab.samsungexynos7870\n"
        "    write /sys/block/mmcblk0/queue/scheduler noop\n"
        "    write /sys/block/mmcblk0/queue/iostats 0\n"
        "    write /sys/block/mmcblk0/queue/add_random 0\n"
        "\n"
        'on property:sys.boot_completed=1 && property:persist.novaos.init_tuned=""\n'
        "    exec - system system -- /system/bin/settings put global window_animation_scale 0.75\n"
        "    exec - system system -- /system/bin/settings put global transition_animation_scale 0.75\n"
        "    exec - system system -- /system/bin/settings put global animator_duration_scale 0.75\n"
        "    setprop persist.novaos.init_tuned 1\n"
    )
    write_lf(path, text.rstrip("\n") + "\n" + tuning_block)
    print(f"[OK] Patched ZRAM/eMMC/animation tuning in {path.name}")


def patch_init_power_rc(device_dir: Path) -> None:
    """Tune interactive governor and eMMC read-ahead ONLY in sys.boot_completed=1."""
    path = device_dir / "ramdisk" / "init.power.rc"
    text = read_lf(path)

    split_anchor = "on property:sys.boot_completed=1"
    if text.count(split_anchor) != 1:
        raise RuntimeError(
            f"Expected exactly one {split_anchor!r} section in {path}"
        )

    prefix, boot_section = text.split(split_anchor, maxsplit=1)

    replacements = [
        ("boostpulse_duration 0", "boostpulse_duration 40000", 2),
        ("go_hispeed_load 85", "go_hispeed_load 70", 2),
        ("hispeed_freq 858000", "hispeed_freq 1144000", 2),
        ("read_ahead_kb 1024", "read_ahead_kb 128", 2),
    ]

    updated_boot = boot_section
    already_patched = True
    for old, new, expected_count in replacements:
        if new in updated_boot and old not in updated_boot:
            continue
        already_patched = False
        found = updated_boot.count(old)
        if found != expected_count:
            raise RuntimeError(
                f"Expected {expected_count} occurrences of {old!r} in boot section of "
                f"{path.name}, found {found}"
            )
        updated_boot = updated_boot.replace(old, new)

    if already_patched:
        print(f"[SKIP] Power/IO tuning already applied in {path.name}")
        return

    write_lf(path, prefix + split_anchor + updated_boot)
    print(f"[OK] Patched interactive governor & eMMC read-ahead in {path.name}")


def patch_system_prop(device_dir: Path) -> None:
    """Harden ADB debug defaults and add LMKD/SurfaceFlinger smoothness props."""
    path = device_dir / "system.prop"
    text = read_lf(path)

    debug_replacements = {
        "persist.service.adb.enable=1": "# persist.service.adb.enable=1",
        "persist.service.debuggable=1": "# persist.service.debuggable=1",
        "ro.adb.secure=0": "ro.adb.secure=1",
    }

    lines = text.splitlines()
    new_lines: list[str] = []
    changed = False
    for line in lines:
        stripped = line.strip()
        if stripped in debug_replacements:
            new_lines.append(debug_replacements[stripped])
            changed = True
        else:
            new_lines.append(line)

    joined = "\n".join(new_lines)
    if "ro.adb.secure=1" not in joined:
        raise RuntimeError(f"Expected ro.adb.secure=0 or ro.adb.secure=1 in {path}")

    extra_props = [
        ("ro.config.low_ram", "false"),
        ("ro.lmk.use_psi", "false"),
        ("ro.lmk.use_minfree_levels", "true"),
        ("ro.lmk.kill_heaviest_task", "true"),
        ("debug.sf.latch_unsignaled", "1"),
        ("persist.sys.ui.hw", "true"),
    ]

    props_to_append: list[str] = []
    for key, val in extra_props:
        if re.search(rf"^\s*{re.escape(key)}\s*=", joined, flags=re.MULTILINE):
            continue
        props_to_append.append(f"{key}={val}")

    if props_to_append:
        new_lines.extend(
            ["", "# NovaOS Smoothness & LMKD tuning (Exynos 7870 3GB RAM)"]
            + props_to_append
        )
        changed = True

    if not changed:
        print(f"[SKIP] Smoothness & security props already applied in {path.name}")
        return

    write_lf(path, "\n".join(new_lines) + "\n")
    print(f"[OK] Patched security & smoothness properties in {path.name}")


def _build_dexpreopt_block(dexpreopt_mode: str) -> str:
    """Return the NovaOS dexpreopt policy Makefile block for BoardConfig.mk."""
    header = "# NovaOS Dexpreopt Policy"
    footer = "# End NovaOS Dexpreopt Policy"
    if dexpreopt_mode == "boot_and_system_server":
        body = (
            "WITH_DEXPREOPT := true\n"
            "WITH_DEXPREOPT_BOOT_IMG_AND_SYSTEM_SERVER_ONLY := true"
        )
    elif dexpreopt_mode == "off":
        body = (
            "WITH_DEXPREOPT := false\n"
            "WITH_DEXPREOPT_BOOT_IMG_AND_SYSTEM_SERVER_ONLY := false"
        )
    elif dexpreopt_mode == "full":
        body = "# Full dexpreopt enabled (uses BoardConfig default WITH_DEXPREOPT := true)"
    else:
        raise ValueError(f"Unsupported dexpreopt_mode: {dexpreopt_mode!r}")
    return f"{header}\n{body}\n{footer}"


def patch_device_makefiles(
    device_dir: Path, with_gapps: bool, dexpreopt_mode: str
) -> None:
    """Configure lineage_on7xelte.mk and BoardConfig.mk for NovaOS on SM-G610F."""
    mk_path = device_dir / "lineage_on7xelte.mk"
    mk_text = read_lf(mk_path)
    mk_changed = False

    full_mk = "vendor/lineage/config/common_full_phone.mk"
    mini_mk = "vendor/lineage/config/common_mini_phone.mk"
    if full_mk in mk_text:
        mk_text = mk_text.replace(full_mk, mini_mk, 1)
        mk_changed = True
    elif mini_mk not in mk_text:
        raise RuntimeError(f"Missing expected phone config include in {mk_path}")

    if "PRODUCT_MODEL := Samsung Galaxy J7 Prime" in mk_text:
        mk_text = mk_text.replace(
            "PRODUCT_MODEL := Samsung Galaxy J7 Prime", "PRODUCT_MODEL := SM-G610F", 1
        )
        mk_changed = True

    if "TARGET_DISABLE_BLUR := true" not in mk_text:
        mk_text = (
            mk_text.rstrip("\n")
            + "\n\n# Disable expensive GPU background blur on Mali-T830\n"
            + "TARGET_DISABLE_BLUR := true\n"
        )
        mk_changed = True

    if "TARGET_EXCLUDES_AUDIOFX := true" not in mk_text:
        mk_text = (
            mk_text.rstrip("\n")
            + "\n\n# Exclude AudioFX for cleaner/lighter audio pipeline\n"
            + "TARGET_EXCLUDES_AUDIOFX := true\n"
        )
        mk_changed = True

    if "PRODUCT_SHIPPING_API_LEVEL :=" not in mk_text:
        mk_text = (
            mk_text.rstrip("\n")
            + "\n\n# Required by crDroid 11 soong_config.mk (SM-G610F launched on Android 6.0.1 / API 23)\n"
            + "PRODUCT_SHIPPING_API_LEVEL := 23\n"
        )
        mk_changed = True

    gapps_marker = "vendor/gapps/arm/arm-vendor.mk"
    if with_gapps and gapps_marker not in mk_text:
        mk_text = (
            mk_text.rstrip("\n")
            + "\n\n# NovaOS Core GApps (32-bit ARM MindTheGapps rho)\n"
            + "ifeq ($(WITH_GAPPS),true)\n"
            + "$(call inherit-product, vendor/gapps/arm/arm-vendor.mk)\n"
            + "endif\n"
        )
        mk_changed = True

    if mk_changed:
        write_lf(mk_path, mk_text)
        print(f"[OK] Patched {mk_path.name} (mini_phone + disable blur + AudioFX off + GApps hook)")
    else:
        print(f"[SKIP] {mk_path.name} already patched")

    board_path = device_dir / "BoardConfig.mk"
    board_text = read_lf(board_path)
    board_changed = False

    clang_flag = "TARGET_KERNEL_CLANG_COMPILE := false"
    if clang_flag not in board_text:
        board_text = (
            board_text.rstrip("\n")
            + "\n\n# Ensure Linux 3.18 kernel compiles with GCC 4.9\n"
            + f"{clang_flag}\n"
        )
        board_changed = True

    desired_block = _build_dexpreopt_block(dexpreopt_mode)
    policy_re = re.compile(
        r"# NovaOS Dexpreopt Policy\n.*?# End NovaOS Dexpreopt Policy",
        flags=re.DOTALL,
    )
    match = policy_re.search(board_text)
    if match:
        if match.group(0) != desired_block:
            board_text = policy_re.sub(desired_block, board_text, count=1)
            board_changed = True
    else:
        board_text = board_text.rstrip("\n") + "\n\n" + desired_block + "\n"
        board_changed = True

    if board_changed:
        write_lf(board_path, board_text)
        print(f"[OK] Patched {board_path.name} (GCC 4.9 + dexpreopt={dexpreopt_mode})")
    else:
        print(f"[SKIP] {board_path.name} already patched (dexpreopt={dexpreopt_mode})")


def patch_core_overlay_xml(device_dir: Path) -> None:
    """Add Pixel gesture navigation and circular icon defaults safely to config.xml."""
    path = (
        device_dir
        / "overlay"
        / "frameworks"
        / "base"
        / "core"
        / "res"
        / "res"
        / "values"
        / "config.xml"
    )
    text = read_lf(path)

    ET.fromstring(text)

    items = [
        ("config_navBarInteractionMode", '<integer name="config_navBarInteractionMode">2</integer>'),
        ("config_useRoundIcon", '<bool name="config_useRoundIcon">true</bool>'),
        (
            "config_icon_mask",
            '<string name="config_icon_mask" translatable="false">'
            "M50,0 C77.6,0 100,22.4 100,50 C100,77.6 77.6,100 50,100 "
            "C22.4,100 0,77.6 0,50 C0,22.4 22.4,0 50,0 Z</string>",
        ),
    ]

    missing_snippets = [snippet for key, snippet in items if f'name="{key}"' not in text]
    if not missing_snippets:
        print(f"[SKIP] NovaOS overlay resources already present in {path.name}")
        return

    closing_tag = "</resources>"
    if closing_tag not in text:
        raise RuntimeError(f"Missing {closing_tag!r} in {path}")

    insertion = (
        "\n    <!-- NovaOS UX defaults: Gesture navigation & circular Pixel icons -->\n"
        + "\n".join(f"    {s}" for s in missing_snippets)
        + "\n"
        + closing_tag
    )
    idx = text.rfind(closing_tag)
    updated = text[:idx] + insertion + text[idx + len(closing_tag):]

    ET.fromstring(updated)
    write_lf(path, updated)
    print(f"[OK] Patched gesture/icon defaults in {path.name}")


def remove_mk_packages(text: str, packages_to_remove: set[str]) -> tuple[str, list[str]]:
    """Remove package names from Makefile += blocks without leaving dangling backslashes."""
    lines = text.splitlines()
    removed: list[str] = []
    out_lines: list[str] = []

    i = 0
    while i < len(lines):
        line = lines[i]
        stripped = line.strip()
        if re.match(r"^PRODUCT_PACKAGES\s*\+=\s*\\$", stripped):
            block_lines = [line]
            i += 1
            items: list[tuple[str, str]] = []
            while i < len(lines):
                cur = lines[i]
                cur_strip = cur.strip()
                if not cur_strip:
                    break
                token = cur_strip.rstrip("\\").strip()
                has_bs = cur_strip.endswith("\\")
                items.append((cur, token))
                i += 1
                if not has_bs:
                    break

            kept: list[tuple[str, str]] = []
            for raw, tok in items:
                if tok in packages_to_remove:
                    removed.append(tok)
                else:
                    kept.append((raw, tok))

            if kept:
                out_lines.append(block_lines[0])
                for idx, (raw, tok) in enumerate(kept):
                    indent = raw[: len(raw) - len(raw.lstrip())]
                    suffix = " \\" if idx < len(kept) - 1 else ""
                    out_lines.append(f"{indent}{tok}{suffix}")
            continue

        out_lines.append(line)
        i += 1

    return "\n".join(out_lines) + "\n", removed


def _debloat_file(path: Path, bloat: set[str]) -> None:
    """Remove bloat packages from a Makefile and verify no dangling backslash remains."""
    text = read_lf(path)
    updated, removed = remove_mk_packages(text, bloat)
    if not removed:
        print(f"[SKIP] Redundant apps already removed from {path.name}")
        return

    updated_lines = updated.splitlines()
    for idx, ln in enumerate(updated_lines):
        if ln.rstrip().endswith("\\"):
            if idx + 1 >= len(updated_lines) or not updated_lines[idx + 1].strip():
                raise RuntimeError(
                    f"Dangling backslash detected at line {idx + 1} in {path}: {ln!r}"
                )

    write_lf(path, updated)
    print(f"[OK] Debloated {len(removed)} packages in {path.name}: {', '.join(removed)}")


def patch_debloat(vendor_lineage_dir: Path) -> None:
    """Remove redundant Lineage/crDroid bloat apps safely."""
    _debloat_file(
        vendor_lineage_dir / "config" / "common_mobile.mk",
        {"Email", "Exchange2", "Backgrounds", "Eleven", "Etar", "Jelly", "Seedvault"},
    )
    crdroid_mk = vendor_lineage_dir / "config" / "crdroid.mk"
    if crdroid_mk.is_file():
        _debloat_file(crdroid_mk, {"crDroidMusic", "MatLog"})


def _validate_identifier(value: str, label: str) -> str:
    cleaned = value.strip()
    if not cleaned or not re.fullmatch(r"[A-Za-z0-9._-]+", cleaned):
        raise ValueError(
            f"Invalid {label} {value!r}: only letters, digits, '.', '_' and '-' are allowed."
        )
    return cleaned


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Apply NovaOS 11 custom branding, kernel, and smoothness patches for on7xelte."
    )
    parser.add_argument("--rom-root", required=True, help="Root directory of crDroid 11.0 source tree")
    parser.add_argument("--rom-name", default="NovaOS", help="Custom ROM name")
    parser.add_argument("--rom-version", default="1.0", help="Custom ROM version")
    parser.add_argument("--kernel-tag", default="NovaKernel-7870", help="Kernel CONFIG_LOCALVERSION tag")
    parser.add_argument("--maintainer", default="on7xelte-builder", help="ROM maintainer name")
    parser.add_argument("--with-gapps", type=parse_bool, default=True, help="Include MindTheGapps ARM rho")
    parser.add_argument("--debloat", type=parse_bool, default=True, help="Remove redundant Lineage/crDroid apps")
    parser.add_argument(
        "--dexpreopt-mode",
        choices=DEXPREOPT_MODES,
        default="boot_and_system_server",
        help="Dexpreopt policy for low-RAM CI runners",
    )
    args = parser.parse_args()

    rom_name = _validate_identifier(args.rom_name, "rom-name")
    rom_version = _validate_identifier(args.rom_version, "rom-version")
    kernel_tag = _validate_identifier(args.kernel_tag, "kernel-tag")
    maintainer = _validate_identifier(args.maintainer, "maintainer")

    rom_root = Path(args.rom_root).resolve()
    device_dir = rom_root / "device" / "samsung" / "on7xelte"
    kernel_dir = rom_root / "kernel" / "samsung" / "exynos7870"
    vendor_lineage_dir = rom_root / "vendor" / "lineage"

    for label, d in (
        ("Device tree", device_dir),
        ("Kernel tree", kernel_dir),
        ("vendor/lineage", vendor_lineage_dir),
    ):
        if not d.is_dir():
            print(f"[ERROR] {label} not found: {d}", file=sys.stderr)
            return 1

    patch_rom_branding(rom_root, rom_name=rom_name, rom_version=rom_version, maintainer=maintainer)
    patch_kernel_defconfig(kernel_dir, kernel_tag=kernel_tag)
    patch_fstab(device_dir)
    patch_init_rc(device_dir)
    patch_init_power_rc(device_dir)
    patch_system_prop(device_dir)
    patch_device_makefiles(
        device_dir, with_gapps=args.with_gapps, dexpreopt_mode=args.dexpreopt_mode
    )
    patch_core_overlay_xml(device_dir)

    if args.debloat:
        patch_debloat(vendor_lineage_dir)
    else:
        print("[SKIP] Debloat disabled via --debloat false")

    print("[DONE] All NovaOS 11 patches verified.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
