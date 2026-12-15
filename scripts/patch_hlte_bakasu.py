#!/usr/bin/env python3
"""Integrate BakaSU (ReSukiSU) manual hooks into LineageOS msm8974 (hlte) 3.4 kernel."""

import argparse
import os
import re
import sys


def replace_exact(path: str, old: str, new: str, label: str, optional_if_present: str | None = None) -> None:
    with open(path, "r", encoding="utf-8") as f:
        text = f.read()

    if new in text or (optional_if_present and optional_if_present in text):
        print(f"[skip] {label} already applied in {path}")
        return

    count = text.count(old)
    if count != 1:
        raise RuntimeError(f"Expected 1 match for {label} in {path}, found {count}")

    with open(path, "w", encoding="utf-8") as f:
        f.write(text.replace(old, new, 1))
    print(f"[ok]   {label} -> {path}")


def wire_drivers(kernel_root: str) -> None:
    ksu_kernel_dir = os.path.join(kernel_root, "KernelSU", "kernel")
    if not os.path.isdir(ksu_kernel_dir):
        raise RuntimeError(f"Missing {ksu_kernel_dir}; clone Baka-SU/BakaSU into KernelSU first")

    drivers_dir = os.path.join(kernel_root, "drivers")
    symlink_path = os.path.join(drivers_dir, "kernelsu")
    if os.path.lexists(symlink_path):
        os.unlink(symlink_path)
    os.symlink("../KernelSU/kernel", symlink_path)
    print(f"[ok]   symlink {symlink_path} -> ../KernelSU/kernel")

    drivers_mk = os.path.join(drivers_dir, "Makefile")
    with open(drivers_mk, "r", encoding="utf-8") as f:
        mk_text = f.read()
    if "kernelsu/" not in mk_text:
        with open(drivers_mk, "a", encoding="utf-8") as f:
            if not mk_text.endswith("\n"):
                f.write("\n")
            f.write("obj-$(CONFIG_KSU) += kernelsu/\n")
        print(f"[ok]   added kernelsu/ to {drivers_mk}")
    else:
        print(f"[skip] kernelsu/ already in {drivers_mk}")

    drivers_kc = os.path.join(drivers_dir, "Kconfig")
    with open(drivers_kc, "r", encoding="utf-8") as f:
        kc_text = f.read()
    entry = 'source "drivers/kernelsu/Kconfig"'
    if entry not in kc_text:
        idx = kc_text.rfind("endmenu")
        if idx == -1:
            raise RuntimeError(f"Could not find 'endmenu' in {drivers_kc}")
        updated = kc_text[:idx] + entry + "\n" + kc_text[idx:]
        with open(drivers_kc, "w", encoding="utf-8") as f:
            f.write(updated)
        print(f"[ok]   added {entry} to {drivers_kc}")
    else:
        print(f"[skip] {entry} already in {drivers_kc}")


def patch_preinit_runner_mk(kernel_root: str) -> None:
    """Allow ld.lld fallback for preinit runner without switching the 3.4 kernel linker to lld."""
    mk_path = os.path.join(
        kernel_root, "KernelSU", "kernel", "tools", "code_generation", "preinit_runner", "preinit_runner.mk"
    )
    old = """ifneq ($(shell $(LD) -z noseparate-code -v 2>/dev/null),)
KSU_RUNNER_LD := $(LD)
else ifneq ($(LLVM),)
KSU_RUNNER_LD := ld.lld
else
KSU_RUNNER_LD := $(CROSS_COMPILE)ld
endif"""
    new = """ifneq ($(shell $(LD) -z noseparate-code -v 2>/dev/null),)
KSU_RUNNER_LD := $(LD)
else ifneq ($(LLVM),)
KSU_RUNNER_LD := ld.lld
else ifneq ($(shell command -v ld.lld 2>/dev/null),)
KSU_RUNNER_LD := ld.lld
else
KSU_RUNNER_LD := $(CROSS_COMPILE)ld
endif"""
    replace_exact(
        mk_path,
        old,
        new,
        "preinit_runner ld.lld fallback",
        optional_if_present="shell command -v ld.lld",
    )


