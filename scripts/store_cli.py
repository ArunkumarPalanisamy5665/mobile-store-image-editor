#!/usr/bin/env python3
"""Unified Store Asset Generator, Validator, and Spec Verifier CLI.

Subcommands:
  generate-all      Generate all required iOS & Android store assets for a project
  ios               Generate iOS App Store screenshots (iPhone / iPad if supported)
  android           Generate Google Play phone screenshots
  tablet            Generate iPad / Android tablet screenshots (requires real tablet captures)
  feature-graphic   Generate Google Play 1024x500 Feature Graphic
  promotional       Generate Apple App Store promotional artwork (header/universal/search)
  validate          Validate existing assets against specs_registry.json & write reports
  list-presets      List all official presets from specs_registry.json
  verify-specs      Verify specification registry freshness & official URLs
"""
from __future__ import annotations

import argparse
import base64
import html
import json
import re
import shutil
import sys
import tempfile
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

from extract_theme import discover_project_assets, sample_screenshot_palette
from render_store_asset import load_registry, render_and_verify, resolve_preset


def _b64_data_uri(file_path: Path, mime: str) -> str:
    data = base64.b64encode(file_path.read_bytes()).decode("ascii")
    return f"data:{mime};base64,{data}"


def _hex_to_rgba(hex_str: str, alpha: float) -> str:
    h = hex_str.lstrip("#")
    if len(h) != 6:
        return f"rgba(14, 165, 233, {alpha})"
    r, g, b = int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
    return f"rgba({r}, {g}, {b}, {alpha})"


def _lighten_hex(hex_str: str, mix: float = 0.88) -> str:
    h = hex_str.lstrip("#")
    if len(h) != 6:
        return "#F4F8FB"
    r, g, b = int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
    nr = int(r + (255 - r) * mix)
    ng = int(g + (255 - g) * mix)
    nb = int(b + (255 - b) * mix)
    return f"#{nr:02x}{ng:02x}{nb:02x}"


def _sanitize_headline_html(raw: str) -> str:
    """Allow only <br> and <em>...</em> tags inside headlines while escaping everything else."""
    escaped = html.escape(raw)
    escaped = escaped.replace("&lt;br&gt;", "<br>").replace("&lt;br/&gt;", "<br>").replace("&lt;br /&gt;", "<br>")
    escaped = escaped.replace("&lt;em&gt;", "<em>").replace("&lt;/em&gt;", "</em>")
    return escaped


def _font_face_css(fonts: list[str]) -> tuple[str, str]:
    if not fonts:
        return "", "-apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif"
    upright = [Path(f) for f in fonts if Path(f).exists() and "italic" not in Path(f).stem.lower()]
    picked = (upright or [Path(f) for f in fonts if Path(f).exists()])[:5]
    if not picked:
        return "", "-apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif"
    rules = []
    for fp in picked:
        ext = fp.suffix.lower().lstrip(".")
        mime = "font/woff2" if ext == "woff2" else ("font/otf" if ext == "otf" else "font/ttf")
        fmt = "woff2" if ext == "woff2" else ("opentype" if ext == "otf" else "truetype")
        uri = _b64_data_uri(fp, mime)
        stem = fp.stem.lower()
        weight = "800" if any(k in stem for k in ("extrabold", "black", "heavy")) else (
            "700" if "bold" in stem else ("600" if "semibold" in stem else ("500" if "medium" in stem else "400"))
        )
        rules.append(
            f"@font-face {{ font-family: 'AppBrandFont'; src: url('{uri}') format('{fmt}'); font-weight: {weight}; font-display: block; }}"
        )
    return "\n".join(rules), "'AppBrandFont', -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif"


def _default_caption(app_name: str, idx: int, src_path: Path) -> tuple[str, str]:
    stem = re.sub(r"^\d+[_-]?", "", src_path.stem).replace("_", " ").replace("-", " ").strip()
    if stem and not stem.lower().startswith("android ") and not stem.lower().startswith("ios "):
        words = stem.split()
        if len(words) >= 2:
            head = f"{' '.join(words[:-1]).title()}<br><em>{words[-1].title()}</em>"
        else:
            head = f"{app_name}<br><em>{stem.title()}</em>"
        return head, "Fast, clear workflows built for everyday operations."
    defaults = [
        ("Everything under<br><em>control</em>", "Real-time overview of your operations and key metrics."),
        ("Live insights<br><em>at a glance</em>", "Track performance, trends, and daily totals effortlessly."),
        ("Payments tracked<br><em>in real time</em>", "Review every transaction, method, and status in one place."),
        ("Instant digital<br><em>receipts</em>", "Clear payment breakdowns ready to verify and share."),
        ("Manage accounts<br><em>with ease</em>", "Search, filter, and inspect every record in seconds."),
        ("Complete details<br><em>one tap away</em>", "Access customer, device, and status info instantly."),
        ("Fast, guided<br><em>workflows</em>", "Complete daily tasks in clear, step-by-step screens."),
        ("Designed for<br><em>day and night</em>", "Full light and dark mode support for comfortable viewing."),
    ]
    return defaults[(idx - 1) % len(defaults)]


def _load_captions(captions_path: Path | None, input_dir: Path | None) -> dict:
    candidates = [captions_path] if captions_path else []
    if input_dir:
        candidates.extend([input_dir / "captions.json", input_dir.parent / "captions.json"])
    for c in candidates:
        if c and c.exists():
            try:
                return json.loads(c.read_text(encoding="utf-8"))
            except Exception:
                pass
    return {}


