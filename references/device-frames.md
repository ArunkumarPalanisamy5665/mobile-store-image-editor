# Device Frame & Cross-OS Screen Normalization Guide

## 1. Apple iPhone 6.1" / 6.3" Frame (iOS Assets)
- **Chassis**: Brushed dark titanium outer bezel (`border-radius: 60px`, padding `13px`), inner glass sheen (`inset 0 0 0 2px rgba(255,255,255,0.22)`), display radius `49px`.
- **Top Cutout**: Centered Dynamic Island pill (`width: 118px; height: 32px; border-radius: 20px; top: 12px`) with subtle blue camera lens reflection.
- **Status Bar**: `9:41` left, cellular bars + battery icon right (`height: 54px; padding: 16px 26px 0`).
- **Home Indicator**: Centered pill (`width: 136px; height: 5px; bottom: 8px`).

## 2. Google Pixel 7 Frame (Android Play Console Assets)
- **Chassis**: Matte Obsidian aluminum outer bezel (`border-radius: 36px`, padding `10px`), display radius `27px`, subtle right-edge hardware button nubs (power button `height: 44px` at `top: 175px`, volume rocker `height: 86px` at `top: 245px`).
- **Top Cutout**: Centered circular punch-hole selfie camera (`17px × 17px`, `top: 11px`, `border-radius: 50%`) — **never** show a notch or iOS Dynamic Island.
- **Android Status Bar**: Time left (`12:30`), Wi-Fi arc + signal triangle + vertical battery icon right (`height: 40px; padding: 10px 22px 0`).
- **Navigation Handle**: Slim Android gesture bar (`width: 104px; height: 4px; bottom: 6px`).

## 3. Reusing a Live Screenshot Across Platforms (Dynamic Color Masking)
When a real screen captured on one OS (e.g., iOS Simulator PNG) is placed inside the target platform frame (e.g., **Google Pixel 7**), never guess or hardcode top/bottom mask colors:
1. Run `python3 ../scripts/extract_theme.py --screenshot <capture.png>` to read `topStripHex`, `topStripLightText`, and `bottomStripHex` directly from the screenshot edges.
2. Overlay a top strip matching `topStripHex` (tall enough to cover the source status bar/notch, ~`54–58px` at `444px` shell width) containing the target OS status bar icons (`#FFFFFF` when `topStripLightText` is `true`, dark `#1B1B1F` otherwise) and punch-hole / cutout.
3. Overlay the bottom strip matching `bottomStripHex` (~`18px`) and render the target OS gesture bar centered above it using contrast derived from `bottomStripHex`.

## 4. Faithfulness to Original App Screens & Theme
- Derive every card, tab pill, button, badge, and marketing backdrop color from the extracted screenshot/project theme tokens (`extract_theme.py` output + project theme file) rather than static palette values.
- Load the app's own discovered `.ttf`/`.otf`/`.woff2` font files via `@font-face` (`base64` data URI for offline reliability); never substitute an unrelated static font name.
- Match the screenshot's actual UI grammar (`TopHeader`, `TabBar`, status pills, FABs, cards, and real currency/locale).
