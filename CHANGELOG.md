# Changelog

All notable changes for **One UI 2.0 (Android 10) for Samsung Galaxy Note 3 (`SM-N9005` / `hlte`)**.

## Stable 1.2 (2026-12-13)

### Fixes & Improvements
- **Device Care Battery Usage, Screen-on Time & Sleeping Apps (`SDHMS` + `SmartManager_v5`):**
  - Restored Samsung's pure-Java `SamsungDeviceHealthManagerService.apk` (`SDHMS`) from stock J4 to `/system/priv-app/SamsungDeviceHealthManagerService/` with Exynos 7570 thermal/SIOP/DVFS modules (`Thermal`, `Performance`, `ThermalLite`, `Others`, `Debugger`, `power.W`, `power.M`) and SSRM XML parsing (`settings.g.b` / `SSRM Warning` dialog) cleanly stripped for Snapdragon 800 (`hlte`).
  - Kept `"Power"` (`BarTender` SQLite DB + `SmartManagerProvider`), `"Anomaly"`, `"MARs"` (Sleeping apps / App power management), and the `"sdhms"` Binder service active, and safely stubbed the 10 non-null-checked Thermal/Performance/Others binder methods.
  - Restored untouched stock `SmartManager_v5.apk` (reverted the earlier `0L` Screen-on Time crash workaround), restoring real **Screen on time**, hourly & 7-day battery graphs, per-app battery drain stats, and **Sleeping apps** in **Settings → Device care → Battery**.
- **Stuck Blue Notification LED Fix (`hlte_lights.c` / `lights.MSM8974.so`):**
  - Fixed a bug where turning off a blue notification caused Samsung `LightsService` (`mSvcLedState == 0`) to call the HAL with `flashMode = LIGHT_FLASH_NONE (0)` while retaining the stale previous `mSvcLedColor` (`0xFF0000FF`), which previously fell through to solid `led_b = 255`.
  - `apply_svc_led_locked()` now treats `LIGHT_FLASH_NONE (0)` as an unconditional LED off, and `turn_off_led_locked()` clears both `led_pattern` (`0`) and `led_blink` (`0x00000000 0 0`).
- **Wallpaper Picker Restored + Default Lock Screen Wallpaper (`DressRoom` + `DynamicLockscreen` + `SystemUI.apk` + `wallpaper-res.apk`):**
  - Restored Samsung's stock One UI 2.0 **Wallpapers** app (`DressRoom.apk`, `com.samsung.android.app.dressroom`) and **Wallpaper services** (`DynamicLockscreen.apk`), fixing changing wallpapers from **Settings → Wallpaper**, **Home screen → Wallpapers**, and **Gallery → Set as wallpaper**.
  - Replaced the leftover Galaxy S5 geometric blue crystal default lock screen wallpapers (`keyguard_default_wallpaper*.webp` and thumbnails) inside `SystemUI.apk` with the classic stock **Galaxy Note 3 Oil Painting** wallpaper, 4-byte aligned `wallpaper-res.apk`, and renamed the Gallery album from Polish `Tapety S5` to `Note 3 Wallpapers`.
- **Quick Settings Flashlight Brightness Levels 1–5 (`libcameraservice.so`):**
  - Patched `CameraHardwareInterfaceFlashControl::setTorchMode(String8, bool, int)` (`0x97a90` → PIC Thumb-2 hook at `0x104d50`) to drive Note 3's MAX77803 hardware torch current (`/sys/class/leds/torch-sec1/brightness`, `max_brightness=15`) across levels `{1, 3, 6, 10, 15}` cleanly without flicker.
- **Dialer Secret Codes Restored (`*#06#`, `*#0*#`, `*#1234#`, `*#0011#`, `*#0228#`, `*#232338#`, `*#232339#`):**
  - Restored Samsung's `DRParser`, `DeviceKeystring`, `HwModuleTest`, `FactoryCameraFB`, `serviceModeApp_FB`, `ModemServiceMode`, and `WlanTest` so IMEI, Hardware Diagnostics, ServiceMode, and WLAN Test codes work out of the box.
- **Wi-Fi No-SIM Default Country Code (`build.prop`):**
  - Added `ro.csc.countryiso_code=GB` so `WifiCountryCode` always initializes with a valid 2.4 GHz (channels 1–13) & 5 GHz regulatory domain even when no SIM card is inserted.

## Stable 1.1 (2026-12-13)