def _resolve_caption(captions: dict, kind: str, idx: int, src_path: Path, app_name: str) -> tuple[str, str]:
    items = captions.get(kind) or captions.get("screens") or []
    # Match by filename stem first, then by 1-based index
    for item in items:
        if isinstance(item, dict) and item.get("match") and item["match"] in src_path.name:
            return item.get("headline", ""), item.get("subline", "")
    if 0 <= idx - 1 < len(items):
        item = items[idx - 1]
        if isinstance(item, dict):
            return item.get("headline", ""), item.get("subline", "")
    return _default_caption(app_name, idx, src_path)


def _build_screenshot_html(
    spec: dict,
    screenshot_path: Path,
    headline: str,
    subline: str,
    theme: dict,
    font_css: str,
    font_family: str,
    app_name: str,
    icon_path: Path | None = None,
    framed: bool = True,
    theme_mode: str = "light",
    clean_status_bar: bool = True,
) -> str:
    from PIL import Image

    w, h = spec["cssWidth"], spec["cssHeight"]
    is_landscape = w > h
    is_tablet = spec["category"] in ("ipad", "tablet-7-inch", "tablet-10-inch")
    frame = spec.get("frame", "pixel-7")

    with Image.open(screenshot_path) as im:
        src_w, src_h = im.size

    ext = screenshot_path.suffix.lower().lstrip(".")
    img_mime = "image/jpeg" if ext in ("jpg", "jpeg") else "image/png"
    img_uri = _b64_data_uri(screenshot_path, img_mime)

    if not framed:
        return f"""<!DOCTYPE html><html><head><meta charset="utf-8"><style>
*{{box-sizing:border-box;margin:0;padding:0}}
body{{width:{w}px;height:{h}px;overflow:hidden;background:#FFFFFF}}
img{{width:100%;height:100%;object-fit:contain;display:block}}
</style></head><body><img src="{img_uri}" alt="App screen"/></body></html>"""

    primary = theme.get("primaryHex", "#0F4C81")
    accent = theme.get("secondaryHex", "#0AABB0")
    is_dark = theme_mode == "dark"

    bg_color = "#0B1120" if is_dark else _lighten_hex(primary, 0.94)
    ink_color = "#F8FAFC" if is_dark else "#14151B"
    muted_color = "rgba(226,232,240,0.78)" if is_dark else "#5B6072"
    em_color = accent if is_dark else primary
    pill_bg = "rgba(15,23,42,0.82)" if is_dark else "#FFFFFF"
    pill_border = _hex_to_rgba(accent if is_dark else primary, 0.22)
    pill_text = accent if is_dark else primary
    blob1 = _hex_to_rgba(primary, 0.35 if is_dark else 0.24)
    blob2 = _hex_to_rgba(accent, 0.28 if is_dark else 0.20)
    blob3 = _hex_to_rgba(accent, 0.20 if is_dark else 0.16)
    grid_dot = "rgba(255,255,255,0.08)" if is_dark else "rgba(20,21,27,0.065)"

    icon_img_html = ""
    if icon_path and icon_path.exists():
        i_ext = icon_path.suffix.lower().lstrip(".")
        i_mime = "image/svg+xml" if i_ext == "svg" else ("image/jpeg" if i_ext in ("jpg", "jpeg") else "image/png")
        i_uri = _b64_data_uri(icon_path, i_mime)
        icon_img_html = f'<img src="{i_uri}" alt="" />'

    # Proportions modeled on playstore-patient-tune:
    # Reserve top ~24% for pill + 2-line headline + subtitle, bottom ~76% for uncropped aspect-preserved device.
    top_y = int(h * 0.042)
    head_size = int(min(w, h) * (0.064 if not is_tablet else 0.056))
    sub_size = max(18, int(head_size * 0.43))
    pill_fs = max(14, int(head_size * 0.32))
    pill_icon_sz = max(28, int(pill_fs * 1.85))

    # Calculate screen width so full aspect-preserved device fits cleanly inside canvas with bottom margin
    max_dev_h = int(h * (0.71 if not is_tablet else 0.72))
    max_dev_w = int(w * (0.58 if not is_tablet else 0.78))
    if is_landscape:
        max_dev_h = int(h * 0.80)
        max_dev_w = int(w * 0.56)

    scr_w = min(max_dev_w, int(max_dev_h * (src_w / max(1, src_h))))
    scr_h = int(scr_w * src_h / max(1, src_w))
    bezel_pad = 14 if "iphone" in frame else (11 if not is_tablet else (20 if frame == "ipad" else 16))
    shell_radius = 64 if "iphone" in frame else (38 if not is_tablet else (44 if frame == "ipad" else 32))
    inner_radius = max(18, shell_radius - bezel_pad + 1)
    dev_top = int(h * 0.252) if not is_landscape else int((h - (scr_h + bezel_pad * 2)) / 2)

    cutout_html = ""
    if frame == "iphone-dynamic-island":
        cw = max(84, int(scr_w * 0.27))
        ch = max(22, int(cw * 0.27))
        cutout_html = f'<div style="position:absolute;top:1.9%;left:50%;transform:translateX(-50%);width:{cw}px;height:{ch}px;border-radius:999px;background:#09090B;z-index:5;"></div>'
    elif frame == "pixel-7":
        cutout_html = '<div style="position:absolute;top:1.6%;left:50%;width:16px;height:16px;margin-left:-8px;border-radius:50%;background:#0B0C0F;z-index:5;"></div>'

    # Status bar cleanup parameters in source pixel coordinates
    sb_h = int(src_h * 0.048) if clean_status_bar else 0
    keep_rects = (
        [[int(src_w * 0.03), int(src_h * 0.010), int(src_w * 0.11), int(src_h * 0.034)],
         [int(src_w * 0.79), int(src_h * 0.010), int(src_w * 0.17), int(src_h * 0.034)]]
        if clean_status_bar else []
    )

    head_html = _sanitize_headline_html(headline)
    sub_escaped = html.escape(subline)
    pill_shadow = _hex_to_rgba(primary, 0.14)
    dev_shadow = _hex_to_rgba(primary, 0.24 if not is_dark else 0.45)

    return f"""<!doctype html>
<html><head><meta charset="utf-8">
<style>
{font_css}
:root{{--accent:{em_color};--ink:{ink_color};--muted:{muted_color};}}
*{{box-sizing:border-box;margin:0;padding:0}}
html,body{{width:{w}px;height:{h}px;overflow:hidden}}
body{{font-family:{font_family};background:{bg_color};position:relative;-webkit-font-smoothing:antialiased}}
.bg{{position:absolute;inset:0;overflow:hidden}}
.blob{{position:absolute;border-radius:50%;filter:blur(90px)}}
.b1{{width:{int(w*0.72)}px;height:{int(w*0.72)}px;right:-{int(w*0.24)}px;top:-{int(w*0.22)}px;background:{blob1}}}
.b2{{width:{int(w*0.65)}px;height:{int(w*0.65)}px;left:-{int(w*0.28)}px;bottom:{int(h*0.06)}px;background:{blob2}}}
.b3{{width:{int(w*0.48)}px;height:{int(w*0.48)}px;right:-{int(w*0.11)}px;bottom:-{int(h*0.08)}px;background:{blob3}}}
.grid{{position:absolute;inset:0;background-image:radial-gradient({grid_dot} 1.6px,transparent 1.6px);background-size:36px 36px;
  -webkit-mask-image:linear-gradient(180deg,rgba(0,0,0,.9),transparent 55%)}}
.head{{position:absolute;left:0;right:0;top:{top_y}px;text-align:center;padding:0 {int(w*0.065)}px;z-index:2}}
.pill{{display:inline-flex;align-items:center;gap:12px;background:{pill_bg};border:1.5px solid {pill_border};border-radius:999px;
  padding:8px 24px 8px 10px;font-weight:700;font-size:{pill_fs}px;letter-spacing:.14em;color:{pill_text};text-transform:uppercase;
  box-shadow:0 8px 24px {pill_shadow}}}
.pill img{{width:{pill_icon_sz}px;height:{pill_icon_sz}px;border-radius:50%;object-fit:cover;display:block}}
h1{{font-weight:800;font-size:{head_size}px;color:var(--ink);letter-spacing:-.035em;line-height:1.03;margin-top:{int(h*0.015)}px}}
h1 em{{font-style:normal;color:var(--accent)}}
p.sub{{color:var(--muted);font-size:{sub_size}px;font-weight:500;line-height:1.3;margin-top:{int(h*0.010)}px}}
.phone{{position:absolute;left:50%;top:{dev_top}px;transform:translateX(-50%);background:#0E0F13;border-radius:{shell_radius}px;padding:{bezel_pad}px;
  box-shadow:0 0 0 3px #2B2D35,0 44px 84px {dev_shadow},0 18px 36px rgba(20,21,27,.22);z-index:2}}
.screen{{position:relative;width:{scr_w}px;height:{scr_h}px;border-radius:{inner_radius}px;overflow:hidden;background:#fff}}
.screen canvas{{display:block;width:100%;height:100%}}
</style></head>
<body>
<div class="bg"><div class="blob b1"></div><div class="blob b2"></div><div class="blob b3"></div><div class="grid"></div></div>
<div class="head">
  <div class="pill">{icon_img_html}<span>{html.escape(app_name)}</span></div>
  <h1>{head_html}</h1>
  <p class="sub">{sub_escaped}</p>
</div>
<div class="phone"><div class="screen"><canvas id="c"></canvas>{cutout_html}</div></div>
<script>
const img=new Image();
img.onload=()=>{{
  const c=document.getElementById('c'),x=c.getContext('2d');
  const SW={src_w},SH={src_h},sb={sb_h};
  c.width=SW;c.height=SH;x.drawImage(img,0,0);
  if(sb>0){{
    x.drawImage(img,0,sb,SW,1,0,0,SW,sb);
    {json.dumps(keep_rects)}.forEach(r=>x.drawImage(img,r[0],r[1],r[2],r[3],r[0],r[1],r[2],r[3]));
  }}
  document.title='ready';
}};
img.src='{img_uri}';
</script>
</body></html>"""


