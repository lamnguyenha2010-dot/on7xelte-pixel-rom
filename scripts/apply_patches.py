#!/usr/bin/env python3
"""Idempotent Pure-Pixel & smoothness patcher for SM-G610F (on7xelte) LineageOS 18.1."""

from __future__ import annotations

import argparse
from pathlib import Path
import re
import sys
import xml.etree.ElementTree as ET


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
    if not content.endswith("\n"):
        content += "\n"
    path.write_text(content, encoding="utf-8", newline="\n")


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

    sf_anchor = 'service call SurfaceFlinger 1008 i32 1'
    if sf_anchor not in text:
        raise RuntimeError(
            f"Missing required SurfaceFlinger anchor ({sf_anchor!r}) in {path}"
        )

    marker = "# Pure-Pixel Smoothness Tuning"
    if marker in text:
        print(f"[SKIP] Pure-Pixel init tuning already present in {path.name}")
        return

    tuning_block = (
        "\n# Pure-Pixel Smoothness Tuning\n"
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
        'on property:sys.boot_completed=1 && property:persist.pixel.init_tuned=""\n'
        "    exec - system system -- /system/bin/settings put global window_animation_scale 0.75\n"
        "    exec - system system -- /system/bin/settings put global transition_animation_scale 0.75\n"
        "    exec - system system -- /system/bin/settings put global animator_duration_scale 0.75\n"
        "    setprop persist.pixel.init_tuned 1\n"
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
    """Harden ADB debug defaults and add LMKD/surfaceflinger smoothness props."""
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

    # Verify required security/debug state exists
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
            ["", "# Pure-Pixel Smoothness & LMKD tuning (Exynos 7870 3GB RAM)"]
            + props_to_append
        )
        changed = True

    if not changed:
        print(f"[SKIP] Smoothness & security props already applied in {path.name}")
        return

    write_lf(path, "\n".join(new_lines) + "\n")
    print(f"[OK] Patched security & smoothness properties in {path.name}")


def patch_lineage_mk(device_dir: Path, with_gapps: bool) -> None:
    """Switch to common_mini_phone.mk, disable AudioFX, and inherit MindTheGapps."""
    path = device_dir / "lineage_on7xelte.mk"
    text = read_lf(path)
    changed = False

    full_mk = "vendor/lineage/config/common_full_phone.mk"
    mini_mk = "vendor/lineage/config/common_mini_phone.mk"
    if full_mk in text:
        text = text.replace(full_mk, mini_mk, 1)
        changed = True
    elif mini_mk not in text:
        raise RuntimeError(f"Missing expected phone config include in {path}")

    if "PRODUCT_MODEL := Samsung Galaxy J7 Prime" in text:
        text = text.replace("PRODUCT_MODEL := Samsung Galaxy J7 Prime", "PRODUCT_MODEL := SM-G610F", 1)
        changed = True

    if "TARGET_EXCLUDES_AUDIOFX := true" not in text:
        text = text.rstrip("\n") + "\n\n# Exclude AudioFX for cleaner/lighter audio pipeline\nTARGET_EXCLUDES_AUDIOFX := true\n"
        changed = True

    gapps_marker = "vendor/gapps/arm/arm-vendor.mk"
    if with_gapps and gapps_marker not in text:
        text = (
            text.rstrip("\n")
            + "\n\n# Pure-Pixel Core GApps (32-bit ARM MindTheGapps rho)\n"
            + "ifeq ($(WITH_GAPPS),true)\n"
            + "$(call inherit-product, vendor/gapps/arm/arm-vendor.mk)\n"
            + "endif\n"
        )
        changed = True

    if not changed:
        print(f"[SKIP] {path.name} already patched")
        return

    write_lf(path, text)
    print(f"[OK] Patched {path.name} (common_mini_phone + AudioFX off + GApps hook)")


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

    # Validate incoming XML before modifying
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
        print(f"[SKIP] Pure-Pixel overlay resources already present in {path.name}")
        return

    closing_tag = "</resources>"
    if closing_tag not in text:
        raise RuntimeError(f"Missing {closing_tag!r} in {path}")

    insertion = (
        "\n    <!-- Pure-Pixel UX defaults: Gesture navigation & circular Pixel icons -->\n"
        + "\n".join(f"    {s}" for s in missing_snippets)
        + "\n"
        + closing_tag
    )
    idx = text.rfind(closing_tag)
    updated = text[:idx] + insertion + text[idx + len(closing_tag):]

    # Parse resulting XML to guarantee well-formed output
    ET.fromstring(updated)
    write_lf(path, updated)
    print(f"[OK] Patched Pixel gesture/icon defaults in {path.name}")


