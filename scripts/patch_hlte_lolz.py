#!/usr/bin/env python3
"""Patch Jprimero15/lolz_rebase (v18-next) for BakaSU + One UI 2.0 Stable 1.3 compatibility."""

import os
import sys

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
if SCRIPT_DIR not in sys.path:
    sys.path.insert(0, SCRIPT_DIR)

from patch_hlte_bakasu import (  # noqa: E402
    patch_kernel_compat_h,
    patch_ksud_integration_c,
    patch_lsm_hooks_c,
    patch_preinit_runner_mk,
    patch_proc_cmdline_c,
    patch_read_write_c,
    patch_sucompat_c,
    patch_throne_tracker_c,
    replace_exact,
    wire_drivers,
)
from patch_hlte_battery import (  # noqa: E402
    patch_bcmdhd_power,
    patch_boeffla_wl_blocker_c,
)


def _patch_lolz_exec_c(kernel_root):
    p = os.path.join(kernel_root, "fs", "exec.c")
    replace_exact(
        p,
        "#ifdef CONFIG_KSU\n"
        "__attribute__((hot)) \n"
        "extern int ksu_legacy_execve_sucompat(const char **filename_ptr, void *argv, void *envp);\n"
        "#endif",
        "#ifdef CONFIG_KSU_MANUAL_HOOK\n"
        "__attribute__((hot))\n"
        "extern int ksu_handle_execve_common(int *fd, const char **filename_ptr,\n"
        "\t\t\t\t    void *argv, void *envp, int *flags);\n"
        "__attribute__((hot))\n"
        "extern int ksu_handle_post_execve_common(int *fd, const char **filename,\n"
        "\t\t\t\t\t void *argv, void *envp, int *flags, int *retval);\n"
        "#endif",
        "lolz fs/exec.c manual hook decl",
        optional_if_present="ksu_handle_post_execve_common",
    )
    replace_exact(
        p,
        "#ifdef CONFIG_KSU\n"
        "\tksu_legacy_execve_sucompat(&filename, &argv, &envp);\n"
        "#endif",
        "#ifdef CONFIG_KSU_MANUAL_HOOK\n"
        "\tksu_handle_execve_common((int *)AT_FDCWD, &filename, &argv, &envp, NULL);\n"
        "#endif",
        "lolz fs/exec.c ksu_handle_execve_common",
        optional_if_present="ksu_handle_execve_common((int *)AT_FDCWD",
    )
    replace_exact(
        p,
        "\tif (displaced)\n\t\tput_files_struct(displaced);\n\treturn retval;",
        "\tif (displaced)\n"
        "\t\tput_files_struct(displaced);\n"
        "#ifdef CONFIG_KSU_MANUAL_HOOK\n"
        "\tksu_handle_post_execve_common(NULL, &filename, &argv, &envp, NULL, &retval);\n"
        "#endif\n"
        "\treturn retval;",
        "lolz fs/exec.c ksu_handle_post_execve_common",
        optional_if_present="ksu_handle_post_execve_common(",
    )


def _patch_lolz_open_c(kernel_root):
    p = os.path.join(kernel_root, "fs", "open.c")
    replace_exact(
        p,
        "#ifdef CONFIG_KSU\n"
        "__attribute__((hot)) \n"
        "extern int ksu_handle_faccessat(int *dfd, const char __user **filename_user,\n"
        "\t\t\t\tint *mode, int *flags);\n"
        "#endif",
        "#ifdef CONFIG_KSU_MANUAL_HOOK\n"
        "__attribute__((hot))\n"
        "extern int ksu_handle_faccessat(int *dfd, const char __user **filename_user,\n"
        "\t\t\t\tint *mode, int *flags);\n"
        "#endif",
        "lolz fs/open.c CONFIG_KSU_MANUAL_HOOK decl",
        optional_if_present="#ifdef CONFIG_KSU_MANUAL_HOOK",
    )
    replace_exact(
        p,
        "#ifdef CONFIG_KSU\n"
        "\tksu_handle_faccessat(&dfd, &filename, &mode, NULL);\n"
        "#endif",
        "#ifdef CONFIG_KSU_MANUAL_HOOK\n"
        "\tksu_handle_faccessat(&dfd, &filename, &mode, NULL);\n"
        "#endif",
        "lolz fs/open.c CONFIG_KSU_MANUAL_HOOK call",
        optional_if_present="ksu_handle_faccessat(&dfd",
    )


