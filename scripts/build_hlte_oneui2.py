#!/usr/bin/env python3
import argparse
import hashlib
import os
import re
import shutil
import stat
import struct
import subprocess
import sys
import xml.etree.ElementTree as ET
import zipfile
import zlib

WORK = os.environ.get("WORK_DIR", os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))
S5_IMG = os.path.join(WORK, "s5/system.img")
J4_IMG = os.path.join(WORK, "j4/system.img")
J4_DIR = os.environ.get("J4_DIR", "")
HLTE_IMG = os.path.join(WORK, "hlte/system.img")
HLTE_BOOT = os.path.join(WORK, "hlte/boot.img")
OUT_DIR = os.path.join(WORK, "out")
STAGE_HLTE_VENDOR = os.path.join(WORK, "stage_hlte_vendor")
STAGE_S5_OVERLAY = os.path.join(WORK, "stage_s5_overlay")
ROM_VERSION = os.environ.get("ROM_VERSION", "Stable 1.3")
KERNEL_ZIMAGE = os.environ.get("KERNEL_ZIMAGE", "")
BAKASU_APK = os.environ.get("BAKASU_APK", "")
FINAL_ZIP = os.environ.get("OUT_ZIP", os.path.join(WORK, "OneUI2-Note3-hlte-Stable-1.3.zip"))

# Target ext4 size: 588800 * 4096 = 2,411,724,800 bytes (2300 MiB)
# Note 3 hlte system partition is 2,415,919,104 bytes (2304 MiB)
TARGET_BLOCKS = 588800

DEBLOAT_PATHS = [
    # Remove S5 perf override that kills mpdecision (keeps all 4 CPU cores online & GPU locked at 320 MHz)
    "/system/etc/init/s5port-perf.rc",
    # Remove S5 SecSettings oat/odex (compiled from S5's fingerprint-forced SecSettings; we restore stock J4 SecSettings)
    "/system/priv-app/SecSettings/oat",
    # Remove stale oat/vdex for com.samsung.bbccommon.jar (we patch PmWrapper.getPossibleDualAppPackages for All-Apps Dual Messenger)
    "/system/framework/oat/arm/com.samsung.bbccommon.odex",
    "/system/framework/oat/arm/com.samsung.bbccommon.vdex",
    # Remove stale oat/vdex for wifi-service.jar (we disable unsupported connected MAC randomization to fix Wi-Fi MAC & turn-on speed)
    "/system/framework/oat/arm/wifi-service.odex",
    "/system/framework/oat/arm/wifi-service.vdex",
    # Remove stale oat/vdex/art for services.jar (we patch NotificationManagerService & NotificationRecord for Note 3 Notification LED)
    "/system/framework/oat/arm/services.odex",
    "/system/framework/oat/arm/services.vdex",
    "/system/framework/oat/arm/services.art",
    # Remove stale oat/vdex for SamsungIMEv3.5.apk (we patch AbstractCandidateCustomButtonLayout for S Pen detection)
    "/system/app/SamsungIMEv3.5/oat",
    # Remove S5 shell timekeep script (replaced by native /system/vendor/bin/hlte_timekeep)
    "/system/bin/s5port_timekeep.sh",
    # Non-essential system directories / files
    "/system/recovery-from-boot.bak",
    "/system/tts",
    "/system/hidden",
    # Replace Google WebView with LineageOS AOSP WebView (fixes GApps login crash)
    "/system/app/WebViewGoogle",
    "/system/app/TrichromeLibrary",
    # /system/app bloat
    "/system/app/GoogleTTS",
    "/system/app/talkback",
    "/system/app/KidsHome_Installer",
    "/system/app/GearManagerStub",
    "/system/app/DuoStub",
    "/system/app/BasicDreams",
    "/system/app/PhotoTable",
    "/system/app/WebManual",
    "/system/app/EasterEgg",
    "/system/app/KnoxAttestationAgent",
    "/system/app/SecurityLogAgent",
    "/system/app/AllshareMediaShare",
    "/system/app/AllshareFileShare",
    "/system/app/AutomationTest_FB",
    "/system/app/SilentLog",
    "/system/app/DictDiotekForSec",
    "/system/app/ChocoEUKor",
    "/system/app/CoolEUKor",
    "/system/app/MDMApp",
    "/system/app/UniversalMDMClient",
    "/system/app/BBCAgent",
    "/system/app/BCService",
    "/system/app/DsmsAPK",
    "/system/app/EdmSimPinService",
    "/system/app/EmergencyLauncher",
    "/system/app/EmergencyModeService",
    "/system/app/EmergencyProvider",
    "/system/app/EasymodeContactsWidget81",
    "/system/app/PartnerBookmarksProvider",
    "/system/app/PlayAutoInstallConfig",
    "/system/app/ChromeCustomizations",
    "/system/app/GooglePrintRecommendationService",
    "/system/app/PrintSpooler",
    "/system/app/RcsSettings",
    "/system/app/vsimservice",
    "/system/app/SimMobilityKit",
    "/system/app/TetheringAutomation",
    "/system/app/SmartTethering",
    "/system/app/WifiGuider",
    "/system/app/Weather_SEP11.0",
    "/system/app/SamsungCalendar",
    "/system/app/sveservice",
    # /system/priv-app bloat (Knox, stubs, diagnostics, unused services; Setup Wizard, Wallpapers/DressRoom & secret-code handlers kept)
    "/system/priv-app/KnoxCore",
    "/system/priv-app/KnoxGuard",
    "/system/priv-app/KnoxKeyChain",
    "/system/priv-app/knoxanalyticsagent",
    "/system/priv-app/knoxvpnproxyhandler",
    "/system/priv-app/KLMSAgent",
    "/system/priv-app/SKMSAgent",
    "/system/priv-app/EnhancedAttestationAgent",
    "/system/priv-app/ContainerAgent3",
    "/system/priv-app/AndroidAutoStub",
    "/system/priv-app/SamsungPayStubMini",
    "/system/priv-app/GalaxyAppsWidget_Phone_Dream",
    "/system/priv-app/UltraDataSaving_O",
    "/system/priv-app/HealthService",
    "/system/priv-app/SVCAgent",
    "/system/priv-app/SPPPushClient",
    "/system/priv-app/SDMConfig",
    "/system/priv-app/SendHelpMessage",
    "/system/priv-app/KeyguardMGSUpdator",
    "/system/priv-app/StickerStamp",
    "/system/priv-app/StoryService",
    "/system/priv-app/Crane",
    "/system/priv-app/SettingsBixby",
    "/system/priv-app/GoogleFeedback",
    "/system/priv-app/LogWriter",
    "/system/priv-app/PhoneErrService",
    "/system/priv-app/EpdgService",
    "/system/priv-app/SmartEpdgTestApp",
    "/system/priv-app/IpsGeofence",
    "/system/priv-app/MediaLearningPlatform",
]

# One UI 2.0 Samsung HIDL / bridge files from S5 /system/vendor to overlay on hlte /system/vendor
S5_VENDOR_OVERLAY_FILES = [
    "etc/floating_feature.xml",
    "etc/audio_policy_configuration_sec.xml",
    "etc/audio_policy_volumes_sec.xml",
    "etc/seccomp_policy/mediaextractor_sec.policy",
    "etc/vintf/manifest.xml",
    "overlay/S5PortFrameworkOverlay.apk",
    "overlay/GmsConfigOverlay.apk",
    "overlay/GmsGsaConfigOverlay.apk",
    "overlay/GoogleExtServicesConfigOverlay.apk",
    "overlay/GooglePermissionControllerFrameworkOverlay.apk",
    "overlay/GooglePermissionControllerOverlay.apk",
    "etc/init/rild.legacy.rc",
    "etc/init/android.hardware.health@2.0-service.samsung.rc",
    "etc/init/android.hardware.audio@2.0-service.rc",
    "etc/init/vendor.samsung.hardware.wifi@2.0-service.rc",
    "etc/init/vendor.samsung.hardware.light@3.0-service.rc",
    "etc/init/vendor.samsung.hardware.camera.provider@3.0-service.rc",
    "etc/init/vendor.samsung.hardware.vibrator@2.0-service.rc",
    "bin/hw/rild",
    "bin/hw/wpa_supplicant",
    "bin/hw/android.hardware.health@2.0-service.samsung",
    "bin/hw/android.hardware.audio@2.0-service",
    "bin/hw/vendor.samsung.hardware.wifi@2.0-service",
    "bin/hw/vendor.samsung.hardware.light@3.0-service",
    "bin/hw/vendor.samsung.hardware.camera.provider@3.0-service",
    "bin/hw/vendor.samsung.hardware.vibrator@2.0-service",
    "lib/hw/lights.MSM8974.so",
    "lib/hw/vendor.samsung.hardware.audio@1.0-impl.so",
    "lib/hw/vendor.samsung.hardware.light@3.0-impl.so",
    "lib/hw/vendor.samsung.hardware.camera.provider@3.0-impl.so",
    "lib/vendor.samsung.camera.device@4.0-impl.so",
    "lib/vendor.samsung.camera.device@1.0-impl.so",
    "lib/vendor.samsung.hardware.radio@2.0_vendor.so",
    "lib/vendor.samsung.hardware.radio.bridge@2.0_vendor.so",
    "lib/vendor.samsung.hardware.radio.channel@2.0_vendor.so",
    "lib/android.hardware.camera.provider@2.4-legacy.so",
    "lib/android.hardware.camera.provider@2.5-legacy.so",
    "lib/camera.device@1.0-impl.so",
    "lib/camera.device@3.2-impl.so",
    "lib/camera.device@3.3-impl.so",
    "lib/camera.device@3.4-impl.so",
    "lib/camera.device@3.5-impl.so",
    "lib/libOpenCv.camera.samsung.so",
    "lib/libteecl.so",
    "lib/libucsengine.so",
    "lib/libril.so",
    "lib/librilutils.so",
    "lib/libril-qcril-hook-oem.so",
    "lib/libprotobuf-cpp-haxx.so",
    "lib/libsecnativefeature.so",
    "lib/libtime_genoff.so",
    "lib/libqcci_legacy.so",
    "lib/libqmi.so",
    "lib/libqmiservices.so",
    "lib/libqmi_client_qmux.so",
    "lib/libqmi_common_so.so",
    "lib/libqmi_cci.so",
    "lib/libqmi_csi.so",
    "lib/libqmi_encdec.so",
    "lib/libidl.so",
    "lib/libdiag.so",
    "lib/libdsi_netctrl.so",
    "lib/libdsutils.so",
    "lib/libmdmdetect.so",
    "lib/libconfigdb.so",
    "lib/libnetmgr.so",
    "lib/libsec-ril.gsm.so",
    "lib/libsec-ril-s5shim.so",
]


def run(cmd, check=True):
    print("+", " ".join(cmd) if isinstance(cmd, list) else cmd, flush=True)
    return subprocess.run(cmd, check=check)


