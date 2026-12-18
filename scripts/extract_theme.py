#!/usr/bin/env python3
"""Intelligently detect app framework, brand identity, theme colors, fonts, icons,
supported devices/orientations, languages, and tenant configs, plus sample screenshot palettes.

Usage:
  python3 extract_theme.py --project /path/to/app
  python3 extract_theme.py --screenshot screen.png --project /path/to/app --tenant acme
"""
from __future__ import annotations

import argparse
import colorsys
import json
import re
import sys
from pathlib import Path


def rgb_to_hex(rgb: tuple[int, int, int]) -> str:
    return "#{:02X}{:02X}{:02X}".format(*rgb[:3])


def rel_luminance(rgb: tuple[int, int, int]) -> float:
    def lin(c: int) -> float:
        v = c / 255.0
        return v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4

    r, g, b = rgb[:3]
    return 0.2126 * lin(r) + 0.7152 * lin(g) + 0.0722 * lin(b)


def contrast_ratio(c1: tuple[int, int, int], c2: tuple[int, int, int]) -> float:
    l1, l2 = rel_luminance(c1), rel_luminance(c2)
    hi, lo = max(l1, l2), min(l1, l2)
    return (hi + 0.05) / (lo + 0.05)


def darken_or_lighten(rgb: tuple[int, int, int], factor: float) -> tuple[int, int, int]:
    """factor < 1 darkens toward 0; factor > 1 shifts toward 255."""
    if factor <= 1.0:
        f = max(0.0, factor)
        return tuple(max(0, min(255, int(c * f))) for c in rgb[:3])  # type: ignore[return-value]
    t = min(1.0, max(0.0, factor - 1.0))
    return tuple(max(0, min(255, int(c + (255 - c) * t))) for c in rgb[:3])  # type: ignore[return-value]


