#!/usr/bin/env python3
"""Render an HTML file to PNG/JPEG at exact dimensions via headless Chrome and validate
against the centralized `references/specs_registry.json`.

Preserves 100% backward compatibility with legacy CLI flags (`--html`, `--out`, `--preset`,
`--width`, `--height`, `--scale`, `--max-mb`, `--flatten-alpha`, `--format`, `--quality`, `--chrome`).
"""
from __future__ import annotations

import argparse
import json
import shutil
import struct
import subprocess
import sys
import tempfile
from pathlib import Path

REGISTRY_PATH = Path(__file__).resolve().parent.parent / "references" / "specs_registry.json"

CHROME_CANDIDATES = [
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    "/Applications/Chromium.app/Contents/MacOS/Chromium",
    "/Applications/Google Chrome Canary.app/Contents/MacOS/Google Chrome Canary",
    "/Applications/Brave Browser.app/Contents/MacOS/Brave Browser",
    "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
    "google-chrome",
    "google-chrome-stable",
    "chromium",
    "chromium-browser",
]


def _find_playwright_chrome() -> str | None:
    pw_root = Path.home() / "Library" / "Caches" / "ms-playwright"
    if not pw_root.exists():
        pw_root = Path.home() / ".cache" / "ms-playwright"
    if not pw_root.exists():
        return None
    patterns = [
        "chromium-*/chrome-mac*/Google Chrome for Testing.app/Contents/MacOS/Google Chrome for Testing",
        "chromium-*/chrome-mac*/Chromium.app/Contents/MacOS/Chromium",
        "chromium-*/chrome-linux*/chrome",
    ]
    for pat in patterns:
        matches = sorted(pw_root.glob(pat), reverse=True)
        for m in matches:
            if m.is_file():
                return str(m)
    return None


def load_registry() -> dict:
    return json.loads(REGISTRY_PATH.read_text(encoding="utf-8"))


def resolve_preset(preset_name: str, orientation: str = "portrait") -> dict:
    reg = load_registry()
    aliases = reg.get("legacyAliases", {})
    canonical = aliases.get(preset_name, preset_name)
    presets = reg.get("presets", {})
    if canonical not in presets:
        raise KeyError(f"Unknown preset: {preset_name}")
    spec = dict(presets[canonical])
    spec["presetId"] = canonical
    if orientation == "landscape":
        if not spec.get("supportsLandscape"):
            raise ValueError(f"Preset '{canonical}' does not support landscape orientation.")
        spec["cssWidth"], spec["cssHeight"] = spec["cssHeight"], spec["cssWidth"]
        spec["width"], spec["height"] = spec["height"], spec["width"]
    return spec


def list_all_preset_names() -> list[str]:
    reg = load_registry()
    return sorted(set(reg.get("presets", {}).keys()) | set(reg.get("legacyAliases", {}).keys()))


def resolve_chrome(explicit: str | None) -> str:
    if explicit:
        p = Path(explicit)
        if p.exists():
            return str(p)
        found = shutil.which(explicit)
        if found:
            return found
        raise FileNotFoundError(f"Chrome binary not found: {explicit}")

    for candidate in CHROME_CANDIDATES:
        p = Path(candidate)
        if p.exists():
            return str(p)
        found = shutil.which(candidate)
        if found:
            return found

    pw_chrome = _find_playwright_chrome()
    if pw_chrome:
        return pw_chrome

    raise FileNotFoundError("Could not locate Google Chrome or Chromium. Pass --chrome /path/to/chrome.")


def read_png_dimensions(png_path: Path) -> tuple[int, int]:
    with png_path.open("rb") as f:
        header = f.read(24)
    if len(header) < 24 or header[:8] != b"\x89PNG\r\n\x1a\n":
        raise RuntimeError(f"Invalid PNG output: {png_path}")
    return struct.unpack(">II", header[16:24])


