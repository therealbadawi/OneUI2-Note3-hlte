# AnyKernel3 Configuration (`anykernel/`)

Contains [`anykernel.sh`](anykernel.sh) and [`tools_src/repack_qcdt_boot.c`](tools_src/repack_qcdt_boot.c) used by [`.github/workflows/build-bakasu-kernel.yml`](../.github/workflows/build-bakasu-kernel.yml) when packaging `OneUI2-Note3-hlte-BakaSU-Kernel.zip`.

- Compiles `tools_src/repack_qcdt_boot.c` as a static freestanding ARMv7 EABI binary (`tools/repack_qcdt_boot`) and invokes it from `anykernel.sh` to replace **only `zImage`** while keeping the One UI 2.0 Two-Stage Init (`2SI`) ramdisk, `QCDT v1` device tree, boot offsets, `os_version`, `androidboot.selinux=permissive` cmdline, and Samsung `SEANDROIDENFORCE` footer intact (plus MD5 read-back verification after flashing).
- Bypasses `magiskboot repack` because modern `magiskboot` re-compresses ARM32 `zImage` payloads inside the stock decompressor stub and its Rust relocator misses GCC 4.9 `ldr rX, [pc, rX]` PC-relative GOT loads in `hlte`'s `head.o` / `xz_crc32_init`.
- Targets `/dev/block/platform/msm_sdcc.1/by-name/boot` (with `/dev/block/bootdevice/by-name/boot` fallback) on `hlte` variants (`hlte`, `hltexx`, `hltetmo`, `hltecan`, `hltechn`, `hltekor`, plus `j4lte` property compatibility when flashed from a running One UI 2.0 ROM).
