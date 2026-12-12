# Changelog

All notable changes for **One UI 2.0 (Android 10) for Samsung Galaxy Note 3 (`SM-N9005` / `hlte`)**.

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
