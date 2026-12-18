# Mobile Store Image Editor

Automated, policy-compliant **Google Play Store (Android)** and **Apple App Store (iOS/iPadOS)** asset generator, screenshot framer, and validator for **Flutter**, **React Native**, **Expo**, **native Android**, and **native iOS** apps.

---

## Key Features

- **Automatic Brand & Theme Discovery** (`scripts/extract_theme.py`)
  - Detects framework, app name, package/bundle ID, version, bundled fonts (`.ttf`/`.otf`/`.woff2`), app icons, supported devices, and brand colors directly from your repository.
- **Non-Destructive Live Device Capture** (`scripts/capture_screenshots.py`)
  - Captures real screens from connected Android emulators/devices (`adb`) and iOS Simulators (`xcrun simctl`) without modifying source files.
- **Editorial Store Framing Engine** (`scripts/store_cli.py`)
  - Top brand pill with app icon, 2-line accent `<em>` headline + subtitle (`--captions`), subtle gradient blobs + dot grid, and automatic status-bar cleanup.
  - Preserves exact raw screenshot aspect ratio inside device bezels so **zero app UI is cropped**.
  - Distinct device frames: sharper Pixel/Android bezels (`38px` radius + punch-hole) vs rounded iPhone bezels (`64px` radius + Dynamic Island) and dedicated Android Tablet / iPad frames.
- **Dual-Phone Feature Graphic (`1024×500`)**
  - Left brand lockup + headline/subtitle paired with two angled live phone screens.
- **Official Policy & Spec Validation** (`references/specs_registry.json`)
  - Validates exact pixel dimensions, PNG/JPEG format, RGB alpha-channel restrictions, asset-specific file-size limits, and min/max screenshot counts, outputting `reports/validation-report.json` and `reports/validation-report.md`.

---

## Supported Store Presets

| Platform | Asset Type | Resolution(s) | Count | Alpha Allowed |
|---|---|---|---|---|
| **Google Play** | Phone (`phone-1080x1920`) | `1080×1920`, `1440×2560` | 2–8 | No (RGB) |
| **Google Play** | 7-inch Tablet (`tablet-7in-1080x1920`) | `1080×1920` | 1–8 | No (RGB) |
| **Google Play** | 10-inch Tablet (`tablet-10in-1440x2560`) | `1440×2560`, `1600×2560` | 1–8 | No (RGB) |
| **Google Play** | Feature Graphic (`feature-graphic`) | `1024×500` | 1 | No (RGB) |
| **Google Play** | Store App Icon (`app-icon/icon-512.png`) | `512×512` | 1 | Yes (32-bit PNG) |
| **App Store** | iPhone (`iphone-1206x2622`) | `1206×2622`, `1320×2868`, `1290×2796`, etc. | 1–10 | No (RGB) |
| **App Store** | iPad (`ipad-2064x2752`) | `2064×2752`, `2048×2732`, `1668×2420` | 1–10 | No (RGB) |
| **App Store** | Promotional (`promotional`) | `3840×1646`, `3840×2560`, `5244×2950` | 1–4 | No (RGB) |
| **App Store** | App Icon (`app-icon/icon-1024.png`) | `1024×1024` | 1 | No (RGB) |

> Run `python3 scripts/store_cli.py list-presets` to inspect the full registry.

---

## Prerequisites

- **Python** `3.10+`
- **Google Chrome** (or Playwright Chromium)
- Optional for live capture: Android `adb` and/or Xcode `xcrun simctl`

```bash
pip install -r requirements.txt
# Only needed if Google Chrome is not installed:
playwright install chromium
```

---

## Installation as an Agent Skill

Clone this repository into your skills directory:

```bash
git clone <your-repo-url> ~/.gemini/config/skills/mobile-store-image-editor
```

*(Or clone into `<your-project>/.agents/skills/mobile-store-image-editor` for project-scoped use.)*

---

## Usage