def patch_sucompat_c(kernel_root: str) -> None:
    """Guard 3.7+ struct filename execveat wrappers that do not exist in Linux 3.4."""
    sucompat_c = os.path.join(kernel_root, "KernelSU", "kernel", "feature", "sucompat.c")
    old = """int ksu_handle_execveat(int *fd, struct filename **filename_ptr, void *argv, void *envp, int *flags)
{
    struct filename *filename;
    filename = *filename_ptr;
    if (IS_ERR(filename)) {
        return -EINVAL;
    }

    return ksu_handle_execve_common(fd, &filename->name, argv, envp, flags);
}

int ksu_handle_post_execveat(int *fd, struct filename **filename_ptr, void *argv, void *envp, int *flags, int *retval)
{
    struct filename *filename;
    filename = *filename_ptr;
    if (IS_ERR(filename)) {
        return -EINVAL;
    }

    return ksu_handle_post_execve_common(fd, &filename->name, argv, envp, flags, retval);
}"""
    new = """#if LINUX_VERSION_CODE >= KERNEL_VERSION(3, 7, 0)
int ksu_handle_execveat(int *fd, struct filename **filename_ptr, void *argv, void *envp, int *flags)
{
    struct filename *filename;
    filename = *filename_ptr;
    if (IS_ERR(filename)) {
        return -EINVAL;
    }

    return ksu_handle_execve_common(fd, &filename->name, argv, envp, flags);
}

int ksu_handle_post_execveat(int *fd, struct filename **filename_ptr, void *argv, void *envp, int *flags, int *retval)
{
    struct filename *filename;
    filename = *filename_ptr;
    if (IS_ERR(filename)) {
        return -EINVAL;
    }

    return ksu_handle_post_execve_common(fd, &filename->name, argv, envp, flags, retval);
}
#endif"""
    replace_exact(
        sucompat_c,
        old,
        new,
        "sucompat.c Linux 3.4 struct filename guard",
        optional_if_present="LINUX_VERSION_CODE >= KERNEL_VERSION(3, 7, 0)",
    )


def patch_kernel_compat_h(kernel_root: str) -> None:
    """Backport kmemdup_nul (added in Linux 4.15) for selinux_hide on Linux 3.4."""
    compat_h = os.path.join(kernel_root, "KernelSU", "kernel", "compat", "kernel_compat.h")
    old = """#if LINUX_VERSION_CODE < KERNEL_VERSION(4, 18, 0) && !defined(KSU_COMPAT_HAS_AUDIT_CONTEXT)
static inline struct audit_context *audit_context(void)
{
    return current->audit_context;
}
#endif

#endif"""
    new = """#if LINUX_VERSION_CODE < KERNEL_VERSION(4, 18, 0) && !defined(KSU_COMPAT_HAS_AUDIT_CONTEXT)
static inline struct audit_context *audit_context(void)
{
    return current->audit_context;
}
#endif

#if LINUX_VERSION_CODE < KERNEL_VERSION(4, 15, 0)
#include <linux/slab.h>
static inline char *kmemdup_nul(const char *s, size_t len, gfp_t gfp)
{
    char *buf;

    if (!s)
        return NULL;

    buf = kmalloc(len + 1, gfp);
    if (buf) {
        memcpy(buf, s, len);
        buf[len] = '\\0';
    }
    return buf;
}
#endif

#endif"""
    replace_exact(
        compat_h,
        old,
        new,
        "kernel_compat.h kmemdup_nul backport",
        optional_if_present="kmemdup_nul(",
    )


