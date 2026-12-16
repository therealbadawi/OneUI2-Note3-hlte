# One UI 2.0 (Android 10) for Samsung Galaxy Note 3 (`hlte` / `SM-N9005`)

![Android](https://img.shields.io/badge/Android-10-3DDC84?logo=android&logoColor=white)
![One UI](https://img.shields.io/badge/One%20UI-2.0-1428A0?logo=samsung&logoColor=white)
![Device](https://img.shields.io/badge/Device-Galaxy%20Note%203%20(hlte)-blue)
![Status](https://img.shields.io/badge/Release-Stable%201.3-brightgreen)
[![XDA Thread](https://img.shields.io/badge/XDA-Forum%20Thread-F59714?logo=xdadevelopers&logoColor=white)](https://xdaforums.com/t/rom-10-one-ui-2-0-hlte-sm-n9005-one-ui-2-0-stable-1-1-for-samsung-galaxy-note-3-lte.4812634/)

A clean, daily-driver port of **Samsung One UI 2.0 (Android 10)** for the **Samsung Galaxy Note 3 LTE (`SM-N9005` / `hlte`, MSM8974)**, combining the 32-bit Galaxy J4 (`SM-J400F` `J400FXXU9CVF1`) One UI 2.0 base with LineageOS 17.1 `hlte` kernel/vendor, built-in **`Nyx-hlte`** (`3.4.113-Nyx-hlte`) **BakaSU (`ReSukiSU`)** root support, and custom native Note 3 HALs, daemons, and stock-integrated Settings extensions.

> [!CAUTION]
> **Before flashing:** your device must be on the **Nordic (`NEE`) Modem (`CP` `N9005XXUGPQB1`) and Bootloader (`BL` `N9005XXSGBQD1`)** — download links: [**CP**](https://t.me/c/1222358827/34674) · [**BL**](https://t.me/c/1222358827/34675). See [Prerequisites](#️-prerequisites--nordic-nee-modem-cp--bootloader-bl-required).

> [!NOTE]
> This ROM port — including its custom native C HALs/daemons, bytecode patches, build tooling, and the stock-styled **Buttons** Settings panel — was developed with **AI** (directed and tested on real Galaxy Note 3 hardware with the community).

---

## Download & Discussion

| Release | File | Size | Download |
|---|---|---|---|
| **Stable 1.3** *(Latest)* | `OneUI2-Note3-hlte-Stable-1.3.zip` | 1.13 GiB | [Release v1.3](https://github.com/therealbadawi/OneUI2-Note3-hlte/releases/tag/v1.3) |

- **XDA Forums Thread:** [One UI 2.0 for Samsung Galaxy Note 3 LTE (`hlte` / `SM-N9005`)](https://xdaforums.com/t/rom-10-one-ui-2-0-hlte-sm-n9005-one-ui-2-0-stable-1-1-for-samsung-galaxy-note-3-lte.4812634/)

**Checksums (`OneUI2-Note3-hlte-Stable-1.3.zip`, `1152.09 MiB`):**
- **MD5:** `3c13c9032966892754b6bd76a0ae3429`
- **SHA-256:** `063793998deff828463838310b4966959924fb34c77522f82d37630cb05e0a67`

### Built-in & Standalone Kernel — `Nyx-hlte` (BakaSU / ReSukiSU)

- **Baked into Stable 1.3** (`3.4.113-Nyx-hlte`, `badawi@hlte`, with **BakaSU Manager v4.2.0-rc3 (`35309`) pre-installed as a system app** under `/system/app/BakaSU/`) and also available as a standalone TWRP add-on ZIP (`8.08 MiB`, for upgrading an existing One UI 2.0 install without re-flashing `/system`): [OneUI2-Note3-hlte-BakaSU-Kernel.zip](https://github.com/therealbadawi/OneUI2-Note3-hlte/releases/download/bakasu-kernel/OneUI2-Note3-hlte-BakaSU-Kernel.zip) ([Release `bakasu-kernel`](https://github.com/therealbadawi/OneUI2-Note3-hlte/releases/tag/bakasu-kernel))
  - **MD5:** `1685f898bef8302da7d61ee5381c3655`
  - **SHA-256:** `b451cf32a92ba47b350956a3eae29d8eed2a2e750859a41a6368d50a67d1003c`
- Built via GitHub Actions from `LineageOS/android_kernel_samsung_msm8974` (`lineage-17.1`, `3.4.113-Nyx-hlte`) with [Baka-SU/BakaSU](https://github.com/Baka-SU/BakaSU) manual hooks (`CONFIG_KSU_MANUAL_HOOK=y`, `CONFIG_KSU_MULTI_MANAGER_SUPPORT=y`), full **BakaSU module & Zygisk support** (`init.real` PID 1 `init.rc`/keyring hooks, ARM32 `stat64` `st_size` fix, manual `sys_read` hook, `CONFIG_TMPFS_XATTR=y` + `CONFIG_TMPFS_POSIX_ACL=y`, and writable `/debug_ramdisk` `tmpfs`), `throne_tracker.c` `/system/app/BakaSU/BakaSU.apk` fallback support, **native Knox `0x0` / verified-boot `/proc/cmdline` spoofing** (`ro.boot.warranty_bit=0`, `ro.boot.verifiedbootstate=green`, `ro.boot.flash.locked=1`, `ro.boot.veritymode=enforcing`), **`adreno_idler`** (`27 MHz` idle), **Boeffla Wakelock Blocker (`1.1.0-nyx`)**, **`bcmdhd` Wi-Fi power optimizations**, **Westwood+ TCP**, **`row` default I/O**, **`PM_WAKELOCKS_GC`**, and stripped kernel debug bloat.
- **Root Manager:** **BakaSU (`35309`, `armeabi-v7a`)** works out of the box on **Stable 1.3** (survives factory reset). Standalone kernel users should install a matching `35309+` `armeabi-v7a` manager APK from [Baka-SU/BakaSU Actions (`Build Manager`)](https://github.com/Baka-SU/BakaSU/actions/workflows/build-manager.yml) — older `35171` / `34996` APKs report *"Manager update required"*. *(Script/Zygisk modules such as ReZygisk & LSPosed work out of the box; for modules that modify `/system` files on Linux 3.4, install an ARMv7 Magic Mount metamodule such as [`meta-magic_mount-rs`](https://github.com/Tools-cx-app/meta-magic_mount-rs/releases) since kernel `overlayfs` is absent.)*

---

## Highlights & Features

- **Core Hardware, Security & Connectivity**
  - Calls, SMS, 4G LTE mobile data, IMEI, Bluetooth, GPS, and sensors working out of the box
  - **Lockscreen PIN / Pattern / Password** working cleanly across reboots via pure software Keymaster 3.0 (`security_level=SOFTWARE`, legacy `keystore.msm8974.so` Keymaster 0.3 removed)
  - **Native Knox `0x0` & Samsung App Compatibility (zero LSPosed overhead):** kernel `/proc/cmdline` spoofing (`ro.boot.warranty_bit=0`, `verifiedbootstate=green`, `flash.locked=1`), `ro.config.tima=0`, cleared `ro.config.iccc_version`, `user`/`release-keys` system & vendor props, `wlan.wfd.hdcp=disable` (**Smart View**), and 0-byte `/system/lib/libhal.wsm.samsung.so` (**Galaxy Wearable**)
  - Wi-Fi stays connected with screen off **with hardware suspend power optimizations enabled (`wifi_suspend_optimizations_enabled=1`, `bcn_li_dtim=3`, unicast packet filtering, reduced 250 ms RX/ctrl wakelock hold, `wifi_scan_always_enabled=0`)**, real hardware Wi-Fi MAC address in **About phone → Status**, faster Wi-Fi/Bluetooth toggle response, **working Mobile Hotspot (Wi-Fi Tethering)** via AOSP `IHostapd@1.1` fallback in `wifi-service.jar`, and default `GB` (channels 1–13 & 5 GHz) regulatory domain when no SIM card is inserted
  - Persistent date & time across reboots via native Qualcomm `hlte_timekeep` (`libtime_genoff.so` + RTC offset backup)
  - Dialer secret codes (`*#06#`, `*#0*#`, `*#1234#`, `*#0011#`, `*#0228#`, `*#232338#`, `*#232339#`) working out of the box (`/system/etc/sm-n9005_keystrings.dat`)
- **Camera (13MP Sony IMX135), Photo Editor & Flashlight**
  - Full 13MP photo & video capture, working tap-to-focus, smooth zoom, exposure compensation, clean video audio, fixed live **Effects / Filters** previews on Adreno 330, and fixed **"Server error"** crash when switching to front camera after using color effects/filters (`libseccameracore.so`)
  - **Gallery Photo Editor (`PhotoEditor_Q2_Lite`)** working without crashes — patched all 58 ARMv8-only instructions in `libsecimaging.camera.samsung.so` (`ldab`, `vsel*`, `vmaxnm`, `vcvta`/`vcvtp`/`vcvtm`, `vrinta`) to pure ARMv7-A VFPv4
  - Quick Settings **Flashlight brightness slider (Levels 1–5) & clean turn-off** working natively on Note 3's MAX77803 hardware torch (`libcameraservice.so` → `/sys/class/leds/torch-sec1/brightness`)
- **S Pen & Note 3 Hardware**
  - S Pen hover pointer cursor (`USP Level 30`), **Samsung Keyboard S Pen detection** fixed (patched `AbstractCandidateCustomButtonLayout` `Button` → `ImageButton` `ClassCastException` in `SamsungIMEv3.5.apk`), capacitive Recents & Back key taps with S Pen, and capacitive key backlight response on S Pen taps
  - Physical **RGB Notification & Charging LED** fixed end-to-end via custom Note 3 PM8941 QPNP HAL (`hlte_lights.c`), `Note3LedOverlay`, and `services.jar` Notification LED patch (auto-dimming blue / custom RGB blink for all default & high-priority apps, clean turn-off on wake/dismiss)
  - Capacitive buttons never light up while the screen is off
  - Stock Samsung **Wallpapers** picker (`DressRoom` + `DynamicLockscreen`) working from Settings, Home screen, and Gallery ("Set as wallpaper"), with classic stock Galaxy Note 3 Oil Painting home & lock screen defaults (`SystemUI.apk` + `wallpaper-res.apk`)
- **Stock-Integrated Buttons Panel (`Note3Buttons`)**
  - Baked natively into **Settings → Advanced features → Buttons** (and Settings Search) with stock One UI 2.0 Light/Dark styling, RTL support, and **106 languages**:
    - Capacitive backlight master switch, timeout (`1.5s`, `3s`, `6s`, `10s`, or `Don't turn off` while screen is on), illuminate only when buttons are pressed, and S Pen tap backlight toggle
    - Quick launch Camera (`Off`, `Double press · Home button`, `Double press · Power button`)
    - Answer call with Home button, End call with Power button, Prevent ringing (`Power + Vol Up`), and Touch interactions vibration
- **Device Care, Battery Life, Thermals & Polish**
  - Full **Device Care → Battery usage** working with real **Screen on time**, hourly & 7-day graphs, per-app battery drain stats, and **Sleeping apps (MARs)** via a custom Power-only Snapdragon-safe `SamsungDeviceHealthManagerService` (`SDHMS`, including `sendCommand` null-safety) + untouched stock `SmartManager_v5` (zero Exynos thermal/DVFS throttling, zero SSRM warnings)
  - **Dual Messenger** restored and unlocked for **all user-installed apps**
  - Unsupported fingerprint setup options cleanly removed
  - **Battery & Thermal Optimizations (`Nyx-hlte` + ROM):** Adreno 330 drops cleanly to `27 MHz` during UI/compositor idle (`adreno_idler`), Boeffla Wakelock Blocker (`1.1.0-nyx`), tightened Android 10 Deep Doze timings (`device_idle_constants`), background Wi-Fi/BLE & Nearby Device Scanning disabled by default (`nearby_scanning_enabled=0`), `s5port_rng` 180s boot CPU spin & audit flood eliminated, `iorapd`/`traced` daemons disabled, `init.qcom.rc` + `hlte-tweaks.rc` aligned (`hispeed_freq` & `input_boost_freq` `960 MHz`, `timer_rate 50000`, `timer_slack 120000`, `laptop_mode 2`, `dirty_writeback_centisecs 3000`, `row` I/O, `westwood` TCP), dynamic Snapdragon `SS` thermal control (`thermal-engine-8974.conf`: 68 °C CPU / 70 °C POPMEM / 75 °C GPU + 115 °C monitor), `quicken` install dexopt with 2 `dex2oat` threads, active 1 GB ZRAM swap (`swapon_all`), and idle loop fixes (`EpdgService` removed, `cscfeature.xml` stub, `SatsService` & SDP patches)

---

## ⚠️ Prerequisites — Nordic (`NEE`) Modem (CP) & Bootloader (BL) REQUIRED

> [!CAUTION]
> **Your `SM-N9005` (`hlte`) MUST be running the Nordic (`NEE`) Bootloader (`BL`) and Modem (`CP`) before you flash this ROM.**
> Other/older/mismatched `BL` / `CP` / `CSC` versions can cause **missing IMEI / No SIM** and **Wi-Fi finding 0 networks**. This was confirmed by testers (e.g. IMEI fixed after switching to the Nordic modem).

| Component | Version | Download |
|---|---|---|
| **Nordic Modem (`CP`)** | `N9005XXUGPQB1` | [**Download CP (Telegram)**](https://t.me/c/1222358827/34674) |
| **Nordic Bootloader (`BL`)** | `N9005XXSGBQD1` | [**Download BL (Telegram)**](https://t.me/c/1222358827/34675) |

- **Alternative (full Nordic `NEE` Lollipop firmware):** [SamFw — SM-N9005 `NEE`](https://samfw.com/firmware/SM-N9005/NEE)
- **How to flash (Odin, PC):** Boot to **Download Mode** → in **Odin** load the `CP` file in the **CP** slot and the `BL` file in the **BL** slot → **Start** → boot back to TWRP and flash this ROM.
- You can verify your current versions in **Settings → About phone → Software information → Baseband version** (should show `N9005XXUGPQB1`).

---

## Installation (TWRP)

> [!IMPORTANT]
> 1. **Install the Nordic `CP` + `BL` first** (see [Prerequisites](#️-prerequisites--nordic-nee-modem-cp--bootloader-bl-required) above).
> 2. Make a full TWRP backup of your current ROM and EFS before flashing. This ROM is built for **`SM-N9005` (`hlte`)** with a >= 2.3 GiB `/system` partition (image size is `2169 MiB`).

### Clean Flash (Recommended from another ROM)
1. Flash the **Nordic `CP` + `BL`** with Odin (see Prerequisites).
2. Boot into **TWRP Recovery**.
3. Go to **Wipe → Advanced Wipe** and wipe: `Dalvik / ART Cache`, `Cache`, `System`, and `Data`.
4. Flash `OneUI2-Note3-hlte-Stable-1.3.zip`.
5. Reboot to System (first boot takes ~3–5 minutes).

### Dirty Flash (Upgrading from Stable 1.0 / 1.1 / 1.2 / Beta 8)
1. Make sure you are already on the **Nordic `CP` + `BL`**.
2. Boot into **TWRP Recovery**.
3. Flash `OneUI2-Note3-hlte-Stable-1.3.zip`.
4. Wipe `Dalvik / ART Cache` and `Cache`, then reboot.

---

## Repository Structure

```text
├── README.md                                  # Project overview, download & installation guide
├── CHANGELOG.md                               # Full changelog from Beta series to Stable 1.3
├── .github/workflows/
│   ├── build-bakasu-kernel.yml                # GitHub Actions CI for Nyx-hlte BakaSU kernel
│   └── build-rom.yml                          # GitHub Actions CI for full & repack One UI 2.0 ROM builds
├── anykernel/
│   ├── README.md
│   ├── anykernel.sh                           # AnyKernel3 zImage-only flasher config for hlte
│   └── tools_src/
│       └── repack_qcdt_boot.c               # Freestanding ARM32 QCDT boot image zImage swapper
├── native/                                    # Custom ARM32 C HALs & daemons for hlte
│   ├── README.md
│   ├── hlte_lights.c                          # PM8941 QPNP RGB Notification & Charging LED HAL
│   ├── hlte_keylight.c                        # Capacitive touchkey backlight daemon (inotify + S Pen)
│   ├── hlte_timekeep.c                        # Qualcomm time_daemon / RTC time persistence daemon
│   └── s5port-timekeep.rc                     # Init service for hlte_timekeep
├── apps/
│   └── Note3Buttons/                          # Stock One UI 2.0 Buttons panel (IA_SETTINGS + Search)
│       ├── README.md
│       └── build_note3_buttons_apk.py         # Reproducible APK + 106-locale builder & DEX verifier
└── scripts/
    ├── README.md
    ├── build_hlte_oneui2.py                   # Reproducible ext4 image patcher & flashable zip builder
    ├── verify_hlte_rom.py                     # Automated 34-point ROM ZIP, boot.img & ext4 verifier
    ├── sdat2img.py                            # Android OTA transfer.list + new.dat -> ext4 converter
    ├── patch_hlte_bakasu.py                   # BakaSU (ReSukiSU) manual-hook kernel patcher
    └── patch_hlte_battery.py                  # Nyx-hlte power/efficiency kernel patcher
```

---

## Credits & Acknowledgments

- **Samsung Electronics** for One UI 2.0 (`SM-J400F` `J400FXXU9CVF1`) firmware
- **Galaxy S5 (`G900F`) One UI 2.0** port base developers
- **LineageOS `hlte` maintainers** for the Android 10 kernel & MSM8974 vendor base
- **Testers & Community** (especially Bogdy & Mau) for logs, keylayout/audio fixes, and continuous testing
