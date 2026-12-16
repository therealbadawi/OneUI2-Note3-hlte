#!/usr/bin/env python3
"""Automated integrity & regression verifier for One UI 2.0 Note 3 (hlte) ROM ZIPs."""

import argparse
import hashlib
import os
import shutil
import struct
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
import zipfile


def md5_file(path: str) -> str:
    h = hashlib.md5()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def align_up(n: int, page: int) -> int:
    return ((n + page - 1) // page) * page


def verify_boot_img(boot_bytes: bytes, expected_zimage_md5: str | None = None) -> list[tuple[str, bool, str]]:
    out = []
    if len(boot_bytes) < 2048 or boot_bytes[:8] != b"ANDROID!":
        return [("boot.img ANDROID! header", False, f"len={len(boot_bytes)}")]

    ksz, _, rsz, _, ssz, _, _, ps, dtsz, osv = struct.unpack_from("<10I", boot_bytes, 8)
    cmdline = boot_bytes[64:576].split(b"\x00", 1)[0].decode("ascii", errors="replace")
    k_off = ps
    r_off = k_off + align_up(ksz, ps)
    s_off = r_off + align_up(rsz, ps)
    dt_off = s_off + align_up(ssz, ps)
    end_off = dt_off + align_up(dtsz, ps)

    zimg = boot_bytes[k_off : k_off + ksz]
    rd = boot_bytes[r_off : r_off + rsz]
    sec = boot_bytes[s_off : s_off + ssz]
    dt = boot_bytes[dt_off : dt_off + dtsz]
    footer = boot_bytes[end_off : end_off + 16]

    z_magic_ok = len(zimg) >= 64 and struct.unpack_from("<I", zimg, 0x24)[0] == 0x016F2818
    z_md5 = hashlib.md5(zimg).hexdigest()
    out.append(("boot.img ARM zImage magic", z_magic_ok, f"ksz={ksz} md5={z_md5}"))
    if expected_zimage_md5:
        out.append(("boot.img zImage MD5 matches expected", z_md5 == expected_zimage_md5, f"got={z_md5} exp={expected_zimage_md5}"))

    out.append(("boot.img QCDT DT + os_version + SEANDROIDENFORCE",
                dtsz > 0 and dt[:4] == b"QCDT" and osv == 0x14000146 and footer == b"SEANDROIDENFORCE",
                f"dtsz={dtsz} osv={hex(osv)} footer={footer!r}"))
    out.append(("boot.img cmdline (buildvariant=user + selinux=permissive)",
                "buildvariant=user" in cmdline and "buildvariant=userdebug" not in cmdline and "androidboot.selinux=permissive" in cmdline,
                cmdline))

    h = hashlib.sha1()
    h.update(zimg)
    h.update(struct.pack("<I", ksz))
    h.update(rd)
    h.update(struct.pack("<I", rsz))
    h.update(sec)
    h.update(struct.pack("<I", ssz))
    if dtsz > 0:
        h.update(dt)
        h.update(struct.pack("<I", dtsz))
    sha_ok = boot_bytes[576:608] == h.digest() + b"\x00" * 12
    out.append(("boot.img AOSP SHA-1 id", sha_ok, h.hexdigest()))
    return out


def verify_system_img(sys_img: str, expected_version: str | None = None) -> list[tuple[str, bool, str]]:
    checks: list[tuple[str, bool, str]] = []

    def check(name: str, ok: bool, detail: str = "") -> None:
        checks.append((name, bool(ok), detail))

    def cat_bytes(path: str) -> bytes | None:
        r = subprocess.run(["debugfs", "-R", f"cat {path}", sys_img], capture_output=True)
        if r.returncode != 0 or b"File not found" in r.stderr:
            return None
        return r.stdout

    def stat_str(path: str) -> str | None:
        r = subprocess.run(["debugfs", "-R", f"stat {path}", sys_img], capture_output=True, text=True)
        if r.returncode != 0 or "File not found" in r.stderr:
            return None
        return r.stdout

    sz = os.path.getsize(sys_img)
    check("system.img partition size <= 2304 MiB", sz <= 2415919104, f"{sz} B ({sz / (1024 * 1024):.2f} MiB)")

    fsck = subprocess.run(["e2fsck", "-n", "-f", sys_img], capture_output=True, text=True)
    check("system.img e2fsck -n -f clean", fsck.returncode == 0, (fsck.stdout + fsck.stderr).strip().splitlines()[-1] if (fsck.stdout or fsck.stderr) else f"rc={fsck.returncode}")

    # Core regression checks (Recents keylayout + Audio deep_buffer)
    kl = (cat_bytes("/system/usr/keylayout/sec_touchkey.kl") or b"").decode("utf-8", errors="ignore")
    check("sec_touchkey.kl (key 139 APP_SWITCH VIRTUAL)",
          "key 139   APP_SWITCH    VIRTUAL" in kl and "MENU" not in kl,
          kl.strip().splitlines()[-1] if kl.strip() else "MISSING")

    ap = (cat_bytes("/system/vendor/etc/audio_policy_configuration_sec.xml") or b"").decode("utf-8", errors="ignore")
    ap_xml_ok = False
    if ap:
        try:
            ET.fromstring(ap)
            ap_xml_ok = True
        except ET.ParseError:
            ap_xml_ok = False
    check("audio_policy_configuration_sec.xml (valid XML, no deep_buffer)",
          ap_xml_ok and "deep_buffer" not in ap and 'name="primary output"' in ap,
          f"xml_ok={ap_xml_ok} has_deep_buffer={'deep_buffer' in ap} len={len(ap)}")

    mp = cat_bytes("/system/vendor/etc/media_profiles_V1_0.xml") or b""
    check("media_profiles_V1_0.xml (mono camcorder)", bool(mp) and b'channels="2"' not in mp)

    ff = (cat_bytes("/system/vendor/etc/floating_feature.xml") or b"").decode("utf-8", errors="ignore")
    check("floating_feature.xml (Galaxy Note 3 + SPEN 30)",
          "<SEC_FLOATING_FEATURE_SETTINGS_CONFIG_BRAND_NAME>Galaxy Note 3</SEC_FLOATING_FEATURE_SETTINGS_CONFIG_BRAND_NAME>" in ff
          and "<SEC_FLOATING_FEATURE_FRAMEWORK_CONFIG_SPEN_VERSION>30</SEC_FLOATING_FEATURE_FRAMEWORK_CONFIG_SPEN_VERSION>" in ff
          and "Galaxy S5" not in ff)

    te = cat_bytes("/system/vendor/etc/thermal-engine-8974.conf") or b""
    check("thermal-engine-8974.conf (SS 68C/70C/75C + 115C monitors)",
          b"[SS-CPU0]" in te and b"[SS-POPMEM]" in te and b"[SS-GPU]" in te and b"[CPU0_MONITOR]" in te)

    cam_hal = cat_bytes("/system/vendor/lib/hw/camera.vendor.msm8974.so") or b""
    check("camera.vendor.msm8974.so (binary patches)",
          len(cam_hal) > 0x32000
          and cam_hal[0x2E3D2:0x2E3D6] == bytes.fromhex("002000bf")
          and cam_hal[0x312AC:0x312B0] == bytes.fromhex("40f28f12"))

    vintf = cat_bytes("/system/vendor/etc/vintf/manifest.xml") or b""
    check("vintf/manifest.xml (no fingerprint HAL)", bool(vintf) and b"biometrics.fingerprint" not in vintf)
    check("keystore.msm8974.so removed (SW Keymaster 3.0)", stat_str("/system/vendor/lib/hw/keystore.msm8974.so") is None)

    bp = (cat_bytes("/system/build.prop") or b"").decode("utf-8", errors="ignore")
    req_props = [
        "ro.product.system.model=SM-N9005",
        "qemu.hw.mainkeys=1",
        "pm.dexopt.install=quicken",
        "dalvik.vm.dex2oat-threads=2",
        "ro.csc.countryiso_code=GB",
        "ro.iorapd.enable=false",
        "persist.traced.enable=0",
        "ro.config.tima=0",
        "ro.config.kap=false",
        "ro.warranty_bit=0",
        "ro.build.keys=release-keys",
        "ro.build.official.release=false",
        "wlan.wfd.hdcp=disable",
    ]
    if expected_version:
        req_props.append(f"ro.hlteport.version={expected_version.replace(' ', '-')}")
    missing_props = [p for p in req_props if p not in bp]
    check("/system/build.prop (all Note 3 + Knox 0x0 + power props)",
          not missing_props and "ro.config.iccc_version=" not in bp,
          f"missing={missing_props}" if missing_props else "OK")

    pd = (cat_bytes("/system/etc/prop.default") or b"").decode("utf-8", errors="ignore")
    check("/system/etc/prop.default (quicken)", "pm.dexopt.install=quicken" in pd)

    vbp = (cat_bytes("/system/vendor/build.prop") or b"").decode("utf-8", errors="ignore")
    obp = (cat_bytes("/system/vendor/odm/etc/build.prop") or b"").decode("utf-8", errors="ignore")
    check("vendor & odm build.prop (J400FXXU9CVF1 + user/release-keys + mainkeys=1)",
          all(x in vbp for x in (
              "ro.vendor.build.tags=release-keys",
              "ro.vendor.build.type=user",
              "ro.vendor.build.version.incremental=J400FXXU9CVF1",
              "qemu.hw.mainkeys=1",
          )) and "J400FXXU9CVF1" in obp)

    check("/system/csc/cscfeature.xml stub", b"<SamsungMobileFeature>" in (cat_bytes("/system/csc/cscfeature.xml") or b""))
    check("Dialer secret codes (keystrings + factory apps)",
          all(stat_str(p) is not None for p in (
              "/system/etc/sm-n9005_keystrings.dat",
              "/system/app/DRParser/DRParser.apk",
              "/system/priv-app/DeviceKeystring/DeviceKeystring.apk",
              "/system/priv-app/HwModuleTest/HwModuleTest.apk",
              "/system/app/WlanTest/WlanTest.apk",
          )))

    check("Native Note 3 HALs/daemons & overlays",
          all(stat_str(p) is not None for p in (
              "/system/vendor/lib/hw/lights.MSM8974.so",
              "/system/vendor/overlay/Note3LedOverlay.apk",
              "/system/bin/s5port_keylight",
              "/system/priv-app/Note3Buttons/Note3Buttons.apk",
              "/system/etc/permissions/privapp-permissions-note3buttons.xml",
              "/system/vendor/bin/hlte_timekeep",
              "/system/etc/init/s5port-timekeep.rc",
          )))

    tw = (cat_bytes("/system/etc/init/hlte-tweaks.rc") or b"").decode("utf-8", errors="ignore")
    iq = (cat_bytes("/system/vendor/etc/init/hw/init.qcom.rc") or b"").decode("utf-8", errors="ignore")
    spen = (cat_bytes("/system/bin/hlte_spen_init.sh") or b"").decode("utf-8", errors="ignore")
    check("hlte-tweaks.rc + init.qcom.rc + hlte_spen_init.sh (ZRAM + power + /debug_ramdisk)",
          "mount tmpfs tmpfs /debug_ramdisk" in tw
          and "swapon_all /vendor/etc/fstab.qcom" in tw
          and "hispeed_freq 960000" in tw and "adreno_idler_active 1" in tw and "init.svc.mpdecision=running" in tw
          and "ISehSupplicant" in iq and "hispeed_freq 960000" in iq
          and "wifi_suspend_optimizations_enabled 1" in spen
          and "nearby_scanning_enabled 0" in spen
          and "device_idle_constants" in spen)

    rng = cat_bytes("/system/bin/s5port_rng") or b""
    rng_ok = (
        len(rng) > 0x0784
        and rng[0x0634:0x0638] == bytes.fromhex("0000a0e1")
        and rng[0x063C:0x0640] == bytes.fromhex("0000a0e1")
        and rng[0x06D0:0x06D4] == bytes.fromhex("200000ea")
        and rng[0x0780:0x0784] == bytes.fromhex("00040000")
    )
    check("/system/bin/s5port_rng (no 180s CPU busy-loop)", rng_ok)

    check("s5port_dexopt.sh + fstab ZRAM + GMS perm + 13MP camera-feature",
          b"sleep 3" in (cat_bytes("/system/bin/s5port_dexopt.sh") or b"")
          and b"/dev/block/zram0" in (cat_bytes("/system/vendor/etc/fstab.qcom") or b"")
          and b"WRITE_DEVICE_CONFIG" in (cat_bytes("/system/etc/permissions/privapp-permissions-google.xml") or b"")
          and b"4128x3096" in (cat_bytes("/system/cameradata/camera-feature.xml") or b"")
          and b"5312x2988" not in (cat_bytes("/system/cameradata/camera-feature.xml") or b""))

    check("S-Pen USP 30 + sec_e-pen.{idc,kl}",
          b"spen_usp" in (cat_bytes("/system/etc/permissions/com.sec.feature.spen_usp_level30.xml") or b"")
          and stat_str("/system/usr/idc/sec_e-pen.idc") is not None
          and b"key 139   APP_SWITCH" in (cat_bytes("/system/usr/keylayout/sec_e-pen.kl") or b""))

    check("J4 restored apps intact & EpdgService removed",
          all(stat_str(p) is not None for p in (
              "/system/priv-app/SecSettings/SecSettings.apk",
              "/system/priv-app/SmartManager_v5/SmartManager_v5.apk",
              "/system/priv-app/PhotoEditor_Q2_Lite/PhotoEditor_Q2_Lite.apk",
              "/system/priv-app/SamsungDeviceHealthManagerService/SamsungDeviceHealthManagerService.apk",
              "/system/priv-app/DressRoom/DressRoom.apk",
              "/system/priv-app/DynamicLockscreen/DynamicLockscreen.apk",
              "/system/app/DAAgent/DAAgent.apk",
              "/system/priv-app/BeaconManager/BeaconManager.apk",
              "/system/app/webview/webview.apk",
          )) and stat_str("/system/priv-app/EpdgService") is None)

    secimg = cat_bytes("/system/lib/libsecimaging.camera.samsung.so")
    secimg_md5 = hashlib.md5(secimg).hexdigest() if secimg else "MISSING"
    check("libsecimaging ARMv7 patch + libseccameracore + libcameraservice",
          secimg_md5 == "5b9735b5e9a32b97e096d1ad1fc746b5"
          and stat_str("/system/lib/libseccameracore.so") is not None
          and stat_str("/system/lib/libcameraservice.so") is not None,
          f"secimg_md5={secimg_md5}")

    # Verify wifi-service.jar contains patched Hotspot/MAC classes.dex and no stale odex
    wifi_jar = cat_bytes("/system/framework/wifi-service.jar")
    wifi_sha1 = ""
    wifi_hdr_sha1 = ""
    if wifi_jar:
        with tempfile.NamedTemporaryFile(suffix=".jar") as tf:
            tf.write(wifi_jar)
            tf.flush()
            with zipfile.ZipFile(tf.name, "r") as zf:
                dex = zf.read("classes.dex")
                wifi_sha1 = hashlib.sha1(dex).hexdigest()
                wifi_hdr_sha1 = dex[12:32].hex()
    check("Patched JARs (wifi-service Hotspot/MAC, services LED, bbccommon) & no stale odex",
          wifi_sha1 == "0a330ab69e6fac2ae39c554c55852ec1999e95af"
          and wifi_hdr_sha1 == "f711b6ee3d50b96bac8a8b8ce8fe864987ee99f4"
          and stat_str("/system/framework/oat/arm/wifi-service.odex") is None
          and stat_str("/system/framework/services.jar") is not None
          and stat_str("/system/framework/oat/arm/services.odex") is None
          and stat_str("/system/framework/com.samsung.bbccommon.jar") is not None,
          f"wifi_dex_sha1={wifi_sha1} hdr={wifi_hdr_sha1}")

    ime_apk = cat_bytes("/system/app/SamsungIMEv3.5/SamsungIMEv3.5.apk")
    ime_sha1 = ""
    ime_hdr_sha1 = ""
    ime_so_aligned = False
    if ime_apk:
        with tempfile.NamedTemporaryFile(suffix=".apk") as tf:
            tf.write(ime_apk)
            tf.flush()
            with zipfile.ZipFile(tf.name, "r") as zf:
                dex = zf.read("classes.dex")
                ime_sha1 = hashlib.sha1(dex).hexdigest()
                ime_hdr_sha1 = dex[12:32].hex()
                ime_so_aligned = True
                for zi in zf.infolist():
                    if zi.compress_type == zipfile.ZIP_STORED and zi.filename.endswith(".so"):
                        fn_l, ex_l = struct.unpack_from("<HH", ime_apk, zi.header_offset + 26)
                        if (zi.header_offset + 30 + fn_l + ex_l) % 4096 != 0:
                            ime_so_aligned = False
                            break
    check("SamsungIMEv3.5.apk (S Pen detection fix, 4K .so align, no stale oat)",
          ime_sha1 == "370b5431137a2a338bfd9ea8bfecc37f22434f77"
          and ime_hdr_sha1 == "6098c4fccd3accaff8537d645e1a4e49e3f123ad"
          and ime_so_aligned
          and stat_str("/system/app/SamsungIMEv3.5/oat") is None,
          f"ime_dex_sha1={ime_sha1} so_4k={ime_so_aligned}")

    wpsh = (cat_bytes("/system/bin/s5port_wallpapers.sh") or b"").decode("utf-8", errors="ignore")
    bt = (cat_bytes("/system/etc/bluetooth/bt_stack.conf") or b"").decode("utf-8", errors="ignore")
    check("Note 3 wallpapers + bt_stack.conf tuning",
          stat_str("/system/priv-app/wallpaper-res/wallpaper-res.apk") is not None
          and stat_str("/system/media/s5_wallpapers/home_wallpaper.png") is not None
          and "Note 3 Wallpapers" in wpsh
          and "EWP_LogEnable=false" in bt)

    bsu_apk = stat_str("/system/app/BakaSU/BakaSU.apk")
    bsu_ksud = stat_str("/system/app/BakaSU/lib/arm/libksud.so")
    bsu_ksu = stat_str("/system/app/BakaSU/lib/arm/libkernelsu.so")
    wsm = stat_str("/system/lib/libhal.wsm.samsung.so")
    check("BakaSU system app + executable libs + 0-byte libhal.wsm.samsung.so",
          bsu_apk is not None
          and bsu_ksud is not None and "0755" in bsu_ksud
          and bsu_ksu is not None and "0755" in bsu_ksu
          and wsm is not None and "Size: 0" in wsm)

    return checks


def main() -> int:
    ap = argparse.ArgumentParser(description="Verify One UI 2.0 Note 3 (hlte) ROM ZIP integrity & patches.")
    ap.add_argument("rom_zip", help="Path to OneUI2-Note3-hlte-*.zip")
    ap.add_argument("--expected-version", help="Expected ro.hlteport.version (e.g. 'Stable 1.3')")
    ap.add_argument("--expected-zimage-md5", help="Expected MD5 of embedded boot.img zImage")
    args = ap.parse_args()

    results: list[tuple[str, bool, str]] = []
    with tempfile.TemporaryDirectory(prefix="verify_hlte_") as tmp:
        with zipfile.ZipFile(args.rom_zip, "r") as zf:
            bad = zf.testzip()
            results.append(("ZIP archive integrity (testzip)", bad is None, f"bad={bad}"))

            md5_txt = zf.read("hlteport.md5").decode("utf-8")
            meta = dict(line.split("=", 1) for line in md5_txt.strip().splitlines() if "=" in line)

            boot_bytes = zf.read("boot.img")
            boot_md5 = hashlib.md5(boot_bytes).hexdigest()
            results.append((
                "hlteport.md5 boot.img MD5 & size",
                boot_md5 == meta.get("BOOT_MD5") and str(len(boot_bytes)) == meta.get("BOOT_SIZE"),
                f"md5={boot_md5} size={len(boot_bytes)}",
            ))
            results.extend(verify_boot_img(boot_bytes, expected_zimage_md5=args.expected_zimage_md5))

            sys_gz = os.path.join(tmp, "system.img.gz")
            sys_img = os.path.join(tmp, "system.img")
            with zf.open("system.img.gz") as src, open(sys_gz, "wb") as dst:
                shutil.copyfileobj(src, dst)

        gz_bin = shutil.which("pigz")
        dec_cmd = [gz_bin, "-dc", sys_gz] if gz_bin else ["gunzip", "-c", sys_gz]
        with open(sys_img, "wb") as out_f:
            subprocess.run(dec_cmd, stdout=out_f, check=True)
        os.remove(sys_gz)

        sys_md5 = md5_file(sys_img)
        sys_sz = os.path.getsize(sys_img)
        results.append((
            "hlteport.md5 system.img MD5 & size",
            sys_md5 == meta.get("SYS_MD5") and str(sys_sz) == meta.get("SYS_SIZE"),
            f"md5={sys_md5} size={sys_sz}",
        ))
        results.extend(verify_system_img(sys_img, expected_version=args.expected_version))

    passed = sum(1 for _, ok, _ in results if ok)
    failed = [(name, detail) for name, ok, detail in results if not ok]
    for name, ok, detail in results:
        tag = "PASS" if ok else "FAIL"
        suffix = f" ({detail})" if detail else ""
        print(f"[{tag}] {name}{suffix}")
    print(f"\nVERIFICATION SUMMARY: {passed}/{len(results)} passed, {len(failed)} failed")
    return 0 if not failed else 1


if __name__ == "__main__":
    raise SystemExit(main())
