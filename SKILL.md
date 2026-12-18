---
name: mobile-store-image-editor
description: >-
  Design, edit, capture, validate, and export policy-compliant Apple App Store (iOS/iPadOS)
  and Google Play Console (Android) screenshots, feature graphics, store icons, and
  promotional artwork for Flutter, React Native, Expo, native Android, and native iOS apps.
---

# Store Image Editor (iOS & Android)

Production-ready, policy-compliant store asset generator and validator driven by a centralized specification registry ([`references/specs_registry.json`](./references/specs_registry.json)) verified against official Apple and Google Play documentation (`2026-12-18`).

## Official Sources (Verified 2026-12-18)
- **Apple Screenshot Specs**: https://developer.apple.com/help/app-store-connect/reference/app-information/screenshot-specifications/
- **Apple Creative Assets**: https://developer.apple.com/help/app-store-connect/reference/app-information/creative-assets-specifications/
- **Apple App Review Guidelines (2.3)**: https://developer.apple.com/app-store/review/guidelines/
- **Google Play Preview Assets**: https://support.google.com/googleplay/android-developer/answer/9866151
- **Google Play Icon Specs**: https://developer.android.com/distribute/google-play/resources/icon-design-specifications
- **Google Play Policies**: https://play.google.com/about/developer-content-policy/

## Core Rules & Policy Compliance
1. **Zero Static Colors or Fonts**: Always extract colors, bundled fonts (`.ttf`/`.otf`/`.woff2`), icons, framework, devices, languages, and tenant configs via `./scripts/extract_theme.py --project <repo> --screenshot <path>`.
2. **Real UI Only (Guideline 2.3.3 & Play Policy)**: Majority of screenshots must display the real app in use. Never fabricate features, reviews, ratings, awards (`#1`, `Best`), or pricing (`Free`, `Sale`).
3. **Never Fake Tablet Screenshots**: Never stretch or scale phone screenshots into iPad or Android Tablet slots. Supply real tablet captures (`--tablet-input-dir`) or skip tablet generation.
4. **Separate Promotional Artwork from Mandatory Screenshots**:
   - Apple `ios-promo-header` (`3840×1646`, PNG only), `ios-promo-universal` (`5244×2950`, PNG only), and `ios-promo-search*` (`3840×2560` / `1920×1280`) are optional promotional placements, distinct from mandatory `ios-iphone-*` / `ios-ipad-*` screenshots.
5. **Alpha & File-Size Rules (Per Asset)**:
   - App Store screenshots, promotional assets, Play screenshots (`≤ 8 MB`), and Play Feature Graphic (`1024×500`, `≤ 15 MB`) **must NOT have an alpha channel** (`--flatten-alpha`).
   - Play Store App Icon (`512×512`, `≤ 1 MB`) is 32-bit PNG **with alpha allowed** and full-bleed square (no baked-in rounded corners/shadows).
6. **PII & Privacy**: Mask real patient/customer names, phone numbers, tokens, and credentials in source captures before generating store assets.

## Unified CLI (`scripts/store_cli.py`) & Legacy Renderer (`scripts/render_store_asset.py`)

```bash
# 1. Inspect project brand, framework, supported devices, languages, fonts & icons
python3 scripts/extract_theme.py --project /path/to/app --screenshot screen.png

# 2. Optional live capture from connected Android ADB / iOS Simulator (non-destructive)
python3 scripts/capture_screenshots.py --out-dir ./store-assets/source --platform auto

# 3. Generate all required assets for detected platforms + validation report
python3 scripts/store_cli.py generate-all --project /path/to/app --input-dir ./store-assets/raw-device-screenshots/phone --tablet-input-dir ./store-assets/raw-device-screenshots/tablet --captions ./captions.json --out-dir ./store-assets

# Targeted generation & validation commands
python3 scripts/store_cli.py ios --project /path/to/app --input-dir ./screens
python3 scripts/store_cli.py android --project /path/to/app --input-dir ./screens
python3 scripts/store_cli.py tablet --project /path/to/app --tablet-input-dir ./tablet-screens
python3 scripts/store_cli.py feature-graphic --project /path/to/app --input-dir ./screens
python3 scripts/store_cli.py promotional --project /path/to/app
python3 scripts/store_cli.py validate --out-dir ./store-assets
python3 scripts/store_cli.py list-presets
python3 scripts/store_cli.py verify-specs

# Custom HTML render (backward-compatible)
python3 scripts/render_store_asset.py --html custom.html --out out.png --preset ios-iphone-6.3 --orientation portrait
```

## Organized Output Structure
```text
store-assets/
├── android/
│   ├── phone-1080x1920/
│   ├── phone-extras-1080x1920/
│   ├── tablet-7in-1080x1920/
│   ├── tablet-10in-1440x2560/
│   ├── feature-graphic/feature-graphic-1024x500.png
│   └── app-icon/icon-512.png
├── ios/
│   ├── iphone-1206x2622/
│   ├── ipad-2064x2752/
│   ├── promotional/
│   └── app-icon/icon-1024.png
├── raw-device-screenshots/{phone,tablet}/
├── captions.json
├── store-listing.md
└── reports/{validation-report.json,validation-report.md}
```

## Future-Proof Spec Verification Workflow
1. Run `python3 scripts/store_cli.py verify-specs` (or `--offline` when offline).
2. If `lastVerified` in `references/specs_registry.json` is >30 days old and internet is available, inspect official URLs and report any differences before updating `specs_registry.json`.
3. Never silently alter verified dimensions when offline.
