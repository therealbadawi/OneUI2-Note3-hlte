# Build Scripts (`scripts/`)

Reproducible build automation for assembling `OneUI2-Note3-hlte-Stable-1.2.zip` directly from the extracted base partitions (`s5/system.img`, `j4/system.img`, `hlte/system.img`, `hlte/boot.img`) and custom Note 3 artifacts (`hlte_keylight`, `hlte_timekeep`, `lights.MSM8974.hlte.so`, `libsecimaging.camera.samsung.armv7.so`, `Note3LedOverlay.apk`, `Note3Buttons.apk`, and `sm-n9005_keystrings.dat`).

## Usage

Set environment variables (or place extracted inputs in `$WORK_DIR`) and run:

```bash
WORK_DIR=/path/to/work_oneui2 \
OUT_ZIP=/path/to/OneUI2-Note3-hlte-Stable-1.2.zip \
python3 scripts/build_hlte_oneui2.py
```

Required tools: `python3`, `debugfs`, `e2fsck`, `resize2fs`, `gzip`, `zip`, `clang`, `ld.lld`, `aapt2`, `javac` (JDK 17), `d8`, and `apksigner`.
