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
        "CONFIG_KSU_MANUAL_HOOK_AUTO_INITRC_HOOK": "# CONFIG_KSU_MANUAL_HOOK_AUTO_INITRC_HOOK is not set",
        "CONFIG_KSU_MANUAL_HOOK_AUTO_INPUT_HOOK": "CONFIG_KSU_MANUAL_HOOK_AUTO_INPUT_HOOK=y",
        "CONFIG_KSU_MULTI_MANAGER_SUPPORT": "CONFIG_KSU_MULTI_MANAGER_SUPPORT=y",
        # magic_mount_rs sets security.selinux xattrs on tmpfs
        "CONFIG_TMPFS_XATTR": "CONFIG_TMPFS_XATTR=y",
        "CONFIG_TMPFS_POSIX_ACL": "CONFIG_TMPFS_POSIX_ACL=y",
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


def patch_proc_cmdline_c(kernel_root: str) -> None:
    """Spoof Knox warranty_bit=0 and verified/locked boot flags in /proc/cmdline for userspace."""
    cmdline_c = os.path.join(kernel_root, "fs", "proc", "cmdline.c")
    old = """#include <linux/fs.h>
#include <linux/init.h>
#include <linux/proc_fs.h>
#include <linux/seq_file.h>

static int cmdline_proc_show(struct seq_file *m, void *v)
{
\tseq_printf(m, "%s\\n", saved_command_line);
\treturn 0;
}

static int cmdline_proc_open(struct inode *inode, struct file *file)
{
\treturn single_open(file, cmdline_proc_show, NULL);
}

static const struct file_operations cmdline_proc_fops = {
\t.open\t\t= cmdline_proc_open,
\t.read\t\t= seq_read,
\t.llseek\t\t= seq_lseek,
\t.release\t= single_release,
};

static int __init proc_cmdline_init(void)
{
\tproc_create("cmdline", 0, NULL, &cmdline_proc_fops);
\treturn 0;
}"""
    new = """#include <linux/fs.h>
#include <linux/init.h>
#include <linux/proc_fs.h>
#include <linux/seq_file.h>
#include <linux/string.h>
#include <asm/setup.h>

static char new_command_line[COMMAND_LINE_SIZE + 256];

static void __init nyx_patch_cmdline_flag(char *buf, size_t bufsz,
\t\t\t\t\t  const char *key, const char *val,
\t\t\t\t\t  int append_if_missing)
{
\tsize_t key_len = strlen(key);
\tsize_t val_len = strlen(val);
\tchar *p = buf;
\tint found = 0;

\twhile ((p = strstr(p, key)) != NULL) {
\t\tchar *end;
\t\tsize_t cur_len, old_val_len, tail_len, new_len;

\t\tif (p != buf && p[-1] != ' ') {
\t\t\tp += key_len;
\t\t\tcontinue;
\t\t}

\t\tfound = 1;
\t\tend = strchr(p + key_len, ' ');
\t\tif (!end)
\t\t\tend = p + strlen(p);

\t\tcur_len = strlen(buf);
\t\told_val_len = (size_t)(end - (p + key_len));
\t\ttail_len = strlen(end);
\t\tnew_len = cur_len - old_val_len + val_len;
\t\tif (new_len < bufsz) {
\t\t\tmemmove(p + key_len + val_len, end, tail_len + 1);
\t\t\tmemcpy(p + key_len, val, val_len);
\t\t\tp += key_len + val_len;
\t\t} else {
\t\t\tp = end;
\t\t}
\t}

\tif (!found && append_if_missing) {
\t\tsize_t cur_len = strlen(buf);
\t\tsize_t sep = cur_len > 0 ? 1 : 0;

\t\tif (cur_len + sep + key_len + val_len < bufsz) {
\t\t\tif (sep)
\t\t\t\tbuf[cur_len++] = ' ';
\t\t\tmemcpy(buf + cur_len, key, key_len);
\t\t\tcur_len += key_len;
\t\t\tmemcpy(buf + cur_len, val, val_len);
\t\t\tbuf[cur_len + val_len] = '\\0';
\t\t}
\t}
}

static int cmdline_proc_show(struct seq_file *m, void *v)
{
\tseq_printf(m, "%s\\n", new_command_line);
\treturn 0;
}

static int cmdline_proc_open(struct inode *inode, struct file *file)
{
\treturn single_open(file, cmdline_proc_show, NULL);
}

static const struct file_operations cmdline_proc_fops = {
\t.open\t\t= cmdline_proc_open,
\t.read\t\t= seq_read,
\t.llseek\t\t= seq_lseek,
\t.release\t= single_release,
};

static int __init proc_cmdline_init(void)
{
\tstrlcpy(new_command_line, saved_command_line, sizeof(new_command_line));
\tnyx_patch_cmdline_flag(new_command_line, sizeof(new_command_line),
\t\t\t       "androidboot.warranty_bit=", "0", 1);
\tnyx_patch_cmdline_flag(new_command_line, sizeof(new_command_line),
\t\t\t       "warranty_bit=", "0", 0);
\tnyx_patch_cmdline_flag(new_command_line, sizeof(new_command_line),
\t\t\t       "androidboot.verifiedbootstate=", "green", 1);
\tnyx_patch_cmdline_flag(new_command_line, sizeof(new_command_line),
\t\t\t       "androidboot.flash.locked=", "1", 1);
\tnyx_patch_cmdline_flag(new_command_line, sizeof(new_command_line),
\t\t\t       "androidboot.veritymode=", "enforcing", 1);
\tnyx_patch_cmdline_flag(new_command_line, sizeof(new_command_line),
\t\t\t       "androidboot.vbmeta.device_state=", "locked", 0);
\tnyx_patch_cmdline_flag(new_command_line, sizeof(new_command_line),
\t\t\t       "buildvariant=", "user", 0);
\tproc_create("cmdline", 0, NULL, &cmdline_proc_fops);
\treturn 0;
}"""
    replace_exact(
        cmdline_c,
        old,
        new,
        "fs/proc/cmdline.c Knox 0x0 + verified boot spoof",
        optional_if_present="nyx_patch_cmdline_flag",
    )