def _build_banner_html(
    spec: dict,
    app_name: str,
    headline: str,
    tagline: str,
    theme: dict,
    font_css: str,
    font_family: str,
    icon_path: Path | None,
    preview_screens: list[Path] | None = None,
) -> str:
    w, h = spec["cssWidth"], spec["cssHeight"]
    primary = theme.get("primaryHex", "#0F4C81")
    accent = theme.get("secondaryHex", "#0AABB0")

    # If we have live phone screens (e.g. Google Play 1024x500 Feature Graphic), render dual-angled phone showcase like pfeature.html
    screens = [p for p in (preview_screens or []) if p.exists()][:2]
    is_wide_feature = w >= 1000 and len(screens) >= 2 and h <= 700
    if is_wide_feature:
        from PIL import Image
        bg_light = _lighten_hex(primary, 0.94)
        blob1 = _hex_to_rgba(primary, 0.24)
        blob2 = _hex_to_rgba(accent, 0.22)
        blob3 = _hex_to_rgba(accent, 0.16)
        icon_html = ""
        if icon_path and icon_path.exists():
            i_ext = icon_path.suffix.lower().lstrip(".")
            i_mime = "image/svg+xml" if i_ext == "svg" else ("image/jpeg" if i_ext in ("jpg", "jpeg") else "image/png")
            i_uri = _b64_data_uri(icon_path, i_mime)
            icon_html = f'<img src="{i_uri}" style="border-radius:18px;background:#fff;object-fit:cover;" />'

        uris_and_dims = []
        for sp in screens:
            with Image.open(sp) as im:
                sw, sh = im.size
            s_ext = sp.suffix.lower().lstrip(".")
            s_mime = "image/jpeg" if s_ext in ("jpg", "jpeg") else "image/png"
            uris_and_dims.append((_b64_data_uri(sp, s_mime), sw, sh))

        (u1, sw1, sh1), (u2, sw2, sh2) = uris_and_dims
        pw = 224
        ph1 = int(pw * sh1 / max(1, sw1))
        ph2 = int(pw * sh2 / max(1, sw2))
        head_html = _sanitize_headline_html(headline)
        return f"""<!doctype html>
<html><head><meta charset="utf-8"><style>
{font_css}
*{{margin:0;padding:0;box-sizing:border-box}}
html,body{{width:{w}px;height:{h}px;overflow:hidden}}
body{{font-family:{font_family};background:{bg_light};position:relative;-webkit-font-smoothing:antialiased}}
.blob{{position:absolute;border-radius:50%;filter:blur(70px)}}
.b1{{width:560px;height:560px;right:-120px;top:-200px;background:{blob1}}}
.b2{{width:420px;height:420px;left:-180px;bottom:-220px;background:{blob2}}}
.b3{{width:340px;height:340px;right:60px;bottom:-200px;background:{blob3}}}
.grid{{position:absolute;inset:0;background-image:radial-gradient(rgba(20,21,27,.065) 1.3px,transparent 1.3px);background-size:26px 26px;
  -webkit-mask-image:linear-gradient(90deg,rgba(0,0,0,.85),transparent 62%)}}
.left{{position:absolute;left:58px;top:0;bottom:0;width:470px;display:flex;flex-direction:column;justify-content:center;z-index:2}}
.brand{{display:flex;align-items:center;gap:16px}}
.brand img{{width:72px;height:72px;box-shadow:0 10px 26px {_hex_to_rgba(primary, 0.18)}}}
.brand b{{font-weight:800;font-size:32px;color:#14151B;letter-spacing:-.02em;line-height:1}}
.brand span{{display:block;font-weight:700;font-size:13px;letter-spacing:.16em;color:{primary};margin-top:7px;text-transform:uppercase}}
h1{{font-weight:800;font-size:48px;line-height:1.03;letter-spacing:-.035em;color:#14151B;margin-top:26px}}
h1 em{{font-style:normal;color:{primary}}}
p{{font-weight:500;font-size:18px;color:#5B6072;margin-top:14px;line-height:1.35}}
.phone{{position:absolute;background:#0E0F13;border-radius:38px;padding:8px;box-shadow:0 0 0 2px #2B2D35,0 30px 60px {_hex_to_rgba(primary, 0.28)};z-index:2}}
.phone .s1{{width:{pw}px;height:{ph1}px;border-radius:30px;overflow:hidden;background:#fff}}
.phone .s2{{width:{pw}px;height:{ph2}px;border-radius:30px;overflow:hidden;background:#fff}}
.phone canvas{{width:100%;height:100%;display:block}}
.p1{{left:565px;top:52px;transform:rotate(-6deg)}}
.p2{{left:755px;top:92px;transform:rotate(6deg)}}
</style></head><body>
<div class="blob b1"></div><div class="blob b2"></div><div class="blob b3"></div><div class="grid"></div>
<div class="left">
  <div class="brand">{icon_html}<div><b>{html.escape(app_name)}</b><span>MOBILE PLATFORM</span></div></div>
  <h1>{head_html}</h1>
  <p>{html.escape(tagline)}</p>
</div>
<div class="phone p1"><div class="s1"><canvas id="a"></canvas></div></div>
<div class="phone p2"><div class="s2"><canvas id="b"></canvas></div></div>
<script>
function put(id,src,SW,SH){{const i=new Image();i.onload=()=>{{const c=document.getElementById(id);c.width=SW;c.height=SH;const x=c.getContext('2d');
  const sb=Math.round(SH*0.048);x.drawImage(i,0,0);x.drawImage(i,0,sb,SW,1,0,0,SW,sb);
  x.drawImage(i,Math.round(SW*0.03),Math.round(SH*0.01),Math.round(SW*0.11),Math.round(SH*0.034),Math.round(SW*0.03),Math.round(SH*0.01),Math.round(SW*0.11),Math.round(SH*0.034));
  x.drawImage(i,Math.round(SW*0.79),Math.round(SH*0.01),Math.round(SW*0.17),Math.round(SH*0.034),Math.round(SW*0.79),Math.round(SH*0.01),Math.round(SW*0.17),Math.round(SH*0.034));}};i.src=src;}}
put('a','{u1}',{sw1},{sh1});put('b','{u2}',{sw2},{sh2});
</script></body></html>"""

    # Apple promotional artwork / icon-only hero fallback
    backdrop = theme.get("derivedBackdrop", {})
    bg_dark = theme.get("backgroundHex", "#0D1222")
    bg = backdrop.get("brandGradient", f"linear-gradient(135deg, {bg_dark} 0%, {primary} 55%, {accent} 100%)")
    icon_html = ""
    if icon_path and icon_path.exists():
        ext = icon_path.suffix.lower().lstrip(".")
        mime = "image/svg+xml" if ext == "svg" else ("image/jpeg" if ext in ("jpg", "jpeg") else "image/png")
        icon_uri = _b64_data_uri(icon_path, mime)
        icon_size = int(min(w, h) * 0.36)
        icon_html = (
            f'<div style="padding:10px;border-radius:{int(icon_size*0.26)}px;'
            f'background:rgba(255,255,255,0.08);border:1px solid rgba(255,255,255,0.18);'
            f'box-shadow:0 24px 56px rgba(0,0,0,0.45);display:flex;align-items:center;justify-content:center;">'
            f'<img src="{icon_uri}" style="width:{icon_size}px;height:{icon_size}px;border-radius:{int(icon_size*0.21)}px;object-fit:cover;display:block;" />'
            f'</div>'
        )
    pad = int(min(w, h) * 0.11)
    title_sz = max(38, int(min(w, h) * 0.13))
    sub_sz = max(17, int(title_sz * 0.36))
    pill_sz = max(12, int(sub_sz * 0.62))
    return f"""<!DOCTYPE html><html><head><meta charset="utf-8"><style>
{font_css}
*{{box-sizing:border-box;margin:0;padding:0}}
body{{width:{w}px;height:{h}px;overflow:hidden;position:relative;background:{bg};font-family:{font_family};display:flex;align-items:center;justify-content:center;padding:{pad}px;color:#FFFFFF;}}
.glow-a{{position:absolute;width:{int(w*0.65)}px;height:{int(w*0.65)}px;border-radius:50%;right:-{int(w*0.12)}px;top:-{int(h*0.35)}px;background:radial-gradient(circle, {accent}55 0%, transparent 68%);pointer-events:none;}}
.glow-b{{position:absolute;width:{int(w*0.55)}px;height:{int(w*0.55)}px;border-radius:50%;left:-{int(w*0.10)}px;bottom:-{int(h*0.40)}px;background:radial-gradient(circle, {primary}AA 0%, transparent 70%);pointer-events:none;}}
.wrap{{position:relative;z-index:2;display:flex;align-items:center;gap:{int(pad*0.68)}px;max-width:86%;}}
.badge{{display:inline-flex;align-items:center;gap:8px;padding:6px 14px;border-radius:999px;background:rgba(255,255,255,0.10);border:1px solid rgba(255,255,255,0.20);font-size:{pill_sz}px;font-weight:700;letter-spacing:0.9px;text-transform:uppercase;color:#E2E8F0;margin-bottom:14px;width:fit-content;}}
.dot{{width:8px;height:8px;border-radius:50%;background:{accent};box-shadow:0 0 10px {accent};}}
h1{{font-size:{title_sz}px;font-weight:800;line-height:1.05;letter-spacing:-0.02em;}}
p{{font-size:{sub_sz}px;margin-top:12px;color:rgba(255,255,255,0.86);line-height:1.35;max-width:92%;}}
</style></head><body>
  <div class="glow-a"></div><div class="glow-b"></div>
  <div class="wrap">{icon_html}<div><div class="badge"><span class="dot"></span>Official Mobile App</div><h1>{html.escape(app_name)}</h1><p>{html.escape(tagline)}</p></div></div>
</body></html>"""