def _patch_lolz_stat_c(kernel_root):
    p = os.path.join(kernel_root, "fs", "stat.c")
    replace_exact(
        p,
        "#ifdef CONFIG_KSU\n"
        "__attribute__((hot)) \n"
        "extern int ksu_handle_stat(int *dfd, const char __user **filename_user,\n"
        "\t\t\t\tint *flags);\n"
        "#endif",
        "#ifdef CONFIG_KSU_MANUAL_HOOK\n"
        "__attribute__((hot))\n"
        "extern int ksu_handle_stat(int *dfd, const char __user **filename_user,\n"
        "\t\t\t\tint *flags);\n"
        "extern void ksu_handle_newfstat_ret(unsigned int *fd, struct stat __user **statbuf_ptr);\n"
        "#if defined(__ARCH_WANT_STAT64) || defined(__ARCH_WANT_COMPAT_STAT64)\n"
        "extern void ksu_handle_fstat64_ret(unsigned long *fd, struct stat64 __user **statbuf_ptr);\n"
        "#endif\n"
        "#endif",
        "lolz fs/stat.c hook decls",
        optional_if_present="ksu_handle_fstat64_ret",
    )
    replace_exact(
        p,
        "#ifdef CONFIG_KSU\n"
        "\tksu_handle_stat(&dfd, &filename, &flag);\n"
        "#endif",
        "#ifdef CONFIG_KSU_MANUAL_HOOK\n"
        "\tksu_handle_stat(&dfd, &filename, &flag);\n"
        "#endif",
        "lolz fs/stat.c newfstatat guard",
        optional_if_present="#ifdef CONFIG_KSU_MANUAL_HOOK",
    )
    replace_exact(
        p,
        "SYSCALL_DEFINE2(newfstat, unsigned int, fd, struct stat __user *, statbuf)\n"
        "{\n"
        "\tstruct kstat stat;\n"
        "\tint error = vfs_fstat(fd, &stat);\n"
        "\n"
        "\tif (!error)\n"
        "\t\terror = cp_new_stat(&stat, statbuf);\n"
        "\n"
        "\treturn error;\n"
        "}",
        "SYSCALL_DEFINE2(newfstat, unsigned int, fd, struct stat __user *, statbuf)\n"
        "{\n"
        "\tstruct kstat stat;\n"
        "\tint error = vfs_fstat(fd, &stat);\n"
        "\n"
        "\tif (!error)\n"
        "\t\terror = cp_new_stat(&stat, statbuf);\n"
        "\n"
        "#ifdef CONFIG_KSU_MANUAL_HOOK\n"
        "\tksu_handle_newfstat_ret(&fd, &statbuf);\n"
        "#endif\n"
        "\n"
        "\treturn error;\n"
        "}",
        "lolz fs/stat.c ksu_handle_newfstat_ret",
        optional_if_present="ksu_handle_newfstat_ret(&fd",
    )
    replace_exact(
        p,
        "SYSCALL_DEFINE2(fstat64, unsigned long, fd, struct stat64 __user *, statbuf)\n"
        "{\n"
        "\tstruct kstat stat;\n"
        "\tint error = vfs_fstat(fd, &stat);\n"
        "\n"
        "\tif (!error)\n"
        "\t\terror = cp_new_stat64(&stat, statbuf);\n"
        "\n"
        "\treturn error;\n"
        "}",
        "SYSCALL_DEFINE2(fstat64, unsigned long, fd, struct stat64 __user *, statbuf)\n"
        "{\n"
        "\tstruct kstat stat;\n"
        "\tint error = vfs_fstat(fd, &stat);\n"
        "\n"
        "\tif (!error)\n"
        "\t\terror = cp_new_stat64(&stat, statbuf);\n"
        "\n"
        "#ifdef CONFIG_KSU_MANUAL_HOOK\n"
        "\tksu_handle_fstat64_ret(&fd, &statbuf);\n"
        "#endif\n"
        "\n"
        "\treturn error;\n"
        "}",
        "lolz fs/stat.c ksu_handle_fstat64_ret",
        optional_if_present="ksu_handle_fstat64_ret(&fd",
    )
    replace_exact(
        p,
        "#ifdef CONFIG_KSU // 32-bit su\n"
        "\tksu_handle_stat(&dfd, &filename, &flag); \n"
        "#endif",
        "#ifdef CONFIG_KSU_MANUAL_HOOK // 32-bit su\n"
        "\tksu_handle_stat(&dfd, &filename, &flag);\n"
        "#endif",
        "lolz fs/stat.c fstatat64 guard",
        optional_if_present="#ifdef CONFIG_KSU_MANUAL_HOOK // 32-bit su",
    )


