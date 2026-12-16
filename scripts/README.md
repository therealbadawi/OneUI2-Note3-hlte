# Build Scripts (`scripts/`)

Reproducible build automation for One UI 2.0 (`hlte` / `SM-N9005`):

- [`build_hlte_oneui2.py`](build_hlte_oneui2.py) — Assembles `OneUI2-Note3-hlte-Stable-1.3.zip` from base partitions (`s5/system.img`, `j4/system.img` or `--j4-dir`, `hlte/system.img`, `hlte/boot.img`) and custom Note 3 artifacts (`hlte_keylight`, `hlte_timekeep`, `lights.MSM8974.hlte.so`, `libsecimaging.camera.samsung.armv7.so`, `Note3LedOverlay.apk`, `Note3Buttons.apk`, and `sm-n9005_keystrings.dat`), with `--kernel-zimage` QCDT boot repacking (`buildvariant=user`), `--bakasu-apk` `/system/app/BakaSU` installation, `--base-zip` incremental repacking, programmatic `sec_touchkey.kl` (scancode 139 → `APP_SWITCH VIRTUAL`), programmatic `audio_policy_configuration_sec.xml` (`deep_buffer` removal + XML validation), `/system/bin/s5port_rng` 80%-CPU boot loop fix, `swapon_all` 1 GB ZRAM activation, synchronized ROM power scripts (`hlte-tweaks.rc`, `hlte_spen_init.sh`, `init.qcom.rc`, `build.prop`), native Knox `0x0`/Smart View/Galaxy Wearable fixes, and idempotent `wifi-service.jar` bytecode patching (Wi-Fi MAC/randomization + Mobile Hotspot AOSP `IHostapd@1.1` fallback). Used by [`.github/workflows/build-rom.yml`](../.github/workflows/build-rom.yml).
- [`verify_hlte_rom.py`](verify_hlte_rom.py) — Automated 29-point ROM ZIP, `hlteport.md5`, `boot.img`, `e2fsck`, and ext4 `system.img` regression gate run in CI before publishing GitHub Releases.
- [`sdat2img.py`](sdat2img.py) — Self-contained Android OTA `transfer.list` + `new.dat` to raw ext4 converter used by [`.github/workflows/build-rom.yml`](../.github/workflows/build-rom.yml) to unpack LineageOS 17.1 `hlte` base images.
- [`patch_hlte_bakasu.py`](patch_hlte_bakasu.py) — Applies **BakaSU (`ReSukiSU`)** manual syscall hooks (`fs/stat.c`, `fs/open.c`, `fs/exec.c`, `kernel/sys.c`), `drivers/kernelsu` Kconfig/Makefile wiring, `throne_tracker.c` `/system/app/BakaSU/BakaSU.apk` crowning fallback, `fs/proc/cmdline.c` Knox `0x0` / verified-boot spoofing (`androidboot.warranty_bit=0`, `verifiedbootstate=green`, `flash.locked=1`, `veritymode=enforcing`), `preinit_runner` `ld.lld` fallback, battery optimizations via [`patch_hlte_battery.py`](patch_hlte_battery.py), `--localversion` (default `-Nyx-hlte`), and `lineage_hlte_bcm2079x_defconfig` flags to `LineageOS/android_kernel_samsung_msm8974` (`lineage-17.1`, Linux `3.4.113`). Used by [`.github/workflows/build-bakasu-kernel.yml`](../.github/workflows/build-bakasu-kernel.yml).
- [`patch_hlte_battery.py`](patch_hlte_battery.py) — Applies verified `Nyx-hlte` power/efficiency kernel patches (`adreno_idler` down to 27 MHz in `governor_msm_adreno_tz.c`, Boeffla Wakelock Blocker `1.1.0-nyx` in `drivers/base/power/wakeup.c`, `bcmdhd` BCM4339 RX/ctrl wakelock timeout reduction `500 → 250 ms` + suspend beacon/roam thresholds + trace removal, Westwood+ default TCP, `row` default I/O scheduler, `CONFIG_PM_WAKELOCKS_GC=y`, interactive default governor, and removal of runtime debug/profiling bloat).

## Usage

### 1. Assemble & Verify ROM ZIP

```bash
python3 scripts/build_hlte_oneui2.py \
  --work-dir /path/to/work_oneui2 \
  --j4-dir /path/to/j4_files \
  --kernel-zimage /path/to/zImage \
  --bakasu-apk /path/to/BakaSU-armeabi-v7a-release.apk \
  --out-zip /path/to/OneUI2-Note3-hlte-Stable-1.3.zip

python3 scripts/verify_hlte_rom.py /path/to/OneUI2-Note3-hlte-Stable-1.3.zip \
  --expected-version "Stable 1.3"
```

Required tools: `python3`, `debugfs`, `e2fsck`, `resize2fs`, `pigz` (or `gzip`), `brotli`, `zip`, `unzip`.

### 2. Patch Kernel Tree for BakaSU & Nyx-hlte Power Tweaks

```bash
python3 scripts/patch_hlte_bakasu.py --localversion=-Nyx-hlte /path/to/android_kernel_samsung_msm8974
```
