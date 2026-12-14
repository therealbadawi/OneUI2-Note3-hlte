### AnyKernel3 Ramdisk Mod Script
## osm0sis @ xda-developers

### AnyKernel setup
# global properties
properties() { '
kernel.string=Nyx-hlte BakaSU Kernel (OneUI2 Note3)
do.devicecheck=1
do.modules=0
do.systemless=0
do.cleanup=1
do.cleanuponabort=0
device.name1=hlte
device.name2=hltexx
device.name3=hltetmo
device.name4=hltecan
device.name5=hltechn
device.name6=hltekor
device.name7=j4lte
supported.versions=
supported.patchlevels=
supported.vendorpatchlevels=
'; } # end properties


### AnyKernel install
# boot shell variables
BLOCK=/dev/block/platform/msm_sdcc.1/by-name/boot;
IS_SLOT_DEVICE=0;
RAMDISK_COMPRESSION=auto;
PATCH_VBMETA_FLAG=auto;

# import functions/variables and setup patching - see for reference (DO NOT REMOVE)
. tools/ak3-core.sh;

# boot install (bypass magiskboot repack, whose ARM32 zImage stub relocator corrupts hlte's GCC 4.9 head.o)
if [ ! -e "$BLOCK" ] && [ -e /dev/block/bootdevice/by-name/boot ]; then
  BLOCK=/dev/block/bootdevice/by-name/boot;
fi;
[ -e "$BLOCK" ] || abort "Boot partition not found. Aborting...";
[ -f "$AKHOME/zImage" ] || abort "Missing zImage payload. Aborting...";
[ -f "$BIN/repack_qcdt_boot" ] || abort "Missing repack_qcdt_boot tool. Aborting...";
chmod 755 "$BIN/repack_qcdt_boot" 2>/dev/null;

ui_print " " "Dumping boot partition...";
dd if="$BLOCK" of="$BOOTIMG" bs=1048576 || abort "Dumping boot partition failed. Aborting...";

ui_print " " "Repacking QCDT boot image with BakaSU zImage...";
REPACK_LOG="$("$BIN/repack_qcdt_boot" "$BOOTIMG" "$AKHOME/zImage" "$AKHOME/boot-new.img" 2>&1)" || abort "QCDT repack failed: $REPACK_LOG";
ui_print " " "$REPACK_LOG";

[ -s "$AKHOME/boot-new.img" ] || abort "No repacked boot image found. Aborting...";
NEW_SZ="$(wc -c < "$AKHOME/boot-new.img")";
PART_SZ="$(wc -c < "$BOOTIMG")";
[ "$NEW_SZ" -le "$PART_SZ" ] || abort "New image ($NEW_SZ) exceeds boot partition ($PART_SZ). Aborting...";

ui_print " " "Flashing repacked boot image ($NEW_SZ bytes)...";
PAGES=$(( (NEW_SZ + 2047) / 2048 ));
PAD_REM=$(( PAGES * 2048 - NEW_SZ ));
if [ "$PAD_REM" -gt 0 ]; then
  dd if=/dev/zero bs=1 count="$PAD_REM" >> "$AKHOME/boot-new.img" || abort "Padding boot image failed. Aborting...";
fi;
blockdev --setrw "$BLOCK" 2>/dev/null;
dd if="$AKHOME/boot-new.img" of="$BLOCK" bs=2048 || abort "Flashing boot image failed. Aborting...";
sync;

EXP_MD5="$(md5sum "$AKHOME/boot-new.img" | cut -d' ' -f1)";
GOT_MD5="$(dd if="$BLOCK" bs=2048 count="$PAGES" 2>/dev/null | md5sum | cut -d' ' -f1)";
[ -n "$EXP_MD5" ] && [ "$EXP_MD5" = "$GOT_MD5" ] || abort "Boot flash read-back mismatch ($EXP_MD5 != $GOT_MD5). Aborting...";
ui_print " " "Verified boot flash MD5: $EXP_MD5";
## end boot install