### 1. Capture Raw Screenshots (Optional)
```bash
# Phone captures from connected Android emulator/device
python3 scripts/capture_screenshots.py --out-dir ./store-assets/raw-device-screenshots/phone --platform android

# Tablet captures (use a real tablet emulator/device; never fake-scale phone screens)
python3 scripts/capture_screenshots.py --out-dir ./store-assets/raw-device-screenshots/tablet --platform android
```

### 2. Generate All Play Store & App Store Assets
```bash
python3 scripts/store_cli.py generate-all \
  --project /path/to/your/app \
  --input-dir ./store-assets/raw-device-screenshots/phone \
  --tablet-input-dir ./store-assets/raw-device-screenshots/tablet \
  --captions ./examples/captions.example.json \
  --out-dir ./store-assets
```

### 3. Targeted Commands
```bash
# Generate iOS assets only
python3 scripts/store_cli.py ios --project /path/to/app --input-dir ./screens

# Generate Android phone + tablet assets only
python3 scripts/store_cli.py android --project /path/to/app --input-dir ./screens --tablet-input-dir ./tablet-screens

# Generate tablet assets only
python3 scripts/store_cli.py tablet --project /path/to/app --tablet-input-dir ./tablet-screens

# Generate Feature Graphic (1024x500) only
python3 scripts/store_cli.py feature-graphic --project /path/to/app --input-dir ./screens

# Generate Apple Promotional artwork only
python3 scripts/store_cli.py promotional --project /path/to/app

# Validate an existing output folder
python3 scripts/store_cli.py validate --out-dir ./store-assets

# Verify official Apple & Google Play spec URLs
python3 scripts/store_cli.py verify-specs
```

### Common Flags
- `--theme light | dark | alternate` (default: `light`)
- `--orientation portrait | landscape` (default: `portrait`)
- `--lang en` (output language tag)
- `--tenant <name>` (for white-label / multi-tenant apps)
- `--format png | jpg` (default: `png`)
- `--raw` (export unframed screenshots without device bezels)
- `--no-clean-status-bar` (keep original device status bar icons)

---

## Custom Headlines (`captions.json`)

See [`examples/captions.example.json`](examples/captions.example.json):

```json
{
  "featureGraphic": {
    "headline": "Smart workflows<br><em>made simple</em>",
    "subline": "Fast, reliable daily operations — all in one app."
  },
  "phone": [
    {
      "headline": "Everything under<br><em>control</em>",
      "subline": "Real-time overview of your key metrics and daily activity."
    }
  ],
  "tablet": [
    {
      "headline": "Built for<br><em>big screens</em>",
      "subline": "Full dashboard and reporting tailored for tablet displays."
    }
  ]
}
```

Use `<br>` for line breaks and `<em>...</em>` to highlight keywords in your brand accent color.

---

## Output Folder Structure

```text
store-assets/
├── android/
│   ├── phone-1080x1920/
│   ├── phone-extras-1080x1920/
│   ├── tablet-7in-1080x1920/
│   ├── tablet-10in-1440x2560/
│   ├── feature-graphic/
│   │   └── feature-graphic-1024x500.png
│   └── app-icon/
│       └── icon-512.png
├── ios/
│   ├── iphone-1206x2622/
│   ├── ipad-2064x2752/
│   ├── promotional/
│   └── app-icon/
│       └── icon-1024.png
├── raw-device-screenshots/
│   ├── phone/
│   └── tablet/
├── store-listing.md
└── reports/
    ├── validation-report.json
    └── validation-report.md
```

---

## Policy & Privacy Guidelines
- **Real UI Only**: Use genuine in-app screenshots; never fabricate features, ratings, awards (`#1`, `Best`), or pricing claims.
- **No Fake Tablet Scaling**: Tablet outputs require real tablet captures (`--tablet-input-dir`).
- **Privacy First**: Mask or replace real customer/patient names, phone numbers, emails, and tokens before publishing store screenshots.