def _patch_lolz_sys_c(kernel_root):
    p = os.path.join(kernel_root, "kernel", "sys.c")
    replace_exact(
        p,
        "#ifdef CONFIG_KSU\n"
        "extern int ksu_handle_sys_reboot(int magic1, int magic2, unsigned int cmd, void __user **arg);\n"
        "#endif",
        "#ifdef CONFIG_KSU_MANUAL_HOOK\n"
        "extern int ksu_handle_sys_reboot(int magic1, int magic2, unsigned int cmd, void __user **arg);\n"
        "#endif",
        "lolz kernel/sys.c reboot decl",
        optional_if_present="#ifdef CONFIG_KSU_MANUAL_HOOK",
    )
    replace_exact(
        p,
        "#ifdef CONFIG_KSU\n"
        "\tksu_handle_sys_reboot(magic1, magic2, cmd, &arg);\n"
        "#endif",
        "#ifdef CONFIG_KSU_MANUAL_HOOK\n"
        "\tksu_handle_sys_reboot(magic1, magic2, cmd, &arg);\n"
        "#endif",
        "lolz kernel/sys.c reboot call",
        optional_if_present="#ifdef CONFIG_KSU_MANUAL_HOOK",
    )


def _set_defconfig_symbols(lines, updates, appends):
    out = []
    seen = set()
    for line in lines:
        matched = False
        for sym, val in updates.items():
            if line == f"{sym}={val}" or line.startswith(f"{sym}=") or line == f"# {sym} is not set":
                if val is None:
                    out.append(f"# {sym} is not set")
                else:
                    out.append(f"{sym}={val}")
                seen.add(sym)
                matched = True
                break
        if not matched:
            out.append(line)
    for sym in appends:
        if sym not in seen:
            val = updates[sym]
            out.append(f"# {sym} is not set" if val is None else f"{sym}={val}")
            seen.add(sym)
    return out, seen


def patch_lolz_defconfig(kernel_root):
    p = os.path.join(kernel_root, "arch", "arm", "configs", "lolz_hlte_defconfig")
    with open(p, "r", encoding="utf-8") as f:
        lines = f.read().splitlines()

    updates = {
        "CONFIG_LOCALVERSION": '"-LOLZ-V18-hlte"',
        "CONFIG_LOCALVERSION_AUTO": None,
        # BakaSU manual hooks + TMPFS module/Zygisk requirements
        "CONFIG_KSU": "y",
        "CONFIG_KSU_DEBUG": None,
        "CONFIG_KSU_DISABLE_MANAGER": None,
        "CONFIG_KSU_DISABLE_POLICY": None,
        "CONFIG_KSU_TRACEPOINT_HOOK": None,
        "CONFIG_KSU_MANUAL_HOOK": "y",
        "CONFIG_KSU_MANUAL_HOOK_AUTO_SETUID_HOOK": "y",
        "CONFIG_KSU_MANUAL_HOOK_AUTO_INITRC_HOOK": None,
        "CONFIG_KSU_MANUAL_HOOK_AUTO_INPUT_HOOK": "y",
        "CONFIG_KSU_MULTI_MANAGER_SUPPORT": "y",
        "CONFIG_TMPFS_POSIX_ACL": "y",
        "CONFIG_TMPFS_XATTR": "y",
        # Battery, wakelock GC, Adreno idler, zen I/O, westwood TCP
        "CONFIG_PM_WAKELOCKS_GC": "y",
        "CONFIG_ADRENO_IDLER": "y",
        "CONFIG_IOSCHED_ZEN": "y",
        "CONFIG_DEFAULT_CFQ": None,
        "CONFIG_DEFAULT_ZEN": "y",
        "CONFIG_DEFAULT_IOSCHED": '"zen"',
        "CONFIG_DEFAULT_CUBIC": None,
        "CONFIG_DEFAULT_WESTWOOD": "y",
        "CONFIG_DEFAULT_TCP_CONG": '"westwood"',
        # Trim debug log/tracing overhead present in upstream lolz_hlte_defconfig
        "CONFIG_SCHED_DEBUG": None,
        "CONFIG_DEBUG_GPIO": None,
        "CONFIG_GPIO_QPNP_PIN_DEBUG": None,
        "CONFIG_SCSI_LOGGING": None,
        "CONFIG_MMC_PERF_PROFILING": None,
        "CONFIG_MMC_BLOCK_TEST": None,
        "CONFIG_KEYS_DEBUG_PROC_KEYS": None,
    }
    appends = [
        "CONFIG_KSU",
        "CONFIG_KSU_DEBUG",
        "CONFIG_KSU_TRACEPOINT_HOOK",
        "CONFIG_KSU_MANUAL_HOOK",
        "CONFIG_KSU_MANUAL_HOOK_AUTO_SETUID_HOOK",
        "CONFIG_KSU_MANUAL_HOOK_AUTO_INITRC_HOOK",
        "CONFIG_KSU_MANUAL_HOOK_AUTO_INPUT_HOOK",
        "CONFIG_KSU_MULTI_MANAGER_SUPPORT",
        "CONFIG_ADRENO_IDLER",
        "CONFIG_IOSCHED_ZEN",
        "CONFIG_DEFAULT_ZEN",
        "CONFIG_DEFAULT_CUBIC",
        "CONFIG_DEFAULT_WESTWOOD",
    ]
    new_lines, _ = _set_defconfig_symbols(lines, updates, appends)
    with open(p, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(new_lines) + "\n")
    print(f"[ok]   lolz_hlte_defconfig patched ({len(updates)} symbols) -> {p}")


