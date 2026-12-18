# App Store & Google Play Console Image Specifications

**Last Verified**: `2026-12-18`  
**Machine-Readable Source of Truth**: [`specs_registry.json`](./specs_registry.json)

## Official Documentation Sources
- **Apple App Store Screenshot Specifications**: https://developer.apple.com/help/app-store-connect/reference/app-information/screenshot-specifications/
- **Apple App Store Creative Assets Specifications**: https://developer.apple.com/help/app-store-connect/reference/app-information/creative-assets-specifications/
- **Apple App Review Guidelines (2.3 Accurate Metadata)**: https://developer.apple.com/app-store/review/guidelines/
- **Google Play Screenshot & Graphic Specifications**: https://support.google.com/googleplay/android-developer/answer/9866151
- **Google Play App Icon Design Specifications**: https://developer.android.com/distribute/google-play/resources/icon-design-specifications
- **Google Play Developer Program Policies**: https://play.google.com/about/developer-content-policy/

---

## Apple App Store (iOS & iPadOS)

- **Formats & Alpha**: `.png`, `.jpeg`, `.jpg` — **RGB, NO alpha channel / transparency** (`--flatten-alpha` enforced automatically).
- **Count**: **1 to 10** screenshots per required display category.
- **Guideline 2.3.3**: Majority of screenshots must show the **actual app in use** (never just splash screens, login walls, or abstract posters). No Android UI/frames.

### iPhone Screenshots (Portrait & Landscape Supported)
| Preset | Category | Portrait | Landscape | Requirement |
|---|---|---|---|---|
| `ios-iphone-6.9` | iPhone 6.9" (Large Dynamic Island) | `1320 × 2868` | `2868 × 1320` | Mandatory if no 6.5"/6.3" |
| `ios-iphone-6.7` | iPhone 6.7" (Pro Max) | `1290 × 2796` | `2796 × 1290` | Optional (accepted) |
| `ios-iphone-6.5-alt` | iPhone 6.5" (Face ID Large) | `1284 × 2778` | `2778 × 1284` | Optional (accepted) |
| `ios-iphone-6.5` | iPhone 6.5" (Legacy Large) | `1242 × 2688` | `2688 × 1242` | Optional (accepted) |
| `ios-iphone-6.3` | iPhone 6.3" (Medium Dynamic Island) | `1206 × 2622` | `2622 × 1206` | **Mandatory baseline** |
| `ios-iphone-6.1` | iPhone 6.1" (Dynamic Island) | `1179 × 2556` | `2556 × 1179` | Optional (accepted) |
| `ios-iphone-6.1-notch` | iPhone 6.1" (Notch) | `1170 × 2532` | `2532 × 1170` | Legacy (accepted) |

### iPad Screenshots (Required only when app supports iPadOS)
| Preset | Category | Portrait | Landscape | Requirement |
|---|---|---|---|---|
| `ios-ipad-13` | iPad 13-inch | `2064 × 2752` | `2752 × 2064` | **Mandatory if iPad** |
| `ios-ipad-12.9` | iPad 12.9-inch | `2048 × 2732` | `2732 × 2048` | Mandatory alt if iPad |
| `ios-ipad-11` | iPad 11-inch | `1668 × 2420` | `2420 × 1668` | Optional (accepted) |

### Apple Promotional Creative Assets (Separate from Store Listing Screenshots)
| Preset | Asset Name | Exact Size | Format | Requirement |
|---|---|---|---|---|
| `ios-promo-header` | Product Page Header (21:9) | `3840 × 1646` | **PNG only**, no alpha | Optional promotional |
| `ios-promo-universal` | Universal Creative Asset (16:9) | `5244 × 2950` | **PNG only**, no alpha | Optional promotional |
| `ios-promo-search-hd` | Search Results Artwork (3:2 HD) | `3840 × 2560` | PNG or JPG, no alpha | Optional promotional |
| `ios-promo-search` | Search Results Artwork (3:2 Std) | `1920 × 1280` | PNG or JPG, no alpha | Optional promotional |
| `ios-app-icon` | App Store Marketing Icon | `1024 × 1024` | PNG, no alpha | Mandatory |

---

## Google Play Console (Android)

- **Screenshot Formats & Alpha**: JPEG or 24-bit PNG (**NO alpha channel / transparency**).
- **Phone Bounds**: **320 px to 3,840 px** per side, max aspect ratio **2:1**, max **8 MB** each.
- **Phone Count**: **2 to 8** mandatory (≥ **4** at 1080p+ recommended for featuring).
- **Tablet & Chromebook Bounds**: **1,080 px to 7,680 px** per side, `16:9` or `9:16`, max **8 MB** each; **≥ 4** screenshots recommended for large-screen promotion. Must show **real tablet UI** (never fake-scaled phone captures) and no external device frames/promotional text for large-screen featuring.
- **Feature Graphic**: Exact **`1024 × 500`** px, JPEG or 24-bit PNG (no alpha), max **15 MB** (**Mandatory**).
- **Store App Icon**: Exact **`512 × 512`** px, **32-bit PNG (alpha allowed)**, sRGB, max **1024 KB (1 MB)**, full-bleed square (no baked-in rounded corners or drop shadows).

| Preset | Asset | Recommended Size | Max Size | Alpha | Requirement |
|---|---|---|---|---|---|
| `android-phone-fhd` | Phone Full HD (9:16 / 16:9) | `1080 × 1920` | 8 MB | No | Mandatory (2–8) |
| `android-phone-qhd` | Phone QHD (9:16 / 16:9) | `1440 × 2560` | 8 MB | No | Recommended |
| `android-tablet-7` | 7-inch Tablet | `1080 × 1920` | 8 MB | No | Recommended (4–8 if tablet) |
| `android-tablet-10` | 10-inch Tablet | `1440 × 2560` | 8 MB | No | Recommended (4–8 if tablet) |
| `android-tablet-alt` | Alternative Tablet | `1600 × 2560` | 8 MB | No | Optional large-screen |
| `android-feature-graphic` | Feature Graphic | `1024 × 500` | 15 MB | No | **Mandatory** |
| `android-store-icon` | Store App Icon | `512 × 512` | **1 MB** | **Yes** | **Mandatory** |
| `android-chromebook` | Chromebook (16:9) | `1920 × 1080` | 8 MB | No | Only if Chromebook supported |
| `android-wear-os` | Wear OS (1:1) | `384 × 384` | 8 MB | No | Only if Wear OS supported |
| `android-tv` | Android TV (16:9) | `1920 × 1080` | 8 MB | No | Only if Android TV supported |