def patch_stat_c(kernel_root: str) -> None:
    stat_c = os.path.join(kernel_root, "fs", "stat.c")

    replace_exact(
        stat_c,
        "#if !defined(__ARCH_WANT_STAT64) || defined(__ARCH_WANT_SYS_NEWFSTATAT)\n",
        """#ifdef CONFIG_KSU_MANUAL_HOOK
__attribute__((hot))
extern int ksu_handle_stat(int *dfd, const char __user **filename_user, int *flags);
extern void ksu_handle_newfstat_ret(unsigned int *fd, struct stat __user **statbuf_ptr);
#if defined(__ARCH_WANT_STAT64) || defined(__ARCH_WANT_COMPAT_STAT64)
extern void ksu_handle_fstat64_ret(unsigned long *fd, struct stat64 __user **statbuf_ptr);
#endif
#endif

#if !defined(__ARCH_WANT_STAT64) || defined(__ARCH_WANT_SYS_NEWFSTATAT)\n""",
        "fs/stat.c declarations",
        optional_if_present="extern void ksu_handle_fstat64_ret(",
    )

    replace_exact(
        stat_c,
        """SYSCALL_DEFINE4(newfstatat, int, dfd, const char __user *, filename,
		struct stat __user *, statbuf, int, flag)
{
	struct kstat stat;
	int error;

	error = vfs_fstatat(dfd, filename, &stat, flag);""",
        """SYSCALL_DEFINE4(newfstatat, int, dfd, const char __user *, filename,
		struct stat __user *, statbuf, int, flag)
{
	struct kstat stat;
	int error;

#ifdef CONFIG_KSU_MANUAL_HOOK
	ksu_handle_stat(&dfd, &filename, &flag);
#endif
	error = vfs_fstatat(dfd, filename, &stat, flag);""",
        "fs/stat.c newfstatat hook",
    )

    replace_exact(
        stat_c,
        """SYSCALL_DEFINE2(newfstat, unsigned int, fd, struct stat __user *, statbuf)
{
	struct kstat stat;
	int error = vfs_fstat(fd, &stat);

	if (!error)
		error = cp_new_stat(&stat, statbuf);

	return error;
}""",
        """SYSCALL_DEFINE2(newfstat, unsigned int, fd, struct stat __user *, statbuf)
{
	struct kstat stat;
	int error = vfs_fstat(fd, &stat);

	if (!error)
		error = cp_new_stat(&stat, statbuf);

#ifdef CONFIG_KSU_MANUAL_HOOK
	ksu_handle_newfstat_ret(&fd, &statbuf);
#endif
	return error;
}""",
        "fs/stat.c newfstat return hook",
    )

    replace_exact(
        stat_c,
        """SYSCALL_DEFINE2(fstat64, unsigned long, fd, struct stat64 __user *, statbuf)
{
	struct kstat stat;
	int error = vfs_fstat(fd, &stat);

	if (!error)
		error = cp_new_stat64(&stat, statbuf);

	return error;
}

SYSCALL_DEFINE4(fstatat64, int, dfd, const char __user *, filename,
		struct stat64 __user *, statbuf, int, flag)
{
	struct kstat stat;
	int error;

	error = vfs_fstatat(dfd, filename, &stat, flag);""",
        """SYSCALL_DEFINE2(fstat64, unsigned long, fd, struct stat64 __user *, statbuf)
{
	struct kstat stat;
	int error = vfs_fstat(fd, &stat);

	if (!error)
		error = cp_new_stat64(&stat, statbuf);

#ifdef CONFIG_KSU_MANUAL_HOOK
	ksu_handle_fstat64_ret(&fd, &statbuf);
#endif
	return error;
}

SYSCALL_DEFINE4(fstatat64, int, dfd, const char __user *, filename,
		struct stat64 __user *, statbuf, int, flag)
{
	struct kstat stat;
	int error;

#ifdef CONFIG_KSU_MANUAL_HOOK
	ksu_handle_stat(&dfd, &filename, &flag);
#endif
	error = vfs_fstatat(dfd, filename, &stat, flag);""",
        "fs/stat.c fstat64/fstatat64 hooks",
    )


def patch_open_c(kernel_root: str) -> None:
    open_c = os.path.join(kernel_root, "fs", "open.c")
    replace_exact(
        open_c,
        """SYSCALL_DEFINE3(faccessat, int, dfd, const char __user *, filename, int, mode)
{
	const struct cred *old_cred;
	struct cred *override_cred;
	struct path path;
	struct inode *inode;
	struct vfsmount *mnt;
	int res;

	if (mode & ~S_IRWXO)	/* where's F_OK, X_OK, W_OK, R_OK? */""",
        """#ifdef CONFIG_KSU_MANUAL_HOOK
__attribute__((hot))
extern int ksu_handle_faccessat(int *dfd, const char __user **filename_user,
				int *mode, int *flags);
#endif

SYSCALL_DEFINE3(faccessat, int, dfd, const char __user *, filename, int, mode)
{
	const struct cred *old_cred;
	struct cred *override_cred;
	struct path path;
	struct inode *inode;
	struct vfsmount *mnt;
	int res;

#ifdef CONFIG_KSU_MANUAL_HOOK
	ksu_handle_faccessat(&dfd, &filename, &mode, NULL);
#endif
	if (mode & ~S_IRWXO)	/* where's F_OK, X_OK, W_OK, R_OK? */""",
        "fs/open.c faccessat hook",
        optional_if_present="ksu_handle_faccessat(&dfd,",
    )


