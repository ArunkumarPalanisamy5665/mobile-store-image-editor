#!/usr/bin/env python3
"""Optional automatic screenshot capture from Android ADB/Emulator or iOS Simulator.

Preserves original images in `store-assets/source/` (never overwrites existing captures).
Usage:
  python3 capture_screenshots.py --out-dir ./store-assets/source --platform auto
"""
from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
from datetime import datetime
from pathlib import Path


def list_adb_devices() -> list[str]:
    if not shutil.which("adb"):
        return []
    res = subprocess.run(["adb", "devices"], capture_output=True, text=True)
    if res.returncode != 0:
        return []
    devices = []
    for line in res.stdout.splitlines()[1:]:
        parts = line.strip().split()
        if len(parts) >= 2 and parts[1] == "device":
            devices.append(parts[0])
    return devices


def list_ios_booted_simulators() -> list[str]:
    if not shutil.which("xcrun"):
        return []
    res = subprocess.run(["xcrun", "simctl", "list", "devices", "booted"], capture_output=True, text=True)
    if res.returncode != 0:
        return []
    sims = []
    for line in res.stdout.splitlines():
        if "(Booted)" in line and "(" in line:
            # Extract UUID
            parts = line.split("(")
            if len(parts) >= 3:
                sims.append(parts[-2].strip(") "))
    return sims


def next_non_clobber_path(out_dir: Path, prefix: str) -> Path:
    out_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    candidate = out_dir / f"{prefix}_{stamp}.png"
    idx = 1
    while candidate.exists():
        candidate = out_dir / f"{prefix}_{stamp}_{idx}.png"
        idx += 1
    return candidate


def capture_android(device_id: str, out_dir: Path) -> Path:
    dest = next_non_clobber_path(out_dir, f"android_{device_id}")
    res = subprocess.run(["adb", "-s", device_id, "exec-out", "screencap", "-p"], capture_output=True)
    if res.returncode != 0 or not res.stdout.startswith(b"\x89PNG"):
        raise RuntimeError(f"ADB screencap failed on {device_id}")
    dest.write_bytes(res.stdout)
    return dest


def capture_ios(udid: str, out_dir: Path) -> Path:
    dest = next_non_clobber_path(out_dir, f"ios_{udid[:8]}")
    res = subprocess.run(["xcrun", "simctl", "io", udid, "screenshot", str(dest)], capture_output=True, text=True)
    if res.returncode != 0:
        raise RuntimeError(f"xcrun simctl screenshot failed on {udid}: {res.stderr}")
    return dest


def main() -> int:
    parser = argparse.ArgumentParser(description="Capture screenshots from connected Android/iOS devices.")
    parser.add_argument("--out-dir", type=Path, default=Path("store-assets/source"))
    parser.add_argument("--platform", choices=["auto", "android", "ios"], default="auto")
    args = parser.parse_args()

    captured: list[str] = []
    if args.platform in ("auto", "android"):
        for dev in list_adb_devices():
            path = capture_android(dev, args.out_dir)
            captured.append(str(path))
            print(f"CAPTURED android: {path}")

    if args.platform in ("auto", "ios"):
        for sim in list_ios_booted_simulators():
            path = capture_ios(sim, args.out_dir)
            captured.append(str(path))
            print(f"CAPTURED ios: {path}")

    if not captured:
        print("NO_ACTIVE_DEVICES: Connect an Android device/emulator (adb) or boot an iOS Simulator.")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