def median_rgb(samples: list[tuple[int, int, int]]) -> tuple[int, int, int]:
    return tuple(sorted(p[i] for p in samples)[len(samples) // 2] for i in range(3))  # type: ignore[return-value]


def sample_screenshot_palette(img_path: Path) -> dict:
    try:
        from PIL import Image
    except ModuleNotFoundError as exc:
        raise RuntimeError(
            "Pillow is required for --screenshot palette extraction. Install with: pip3 install pillow"
        ) from exc

    with Image.open(img_path) as raw:
        im = raw.convert("RGB")
        w, h = im.size

        top_samples = [
            im.getpixel((int(w * x), int(h * y)))
            for y in (0.014, 0.022)
            for x in (0.10, 0.17, 0.24, 0.76, 0.83, 0.90)
        ]
        top_avg = median_rgb(top_samples)

        bot_samples = [
            im.getpixel((int(w * x), int(h * y)))
            for y in (0.978, 0.986)
            for x in (0.10, 0.18, 0.82, 0.90)
        ]
        bot_avg = median_rgb(bot_samples)

        surf_samples = [
            im.getpixel((int(w * x), int(h * y)))
            for x in (0.03, 0.97)
            for y in (0.45, 0.65, 0.82)
        ]
        surf_avg = median_rgb(surf_samples)

        small = im.resize((180, max(180, int(180 * h / w))), Image.Resampling.BILINEAR)
        quant = small.quantize(colors=24, method=Image.Quantize.MEDIANCUT)
        palette = quant.getpalette() or []
        counts = quant.getcolors() or []

        total_px = sum(c for c, _ in counts) or 1
        swatches = []
        for count, idx in sorted(counts, reverse=True):
            r, g, b = palette[idx * 3 : idx * 3 + 3]
            _, s_val, v_val = colorsys.rgb_to_hsv(r / 255.0, g / 255.0, b / 255.0)
            swatches.append({
                "rgb": (r, g, b),
                "hex": rgb_to_hex((r, g, b)),
                "share": round(count / total_px, 4),
                "sat": round(s_val, 3),
                "val": round(v_val, 3),
            })

        vibrant = [s for s in swatches if s["sat"] >= 0.25 and 0.18 <= s["val"] <= 1.0 and s["share"] >= 0.01]
        if not vibrant:
            vibrant = [s for s in swatches if s["sat"] >= 0.20 and 0.15 <= s["val"] <= 1.0]
        vibrant.sort(key=lambda s: s["sat"] * 0.45 + min(s["share"], 0.25) * 2.2, reverse=True)

        primary_rgb = vibrant[0]["rgb"] if vibrant else top_avg
        secondary_rgb = vibrant[1]["rgb"] if len(vibrant) > 1 else darken_or_lighten(primary_rgb, 1.35)

        is_dark_app = rel_luminance(surf_avg) < 0.25
        top_is_dark = rel_luminance(top_avg) < 0.35

        dark_canvas_start = darken_or_lighten(primary_rgb, 0.20)
        dark_canvas_end = darken_or_lighten(primary_rgb, 0.38)
        light_canvas_start = darken_or_lighten(primary_rgb, 1.94)
        light_canvas_end = darken_or_lighten(primary_rgb, 1.84)

        return {
            "screenshotSize": [w, h],
            "topStripHex": rgb_to_hex(top_avg),
            "topStripLightText": top_is_dark,
            "bottomStripHex": rgb_to_hex(bot_avg),
            "surfaceHex": rgb_to_hex(surf_avg),
            "isDarkApp": is_dark_app,
            "primaryHex": rgb_to_hex(primary_rgb),
            "secondaryHex": rgb_to_hex(secondary_rgb),
            "topSwatches": [{"hex": s["hex"], "share": s["share"], "sat": s["sat"]} for s in swatches[:8]],
            "derivedBackdrop": {
                "darkCanvasGradient": f"linear-gradient(165deg, {rgb_to_hex(dark_canvas_start)} 0%, {rgb_to_hex(dark_canvas_end)} 100%)",
                "darkGlow": f"rgba({primary_rgb[0]},{primary_rgb[1]},{primary_rgb[2]},0.52)",
                "darkHeadline": "#FFFFFF",
                "darkSubtext": "rgba(255,255,255,0.80)",
                "lightCanvasGradient": f"linear-gradient(170deg, {rgb_to_hex(light_canvas_start)} 0%, {rgb_to_hex(light_canvas_end)} 100%)",
                "lightHeadline": rgb_to_hex(darken_or_lighten(primary_rgb, 0.16)),
                "lightSubtext": rgb_to_hex(darken_or_lighten(primary_rgb, 0.34)),
                "brandGradient": f"linear-gradient(160deg, {rgb_to_hex(darken_or_lighten(primary_rgb, 0.72))} 0%, {rgb_to_hex(primary_rgb)} 60%, {rgb_to_hex(secondary_rgb)} 100%)",
            },
        }


def _safe_read(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8", errors="ignore")
    except OSError:
        return ""


def _detect_framework_and_meta(root: Path) -> dict:
    pubspec = root / "pubspec.yaml"
    pkg_json = root / "package.json"
    app_json = root / "app.json"
    android_manifest = root / "android" / "app" / "src" / "main" / "AndroidManifest.xml"
    if not android_manifest.exists():
        android_manifest = root / "app" / "src" / "main" / "AndroidManifest.xml"

    framework = "unknown"
    app_name = root.name
    version = None

    if pubspec.exists():
        framework = "flutter"
        txt = _safe_read(pubspec)
        m_name = re.search(r"(?m)^name:\s*(.+)$", txt)
        m_ver = re.search(r"(?m)^version:\s*(.+)$", txt)
        if m_name:
            app_name = m_name.group(1).strip().strip("\"'")
        if m_ver:
            version = m_ver.group(1).strip().strip("\"'")
    elif pkg_json.exists():
        try:
            pkg = json.loads(_safe_read(pkg_json) or "{}")
            deps = {**pkg.get("dependencies", {}), **pkg.get("devDependencies", {})}
            if "expo" in deps:
                framework = "expo"
            elif "react-native" in deps:
                framework = "react-native"
            app_name = pkg.get("name", app_name)
            version = pkg.get("version")
        except json.JSONDecodeError:
            pass
    elif (root / "ios").exists() or list(root.glob("*.xcodeproj")):
        framework = "ios-native"
    elif android_manifest.exists() or (root / "build.gradle").exists() or (root / "build.gradle.kts").exists():
        framework = "android-native"

    if app_json.exists():
        try:
            aj = json.loads(_safe_read(app_json) or "{}")
            expo = aj.get("expo", aj)
            if isinstance(expo, dict):
                app_name = expo.get("name") or app_name
                version = expo.get("version") or version
        except json.JSONDecodeError:
            pass

    # Prefer real user-facing display name from Info.plist / AndroidManifest.xml over package slug
    for plist in list(root.glob("ios/**/Info.plist"))[:3]:
        txt = _safe_read(plist)
        for key in ("CFBundleDisplayName", "CFBundleName"):
            m = re.search(rf"<key>{key}</key>\s*<string>([^<$]+)</string>", txt)
            if m and m.group(1).strip():
                app_name = m.group(1).strip()
                break
        if app_name != root.name and not app_name.islower():
            break

    if android_manifest.exists():
        m_lbl = re.search(r'android:label="([^"@]+)"', _safe_read(android_manifest))
        if m_lbl and m_lbl.group(1).strip():
            app_name = m_lbl.group(1).strip()

    return {
        "framework": framework,
        "appName": app_name,
        "version": version,
        "hasIos": (root / "ios").exists() or framework == "ios-native" or app_json.exists(),
        "hasAndroid": (root / "android").exists() or android_manifest.exists() or framework == "android-native" or app_json.exists(),
    }


def _detect_devices_and_orientations(root: Path) -> dict:
    supports_ipad = False
    supports_iphone = (root / "ios").exists()
    supports_android_phone = (root / "android").exists() or (root / "app" / "src" / "main" / "AndroidManifest.xml").exists()
    supports_android_tablet = False
    supports_chromebook = False
    supports_wear_os = False
    supports_tv = False
    supports_automotive = False
    orientations = {"portrait"}

    # iOS Info.plist & project.pbxproj & app.json
    for plist in list(root.glob("ios/**/Info.plist")) + list(root.glob("**/Info.plist"))[:3]:
        txt = _safe_read(plist)
        if "UISupportedInterfaceOrientations~ipad" in txt or "TARGETED_DEVICE_FAMILY" in txt:
            supports_ipad = True
        if "UIInterfaceOrientationLandscape" in txt:
            orientations.add("landscape")
    for pbx in list(root.glob("ios/**/*.pbxproj"))[:2]:
        txt = _safe_read(pbxproj := pbx)
        if "TARGETED_DEVICE_FAMILY = \"1,2\"" in txt or "TARGETED_DEVICE_FAMILY = 2" in txt:
            supports_ipad = True

    app_json = root / "app.json"
    if app_json.exists():
        try:
            aj = json.loads(_safe_read(app_json) or "{}")
            expo = aj.get("expo", aj)
            ios_cfg = expo.get("ios", {}) if isinstance(expo, dict) else {}
            if ios_cfg.get("supportsTablet"):
                supports_ipad = True
            ori = expo.get("orientation") if isinstance(expo, dict) else None
            if ori in ("default", "landscape"):
                orientations.add("landscape")
            if expo.get("android"):
                supports_android_phone = True
            if expo.get("ios"):
                supports_iphone = True
        except json.JSONDecodeError:
            pass

    # AndroidManifest form factors
    for manifest in list(root.glob("**/src/main/AndroidManifest.xml"))[:3]:
        txt = _safe_read(manifest)
        if "android.hardware.type.pc" in txt or "supports-screens" in txt and "xlargeScreens=\"true\"" in txt:
            supports_chromebook = True
            supports_android_tablet = True
        if "android.hardware.type.watch" in txt:
            supports_wear_os = True
        if "android.hardware.type.television" in txt or "android.software.leanback" in txt:
            supports_tv = True
        if "android.hardware.type.automotive" in txt:
            supports_automotive = True

    # Flutter responsive/tablet layout hints
    if (root / "pubspec.yaml").exists():
        for dart in list((root / "lib").rglob("*.dart"))[:40] if (root / "lib").exists() else []:
            txt = _safe_read(dart)
            if "MediaQuery" in txt and ("600" in txt or "720" in txt or "tablet" in txt.lower()):
                supports_android_tablet = True
                break

    return {
        "iphone": supports_iphone,
        "ipad": supports_ipad,
        "androidPhone": supports_android_phone,
        "androidTablet": supports_android_tablet,
        "chromebook": supports_chromebook,
        "wearOs": supports_wear_os,
        "androidTv": supports_tv,
        "automotive": supports_automotive,
        "orientations": sorted(orientations),
    }


def _detect_languages_and_tenants(root: Path, tenant_arg: str | None) -> dict:
    languages: set[str] = set()
    for arb in root.rglob("*.arb"):
        m = re.search(r"_([a-z]{2}(?:_[A-Z]{2})?)\.arb$", arb.name)
        if m:
            languages.add(m.group(1))
    for lproj in root.glob("ios/**/*.lproj"):
        code = lproj.stem
        if code != "Base":
            languages.add(code)
    for res_vals in root.glob("android/**/res/values-*"):
        m = re.match(r"values-([a-z]{2}(?:-r[A-Z]{2})?)$", res_vals.name)
        if m:
            languages.add(m.group(1).replace("-r", "_"))
    if not languages:
        languages.add("en")

    # White-label / tenant detection
    tenants: list[str] = []
    env_files = list(root.glob(".env*"))
    active_tenant = tenant_arg
    for ef in env_files:
        txt = _safe_read(ef)
        for key in ("TENANT", "EXPO_PUBLIC_APP_VARIANT", "APP_FLAVOR", "FLAVOR"):
            m = re.search(rf"(?m)^{key}=[\"']?([^\s\"'#]+)", txt)
            if m and m.group(1) not in tenants:
                tenants.append(m.group(1))
                if not active_tenant:
                    active_tenant = m.group(1)

    return {
        "languages": sorted(languages),
        "detectedTenants": tenants,
        "activeTenant": active_tenant,
    }


def _extract_colors_from_theme_files(theme_files: list[str]) -> dict:
    all_hex: list[str] = []
    semantic: dict[str, str] = {}
    hex_re = re.compile(r"#([0-9A-Fa-f]{6})\b|0x[Ff]{2}([0-9A-Fa-f]{6})\b")
    named_re = re.compile(
        r"(primary(?:Color2?|3)?|secondary(?:Color)?|accent(?:Color)?|background(?:Primary|Secondary)?|surface(?:Elevated)?)\s*[:=]\s*(?:const\s+)?(?:Color\(\s*)?(?:#|0x[Ff]{2})([0-9A-Fa-f]{6})",
        re.IGNORECASE,
    )
    for tf in theme_files[:8]:
        txt = _safe_read(Path(tf))
        for m in named_re.finditer(txt):
            key = m.group(1).lower()
            val = "#" + m.group(2).upper()
            if "primarycolor2" in key or "accent" in key or "lightprimary" in key:
                semantic.setdefault("accent", val)
            elif key in ("primarycolor", "primary"):
                semantic["primary"] = val
            elif "primary" in key:
                semantic.setdefault("primary", val)
            elif "secondary" in key:
                semantic.setdefault("secondary", val)
            elif key in ("backgroundprimary", "darkbackground"):
                semantic["background"] = val
            elif "background" in key and "light" not in key:
                semantic.setdefault("background", val)
            elif "surface" in key:
                semantic.setdefault("surface", val)
        for m in hex_re.finditer(txt):
            h = "#" + (m.group(1) or m.group(2)).upper()
            if h not in all_hex:
                all_hex.append(h)
    return {"all": all_hex[:20], "semantic": semantic}


def discover_project_assets(project_root: Path, tenant: str | None = None) -> dict:
    ignore_dirs = {
        "node_modules", "Pods", "build", ".git", "DerivedData", ".gradle",
        "dist", ".dart_tool", ".symlinks", ".idea", "ephemeral",
    }
    fonts: list[str] = []
    theme_files: list[str] = []
    icons: list[str] = []

    for p in project_root.rglob("*"):
        if any(part in ignore_dirs for part in p.parts):
            continue
        if not p.is_file():
            continue
        low = p.name.lower()
        if p.suffix.lower() in {".ttf", ".otf", ".woff2"}:
            fonts.append(str(p))
        elif any(k in low for k in ("color", "theme", "palette")) and p.suffix.lower() in {
            ".ts", ".tsx", ".js", ".jsx", ".xml", ".swift", ".kt", ".dart", ".json"
        }:
            theme_files.append(str(p))
        elif (
            any(k in low for k in ("appicon", "icon-app", "ic_launcher", "icon~ios-marketing", "app_logo", "logo"))
            or "appicon.appiconset" in str(p).lower()
        ) and p.suffix.lower() in {".png", ".svg"}:
            icons.append(str(p))

    def icon_rank(path_str: str) -> tuple[int, int]:
        low = path_str.lower()
        area = 0
        try:
            from PIL import Image
            with Image.open(path_str) as im:
                area = im.size[0] * im.size[1]
        except Exception:
            if low.endswith(".svg"):
                area = 2_000_000
            else:
                return (9, len(path_str))
        # Prefer dedicated app icons (1024x1024 AppIcon / xxxhdpi) over general logos, sorted by highest resolution
        is_app_icon = any(k in low for k in ("appicon", "icon-app", "ic_launcher", "marketing"))
        tier = 0 if is_app_icon and area >= 250_000 else (1 if area >= 250_000 else 2)
        return (tier, -area)

    sorted_themes = sorted(theme_files)[:20]
    color_info = _extract_colors_from_theme_files(sorted_themes)
    return {
        "meta": _detect_framework_and_meta(project_root),
        "supportedDevices": _detect_devices_and_orientations(project_root),
        "localization": _detect_languages_and_tenants(project_root, tenant),
        "fonts": sorted(fonts)[:25],
        "themeFiles": sorted_themes,
        "extractedHexColors": color_info["all"],
        "semanticColors": color_info["semantic"],
        "icons": sorted(icons, key=icon_rank)[:20],
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Extract app metadata, theme palette, devices, and fonts dynamically.")
    parser.add_argument("--screenshot", type=Path, help="Path to an existing app screenshot PNG/JPG")
    parser.add_argument("--project", type=Path, help="Optional project root to discover metadata, fonts, theme files, and icons")
    parser.add_argument("--tenant", type=str, default=None, help="Optional active tenant/flavor override")
    args = parser.parse_args()

    result: dict = {}
    if args.screenshot:
        result["screenshotTheme"] = sample_screenshot_palette(args.screenshot)
    if args.project:
        result["projectAssets"] = discover_project_assets(args.project, tenant=args.tenant)

    if not result:
        parser.error("Provide at least --screenshot or --project")

    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