def render_and_verify(
    html_path: Path,
    out_path: Path,
    win_w: int,
    win_h: int,
    scale: int = 2,
    max_mb: float | None = None,
    chrome_bin: str | None = None,
    flatten_alpha: bool = False,
    out_format: str = "png",
    quality: int = 92,
) -> tuple[int, int, float]:
    resolved_chrome = resolve_chrome(chrome_bin)
    out_path.parent.mkdir(parents=True, exist_ok=True)

    with tempfile.TemporaryDirectory(prefix="chrome_store_asset_") as profile_dir:
        raw_png = out_path if out_format == "png" else out_path.with_suffix(".tmp.png")
        cmd = [
            resolved_chrome,
            "--headless=new",
            "--disable-gpu",
            "--no-first-run",
            "--no-default-browser-check",
            f"--user-data-dir={profile_dir}",
            f"--screenshot={raw_png}",
            f"--window-size={win_w},{win_h}",
            f"--force-device-scale-factor={scale}",
            "--hide-scrollbars",
            "--virtual-time-budget=2500",
            f"file://{html_path.resolve()}",
        ]
        res = subprocess.run(cmd, capture_output=True, text=True)
        if res.returncode != 0:
            raise RuntimeError(f"Chrome render failed ({res.returncode}):\n{res.stderr}")

        expected = (win_w * scale, win_h * scale)
        w, h = read_png_dimensions(raw_png)
        if (w, h) != expected:
            raise RuntimeError(
                f"Dimension mismatch for {out_path}: got {w}x{h}, expected {expected[0]}x{expected[1]}"
            )

        if out_format == "jpg" or flatten_alpha:
            try:
                from PIL import Image
            except ModuleNotFoundError as exc:
                raise RuntimeError(
                    "Pillow is required for --flatten-alpha or --format jpg. Install with: pip3 install pillow"
                ) from exc

            with Image.open(raw_png) as im:
                if out_format == "jpg":
                    rgb = Image.new("RGB", im.size, (255, 255, 255))
                    if im.mode in ("RGBA", "LA") or "transparency" in im.info:
                        rgba = im.convert("RGBA")
                        rgb.paste(rgba, mask=rgba.split()[3])
                    else:
                        rgb = im.convert("RGB")
                    rgb.save(out_path, format="JPEG", quality=quality, optimize=True)
                    if raw_png != out_path and raw_png.exists():
                        raw_png.unlink()
                elif flatten_alpha and (im.mode in ("RGBA", "LA") or "transparency" in im.info):
                    rgb = Image.new("RGB", im.size, (255, 255, 255))
                    rgba = im.convert("RGBA")
                    rgb.paste(rgba, mask=rgba.split()[3])
                    rgb.save(out_path, format="PNG", optimize=True)

    size_mb = out_path.stat().st_size / (1024 * 1024)
    if max_mb is not None and size_mb > max_mb:
        raise RuntimeError(f"File too large for {out_path}: {size_mb:.2f} MB > limit {max_mb} MB")

    return w, h, size_mb


def main() -> int:
    parser = argparse.ArgumentParser(description="Render store HTML asset to exact PNG/JPEG dimensions.")
    parser.add_argument("--html", required=True, type=Path)
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--preset", choices=list_all_preset_names(), help="Optional target store preset")
    parser.add_argument("--orientation", choices=["portrait", "landscape"], default="portrait")
    parser.add_argument("--width", type=int, help="CSS viewport width (overrides preset)")
    parser.add_argument("--height", type=int, help="CSS viewport height (overrides preset)")
    parser.add_argument("--scale", type=int, help="Device scale factor (1 or 2)")
    parser.add_argument("--max-mb", type=float, help="Optional max output size in MB")
    parser.add_argument("--flatten-alpha", action="store_true", help="Strip alpha channel (required for iOS & Play screenshots)")
    parser.add_argument("--format", choices=["png", "jpg"], default="png", help="Output image format")
    parser.add_argument("--quality", type=int, default=92, help="JPEG quality (1-100)")
    parser.add_argument("--chrome", default=None, help="Explicit Chrome/Chromium executable path")
    args = parser.parse_args()

    if args.preset:
        spec = resolve_preset(args.preset, args.orientation)
        pw, ph, pscale = spec["cssWidth"], spec["cssHeight"], spec["scale"]
        pmax, pflat = spec["maxFileSizeMB"], not spec["allowAlpha"]
    else:
        pw, ph, pscale, pmax, pflat = (None, None, 2, None, False)

    win_w = args.width if args.width is not None else pw
    win_h = args.height if args.height is not None else ph
    scale = args.scale if args.scale is not None else pscale
    max_mb = args.max_mb if args.max_mb is not None else pmax
    flatten_alpha = args.flatten_alpha or pflat

    if win_w is None or win_h is None:
        parser.error("Provide --preset or both --width and --height")

    w, h, mb = render_and_verify(
        args.html,
        args.out,
        win_w,
        win_h,
        scale=scale,
        max_mb=max_mb,
        chrome_bin=args.chrome,
        flatten_alpha=flatten_alpha,
        out_format=args.format,
        quality=args.quality,
    )
    print(f"OK {args.out}: {w}x{h} px ({mb:.2f} MB)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
