# One UI 2.0 (Android 10) for Samsung Galaxy Note 3 (`hlte` / `SM-N9005`)

![Android](https://img.shields.io/badge/Android-10-3DDC84?logo=android&logoColor=white)
![One UI](https://img.shields.io/badge/One%20UI-2.0-1428A0?logo=samsung&logoColor=white)
![Device](https://img.shields.io/badge/Device-Galaxy%20Note%203%20(hlte)-blue)
![Status](https://img.shields.io/badge/Release-Stable%201.0-brightgreen)

A clean, daily-driver port of **Samsung One UI 2.0 (Android 10)** for the **Samsung Galaxy Note 3 LTE (`SM-N9005` / `hlte`, MSM8974)**, combining the 32-bit Galaxy J4 (`SM-J400F` `J400FXXU9CVF1`) One UI 2.0 base with LineageOS 17.1 `hlte` kernel/vendor and custom native Note 3 HALs, daemons, and stock-integrated Settings extensions.

> [!NOTE]
> This ROM port — including its custom native C HALs/daemons, bytecode patches, build tooling, and the stock-styled **Buttons** Settings panel — was developed with **AI** (directed and tested on real Galaxy Note 3 hardware with the community).

---

## Download

| Release | File | Size | Download |
|---|---|---|---|
| **Stable 1.0** | `OneUI2-Note3-hlte-Stable-1.0.zip` | ~1.18 GB | [Google Drive](https://drive.google.com/file/d/1i8sSsUnZhhdU3ty3ywjbpOYooShbKSB4/view?usp=drivesdk) |

**Checksums (`OneUI2-Note3-hlte-Stable-1.0.zip`):**
- **MD5:** `495fc77dbd676a4bef3986b78edb99e0`
- **SHA-256:** `7c91d1f857edb277ee5c680eae5b19cff97d2a358fc75a8ceb5d4b127f3b07`

---

## Highlights & Features

- **Core Hardware & Connectivity**
  - Calls, SMS, 4G LTE mobile data, IMEI, Bluetooth, GPS, and sensors working out of the box
  - Wi-Fi stays connected with screen off, real hardware Wi-Fi MAC address in **About phone → Status**, and faster Wi-Fi/Bluetooth toggle response
  - Persistent date & time across reboots via native Qualcomm `hlte_timekeep` (`libtime_genoff.so` + RTC offset backup)
- **Camera (13MP Sony IMX135)**
  - Full 13MP photo & video capture, working tap-to-focus, smooth zoom, exposure compensation, clean video audio, and fixed live **Effects / Filters** previews on Adreno 330
- **S Pen & Note 3 Hardware**
  - S Pen hover pointer cursor (`USP Level 30`), capacitive Recents & Back key taps with S Pen, and capacitive key backlight response on S Pen taps
  - Physical **RGB Notification & Charging LED** fixed via custom Note 3 PM8941 QPNP HAL (`hlte_lights.c`) + `Note3LedOverlay`
  - Capacitive buttons never light up while the screen is off
  - Stock Galaxy Note 3 home & lock screen wallpapers
- **Stock-Integrated Buttons Panel (`Note3Buttons`)**
  - Baked natively into **Settings → Advanced features → Buttons** (and Settings Search) with stock One UI 2.0 Light/Dark styling, RTL support, and **106 languages**:
    - Capacitive backlight master switch, timeout (`1.5s`, `3s`, `6s`, `10s`, or `Don't turn off` while screen is on), illuminate only when buttons are pressed, and S Pen tap backlight toggle
    - Quick launch Camera (`Off`, `Double press · Home button`, `Double press · Power button`)
    - Answer call with Home button, End call with Power button, Prevent ringing (`Power + Vol Up`), and Touch interactions vibration
- **Extras & Polish**
  - **Dual Messenger** restored and unlocked for **all user-installed apps**
  - Stock Samsung Photo Editor & Battery Usage fixed; unsupported fingerprint setup options cleanly removed
  - Safe debloat, 1 GB ZRAM swap, and balanced MSM8974 interactive governor & I/O tuning

---

## Installation (TWRP)

> [!IMPORTANT]
> Make a full TWRP backup of your current ROM and EFS before flashing. This ROM is built for **`SM-N9005` (`hlte`)** with a >= 2.3 GiB `/system` partition (image size is `2196 MiB`).

### Clean Flash (Recommended from another ROM)
1. Boot into **TWRP Recovery**.
2. Go to **Wipe → Advanced Wipe** and wipe: `Dalvik / ART Cache`, `Cache`, `System`, and `Data`.
3. Flash `OneUI2-Note3-hlte-Stable-1.0.zip`.
4. Reboot to System (first boot takes ~3–5 minutes).

### Dirty Flash (Upgrading from Beta 8)
1. Boot into **TWRP Recovery**.
2. Flash `OneUI2-Note3-hlte-Stable-1.0.zip`.
3. Wipe `Dalvik / ART Cache` and `Cache`, then reboot.

---

## Repository Structure

```text
├── README.md                                  # Project overview, download & installation guide
├── CHANGELOG.md                               # Full changelog from Beta series to Stable 1.0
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
    └── build_hlte_oneui2.py                   # Reproducible ext4 image patcher & flashable zip builder
```

---

## Credits & Acknowledgments

- **Samsung Electronics** for One UI 2.0 (`SM-J400F` `J400FXXU9CVF1`) firmware
- **Galaxy S5 (`G900F`) One UI 2.0** port base developers
- **LineageOS `hlte` maintainers** for the Android 10 kernel & MSM8974 vendor base
- **Testers & Community** (especially Bogdy & Mau) for logs, keylayout/audio fixes, and continuous testing