def _patch_bakasu_write_once(kernel_root):
    kc = os.path.join(kernel_root, "KernelSU", "kernel", "compat", "kernel_compat.h")
    if os.path.isfile(kc):
        with open(kc, "r", encoding="utf-8") as f:
            kctxt = f.read()
        old = "#define ksu_get_uid_t(x) *(unsigned int *)&(x)"
        new = "#define ksu_get_uid_t(x) (x)"
        if old in kctxt:
            kctxt = kctxt.replace(old, new, 1)
            with open(kc, "w", encoding="utf-8", newline="\n") as f:
                f.write(kctxt)
            print(f"[ok]   kernel_compat.h ksu_get_uid_t inline fix -> {kc}")

    p = os.path.join(kernel_root, "KernelSU", "kernel", "manager", "manager_identity.h")
    if not os.path.isfile(p):
        return
    with open(p, "r", encoding="utf-8") as f:
        txt = f.read()
    if "WRITE_ONCE(" in txt and "#ifndef WRITE_ONCE" not in txt:
        compat = (
            "#ifndef WRITE_ONCE\n"
            "#define WRITE_ONCE(x, val) (ACCESS_ONCE(x) = (val))\n"
            "#endif\n"
            "#ifndef READ_ONCE\n"
            "#define READ_ONCE(x) ACCESS_ONCE(x)\n"
            "#endif\n\n"
        )
        marker = "#pragma once"
        if marker in txt:
            txt = txt.replace(marker, marker + "\n\n" + compat, 1)
        else:
            txt = compat + txt
        with open(p, "w", encoding="utf-8", newline="\n") as f:
            f.write(txt)
        print(f"[ok]   manager_identity.h WRITE_ONCE/READ_ONCE compat -> {p}")

    lh = os.path.join(kernel_root, "KernelSU", "kernel", "hook", "lsm_hooks.c")
    if os.path.isfile(lh):
        with open(lh, "r", encoding="utf-8") as f:
            lhtxt = f.read()
        if "stop_machine(" in lhtxt and "<linux/stop_machine.h>" not in lhtxt:
            lhtxt = "#include <linux/stop_machine.h>\n" + lhtxt
            with open(lh, "w", encoding="utf-8", newline="\n") as f:
                f.write(lhtxt)
            print(f"[ok]   lsm_hooks.c include <linux/stop_machine.h> -> {lh}")


def main():
    if len(sys.argv) != 2:
        print(f"usage: {sys.argv[0]} <kernel_root>", file=sys.stderr)
        sys.exit(2)

    kernel_root = os.path.abspath(sys.argv[1])
    wire_drivers(kernel_root)
    patch_preinit_runner_mk(kernel_root)
    patch_sucompat_c(kernel_root)
    try:
        patch_kernel_compat_h(kernel_root)
    except RuntimeError as exc:
        print(f"[skip] kernel_compat.h kmemdup_nul backport not applicable: {exc}")
    patch_throne_tracker_c(kernel_root)
    _patch_bakasu_write_once(kernel_root)
    patch_ksud_integration_c(kernel_root)
    patch_lsm_hooks_c(kernel_root)

    _patch_lolz_exec_c(kernel_root)
    _patch_lolz_open_c(kernel_root)
    _patch_lolz_stat_c(kernel_root)
    _patch_lolz_sys_c(kernel_root)
    patch_read_write_c(kernel_root)
    patch_proc_cmdline_c(kernel_root)

    patch_boeffla_wl_blocker_c(kernel_root)
    patch_bcmdhd_power(kernel_root)
    patch_lolz_defconfig(kernel_root)
    print("ALL lolz_rebase + BakaSU + OneUI2 patches applied cleanly.")


if __name__ == "__main__":
    main()
