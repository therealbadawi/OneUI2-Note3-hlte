# AnyKernel3 Configuration (`anykernel/`)

Contains [`anykernel.sh`](anykernel.sh) used by [`.github/workflows/build-bakasu-kernel.yml`](../.github/workflows/build-bakasu-kernel.yml) when packaging `OneUI2-Note3-hlte-BakaSU-Kernel.zip`.

- Uses `split_boot;` + `flash_boot;` to replace **only `zImage`** while keeping the One UI 2.0 Two-Stage Init (`2SI`) ramdisk, `QCDT v1` device tree, boot offsets, `androidboot.selinux=permissive` cmdline, and Samsung `SEANDROIDENFORCE` footer intact.
- Targets `/dev/block/platform/msm_sdcc.1/by-name/boot` on `hlte` variants (`hlte`, `hltexx`, `hltetmo`, `hltecan`, `hltechn`, `hltekor`, plus `j4lte` property compatibility when flashed from a running One UI 2.0 ROM).