def patch_ksud_integration_c(kernel_root: str) -> None:
    """One UI 2.0 (s5port) PID 1 comm is "init.real"; also fix ARM32 stat64 st_size stack overflow."""
    ksud_c = os.path.join(kernel_root, "KernelSU", "kernel", "runtime", "ksud_integration.c")
    replace_exact(
        ksud_c,
        """static bool is_init_rc(struct file *fp)
{
    if (strcmp(current->comm, "init")) {""",
        """static bool is_init_rc(struct file *fp)
{
    if (strcmp(current->comm, "init") && strcmp(current->comm, "init.real")) {""",
        "ksud_integration.c is_init_rc init.real",
    )
    replace_exact(
        ksud_c,
        "    long size, new_size;\n    size_t extra = ksu_rc_len + module_rc_len;\n    size_t len;\n",
        "    long long size = 0, new_size = 0;\n    size_t extra = ksu_rc_len + module_rc_len;\n    size_t len;\n",
        "ksud_integration.c stat64 long long st_size",
    )
    replace_exact(
        ksud_c,
        'pr_info("%s: adding rc len: %ld -> %ld (static=%zu module=%zu)\\n", __func__, size, new_size,',
        'pr_info("%s: adding rc len: %lld -> %lld (static=%zu module=%zu)\\n", __func__, size, new_size,',
        "ksud_integration.c stat64 %lld format",
    )


def patch_lsm_hooks_c(kernel_root: str) -> None:
    lsm_c = os.path.join(kernel_root, "KernelSU", "kernel", "hook", "lsm_hooks.c")
    replace_exact(
        lsm_c,
        """    if (strcmp(current->comm, "init")) {
        // we are only interested in `init` process""",
        """    if (strcmp(current->comm, "init") && strcmp(current->comm, "init.real")) {
        // we are only interested in `init` process""",
        "lsm_hooks.c key_permission init.real",
    )


def patch_read_write_c(kernel_root: str) -> None:
    """Manual init.rc read hook (avoids stop_machine() file_permission LSM path on 3.4)."""
    rw_c = os.path.join(kernel_root, "fs", "read_write.c")
    replace_exact(
        rw_c,
        """SYSCALL_DEFINE3(read, unsigned int, fd, char __user *, buf, size_t, count)
{
\tstruct file *file;
\tssize_t ret = -EBADF;
\tint fput_needed;
""",
        """#ifdef CONFIG_KSU_MANUAL_HOOK
extern bool ksu_init_rc_hook __read_mostly;
extern int ksu_handle_sys_read(unsigned int fd, char __user **buf_ptr,
\t\t\t       size_t *count_ptr);
#endif

SYSCALL_DEFINE3(read, unsigned int, fd, char __user *, buf, size_t, count)
{
\tstruct file *file;
\tssize_t ret = -EBADF;
\tint fput_needed;

#ifdef CONFIG_KSU_MANUAL_HOOK
\tif (unlikely(ksu_init_rc_hook))
\t\tksu_handle_sys_read(fd, &buf, &count);
#endif
""",
        "fs/read_write.c sys_read hook",
        optional_if_present="ksu_handle_sys_read(fd, &buf, &count);",
    )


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
    patch_ksud_integration_c(kernel_root)
    patch_lsm_hooks_c(kernel_root)
    patch_read_write_c(kernel_root)
    patch_proc_cmdline_c(kernel_root)
    scripts_dir = os.path.dirname(os.path.abspath(__file__))
    if scripts_dir not in sys.path:
        sys.path.insert(0, scripts_dir)
    from patch_hlte_battery import patch_battery_tweaks

    patch_battery_tweaks(kernel_root)
    patch_defconfig(kernel_root, args.localversion)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