def _build_icon_html(spec: dict, icon_path: Path, bg_hex: str) -> str:
    w, h = spec["cssWidth"], spec["cssHeight"]
    ext = icon_path.suffix.lower().lstrip(".")
    mime = "image/svg+xml" if ext == "svg" else ("image/jpeg" if ext in ("jpg", "jpeg") else "image/png")
    uri = _b64_data_uri(icon_path, mime)
    return f"""<!DOCTYPE html><html><head><meta charset="utf-8"><style>
*{{box-sizing:border-box;margin:0;padding:0}}
body{{width:{w}px;height:{h}px;overflow:hidden;background:{bg_hex};display:flex;align-items:center;justify-content:center;}}
img{{width:100%;height:100%;object-fit:cover;display:block;}}
</style></head><body><img src="{uri}" alt="App Icon"/></body></html>"""


def _collect_images(input_dir: Path | None) -> list[Path]:
    if not input_dir or not input_dir.exists():
        return []
    return sorted([p for p in input_dir.iterdir() if p.is_file() and p.suffix.lower() in (".png", ".jpg", ".jpeg")])


def validate_directory(assets_root: Path, report_dir: Path) -> tuple[bool, dict]:
    from PIL import Image

    reg = load_registry()
    presets = reg["presets"]
    findings: list[dict] = []
    all_ok = True

    folder_preset_hints = {
        # Unified android/ and ios/ layout
        "android/phone-1080x1920": "android-phone-fhd",
        "android/phone-extras-1080x1920": "android-phone-fhd",
        "android/tablet-7in-1080x1920": "android-tablet-7",
        "android/tablet-10in-1440x2560": "android-tablet-10",
        "android/feature-graphic": "android-feature-graphic",
        "android/app-icon": "android-store-icon",
        "ios/iphone-1206x2622": "ios-iphone-6.3",
        "ios/ipad-2064x2752": "ios-ipad-13",
        "ios/promotional": "ios-promo-universal",
        "ios/app-icon": "ios-app-icon",
        # Legacy layout compatibility
        "ios/iphone": "ios-iphone-6.3",
        "ios/ipad": "ios-ipad-13",
        "ios/icon": "ios-app-icon",
        "android/phone": "android-phone-qhd",
        "android/tablet-7-inch": "android-tablet-7",
        "android/tablet-10-inch": "android-tablet-10",
        "android/icon": "android-store-icon",
    }

    for rel_folder, default_preset in folder_preset_hints.items():
        folder = assets_root / rel_folder
        if not folder.exists():
            continue
        imgs = sorted([p for p in folder.iterdir() if p.is_file() and p.suffix.lower() in (".png", ".jpg", ".jpeg")])
        if not imgs:
            continue

        spec = presets[default_preset]
        min_c = spec.get("minCount", 1)
        max_c = (
            4 if rel_folder in ("ios/promotional", "ios-promotional")
            else (50 if rel_folder in ("android/phone-extras-1080x1920", "phone-extras-1080x1920") else spec.get("maxCount", 10))
        )
        count_ok = min_c <= len(imgs) <= max_c
        if not count_ok:
            all_ok = False

        file_results = []
        for img_path in imgs:
            errors: list[str] = []
            # If app-icon folder holds both 512 and 1024, match icon preset by dimension
            eff_spec = spec
            with Image.open(img_path) as im:
                w, h = im.size
                mode = im.mode
                fmt = (im.format or img_path.suffix.lstrip(".")).lower()
                if fmt == "jpeg":
                    fmt = "jpg"
            if rel_folder == "app-icon" and w == 1024 and h == 1024:
                eff_spec = presets["ios-app-icon"]

            size_mb = img_path.stat().st_size / (1024 * 1024)
            has_alpha = mode in ("RGBA", "LA", "PA")

            if fmt not in eff_spec["allowedFormats"]:
                errors.append(f"Format '{fmt}' not in allowed {eff_spec['allowedFormats']}")
            if not eff_spec["allowAlpha"] and has_alpha:
                errors.append(f"Alpha channel present (mode={mode}) where transparency is disallowed")
            if size_mb > eff_spec["maxFileSizeMB"]:
                errors.append(f"File size {size_mb:.2f} MB exceeds {eff_spec['maxFileSizeMB']} MB")
            if "minSide" in eff_spec and "maxSide" in eff_spec:
                lo, hi = min(w, h), max(w, h)
                if lo < eff_spec["minSide"] or hi > eff_spec["maxSide"]:
                    errors.append(f"Dimensions {w}x{h} outside [{eff_spec['minSide']}, {eff_spec['maxSide']}]")
                if "maxAspectRatio" in eff_spec and (hi / max(1, lo)) > eff_spec["maxAspectRatio"]:
                    errors.append(f"Aspect ratio {hi/lo:.2f} exceeds {eff_spec['maxAspectRatio']}")
            else:
                cat_specs = [s for s in presets.values() if s["platform"] == eff_spec["platform"] and s["category"] == eff_spec["category"]]
                matched = any(
                    (w == s["width"] and h == s["height"]) or (s.get("supportsLandscape") and w == s["height"] and h == s["width"])
                    for s in cat_specs
                )
                if not matched:
                    errors.append(f"Dimensions {w}x{h} do not match any accepted {eff_spec['platform']}/{eff_spec['category']} resolution")

            if errors:
                all_ok = False
            file_results.append({
                "file": str(img_path),
                "width": w,
                "height": h,
                "aspectRatio": round(w / max(1, h), 3),
                "format": fmt,
                "colorMode": mode,
                "hasAlpha": has_alpha,
                "sizeMB": round(size_mb, 3),
                "valid": len(errors) == 0,
                "errors": errors,
            })

        findings.append({
            "folder": rel_folder,
            "platform": spec["platform"],
            "category": spec["category"],
            "count": len(imgs),
            "minCount": min_c,
            "maxCount": max_c,
            "countValid": count_ok,
            "files": file_results,
        })

    report_dir.mkdir(parents=True, exist_ok=True)
    report = {
        "generatedAt": datetime.now(timezone.utc).isoformat(),
        "registryLastVerified": reg.get("lastVerified"),
        "overallPassed": all_ok,
        "categories": findings,
    }
    (report_dir / "validation-report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")

    md_lines = [
        "# Store Asset Validation Report",
        f"- **Generated**: {report['generatedAt']}",
        f"- **Registry Verified**: {report['registryLastVerified']}",
        f"- **Overall Status**: {'PASS' if all_ok else 'FAIL'}",
        "",
    ]
    for cat in findings:
        md_lines.append(f"## {cat['folder']} ({cat['count']} files; allowed {cat['minCount']}–{cat['maxCount']})")
        for fr in cat["files"]:
            status = "PASS" if fr["valid"] else f"FAIL: {'; '.join(fr['errors'])}"
            md_lines.append(
                f"- `{Path(fr['file']).name}` — {fr['width']}×{fr['height']} · {fr['format'].upper()} · {fr['colorMode']} · {fr['sizeMB']} MB → **{status}**"
            )
        md_lines.append("")
    (report_dir / "validation-report.md").write_text("\n".join(md_lines), encoding="utf-8")
    return all_ok, report