def patch_sys_c(kernel_root: str) -> None:
    sys_c = os.path.join(kernel_root, "kernel", "sys.c")
    replace_exact(
        sys_c,
        """SYSCALL_DEFINE4(reboot, int, magic1, int, magic2, unsigned int, cmd,
		void __user *, arg)
{
	char buffer[256];
	int ret = 0;

	/* We only trust the superuser with rebooting the system. */""",
        """#ifdef CONFIG_KSU_MANUAL_HOOK
extern int ksu_handle_sys_reboot(int magic1, int magic2, unsigned int cmd,
				 void __user **arg);
#endif

SYSCALL_DEFINE4(reboot, int, magic1, int, magic2, unsigned int, cmd,
		void __user *, arg)
{
	char buffer[256];
	int ret = 0;

#ifdef CONFIG_KSU_MANUAL_HOOK
	ksu_handle_sys_reboot(magic1, magic2, cmd, &arg);
#endif
	/* We only trust the superuser with rebooting the system. */""",
        "kernel/sys.c reboot hook",
        optional_if_present="ksu_handle_sys_reboot(magic1,",
    )


def patch_exec_c(kernel_root: str) -> None:
    exec_c = os.path.join(kernel_root, "fs", "exec.c")

    replace_exact(
        exec_c,
        """static int do_execve_common(const char *filename,
				struct user_arg_ptr argv,
				struct user_arg_ptr envp,
				struct pt_regs *regs)
{
	struct linux_binprm *bprm;
	struct file *file;
	struct files_struct *displaced;
	bool clear_in_exec;
	int retval;
	const struct cred *cred = current_cred();
	bool is_su;""",
        """#ifdef CONFIG_KSU_MANUAL_HOOK
__attribute__((hot))
extern int ksu_handle_execve_common(int *fd, const char **filename_ptr,
				    void *argv, void *envp, int *flags);
__attribute__((hot))
extern int ksu_handle_post_execve_common(int *fd, const char **filename,
					 void *argv, void *envp, int *flags,
					 int *retval);
#endif

static int do_execve_common(const char *filename,
				struct user_arg_ptr argv,
				struct user_arg_ptr envp,
				struct pt_regs *regs)
{
	struct linux_binprm *bprm;
	struct file *file;
	struct files_struct *displaced;
	bool clear_in_exec;
	int retval;
	const struct cred *cred = current_cred();
	bool is_su;

#ifdef CONFIG_KSU_MANUAL_HOOK
	ksu_handle_execve_common((int *)AT_FDCWD, &filename, &argv, &envp, 0);
#endif""",
        "fs/exec.c do_execve_common entry hook",
        optional_if_present="ksu_handle_execve_common((int *)AT_FDCWD,",
    )

    replace_exact(
        exec_c,
        """	/* execve succeeded */
	current->fs->in_exec = 0;
	current->in_execve = 0;
	acct_update_integrals(current);
	free_bprm(bprm);
	if (displaced)
		put_files_struct(displaced);
	return retval;""",
        """	/* execve succeeded */
	current->fs->in_exec = 0;
	current->in_execve = 0;
	acct_update_integrals(current);
	free_bprm(bprm);
	if (displaced)
		put_files_struct(displaced);
#ifdef CONFIG_KSU_MANUAL_HOOK
	ksu_handle_post_execve_common((int *)AT_FDCWD, &filename, &argv, &envp, 0, &retval);
#endif
	return retval;""",
        "fs/exec.c do_execve_common post-execve hook",
        optional_if_present="ksu_handle_post_execve_common((int *)AT_FDCWD,",
    )

    # Guard against manual_hook_check.mk deprecated whole-word rejections
    with open(exec_c, "r", encoding="utf-8") as f:
        exec_text = f.read()
    for deprecated in ("ksu_handle_execve", "ksu_handle_post_execve"):
        if re.search(rf"\b{deprecated}\b", exec_text):
            raise RuntimeError(f"Deprecated symbol {deprecated} matched as whole word in {exec_c}")


def patch_throne_tracker_c(kernel_root: str) -> None:
    """Fallback to baked /system/app/BakaSU/BakaSU.apk when no /data/app manager exists."""
    throne_c = os.path.join(kernel_root, "KernelSU", "kernel", "manager", "throne_tracker.c")
    replace_exact(
        throne_c,
        """    pr_info("Searching for manager(s)...\\n");
    search_manager("/data/app", 2, &uid_list);
    pr_info("Manager search finished\\n");""",
        """    pr_info("Searching for manager(s)...\\n");
    search_manager("/data/app", 2, &uid_list);
#ifndef CONFIG_KSU_DISABLE_MANAGER
    {
        static char sys_apk[] = "/system/app/BakaSU/BakaSU.apk";
        struct path sys_path;
        u8 sys_sig_idx = 0;

        if (!ksu_has_manager() && kern_path(sys_apk, LOOKUP_FOLLOW, &sys_path) == 0) {
            path_put(&sys_path);
            if (is_manager_apk(sys_apk, &sys_sig_idx)) {
                struct uid_data *np_sys;

                list_for_each_entry (np_sys, &uid_list, list) {
                    if (strncmp(np_sys->package, "com.resukisu.resukisu", KSU_MAX_PACKAGE_NAME) == 0) {
                        pr_info("Crowning system manager: %s uid=%d, signature_index=%d\\n",
                                np_sys->package, np_sys->uid, sys_sig_idx);
                        ksu_register_manager(np_sys->uid, sys_sig_idx);
                        break;
                    }
                }
            }
        }
    }
#endif
    pr_info("Manager search finished\\n");""",
        "KernelSU throne_tracker.c /system/app/BakaSU fallback",
        optional_if_present="Crowning system manager:",
    )