### Fixes & Improvements
- **Camera "Server error" crash fix (`libseccameracore.so`):** Patched `ShotSingle::startPreview()` (`0x4066a`) to stop prematurely spawning `controlMsgThread` before `initializeBeauty()` succeeds, preventing `cameraserver` `SIGABRT` (`FORTIFY: pthread_mutex_lock called on a destroyed mutex`) when switching to the front camera after applying color effects/filters.
- **Notification LED fix (`services.jar` + `hlte_lights.c`):**
  - Patched `NotificationManagerService$SettingsObserver.update()` so `led_indicator_missed_event` defaults to `1` (matching `BatteryService`) while still respecting **Settings → Notifications → LED indicator**.
  - Patched `NotificationRecord.calculateLights()` so all default/high-importance app notifications blink blue `#ff0000ff` (or the app's custom RGB color) even when Android 10 `NotificationChannel.shouldShowLights()` defaults to `false`, while still obeying silent/low-priority channels, DND, and screen-on.
  - Updated `hlte_lights.c` to route default blue notification blink (`500/5000`) through stock Note 3 `led_pattern 3` (supporting light-sensor auto-dimming) and reset `led_pattern` to `0` before custom RGB `led_blink`/`led_r/g/b` writes.
  - Removed stale pre-compiled `services.{odex,vdex,art}` (~48 MiB smaller `/system` image: `2148 MiB`).

## Stable 1.0 (2026-12-12)

### New Features
- **Stock-styled Buttons panel (`Note3Buttons.apk`):** Baked natively into **Settings → Advanced features → Buttons** and Settings Search, with One UI 2.0 Light/Dark styling, RTL support, and **106 languages**:
  - Capacitive button backlight master switch, timeout (`1.5s`, `3s`, `6s`, `10s`, `Don't turn off`), press-only mode, and S Pen tap backlight toggle.
  - Quick launch Camera (`Off`, `Double press · Home button`, `Double press · Power button`).
  - Answer call with Home button, End call with Power button, Prevent ringing (`Power + Vol Up`), and Touch interactions vibration.
- **Dual Messenger restored & unlocked for all apps:** Restored stock `DAAgent.apk` and patched `com.samsung.bbccommon.jar` so any user-installed app can be cloned.

### Fixes & Improvements
- **RGB Notification & Charging LED:** Rewrote Note 3 PM8941 QPNP `lights.MSM8974.so` HAL (`hlte_lights.c`) with single-stream Samsung SvcLED support, added `Note3LedOverlay.apk` (`config_intrusiveNotificationLed=true`), early `post-fs-data` sysfs permissions, and one-time LED indicator defaults.
- **Camera Effects / Filters previews:** Patched 14 `ThumbnailProgram` fragment shaders in `SamsungCamera.apk` to GLSL ES 1.00 for Adreno 330 compatibility.
- **Capacitive button backlight daemon (`hlte_keylight.c`):** Prevented buttons lighting up when screen is off, added S Pen capacitive button/screen tap support, and added live `inotify` config reload (`0.0%` idle CPU).
- **Time & date persistence:** Replaced shell script with native `hlte_timekeep` using Qualcomm `libtime_genoff.so` + RTC offset backup/restore.
- **Wi-Fi & Bluetooth:** Prevented Wi-Fi sleeping when screen is off, fixed real Wi-Fi MAC address in **About phone → Status** (`wifi-service.jar`), declared `ISupplicant@1.2` / `ISehSupplicant@2.0` in `init.qcom.rc`, and reduced verbose Bluetooth trace logging.
- **System & kernel polish:** Balanced interactive governor tuning, 1 GB ZRAM swap, eMMC I/O & TCP tuning, and safe debloat.

## Beta Series (Beta 1 – Beta 8)
- Ported One UI 2.0 (`SM-J400F` `J400FXXU9CVF1` / Galaxy S5 G900F base) onto Galaxy Note 3 (`hlte`) LineageOS 17.1 vendor & kernel.
- Fixed RIL / IMEI / mobile data / flight mode, vendor/ODM fingerprint mismatch popup, software navigation bar removal (`qemu.hw.mainkeys=1`), and device model (`SM-N9005`).
- Fixed 13MP IMX135 camera crash, tap-to-focus AEC/AWB lock, smooth zoom, exposure compensation, and video recording audio (`audio_policy_configuration_sec.xml`).
- Added Note 3 S Pen hover cursor (`com.sec.feature.spen_usp` level 30), S Pen Recents/Back mapping (`sec_e-pen.kl` / `sec_e-pen.idc`), and capacitive Recents key mapping (`sec_touchkey.kl`).
- Removed unsupported fingerprint options cleanly (stock J4 `SecSettings.apk` + `services.jar` + VINTF cleanup), fixed Battery Usage crash (`SmartManager_v5.apk`), restored Photo Editor & BeaconManager, and applied stock Galaxy Note 3 home & lockscreen wallpapers.