def _write_store_listing_md(out_dir: Path, app_name: str, meta: dict, report: dict) -> None:
    lines = [
        f"# {app_name} — Store Assets & Listing Checklist",
        "",
        f"- **Bundle / Package ID**: `{meta.get('bundleId') or meta.get('packageName') or 'N/A'}`",
        f"- **Version**: `{meta.get('version') or 'N/A'}`",
        f"- **Validation Status**: **{'PASS' if report.get('overallPassed') else 'FAIL'}**",
        f"- **Registry Verified**: `{report.get('registryLastVerified')}`",
        "",
        "## Generated Asset Folders",
    ]
    for cat in report.get("categories", []):
        lines.append(f"- `{cat['folder']}/`: {cat['count']} file(s) (allowed {cat['minCount']}–{cat['maxCount']})")
    (out_dir / "store-listing.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def verify_official_specs(online_check: bool = True) -> dict:
    reg = load_registry()
    last_verified = reg.get("lastVerified", "unknown")
    sources = reg.get("officialSources", {})
    urls = [
        sources.get("apple", {}).get("screenshotSpecifications"),
        sources.get("apple", {}).get("creativeAssetsSpecifications"),
        sources.get("apple", {}).get("appReviewGuidelines"),
        sources.get("googlePlay", {}).get("screenshotAndGraphicSpecifications"),
        sources.get("googlePlay", {}).get("iconDesignSpecifications"),
        sources.get("googlePlay", {}).get("developerProgramPolicies"),
    ]
    url_results = {}
    if online_check:
        for u in filter(None, urls):
            try:
                req = urllib.request.Request(u, method="HEAD", headers={"User-Agent": "Mozilla/5.0"})
                with urllib.request.urlopen(req, timeout=5) as resp:
                    url_results[u] = f"HTTP {resp.status}"
            except Exception as exc:
                url_results[u] = f"OFFLINE/UNREACHABLE ({type(exc).__name__})"
    else:
        url_results = {u: "SKIPPED (offline mode)" for u in filter(None, urls)}

    return {
        "schemaVersion": reg.get("schemaVersion"),
        "lastVerified": last_verified,
        "presetCount": len(reg.get("presets", {})),
        "officialSources": url_results,
    }


def _copy_raw_sources(sources: list[Path], dest_dir: Path) -> None:
    if not sources:
        return
    dest_dir.mkdir(parents=True, exist_ok=True)
    for src in sources:
        dst = dest_dir / src.name
        if src.resolve() != dst.resolve():
            shutil.copy2(src, dst)


def main() -> int:
    parser = argparse.ArgumentParser(description="Unified Store Asset Generator & Validator CLI")
    sub = parser.add_subparsers(dest="command", required=True)

    def add_common_gen_args(p: argparse.ArgumentParser) -> None:
        p.add_argument("--project", type=Path, required=True, help="App project root")
        p.add_argument("--input-dir", type=Path, default=None, help="Directory of phone source screenshots")
        p.add_argument("--tablet-input-dir", type=Path, default=None, help="Directory of real tablet screenshots")
        p.add_argument("--captions", type=Path, default=None, help="Optional JSON file with tailored headlines & subtitles")
        p.add_argument("--out-dir", type=Path, default=Path("store-assets"), help="Output root directory")
        p.add_argument("--orientation", choices=["portrait", "landscape"], default="portrait")
        p.add_argument("--theme", choices=["light", "dark", "alternate"], default="light")
        p.add_argument("--lang", default="en")
        p.add_argument("--tenant", default=None)
        p.add_argument("--format", choices=["png", "jpg"], default="png")
        p.add_argument("--raw", action="store_true", help="Render unframed raw screenshots without device bezels")
        p.add_argument("--no-clean-status-bar", action="store_true", help="Keep original emulator/device status bar icons")

    for cmd_name in ("generate-all", "ios", "android", "tablet", "feature-graphic", "promotional"):
        add_common_gen_args(sub.add_parser(cmd_name))

    p_val = sub.add_parser("validate")
    p_val.add_argument("--out-dir", type=Path, default=Path("store-assets"))

    sub.add_parser("list-presets")

    p_ver = sub.add_parser("verify-specs")
    p_ver.add_argument("--offline", action="store_true")

    args = parser.parse_args()

    if args.command == "list-presets":
        reg = load_registry()
        for pid, s in reg["presets"].items():
            print(f"{pid:24s} | {s['platform']:7s} | {s['category']:15s} | {s['width']}x{s['height']} | {s['requirement']}")
        return 0

    if args.command == "verify-specs":
        print(json.dumps(verify_official_specs(online_check=not args.offline), indent=2))
        return 0

    if args.command == "validate":
        ok, _ = validate_directory(args.out_dir, args.out_dir / "reports")
        print(json.dumps({"overallPassed": ok, "reportPath": str(args.out_dir / "reports" / "validation-report.json")}, indent=2))
        return 0 if ok else 1

    assets = discover_project_assets(args.project, tenant=args.tenant)
    meta = assets["meta"]
    devices = assets["supportedDevices"]
    app_name = meta.get("appName") or args.project.name
    font_css, font_family = _font_face_css(assets.get("fonts", []))
    icon_path = Path(assets["icons"][0]) if assets.get("icons") else None

    phone_sources = _collect_images(args.input_dir or (args.out_dir / "raw-device-screenshots" / "phone"))
    if not phone_sources and (args.out_dir / "source").exists():
        phone_sources = _collect_images(args.out_dir / "source")
    tablet_sources = _collect_images(args.tablet_input_dir or (args.out_dir / "raw-device-screenshots" / "tablet"))
    captions = _load_captions(args.captions, args.input_dir or args.out_dir)

    _copy_raw_sources(phone_sources, args.out_dir / "raw-device-screenshots" / "phone")
    _copy_raw_sources(tablet_sources, args.out_dir / "raw-device-screenshots" / "tablet")

    semantic = assets.get("semanticColors", {})
    proj_primary = semantic.get("primary") or (assets.get("extractedHexColors") or ["#1E3A8A"])[0]
    proj_accent = semantic.get("accent") or semantic.get("secondary") or "#0AABB0"
    proj_bg = semantic.get("background") or "#0D1222"
    sample_theme = (
        sample_screenshot_palette(phone_sources[0])
        if phone_sources
        else {
            "primaryHex": proj_primary,
            "secondaryHex": proj_accent,
            "backgroundHex": proj_bg,
            "derivedBackdrop": {
                "darkCanvasGradient": f"linear-gradient(165deg, {proj_bg} 0%, {proj_primary} 100%)",
                "lightCanvasGradient": "linear-gradient(170deg, #F8FAFC 0%, #E2E8F0 100%)",
                "lightHeadline": proj_primary,
                "lightSubtext": "#334155",
                "brandGradient": f"linear-gradient(135deg, {proj_bg} 0%, {proj_primary} 55%, {proj_accent} 100%)",
            },
        }
    )

    # Build render tasks grouped cleanly under android/ and ios/
    tasks: list[tuple[str, str, list[Path], str, str]] = []
    if args.command in ("generate-all", "ios"):
        if devices.get("iphone", True) and phone_sources:
            tasks.append(("ios-iphone-6.3", "ios/iphone-1206x2622", phone_sources[:10], args.format, "phone"))
        if devices.get("ipad") and tablet_sources:
            tasks.append(("ios-ipad-13", "ios/ipad-2064x2752", tablet_sources[:10], args.format, "tablet"))
        elif devices.get("ipad") and not tablet_sources:
            print("NOTICE: App supports iPadOS, but no real tablet screenshots were supplied (--tablet-input-dir). Skipping fake tablet scaling.")
    if args.command in ("generate-all", "android"):
        if devices.get("androidPhone", True) and phone_sources:
            tasks.append(("android-phone-fhd", "android/phone-1080x1920", phone_sources[:8], args.format, "phone"))
            if len(phone_sources) > 8:
                tasks.append(("android-phone-fhd", "android/phone-extras-1080x1920", phone_sources[8:], args.format, "phone"))
        if tablet_sources:
            tasks.append(("android-tablet-7", "android/tablet-7in-1080x1920", tablet_sources[:8], args.format, "tablet"))
            tasks.append(("android-tablet-10", "android/tablet-10in-1440x2560", tablet_sources[:8], args.format, "tablet"))
    if args.command == "tablet":
        if not tablet_sources:
            print("ERROR: Tablet screenshots require real tablet captures via --tablet-input-dir (never fake-scale phone captures).", file=sys.stderr)
            return 2
        if devices.get("ipad"):
            tasks.append(("ios-ipad-13", "ios/ipad-2064x2752", tablet_sources[:10], args.format, "tablet"))
        if devices.get("androidTablet", True):
            tasks.append(("android-tablet-7", "android/tablet-7in-1080x1920", tablet_sources[:8], args.format, "tablet"))
            tasks.append(("android-tablet-10", "android/tablet-10in-1440x2560", tablet_sources[:8], args.format, "tablet"))

    with tempfile.TemporaryDirectory(prefix="store_cli_html_") as tmpdir:
        tmp = Path(tmpdir)
        for preset_id, rel_dir, imgs, fmt, cap_kind in tasks:
            spec = resolve_preset(preset_id, args.orientation)
            start_idx = 9 if rel_dir.endswith("phone-extras-1080x1920") else 1
            for offset, img_p in enumerate(imgs):
                idx = start_idx + offset
                mode = ("dark" if idx % 2 == 1 else "light") if args.theme == "alternate" else args.theme
                headline, subline = _resolve_caption(captions, cap_kind, idx, img_p, app_name)
                html_str = _build_screenshot_html(
                    spec,
                    img_p,
                    headline=headline,
                    subline=subline,
                    theme=sample_theme,
                    font_css=font_css,
                    font_family=font_family,
                    app_name=app_name,
                    icon_path=icon_path,
                    framed=not args.raw,
                    theme_mode=mode,
                    clean_status_bar=not args.no_clean_status_bar,
                )
                html_file = tmp / f"{preset_id}_{rel_dir.replace('/', '_')}_{idx}.html"
                html_file.write_text(html_str, encoding="utf-8")
                clean_stem = re.sub(r"^\d+[_-]?", "", img_p.stem)
                out_name = f"{idx:02d}_{clean_stem}.{fmt}"
                render_and_verify(
                    html_file,
                    args.out_dir / rel_dir / out_name,
                    spec["cssWidth"],
                    spec["cssHeight"],
                    scale=spec["scale"],
                    max_mb=spec["maxFileSizeMB"],
                    flatten_alpha=not spec["allowAlpha"],
                    out_format=fmt,
                )

        if args.command in ("generate-all", "feature-graphic"):
            spec = resolve_preset("android-feature-graphic")
            fg_cap = captions.get("featureGraphic", {})
            fg_head = fg_cap.get("headline") or f"{app_name}<br><em>made simple</em>"
            fg_sub = fg_cap.get("subline") or "Fast, reliable daily workflows — all in one app."
            html_file = tmp / "feature.html"
            html_file.write_text(
                _build_banner_html(
                    spec, app_name, fg_head, fg_sub, sample_theme, font_css, font_family, icon_path,
                    preview_screens=phone_sources[:2],
                ),
                encoding="utf-8",
            )
            render_and_verify(
                html_file, args.out_dir / "android" / "feature-graphic" / f"feature-graphic-1024x500.{args.format}",
                spec["cssWidth"], spec["cssHeight"], scale=spec["scale"],
                max_mb=spec["maxFileSizeMB"], flatten_alpha=True, out_format=args.format,
            )

        if args.command in ("generate-all", "promotional"):
            for promo_id in ("ios-promo-header", "ios-promo-universal", "ios-promo-search-hd"):
                spec = resolve_preset(promo_id)
                html_file = tmp / f"{promo_id}.html"
                html_file.write_text(
                    _build_banner_html(spec, app_name, app_name, "Designed for speed and clarity", sample_theme, font_css, font_family, icon_path),
                    encoding="utf-8",
                )
                out_name = f"ios_{spec['assetType']}_{spec['width']}x{spec['height']}_{args.lang}_01.png"
                render_and_verify(
                    html_file, args.out_dir / "ios" / "promotional" / out_name,
                    spec["cssWidth"], spec["cssHeight"], scale=spec["scale"],
                    max_mb=spec["maxFileSizeMB"], flatten_alpha=True, out_format="png",
                )

        if args.command == "generate-all" and icon_path:
            for icon_preset, rel_path in (("android-store-icon", "android/app-icon/icon-512.png"), ("ios-app-icon", "ios/app-icon/icon-1024.png")):
                spec = resolve_preset(icon_preset)
                html_file = tmp / f"{icon_preset}.html"
                html_file.write_text(_build_icon_html(spec, icon_path, sample_theme.get("primaryHex", "#1E3A8A")), encoding="utf-8")
                render_and_verify(
                    html_file, args.out_dir / rel_path,
                    spec["cssWidth"], spec["cssHeight"], scale=spec["scale"],
                    max_mb=spec["maxFileSizeMB"], flatten_alpha=not spec["allowAlpha"], out_format="png",
                )

    ok, report = validate_directory(args.out_dir, args.out_dir / "reports")
    _write_store_listing_md(args.out_dir, app_name, meta, report)
    print(f"DONE: assets & validation report written to {args.out_dir} (valid={ok})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