def patch_defconfig(kernel_root: str, localversion: str = "-Nyx-hlte") -> None:
    if any(ch in localversion for ch in ('"', "\n", "\r")):
        raise ValueError(f"Invalid localversion: {localversion!r}")

    defconfig = os.path.join(kernel_root, "arch", "arm", "configs", "lineage_hlte_bcm2079x_defconfig")
    with open(defconfig, "r", encoding="utf-8") as f:
        lines = f.read().splitlines()

    desired = {
        "CONFIG_LOCALVERSION": f'CONFIG_LOCALVERSION="{localversion}"',
        "CONFIG_LOCALVERSION_AUTO": "# CONFIG_LOCALVERSION_AUTO is not set",
        "CONFIG_KSU": "CONFIG_KSU=y",
        "CONFIG_KSU_TRACEPOINT_HOOK": "# CONFIG_KSU_TRACEPOINT_HOOK is not set",
        "CONFIG_KSU_MANUAL_HOOK": "CONFIG_KSU_MANUAL_HOOK=y",
        "CONFIG_KSU_MANUAL_HOOK_AUTO_SETUID_HOOK": "CONFIG_KSU_MANUAL_HOOK_AUTO_SETUID_HOOK=y",
        "CONFIG_KSU_MANUAL_HOOK_AUTO_INITRC_HOOK": "CONFIG_KSU_MANUAL_HOOK_AUTO_INITRC_HOOK=y",
        "CONFIG_KSU_MANUAL_HOOK_AUTO_INPUT_HOOK": "CONFIG_KSU_MANUAL_HOOK_AUTO_INPUT_HOOK=y",
        "CONFIG_KSU_MULTI_MANAGER_SUPPORT": "CONFIG_KSU_MULTI_MANAGER_SUPPORT=y",
    }

    filtered = []
    for line in lines:
        key = None
        if line.startswith("# CONFIG_") and line.endswith(" is not set"):
            key = line[2:].split(" ", 1)[0]
        elif line.startswith("CONFIG_") and "=" in line:
            key = line.split("=", 1)[0]
        if key in desired:
            continue
        filtered.append(line)

    filtered.extend(desired.values())
    with open(defconfig, "w", encoding="utf-8") as f:
        f.write("\n".join(filtered) + "\n")
    print(f"[ok]   updated BakaSU + localversion ({localversion}) options in {defconfig}")


def main() -> int:
    argv = []
    i = 1
    while i < len(sys.argv):
        if sys.argv[i] == "--localversion" and i + 1 < len(sys.argv):
            argv.append(f"--localversion={sys.argv[i + 1]}")
            i += 2
        else:
            argv.append(sys.argv[i])
            i += 1

    parser = argparse.ArgumentParser(description="Patch hlte msm8974 kernel for BakaSU.")
    parser.add_argument("kernel_root", help="Path to kernel source root")
    parser.add_argument(
        "--localversion",
        default="-Nyx-hlte",
        help="CONFIG_LOCALVERSION string (default: -Nyx-hlte)",
    )
    args = parser.parse_args(argv)

    kernel_root = os.path.abspath(args.kernel_root)
    wire_drivers(kernel_root)
    patch_preinit_runner_mk(kernel_root)
    patch_sucompat_c(kernel_root)
    patch_kernel_compat_h(kernel_root)
    patch_stat_c(kernel_root)
    patch_open_c(kernel_root)
    patch_sys_c(kernel_root)
    patch_exec_c(kernel_root)
    patch_throne_tracker_c(kernel_root)
    import sys
    scripts_dir = os.path.dirname(os.path.abspath(__file__))
    if scripts_dir not in sys.path:
        sys.path.insert(0, scripts_dir)
    from patch_hlte_battery import patch_battery_tweaks

    patch_battery_tweaks(kernel_root)
    patch_defconfig(kernel_root, args.localversion)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