def remove_mk_packages(text: str, packages_to_remove: set[str]) -> tuple[str, list[str]]:
    """Remove package names from Makefile += blocks without leaving dangling backslashes."""
    lines = text.splitlines()
    removed: list[str] = []
    out_lines: list[str] = []

    i = 0
    while i < len(lines):
        line = lines[i]
        stripped = line.strip()
        # Detect start of a PRODUCT_PACKAGES += block
        if re.match(r"^PRODUCT_PACKAGES\s*\+=\s*\\$", stripped):
            block_lines = [line]
            i += 1
            items: list[tuple[str, str]] = []  # (raw_line, pkg_name)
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
            # If every package in the block was removed, drop the empty header too
            continue

        out_lines.append(line)
        i += 1

    return "\n".join(out_lines) + "\n", removed


def patch_debloat_lineage(vendor_lineage_dir: Path) -> None:
    """Remove redundant AOSP/Lineage apps from vendor/lineage/config/common_mobile.mk."""
    path = vendor_lineage_dir / "config" / "common_mobile.mk"
    text = read_lf(path)

    bloat = {"Email", "Exchange2", "Backgrounds", "Eleven", "Etar", "Jelly", "Seedvault"}
    updated, removed = remove_mk_packages(text, bloat)
    if not removed:
        print(f"[SKIP] Redundant Lineage apps already removed from {path.name}")
        return

    # Sanity check: ensure no line ends with backslash followed by blank line or EOF
    updated_lines = updated.splitlines()
    for idx, ln in enumerate(updated_lines):
        if ln.rstrip().endswith("\\"):
            if idx + 1 >= len(updated_lines) or not updated_lines[idx + 1].strip():
                raise RuntimeError(
                    f"Dangling backslash detected at line {idx + 1} in {path}: {ln!r}"
                )

    write_lf(path, updated)
    print(f"[OK] Debloated {len(removed)} Lineage apps in {path.name}: {', '.join(removed)}")


def main() -> int:
    parser = argparse.ArgumentParser(description="Apply Pure-Pixel & smoothness patches for on7xelte.")
    parser.add_argument("--rom-root", required=True, help="Root directory of LineageOS 18.1 source tree")
    parser.add_argument("--with-gapps", type=parse_bool, default=True, help="Include MindTheGapps ARM rho")
    parser.add_argument("--debloat", type=parse_bool, default=True, help="Remove redundant Lineage apps")
    args = parser.parse_args()

    rom_root = Path(args.rom_root).resolve()
    device_dir = rom_root / "device" / "samsung" / "on7xelte"
    vendor_lineage_dir = rom_root / "vendor" / "lineage"

    if not device_dir.is_dir():
        print(f"[ERROR] Device tree not found: {device_dir}", file=sys.stderr)
        return 1

    patch_fstab(device_dir)
    patch_init_rc(device_dir)
    patch_init_power_rc(device_dir)
    patch_system_prop(device_dir)
    patch_lineage_mk(device_dir, with_gapps=args.with_gapps)
    patch_core_overlay_xml(device_dir)

    if args.debloat:
        if not vendor_lineage_dir.is_dir():
            print(f"[ERROR] vendor/lineage not found: {vendor_lineage_dir}", file=sys.stderr)
            return 1
        patch_debloat_lineage(vendor_lineage_dir)
    else:
        print("[SKIP] Lineage debloat disabled via --debloat false")

    print("[DONE] All Pure-Pixel & smoothness patches verified.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
