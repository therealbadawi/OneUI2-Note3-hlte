# Note3Buttons (`apps/Note3Buttons/`)

Stock-styled Samsung One UI 2.0 **Buttons** panel for Galaxy Note 3 (`hlte`), inspired by LineageOS hardware button controls and integrated directly into stock One UI Settings without modifying `SecSettings.apk`.

## How It Integrates

- **Settings Menu Injection:** Installed to `/system/priv-app/Note3Buttons/Note3Buttons.apk` with `com.android.settings.action.IA_SETTINGS` targeting `com.samsung.android.settings.category.ia.usefulfeatures` (`order=820`), so Samsung's `SecDynamicFragment` renders it natively inside **Settings → Advanced features → Buttons**.
- **Settings Search:** Exposes `ButtonsSearchProvider` (`android.content.action.SEARCH_INDEXABLES_PROVIDER`) so all button settings appear in Samsung Settings Search.
- **Stock One UI 2.0 UI:** Inherits `@android:style/Theme.DeviceDefault.Settings` with exact One UI 2.0 SESL Light/Dark palette (`26dp` rounded cards, collapsing large One UI header, hairline inset dividers, native One UI switches and radio dialogs, and full RTL mirroring).
- **106 Languages:** [`build_note3_buttons_apk.py`](build_note3_buttons_apk.py) extracts stock translations directly from `LineageParts.apk` and `SecSettings.apk` at build time and validates every referenced `android.*` method/field in `classes.dex` against Android 10 `framework.jar`.

## Controls & Backing Mechanism

| Section | Control | Backing Key / Daemon |
|---|---|---|
| **Backlight** | Illuminate buttons (ON/OFF) | `/data/misc/hlte_buttons/keylight.cfg` (`enabled`) + `Settings.System.button_key_light` |
| **Backlight** | Illumination timeout (`1.5s`, `3s`, `6s`, `10s`, `Don't turn off`) | `/data/misc/hlte_buttons/keylight.cfg` (`timeout_ms`) |
| **Backlight** | Illuminate buttons only when pressed | `/data/misc/hlte_buttons/keylight.cfg` (`touch_only`) |
| **Backlight** | S Pen capacitive backlight | `/data/misc/hlte_buttons/keylight.cfg` (`spen_light`) |
| **Home button** | Quick launch camera (`Off`, `Double press · Home`, `Double press · Power`) | `Settings.System.double_tab_launch` (`0` / `1` / `3`) |
| **Home button** | Answer call with Home button | `Settings.System.anykey_mode` (`0` / `1`) |
| **Power & Volume** | End call with Power button | `Settings.Secure.incall_power_button_behavior` (`1` / `2`) |
| **Power & Volume** | Prevent ringing (Power + Volume Up) | `Settings.Secure.volume_hush_gesture` (`0` / `1` / `2`) |
| **Haptic feedback** | Touch interactions | `Settings.System.haptic_feedback_enabled` (`0` / `1`) |
