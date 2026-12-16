# Changelog

All notable changes for **One UI 2.0 (Android 10) for Samsung Galaxy Note 3 (`SM-N9005` / `hlte`)**.

## Stable 1.3 (2026-12-15)

### New Features & Root Integration
- **Baked-in `Nyx-hlte` BakaSU (`ReSukiSU`) Kernel (`3.4.113-Nyx-hlte` / `badawi@hlte`):**
  - Replaced stock LineageOS `zImage` directly inside `boot.img` using `repack_qcdt_boot` layout preservation (`patch_boot_img --kernel-zimage` keeping Two-Stage Init ramdisk, `QCDT` DT `1058816` B, `os_version` `0x14000146`, `androidboot.selinux=permissive`, `SEANDROIDENFORCE`, and recomputed AOSP SHA-1 `id`).
  - Configured clean kernel identification (`CONFIG_LOCALVERSION="-Nyx-hlte"`, `# CONFIG_LOCALVERSION_AUTO is not set`, `KBUILD_BUILD_USER=badawi`, `KBUILD_BUILD_HOST=hlte`, `LOCALVERSION=""`) so **Settings → About phone → Software information → Kernel version** displays `3.4.113-Nyx-hlte` / `badawi@hlte` with no `-dirty` or `-g<hash>` suffix.
  - Built via GitHub Actions from `LineageOS/android_kernel_samsung_msm8974` (`lineage-17.1`) with [Baka-SU/BakaSU](https://github.com/Baka-SU/BakaSU) manual hooks (`CONFIG_KSU_MANUAL_HOOK=y`, `CONFIG_KSU_MULTI_MANAGER_SUPPORT=y`).
  - **Fixed BakaSU Modules & Zygisk on One UI 2.0 (`scripts/patch_hlte_bakasu.py` + `hlte-tweaks.rc`):** patched `is_init_rc()` and `ksu_handle_key_permission()` to match One UI 2.0's `init.real` PID 1 (previously only matched `init`, so `/data/adb/ksud` never ran at boot), fixed the upstream ARM32 `ksu_common_newfstat_ret()` `stat64` stack overflow (`long` → `long long` for 8-byte `st_size`), replaced the Linux 3.4 `stop_machine()` `file_permission` LSM path with a direct manual `ksu_handle_sys_read()` hook in `fs/read_write.c`, enabled `CONFIG_TMPFS_XATTR=y` + `CONFIG_TMPFS_POSIX_ACL=y`, and mounted a writable `tmpfs` at `/debug_ramdisk` in `on post-fs` so ARMv7 Magic Mount metamodules (`magic_mount_rs`) work cleanly alongside ReZygisk/LSPosed.
  - Added `/system/app/BakaSU/BakaSU.apk` signature-verified crowning fallback to `KernelSU/kernel/manager/throne_tracker.c` (used when `/data/app` has no manager override, enabling full root out of the box after clean flash or factory reset).
  - Fixed standalone AnyKernel3 boot hang on ARM32 `hlte` by introducing static `-nostdlib` helper [`repack_qcdt_boot.c`](anykernel/tools_src/repack_qcdt_boot.c) (avoiding `magiskboot` GCC 4.9 `zImage` relocator corruption) with 2048-byte sector padding and MD5 read-back verification.
- **Pre-installed BakaSU Manager System App (`/system/app/BakaSU/`):**
  - Baked `BakaSU_v4.2.0-rc3_35309-armeabi-v7a-release.apk` (`com.resukisu.resukisu`, `versionCode 35309`) directly into `/system/app/BakaSU/BakaSU.apk` (`0644`) with its `armeabi-v7a` native libraries extracted to `/system/app/BakaSU/lib/arm/` (`0755`, keeping `libksud.so` executable for `AppZygotePreload` / `MagicaService`).
- **Build Tooling & Metadata (`scripts/build_hlte_oneui2.py`, `scripts/patch_hlte_bakasu.py`, `scripts/patch_hlte_battery.py`, `.github/workflows/build-bakasu-kernel.yml`):**
  - Added `--kernel-zimage`, `--bakasu-apk`, `--kernel-label`, `--version-label`, `--hlte-boot`, `--base-zip`, `--work-dir`, and `--out-zip` CLI options to `scripts/build_hlte_oneui2.py`, along with `ro.hlteport.version=Stable-1.3` stamping in `/system/build.prop` and updated `Stable 1.3` / `3.4.113-Nyx-hlte` TWRP installer UI banners.
  - Added `--localversion` support (with leading-hyphen `argparse` normalization) to `scripts/patch_hlte_bakasu.py` and exported raw `zImage` CI artifacts from `.github/workflows/build-bakasu-kernel.yml`.

### Battery Life & Power Efficiency Optimizations (Kernel + ROM)
- **Kernel (`Nyx-hlte` via `scripts/patch_hlte_battery.py`):**
  - **`adreno_idler`** integrated into `drivers/devfreq/governor_msm_adreno_tz.c`: drops Adreno 330 from `200 MHz` down to its lowest `27 MHz` OPP (`bus-freq = <0>`) after sustained low GPU workload (`idlewait=20`, `idleworkload=5000`, `downdifferential=20`), resetting immediately on load/suspend with zero gaming stutter.
  - **Boeffla Wakelock Blocker (`1.1.0-nyx`)** in `drivers/base/power/wakeup.c`: adds IRQ-safe sysfs wakelock filtering (`/sys/class/misc/boeffla_wakelock_blocker/wakelock_blocker`).
  - **Broadcom `bcmdhd` (`BCM4339`) Wi-Fi Power Tuning:** reduced `DHD_PACKET_TIMEOUT_MS` `500 → 250 ms` (`dhd.h`), stripped `DHD_TRACE_WAKE_LOCK` / `DHD_ENABLE_BIGDATA_LOGGING` / `DHD_8021X_DUMP`, and enabled `CUSTOM_BCN_TIMEOUT_IN_SUSPEND=10` & `CUSTOM_ROAM_TIME_THRESH_IN_SUSPEND=6000` (`Makefile`).
  - **Defconfig Efficiency & Cleanup (`lineage_hlte_bcm2079x_defconfig`):** switched default TCP congestion control to **Westwood+** (`CONFIG_DEFAULT_WESTWOOD=y`), default I/O scheduler to **`row`** (`CONFIG_DEFAULT_ROW=y`), default CPU governor to **`interactive`**, enabled `CONFIG_PM_WAKELOCKS_GC=y`, and disabled unnecessary debug/test bloat (`SCHED_DEBUG`, `DEBUG_GPIO`, `GPIO_QPNP_PIN_DEBUG`, `SCSI_LOGGING`, `MMC_PERF_PROFILING`, `MMC_BLOCK_TEST`, `KEYS_DEBUG_PROC_KEYS`).
- **ROM (`scripts/build_hlte_oneui2.py` shared for full build & `--base-zip`):**
  - **Wi-Fi Standby Fix & Radio Scan Cleanup (`hlte_spen_init.sh`):** re-enabled `wifi_suspend_optimizations_enabled=1` (allowing `bcmdhd` unicast packet filtering and `bcn_li_dtim=3` while keeping `wifi_sleep_policy=2`), disabled `wifi_scan_always_enabled`, `ble_scan_always_enabled`, and Samsung's default-on Nearby Device Scanning (`nearby_scanning_enabled=0`, eliminating continuous ~24% `BeaconManager`/Bluetooth BLE scanning CPU burn while keeping the Settings toggle user-controllable), and bumped guard property `persist.hlte.wifi_sleep_fix=3`.
  - **Faster Android 10 Deep Doze (`hlte_spen_init.sh`):** tuned `device_idle_constants` (`light_after_inactive_to=120000`, `inactive_to=300000`, `sensing_to=60000`, `locating_to=15000`, `motion_inactive_to=180000`, `idle_after_inactive_to=180000`, `quick_doze_delay_to=60000`, guarded by `persist.hlte.doze_tune=1`).
  - **Eliminated `init.qcom.rc` Overwrite & Tuned `hlte-tweaks.rc`:** updated `/system/vendor/etc/init/hw/init.qcom.rc` so Qualcomm stock defaults (`1.49 GHz` boost, `io_is_busy=1`, `timer_rate=20000`) no longer race against `hlte-tweaks.rc`; aligned both + added `init.svc.mpdecision=running` trigger with `hispeed_freq=960000`, `input_boost_freq=960000`, `sync_threshold=960000`, `timer_rate=50000`, `timer_slack=120000`, `dirty_writeback_centisecs=3000`, `dirty_expire_centisecs=1000`, `laptop_mode=2`, `scheduler=row`, `westwood` TCP, and explicit `adreno_idler` params.
  - **Background Daemon Reduction (`build.prop`):** added `ro.iorapd.enable=false` and `persist.traced.enable=0` to stop unused readahead/Perfetto trace daemons.
- **Mobile Hotspot / Wi-Fi Tethering Fix (`wifi-service.jar` via `patch_wifi_service_dex` in `scripts/build_hlte_oneui2.py`):**
  - Fixed Mobile Hotspot toggle immediately flipping back off (`HostapdHal: Got null mISehHostapd service` on LineageOS `hostapd` which exports standard AOSP `android.hardware.wifi.hostapd@1.1::IHostapd` instead of Samsung `ISehHostapd`).
  - Patched `HostapdHal.initHostapdService()` to tolerate null `mISehHostapd` and keep `mIHostapd` initialized.
  - Patched `HostapdHal.addAccessPoint()` to skip the `ISehHostapd`-only whitelist upload, map UI `"Auto"` (`channel=0`) to fixed non-ACS channels (`6` for 2.4 GHz, `36` for 5 GHz — avoiding Linux 3.4 `bcmdhd` ACS `dump_survey` failures), invoke standard `IHostapd@1.1::addAccessPoint_1_1` (with `FAILURE_IFACE_EXISTS` retry), and register standard AOSP `HostapdHal$HostapdCallback` (`IHostapdCallback@1.1`).
  - Patched `HostapdHal.sendHostapdCommand()` when `mISehHostapd == null` to return `"0"` for `"NUM_STA"` (preventing uncaught `NumberFormatException` in `SemWifiApClientInfo$2.handleMessage`) and `null` for other Samsung-only commands.
- **Native Knox `0x0` & Samsung App Compatibility (Kernel + ROM, zero LSPosed overhead):**
  - **Kernel (`fs/proc/cmdline.c` in `Nyx-hlte` via `scripts/patch_hlte_bakasu.py`):** rewrites `/proc/cmdline` for userspace (`androidboot.warranty_bit=0`, `warranty_bit=0`, `androidboot.verifiedbootstate=green`, `androidboot.flash.locked=1`, `androidboot.veritymode=enforcing`, `buildvariant=user`) while preserving `androidboot.selinux=permissive` and hardware boot flags, so both Java (`SystemProperties`/`SemSystemProperties`) and native libraries see Knox `0x0`.
  - **ROM (`scripts/build_hlte_oneui2.py`):** set `ro.config.tima=0`, `ro.config.kap=false`, `ro.warranty_bit=0`, `ro.build.keys=release-keys`, `ro.build.official.release=false`, `wlan.wfd.hdcp=disable` (**Smart View** casting fix), removed `ro.config.iccc_version` (**Samsung Cloud / Secure Wi-Fi / SmartThings**), aligned `/system/vendor/build.prop` to `user`/`release-keys`/`J400FXXU9CVF1` and `boot.img` cmdline to `buildvariant=user`, and replaced `/system/lib/libhal.wsm.samsung.so` with a 0-byte stub (**Galaxy Wearable / Gear Manager** WSM fix).
- **Boot Heat, ZRAM, Keylayout & Audio Reliability Fixes + GitHub Actions Cloud ROM CI:**
  - **Fixed `s5port_rng` 80%-CPU Boot Busy-Loop & SELinux Audit Flood (`scripts/build_hlte_oneui2.py`):** patched 4 ARM32 words in `/system/bin/s5port_rng` (`entropy_loop`) to stop draining `/dev/urandom` and busy-spinning `ioctl(RNDADDENTROPY)` for the first 180 seconds of every boot (`0x0634`, `0x063c`, `0x06d0`, `0x0780`: threshold `3000 → 1024`, always sleep cleanly — eliminating ~80% single-core CPU burn and `audit_lost` flooding).
  - **Activated 1 GB ZRAM Swap (`hlte-tweaks.rc`):** added `swapon_all /vendor/etc/fstab.qcom` under `on property:sys.boot_completed=1` so the 1 GB `/dev/block/zram0` swap configured in `fstab.qcom` is actually enabled.
  - **Embedded `sec_touchkey.kl` & `audio_policy_configuration_sec.xml` Patches:** replaced external local file lookups with unconditional programmatic patching inside `scripts/build_hlte_oneui2.py` (with `ElementTree` XML validation and `assert` gates), ensuring capacitive Recents (`key 139 APP_SWITCH VIRTUAL`) and broken-`deep_buffer` removal can never silently drop on rebuilds.
  - **Fixed Samsung Keyboard S Pen Detection Crash (`SamsungIMEv3.5.apk` via `patch_samsung_ime_dex`):** fixed `ClassCastException: android.widget.Button cannot be cast to android.widget.ImageButton` in `AbstractCandidateCustomButtonLayout.{d,e}()` (triggered on URL/email fields when S Pen detection is enabled) by widening fields `e`/`f` to `android.view.View`, removing the broken `ImageButton` casts, retargeting all `View` method calls, rewriting `CandidateWwwComButtonLayout$1.handleMessage()` to use `View.findViewById(R.id.button_dot_com)`, preserving 4096-byte `.so` alignment, and removing stale `/system/app/SamsungIMEv3.5/oat`.
  - **GitHub Actions Cloud ROM Builder (`.github/workflows/build-rom.yml`, `scripts/verify_hlte_rom.py`, `scripts/sdat2img.py`):** supports both 100% from-scratch `full` builds (via `--j4-dir` and private bases repo) and fast `repack` builds, optional chained `Nyx-hlte` kernel compilation (`workflow_call`), automated 34-check verification gating before publishing, and direct GitHub Release uploads.

## Stable 1.2 (2026-12-14)

### Fixes & Improvements
- **Device Care Battery Usage, Screen-on Time & Sleeping Apps (`SDHMS` + `SmartManager_v5`):**
  - Restored Samsung's pure-Java `SamsungDeviceHealthManagerService.apk` (`SDHMS`) from stock J4 to `/system/priv-app/SamsungDeviceHealthManagerService/` with Exynos 7570 thermal/SIOP/DVFS modules (`Thermal`, `Performance`, `ThermalLite`, `Others`, `Debugger`, `power.W`, `power.M`) and SSRM XML parsing (`settings.g.b` / `SSRM Warning` dialog) cleanly stripped for Snapdragon 800 (`hlte`).
  - Kept `"Power"` (`BarTender` SQLite DB + `SmartManagerProvider`), `"Anomaly"`, `"MARs"` (Sleeping apps / App power management), and the `"sdhms"` Binder service active, and safely stubbed the non-null-checked Thermal/Performance/Others binder methods (`c.sendCommand` + 10 typed getters/locks).
  - Restored untouched stock `SmartManager_v5.apk` (reverted the earlier `0L` Screen-on Time crash workaround), restoring real **Screen on time**, hourly & 7-day battery graphs, per-app battery drain stats, and **Sleeping apps** in **Settings → Device care → Battery**.
- **Cooler Thermal Control, Governor & Storage I/O Tuning (`thermal-engine-8974.conf` + `hlte-tweaks.rc` + `s5port_dexopt.sh`):**
  - Replaced monitor-only `thermal-engine-8974.conf` with dynamic Snapdragon `SS` frequency throttling (`68 °C` CPU / `70 °C` POPMEM / `75 °C` GPU set points, `override 15000`) while keeping `115 °C` emergency shutdown monitors.
  - Tuned MSM8974 `interactive` governor (`go_hispeed_load 95`, `hispeed_freq 1036800`, `target_loads "85 1036800:88 1190400:90 1497600:94 1728000:96 1958400:98"`, `above_hispeed_delay "20000 1190400:60000 1728000:74000 1958400:82000 2265600:120000"`, `min_sample_time 40000`, `timer_rate 40000`, `timer_slack 80000`, `io_is_busy 0`) and `cpu_boost` (`boost_ms 0`, `sync_threshold 1190400`, `input_boost_freq 1190400`, `input_boost_ms 30`).
  - Tuned eMMC & microSD storage queues (`mmcblk0` `read_ahead_kb=512`, `mmcblk1` `read_ahead_kb=1024`, `add_random=0`, `iostats=0`) and added a 3-second thermal breather between packages in first-boot `s5port_dexopt.sh`.
- **Fast APK Sideloading (`build.prop` + `etc/prop.default`):**
  - Switched `pm.dexopt.install` from `speed` to `quicken` in both `/system/build.prop` and `/system/etc/prop.default`, and limited `dalvik.vm.dex2oat-threads` / `dalvik.vm.image-dex2oat-threads` to `2` so third-party APK installations finish quickly without stalling near the end or overheating.
- **Background Loop & CPU Wakeup Fixes (`EpdgService` + `cscfeature.xml` + `services.jar`):**
  - Removed unused `/system/priv-app/EpdgService` (stopped 4-second ePDG service reconnect loops on `hlte`).
  - Added a valid non-empty `/system/csc/cscfeature.xml` stub so `SemCscFeature` no longer re-parses the 44k-line OMC configuration on every feature lookup.
  - Patched `SatsService$AtCmdHandler.run()` (`classes.dex` @ `0x2f46b4`) and `com.android.server.sdp.util.DaemonConnector.run()` (`classes2.dex` @ `0x3f1744`) inside `services.jar` to return cleanly instead of continuously polling missing sockets.
- **Stuck Blue Notification LED Fix (`hlte_lights.c` / `lights.MSM8974.so`):**
  - Fixed a bug where turning off a blue notification caused Samsung `LightsService` (`mSvcLedState == 0`) to call the HAL with `flashMode = LIGHT_FLASH_NONE (0)` while retaining the stale previous `mSvcLedColor` (`0xFF0000FF`), which previously fell through to solid `led_b = 255`.
  - `apply_svc_led_locked()` now treats `LIGHT_FLASH_NONE (0)` as an unconditional LED off, and `turn_off_led_locked()` clears both `led_pattern` (`0`) and `led_blink` (`0x00000000 0 0`).
- **Wallpaper Picker Restored + Default Lock Screen Wallpaper (`DressRoom` + `DynamicLockscreen` + `SystemUI.apk` + `wallpaper-res.apk`):**
  - Restored Samsung's stock One UI 2.0 **Wallpapers** app (`DressRoom.apk`, `com.samsung.android.app.dressroom`) and **Wallpaper services** (`DynamicLockscreen.apk`), fixing changing wallpapers from **Settings → Wallpaper**, **Home screen → Wallpapers**, and **Gallery → Set as wallpaper**.
  - Replaced the leftover Galaxy S5 geometric blue crystal default lock screen wallpapers (`keyguard_default_wallpaper*.webp` and thumbnails) inside `SystemUI.apk` with the classic stock **Galaxy Note 3 Oil Painting** wallpaper, 4-byte aligned `wallpaper-res.apk`, and renamed the Gallery album from Polish `Tapety S5` to `Note 3 Wallpapers`.
- **Lockscreen PIN / Pattern / Password Fix (Pure Software Keymaster 3.0):**
  - Removed legacy Qualcomm Keymaster 0.3 `/system/vendor/lib/hw/keystore.msm8974.so` (which caused `libkeymaster3device.so` to advertise `security_level=TRUSTED_ENVIRONMENT` and reject software `gatekeeperd` auth tokens with `KeyStoreException: Key user not authenticated`, leaving lockscreen on Swipe, reporting "PIN incorrect", and causing reboot loops). `android.hardware.keymaster@3.0-impl.so` now cleanly uses pure software Keymaster 3.0 (`security_level=SOFTWARE`), matching Galaxy S5.
- **Gallery Photo Editor Crash Fix (`libsecimaging.camera.samsung.so` ARMv7-A Patch):**
  - Fixed `SIGILL (ILL_ILLOPC)` crash in `EglProgramManagerImpl::loadEffectShader()` (`0x1f50e`) by patching all 58 ARMv8-only instructions in `/system/lib/libsecimaging.camera.samsung.so` (`5× ldab`, `36× vsel*`, `9× vcvta`, `3× vrinta`, `2× vmaxnm`, `2× vcvtp`, `1× vcvtm`) into pure ARMv7-A VFPv4 (14 in-place + 44 `b.w` stubs in `PT_LOAD[2]` cave `0x36560..0x36fff`).
- **Quick Settings Flashlight Brightness Levels 1–5 & Clean Turn-Off (`libcameraservice.so`):**
  - Patched both `CameraHardwareInterfaceFlashControl::setTorchMode(String8, bool, int)` (`0x97a90` → `0x104d50`) and 2-arg turn-off (`0x97904` → `0x104d96`) to drive Note 3's MAX77803 hardware torch current (`/sys/class/leds/torch-sec1/brightness`, `max_brightness=15`) across levels `{1, 3, 6, 10, 15}` without flicker and cleanly write `0` before & after `disconnectCameraDevice()` on turn-off.
- **Dialer Secret Codes Restored (`*#06#`, `*#0*#`, `*#1234#`, `*#0011#`, `*#0228#`, `*#232338#`, `*#232339#`):**
  - Installed `/system/etc/sm-n9005_keystrings.dat` alongside Samsung's `DRParser`, `DeviceKeystring`, `HwModuleTest`, `FactoryCameraFB`, `serviceModeApp_FB`, `ModemServiceMode`, and `WlanTest` so IMEI, Hardware Diagnostics, ServiceMode, and WLAN Test codes work out of the box.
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
