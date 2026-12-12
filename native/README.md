# Native Components (`native/`)

Lightweight, bionic-linked 32-bit ARM (`armv7a-linux-androideabi29`) native C services and HALs built specifically for Samsung Galaxy Note 3 (`SM-N9005` / `hlte`, MSM8974) running One UI 2.0 (Android 10).

## Components

| Source | Installed Path | Role |
|---|---|---|
| [`hlte_lights.c`](hlte_lights.c) | `/system/vendor/lib/hw/lights.MSM8974.so` | Note 3 PM8941 QPNP RGB Notification & Charging LED HAL (`ISehLight@3.0` / `ILight@2.0` single-stream SvcLED control via `/sys/class/sec/led/{led_pattern,led_blink,led_r,led_g,led_b,led_lowpower}`). |
| [`hlte_keylight.c`](hlte_keylight.c) | `/system/bin/s5port_keylight` | Capacitive touchkey backlight daemon. Fail-closed LCD backlight check prevents buttons glowing with screen off, watches `sec_e-pen` for S Pen taps, and reloads live config from `/data/misc/hlte_buttons/keylight.cfg` via `inotify` (`0.0%` idle CPU). |
| [`hlte_timekeep.c`](hlte_timekeep.c) + [`s5port-timekeep.rc`](s5port-timekeep.rc) | `/system/vendor/bin/hlte_timekeep` + `/system/etc/init/s5port-timekeep.rc` | Time & date persistence across reboots via Qualcomm `/vendor/lib/libtime_genoff.so` (`time_daemon`) and RTC offset restore/save at `post-fs-data` and shutdown. |

## Compilation Notes

All 32-bit ARM binaries are compiled with Clang (`--target=armv7a-linux-androideabi29 -march=armv7-a`) and linked with `ld.lld` using `-z max-page-size=4096 -z common-page-size=4096` directly against Android 10's 32-bit bionic `/system/lib/bootstrap/libc.so` (and `/system/lib/liblog.so` for `lights.MSM8974.so`).