def debugfs_batch(img, cmds, write=False):
    script = os.path.join(WORK, "_debugfs.cmd")
    with open(script, "w") as f:
        f.write("\n".join(cmds) + "\n")
    args = ["debugfs"]
    if write:
        args.append("-w")
    args.extend(["-f", script, img])
    res = subprocess.run(args, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    return res


def fetch_j4_file(rel_path, dst_path):
    """Copy a required stock J4 file from J4_DIR (CI archive) or dump it from J4_IMG via debugfs."""
    os.makedirs(os.path.dirname(os.path.abspath(dst_path)), exist_ok=True)
    if J4_DIR:
        rel = rel_path.lstrip("/")
        cand = os.path.join(J4_DIR, rel)
        if not os.path.exists(cand) and rel.startswith("system/"):
            cand = os.path.join(J4_DIR, rel[len("system/"):])
        assert os.path.exists(cand) and os.path.getsize(cand) > 0, f"Missing J4 file in J4_DIR={J4_DIR}: {rel_path}"
        shutil.copy2(cand, dst_path)
        return dst_path
    subprocess.run(["debugfs", "-R", f"dump {rel_path} {dst_path}", J4_IMG], check=True)
    assert os.path.exists(dst_path) and os.path.getsize(dst_path) > 0, f"Failed to dump J4 file: {rel_path}"
    return dst_path


def debugfs_rm_rf(img, path):
    """Recursively collect all files/dirs under path in ext4 image and delete them."""
    to_del_files = []
    to_del_dirs = []

    def walk(p):
        res = subprocess.run(["debugfs", "-R", f"ls -l {p}", img], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        if res.returncode != 0:
            return False
        entries = []
        for line in res.stdout.splitlines():
            parts = line.split()
            if len(parts) < 8:
                continue
            try:
                int(parts[0])
            except ValueError:
                continue
            mode = parts[1]
            name = parts[-1]
            if name in (".", ".."):
                continue
            entries.append((mode, name))
        for mode, name in entries:
            child = f"{p}/{name}"
            if mode.startswith("4"):  # directory
                walk(child)
                to_del_dirs.append(child)
            else:
                to_del_files.append(child)
        return True

    # Check if path is a file or dir
    st = subprocess.run(["debugfs", "-R", f"stat {path}", img], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    if "File not found" in st.stderr or st.returncode != 0:
        return []
    if "Type: directory" in st.stdout:
        walk(path)
        to_del_dirs.append(path)
    else:
        to_del_files.append(path)

    cmds = [f"rm {f}" for f in to_del_files] + [f"rmdir {d}" for d in to_del_dirs]
    return cmds


def _align_up(size, page_size):
    return ((size + page_size - 1) // page_size) * page_size


def _pad_pages(blob, page_size):
    rem = len(blob) % page_size
    return blob if rem == 0 else blob + b"\x00" * (page_size - rem)


def patch_boot_img(kernel_zimage=None):
    print("\n=== Step 1: Patching hlte boot.img (SELinux permissive) ===", flush=True)
    os.makedirs(OUT_DIR, exist_ok=True)
    with open(HLTE_BOOT, "rb") as f:
        data = bytearray(f.read())
    assert data[:8] == b"ANDROID!", "Invalid boot.img magic"
    cmdline = data[64:576].split(b"\x00")[0].decode("ascii")
    cmdline = re.sub(r"\bbuildvariant=(userdebug|eng)\b", "buildvariant=user", cmdline)
    if "androidboot.selinux=permissive" not in cmdline:
        cmdline = cmdline.strip() + " androidboot.selinux=permissive"
    enc = cmdline.encode("ascii")
    assert len(enc) < 512, "cmdline too long"
    data[64:576] = enc + b"\x00" * (512 - len(enc))

    if kernel_zimage:
        orig_ksz, _k_addr, rsz, _r_addr, ssz, _s_addr, _tags_addr, ps, dtsz, osv = struct.unpack_from("<10I", data, 8)
        assert ps >= 2048 and (ps & (ps - 1)) == 0, f"Unsupported boot.img page size: {ps}"
        orig_k_off = ps
        orig_r_off = orig_k_off + _align_up(orig_ksz, ps)
        orig_s_off = orig_r_off + _align_up(rsz, ps)
        orig_dt_off = orig_s_off + _align_up(ssz, ps)
        orig_end_off = orig_dt_off + _align_up(dtsz, ps)
        assert orig_end_off <= len(data), "Truncated source boot.img"

        ramdisk = bytes(data[orig_r_off : orig_r_off + rsz])
        second = bytes(data[orig_s_off : orig_s_off + ssz])
        dt = bytes(data[orig_dt_off : orig_dt_off + dtsz])
        has_seandroid = bytes(data[orig_end_off : orig_end_off + 16]) == b"SEANDROIDENFORCE"

        with open(kernel_zimage, "rb") as kf:
            new_k = kf.read()
        assert len(new_k) >= 64 and struct.unpack_from("<I", new_k, 0x24)[0] == 0x016F2818, (
            f"Invalid ARM zImage: {kernel_zimage}"
        )

        hdr = bytearray(data[:ps])
        struct.pack_into("<I", hdr, 8, len(new_k))
        h = hashlib.sha1()
        h.update(new_k)
        h.update(struct.pack("<I", len(new_k)))
        h.update(ramdisk)
        h.update(struct.pack("<I", rsz))
        h.update(second)
        h.update(struct.pack("<I", ssz))
        if dtsz > 0:
            h.update(dt)
            h.update(struct.pack("<I", dtsz))
        hdr[576:608] = h.digest() + b"\x00" * 12

        data = bytearray(
            bytes(hdr)
            + _pad_pages(new_k, ps)
            + _pad_pages(ramdisk, ps)
            + _pad_pages(second, ps)
            + _pad_pages(dt, ps)
            + (b"SEANDROIDENFORCE" if has_seandroid else b"")
        )
        print(
            f"Repacked boot.img with zImage={os.path.basename(kernel_zimage)} "
            f"(ksz {orig_ksz}->{len(new_k)}, rsz={rsz}, dtsz={dtsz}, osv={hex(osv)}, SEANDROID={int(has_seandroid)})",
            flush=True,
        )

    out_boot = os.path.join(OUT_DIR, "boot.img")
    with open(out_boot, "wb") as f:
        f.write(data)
    print(f"Patched boot.img ({len(data)} bytes), cmdline={cmdline!r}", flush=True)
    return out_boot


def walk_ext4_tree(img, root_path):
    """Return list of (rel_path, type, mode_octal, uid, gid, link_target) under root_path."""
    items = []

    def walk(p, rel):
        res = subprocess.run(["debugfs", "-R", f"ls -l {p}", img], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        for line in res.stdout.splitlines():
            parts = line.split()
            if len(parts) < 8:
                continue
            try:
                int(parts[0])
            except ValueError:
                continue
            mode_str = parts[1]
            uid = int(parts[3])
            gid = int(parts[4])
            name = parts[-1]
            if name in (".", ".."):
                continue
            full = f"{p}/{name}"
            r = f"{rel}/{name}" if rel else name
            perm = mode_str[-4:] if len(mode_str) >= 4 else mode_str
            if mode_str.startswith("4"):
                items.append((r, "dir", perm, uid, gid, None))
                walk(full, r)
            elif mode_str.startswith("12"):
                # symlink: get target via stat
                st = subprocess.run(["debugfs", "-R", f"stat {full}", img], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
                target = None
                for sl in st.stdout.splitlines():
                    if "Fast link dest:" in sl:
                        target = sl.split("Fast link dest:", 1)[1].strip().strip('"')
                        break
                if target is None:
                    # slow symlink: cat it
                    cat = subprocess.run(["debugfs", "-R", f"cat {full}", img], stdout=subprocess.PIPE, stderr=subprocess.PIPE)
                    target = cat.stdout.decode("utf-8", "ignore").strip("\x00\n")
                items.append((r, "link", perm, uid, gid, target))
            else:
                items.append((r, "file", perm, uid, gid, None))

    walk(root_path, "")
    return items


def build_system_img():
    print("\n=== Step 2: Copying s5/system.img to work image ===", flush=True)
    os.makedirs(OUT_DIR, exist_ok=True)
    out_sys = os.path.join(OUT_DIR, "system.img")
    shutil.copy2(S5_IMG, out_sys)
    if os.path.getsize(out_sys) < TARGET_BLOCKS * 4096:
        run(["e2fsck", "-f", "-y", out_sys], check=False)
        run(["resize2fs", out_sys, str(TARGET_BLOCKS)])

    print("\n=== Step 3: Debloating safe apps + removing old /system/vendor ===", flush=True)
    del_cmds = []
    for p in DEBLOAT_PATHS:
        del_cmds.extend(debugfs_rm_rf(out_sys, p))
    del_cmds.extend(debugfs_rm_rf(out_sys, "/system/vendor"))
    print(f"Deleting {len(del_cmds)} entries via debugfs...", flush=True)
    debugfs_batch(out_sys, del_cmds, write=True)

    print("\n=== Step 4: Extracting hlte /system/vendor and S5 One UI 2.0 vendor overlays ===", flush=True)
    if os.path.exists(STAGE_HLTE_VENDOR):
        shutil.rmtree(STAGE_HLTE_VENDOR)
    os.makedirs(STAGE_HLTE_VENDOR, exist_ok=True)
    run(["debugfs", "-R", f"rdump /system/vendor {STAGE_HLTE_VENDOR}", HLTE_IMG])

    # Extract S5 overlay files
    if os.path.exists(STAGE_S5_OVERLAY):
        shutil.rmtree(STAGE_S5_OVERLAY)
    os.makedirs(STAGE_S5_OVERLAY, exist_ok=True)
    dump_cmds = []
    for rel in S5_VENDOR_OVERLAY_FILES:
        dst = os.path.join(STAGE_S5_OVERLAY, rel)
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        dump_cmds.append(f"dump /system/vendor/{rel} {dst}")
    debugfs_batch(S5_IMG, dump_cmds, write=False)

    # Remove broken deep_buffer output from audio_policy_configuration_sec.xml (routes all media to primary output)
    ap_path = os.path.join(STAGE_S5_OVERLAY, "etc/audio_policy_configuration_sec.xml")
    assert os.path.exists(ap_path), f"Missing {ap_path}"
    with open(ap_path, "r", encoding="utf-8", errors="ignore") as f:
        ap_patched = patch_audio_policy_sec_xml(f.read())
    with open(ap_path, "w", encoding="utf-8", newline="\n") as f:
        f.write(ap_patched)
    print("Patched audio_policy_configuration_sec.xml (removed deep_buffer, routed media to primary output)", flush=True)

    # Use custom native Note 3 PM8941 QPNP lights.MSM8974.so:
    # Matches Samsung LightsService SvcLED arbitration directly (no stale slot fighting),
    # maps flashMode 10..14 -> led_pattern 1..5, custom RGB -> led_blink / led_r/g/b,
    # and clears stuck blue boot LED unconditionally on init & off.
    hlte_lights = os.path.join(WORK, "lights.MSM8974.hlte.so")
    assert os.path.exists(hlte_lights), f"Missing compiled {hlte_lights}"
    shutil.copy2(hlte_lights, os.path.join(STAGE_S5_OVERLAY, "lib/hw/lights.MSM8974.so"))
    print("Applied custom native Note 3 PM8941 QPNP lights.MSM8974.so", flush=True)

    # Patch floating_feature.xml for SM-N9005 / Galaxy Note 3 + enable S-Pen hover cursor (USP level 30)
    ff_path = os.path.join(STAGE_S5_OVERLAY, "etc/floating_feature.xml")
    if os.path.exists(ff_path):
        with open(ff_path, "r", encoding="utf-8", errors="ignore") as f:
            ff = f.read()
        ff = ff.replace("SM-G900F", "SM-N9005").replace("Galaxy S5", "Galaxy Note 3")
        ff = ff.replace(
            "<SEC_FLOATING_FEATURE_FRAMEWORK_CONFIG_SPEN_VERSION>0</SEC_FLOATING_FEATURE_FRAMEWORK_CONFIG_SPEN_VERSION>",
            "<SEC_FLOATING_FEATURE_FRAMEWORK_CONFIG_SPEN_VERSION>30</SEC_FLOATING_FEATURE_FRAMEWORK_CONFIG_SPEN_VERSION>",
        )
        with open(ff_path, "w", encoding="utf-8") as f:
            f.write(ff)

    # Fix video recorder garbled audio: switch camcorder channels="2" -> "1" (matches S5 Stable 1.0)
    mp_path = os.path.join(STAGE_HLTE_VENDOR, "vendor/etc/media_profiles_V1_0.xml")
    if os.path.exists(mp_path):
        with open(mp_path, "r", encoding="utf-8", errors="ignore") as f:
            mp = f.read()
        mp = mp.replace('channels="2"', 'channels="1"')
        with open(mp_path, "w", encoding="utf-8") as f:
            f.write(mp)

    # Replace hlte stock monitor-only thermal-engine-8974.conf with smooth SS algorithm throttling:
    # Smoothly steps CPU (68C) / POPMEM (70C) / GPU (75C) frequencies down instead of abrupt thermal spikes,
    # while keeping 115C emergency shutdown monitors.
    thermal_conf_path = os.path.join(STAGE_HLTE_VENDOR, "vendor/etc/thermal-engine-8974.conf")
    write_thermal_engine_conf(thermal_conf_path)
    print("Applied smooth SS thermal-engine-8974.conf (68C CPU / 70C POPMEM / 75C GPU)", flush=True)

    # Fix camera tap-to-focus, AE/AF lock, zoom, and exposure slider:
    # Apply all exact Thumb-2 binary patches S5 Stable 1.0 uses on camera.vendor.msm8974.so:
    #   1. setAutoExposure: mvn.w r0, #21 (-22) -> movs r0, #0; nop (0)
    #   2. setAecLock @ 0x2e3d2 & 0x2e3e8: NOP AddSetParmEntryToBatch for AEC_LOCK (0x18) & AWB_LOCK (0x19)
    #      so Samsung Camera's lockAe() doesn't freeze mm-camera exposure while dragging the EV slider!
    #   3. initDefaultParameters KEY_MAX_ZOOM @ 0x312ac: add.w r2, r12, #-1 (63) -> movw r2, #0x18f (399)
    #   4. setZoom @ 0x2e182: replace 0..63 bounds check with r4 = (r0 * 3) / 20; b 0x2e1b6
    #   5. setExposureCompensation @ 0x2ecda: replace [-4,4] bounds check with r4 = r4 / 5
    cam_hal = os.path.join(STAGE_HLTE_VENDOR, "vendor/lib/hw/camera.vendor.msm8974.so")
    if os.path.exists(cam_hal):
        with open(cam_hal, "rb") as f:
            cdata = bytearray(f.read())
        for start, end, label in [(0x2d854, 0x2d8cc, "setAutoExposure"), (0x2e39c, 0x2e424, "setAecLock(err)")]:
            off = cdata.find(b"\x6f\xf0\x15\x00", start, end)
            assert off != -1, f"Could not find 6ff01500 in {label} ({hex(start)}..{hex(end)})"
            cdata[off:off+4] = b"\x00\x20\x00\xbf"
            print(f"Patched camera.vendor.msm8974.so {label} @ {hex(off)}: 6ff01500 -> 002000bf", flush=True)
        exact_patches = [
            (0x2e3d2, "fef7c5fe", "002000bf", "setAecLock(nop AEC_LOCK)"),
            (0x2e3e8, "fef7bafe", "002000bf", "setAecLock(nop AWB_LOCK)"),
            (0x312ac, "0cf1ff32", "40f28f12", "initDefaultParameters(KEY_MAX_ZOOM=399)"),
            (0x2e182, "eb69041e02db197e8c4213db", "03235843142390fbf3f413e0", "setZoom((zoom*3)/20)"),
            (0x2ecda, "231d082b08d8", "052394fbf3f4", "setExposureCompensation(ev/5)"),
        ]
        for off, orig_hex, new_hex, label in exact_patches:
            orig_b = bytes.fromhex(orig_hex)
            new_b = bytes.fromhex(new_hex)
            assert cdata[off:off+len(orig_b)] == orig_b, f"Mismatch at {label} @ {hex(off)}: got {cdata[off:off+len(orig_b)].hex()}"
            cdata[off:off+len(new_b)] = new_b
            print(f"Patched camera.vendor.msm8974.so {label} @ {hex(off)}: {orig_hex} -> {new_hex}", flush=True)
        with open(cam_hal, "wb") as f:
            f.write(cdata)

    # Remove Fingerprint HAL from vintf/manifest.xml (Note 3 has no fingerprint sensor)
    vintf_path = os.path.join(STAGE_S5_OVERLAY, "etc/vintf/manifest.xml")
    if os.path.exists(vintf_path):
        with open(vintf_path, "r", encoding="utf-8", errors="ignore") as f:
            vintf = f.read()
        vintf_new, n = re.subn(
            r'\s*<hal format="hidl">\s*<name>android\.hardware\.biometrics\.fingerprint</name>.*?</hal>',
            "",
            vintf,
            flags=re.S,
        )
        assert n == 1, f"Expected 1 fingerprint HAL block in manifest.xml, found {n}"
        with open(vintf_path, "w", encoding="utf-8") as f:
            f.write(vintf_new)
        print("Removed android.hardware.biometrics.fingerprint from vendor/etc/vintf/manifest.xml", flush=True)

    # Walk hlte /system/vendor metadata
    print("Scanning hlte /system/vendor metadata...", flush=True)
    hlte_vendor_items = walk_ext4_tree(HLTE_IMG, "/system/vendor")
    print(f"Found {len(hlte_vendor_items)} entries in hlte /system/vendor", flush=True)

    # Build debugfs commands to recreate /system/vendor from hlte + S5 overlays
    add_cmds = [
        "mkdir /persist",
        "sif /persist mode 040771",
        "sif /persist uid 1000",
        "sif /persist gid 1000",
        "mkdir /system/vendor",
        "sif /system/vendor mode 040755",
        "sif /system/vendor uid 0",
        "sif /system/vendor gid 2000",
    ]

    existing_in_hlte = set()
    for rel, typ, perm, uid, gid, target in hlte_vendor_items:
        # Skip LineageOS vendor overlays and legacy Keymaster 0.3 HAL (keystore.msm8974.so forces
        # security_level=TRUSTED_ENVIRONMENT and breaks Lockscreen PIN/Password SyntheticPassword auth;
        # removing it matches S5 so android.hardware.keymaster@3.0-impl.so uses pure software Keymaster 3.0).
        if rel.startswith("overlay/") or rel == "lib/hw/keystore.msm8974.so":
            continue
        existing_in_hlte.add(rel)
        dst_path = f"/system/vendor/{rel}"
        if typ == "dir":
            add_cmds.append(f"mkdir {dst_path}")
            add_cmds.append(f"sif {dst_path} mode 04{perm}")
            add_cmds.append(f"sif {dst_path} uid {uid}")
            add_cmds.append(f"sif {dst_path} gid {gid}")
        elif typ == "link":
            if target:
                add_cmds.append(f"symlink {dst_path} {target}")
        else:
            # If this file is overridden by S5 overlay, use S5 overlay file
            ov_src = os.path.join(STAGE_S5_OVERLAY, rel)
            if rel in S5_VENDOR_OVERLAY_FILES and os.path.exists(ov_src):
                src_file = ov_src
            else:
                src_file = os.path.join(STAGE_HLTE_VENDOR, "vendor", rel)
            if os.path.exists(src_file) and os.path.isfile(src_file):
                add_cmds.append(f"write {src_file} {dst_path}")
                add_cmds.append(f"sif {dst_path} mode 010{perm}")
                add_cmds.append(f"sif {dst_path} uid {uid}")
                add_cmds.append(f"sif {dst_path} gid {gid}")

    # Add S5 overlay files that did NOT exist in hlte /system/vendor
    for rel in S5_VENDOR_OVERLAY_FILES:
        if rel in existing_in_hlte:
            continue
        ov_src = os.path.join(STAGE_S5_OVERLAY, rel)
        if not os.path.exists(ov_src):
            print(f"  [warn] S5 overlay missing: {rel}", flush=True)
            continue
        dst_path = f"/system/vendor/{rel}"
        is_bin = rel.startswith("bin/")
        perm = "0755" if is_bin else "0644"
        gid = 2000 if is_bin else 0
        add_cmds.append(f"write {ov_src} {dst_path}")
        add_cmds.append(f"sif {dst_path} mode 010{perm}")
        add_cmds.append(f"sif {dst_path} uid 0")
        add_cmds.append(f"sif {dst_path} gid {gid}")

    # Patch /system/build.prop for SM-N9005 / hlte
    bp_local = os.path.join(WORK, "system_build.prop")
    subprocess.run(["debugfs", "-R", f"dump /system/build.prop {bp_local}", out_sys], check=True)
    with open(bp_local, "r", encoding="utf-8", errors="ignore") as f:
        lines = f.readlines()
    new_lines = []
    has_sys_mainkeys = False
    for l in lines:
        if l.startswith("ro.product.system.model="):
            new_lines.append("ro.product.system.model=SM-N9005\n")
        elif l.startswith("ro.product.system.device="):
            new_lines.append("ro.product.system.device=hlte\n")
        elif l.startswith("ro.product.system.name="):
            new_lines.append("ro.product.system.name=hltexx\n")
        elif l.startswith("ro.build.tf_modelnumber="):
            new_lines.append("ro.build.tf_modelnumber=SM-N9005\n")
        elif l.startswith("qemu.hw.mainkeys="):
            new_lines.append("qemu.hw.mainkeys=1\n")
            has_sys_mainkeys = True
        elif l.startswith("dalvik.vm.dex2oat-threads="):
            new_lines.append("dalvik.vm.dex2oat-threads=2\n")
        elif l.startswith("dalvik.vm.image-dex2oat-threads="):
            new_lines.append("dalvik.vm.image-dex2oat-threads=2\n")
        elif l.startswith("pm.dexopt.install="):
            new_lines.append("pm.dexopt.install=quicken\n")
        elif l.startswith("ro.hlteport.version="):
            new_lines.append(f"ro.hlteport.version={ROM_VERSION.replace(' ', '-')}\n")
        else:
            new_lines.append(l)
    if not has_sys_mainkeys:
        new_lines.append("qemu.hw.mainkeys=1\n")
    # Performance, 3GB RAM multitasking, and UI latency optimizations for Note 3 (MSM8974, 3GB RAM)
    # Use 2 dex2oat threads + quicken on APK install so sideloading runs cool and completes quickly without hanging
    opt_props = [
        f"ro.hlteport.version={ROM_VERSION.replace(' ', '-')}\n",
        "ro.build.fingerprint=samsung/j4ltejx/j4lte:10/QP1A.190711.020/J400FXXU9CVF1:user/release-keys\n",
        "debug.sf.latch_unsignaled=1\n",
        "debug.hwui.renderer=opengl\n",
        "ro.surface_flinger.vsync_event_phase_offset_ns=2000000\n",
        "ro.surface_flinger.vsync_sf_event_phase_offset_ns=6000000\n",
        "dalvik.vm.dex2oat-threads=2\n",
        "dalvik.vm.image-dex2oat-threads=2\n",
        "pm.dexopt.install=quicken\n",
        "ro.config.dha_cached_max=16\n",
        "ro.config.dha_empty_max=36\n",
        "ro.sys.fw.bg_apps_limit=32\n",
        "persist.timed.enable=true\n",
        "ro.csc.countryiso_code=GB\n",
        "ro.iorapd.enable=false\n",
        "persist.traced.enable=0\n",
    ]
    existing_text = "".join(new_lines)
    for p in opt_props:
        key = p.split("=")[0] + "="
        if key not in existing_text:
            new_lines.append(p)
    new_lines = remove_build_props(new_lines, SYSTEM_KNOX_REMOVE_PROPS)
    new_lines = upsert_build_props(new_lines, SYSTEM_KNOX_SPOOF_PROPS)
    with open(bp_local, "w", encoding="utf-8", newline="\n") as f:
        f.writelines(new_lines)
    wsm_stub = os.path.join(WORK, "libhal.wsm.samsung.so.empty")
    with open(wsm_stub, "wb"):
        pass
    add_cmds.extend([
        "rm /system/build.prop",
        f"write {bp_local} /system/build.prop",
        "sif /system/build.prop mode 0100600",
        "sif /system/build.prop uid 0",
        "sif /system/build.prop gid 0",
        "rm /system/lib/libhal.wsm.samsung.so",
        f"write {wsm_stub} /system/lib/libhal.wsm.samsung.so",
        "sif /system/lib/libhal.wsm.samsung.so mode 0100644",
        "sif /system/lib/libhal.wsm.samsung.so uid 0",
        "sif /system/lib/libhal.wsm.samsung.so gid 0",
    ])

    # Patch /system/etc/prop.default: pm.dexopt.install=speed -> quicken (matches fast install without dex2oat thermal hang)
    prop_def_local = os.path.join(WORK, "prop.default")
    subprocess.run(["debugfs", "-R", f"dump /system/etc/prop.default {prop_def_local}", out_sys], check=True)
    with open(prop_def_local, "r", encoding="utf-8", errors="ignore") as f:
        prop_def = f.read()
    assert "pm.dexopt.install=" in prop_def, "Expected pm.dexopt.install= in /system/etc/prop.default"
    prop_def = re.sub(r"(?m)^pm\.dexopt\.install=.*$", "pm.dexopt.install=quicken", prop_def)
    assert "pm.dexopt.install=quicken" in prop_def
    with open(prop_def_local, "w", encoding="utf-8", newline="\n") as f:
        f.write(prop_def)
    add_cmds.extend([
        "rm /system/etc/prop.default",
        f"write {prop_def_local} /system/etc/prop.default",
        "sif /system/etc/prop.default mode 0100644",
        "sif /system/etc/prop.default uid 0",
        "sif /system/etc/prop.default gid 0",
    ])
    print("Patched /system/etc/prop.default (pm.dexopt.install=quicken)", flush=True)

    # Create non-empty /system/csc/cscfeature.xml stub so SemCscFeature stops re-parsing 44k-line OMC on every query
    csc_local = os.path.join(WORK, "cscfeature.xml")
    with open(csc_local, "w", encoding="utf-8", newline="\n") as f:
        f.write('<?xml version="1.0" encoding="UTF-8"?>\n<SamsungMobileFeature>\n  <FeatureSet>\n  </FeatureSet>\n</SamsungMobileFeature>\n')
    add_cmds.extend([
        "mkdir /system/csc",
        "sif /system/csc mode 040755",
        "sif /system/csc uid 0",
        "sif /system/csc gid 0",
        f"write {csc_local} /system/csc/cscfeature.xml",
        "sif /system/csc/cscfeature.xml mode 0100644",
        "sif /system/csc/cscfeature.xml uid 0",
        "sif /system/csc/cscfeature.xml gid 0",
    ])
    print("Prepared /system/csc/cscfeature.xml stub", flush=True)

    # Install SM-N9005 keystrings database so dialer service codes (*#06#, *#0*#, *#0228#, etc.) work
    keystrings_local = os.path.join(WORK, "sm-n9005_keystrings.dat")
    assert os.path.exists(keystrings_local), f"Missing {keystrings_local}"
    add_cmds.extend([
        f"write {keystrings_local} /system/etc/sm-n9005_keystrings.dat",
        "sif /system/etc/sm-n9005_keystrings.dat mode 0100644",
        "sif /system/etc/sm-n9005_keystrings.dat uid 0",
        "sif /system/etc/sm-n9005_keystrings.dat gid 0",
    ])
    print("Prepared /system/etc/sm-n9005_keystrings.dat (dialer codes)", flush=True)

    # Install static Note 3 LED framework overlay (enables config_intrusiveNotificationLed=true,
    # which stock Galaxy J4 framework-res.apk disables since J4 has no physical LED)
    note3_led_ov = os.path.join(WORK, "Note3LedOverlay.apk")
    assert os.path.exists(note3_led_ov), f"Missing {note3_led_ov}"
    add_cmds.extend([
        f"write {note3_led_ov} /system/vendor/overlay/Note3LedOverlay.apk",
        "sif /system/vendor/overlay/Note3LedOverlay.apk mode 0100644",
        "sif /system/vendor/overlay/Note3LedOverlay.apk uid 0",
        "sif /system/vendor/overlay/Note3LedOverlay.apk gid 0",
    ])
    print("Prepared /system/vendor/overlay/Note3LedOverlay.apk (config_intrusiveNotificationLed=true)", flush=True)

    # Add balanced Note 3 (MSM8974) kernel, VM/ZRAM, eMMC I/O, and TCP tweaks
    # Preserves mpdecision CPU core sleep and 200 MHz Adreno 330 GPU idle!
    tweaks_rc_local = write_hlte_tweaks_rc(os.path.join(WORK, "hlte-tweaks.rc"))
    add_cmds.extend([
        f"write {tweaks_rc_local} /system/etc/init/hlte-tweaks.rc",
        "sif /system/etc/init/hlte-tweaks.rc mode 0100644",
        "sif /system/etc/init/hlte-tweaks.rc uid 0",
        "sif /system/etc/init/hlte-tweaks.rc gid 0",
    ])

    # Add a 3-second thermal breather between packages in s5port_dexopt.sh so first-boot AOT compilation runs cooler
    dexopt_sh_local = os.path.join(WORK, "s5port_dexopt.sh")
    dexopt_txt = subprocess.run(["debugfs", "-R", "cat /system/bin/s5port_dexopt.sh", S5_IMG], stdout=subprocess.PIPE, text=True, check=True).stdout
    if "sleep 3" not in dexopt_txt:
        dexopt_txt = dexopt_txt.replace(
            '  echo "$(date +%T) $p: $(cmd package compile -m speed $p 2>&1 | tail -1)" >> $L\n',
            '  echo "$(date +%T) $p: $(cmd package compile -m speed $p 2>&1 | tail -1)" >> $L\n  sleep 3\n',
        )
    with open(dexopt_sh_local, "w", encoding="utf-8", newline="\n") as f:
        f.write(dexopt_txt)
    add_cmds.extend([
        "rm /system/bin/s5port_dexopt.sh",
        f"write {dexopt_sh_local} /system/bin/s5port_dexopt.sh",
        "sif /system/bin/s5port_dexopt.sh mode 0100755",
        "sif /system/bin/s5port_dexopt.sh uid 0",
        "sif /system/bin/s5port_dexopt.sh gid 2000",
    ])

    # Add 1 GB ZRAM swap to /system/vendor/etc/fstab.qcom (matches S5 Stable 1.0)
    fstab_local = os.path.join(STAGE_HLTE_VENDOR, "vendor/etc/fstab.qcom")
    if os.path.exists(fstab_local):
        with open(fstab_local, "r", encoding="utf-8", errors="ignore") as f:
            ft = f.read()
        if "/dev/block/zram0" not in ft:
            ft = ft.rstrip() + "\n/dev/block/zram0                                    none            swap    defaults zramsize=1073741824,max_comp_streams=4,swapprio=10,notrim\n"
            with open(fstab_local, "w", encoding="utf-8") as f:
                f.write(ft)

    # Fix CPU 100% / overheating: grant WRITE_DEVICE_CONFIG to com.google.android.gms
    gms_perm_local = os.path.join(WORK, "privapp-permissions-google.xml")
    subprocess.run(["debugfs", "-R", f"dump /system/etc/permissions/privapp-permissions-google.xml {gms_perm_local}", out_sys], check=True)
    with open(gms_perm_local, "r", encoding="utf-8", errors="ignore") as f:
        gms_xml = f.read()
    if "android.permission.WRITE_DEVICE_CONFIG" not in gms_xml and 'package="com.google.android.gms"' in gms_xml:
        gms_xml = gms_xml.replace(
            'package="com.google.android.gms">',
            'package="com.google.android.gms">\n        <permission name="android.permission.WRITE_DEVICE_CONFIG"/>',
            1,
        )
        with open(gms_perm_local, "w", encoding="utf-8") as f:
            f.write(gms_xml)
        add_cmds.extend([
            "rm /system/etc/permissions/privapp-permissions-google.xml",
            f"write {gms_perm_local} /system/etc/permissions/privapp-permissions-google.xml",
            "sif /system/etc/permissions/privapp-permissions-google.xml mode 0100644",
            "sif /system/etc/permissions/privapp-permissions-google.xml uid 0",
            "sif /system/etc/permissions/privapp-permissions-google.xml gid 0",
        ])

    # Fix Samsung Camera photo/video crash: replace S5 16MP (5312x2988 / 3984x2988)
    # with Note 3 13MP imx135 supported resolutions (4128x2322 16:9 / 4128x3096 4:3)
    cam_xml_local = os.path.join(WORK, "camera-feature.xml")
    subprocess.run(["debugfs", "-R", f"dump /system/cameradata/camera-feature.xml {cam_xml_local}", out_sys], check=True)
    with open(cam_xml_local, "r", encoding="utf-8", errors="ignore") as f:
        cam_xml = f.read()
    cam_xml = cam_xml.replace('value="5312x2988"', 'value="4128x2322"')
    cam_xml = cam_xml.replace('snapshot-size="5312x2988"', 'snapshot-size="4128x2322"')
    cam_xml = cam_xml.replace('value="3984x2988"', 'value="4128x3096"')
    cam_xml = cam_xml.replace('snapshot-size="3984x2988"', 'snapshot-size="4128x3096"')
    cam_xml = cam_xml.replace(
        '<local name="BACK_CAMERA_PICTURE_DEFAULT_RESOLUTION" value="4128x2322" />',
        '<local name="BACK_CAMERA_PICTURE_DEFAULT_RESOLUTION" value="4128x3096" />',
    )
    with open(cam_xml_local, "w", encoding="utf-8") as f:
        f.write(cam_xml)
    add_cmds.extend([
        "rm /system/cameradata/camera-feature.xml",
        f"write {cam_xml_local} /system/cameradata/camera-feature.xml",
        "sif /system/cameradata/camera-feature.xml mode 0100644",
        "sif /system/cameradata/camera-feature.xml uid 0",
        "sif /system/cameradata/camera-feature.xml gid 0",
    ])

    # Add Note 3 S-Pen USP level 30 feature permission XML (enables S-Pen hover pointer cursor)
    spen_xml_local = os.path.join(WORK, "com.sec.feature.spen_usp_level30.xml")
    with open(spen_xml_local, "w", encoding="utf-8", newline="\n") as f:
        f.write('<?xml version="1.0" encoding="utf-8"?>\n<permissions>\n    <feature name="com.sec.feature.spen_usp" version="30" />\n</permissions>\n')
    add_cmds.extend([
        f"write {spen_xml_local} /system/etc/permissions/com.sec.feature.spen_usp_level30.xml",
        "sif /system/etc/permissions/com.sec.feature.spen_usp_level30.xml mode 0100644",
        "sif /system/etc/permissions/com.sec.feature.spen_usp_level30.xml uid 0",
        "sif /system/etc/permissions/com.sec.feature.spen_usp_level30.xml gid 0",
    ])

    # Auto-enable S-Pen hover cursor, Wi-Fi keep-alive, and LED indicator settings on first boot (clean & dirty flash safe)
    spen_sh_local = os.path.join(WORK, "hlte_spen_init.sh")
    with open(spen_sh_local, "w", encoding="utf-8", newline="\n") as f:
        f.write(
            "#!/system/bin/sh\n"
            "# One-time Galaxy Note 3 (hlte) boot settings initialization\n"
            'if [ "$(getprop persist.hlte.spen_init)" != "1" ]; then\n'
            "    if settings put system pen_hovering 1 && settings put system pen_hovering_pointer 1; then\n"
            "        setprop persist.hlte.spen_init 1\n"
            "    fi\n"
            "fi\n"
            + HLTE_POWER_INIT_SH
            + 'if [ "$(getprop persist.hlte.led_init)" != "1" ]; then\n'
            "    if settings put system led_indicator_charing 1 && \\\n"
            "       settings put system led_indicator_low_battery 1 && \\\n"
            "       settings put system led_indicator_missed_event 1 && \\\n"
            "       settings put system led_indicator_voice_recording 1 && \\\n"
            "       settings put system notification_light_pulse 1; then\n"
            "        setprop persist.hlte.led_init 1\n"
            "    fi\n"
            "fi\n"
        )
    spen_rc_local = os.path.join(WORK, "hlte-spen.rc")
    with open(spen_rc_local, "w", encoding="utf-8", newline="\n") as f:
        f.write(
            "service hlte_spen_init /system/bin/sh /system/bin/hlte_spen_init.sh\n"
            "    user root\n"
            "    group root system\n"
            "    seclabel u:r:su:s0\n"
            "    oneshot\n"
            "    disabled\n"
            "\n"
            "on property:sys.boot_completed=1\n"
            "    start hlte_spen_init\n"
        )
    add_cmds.extend([
        f"write {spen_sh_local} /system/bin/hlte_spen_init.sh",
        "sif /system/bin/hlte_spen_init.sh mode 0100755",
        "sif /system/bin/hlte_spen_init.sh uid 0",
        "sif /system/bin/hlte_spen_init.sh gid 2000",
        f"write {spen_rc_local} /system/etc/init/hlte-spen.rc",
        "sif /system/etc/init/hlte-spen.rc mode 0100644",
        "sif /system/etc/init/hlte-spen.rc uid 0",
        "sif /system/etc/init/hlte-spen.rc gid 0",
    ])

    # Replace S5 s5port_keylight with native Note 3 hlte_keylight:
    # - Checks lcd-backlight/brightness for ALL devices (fixes capacitive keys glowing when screen is off)
    # - Also listens to sec_e-pen taps (fixes capacitive keys not lighting up when tapped with S-Pen)
    keylight_bin = os.path.join(WORK, "hlte_keylight")
    assert os.path.exists(keylight_bin), f"Missing compiled hlte_keylight: {keylight_bin}"
    add_cmds.extend([
        "rm /system/bin/s5port_keylight",
        f"write {keylight_bin} /system/bin/s5port_keylight",
        "sif /system/bin/s5port_keylight mode 0100755",
        "sif /system/bin/s5port_keylight uid 0",
        "sif /system/bin/s5port_keylight gid 2000",
    ])

    # Install Note3Buttons.apk (stock One UI 2.0 styled LOS-style Buttons panel injected into Settings -> Advanced features)
    buttons_apk = os.path.join(WORK, "Note3Buttons.apk")
    assert os.path.exists(buttons_apk), f"Missing Note3Buttons.apk: {buttons_apk}"
    buttons_perm_local = os.path.join(WORK, "privapp-permissions-note3buttons.xml")
    with open(buttons_perm_local, "w", encoding="utf-8", newline="\n") as f:
        f.write(
            '<?xml version="1.0" encoding="utf-8"?>\n'
            "<permissions>\n"
            '    <privapp-permissions package="com.note3port.buttons">\n'
            '        <permission name="android.permission.WRITE_SECURE_SETTINGS"/>\n'
            "    </privapp-permissions>\n"
            "</permissions>\n"
        )
    add_cmds.extend([
        "mkdir /system/priv-app/Note3Buttons",
        "sif /system/priv-app/Note3Buttons mode 040755",
        "sif /system/priv-app/Note3Buttons uid 0",
        "sif /system/priv-app/Note3Buttons gid 0",
        f"write {buttons_apk} /system/priv-app/Note3Buttons/Note3Buttons.apk",
        "sif /system/priv-app/Note3Buttons/Note3Buttons.apk mode 0100644",
        "sif /system/priv-app/Note3Buttons/Note3Buttons.apk uid 0",
        "sif /system/priv-app/Note3Buttons/Note3Buttons.apk gid 0",
        f"write {buttons_perm_local} /system/etc/permissions/privapp-permissions-note3buttons.xml",
        "sif /system/etc/permissions/privapp-permissions-note3buttons.xml mode 0100644",
        "sif /system/etc/permissions/privapp-permissions-note3buttons.xml uid 0",
        "sif /system/etc/permissions/privapp-permissions-note3buttons.xml gid 0",
    ])
    print("Prepared Note3Buttons.apk (/system/priv-app/Note3Buttons) + privapp-permissions-note3buttons.xml", flush=True)

    # Replace S5 s5port_timekeep.sh with native /vendor/bin/hlte_timekeep + updated s5port-timekeep.rc:
    # - Calls Qualcomm /vendor/lib/libtime_genoff.so (time_daemon) + saves/restores RTC offset at post-fs-data & shutdown
    timekeep_bin = os.path.join(WORK, "hlte_timekeep")
    timekeep_rc = os.path.join(WORK, "s5port-timekeep.rc")
    assert os.path.exists(timekeep_bin), f"Missing compiled hlte_timekeep: {timekeep_bin}"
    assert os.path.exists(timekeep_rc), f"Missing s5port-timekeep.rc: {timekeep_rc}"
    add_cmds.extend([
        f"write {timekeep_bin} /system/vendor/bin/hlte_timekeep",
        "sif /system/vendor/bin/hlte_timekeep mode 0100755",
        "sif /system/vendor/bin/hlte_timekeep uid 0",
        "sif /system/vendor/bin/hlte_timekeep gid 2000",
        "rm /system/etc/init/s5port-timekeep.rc",
        f"write {timekeep_rc} /system/etc/init/s5port-timekeep.rc",
        "sif /system/etc/init/s5port-timekeep.rc mode 0100644",
        "sif /system/etc/init/s5port-timekeep.rc uid 0",
        "sif /system/etc/init/s5port-timekeep.rc gid 0",
    ])

    # Install Note 3 sec_touchkey.kl (maps scancode 139 Menu -> APP_SWITCH Recents + VIRTUAL vibration)
    kl_local = write_sec_touchkey_kl(os.path.join(WORK, "sec_touchkey.kl"))
    add_cmds.extend([
        "rm /system/usr/keylayout/sec_touchkey.kl",
        f"write {kl_local} /system/usr/keylayout/sec_touchkey.kl",
        "sif /system/usr/keylayout/sec_touchkey.kl mode 0100644",
        "sif /system/usr/keylayout/sec_touchkey.kl uid 0",
        "sif /system/usr/keylayout/sec_touchkey.kl gid 0",
    ])
    print("Prepared sec_touchkey.kl (key 139 -> APP_SWITCH VIRTUAL)", flush=True)

    # Fix S-Pen tapping Recents button:
    # 1. Install Note 3's /system/usr/idc/sec_e-pen.idc from hlte
    # 2. Create /system/usr/keylayout/sec_e-pen.kl from Generic.kl with key 139 MENU -> APP_SWITCH
    #    (keeps S-Pen Back, side button, and all other keys intact while enabling Recents with S-Pen)
    epen_idc_local = os.path.join(WORK, "sec_e-pen.idc")
    subprocess.run(["debugfs", "-R", f"dump /system/usr/idc/sec_e-pen.idc {epen_idc_local}", HLTE_IMG], check=True)
    add_cmds.extend([
        f"write {epen_idc_local} /system/usr/idc/sec_e-pen.idc",
        "sif /system/usr/idc/sec_e-pen.idc mode 0100644",
        "sif /system/usr/idc/sec_e-pen.idc uid 0",
        "sif /system/usr/idc/sec_e-pen.idc gid 0",
    ])
    gkl_local = os.path.join(WORK, "Generic.kl")
    subprocess.run(["debugfs", "-R", f"dump /system/usr/keylayout/Generic.kl {gkl_local}", S5_IMG], check=True)
    with open(gkl_local, "r", encoding="utf-8", errors="ignore") as f:
        gkl = f.read()
    epen_kl, n_kl = re.subn(r"^(key\s+139\s+)MENU\b", r"\1APP_SWITCH", gkl, flags=re.M)
    assert n_kl == 1, f"Expected 1 'key 139 MENU' in Generic.kl, found {n_kl}"
    epen_kl_local = os.path.join(WORK, "sec_e-pen.kl")
    with open(epen_kl_local, "w", encoding="utf-8", newline="\n") as f:
        f.write(epen_kl)
    add_cmds.extend([
        f"write {epen_kl_local} /system/usr/keylayout/sec_e-pen.kl",
        "sif /system/usr/keylayout/sec_e-pen.kl mode 0100644",
        "sif /system/usr/keylayout/sec_e-pen.kl uid 0",
        "sif /system/usr/keylayout/sec_e-pen.kl gid 0",
    ])
    print("Prepared sec_e-pen.idc and sec_e-pen.kl (key 139 -> APP_SWITCH)", flush=True)

    # Remove Fingerprint completely from Setup Wizard & Settings:
    # S5 Stable 1.0 patched SecSettings.apk (SecurityUtils.hasFingerprintFeature -> true) and
    # services.jar (BiometricFeature/FingerprintService) to force fingerprint ON for S5.
    # Restore untouched stock J4 SecSettings.apk (stock J4 services.jar is patched below for
    # Notification LED, with stale services.{art,odex,vdex} removed in DEBLOAT_PATHS).
    # Also add stock J4 PhotoEditor_Q2_Lite (Gallery Photo Editor) + BeaconManager (Nearby Device Scanning).
    j4_stage = os.path.join(WORK, "stage_j4")
    if os.path.exists(j4_stage):
        shutil.rmtree(j4_stage)
    os.makedirs(j4_stage, exist_ok=True)
    j4_replace_files = [
        "/system/priv-app/SecSettings/SecSettings.apk",
    ]
    for fpath in j4_replace_files:
        dst = os.path.join(j4_stage, fpath.lstrip("/"))
        fetch_j4_file(fpath, dst)
    j4_add_apps = [
        ("PhotoEditor_Q2_Lite", "PhotoEditor_Q2_Lite.apk"),
        ("BeaconManager", "BeaconManager.apk"),
    ]
    for app_dir, apk_name in j4_add_apps:
        fpath = f"/system/priv-app/{app_dir}/{apk_name}"
        dst = os.path.join(j4_stage, fpath.lstrip("/"))
        fetch_j4_file(fpath, dst)
    for fpath in j4_replace_files:
        local = os.path.join(j4_stage, fpath.lstrip("/"))
        assert os.path.exists(local) and os.path.getsize(local) > 0, f"Missing J4 file: {fpath}"
        add_cmds.extend([
            f"rm {fpath}",
            f"write {local} {fpath}",
            f"sif {fpath} mode 0100644",
            f"sif {fpath} uid 0",
            f"sif {fpath} gid 0",
        ])
    for app_dir, apk_name in j4_add_apps:
        fpath = f"/system/priv-app/{app_dir}/{apk_name}"
        local = os.path.join(j4_stage, fpath.lstrip("/"))
        assert os.path.exists(local) and os.path.getsize(local) > 0, f"Missing J4 app: {fpath}"
        add_cmds.extend([
            f"mkdir /system/priv-app/{app_dir}",
            f"sif /system/priv-app/{app_dir} mode 040755",
            f"sif /system/priv-app/{app_dir} uid 0",
            f"sif /system/priv-app/{app_dir} gid 0",
            f"write {local} {fpath}",
            f"sif {fpath} mode 0100644",
            f"sif {fpath} uid 0",
            f"sif {fpath} gid 0",
        ])
    print("Prepared stock J4 SecSettings, PhotoEditor_Q2_Lite, and BeaconManager", flush=True)

    # Fix Device Care -> Battery -> Battery usage (Screen-on time, hourly/7-day graphs, per-app usage) & Sleeping apps (MARs):
    # S5 base removed SamsungDeviceHealthManagerService.apk (SDHMS) because J4's stock SDHMS runs Exynos 7570 thermal/DVFS.
    # Restore J4's pure-Java SDHMS.apk with Exynos Thermal/Performance/ThermalLite/Others/Debugger & SSRM XML parser stripped,
    # keeping ONLY Power (BarTender SQLite DB + SmartManagerProvider), Anomaly, MARs, and the "sdhms" Binder service,
    # and stubbing the 10 non-null-checked Thermal/Performance/Others binder methods. SmartManager_v5.apk stays untouched stock!
    sdhms_orig = os.path.join(WORK, "SDHMS.orig.apk")
    sdhms_patched = os.path.join(WORK, "SDHMS.patched.apk")
    fetch_j4_file("/system/priv-app/SamsungDeviceHealthManagerService/SamsungDeviceHealthManagerService.apk", sdhms_orig)
    sdhms_dex_patches = [
        # MainApplication.onCreate(): unit 00de -> goto 0134 (+0x56), nop (skip Thermal, Performance, ThermalLite, Others, Debugger)
        (0x360e0, "63003212", "28560000", "MainApplication.onCreate skip Thermal/Perf/Others/Dbg"),
        # power.N.<init>(): unit 007a -> goto 0088 (+0x0e), nop (skip power.W PSM DVFS/siop_level and power.M thermal.siop.za)
        (0x8e7a4, "2204f202", "280e0000", "power.N.<init> skip power.W and power.M"),
        # Skip Exynos SSRM policy XML parsing & kill "SSRM Warning" AlertDialog completely
        (0xb3c28, "63093212", "0e000000", "settings.g.b return early after saving mContext/mHandler"),
        (0xb1518, "54105a067110370d00000c00541159067120861a10000e00", "0e00" + "0000" * 11, "settings.f.run -> return-void"),
        (0xe6194, "38012e00", "0e000000", "pb.z.h (SSRM Warning dialog) -> return-void"),
        # Safely stub the 10 non-null-checked Thermal/Performance/Others binder methods in com.sec.android.sdhms.c
        (0x368bc, "5411d6021a00c3156e200a0801000c011f019c036e30c30d21030e00", "0e00" + "0000" * 13, "c.acquireGameSdkMaxlock"),
        (0x368e8, "5411d6021a00c3156e200a0801000c011f019c036e10c50d01000e00", "0e00" + "0000" * 13, "c.destroyGameSdkMaxlock"),
        (0x369ac, "5411d6021a00c3156e200a0801000c011f019c036e30cc0d21030e00", "0e00" + "0000" * 13, "c.initGameSdkMaxlock"),
        (0x36c98, "5411d6021a00c3156e200a0801000c011f019c036e10cf0d01000e00", "0e00" + "0000" * 13, "c.releaseGameSdkMaxlock"),
        (0x36624, "5411d6021a00c3156e200a0801000c011f019c036e10c90d01000a010f01", "130019fc0f00" + "0000" * 12, "c.getLRTemperature"),
        (0x366f4, "5411d6021a00c3156e200a0801000c011f019c036e20ca0d21000a010f01", "130019fc0f00" + "0000" * 12, "c.getSsrmStatus"),
        (0x36540, "5411d6021a00ab136e200a0801000c011f0111046e20641021000a010f01", "12000f00" + "0000" * 13, "c.isAIDAllowed"),
        (0x36570, "5411d6021a0059136e200a0801000c011f0129026e203407210012010f01", "12000f00" + "0000" * 13, "c.isDownLoadingForUid"),
        (0x365c4, "5411d6021a00c3156e200a0801000c011f019c036e10cd0d01000a010f01", "12000f00" + "0000" * 13, "c.isGameSupportLRP"),
        (0x365f4, "5411d6021a00c3156e200a0801000c011f019c036e40d00d21430c011101", "12001100" + "0000" * 13, "c.supportVRTemperaturesInformation"),
        (0x36cec, "5420d6021a01ab136e200a0810000c001f0011046e3065103004", "280d" + "0000" * 12, "c.sendCommand"),
    ]
    with zipfile.ZipFile(sdhms_orig, "r") as zin, zipfile.ZipFile(sdhms_patched, "w") as zout:
        for zi in zin.infolist():
            raw = zin.read(zi.filename)
            if zi.filename == "classes.dex":
                dex = bytearray(raw)
                for off, exp_hex, rep_hex, lbl in sdhms_dex_patches:
                    exp = bytes.fromhex(exp_hex)
                    rep = bytes.fromhex(rep_hex)
                    assert len(exp) == len(rep), f"SDHMS {lbl} length mismatch"
                    assert bytes(dex[off:off+len(exp)]) == exp, f"SDHMS {lbl} mismatch @ 0x{off:x}: {dex[off:off+len(exp)].hex()}"
                    dex[off:off+len(rep)] = rep
                # Update DEX SHA-1 signature (bytes 12..32) and Adler-32 checksum (bytes 8..12)
                dex[12:32] = hashlib.sha1(dex[32:]).digest()
                dex[8:12] = struct.pack("<I", zlib.adler32(dex[12:]) & 0xFFFFFFFF)
                raw = bytes(dex)
            nzi = zipfile.ZipInfo(filename=zi.filename, date_time=zi.date_time)
            nzi.compress_type = zi.compress_type
            nzi.external_attr = zi.external_attr
            if zi.compress_type == zipfile.ZIP_STORED:
                # 4-byte align uncompressed entries (required by Android 10 AssetManager for resources.arsc)
                data_off = zout.fp.tell() + 30 + len(zi.filename.encode("utf-8"))
                pad = (4 - (data_off % 4)) % 4
                if pad:
                    nzi.extra = b"\x00" * pad
            zout.writestr(nzi, raw)
    add_cmds.extend([
        "mkdir /system/priv-app/SamsungDeviceHealthManagerService",
        "sif /system/priv-app/SamsungDeviceHealthManagerService mode 040755",
        "sif /system/priv-app/SamsungDeviceHealthManagerService uid 0",
        "sif /system/priv-app/SamsungDeviceHealthManagerService gid 0",
        f"write {sdhms_patched} /system/priv-app/SamsungDeviceHealthManagerService/SamsungDeviceHealthManagerService.apk",
        "sif /system/priv-app/SamsungDeviceHealthManagerService/SamsungDeviceHealthManagerService.apk mode 0100644",
        "sif /system/priv-app/SamsungDeviceHealthManagerService/SamsungDeviceHealthManagerService.apk uid 0",
        "sif /system/priv-app/SamsungDeviceHealthManagerService/SamsungDeviceHealthManagerService.apk gid 0",
    ])
    print("Restored Power-only SamsungDeviceHealthManagerService.apk (SDHMS) + kept stock SmartManager_v5.apk", flush=True)

    # Fix SamsungCamera live effect/filter preview thumbnails on Adreno 330:
    # All 14 ThumbnailProgram shaders in libcamera_effect_processor_jni.so use
    # "#version 300 es" + "#extension GL_OES_EGL_image_external_essl3 : require", which
    # Adreno 330 does not support (causing blank preview squares except GLES2 watermarks).
    # Patch all 14 shaders in-place to valid GLSL ES 1.00 (GL_OES_EGL_image_external + texture2D),
    # updating only the .so entry's CRC32 in-place to preserve 4096-byte alignment & Samsung cert.
    cam_orig = os.path.join(WORK, "SamsungCamera.orig.apk")
    cam_patched = os.path.join(WORK, "SamsungCamera.patched.apk")
    subprocess.run(["debugfs", "-R", f"dump /system/priv-app/SamsungCamera/SamsungCamera.apk {cam_orig}", S5_IMG], check=True)
    cam_shader_patches = [
        (0x13f3c0,
         "precision mediump float;uniform mat4 u_MVPMatrix;uniform mat4 u_STMatrix;"
         "attribute vec4 a_position;attribute vec2 a_texcoord;"
         "varying vec2 v_texcoord_left;varying vec2 v_texcoord_right;varying vec2 v_texcoord_down;varying vec2 v_texcoord_top;"
         "uniform vec2 u_thumb_offset[4];"
         "void main(){gl_Position=u_MVPMatrix*a_position;vec2 t=(u_STMatrix*vec4(a_texcoord,0.0,1.0)).xy;"
         "v_texcoord_right=t+u_thumb_offset[0];v_texcoord_left=t+u_thumb_offset[1];"
         "v_texcoord_top=t+u_thumb_offset[2];v_texcoord_down=t+u_thumb_offset[3];}"),
        (0x13f603,
         "#extension GL_OES_EGL_image_external : require\n"
         "precision mediump float;uniform lowp samplerExternalOES texSampler;"
         "varying vec2 v_texcoord_right;varying vec2 v_texcoord_left;varying vec2 v_texcoord_top;varying vec2 v_texcoord_down;"
         "void main(){lowp vec4 c=texture2D(texSampler,v_texcoord_right);"
         "c+=texture2D(texSampler,v_texcoord_left);c+=texture2D(texSampler,v_texcoord_top);"
         "c+=texture2D(texSampler,v_texcoord_down);gl_FragColor=vec4(c.rgb*0.25,1.0);}"),
        (0x13f819,
         "precision mediump float;uniform mat4 u_MVPMatrix;uniform mat4 u_STMatrix;"
         "attribute vec4 a_position;attribute vec2 a_texcoord;varying vec2 v_texcoord;"
         "void main(){gl_Position=u_MVPMatrix*a_position;v_texcoord=(u_STMatrix*vec4(a_texcoord,0.0,1.0)).xy;}"),
        (0x13f926,
         "#extension GL_OES_EGL_image_external : require\n"
         "precision mediump float;uniform lowp samplerExternalOES texSampler;varying vec2 v_texcoord;"
         "void main(){gl_FragColor=vec4(texture2D(texSampler,v_texcoord).rgb,1.0);}"),
        (0x13fa32,
         "precision mediump float;uniform mat4 u_MVPMatrix;uniform mat4 u_STMatrix;"
         "attribute vec4 a_position;attribute vec2 a_texcoord;attribute vec2 a_mask_texcoord;"
         "varying vec2 v_texcoord_left;varying vec2 v_texcoord_right;varying vec2 v_texcoord_down;"
         "varying vec2 v_texcoord_top;varying vec2 v_mask_texcoord;uniform vec2 u_thumb_offset[4];"
         "void main(){gl_Position=u_MVPMatrix*a_position;vec2 t=(u_STMatrix*vec4(a_texcoord,0.0,1.0)).xy;"
         "v_texcoord_right=t+u_thumb_offset[0];v_texcoord_left=t+u_thumb_offset[1];"
         "v_texcoord_top=t+u_thumb_offset[2];v_texcoord_down=t+u_thumb_offset[3];"
         "v_mask_texcoord=(u_STMatrix*vec4(a_mask_texcoord,0.0,1.0)).xy;}"),
        (0x13fced,
         "#extension GL_OES_EGL_image_external : require\n"
         "precision mediump float;uniform lowp samplerExternalOES texSampler;uniform lowp sampler2D maskSampler;"
         "varying vec2 v_texcoord_right;varying vec2 v_texcoord_left;varying vec2 v_texcoord_top;"
         "varying vec2 v_texcoord_down;varying vec2 v_mask_texcoord;"
         "void main(){if(texture2D(maskSampler,v_mask_texcoord).r==0.0)discard;"
         "lowp vec4 c=texture2D(texSampler,v_texcoord_right)+texture2D(texSampler,v_texcoord_left)"
         "+texture2D(texSampler,v_texcoord_top)+texture2D(texSampler,v_texcoord_down);"
         "gl_FragColor=vec4(c.rgb*0.25,1.0);}"),
        (0x13ff8d,
         "precision mediump float;uniform mat4 u_MVPMatrix;uniform mat4 u_STMatrix;"
         "attribute vec4 a_position;attribute vec2 a_texcoord;attribute vec2 a_mask_texcoord;"
         "varying vec2 v_texcoord;varying vec2 v_mask_texcoord;"
         "void main(){gl_Position=u_MVPMatrix*a_position;v_texcoord=(u_STMatrix*vec4(a_texcoord,0.0,1.0)).xy;"
         "v_mask_texcoord=(u_STMatrix*vec4(a_mask_texcoord,0.0,1.0)).xy;}"),
        (0x140112,
         "#extension GL_OES_EGL_image_external : require\n"
         "precision mediump float;uniform lowp samplerExternalOES texSampler;uniform lowp sampler2D maskSampler;"
         "varying vec2 v_texcoord;varying vec2 v_mask_texcoord;"
         "void main(){if(texture2D(maskSampler,v_mask_texcoord).r==0.0)discard;"
         "gl_FragColor=vec4(texture2D(texSampler,v_texcoord).rgb,1.0);}"),
        (0x1402a8,
         "#extension GL_OES_EGL_image_external : require\n"
         "precision mediump float;uniform lowp samplerExternalOES texSampler;uniform lowp sampler2D colorSampler;"
         "uniform float u_level;uniform float u_bw;uniform float u_saturate;uniform float u_fade;"
         "varying vec2 v_texcoord_right;varying vec2 v_texcoord_left;varying vec2 v_texcoord_top;varying vec2 v_texcoord_down;"
         "vec3 image_proc(lowp vec3 color){"
         "lowp float r=texture2D(colorSampler,vec2((color.r*255.0+0.5)/256.0,0.5)).r;"
         "lowp float g=texture2D(colorSampler,vec2((color.g*255.0+0.5)/256.0,0.5)).g;"
         "lowp float b=texture2D(colorSampler,vec2((color.b*255.0+0.5)/256.0,0.5)).b;"
         "lowp vec3 nc=vec3(r,g,b);float intensity=u_level;"
         "if(u_bw==0.0){nc=mix(color,nc,intensity);intensity=u_saturate;}"
         "lowp float lum=nc.r*0.299+nc.g*0.587+nc.b*0.114;"
         "return mix(nc,vec3(lum),intensity);}"
         "void main(){lowp vec4 c=texture2D(texSampler,v_texcoord_right)+texture2D(texSampler,v_texcoord_left)"
         "+texture2D(texSampler,v_texcoord_top)+texture2D(texSampler,v_texcoord_down);"
         "lowp vec3 nc=image_proc(clamp(c.rgb*0.25,0.0,1.0));"
         "gl_FragColor=vec4(mix(nc,vec3(1.0),u_fade),1.0);}"),
        (0x1407fa,
         "#extension GL_OES_EGL_image_external : require\n"
         "precision mediump float;uniform lowp samplerExternalOES texSampler;uniform lowp sampler2D colorSampler;"
         "uniform float u_level;uniform float u_bw;uniform float u_saturate;uniform float u_fade;"
         "varying vec2 v_texcoord;"
         "vec3 image_proc(lowp vec3 color){"
         "lowp float r=texture2D(colorSampler,vec2((color.r*255.0+0.5)/256.0,0.5)).r;"
         "lowp float g=texture2D(colorSampler,vec2((color.g*255.0+0.5)/256.0,0.5)).g;"
         "lowp float b=texture2D(colorSampler,vec2((color.b*255.0+0.5)/256.0,0.5)).b;"
         "lowp vec3 nc=vec3(r,g,b);float intensity=u_level;"
         "if(u_bw==0.0){nc=mix(color,nc,intensity);intensity=u_saturate;}"
         "lowp float lum=nc.r*0.299+nc.g*0.587+nc.b*0.114;"
         "return mix(nc,vec3(lum),intensity);}"
         "void main(){lowp vec4 c=texture2D(texSampler,v_texcoord);"
         "lowp vec3 nc=image_proc(clamp(c.rgb,0.0,1.0));"
         "gl_FragColor=vec4(mix(nc,vec3(1.0),u_fade),1.0);}"),
        (0x140c63,
         "#extension GL_OES_EGL_image_external : require\n"
         "precision mediump float;uniform lowp samplerExternalOES texSampler;uniform lowp sampler2D colorSampler;"
         "varying vec2 v_texcoord_right;varying vec2 v_texcoord_left;varying vec2 v_texcoord_top;varying vec2 v_texcoord_down;"
         "vec4 lookup_table(vec4 color){float bc=clamp(color.b,0.01,0.99)*63.0;"
         "vec2 q1;q1.y=floor(bc/8.0);q1.x=floor(bc)-(q1.y*8.0);"
         "vec2 q2;q2.y=floor(ceil(bc)/8.0);q2.x=ceil(bc)-(q2.y*8.0);"
         "vec2 rg;rg.x=clamp(0.5/512.0+(0.125-0.5/512.0)*color.r,0.001,0.123);"
         "rg.y=clamp(0.5/512.0+(0.125-0.5/512.0)*color.g,0.001,0.123);"
         "lowp vec4 c1=texture2D(colorSampler,q1*0.125+rg);"
         "lowp vec4 c2=texture2D(colorSampler,q2*0.125+rg);"
         "return mix(c1,c2,fract(bc));}"
         "void main(){lowp vec4 c=texture2D(texSampler,v_texcoord_right)+texture2D(texSampler,v_texcoord_left)"
         "+texture2D(texSampler,v_texcoord_top)+texture2D(texSampler,v_texcoord_down);"
         "gl_FragColor=vec4(lookup_table(c*0.25).rgb,1.0);}"),
        (0x141236,
         "#extension GL_OES_EGL_image_external : require\n"
         "precision mediump float;uniform lowp samplerExternalOES texSampler;uniform lowp sampler2D colorSampler;"
         "varying vec2 v_texcoord;"
         "vec4 lookup_table(vec4 color){float bc=clamp(color.b,0.01,0.99)*63.0;"
         "vec2 q1;q1.y=floor(bc/8.0);q1.x=floor(bc)-(q1.y*8.0);"
         "vec2 q2;q2.y=floor(ceil(bc)/8.0);q2.x=ceil(bc)-(q2.y*8.0);"
         "vec2 rg;rg.x=clamp(0.5/512.0+(0.125-0.5/512.0)*color.r,0.001,0.123);"
         "rg.y=clamp(0.5/512.0+(0.125-0.5/512.0)*color.g,0.001,0.123);"
         "lowp vec4 c1=texture2D(colorSampler,q1*0.125+rg);"
         "lowp vec4 c2=texture2D(colorSampler,q2*0.125+rg);"
         "return mix(c1,c2,fract(bc));}"
         "void main(){gl_FragColor=vec4(lookup_table(texture2D(texSampler,v_texcoord)).rgb,1.0);}"),
        (0x1416fd,
         "#extension GL_OES_EGL_image_external : require\n"
         "precision mediump float;uniform lowp samplerExternalOES texSampler;uniform lowp sampler2D colorSampler;"
         "uniform lowp sampler2D maskSampler;varying vec2 v_mask_texcoord;"
         "varying vec2 v_texcoord_right;varying vec2 v_texcoord_left;varying vec2 v_texcoord_top;varying vec2 v_texcoord_down;"
         "vec4 lookup_table(lowp vec4 color){float bc=clamp(color.b,0.01,0.99)*63.0;"
         "vec2 q1;q1.y=floor(bc/8.0);q1.x=floor(bc)-(q1.y*8.0);"
         "vec2 q2;q2.y=floor(ceil(bc)/8.0);q2.x=ceil(bc)-(q2.y*8.0);"
         "vec2 rg;rg.x=clamp(0.5/512.0+(0.125-0.5/512.0)*color.r,0.001,0.123);"
         "rg.y=clamp(0.5/512.0+(0.125-0.5/512.0)*color.g,0.001,0.123);"
         "lowp vec4 c1=texture2D(colorSampler,q1*0.125+rg);"
         "lowp vec4 c2=texture2D(colorSampler,q2*0.125+rg);"
         "return mix(c1,c2,fract(bc));}"
         "void main(){if(texture2D(maskSampler,v_mask_texcoord).r==0.0)discard;"
         "lowp vec4 c=texture2D(texSampler,v_texcoord_right)+texture2D(texSampler,v_texcoord_left)"
         "+texture2D(texSampler,v_texcoord_top)+texture2D(texSampler,v_texcoord_down);"
         "gl_FragColor=vec4(lookup_table(c*0.25).rgb,1.0);}"),
        (0x141d5f,
         "#extension GL_OES_EGL_image_external : require\n"
         "precision mediump float;uniform lowp samplerExternalOES texSampler;uniform lowp sampler2D colorSampler;"
         "uniform lowp sampler2D maskSampler;varying vec2 v_texcoord;varying vec2 v_mask_texcoord;"
         "vec4 lookup_table(lowp vec4 color){float bc=clamp(color.b,0.01,0.99)*63.0;"
         "vec2 q1;q1.y=floor(bc/8.0);q1.x=floor(bc)-(q1.y*8.0);"
         "vec2 q2;q2.y=floor(ceil(bc)/8.0);q2.x=ceil(bc)-(q2.y*8.0);"
         "vec2 rg;rg.x=clamp(0.5/512.0+(0.125-0.5/512.0)*color.r,0.001,0.123);"
         "rg.y=clamp(0.5/512.0+(0.125-0.5/512.0)*color.g,0.001,0.123);"
         "lowp vec4 c1=texture2D(colorSampler,q1*0.125+rg);"
         "lowp vec4 c2=texture2D(colorSampler,q2*0.125+rg);"
         "return mix(c1,c2,fract(bc));}"
         "void main(){if(texture2D(maskSampler,v_mask_texcoord).r==0.0)discard;"
         "gl_FragColor=vec4(lookup_table(texture2D(texSampler,v_texcoord)).rgb,1.0);}"),
    ]
    with open(cam_orig, "rb") as f:
        cam_bytes = bytearray(f.read())
    with zipfile.ZipFile(cam_orig, "r") as zcam:
        zi_so = zcam.getinfo("lib/armeabi-v7a/libcamera_effect_processor_jni.so")
        assert zi_so.compress_type == zipfile.ZIP_STORED
        lh_off = zi_so.header_offset
        fn_len, ex_len = struct.unpack_from("<HH", cam_bytes, lh_off + 26)
        so_data_off = lh_off + 30 + fn_len + ex_len
        assert so_data_off % 4096 == 0, f"libcamera_effect_processor_jni.so not 4K aligned: {hex(so_data_off)}"
        old_so_crc = zi_so.CRC
        so_buf = bytearray(cam_bytes[so_data_off : so_data_off + zi_so.file_size])
    for sh_off, new_sh in cam_shader_patches:
        sh_end = so_buf.index(0, sh_off)
        orig_len = sh_end - sh_off
        assert so_buf[sh_off:sh_off+15] == b"#version 300 es", f"Unexpected shader @{hex(sh_off)}"
        nb = new_sh.encode("ascii")
        assert len(nb) <= orig_len, f"Patched shader @{hex(sh_off)} too long ({len(nb)} > {orig_len})"
        so_buf[sh_off : sh_off + len(nb)] = nb
        so_buf[sh_off + len(nb) : sh_end] = b"\x00" * (orig_len - len(nb))
    assert b"essl3" not in so_buf, "GL_OES_EGL_image_external_essl3 still present!"
    new_so_crc = zlib.crc32(so_buf) & 0xFFFFFFFF
    cam_bytes[so_data_off : so_data_off + len(so_buf)] = so_buf
    assert struct.unpack_from("<I", cam_bytes, lh_off + 14)[0] == old_so_crc
    struct.pack_into("<I", cam_bytes, lh_off + 14, new_so_crc)
    so_name_b = b"lib/armeabi-v7a/libcamera_effect_processor_jni.so"
    cd_pos = cam_bytes.rfind(so_name_b)
    cd_hdr = cam_bytes.rfind(b"PK\x01\x02", 0, cd_pos)
    assert struct.unpack_from("<I", cam_bytes, cd_hdr + 16)[0] == old_so_crc
    struct.pack_into("<I", cam_bytes, cd_hdr + 16, new_so_crc)
    with open(cam_patched, "wb") as f:
        f.write(cam_bytes)
    with zipfile.ZipFile(cam_patched, "r") as zchk:
        assert zchk.testzip() is None, "Patched SamsungCamera.apk ZIP check failed"
    add_cmds.extend([
        "rm /system/priv-app/SamsungCamera/SamsungCamera.apk",
        f"write {cam_patched} /system/priv-app/SamsungCamera/SamsungCamera.apk",
        "sif /system/priv-app/SamsungCamera/SamsungCamera.apk mode 0100644",
        "sif /system/priv-app/SamsungCamera/SamsungCamera.apk uid 0",
        "sif /system/priv-app/SamsungCamera/SamsungCamera.apk gid 0",
    ])
    print("Patched SamsungCamera.apk (14 ThumbnailProgram shaders -> GLSL ES 1.00 for Adreno 330)", flush=True)

    # Fix cameraserver SIGABRT ("Server error occurred. Restart Camera.") when using
    # filters/color effects and then switching to front camera:
    # In /system/lib/libseccameracore.so, ShotSingle::startPreview() (0x4066a..0x40687)
    # prematurely spawns controlMsgThread (this+0x7a24) alongside initBeautyThread BEFORE
    # initializeBeauty() succeeds. When SAIV_BeautySolution init fails (mIsBeautyInitialized
    # at this+0x7a14 remains 0), stopPreview()/finishProcessing() skip releaseBeauty(),
    # leaving controlMsgThread running while ~ShotSingle() destroys mutex this+0x7a28 ->
    # FORTIFY: pthread_mutex_lock called on a destroyed mutex (SIGABRT) on camera switch.
    # initializeBeauty() ALREADY spawns controlMsgThread at 0x414dc..0x414f0 once
    # mIsBeautyInitialized = 1, and startPreview() joins initBeautyThread before returning.
    # Branching 0x4066a -> 0x4057c restores the 1:1 mControlMsgThread <-> mIsBeautyInitialized invariant.
    seccam_orig = os.path.join(WORK, "libseccameracore.orig.so")
    seccam_patched = os.path.join(WORK, "libseccameracore.patched.so")
    subprocess.run(["debugfs", "-R", f"dump /system/lib/libseccameracore.so {seccam_orig}", S5_IMG], check=True)
    with open(seccam_orig, "rb") as f:
        seccam_bytes = bytearray(f.read())
    seccam_off = 0x4066A
    seccam_expected = bytes.fromhex(
        "47f62420215800297ff483af0e492044234679440a68002105f086ed79e7"
    )
    assert bytes(seccam_bytes[seccam_off:seccam_off + len(seccam_expected)]) == seccam_expected, (
        "libseccameracore.so ShotSingle::startPreview bytes mismatch"
    )
    # Thumb-16 `b 0x4057c` (e787 -> 87 e7) + 14x Thumb `nop` (bf00 -> 00 bf)
    seccam_bytes[seccam_off:seccam_off + len(seccam_expected)] = bytes.fromhex("87e7") + bytes.fromhex("00bf") * 14
    with open(seccam_patched, "wb") as f:
        f.write(seccam_bytes)
    add_cmds.extend([
        "rm /system/lib/libseccameracore.so",
        f"write {seccam_patched} /system/lib/libseccameracore.so",
        "sif /system/lib/libseccameracore.so mode 0100644",
        "sif /system/lib/libseccameracore.so uid 0",
        "sif /system/lib/libseccameracore.so gid 0",
    ])
    print("Patched libseccameracore.so (ShotSingle::startPreview orphaned controlMsgThread crash fix)", flush=True)

    # Fix Quick Settings Flashlight brightness levels (Levels 1..5) AND clean turn-off in /system/lib/libcameraservice.so:
    # Because hlte uses legacy HAL1 camera wrapper, CameraHardwareInterfaceFlashControl::setTorchMode(id, en, strength)
    # @ 0x97a90 ignores strength and delegates to 2-arg setTorchMode(). Branch 0x97a90 -> 0x104d50 and redirect the 2-arg
    # turn-off call at 0x97904 (blx disconnectCameraDevice@plt) -> bl 0x104d96 inside the zero cave (PT_LOAD[2] RX page
    # extended 0x83d50 -> 0x83f00) to a 264-byte PIC Thumb-2 hook that:
    #   1. Calls vtable[3] setTorchMode(id, en) when turning off or when mTorchEnabled (self+0x2c) == 0.
    #   2. When enabled && rc == 0, maps strength 1..5 -> MAX77803 hardware levels {1, 3, 6, 10, 15} (max_brightness=15)
    #      and writes directly to /sys/class/leds/torch-sec1/brightness via openat(322)/write(4)/close(6).
    #   3. When turning off (via EITHER 2-arg setTorchMode(id, false) @ 0x97904 or 3-arg setTorchMode(id, false, 0)),
    #      writes "0\n" to /sys/class/leds/torch-sec1/brightness before & after disconnectCameraDevice() so MAX77803 turns off cleanly.
    camserv_orig = os.path.join(WORK, "libcameraservice.orig.so")
    camserv_patched = os.path.join(WORK, "libcameraservice.patched.so")
    subprocess.run(["debugfs", "-R", f"dump /system/lib/libcameraservice.so {camserv_orig}", S5_IMG], check=True)
    with open(camserv_orig, "rb") as f:
        cs_bytes = bytearray(f.read())
    assert bytes(cs_bytes[0x97904:0x97908]) == bytes.fromhex("69f094e8"), (
        f"libcameraservice.so setTorchMode(2-arg off) mismatch: {cs_bytes[0x97904:0x97908].hex()}"
    )
    assert bytes(cs_bytes[0x97a90:0x97a94]) == bytes.fromhex("70b584b0"), (
        f"libcameraservice.so setTorchMode(3-arg) mismatch: {cs_bytes[0x97a90:0x97a94].hex()}"
    )
    torch_hook_blob = bytes.fromhex(
        "f0b503af4df804bd164690f82c201c4646b13ab1012cd8bf01240025052ca8bf052409e00268d368"
        "32469847054616b1002defd003e00024204600f013f828465df804bbf0bdd0b502af0446002000f0"
        "09f82046fbf744ee0020bde8d04000f001b8d4d4144984466ff0630001227944002380b440f24217"
        "00df80bc002819d4d0b502af0d4c03460d492ceaec7005287c447944a8bf05200a5c04eb80011846"
        "80b4042700df80bc184680b4062700df80bcd0bd704700bf52000000560000006c0000002f737973"
        "2f636c6173732f6c6564732f746f7263682d736563312f6272696768746e65737300300a0000310a"
        "0000330a0000360a000031300a0031350a00020202020303"
    )
    assert all(b == 0 for b in cs_bytes[0x104d50:0x104d50 + len(torch_hook_blob)]), "libcameraservice.so cave not zero!"
    # Extend PT_LOAD[2] (R E @ 0x81000) filesz/memsz 0x83d50 -> 0x83f00 so 0x104d50..0x104eff is mapped RX
    e_phoff = struct.unpack_from("<I", cs_bytes, 28)[0]
    e_phentsize, e_phnum = struct.unpack_from("<HH", cs_bytes, 42)
    ph_patched = False
    for pi in range(e_phnum):
        po = e_phoff + pi * e_phentsize
        p_type, p_off, _va, _pa, p_fsz, p_msz, _flg, _aln = struct.unpack_from("<IIIIIIII", cs_bytes, po)
        if p_type == 1 and p_off == 0x81000:
            assert p_fsz == 0x83d50 and p_msz == 0x83d50, f"Unexpected PT_LOAD[2] size: 0x{p_fsz:x}"
            struct.pack_into("<II", cs_bytes, po + 16, 0x83f00, 0x83f00)
            ph_patched = True
            break
    assert ph_patched, "Failed to find PT_LOAD[2] @ 0x81000 in libcameraservice.so"
    # Thumb-2 `bl 0x104d96` from 0x97904 (2-arg turn-off -> hook_disconnect_torch_off)
    cs_bytes[0x97904:0x97908] = bytes.fromhex("6df047fa")
    # Thumb-2 `b.w 0x104d50` from 0x97a90 (3-arg setTorchMode -> hook_setTorchMode3)
    cs_bytes[0x97a90:0x97a94] = bytes.fromhex("6df05eb9")
    cs_bytes[0x104d50:0x104d50 + len(torch_hook_blob)] = torch_hook_blob
    with open(camserv_patched, "wb") as f:
        f.write(cs_bytes)
    add_cmds.extend([
        "rm /system/lib/libcameraservice.so",
        f"write {camserv_patched} /system/lib/libcameraservice.so",
        "sif /system/lib/libcameraservice.so mode 0100644",
        "sif /system/lib/libcameraservice.so uid 0",
        "sif /system/lib/libcameraservice.so gid 0",
    ])
    print("Patched libcameraservice.so (Quick Settings Flashlight levels 1..5 + clean turn-off -> MAX77803 torch-sec1)", flush=True)

    # Fix Gallery Photo Editor SIGILL crash on ARMv7-A Snapdragon 800:
    # J4's 32-bit /system/lib/libsecimaging.camera.samsung.so contained 58 ARMv8-only instructions
    # (5x ldab, 36x vsel*, 9x vcvta, 3x vrinta, 2x vmaxnm, 2x vcvtp, 1x vcvtm). Install our verified
    # pure ARMv7-A VFPv4 patched build (14 in-place + 44 b.w stubs in PT_LOAD[2] cave 0x36560..0x36fff).
    secimg_armv7 = os.path.join(WORK, "libsecimaging.camera.samsung.armv7.so")
    assert os.path.exists(secimg_armv7), f"Missing ARMv7-patched {secimg_armv7}"
    assert hashlib.md5(open(secimg_armv7, "rb").read()).hexdigest() == "5b9735b5e9a32b97e096d1ad1fc746b5", (
        "libsecimaging.camera.samsung.armv7.so MD5 mismatch!"
    )
    add_cmds.extend([
        "rm /system/lib/libsecimaging.camera.samsung.so",
        f"write {secimg_armv7} /system/lib/libsecimaging.camera.samsung.so",
        "sif /system/lib/libsecimaging.camera.samsung.so mode 0100644",
        "sif /system/lib/libsecimaging.camera.samsung.so uid 0",
        "sif /system/lib/libsecimaging.camera.samsung.so gid 0",
    ])
    print("Applied ARMv7-patched libsecimaging.camera.samsung.so (Photo Editor SIGILL fix)", flush=True)

    # Restore Dual Messenger (DAAgent.apk from stock J4) + unlock ALL user-installed apps:
    # 1. Patch com.samsung.bbccommon.jar PmWrapper.getPossibleDualAppPackages to return all enabled
    #    user-installed apps ((flags & FLAG_SYSTEM) == 0 && enabled) instead of only the 19 whitelisted apps.
    # 2. Patch DAAgent.apk DualAppManager.deleteOrDisableWhitelistPackage & CreateDualIM.onCreate to bypass
    #    isWhitelistedPackage so cloning and uninstalling any user app works cleanly (keeping package install
    #    notifications restricted to official messengers so Play Store installs don't spam).
    bbc_orig = os.path.join(WORK, "com.samsung.bbccommon.orig.jar")
    bbc_patched = os.path.join(WORK, "com.samsung.bbccommon.patched.jar")
    subprocess.run(["debugfs", "-R", f"dump /system/framework/com.samsung.bbccommon.jar {bbc_orig}", S5_IMG], check=True)
    with zipfile.ZipFile(bbc_orig, "r") as zin, zipfile.ZipFile(bbc_patched, "w") as zout:
        for zi in zin.infolist():
            raw = zin.read(zi.filename)
            if zi.filename == "classes.dex":
                dex = bytearray(raw)
                p_off = 0x7910 + 16 + 0x28
                orig_slice = bytes.fromhex(
                    "71007a0100000c02600339006e20600031000c0338022b002124120535452700"
                    "460602057210520303000c0772104e0307000a083808180072104f0307000c08"
                    "1f082600548904006e201d0369000a093809090055890200380905006e204603"
                    "600028e5d805050128da1100"
                )
                assert dex[p_off : p_off + len(orig_slice)] == orig_slice, "bbccommon.jar getPossibleDualAppPackages mismatch!"
                new_body = bytes.fromhex(
                    "60033900"      # sget v3, GET_APPLICATION_FLAG
                    "6e2060003100"  # invoke-virtual {v1, v3}, PM.getInstalledApplications
                    "0c03"          # move-result-object v3
                    "38032200"      # if-eqz v3, -> +0x78 (return v0)
                    "721052030300"  # invoke-interface {v3}, List.iterator
                    "0c07"          # move-result-object v7
                    "72104e030700"  # invoke-interface {v7}, Iterator.hasNext
                    "0a08"          # move-result v8
                    "38081800"      # if-eqz v8, -> +0x78 (return v0)
                    "72104f030700"  # invoke-interface {v7}, Iterator.next
                    "0c08"          # move-result-object v8
                    "1f082600"      # check-cast v8, ApplicationInfo
                    "55890200"      # iget-boolean v9, v8, enabled
                    "3809f2ff"      # if-eqz v9, -> +0x40 (next)
                    "52890300"      # iget v9, v8, flags
                    "dd090901"      # and-int/lit8 v9, v9, 1 (FLAG_SYSTEM)
                    "3909ecff"      # if-nez v9, -> +0x40 (next)
                    "54890400"      # iget-object v9, v8, packageName
                    "6e2046039000"  # invoke-virtual {v0, v9}, ArrayList.add
                    "28e5"          # goto -> +0x40
                    "1100"          # return-object v0
                )
                new_slice = new_body + (b"\x00" * (len(orig_slice) - len(new_body)))
                dex[p_off : p_off + len(orig_slice)] = new_slice
                dex[12:32] = hashlib.sha1(dex[32:]).digest()
                dex[8:12] = struct.pack("<I", zlib.adler32(dex[12:]) & 0xFFFFFFFF)
                raw = bytes(dex)
            nzi = zipfile.ZipInfo(filename=zi.filename, date_time=zi.date_time)
            nzi.compress_type = zi.compress_type
            nzi.external_attr = zi.external_attr
            zout.writestr(nzi, raw)
    add_cmds.extend([
        "rm /system/framework/com.samsung.bbccommon.jar",
        f"write {bbc_patched} /system/framework/com.samsung.bbccommon.jar",
        "sif /system/framework/com.samsung.bbccommon.jar mode 0100644",
        "sif /system/framework/com.samsung.bbccommon.jar uid 0",
        "sif /system/framework/com.samsung.bbccommon.jar gid 0",
    ])

    da_orig = os.path.join(WORK, "DAAgent.orig.apk")
    da_patched = os.path.join(WORK, "DAAgent.patched.apk")
    fetch_j4_file("/system/app/DAAgent/DAAgent.apk", da_orig)
    with zipfile.ZipFile(da_orig, "r") as zin, zipfile.ZipFile(da_patched, "w") as zout:
        for zi in zin.infolist():
            raw = zin.read(zi.filename)
            if zi.filename == "classes.dex":
                dex = bytearray(raw)
                # 1. DualAppManager.deleteOrDisableWhitelistPackage (+0x38): if-nez v0,+0x1c -> goto/16 +0x1c
                o1 = 0x150aa4 + 16 + 0x38
                assert dex[o1:o1+4] == bytes.fromhex("39001c00"), f"DAAgent o1 mismatch: {dex[o1:o1+4].hex()}"
                dex[o1:o1+4] = bytes.fromhex("29001c00")
                # 2. CreateDualIM.onCreate (+0x58): if-nez v1,+0x1c -> goto/16 +0x1c
                o2 = 0x14f90c + 16 + 0x58
                assert dex[o2:o2+4] == bytes.fromhex("39011c00"), f"DAAgent o2 mismatch: {dex[o2:o2+4].hex()}"
                dex[o2:o2+4] = bytes.fromhex("29001c00")
                dex[12:32] = hashlib.sha1(dex[32:]).digest()
                dex[8:12] = struct.pack("<I", zlib.adler32(dex[12:]) & 0xFFFFFFFF)
                raw = bytes(dex)
            nzi = zipfile.ZipInfo(filename=zi.filename, date_time=zi.date_time)
            nzi.compress_type = zi.compress_type
            nzi.external_attr = zi.external_attr
            if zi.compress_type == zipfile.ZIP_STORED:
                data_off = zout.fp.tell() + 30 + len(zi.filename.encode("utf-8"))
                pad = (4 - (data_off % 4)) % 4
                if pad:
                    nzi.extra = b"\x00" * pad
            zout.writestr(nzi, raw)
    add_cmds.extend([
        "mkdir /system/app/DAAgent",
        "sif /system/app/DAAgent mode 040755",
        "sif /system/app/DAAgent uid 0",
        "sif /system/app/DAAgent gid 0",
        f"write {da_patched} /system/app/DAAgent/DAAgent.apk",
        "sif /system/app/DAAgent/DAAgent.apk mode 0100644",
        "sif /system/app/DAAgent/DAAgent.apk uid 0",
        "sif /system/app/DAAgent/DAAgent.apk gid 0",
    ])
    print("Restored Dual Messenger (DAAgent.apk) + patched com.samsung.bbccommon.jar for ALL user apps", flush=True)

    # Fix s5port_rng 80%-CPU busy-loop + SELinux audit flood during first 180s of every boot
    rng_local = os.path.join(WORK, "s5port_rng.patched")
    subprocess.run(["debugfs", "-R", f"dump /system/bin/s5port_rng {rng_local}", S5_IMG], check=True)
    with open(rng_local, "rb") as f:
        rng_patched = patch_s5port_rng_bytes(f.read())
    with open(rng_local, "wb") as f:
        f.write(rng_patched)
    add_cmds.extend([
        "rm /system/bin/s5port_rng",
        f"write {rng_local} /system/bin/s5port_rng",
        "sif /system/bin/s5port_rng mode 0100755",
        "sif /system/bin/s5port_rng uid 0",
        "sif /system/bin/s5port_rng gid 0",
    ])
    print("Patched /system/bin/s5port_rng (eliminated 180s 80%-CPU entropy busy-loop & audit flood)", flush=True)

    # Fix About phone -> Status -> Wi-Fi MAC address ("Unknown") + faster Wi-Fi turn-on:
    # hlte's legacy Broadcom bcmdhd HAL does not implement IWifiStaIface@1.3::getFactoryMacAddress().
    # Because J4 framework-res sets config_wifi_connected_mac_randomization_supported=true,
    # ClientModeImpl.getFactoryMacAddress() returns null instead of falling back to WifiNative.getMacAddress(),
    # AND ClientModeImpl attempts failing MAC randomization on every turn-on/connect.
    # Patch mConnectedMacRandomzationSupported = false and always allow getMacAddress() fallback.
    wifi_orig = os.path.join(WORK, "wifi-service.orig.jar")
    wifi_patched = os.path.join(WORK, "wifi-service.patched.jar")
    subprocess.run(["debugfs", "-R", f"dump /system/framework/wifi-service.jar {wifi_orig}", S5_IMG], check=True)
    patch_wifi_service_jar(wifi_orig, wifi_patched)
    add_cmds.extend([
        "rm /system/framework/wifi-service.jar",
        f"write {wifi_patched} /system/framework/wifi-service.jar",
        "sif /system/framework/wifi-service.jar mode 0100644",
        "sif /system/framework/wifi-service.jar uid 0",
        "sif /system/framework/wifi-service.jar gid 0",
    ])
    print("Patched wifi-service.jar (Wi-Fi MAC/randomization fix + Mobile Hotspot AOSP IHostapd@1.1 fallback)", flush=True)

    # Fix Samsung Keyboard crash when S Pen detection is enabled on email/URL fields:
    # J4's SamsungIMEv3.5.apk defines CandidateWwwComButtonLayout's www./@/.com buttons as <Button>,
    # while AbstractCandidateCustomButtonLayout.{d,e} cast them to ImageButton (ClassCastException).
    ime_orig = os.path.join(WORK, "SamsungIMEv3.5.orig.apk")
    ime_patched = os.path.join(WORK, "SamsungIMEv3.5.patched.apk")
    subprocess.run(["debugfs", "-R", f"dump /system/app/SamsungIMEv3.5/SamsungIMEv3.5.apk {ime_orig}", S5_IMG], check=True)
    patch_samsung_ime_apk(ime_orig, ime_patched)
    add_cmds.extend([
        "rm /system/app/SamsungIMEv3.5/SamsungIMEv3.5.apk",
        f"write {ime_patched} /system/app/SamsungIMEv3.5/SamsungIMEv3.5.apk",
        "sif /system/app/SamsungIMEv3.5/SamsungIMEv3.5.apk mode 0100644",
        "sif /system/app/SamsungIMEv3.5/SamsungIMEv3.5.apk uid 0",
        "sif /system/app/SamsungIMEv3.5/SamsungIMEv3.5.apk gid 0",
    ])
    print("Patched SamsungIMEv3.5.apk (fixed S Pen detection Button->ImageButton ClassCastException)", flush=True)

    # Patch /system/framework/services.jar:
    # - classes.dex:
    #   SatsService$AtCmdHandler.run() @ 0x2f46b4 -> return-void (stops AT-command socket reconnect loop)
    # - classes2.dex:
    #   1. NotificationManagerService$SettingsObserver.update() @ 0x294b30: default led_indicator_missed_event -> 1
    #   2. NotificationRecord.calculateLights() @ 0x29f70c & 0x29f71a: blink all default/high-priority notifications
    #   3. com.android.server.sdp.util.DaemonConnector.run() @ 0x3f1744 -> return-void (stops SDP socket retry loop)
    svc_orig = os.path.join(WORK, "services.orig.jar")
    svc_patched = os.path.join(WORK, "services.patched.jar")
    fetch_j4_file("/system/framework/services.jar", svc_orig)
    with zipfile.ZipFile(svc_orig, "r") as zin, zipfile.ZipFile(svc_patched, "w") as zout:
        for zi in zin.infolist():
            raw = zin.read(zi.filename)
            if zi.filename in ("classes.dex", "classes2.dex"):
                dex = bytearray(raw)
                if zi.filename == "classes.dex":
                    s0 = 0x2F46B4
                    assert bytes(dex[s0:s0+4]) == bytes.fromhex("5490b126"), f"services.jar s0 mismatch: {dex[s0:s0+4].hex()}"
                    dex[s0:s0+4] = bytes.fromhex("0e000000")
                else:
                    # 1. SettingsObserver.update: invoke-static {v0,v4,v2,v1} (4071 146d 1240) -> {v0,v4,v3,v1} (4071 146d 1340)
                    s1 = 0x294ae8 + 16 + 0x1a * 2  # 0x294b2c
                    assert dex[s1:s1+6] == bytes.fromhex("71406d144012"), f"services.jar s1 mismatch: {dex[s1:s1+6].hex()}"
                    dex[s1+4:s1+6] = bytes.fromhex("4013")
                    # 2. NotificationRecord.calculateLights: NOP if-eqz v4,+8 @ 0x0044 and goto+2;const/4 v4,0 @ 0x004b
                    s2 = 0x29f674 + 16 + 0x44 * 2  # 0x29f70c
                    assert dex[s2:s2+4] == bytes.fromhex("38040800"), f"services.jar s2 mismatch: {dex[s2:s2+4].hex()}"
                    dex[s2:s2+4] = bytes.fromhex("00000000")
                    s3 = 0x29f674 + 16 + 0x4b * 2  # 0x29f71a
                    assert dex[s3:s3+4] == bytes.fromhex("28021204"), f"services.jar s3 mismatch: {dex[s3:s3+4].hex()}"
                    dex[s3:s3+4] = bytes.fromhex("00000000")
                    # 3. DaemonConnector.run: return early (prevents SDP socket retry loop)
                    s4 = 0x3F1744
                    assert bytes(dex[s4:s4+4]) == bytes.fromhex("2200e303"), f"services.jar s4 mismatch: {dex[s4:s4+4].hex()}"
                    dex[s4:s4+4] = bytes.fromhex("0e000000")
                dex[12:32] = hashlib.sha1(dex[32:]).digest()
                dex[8:12] = struct.pack("<I", zlib.adler32(dex[12:]) & 0xFFFFFFFF)
                raw = bytes(dex)
            nzi = zipfile.ZipInfo(filename=zi.filename, date_time=zi.date_time)
            nzi.compress_type = zi.compress_type
            nzi.external_attr = zi.external_attr
            if zi.compress_type == zipfile.ZIP_STORED:
                data_off = zout.fp.tell() + 30 + len(zi.filename.encode("utf-8"))
                pad = (4 - (data_off % 4)) % 4
                if pad:
                    nzi.extra = b"\x00" * pad
            zout.writestr(nzi, raw)
    with zipfile.ZipFile(svc_patched, "r") as zchk:
        assert zchk.testzip() is None, "Patched services.jar ZIP check failed"
    add_cmds.extend([
        "rm /system/framework/services.jar",
        f"write {svc_patched} /system/framework/services.jar",
        "sif /system/framework/services.jar mode 0100644",
        "sif /system/framework/services.jar uid 0",
        "sif /system/framework/services.jar gid 0",
    ])
    print("Patched services.jar (Notification LED + stopped SatsService/SDP loops)", flush=True)

    # Patch hlte /system/vendor/etc/init/hw/init.qcom.rc for faster One UI 2.0 Wi-Fi startup:
    # 1. Declare ISupplicant@1.2 and ISehSupplicant@2.0 on service wpa_supplicant so hwservicemanager
    #    starts wpa_supplicant immediately on the first One UI 2.0 HIDL request without timeout fallback.
    # 2. Create /data/vendor/conn for vendor.samsung.hardware.wifi@2.0-service (ISehWifi).
    iq_rc = os.path.join(STAGE_HLTE_VENDOR, "vendor/etc/init/hw/init.qcom.rc")
    if os.path.exists(iq_rc):
        with open(iq_rc, "r", encoding="utf-8", errors="ignore") as f:
            iq_txt = f.read()
        if "android.hardware.wifi.supplicant@1.2::ISupplicant" not in iq_txt:
            iq_txt = iq_txt.replace(
                "    interface android.hardware.wifi.supplicant@1.1::ISupplicant default\n",
                "    interface android.hardware.wifi.supplicant@1.1::ISupplicant default\n"
                "    interface android.hardware.wifi.supplicant@1.2::ISupplicant default\n"
                "    interface vendor.samsung.hardware.wifi.supplicant@2.0::ISehSupplicant default\n",
                1,
            )
        if "/data/vendor/conn" not in iq_txt:
            iq_txt = iq_txt.replace(
                "    mkdir /data/vendor/wifi 0770 wifi wifi\n",
                "    mkdir /data/vendor/wifi 0770 wifi wifi\n"
                "    mkdir /data/vendor/conn 0770 wifi wifi\n",
                1,
            )
        iq_txt = patch_init_qcom_rc_power_text(iq_txt)
        with open(iq_rc, "w", encoding="utf-8", newline="\n") as f:
            f.write(iq_txt)
        print("Patched init.qcom.rc (ISupplicant@1.2 + ISehSupplicant@2.0 + /data/vendor/conn + power)", flush=True)

    # Reduce verbose Samsung Bluetooth trace logging in /system/etc/bluetooth/bt_stack.conf
    bt_conf_local = os.path.join(WORK, "bt_stack.conf")
    subprocess.run(["debugfs", "-R", f"dump /system/etc/bluetooth/bt_stack.conf {bt_conf_local}", S5_IMG], check=True)
    with open(bt_conf_local, "r", encoding="utf-8", errors="ignore") as f:
        bt_txt = f.read()
    bt_txt = bt_txt.replace("TRC_BTM=3", "TRC_BTM=2")
    bt_txt = bt_txt.replace("TRC_SDP=4", "TRC_SDP=2")
    bt_txt = bt_txt.replace("TRC_BTAPP=4", "TRC_BTAPP=2")
    bt_txt = bt_txt.replace("EWP_LogEnable=true", "EWP_LogEnable=false")
    with open(bt_conf_local, "w", encoding="utf-8", newline="\n") as f:
        f.write(bt_txt)
    add_cmds.extend([
        "rm /system/etc/bluetooth/bt_stack.conf",
        f"write {bt_conf_local} /system/etc/bluetooth/bt_stack.conf",
        "sif /system/etc/bluetooth/bt_stack.conf mode 0100644",
        "sif /system/etc/bluetooth/bt_stack.conf uid 0",
        "sif /system/etc/bluetooth/bt_stack.conf gid 0",
    ])
    print("Tuned /system/etc/bluetooth/bt_stack.conf (disabled verbose BT tracing)", flush=True)

    # Fix GApps login crash: install LineageOS AOSP WebView into /system/app/webview
    wv_stage = os.path.join(WORK, "stage_hlte_webview")
    if os.path.exists(wv_stage):
        shutil.rmtree(wv_stage)
    os.makedirs(wv_stage, exist_ok=True)
    subprocess.run(["debugfs", "-R", f"rdump /system/product/app/webview {wv_stage}", HLTE_IMG], check=False)
    wv_apk = os.path.join(wv_stage, "webview/webview.apk")
    if os.path.exists(wv_apk):
        add_cmds.extend([
            "mkdir /system/app/webview",
            "sif /system/app/webview mode 040755",
            "sif /system/app/webview uid 0",
            "sif /system/app/webview gid 0",
            f"write {wv_apk} /system/app/webview/webview.apk",
            "sif /system/app/webview/webview.apk mode 0100644",
            "sif /system/app/webview/webview.apk uid 0",
            "sif /system/app/webview/webview.apk gid 0",
        ])

    # Patch /system/vendor/build.prop:
    # 1. Match fingerprint to system to eliminate "There is an internal problem with your device" popup
    # 2. Add qemu.hw.mainkeys=1 to hide the 3-button software navbar on Note 3
    vbp_local = os.path.join(STAGE_HLTE_VENDOR, "vendor/build.prop")
    if os.path.exists(vbp_local):
        with open(vbp_local, "r", encoding="utf-8", errors="ignore") as f:
            vlines = f.readlines()
        new_vlines = []
        has_mainkeys = False
        fp = "samsung/j4ltejx/j4lte:10/QP1A.190711.020/J400FXXU9CVF1:user/release-keys"
        for l in vlines:
            if l.startswith("ro.vendor.build.fingerprint="):
                new_vlines.append(f"ro.vendor.build.fingerprint={fp}\n")
            elif l.startswith("ro.bootimage.build.fingerprint="):
                new_vlines.append(f"ro.bootimage.build.fingerprint={fp}\n")
            elif l.startswith("ro.product.vendor.model="):
                new_vlines.append("ro.product.vendor.model=SM-N9005\n")
            elif l.startswith("qemu.hw.mainkeys="):
                new_vlines.append("qemu.hw.mainkeys=1\n")
                has_mainkeys = True
            else:
                new_vlines.append(l)
        if not has_mainkeys:
            new_vlines.append("qemu.hw.mainkeys=1\n")
        new_vlines = upsert_build_props(new_vlines, VENDOR_KNOX_SPOOF_PROPS)
        with open(vbp_local, "w", encoding="utf-8", newline="\n") as f:
            f.writelines(new_vlines)

    # Also match ro.odm.build.fingerprint in /system/vendor/odm/etc/build.prop
    # (mismatch here causes "There's an internal problem with your device" popup)
    odm_bp = os.path.join(STAGE_HLTE_VENDOR, "vendor/odm/etc/build.prop")
    if os.path.exists(odm_bp):
        with open(odm_bp, "r", encoding="utf-8", errors="ignore") as f:
            olines = f.readlines()
        fp = "samsung/j4ltejx/j4lte:10/QP1A.190711.020/J400FXXU9CVF1:user/release-keys"
        new_olines = []
        for l in olines:
            if l.startswith("ro.odm.build.fingerprint="):
                new_olines.append(f"ro.odm.build.fingerprint={fp}\n")
            elif l.startswith("ro.product.odm.model="):
                new_olines.append("ro.product.odm.model=SM-N9005\n")
            else:
                new_olines.append(l)
        with open(odm_bp, "w", encoding="utf-8") as f:
            f.writelines(new_olines)

    # Replace S5 wallpapers with Galaxy Note 3 stock wallpapers
    wp_root = os.path.join(WORK, "wallpapers/hlte-wallpaper-res")
    if not os.path.exists(os.path.join(wp_root, "wallpaper-res.apk")):
        alt_wp = os.path.join(WORK, "wallpapers")
        if os.path.exists(os.path.join(alt_wp, "wallpaper-res.apk")):
            wp_root = alt_wp
    wp_apk = os.path.join(wp_root, "wallpaper-res.apk")
    wp_media = os.path.join(wp_root, "rom_media")
    assert os.path.exists(wp_apk), f"Missing Note 3 wallpaper-res.apk under {WORK}/wallpapers"
    assert os.path.isdir(wp_media), f"Missing Note 3 rom_media under {WORK}/wallpapers"
    if os.path.exists(wp_apk):
        add_cmds.extend([
            "rm /system/priv-app/wallpaper-res/wallpaper-res.apk",
            f"write {wp_apk} /system/priv-app/wallpaper-res/wallpaper-res.apk",
            "sif /system/priv-app/wallpaper-res/wallpaper-res.apk mode 0100644",
            "sif /system/priv-app/wallpaper-res/wallpaper-res.apk uid 0",
            "sif /system/priv-app/wallpaper-res/wallpaper-res.apk gid 0",
        ])
    if os.path.isdir(wp_media):
        # Remove old S5 wallpaper files first
        old_wp_cmds = debugfs_rm_rf(out_sys, "/system/media/s5_wallpapers")
        if old_wp_cmds:
            debugfs_batch(out_sys, old_wp_cmds, write=True)
        add_cmds.extend([
            "mkdir /system/media/s5_wallpapers",
            "sif /system/media/s5_wallpapers mode 040755",
            "sif /system/media/s5_wallpapers uid 0",
            "sif /system/media/s5_wallpapers gid 0",
        ])
        for fname in sorted(os.listdir(wp_media)):
            fpath = os.path.join(wp_media, fname)
            if os.path.isfile(fpath):
                dst = f"/system/media/s5_wallpapers/{fname}"
                add_cmds.extend([
                    f"write {fpath} {dst}",
                    f"sif {dst} mode 0100644",
                    f"sif {dst} uid 0",
                    f"sif {dst} gid 0",
                ])

        # Replace Galaxy S5 crystal default lockscreen wallpapers inside SystemUI.apk with Note 3 Oil Painting
        # (matching default_wallpaper.webp on Home screen). Leaves classes.dex byte-identical so SystemUI/oat stays valid.
        with zipfile.ZipFile(wp_apk, "r") as zwp:
            note3_lock_webp = zwp.read("res/drawable-xhdpi-v4/default_wallpaper.webp")
            note3_lock_thumb = zwp.read("res/drawable-xhdpi-v4/default_thumb.webp")
        sui_orig = os.path.join(WORK, "SystemUI.orig.apk")
        sui_patched = os.path.join(WORK, "SystemUI.patched.apk")
        subprocess.run(["debugfs", "-R", f"dump /system/priv-app/SystemUI/SystemUI.apk {sui_orig}", S5_IMG], check=True)
        lock_full_targets = {
            "res/drawable-xhdpi-v4/keyguard_default_wallpaper.webp",
            "res/drawable-xhdpi-v4/keyguard_default_wallpaper_gold.webp",
            "res/drawable-xhdpi-v4/keyguard_default_wallpaper_orchid.webp",
            "res/drawable-xhdpi-v4/keyguard_default_wallpaper_purple.webp",
        }
        lock_thumb_targets = {
            "res/drawable-xhdpi-v4/keyguard_default_wallpaper_thumbnail.webp",
            "res/drawable-xhdpi-v4/keyguard_default_wallpaper_thumbnail_gold.webp",
            "res/drawable-xhdpi-v4/keyguard_default_wallpaper_thumbnail_orchid.webp",
            "res/drawable-xhdpi-v4/keyguard_default_wallpaper_thumbnail_purple.webp",
        }
        replaced_full = 0
        replaced_thumb = 0
        with zipfile.ZipFile(sui_orig, "r") as zin, zipfile.ZipFile(sui_patched, "w") as zout:
            for zi in zin.infolist():
                if zi.filename in lock_full_targets:
                    raw = note3_lock_webp
                    replaced_full += 1
                elif zi.filename in lock_thumb_targets:
                    raw = note3_lock_thumb
                    replaced_thumb += 1
                else:
                    raw = zin.read(zi.filename)
                nzi = zipfile.ZipInfo(filename=zi.filename, date_time=zi.date_time)
                nzi.compress_type = zi.compress_type
                nzi.external_attr = zi.external_attr
                if zi.compress_type == zipfile.ZIP_STORED:
                    data_off = zout.fp.tell() + 30 + len(zi.filename.encode("utf-8"))
                    pad = (4 - (data_off % 4)) % 4
                    if pad:
                        nzi.extra = b"\x00" * pad
                zout.writestr(nzi, raw)
        assert replaced_full == 4 and replaced_thumb == 4, f"SystemUI lockscreen targets mismatch: full={replaced_full} thumb={replaced_thumb}"
        with zipfile.ZipFile(sui_patched, "r") as zchk:
            assert zchk.testzip() is None, "Patched SystemUI.apk ZIP integrity check failed"
        add_cmds.extend([
            "rm /system/priv-app/SystemUI/SystemUI.apk",
            f"write {sui_patched} /system/priv-app/SystemUI/SystemUI.apk",
            "sif /system/priv-app/SystemUI/SystemUI.apk mode 0100644",
            "sif /system/priv-app/SystemUI/SystemUI.apk uid 0",
            "sif /system/priv-app/SystemUI/SystemUI.apk gid 0",
        ])
        print("Patched SystemUI.apk (replaced S5 crystal lockscreen defaults with Note 3 Oil Painting)", flush=True)

        # Rename Gallery wallpaper folder in /system/bin/s5port_wallpapers.sh from Polish "Tapety S5" -> "Note 3 Wallpapers"
        wpsh_local = os.path.join(WORK, "s5port_wallpapers.sh")
        subprocess.run(["debugfs", "-R", f"dump /system/bin/s5port_wallpapers.sh {wpsh_local}", S5_IMG], check=True)
        with open(wpsh_local, "r", encoding="utf-8") as f:
            wpsh = f.read()
        wpsh = wpsh.replace("Tapety S5", "Note 3 Wallpapers")
        with open(wpsh_local, "w", encoding="utf-8") as f:
            f.write(wpsh)
        add_cmds.extend([
            "rm /system/bin/s5port_wallpapers.sh",
            f"write {wpsh_local} /system/bin/s5port_wallpapers.sh",
            "sif /system/bin/s5port_wallpapers.sh mode 0100755",
            "sif /system/bin/s5port_wallpapers.sh uid 0",
            "sif /system/bin/s5port_wallpapers.sh gid 0",
        ])
        print("Updated /system/bin/s5port_wallpapers.sh (Gallery folder -> Note 3 Wallpapers)", flush=True)

    print(f"Applying {len(add_cmds)} debugfs write commands...", flush=True)
    res = debugfs_batch(out_sys, add_cmds, write=True)
    assert res.returncode == 0, f"debugfs write failed: {res.stderr}"
    err_lines = [l for l in res.stderr.splitlines() if l.strip() and not l.startswith("debugfs ")]
    if err_lines:
        print(f"  [debugfs notices] {len(err_lines)} lines (first 10):", flush=True)
        for el in err_lines[:10]:
            print(f"    {el}", flush=True)

    bakasu_apk = resolve_bakasu_apk()
    if bakasu_apk:
        install_bakasu_system_app(out_sys, bakasu_apk)

    finalize_system_ext4(out_sys)
    return out_sys


def resolve_bakasu_apk():
    if BAKASU_APK:
        return BAKASU_APK
    cand = os.path.join(WORK, "BakaSU.apk")
    return cand if os.path.exists(cand) else None


def install_bakasu_system_app(out_sys, bakasu_apk):
    """Install signed BakaSU APK and executable ARM32 native libs under /system/app/BakaSU."""
    assert os.path.exists(bakasu_apk), f"Missing BakaSU APK: {bakasu_apk}"
    print(f"\n=== Installing BakaSU system app from {bakasu_apk} ===", flush=True)
    lib_stage = os.path.join(OUT_DIR, "_bakasu_lib_stage")
    if os.path.exists(lib_stage):
        shutil.rmtree(lib_stage)
    os.makedirs(lib_stage, exist_ok=True)
    extracted = []
    try:
        with zipfile.ZipFile(bakasu_apk, "r") as zf:
            for info in zf.infolist():
                if info.filename.startswith("lib/armeabi-v7a/") and info.filename.endswith(".so"):
                    so_name = os.path.basename(info.filename)
                    dst = os.path.join(lib_stage, so_name)
                    with zf.open(info) as src, open(dst, "wb") as out_f:
                        shutil.copyfileobj(src, out_f)
                    extracted.append((so_name, dst))
        so_names = {n for n, _ in extracted}
        assert {"libkernelsu.so", "libksud.so"}.issubset(so_names), f"Incomplete APK native libs: {so_names}"

        cmds = debugfs_rm_rf(out_sys, "/system/app/BakaSU")
        cmds.extend([
            "mkdir /system/app/BakaSU",
            "sif /system/app/BakaSU mode 040755",
            "sif /system/app/BakaSU uid 0",
            "sif /system/app/BakaSU gid 0",
            f"write {bakasu_apk} /system/app/BakaSU/BakaSU.apk",
            "sif /system/app/BakaSU/BakaSU.apk mode 0100644",
            "sif /system/app/BakaSU/BakaSU.apk uid 0",
            "sif /system/app/BakaSU/BakaSU.apk gid 0",
            "mkdir /system/app/BakaSU/lib",
            "sif /system/app/BakaSU/lib mode 040755",
            "sif /system/app/BakaSU/lib uid 0",
            "sif /system/app/BakaSU/lib gid 0",
            "mkdir /system/app/BakaSU/lib/arm",
            "sif /system/app/BakaSU/lib/arm mode 040755",
            "sif /system/app/BakaSU/lib/arm uid 0",
            "sif /system/app/BakaSU/lib/arm gid 0",
        ])
        for so_name, dst in sorted(extracted):
            cmds.extend([
                f"write {dst} /system/app/BakaSU/lib/arm/{so_name}",
                f"sif /system/app/BakaSU/lib/arm/{so_name} mode 0100755",
                f"sif /system/app/BakaSU/lib/arm/{so_name} uid 0",
                f"sif /system/app/BakaSU/lib/arm/{so_name} gid 0",
            ])
        res = debugfs_batch(out_sys, cmds, write=True)
        assert res.returncode == 0, f"debugfs write failed installing BakaSU: {res.stderr}"
    finally:
        if os.path.exists(lib_stage):
            shutil.rmtree(lib_stage)

    ls_app = subprocess.run(["debugfs", "-R", "ls -l /system/app/BakaSU", out_sys], capture_output=True, text=True, check=True)
    ls_lib = subprocess.run(["debugfs", "-R", "ls -l /system/app/BakaSU/lib/arm", out_sys], capture_output=True, text=True, check=True)
    assert "BakaSU.apk" in ls_app.stdout, "Missing /system/app/BakaSU/BakaSU.apk after write"
    assert "libkernelsu.so" in ls_lib.stdout and "libksud.so" in ls_lib.stdout, "Missing BakaSU ARM libs after write"
    print(f"Installed /system/app/BakaSU/BakaSU.apk + {len(extracted)} ARM native libs (lib/arm/* mode 0755)", flush=True)


def finalize_system_ext4(out_sys):
    print("\n=== Step 5: Checking and shrinking ext4 image cleanly ===", flush=True)
    run(["e2fsck", "-f", "-y", out_sys], check=False)
    p_out = subprocess.run(["resize2fs", "-P", out_sys], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, check=True)
    m_min = re.search(r"Estimated minimum size of the filesystem:\s*(\d+)", p_out.stdout + "\n" + p_out.stderr)
    min_blocks = int(m_min.group(1)) if m_min else int(p_out.stdout.strip().split(":")[-1].strip())
    # Add 64 MiB (16384 blocks) headroom, capped at TARGET_BLOCKS (2300 MiB)
    target = min(min_blocks + 16384, TARGET_BLOCKS)
    # Round up to multiple of 256 blocks (1 MiB)
    target = ((target + 255) // 256) * 256
    target = min(target, TARGET_BLOCKS)
    print(f"Minimum blocks: {min_blocks}, resizing to {target} blocks ({target * 4096 / (1024*1024):.1f} MiB)", flush=True)
    run(["resize2fs", out_sys, str(target)])
    run(["e2fsck", "-f", "-y", out_sys], check=False)
    sz = os.path.getsize(out_sys)
    print(f"Final system.img size: {sz} bytes ({sz / (1024*1024):.2f} MiB)", flush=True)
    assert sz <= 2415919104, f"system.img too large: {sz}"


def md5_file(path):
    h = hashlib.md5()
    with open(path, "rb") as f:
        while True:
            chunk = f.read(1024 * 1024)
            if not chunk:
                break
            h.update(chunk)
    return h.hexdigest()


def package_zip(out_boot, out_sys, kernel_label=None):
    print("\n=== Step 6: Computing MD5s and compressing system.img.gz ===", flush=True)
    boot_size = os.path.getsize(out_boot)
    boot_md5 = md5_file(out_boot)
    sys_size = os.path.getsize(out_sys)
    sys_md5 = md5_file(out_sys)
    sys_mib = sys_size // (1024 * 1024)

    sys_gz = os.path.join(OUT_DIR, "system.img.gz")
    gz_bin = shutil.which("pigz") or "gzip"
    with open(sys_gz, "wb") as gz_out:
        subprocess.run([gz_bin, "-c", "-1", out_sys], stdout=gz_out, check=True)
    print(f"Compressed system.img.gz via {os.path.basename(gz_bin)}: {os.path.getsize(sys_gz) / (1024*1024):.1f} MiB", flush=True)

    zip_stage = os.path.join(WORK, "zip_stage")
    if os.path.exists(zip_stage):
        shutil.rmtree(zip_stage)
    os.makedirs(os.path.join(zip_stage, "META-INF/com/google/android"), exist_ok=True)

    shutil.copy2(out_boot, os.path.join(zip_stage, "boot.img"))
    shutil.copy2(sys_gz, os.path.join(zip_stage, "system.img.gz"))

    with open(os.path.join(zip_stage, "hlteport.md5"), "w") as f:
        f.write(f"BOOT_MD5={boot_md5}\n")
        f.write(f"BOOT_SIZE={boot_size}\n")
        f.write(f"SYS_MD5={sys_md5}\n")
        f.write(f"SYS_SIZE={sys_size}\n")
        f.write(f"SYS_MIB={sys_mib}\n")

    with open(os.path.join(zip_stage, "META-INF/com/google/android/updater-script"), "w") as f:
        f.write("# dummy (installer is update-binary)\n")

    kernel_ui_line = f'ui_print "   Kernel: {kernel_label}"\n' if kernel_label else ""
    update_binary = f"""#!/sbin/sh
# TWRP installer: One UI 2.0 (Android 10) for Galaxy Note 3 SM-N9005 (hlte).
# Based on LineageOS 17.1 hlte kernel/vendor + 32-bit One UI 2.0 system.
OUTFD=$2
ZIP=$3
ui_print() {{ echo "ui_print $1" > /proc/self/fd/$OUTFD; echo "ui_print" > /proc/self/fd/$OUTFD; }}
abort() {{ ui_print " "; ui_print "ERROR: $1"; exit 1; }}
md5of() {{ head -c "$2" "$1" | md5sum | cut -d' ' -f1; }}

ui_print "=========================================="
ui_print " One UI 2.0 for Galaxy Note 3 (SM-N9005)"
ui_print "              {ROM_VERSION}"
{kernel_ui_line}ui_print "=========================================="

BL=$(getprop ro.boot.bootloader)
DEV=$(getprop ro.product.device)
case "$BL" in
  N9005*) ui_print "Device: SM-N9005 (bootloader $BL)";;
  *)
    case "$DEV" in
      hlte|hltexx) ui_print "Device: $DEV (bootloader $BL)";;
      *) abort "Unsupported device (bootloader='$BL', device='$DEV'). SM-N9005 (hlte) only. Nothing was written.";;
    esac
    ;;
esac

B=/dev/block/platform/msm_sdcc.1/by-name
SYS=$B/system; BOOT=$B/boot
[ -b "$SYS" ] && [ -b "$BOOT" ] || abort "system/boot partition not found. Nothing was written."

TMP=/tmp/hlteport; rm -rf $TMP; mkdir -p $TMP
unzip -o -q "$ZIP" hlteport.md5 -d $TMP || abort "corrupted ZIP (hlteport.md5 missing). Nothing was written."
. $TMP/hlteport.md5

# Compare in MiB to avoid 32-bit signed integer overflow (>2147483647 bytes)
PART_BYTES=$(blockdev --getsize64 $SYS)
PART_MIB=$(awk "BEGIN {{ printf \\"%d\\", $PART_BYTES / 1048576 }}")
ui_print "System partition: ${{PART_MIB}} MiB (ROM needs ${{SYS_MIB}} MiB)"
[ "$PART_MIB" -ge "$SYS_MIB" ] || abort "system partition too small (${{PART_MIB}} MiB < ${{SYS_MIB}} MiB). Nothing was written."

umount /system 2>/dev/null; umount /system_root 2>/dev/null; umount /vendor 2>/dev/null

ui_print "1/2 Writing boot..."
unzip -p "$ZIP" boot.img | dd of=$BOOT bs=4096 2>/dev/null; sync
[ "$(md5of $BOOT $BOOT_SIZE)" = "$BOOT_MD5" ] || abort "boot partition md5 mismatch - do NOT reboot, flash the ZIP again"
ui_print "    boot OK"

ui_print "2/2 Writing system (${{SYS_MIB}} MiB, a few minutes)..."
unzip -p "$ZIP" system.img.gz | gunzip -c | dd of=$SYS bs=4194304 2>/dev/null; sync
ui_print "    verifying md5..."
[ "$(md5of $SYS $SYS_SIZE)" = "$SYS_MD5" ] || abort "system partition md5 mismatch - do NOT reboot, flash the ZIP again"
ui_print "    system OK"

rm -rf $TMP
ui_print " "
ui_print "Done!"
ui_print "First install: Wipe -> Format Data (yes) is required."
ui_print "First boot takes 3-5 minutes."
exit 0
"""
    ub_path = os.path.join(zip_stage, "META-INF/com/google/android/update-binary")
    with open(ub_path, "w") as f:
        f.write(update_binary)
    os.chmod(ub_path, 0o755)

    print(f"\n=== Step 7: Creating {FINAL_ZIP} ===", flush=True)
    os.makedirs(os.path.dirname(FINAL_ZIP), exist_ok=True)
    if os.path.exists(FINAL_ZIP):
        os.remove(FINAL_ZIP)
    # Use -0 (store) since system.img.gz is already gzip-compressed (fast & TWRP-friendly)
    subprocess.run(["zip", "-0", "-r", FINAL_ZIP, "."], cwd=zip_stage, check=True)
    print(f"SUCCESS! Created {FINAL_ZIP} ({os.path.getsize(FINAL_ZIP) / (1024*1024):.1f} MiB)", flush=True)


HLTE_TWEAKS_RC_CONTENT = (
    "# Note 3 (hlte / MSM8974) early RGB LED permissions & Nyx-hlte balanced battery tweaks\n"
    "# Preserves mpdecision CPU core hotplugging (sleep) and 27 MHz Adreno Idler GPU idle\n"
    "on post-fs\n"
    "    # Writable tmpfs on /debug_ramdisk (before post-fs-data) for BakaSU Magic Mount metamodules\n"
    "    mount tmpfs tmpfs /debug_ramdisk mode=0755,uid=0,gid=0\n"
    "\n"
    "on post-fs-data\n"
    "    # Ensure RGB LED sysfs nodes are writable by system BEFORE class hal starts ISehLight@3.0\n"
    "    chown system system /sys/class/sec/led/led_r\n"
    "    chown system system /sys/class/sec/led/led_g\n"
    "    chown system system /sys/class/sec/led/led_b\n"
    "    chown system system /sys/class/sec/led/led_pattern\n"
    "    chown system system /sys/class/sec/led/led_blink\n"
    "    chown system system /sys/class/sec/led/led_lowpower\n"
    "    chmod 0664 /sys/class/sec/led/led_r\n"
    "    chmod 0664 /sys/class/sec/led/led_g\n"
    "    chmod 0664 /sys/class/sec/led/led_b\n"
    "    chmod 0664 /sys/class/sec/led/led_pattern\n"
    "    chmod 0664 /sys/class/sec/led/led_blink\n"
    "    chmod 0664 /sys/class/sec/led/led_lowpower\n"
    "    # Live config directory watched via inotify by /system/bin/s5port_keylight\n"
    "    mkdir /data/misc/hlte_buttons 0777 root root\n"
    "    chmod 0777 /data/misc/hlte_buttons\n"
    "\n"
    "on boot\n"
    "    # Clear any bootloader/kernel blue breathing boot LED cleanly\n"
    "    write /sys/class/sec/led/led_pattern 0\n"
    "\n"
    "on property:sys.boot_completed=1\n"
    "    # Interactive CPU governor: cool & battery-efficient profile idling at 300 MHz\n"
    "    write /sys/devices/system/cpu/cpu0/cpufreq/scaling_governor \"interactive\"\n"
    "    write /sys/devices/system/cpu/cpu1/cpufreq/scaling_governor \"interactive\"\n"
    "    write /sys/devices/system/cpu/cpu2/cpufreq/scaling_governor \"interactive\"\n"
    "    write /sys/devices/system/cpu/cpu3/cpufreq/scaling_governor \"interactive\"\n"
    "    write /sys/devices/system/cpu/cpufreq/interactive/go_hispeed_load 95\n"
    "    write /sys/devices/system/cpu/cpufreq/interactive/hispeed_freq 960000\n"
    "    write /sys/devices/system/cpu/cpufreq/interactive/target_loads \"85 960000:88 1190400:90 1497600:94 1728000:96 1958400:98\"\n"
    "    write /sys/devices/system/cpu/cpufreq/interactive/above_hispeed_delay \"20000 1190400:60000 1728000:74000 1958400:82000 2265600:120000\"\n"
    "    write /sys/devices/system/cpu/cpufreq/interactive/min_sample_time 40000\n"
    "    write /sys/devices/system/cpu/cpufreq/interactive/timer_rate 50000\n"
    "    write /sys/devices/system/cpu/cpufreq/interactive/timer_slack 120000\n"
    "    write /sys/devices/system/cpu/cpufreq/interactive/io_is_busy 0\n"
    "    write /sys/module/cpu_boost/parameters/boost_ms 0\n"
    "    write /sys/module/cpu_boost/parameters/sync_threshold 960000\n"
    "    write /sys/module/cpu_boost/parameters/input_boost_freq 960000\n"
    "    write /sys/module/cpu_boost/parameters/input_boost_ms 30\n"
    "\n"
    "    # Adreno Idler: drop Adreno 330 to 27 MHz during sustained light UI/idle\n"
    "    write /sys/module/governor_msm_adreno_tz/parameters/adreno_idler_active 1\n"
    "    write /sys/module/governor_msm_adreno_tz/parameters/adreno_idler_downdifferential 20\n"
    "    write /sys/module/governor_msm_adreno_tz/parameters/adreno_idler_idlewait 20\n"
    "    write /sys/module/governor_msm_adreno_tz/parameters/adreno_idler_idleworkload 5000\n"
    "\n"
    "    # VM, 1 GB ZRAM, and reduced writeback wakeups (laptop_mode + 30s dirty flush)\n"
    "    swapon_all /vendor/etc/fstab.qcom\n"
    "    write /proc/sys/vm/swappiness 100\n"
    "    write /proc/sys/vm/page-cluster 0\n"
    "    write /proc/sys/vm/vfs_cache_pressure 80\n"
    "    write /proc/sys/vm/dirty_background_ratio 5\n"
    "    write /proc/sys/vm/dirty_ratio 15\n"
    "    write /proc/sys/vm/dirty_writeback_centisecs 3000\n"
    "    write /proc/sys/vm/dirty_expire_centisecs 1000\n"
    "    write /proc/sys/vm/laptop_mode 2\n"
    "    write /proc/sys/vm/stat_interval 10\n"
    "\n"
    "    # eMMC & microSD storage I/O tuning (ROW scheduler + low overhead)\n"
    "    write /sys/block/mmcblk0/queue/scheduler row\n"
    "    write /sys/block/mmcblk0/queue/read_ahead_kb 512\n"
    "    write /sys/block/mmcblk0/queue/add_random 0\n"
    "    write /sys/block/mmcblk0/queue/iostats 0\n"
    "    write /sys/block/mmcblk1/queue/scheduler row\n"
    "    write /sys/block/mmcblk1/queue/read_ahead_kb 1024\n"
    "    write /sys/block/mmcblk1/queue/add_random 0\n"
    "    write /sys/block/mmcblk1/queue/iostats 0\n"
    "\n"
    "    # TCP congestion (Westwood+ for wireless links) & responsiveness\n"
    "    write /proc/sys/net/ipv4/tcp_congestion_control westwood\n"
    "    write /proc/sys/net/ipv4/tcp_fastopen 3\n"
    "    write /proc/sys/net/ipv4/tcp_ecn 1\n"
    "\n"
    "on property:init.svc.mpdecision=running\n"
    "    # Re-apply interactive & cpu_boost profile after mpdecision brings hotplug up\n"
    "    write /sys/devices/system/cpu/cpufreq/interactive/go_hispeed_load 95\n"
    "    write /sys/devices/system/cpu/cpufreq/interactive/hispeed_freq 960000\n"
    "    write /sys/devices/system/cpu/cpufreq/interactive/target_loads \"85 960000:88 1190400:90 1497600:94 1728000:96 1958400:98\"\n"
    "    write /sys/devices/system/cpu/cpufreq/interactive/above_hispeed_delay \"20000 1190400:60000 1728000:74000 1958400:82000 2265600:120000\"\n"
    "    write /sys/devices/system/cpu/cpufreq/interactive/min_sample_time 40000\n"
    "    write /sys/devices/system/cpu/cpufreq/interactive/timer_rate 50000\n"
    "    write /sys/devices/system/cpu/cpufreq/interactive/timer_slack 120000\n"
    "    write /sys/devices/system/cpu/cpufreq/interactive/io_is_busy 0\n"
    "    write /sys/module/cpu_boost/parameters/boost_ms 0\n"
    "    write /sys/module/cpu_boost/parameters/sync_threshold 960000\n"
    "    write /sys/module/cpu_boost/parameters/input_boost_freq 960000\n"
    "    write /sys/module/cpu_boost/parameters/input_boost_ms 30\n"
)

HLTE_POWER_INIT_SH = (
    "# BEGIN_HLTE_POWER_TWEAKS\n"
    'if [ "$(getprop persist.hlte.wifi_sleep_fix)" != "3" ]; then\n'
    "    if settings put global wifi_sleep_policy 2 && \\\n"
    "       settings put global wifi_suspend_optimizations_enabled 1 && \\\n"
    "       settings put secure wifi_adps_enable 0 && \\\n"
    "       settings put global sem_auto_wifi_control_enabled 0 && \\\n"
    "       settings put global wifi_scan_always_enabled 0 && \\\n"
    "       settings put global ble_scan_always_enabled 0 && \\\n"
    "       settings put system nearby_scanning_enabled 0; then\n"
    "        setprop persist.hlte.wifi_sleep_fix 3\n"
    "    fi\n"
    "fi\n"
    'if [ "$(getprop persist.hlte.doze_tune)" != "1" ]; then\n'
    '    if settings put global device_idle_constants "light_after_inactive_to=120000,light_pre_idle_to=180000,light_idle_to=300000,light_max_idle_to=900000,inactive_to=300000,sensing_to=60000,locating_to=15000,motion_inactive_to=180000,idle_after_inactive_to=180000,quick_doze_delay_to=60000"; then\n'
    "        setprop persist.hlte.doze_tune 1\n"
    "    fi\n"
    "fi\n"
    "# END_HLTE_POWER_TWEAKS\n"
)


def write_hlte_tweaks_rc(dst_path):
    """Write balanced /system/etc/init/hlte-tweaks.rc with LF line endings."""
    with open(dst_path, "w", encoding="utf-8", newline="\n") as f:
        f.write(HLTE_TWEAKS_RC_CONTENT)
    return dst_path


def patch_spen_init_power_text(txt):
    """Upgrade Wi-Fi suspend/scan & Doze power settings inside hlte_spen_init.sh."""
    marked = re.compile(r"# BEGIN_HLTE_POWER_TWEAKS\n.*?# END_HLTE_POWER_TWEAKS\n", re.S)
    if marked.search(txt):
        new_txt, n = marked.subn(HLTE_POWER_INIT_SH, txt, count=1)
        assert n == 1
        return new_txt
    old_v1 = (
        'if [ "$(getprop persist.hlte.wifi_sleep_fix)" != "1" ]; then\n'
        "    if settings put global wifi_sleep_policy 2 && \\\n"
        "       settings put global wifi_suspend_optimizations_enabled 0 && \\\n"
        "       settings put secure wifi_adps_enable 0 && \\\n"
        "       settings put global sem_auto_wifi_control_enabled 0; then\n"
        "        setprop persist.hlte.wifi_sleep_fix 1\n"
        "    fi\n"
        "fi\n"
    )
    assert old_v1 in txt, "Expected v1 wifi_sleep_fix block in hlte_spen_init.sh"
    return txt.replace(old_v1, HLTE_POWER_INIT_SH, 1)


def patch_init_qcom_rc_power_text(iq_txt):
    """Align vendor init.qcom.rc interactive and cpu_boost defaults with Nyx-hlte battery profile."""
    old_inter = (
        '    write /sys/devices/system/cpu/cpufreq/interactive/above_hispeed_delay "19000 1400000:39000 1700000:19000"\n'
        "    write /sys/devices/system/cpu/cpufreq/interactive/go_hispeed_load 99\n"
        '    write /sys/devices/system/cpu/cpufreq/interactive/target_loads "85 1500000:90 1800000:70"\n'
        "    write /sys/devices/system/cpu/cpufreq/interactive/min_sample_time 39000\n"
        "    write /sys/devices/system/cpu/cpufreq/interactive/timer_rate 20000\n"
        "    write /sys/devices/system/cpu/cpufreq/interactive/timer_slack 30000\n"
        "    write /sys/devices/system/cpu/cpufreq/interactive/hispeed_freq 1190400\n"
        "    write /sys/devices/system/cpu/cpufreq/interactive/io_is_busy 1\n"
    )
    new_inter = (
        '    write /sys/devices/system/cpu/cpufreq/interactive/above_hispeed_delay "20000 1190400:60000 1728000:74000 1958400:82000 2265600:120000"\n'
        "    write /sys/devices/system/cpu/cpufreq/interactive/go_hispeed_load 95\n"
        '    write /sys/devices/system/cpu/cpufreq/interactive/target_loads "85 960000:88 1190400:90 1497600:94 1728000:96 1958400:98"\n'
        "    write /sys/devices/system/cpu/cpufreq/interactive/min_sample_time 40000\n"
        "    write /sys/devices/system/cpu/cpufreq/interactive/timer_rate 50000\n"
        "    write /sys/devices/system/cpu/cpufreq/interactive/timer_slack 120000\n"
        "    write /sys/devices/system/cpu/cpufreq/interactive/hispeed_freq 960000\n"
        "    write /sys/devices/system/cpu/cpufreq/interactive/io_is_busy 0\n"
    )
    old_boost = (
        "    # Configure the cpu-boost module\n"
        "    write /sys/module/cpu_boost/parameters/boost_ms 10\n"
        "    write /sys/module/cpu_boost/parameters/sync_threshold 1728000\n"
        "    write /sys/module/cpu_boost/parameters/input_boost_freq 1497600\n"
        "    write /sys/module/cpu_boost/parameters/input_boost_ms 40\n"
    )
    new_boost = (
        "    # Configure the cpu-boost module\n"
        "    write /sys/module/cpu_boost/parameters/boost_ms 0\n"
        "    write /sys/module/cpu_boost/parameters/sync_threshold 960000\n"
        "    write /sys/module/cpu_boost/parameters/input_boost_freq 960000\n"
        "    write /sys/module/cpu_boost/parameters/input_boost_ms 30\n"
    )
    if new_inter not in iq_txt:
        assert old_inter in iq_txt, "Missing expected interactive block in init.qcom.rc"
        iq_txt = iq_txt.replace(old_inter, new_inter, 1)
    if new_boost not in iq_txt:
        assert old_boost in iq_txt, "Missing expected cpu_boost block in init.qcom.rc"
        iq_txt = iq_txt.replace(old_boost, new_boost, 1)
    return iq_txt


def upsert_build_props(lines, props):
    """Update existing prop lines in place or append missing key=val entries cleanly."""
    seen = set()
    out = []
    for line in lines:
        matched_key = None
        for key in props:
            if line.startswith(f"{key}="):
                matched_key = key
                break
        if matched_key is not None:
            if matched_key not in seen:
                out.append(f"{matched_key}={props[matched_key]}\n")
                seen.add(matched_key)
        else:
            out.append(line)
    for key, val in props.items():
        if key not in seen:
            out.append(f"{key}={val}\n")
    return out


def remove_build_props(lines, keys):
    """Remove any property lines whose key matches keys."""
    prefixes = tuple(f"{k}=" for k in keys)
    return [line for line in lines if not line.startswith(prefixes)]


# Native Knox 0x0 / Samsung app compatibility props (matches KnoxPatch + Enhancer without LSPosed)
SYSTEM_KNOX_SPOOF_PROPS = {
    "ro.config.tima": "0",
    "ro.config.kap": "false",
    "ro.warranty_bit": "0",
    "ro.build.keys": "release-keys",
    "ro.build.official.release": "false",
    "wlan.wfd.hdcp": "disable",
}
SYSTEM_KNOX_REMOVE_PROPS = ("ro.config.iccc_version",)
VENDOR_KNOX_SPOOF_PROPS = {
    "ro.vendor.build.tags": "release-keys",
    "ro.vendor.build.type": "user",
    "ro.vendor.build.version.incremental": "J400FXXU9CVF1",
}

SEC_TOUCHKEY_KL_CONTENT = (
    "# Note 3 (hlte) capacitive touchkeys: scancode 139 Menu -> APP_SWITCH (Recents) + VIRTUAL haptic feedback\n"
    "key 158   BACK          VIRTUAL\n"
    "key 254   APP_SWITCH    VIRTUAL\n"
    "key 139   APP_SWITCH    VIRTUAL\n"
)

THERMAL_ENGINE_8974_CONF = (
    "sampling         5000\n\n"
    "[SS-CPU0]\n"
    "algo_type        ss\n"
    "sampling         250\n"
    "sensor           cpu0\n"
    "device           cpu\n"
    "set_point        68000\n"
    "set_point_clr    58000\n"
    "override         15000\n\n"
    "[SS-CPU1]\n"
    "algo_type        ss\n"
    "sampling         250\n"
    "sensor           cpu1\n"
    "device           cpu\n"
    "set_point        68000\n"
    "set_point_clr    58000\n"
    "override         15000\n\n"
    "[SS-CPU2]\n"
    "algo_type        ss\n"
    "sampling         250\n"
    "sensor           cpu2\n"
    "device           cpu\n"
    "set_point        68000\n"
    "set_point_clr    58000\n"
    "override         15000\n\n"
    "[SS-CPU3]\n"
    "algo_type        ss\n"
    "sampling         250\n"
    "sensor           cpu3\n"
    "device           cpu\n"
    "set_point        68000\n"
    "set_point_clr    58000\n"
    "override         15000\n\n"
    "[SS-GPU]\n"
    "algo_type        ss\n"
    "sampling         250\n"
    "sensor           tsens_tz_sensor10\n"
    "device           gpu\n"
    "set_point        75000\n"
    "set_point_clr    55000\n"
    "override         15000\n\n"
    "[SS-POPMEM]\n"
    "algo_type        ss\n"
    "sampling         250\n"
    "sensor           pop_mem\n"
    "device           cpu\n"
    "set_point        70000\n"
    "set_point_clr    55000\n"
    "override         15000\n"
    "time_constant    16\n\n"
    "[CPU0_MONITOR]\n"
    "algo_type        monitor\n"
    "sensor           cpu0\n"
    "sampling         65\n"
    "thresholds       115000\n"
    "thresholds_clr   110000\n"
    "actions          shutdown\n"
    "action_info      0\n\n"
    "[CPU1_MONITOR]\n"
    "algo_type        monitor\n"
    "sensor           cpu1\n"
    "sampling         65\n"
    "thresholds       115000\n"
    "thresholds_clr   110000\n"
    "actions          shutdown\n"
    "action_info      0\n\n"
    "[CPU2_MONITOR]\n"
    "algo_type        monitor\n"
    "sensor           cpu2\n"
    "sampling         65\n"
    "thresholds       115000\n"
    "thresholds_clr   110000\n"
    "actions          shutdown\n"
    "action_info      0\n\n"
    "[CPU3_MONITOR]\n"
    "algo_type        monitor\n"
    "sensor           cpu3\n"
    "sampling         65\n"
    "thresholds       115000\n"
    "thresholds_clr   110000\n"
    "actions          shutdown\n"
    "action_info      0\n"
)


def write_sec_touchkey_kl(dst_path):
    """Write Note 3 capacitive touchkey layout (scancode 139 -> APP_SWITCH VIRTUAL)."""
    with open(dst_path, "w", encoding="utf-8", newline="\n") as f:
        f.write(SEC_TOUCHKEY_KL_CONTENT)
    return dst_path


def write_thermal_engine_conf(dst_path):
    """Write smooth SS MSM8974 thermal-engine-8974.conf with LF line endings."""
    with open(dst_path, "w", encoding="utf-8", newline="\n") as f:
        f.write(THERMAL_ENGINE_8974_CONF)
    return dst_path


def patch_audio_policy_sec_xml(xml_txt):
    """Idempotently remove broken deep_buffer output and routes from audio_policy_configuration_sec.xml."""
    patched = re.sub(
        r'\s*<mixPort\s+name="deep_buffer"[^>]*>.*?</mixPort>',
        "",
        xml_txt,
        flags=re.S,
    )

    def _strip_deep_buffer(match):
        items = [s.strip() for s in match.group(1).split(",") if s.strip() and s.strip() != "deep_buffer"]
        return f'sources="{",".join(items)}"'

    patched = re.sub(r'sources="([^"]*)"', _strip_deep_buffer, patched)
    assert "deep_buffer" not in patched, "deep_buffer still present in audio_policy_configuration_sec.xml"
    assert 'name="primary output"' in patched, "primary output missing in audio_policy_configuration_sec.xml"
    ET.fromstring(patched)
    return patched


def patch_s5port_rng_bytes(raw_elf):
    """Idempotently patch /system/bin/s5port_rng entropy_loop to eliminate 180s 80%-CPU spin & audit flood."""
    buf = bytearray(raw_elf)
    patches = [
        # 0x10634: bne 0x1065c (drain /dev/urandom when uptime<=179) -> nop
        ("rng_no_urandom_drain", 0x0634, bytes.fromhex("0800001a"), bytes.fromhex("0000a0e1")),
        # 0x1063c: ble 0x1066c (skip entropy_avail>1024 sleep(2) for 180s) -> nop
        ("rng_allow_sleep2", 0x063C, bytes.fromhex("0a0000da"), bytes.fromhex("0000a0e1")),
        # 0x106d0: bgt 0x10758 (skip usleep(200ms) after RNDADDENTROPY for 180s) -> b 0x10758
        ("rng_always_usleep", 0x06D0, bytes.fromhex("200000ca"), bytes.fromhex("200000ea")),
        # 0x10780: entropy threshold literal 3000 (0x0bb8) -> 1024 (0x0400)
        ("rng_thresh_1024", 0x0780, bytes.fromhex("b80b0000"), bytes.fromhex("00040000")),
    ]
    for name, off, orig, patched in patches:
        cur = bytes(buf[off : off + 4])
        if cur == patched:
            continue
        assert cur == orig, f"s5port_rng {name} mismatch at 0x{off:x}: got {cur.hex()}, expected {orig.hex()}"
        buf[off : off + 4] = patched
    return bytes(buf)


def _dex_u16s(*words):
    return struct.pack("<" + "H" * len(words), *words)


def patch_wifi_service_dex(raw_dex):
    """Idempotently patch One UI 2.0 wifi-service.jar classes.dex for hlte Wi-Fi & Mobile Hotspot."""
    dex = bytearray(raw_dex)

    def apply_exact(name, off, orig, patched):
        cur = bytes(dex[off : off + len(orig)])
        if cur == patched:
            return
        assert cur == orig, f"wifi-service {name} mismatch at 0x{off:x}: got {cur.hex()}, expected {orig.hex()}"
        dex[off : off + len(patched)] = patched

    # 1. ClientModeImpl.<init> (+0x98c): move-result v0 (0a00) -> const/4 v0, 0 (1200)
    #    Disables unsupported connected MAC randomization on legacy Broadcom bcmdhd HAL.
    apply_exact("w1", 0x15E034 + 16 + 0x98C, bytes.fromhex("0a005c10900c"), bytes.fromhex("12005c10900c"))
    # 2. ClientModeImpl.getFactoryMacAddress (+0x22): if-nez v1, +0xb (39010b00) -> nop; nop
    #    Fixes Wi-Fi MAC address reporting in About phone.
    apply_exact("w2", 0x15BCB8 + 16 + 0x22, bytes.fromhex("39010b00"), bytes.fromhex("00000000"))

    # 3. HostapdHal.initHostapdService (+u16 0x002c):
    #    Tolerate null mISehHostapd (LineageOS hostapd only exports AOSP @1.1::IHostapd).
    apply_exact(
        "h1_initHostapdService",
        0x16F9E4 + 16 + 0x58,
        _dex_u16s(0x0239, 0x000D),  # if-nez v2, ->+0x0039
        _dex_u16s(0x0D28, 0x0000),  # goto ->+0x0039; nop
    )

    # 4. HostapdHal.addAccessPoint (+u16 0x0173):
    #    Skip ISehHostapd-only whitelist upload (mISehHostapd is null on AOSP hostapd).
    apply_exact(
        "h2_skipWhitelist",
        0x16F370 + 16 + 0x0173 * 2,
        _dex_u16s(0x0174, 0x2AA3, 0x0010),  # invoke-virtual/range {v16}, readWhiteListFileToSendHostapd()
        _dex_u16s(0x0000, 0x0000, 0x0000),  # nop; nop; nop
    )

    # 5. HostapdHal.addAccessPoint (+u16 0x0190..+0x01e9, 90 u16s inside TRY[3]):
    #    - Replace channel=0 (UI "Auto") with a fixed non-ACS channel (ch 6 on 2.4GHz, ch 36 on 5GHz)
    #      so hostapd does not invoke ACS on Linux 3.4 bcmdhd (which lacks nl80211 dump_survey).
    #    - Use standard AOSP IHostapd@1.1::addAccessPoint_1_1 (retry once on FAILURE_IFACE_EXISTS=4).
    #    - Register standard AOSP IHostapdCallback@1.1 (HostapdHal$HostapdCallback).
    h3_off = 0x16F370 + 16 + 0x0190 * 2
    h3_len_u16 = 0x01EA - 0x0190
    h3_words = [
        0x6D54, 0x03C5,          # +0x0190: iget-object v13, v6, IfaceParams->channelParams
        0xDE52, 0x03BE,          # +0x0192: iget v14, v13, ChannelParams->channel
        0x0E39, 0x000B,          # +0x0194: if-nez v14, ->+0x019f
        0xDF52, 0x03BD,          # +0x0196: iget v15, v13, ChannelParams->band
        0x6E12,                  # +0x0198: const/4 v14, 6
        0x0F38, 0x0004,          # +0x0199: if-eqz v15, ->+0x019d (BAND_2_4_GHZ == 0)
        0x0E13, 0x0024,          # +0x019b: const/16 v14, 36 (5GHz UNII-1 worldwide)
        0xDE59, 0x03BE,          # +0x019d: iput v14, v13, ChannelParams->channel
        0x106E, 0x2A95, 0x0001,  # +0x019f: invoke-virtual {v1}, HostapdHal->getHostapdMockableV1_1()
        0x0D0C,                  # +0x01a2: move-result-object v13
        0x0D38, 0x0047,          # +0x01a3: if-eqz v13, ->+0x01ea (monitor-exit v4; return false)
        0x3072, 0x0ED1, 0x0BCD,  # +0x01a5: invoke-interface {v13, v12, v11}, V1_1/IHostapd->addAccessPoint_1_1
        0x000C,                  # +0x01a8: move-result-object v0
        0x0038, 0x0010,          # +0x01a9: if-eqz v0, ->+0x01b9
        0x0E52, 0x03B2,          # +0x01ab: iget v14, v0, HostapdStatus->code
        0x4F12,                  # +0x01ad: const/4 v15, 4 (FAILURE_IFACE_EXISTS)
        0xFE33, 0x000B,          # +0x01ae: if-ne v14, v15, ->+0x01b9
        0x1E54, 0x0E3C,          # +0x01b0: iget-object v14, v1, HostapdHal->mIHostapd
        0x2072, 0x0E85, 0x002E,  # +0x01b2: invoke-interface {v14, v2}, V1_0/IHostapd->removeAccessPoint
        0x3072, 0x0ED1, 0x0BCD,  # +0x01b5: invoke-interface {v13, v12, v11}, V1_1/IHostapd->addAccessPoint_1_1
        0x000C,                  # +0x01b8: move-result-object v0
        0x0D22, 0x068B,          # +0x01b9: new-instance v13, HostapdHal$HostapdCallback
        0x2070, 0x2A75, 0x001D,  # +0x01bb: invoke-direct {v13, v1}, HostapdCallback.<init>(HostapdHal)
        0x2070, 0x2AA4, 0x00D1,  # +0x01be: invoke-direct {v1, v13}, HostapdHal->registerCallback(IHostapdCallback)
        0x0D0A,                  # +0x01c1: move-result v13
        0x0D39, 0x002A,          # +0x01c2: if-nez v13, ->+0x01ec (checkStatusAndLogFailure)
        0x091A, 0x2555,          # +0x01c4: const-string v9, "HostapdHal"
        0x0D1A, 0x138F,          # +0x01c6: const-string v13, "Callback failed. Initialization sehRegisterCallback."
        0x2071, 0x225D, 0x00D9,  # +0x01c8: invoke-static {v9, v13}, Log.e
        0x1F28,                  # +0x01cb: goto ->+0x01ea (monitor-exit v4; return false)
    ]
    assert len(h3_words) <= h3_len_u16
    h3_words += [0x0000] * (h3_len_u16 - len(h3_words))
    h3_patched = _dex_u16s(*h3_words)
    cur_h3 = bytes(dex[h3_off : h3_off + h3_len_u16 * 2])
    if cur_h3 != h3_patched:
        assert (
            cur_h3[:12] == bytes.fromhex("541d3d0e72407074cd8b0c0d")
            and cur_h3[-12:] == bytes.fromhex("55251a0d8f1371205d22d900")
        ), f"wifi-service h3 mismatch: head={cur_h3[:12].hex()} tail={cur_h3[-12:].hex()}"
        dex[h3_off : h3_off + h3_len_u16 * 2] = h3_patched

    # 6. HostapdHal.sendHostapdCommand (+u16 0x0000..+0x001b, 28 u16s before TRY[0]):
    #    When mISehHostapd == null, return "0" for "NUM_STA" (avoids uncaught NumberFormatException
    #    in SemWifiApClientInfo$2.handleMessage) and null for other Samsung-only commands.
    h4_off = 0x17032C + 16
    h4_len_u16 = 0x001C
    h4_words = [
        0x0012,                  # +0x0000: const/4 v0, 0
        0x021A, 0x2555,          # +0x0001: const-string v2, "HostapdHal"
        0x0312,                  # +0x0003: const/4 v3, 0
        0x6154, 0x0E3D,          # +0x0004: iget-object v1, v6, HostapdHal->mISehHostapd
        0x0139, 0x0016,          # +0x0006: if-nez v1, ->+0x001c (normal ISehHostapd path)
        0x011A, 0x4278,          # +0x0008: const-string v1, "NUM_STA"
        0x206E, 0x6E3B, 0x0071,  # +0x000a: invoke-virtual {v1, v7}, String.equals(Object)
        0x010A,                  # +0x000d: move-result v1
        0x0138, 0x0004,          # +0x000e: if-eqz v1, ->+0x0012 (return v3=null)
        0x031A, 0x0B3F,          # +0x0010: const-string v3, "0"
        0x0311,                  # +0x0012: return-object v3
    ]
    assert len(h4_words) <= h4_len_u16
    h4_words += [0x0000] * (h4_len_u16 - len(h4_words))
    h4_patched = _dex_u16s(*h4_words)
    cur_h4 = bytes(dex[h4_off : h4_off + h4_len_u16 * 2])
    if cur_h4 != h4_patched:
        assert (
            cur_h4[:12] == bytes.fromhex("12002201dc0d7010746e0100")
            and cur_h4[-12:] == bytes.fromhex("120054613d0e120338016100")
        ), f"wifi-service h4 mismatch: head={cur_h4[:12].hex()} tail={cur_h4[-12:].hex()}"
        dex[h4_off : h4_off + h4_len_u16 * 2] = h4_patched

    dex[12:32] = hashlib.sha1(dex[32:]).digest()
    dex[8:12] = struct.pack("<I", zlib.adler32(dex[12:]) & 0xFFFFFFFF)
    return bytes(dex)


def patch_wifi_service_jar(src_jar, dst_jar):
    """Repack wifi-service.jar with patched classes.dex."""
    with zipfile.ZipFile(src_jar, "r") as zin, zipfile.ZipFile(dst_jar, "w") as zout:
        saw_dex = False
        for zi in zin.infolist():
            raw = zin.read(zi.filename)
            if zi.filename == "classes.dex":
                raw = patch_wifi_service_dex(raw)
                saw_dex = True
            nzi = zipfile.ZipInfo(filename=zi.filename, date_time=zi.date_time)
            nzi.compress_type = zi.compress_type
            nzi.external_attr = zi.external_attr
            zout.writestr(nzi, raw)
        assert saw_dex, f"classes.dex missing in {src_jar}"
    return dst_jar


def patch_samsung_ime_dex(raw_dex):
    """Idempotently fix S Pen detection Button->ImageButton ClassCastException in SamsungIMEv3.5 classes.dex."""
    dex = bytearray(raw_dex)

    def apply_exact(name, off, orig, patched):
        cur = bytes(dex[off : off + len(orig)])
        if cur == patched:
            return
        assert cur == orig, f"SamsungIME {name} mismatch at 0x{off:x}: got {cur.hex()}, expected {orig.hex()}"
        dex[off : off + len(patched)] = patched

    # 1. Widen AbstractCandidateCustomButtonLayout.{e,f} and CandidateWwwComButtonLayout.f
    #    from Landroid/widget/ImageButton; (0x068d) to Landroid/view/View; (0x0629).
    #    Preserves strict DEX field_ids sort order since (class_idx, name_idx) is unique.
    for name, off in (
        ("field_abs_e", 0x9E2EE),
        ("field_abs_f", 0x9E2F6),
        ("field_www_f", 0xA11EE),
    ):
        apply_exact(name, off, _dex_u16s(0x068D), _dex_u16s(0x0629))

    # 2. Remove check-cast v0, ImageButton in AbstractCandidateCustomButtonLayout.{d,e}()
    apply_exact("d_cast", 0x469C18, _dex_u16s(0x001F, 0x068D), _dex_u16s(0x0000, 0x0000))
    apply_exact("e_cast", 0x469CBC, _dex_u16s(0x001F, 0x068D), _dex_u16s(0x0000, 0x0000))

    # 3. Retarget ImageButton->View invoke-virtual method_ids in AbstractCandidateCustomButtonLayout
    #    (b, c, d, e, setButtonEnableOnEmailUrlMode) — all methods are declared on android.view.View.
    invoke_patches = [
        # b()
        (0x469AC2, 0x22AE, 0x1F84),
        # c()
        (0x469B54, 0x22AE, 0x1F84), (0x469B5E, 0x22AE, 0x1F84),
        (0x469B8C, 0x22AE, 0x1F84), (0x469B96, 0x22AE, 0x1F84),
        (0x469BC4, 0x22AE, 0x1F84), (0x469BCE, 0x22AE, 0x1F84),
        (0x469BE4, 0x22AE, 0x1F84), (0x469BEE, 0x22AE, 0x1F84),
        # d()
        (0x469C2A, 0x22BB, 0x1F9B), (0x469C46, 0x229B, 0x1F21),
        (0x469C7A, 0x22B6, 0x1F8C), (0x469C90, 0x22A8, 0x1F7B),
        # e()
        (0x469CDC, 0x229B, 0x1F21), (0x469D10, 0x22B6, 0x1F8C), (0x469D26, 0x22A8, 0x1F7B),
        # setButtonEnableOnEmailUrlMode()
        (0x469DA4, 0x22BE, 0x1FAE),
        (0x469DAE, 0x22AE, 0x1F84), (0x469DB8, 0x22AE, 0x1F84),
        (0x469DC4, 0x22AE, 0x1F84), (0x469DCE, 0x22AE, 0x1F84),
        (0x469DE0, 0x22AE, 0x1F84), (0x469DEA, 0x22AE, 0x1F84),
    ]
    for off, old_m, new_m in invoke_patches:
        apply_exact(f"inv_0x{off:x}", off, _dex_u16s(old_m), _dex_u16s(new_m))

    # 4. Rewrite CandidateWwwComButtonLayout$1.handleMessage() (long-press .com popup)
    #    to look up R.id.button_dot_com (0x7f0a00d8) via View.findViewById() + View.getTag()
    #    instead of calling ImageButton-typed synthetic getters a()/b().
    orig_hm = bytes.fromhex(
        "03000200020000004fc34f0022000000"
        "5222d40d1300270033021d0054120f7571102ce802000c026e10a22202000c02"
        "1a002e736e2051f820000a0238020b0054120f7571102fe802000c0071202ee802000e00"
    )
    new_hm = struct.pack("<HHHHII", 4, 2, 2, 0, 0, 34) + _dex_u16s(
        0x3352, 0x0DD4,          # iget v3, v3, Message->what
        0x0013, 0x0027,          # const/16 v0, 0x27
        0x0333, 0x001D,          # if-ne v3, v0, -> +0x21 (return-void)
        0x2254, 0x750F,          # iget-object v2, v2, $1->a:CandidateWwwComButtonLayout
        0x0014, 0x00D8, 0x7F0A,  # const v0, 0x7f0a00d8 (R.id.button_dot_com)
        0x206E, 0x1F0C, 0x0002,  # invoke-virtual {v2, v0}, View->findViewById(I)View
        0x000C,                  # move-result-object v0
        0x0038, 0x0012,          # if-eqz v0, -> +0x21 (null-safe guard)
        0x106E, 0x1F36, 0x0000,  # invoke-virtual {v0}, View->getTag()Object
        0x010C,                  # move-result-object v1
        0x031A, 0x732E,          # const-string v3, "button_dot_com"
        0x206E, 0xF851, 0x0013,  # invoke-virtual {v3, v1}, String->equals(Object)Z
        0x010A,                  # move-result v1
        0x0138, 0x0006,          # if-eqz v1, -> +0x21
        0x2071, 0xE82E, 0x0002,  # invoke-static {v2, v0}, CandidateWwwComButtonLayout->a(Layout, View)V
        0x0000,                  # nop
        0x000E,                  # return-void
    )
    assert len(orig_hm) == len(new_hm)
    apply_exact("handleMessage", 0x4B7E1C, orig_hm, new_hm)

    # 5. Stub now-unused ImageButton-returning synthetic getters CandidateWwwComButtonLayout.{a,b}() -> null
    orig_get = bytes.fromhex("540018751100")
    new_get = _dex_u16s(0x0012, 0x0011, 0x0000)
    apply_exact("www_a", 0x4B82FC + 16, orig_get, new_get)
    apply_exact("www_b", 0x4B8314 + 16, orig_get, new_get)

    dex[12:32] = hashlib.sha1(dex[32:]).digest()
    dex[8:12] = struct.pack("<I", zlib.adler32(dex[12:]) & 0xFFFFFFFF)
    return bytes(dex)


def patch_samsung_ime_apk(src_apk, dst_apk):
    """Repack SamsungIMEv3.5.apk with patched classes.dex, preserving 4K .so and 4B stored alignment."""
    with zipfile.ZipFile(src_apk, "r") as zin, zipfile.ZipFile(dst_apk, "w") as zout:
        saw_dex = False
        for zi in zin.infolist():
            raw = zin.read(zi.filename)
            if zi.filename == "classes.dex":
                raw = patch_samsung_ime_dex(raw)
                saw_dex = True
            nzi = zipfile.ZipInfo(filename=zi.filename, date_time=zi.date_time)
            nzi.compress_type = zi.compress_type
            nzi.external_attr = zi.external_attr
            if zi.compress_type == zipfile.ZIP_STORED:
                align = 4096 if zi.filename.endswith(".so") else 4
                data_off = zout.fp.tell() + 30 + len(zi.filename.encode("utf-8"))
                pad = (align - (data_off % align)) % align
                if pad:
                    nzi.extra = b"\x00" * pad
            zout.writestr(nzi, raw)
        assert saw_dex, f"classes.dex missing in {src_apk}"
    with zipfile.ZipFile(dst_apk, "r") as zchk:
        assert zchk.testzip() is None, f"Patched {dst_apk} ZIP integrity check failed"
    return dst_apk


def repack_system_from_base_zip(
    base_zip,
    bakasu_apk=None,
    lights_so=None,
    keylight_bin=None,
    timekeep_bin=None,
):
    """Unpack system.img.gz from an existing release ZIP, apply all ROM patches, and optionally update BakaSU/native bins."""
    print(f"\n=== Unpacking system.img from {base_zip} ===", flush=True)
    os.makedirs(OUT_DIR, exist_ok=True)
    out_sys = os.path.join(OUT_DIR, "system.img")
    sys_gz = os.path.join(OUT_DIR, "_base_system.img.gz")
    with zipfile.ZipFile(base_zip, "r") as zf:
        if not os.path.exists(HLTE_BOOT):
            os.makedirs(os.path.dirname(HLTE_BOOT), exist_ok=True)
            with zf.open("boot.img") as src, open(HLTE_BOOT, "wb") as dst:
                shutil.copyfileobj(src, dst)
        with zf.open("system.img.gz") as src, open(sys_gz, "wb") as dst:
            shutil.copyfileobj(src, dst)
    gz_bin = shutil.which("pigz")
    dec_cmd = [gz_bin, "-dc", sys_gz] if gz_bin else ["gunzip", "-c", sys_gz]
    with open(out_sys, "wb") as out_f:
        subprocess.run(dec_cmd, stdout=out_f, check=True)
    os.remove(sys_gz)

    run(["e2fsck", "-f", "-y", out_sys], check=False)
    run(["resize2fs", out_sys, str(TARGET_BLOCKS)])

    # 1. Update /system/build.prop
    bp_local = os.path.join(OUT_DIR, "system_build.prop")
    if os.path.exists(bp_local):
        os.remove(bp_local)
    subprocess.run(["debugfs", "-R", f"dump /system/build.prop {bp_local}", out_sys], check=True)
    with open(bp_local, "r", encoding="utf-8", errors="ignore") as f:
        lines = f.readlines()
    lines = remove_build_props(lines, SYSTEM_KNOX_REMOVE_PROPS)
    new_lines = upsert_build_props(
        lines,
        {
            "ro.hlteport.version": ROM_VERSION.replace(" ", "-"),
            "ro.iorapd.enable": "false",
            "persist.traced.enable": "0",
            **SYSTEM_KNOX_SPOOF_PROPS,
        },
    )
    with open(bp_local, "w", encoding="utf-8", newline="\n") as f:
        f.writelines(new_lines)

    # 2. Update /system/etc/init/hlte-tweaks.rc
    tweaks_local = write_hlte_tweaks_rc(os.path.join(OUT_DIR, "hlte-tweaks.rc"))

    # 3. Update /system/bin/hlte_spen_init.sh (Wi-Fi suspend optimizations=1, no always-scan, Doze tuning)
    spen_sh_local = os.path.join(OUT_DIR, "hlte_spen_init.sh")
    if os.path.exists(spen_sh_local):
        os.remove(spen_sh_local)
    subprocess.run(["debugfs", "-R", f"dump /system/bin/hlte_spen_init.sh {spen_sh_local}", out_sys], check=True)
    with open(spen_sh_local, "r", encoding="utf-8", errors="ignore") as f:
        spen_txt = patch_spen_init_power_text(f.read())
    with open(spen_sh_local, "w", encoding="utf-8", newline="\n") as f:
        f.write(spen_txt)

    # 4. Update /system/vendor/etc/init/hw/init.qcom.rc so stock qcom interactive/cpu_boost doesn't fight hlte-tweaks.rc
    iq_local = os.path.join(OUT_DIR, "init.qcom.rc")
    if os.path.exists(iq_local):
        os.remove(iq_local)
    subprocess.run(["debugfs", "-R", f"dump /system/vendor/etc/init/hw/init.qcom.rc {iq_local}", out_sys], check=True)
    with open(iq_local, "r", encoding="utf-8", errors="ignore") as f:
        iq_txt = patch_init_qcom_rc_power_text(f.read())
    with open(iq_local, "w", encoding="utf-8", newline="\n") as f:
        f.write(iq_txt)

    # 5. Patch /system/framework/wifi-service.jar (Wi-Fi MAC/randomization + Mobile Hotspot AOSP IHostapd@1.1)
    wifi_orig = os.path.join(OUT_DIR, "wifi-service.orig.jar")
    wifi_patched = os.path.join(OUT_DIR, "wifi-service.patched.jar")
    for p in (wifi_orig, wifi_patched):
        if os.path.exists(p):
            os.remove(p)
    subprocess.run(["debugfs", "-R", f"dump /system/framework/wifi-service.jar {wifi_orig}", out_sys], check=True)
    patch_wifi_service_jar(wifi_orig, wifi_patched)
    debugfs_batch(
        out_sys,
        [
            "rm /system/framework/oat/arm/wifi-service.odex",
            "rm /system/framework/oat/arm/wifi-service.vdex",
        ],
        write=True,
    )

    # 6. Update /system/vendor/build.prop (user/release-keys + matching incremental ID)
    vbp_local = os.path.join(OUT_DIR, "vendor_build.prop")
    if os.path.exists(vbp_local):
        os.remove(vbp_local)
    subprocess.run(["debugfs", "-R", f"dump /system/vendor/build.prop {vbp_local}", out_sys], check=True)
    with open(vbp_local, "r", encoding="utf-8", errors="ignore") as f:
        vlines = f.readlines()
    new_vlines = upsert_build_props(vlines, VENDOR_KNOX_SPOOF_PROPS)
    with open(vbp_local, "w", encoding="utf-8", newline="\n") as f:
        f.writelines(new_vlines)

    # 7. Stub /system/lib/libhal.wsm.samsung.so (0-byte file, fixes Galaxy Wearable WSM check)
    wsm_stub = os.path.join(OUT_DIR, "libhal.wsm.samsung.so.empty")
    with open(wsm_stub, "wb"):
        pass

    # 8. Write Note 3 sec_touchkey.kl (scancode 139 Menu -> APP_SWITCH Recents + VIRTUAL vibration)
    kl_local = write_sec_touchkey_kl(os.path.join(OUT_DIR, "sec_touchkey.kl"))

    # 9. Patch /system/vendor/etc/audio_policy_configuration_sec.xml (remove broken deep_buffer)
    ap_local = os.path.join(OUT_DIR, "audio_policy_configuration_sec.xml")
    if os.path.exists(ap_local):
        os.remove(ap_local)
    subprocess.run(["debugfs", "-R", f"dump /system/vendor/etc/audio_policy_configuration_sec.xml {ap_local}", out_sys], check=True)
    with open(ap_local, "r", encoding="utf-8", errors="ignore") as f:
        ap_txt = patch_audio_policy_sec_xml(f.read())
    with open(ap_local, "w", encoding="utf-8", newline="\n") as f:
        f.write(ap_txt)

    # 10. Write smooth SS /system/vendor/etc/thermal-engine-8974.conf
    thermal_local = write_thermal_engine_conf(os.path.join(OUT_DIR, "thermal-engine-8974.conf"))

    # 11. Patch /system/bin/s5port_rng (eliminates 180s 80%-CPU busy-loop & audit flood)
    rng_local = os.path.join(OUT_DIR, "s5port_rng.patched")
    if os.path.exists(rng_local):
        os.remove(rng_local)
    subprocess.run(["debugfs", "-R", f"dump /system/bin/s5port_rng {rng_local}", out_sys], check=True)
    with open(rng_local, "rb") as f:
        rng_patched = patch_s5port_rng_bytes(f.read())
    with open(rng_local, "wb") as f:
        f.write(rng_patched)

    # 12. Patch /system/app/SamsungIMEv3.5/SamsungIMEv3.5.apk (fixes S Pen detection crash) & remove stale oat
    ime_orig = os.path.join(OUT_DIR, "SamsungIMEv3.5.orig.apk")
    ime_patched = os.path.join(OUT_DIR, "SamsungIMEv3.5.patched.apk")
    for p in (ime_orig, ime_patched):
        if os.path.exists(p):
            os.remove(p)
    subprocess.run(["debugfs", "-R", f"dump /system/app/SamsungIMEv3.5/SamsungIMEv3.5.apk {ime_orig}", out_sys], check=True)
    patch_samsung_ime_apk(ime_orig, ime_patched)
    ime_oat_del = debugfs_rm_rf(out_sys, "/system/app/SamsungIMEv3.5/oat")
    if ime_oat_del:
        debugfs_batch(out_sys, ime_oat_del, write=True)

    batch_cmds = [
        "rm /system/build.prop",
        f"write {bp_local} /system/build.prop",
        "sif /system/build.prop mode 0100600",
        "sif /system/build.prop uid 0",
        "sif /system/build.prop gid 0",
        "rm /system/vendor/build.prop",
        f"write {vbp_local} /system/vendor/build.prop",
        "sif /system/vendor/build.prop mode 0100644",
        "sif /system/vendor/build.prop uid 0",
        "sif /system/vendor/build.prop gid 0",
        "rm /system/lib/libhal.wsm.samsung.so",
        f"write {wsm_stub} /system/lib/libhal.wsm.samsung.so",
        "sif /system/lib/libhal.wsm.samsung.so mode 0100644",
        "sif /system/lib/libhal.wsm.samsung.so uid 0",
        "sif /system/lib/libhal.wsm.samsung.so gid 0",
        "rm /system/usr/keylayout/sec_touchkey.kl",
        f"write {kl_local} /system/usr/keylayout/sec_touchkey.kl",
        "sif /system/usr/keylayout/sec_touchkey.kl mode 0100644",
        "sif /system/usr/keylayout/sec_touchkey.kl uid 0",
        "sif /system/usr/keylayout/sec_touchkey.kl gid 0",
        "rm /system/vendor/etc/audio_policy_configuration_sec.xml",
        f"write {ap_local} /system/vendor/etc/audio_policy_configuration_sec.xml",
        "sif /system/vendor/etc/audio_policy_configuration_sec.xml mode 0100644",
        "sif /system/vendor/etc/audio_policy_configuration_sec.xml uid 0",
        "sif /system/vendor/etc/audio_policy_configuration_sec.xml gid 0",
        "rm /system/vendor/etc/thermal-engine-8974.conf",
        f"write {thermal_local} /system/vendor/etc/thermal-engine-8974.conf",
        "sif /system/vendor/etc/thermal-engine-8974.conf mode 0100644",
        "sif /system/vendor/etc/thermal-engine-8974.conf uid 0",
        "sif /system/vendor/etc/thermal-engine-8974.conf gid 0",
        "rm /system/bin/s5port_rng",
        f"write {rng_local} /system/bin/s5port_rng",
        "sif /system/bin/s5port_rng mode 0100755",
        "sif /system/bin/s5port_rng uid 0",
        "sif /system/bin/s5port_rng gid 0",
        "rm /system/etc/init/hlte-tweaks.rc",
        f"write {tweaks_local} /system/etc/init/hlte-tweaks.rc",
        "sif /system/etc/init/hlte-tweaks.rc mode 0100644",
        "sif /system/etc/init/hlte-tweaks.rc uid 0",
        "sif /system/etc/init/hlte-tweaks.rc gid 0",
        "rm /system/bin/hlte_spen_init.sh",
        f"write {spen_sh_local} /system/bin/hlte_spen_init.sh",
        "sif /system/bin/hlte_spen_init.sh mode 0100755",
        "sif /system/bin/hlte_spen_init.sh uid 0",
        "sif /system/bin/hlte_spen_init.sh gid 2000",
        "rm /system/vendor/etc/init/hw/init.qcom.rc",
        f"write {iq_local} /system/vendor/etc/init/hw/init.qcom.rc",
        "sif /system/vendor/etc/init/hw/init.qcom.rc mode 0100644",
        "sif /system/vendor/etc/init/hw/init.qcom.rc uid 0",
        "sif /system/vendor/etc/init/hw/init.qcom.rc gid 0",
        "rm /system/framework/wifi-service.jar",
        f"write {wifi_patched} /system/framework/wifi-service.jar",
        "sif /system/framework/wifi-service.jar mode 0100644",
        "sif /system/framework/wifi-service.jar uid 0",
        "sif /system/framework/wifi-service.jar gid 0",
        "rm /system/app/SamsungIMEv3.5/SamsungIMEv3.5.apk",
        f"write {ime_patched} /system/app/SamsungIMEv3.5/SamsungIMEv3.5.apk",
        "sif /system/app/SamsungIMEv3.5/SamsungIMEv3.5.apk mode 0100644",
        "sif /system/app/SamsungIMEv3.5/SamsungIMEv3.5.apk uid 0",
        "sif /system/app/SamsungIMEv3.5/SamsungIMEv3.5.apk gid 0",
    ]
    if lights_so:
        assert os.path.exists(lights_so), f"Missing lights_so: {lights_so}"
        batch_cmds.extend([
            "rm /system/vendor/lib/hw/lights.MSM8974.so",
            f"write {lights_so} /system/vendor/lib/hw/lights.MSM8974.so",
            "sif /system/vendor/lib/hw/lights.MSM8974.so mode 0100644",
            "sif /system/vendor/lib/hw/lights.MSM8974.so uid 0",
            "sif /system/vendor/lib/hw/lights.MSM8974.so gid 0",
        ])
    if keylight_bin:
        assert os.path.exists(keylight_bin), f"Missing keylight_bin: {keylight_bin}"
        batch_cmds.extend([
            "rm /system/bin/s5port_keylight",
            f"write {keylight_bin} /system/bin/s5port_keylight",
            "sif /system/bin/s5port_keylight mode 0100755",
            "sif /system/bin/s5port_keylight uid 0",
            "sif /system/bin/s5port_keylight gid 2000",
        ])
    if timekeep_bin:
        assert os.path.exists(timekeep_bin), f"Missing timekeep_bin: {timekeep_bin}"
        batch_cmds.extend([
            "rm /system/vendor/bin/hlte_timekeep",
            f"write {timekeep_bin} /system/vendor/bin/hlte_timekeep",
            "sif /system/vendor/bin/hlte_timekeep mode 0100755",
            "sif /system/vendor/bin/hlte_timekeep uid 0",
            "sif /system/vendor/bin/hlte_timekeep gid 2000",
        ])

    res = debugfs_batch(out_sys, batch_cmds, write=True)
    assert res.returncode == 0, f"debugfs write failed: {res.stderr}"
    print(
        "Applied wifi-service.jar (MAC/Hotspot) + SamsungIMEv3.5 (S Pen fix) + sec_touchkey.kl (Recents) + audio_policy (no deep_buffer) + s5port_rng + thermal/ZRAM/power/Knox/WSM fixes",
        flush=True,
    )
    for p in (bp_local, vbp_local, wsm_stub, kl_local, ap_local, thermal_local, rng_local, tweaks_local, spen_sh_local, iq_local, wifi_orig, wifi_patched, ime_orig, ime_patched):
        os.remove(p)

    if bakasu_apk:
        install_bakasu_system_app(out_sys, bakasu_apk)
    finalize_system_ext4(out_sys)
    return out_sys


def configure_paths(
    work_dir=None,
    out_zip=None,
    kernel_zimage=None,
    version_label=None,
    hlte_boot=None,
    bakasu_apk=None,
    j4_dir=None,
):
    global WORK, S5_IMG, J4_IMG, J4_DIR, HLTE_IMG, HLTE_BOOT, OUT_DIR, STAGE_HLTE_VENDOR, STAGE_S5_OVERLAY
    global FINAL_ZIP, KERNEL_ZIMAGE, ROM_VERSION, BAKASU_APK
    if work_dir:
        WORK = os.path.abspath(work_dir)
        S5_IMG = os.path.join(WORK, "s5/system.img")
        J4_IMG = os.path.join(WORK, "j4/system.img")
        HLTE_IMG = os.path.join(WORK, "hlte/system.img")
        HLTE_BOOT = os.path.join(WORK, "hlte/boot.img")
        OUT_DIR = os.path.join(WORK, "out")
        STAGE_HLTE_VENDOR = os.path.join(WORK, "stage_hlte_vendor")
        STAGE_S5_OVERLAY = os.path.join(WORK, "stage_s5_overlay")
        if not os.environ.get("OUT_ZIP"):
            FINAL_ZIP = os.path.join(WORK, "OneUI2-Note3-hlte-Stable-1.3.zip")
    if j4_dir:
        J4_DIR = os.path.abspath(j4_dir)
    if hlte_boot:
        HLTE_BOOT = os.path.abspath(hlte_boot)
    if out_zip:
        FINAL_ZIP = os.path.abspath(out_zip)
    if kernel_zimage is not None:
        KERNEL_ZIMAGE = kernel_zimage
    if version_label:
        ROM_VERSION = version_label
    if bakasu_apk is not None:
        BAKASU_APK = bakasu_apk


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Build One UI 2.0 flashable ROM ZIP for Note 3 (hlte).")
    parser.add_argument("--work-dir", help="Working directory (overrides WORK_DIR)")
    parser.add_argument("--out-zip", help="Output flashable ZIP path (overrides OUT_ZIP)")
    parser.add_argument("--j4-dir", help="Optional directory containing extracted stock J4 files (avoids full j4/system.img)")
    parser.add_argument("--hlte-boot", help="Source hlte boot.img path (default: <WORK_DIR>/hlte/boot.img)")
    parser.add_argument("--kernel-zimage", help="Optional ARM zImage to bake into boot.img (e.g. Nyx-hlte BakaSU)")
    parser.add_argument("--bakasu-apk", help="Optional BakaSU Manager APK to bake under /system/app/BakaSU")
    parser.add_argument("--lights-so", help="Optional updated lights.MSM8974.so to inject in --base-zip mode")
    parser.add_argument("--keylight-bin", help="Optional updated hlte_keylight binary to inject in --base-zip mode")
    parser.add_argument("--timekeep-bin", help="Optional updated hlte_timekeep binary to inject in --base-zip mode")
    parser.add_argument("--kernel-label", help="Kernel banner string shown in TWRP installer")
    parser.add_argument("--version-label", help="Version banner string shown in TWRP installer & ro.hlteport.version")
    parser.add_argument("--base-zip", help="Optional existing ROM ZIP (e.g. Stable 1.3) to repack with updated patches/boot")
    args = parser.parse_args()

    configure_paths(
        work_dir=args.work_dir,
        out_zip=args.out_zip,
        kernel_zimage=args.kernel_zimage or KERNEL_ZIMAGE or None,
        version_label=args.version_label,
        hlte_boot=args.hlte_boot,
        bakasu_apk=args.bakasu_apk,
        j4_dir=args.j4_dir,
    )
    k_img = KERNEL_ZIMAGE or None
    k_label = args.kernel_label or ("3.4.113-Nyx-hlte (BakaSU)" if k_img else None)
    b_apk = resolve_bakasu_apk()
    sys_img = (
        repack_system_from_base_zip(
            args.base_zip,
            bakasu_apk=b_apk,
            lights_so=args.lights_so,
            keylight_bin=args.keylight_bin,
            timekeep_bin=args.timekeep_bin,
        )
        if args.base_zip
        else build_system_img()
    )
    boot = patch_boot_img(kernel_zimage=k_img)
    package_zip(boot, sys_img, kernel_label=k_label)
