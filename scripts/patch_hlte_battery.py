#!/usr/bin/env python3
"""
Apply verified real power/battery optimizations to the Nyx-hlte MSM8974 kernel tree:
  1. Adreno Idler in drivers/devfreq/governor_msm_adreno_tz.c (drops GPU to 27 MHz during light idle).
  2. Boeffla Wakelock Blocker v1.1.0-nyx in drivers/base/power/wakeup.c (sysfs runtime control).
  3. bcmdhd Wi-Fi power optimizations in drivers/net/wireless/bcmdhd/{dhd.h,Makefile}.
  4. lineage_hlte_bcm2079x_defconfig cleanup (Westwood+ TCP, ROW iosched, PM_WAKELOCKS_GC,
     interactive default governor, and removal of runtime debug/profiling bloat).
"""

import argparse
import os
import re
import sys

_SCRIPTS_DIR = os.path.dirname(os.path.abspath(__file__))
if _SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, _SCRIPTS_DIR)

from patch_hlte_bakasu import replace_exact  # noqa: E402


def update_defconfig(kernel_root: str, desired: dict[str, str]) -> None:
    """Update or append Kconfig symbols in lineage_hlte_bcm2079x_defconfig."""
    defcfg = os.path.join(kernel_root, "arch", "arm", "configs", "lineage_hlte_bcm2079x_defconfig")
    with open(defcfg, "r", encoding="utf-8") as f:
        lines = f.read().splitlines()

    seen = set()
    out_lines = []
    key_re = re.compile(r"^(?:#\s+)?(CONFIG_[A-Z0-9_]+)(?:=| is not set$)")
    for line in lines:
        m = key_re.match(line.strip())
        if m and m.group(1) in desired:
            key = m.group(1)
            if key not in seen:
                out_lines.append(desired[key])
                seen.add(key)
        else:
            out_lines.append(line)

    for key, val in desired.items():
        if key not in seen:
            out_lines.append(val)

    with open(defcfg, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(out_lines) + "\n")
    print(f"[ok]   updated {defcfg} with {len(desired)} battery/efficiency Kconfig entries")


def patch_adreno_idler_c(kernel_root: str) -> None:
    """Integrate adreno_idler into msm-adreno-tz so Adreno 330 idles cleanly down to 27 MHz."""
    tz_c = os.path.join(kernel_root, "drivers", "devfreq", "governor_msm_adreno_tz.c")

    replace_exact(
        tz_c,
        """#include <linux/io.h>
#include <linux/ftrace.h>""",
        """#include <linux/io.h>
#include <linux/moduleparam.h>
#include <linux/ftrace.h>""",
        "adreno_idler include moduleparam.h",
        optional_if_present="adreno_idler_should_idle",
    )

    replace_exact(
        tz_c,
        "static DEFINE_SPINLOCK(tz_lock);",
        """static DEFINE_SPINLOCK(tz_lock);

/*
 * adreno_idler (adapted for Nyx-hlte msm-adreno-tz): drops Adreno 330 down to
 * its lowest OPP (27 MHz) during sustained low-workload UI/compositor idle.
 */
static bool adreno_idler_active = true;
static unsigned long adreno_idler_downdifferential = 20;
static unsigned long adreno_idler_idlewait = 20;
static unsigned long adreno_idler_idleworkload = 5000;
static unsigned int adreno_idler_count;

module_param_named(adreno_idler_active, adreno_idler_active, bool, 0664);
module_param_named(adreno_idler_downdifferential, adreno_idler_downdifferential, ulong, 0664);
module_param_named(adreno_idler_idlewait, adreno_idler_idlewait, ulong, 0664);
module_param_named(adreno_idler_idleworkload, adreno_idler_idleworkload, ulong, 0664);

static bool adreno_idler_should_idle(unsigned long sample_busy,
				     unsigned long sample_total,
				     struct devfreq *devfreq,
				     unsigned long *freq)
{
	unsigned long min_freq;
	unsigned int idx;

	if (!adreno_idler_active || !devfreq->profile ||
	    !devfreq->profile->max_state || !devfreq->profile->freq_table) {
		adreno_idler_count = 0;
		return false;
	}

	if (sample_busy < adreno_idler_idleworkload &&
	    (!sample_total ||
	     (u64)sample_busy * 100ULL <=
	     (u64)sample_total * adreno_idler_downdifferential)) {
		if (adreno_idler_count < adreno_idler_idlewait)
			adreno_idler_count++;
		if (adreno_idler_count >= adreno_idler_idlewait) {
			min_freq = devfreq->profile->freq_table[0];
			for (idx = 1; idx < devfreq->profile->max_state; idx++) {
				if (devfreq->profile->freq_table[idx] < min_freq)
					min_freq = devfreq->profile->freq_table[idx];
			}
			if (devfreq->min_freq && min_freq < devfreq->min_freq)
				min_freq = devfreq->min_freq;
			if (devfreq->max_freq && min_freq > devfreq->max_freq)
				min_freq = devfreq->max_freq;
			*freq = min_freq;
			return true;
		}
	} else {
		adreno_idler_count = 0;
	}

	return false;
}""",
        "adreno_idler tunables & helper",
        optional_if_present="adreno_idler_should_idle",
    )

    replace_exact(
        tz_c,
        """\tint norm_cycles;
\tint gpu_percent;""",
        """\tint norm_cycles;
\tint gpu_percent;
\tunsigned long sample_busy = 0;
\tunsigned long sample_total = 0;""",
        "adreno_idler local sample variables",
        optional_if_present="unsigned long sample_busy = 0;",
    )

    replace_exact(
        tz_c,
        """\t\t\t\tpriv->bin.busy_time);
\t}
\tpriv->bin.total_time = 0;
\tpriv->bin.busy_time = 0;""",
        """\t\t\t\tpriv->bin.busy_time);
\t}
\tsample_total = priv->bin.total_time;
\tsample_busy = priv->bin.busy_time;
\tpriv->bin.total_time = 0;
\tpriv->bin.busy_time = 0;""",
        "adreno_idler capture bin sample window",
        optional_if_present="sample_busy = priv->bin.busy_time;",
    )

    replace_exact(
        tz_c,
        """end:
\t*freq = devfreq->profile->freq_table[level];
\treturn 0;""",
        """end:
\t*freq = devfreq->profile->freq_table[level];
\tif (adreno_idler_should_idle(sample_busy, sample_total, devfreq, freq))
\t\t*flag = 0;
\treturn 0;""",
        "adreno_idler hook in tz_get_target_freq",
        optional_if_present="adreno_idler_should_idle(sample_busy,",
    )

    replace_exact(
        tz_c,
        """\tpriv->bus.ram_time = 0;
\treturn 0;
}""",
        """\tpriv->bus.ram_time = 0;
\tadreno_idler_count = 0;
\treturn 0;
}""",
        "adreno_idler reset counter on tz_suspend",
        optional_if_present="adreno_idler_count = 0;\n\treturn 0;\n}",
    )


def patch_boeffla_wl_blocker_c(kernel_root: str) -> None:
    """Add sysfs-configurable Boeffla Wakelock Blocker v1.1.0-nyx to wakeup.c."""
    wk_c = os.path.join(kernel_root, "drivers", "base", "power", "wakeup.c")

    replace_exact(
        wk_c,
        """#include <linux/debugfs.h>
#include <trace/events/power.h>""",
        """#include <linux/debugfs.h>
#include <linux/miscdevice.h>
#include <linux/string.h>
#include <linux/sysfs.h>
#include <trace/events/power.h>""",
        "boeffla_wl_blocker headers",
        optional_if_present="nyx_wl_is_blocked",
    )

    replace_exact(
        wk_c,
        "static DECLARE_WAIT_QUEUE_HEAD(wakeup_count_wait_queue);",
        """static DECLARE_WAIT_QUEUE_HEAD(wakeup_count_wait_queue);

#define NYX_WL_VERSION\t\t"1.1.0-nyx"
#define NYX_WL_MAX_ENTRIES\t32
#define NYX_WL_NAME_LEN\t\t64
#define NYX_WL_BUF_LEN\t\t512

static DEFINE_SPINLOCK(wl_blocker_lock);
static char wl_blocker_list[NYX_WL_BUF_LEN] = "";
static char wl_blocker_tokens[NYX_WL_MAX_ENTRIES][NYX_WL_NAME_LEN];
static int wl_blocker_count;

static bool nyx_wl_is_blocked(const char *name)
{
\tunsigned long flags;
\tint i;
\tbool blocked = false;

\tif (!name)
\t\treturn false;

\tspin_lock_irqsave(&wl_blocker_lock, flags);
\tfor (i = 0; i < wl_blocker_count; i++) {
\t\tif (!strcmp(name, wl_blocker_tokens[i])) {
\t\t\tblocked = true;
\t\t\tbreak;
\t\t}
\t}
\tspin_unlock_irqrestore(&wl_blocker_lock, flags);
\treturn blocked;
}

static void nyx_wl_rebuild_tokens(const char *src)
{
\tchar tmp[NYX_WL_BUF_LEN];
\tchar *cur = tmp;
\tchar *tok;
\tunsigned long flags;
\tint count = 0;
\tint pos = 0;
\tint i;

\tstrlcpy(tmp, src, sizeof(tmp));

\tspin_lock_irqsave(&wl_blocker_lock, flags);
\twl_blocker_count = 0;
\twl_blocker_list[0] = '\\0';

\twhile ((tok = strsep(&cur, ";")) != NULL) {
\t\ttok = strim(tok);
\t\tif (!tok[0])
\t\t\tcontinue;
\t\tif (count >= NYX_WL_MAX_ENTRIES)
\t\t\tbreak;
\t\tstrlcpy(wl_blocker_tokens[count], tok, NYX_WL_NAME_LEN);
\t\tcount++;
\t}
\twl_blocker_count = count;

\tfor (i = 0; i < count; i++) {
\t\tpos += scnprintf(wl_blocker_list + pos,
\t\t\t\t sizeof(wl_blocker_list) - pos,
\t\t\t\t "%s%s", i ? ";" : "",
\t\t\t\t wl_blocker_tokens[i]);
\t}
\tspin_unlock_irqrestore(&wl_blocker_lock, flags);
}""",
        "boeffla_wl_blocker core state & matcher",
        optional_if_present="nyx_wl_is_blocked",
    )

    replace_exact(
        wk_c,
        """static void wakeup_source_report_event(struct wakeup_source *ws)
{
\tws->event_count++;""",
        """static void wakeup_source_deactivate(struct wakeup_source *ws);

static void wakeup_source_report_event(struct wakeup_source *ws)
{
\tif (nyx_wl_is_blocked(ws->name)) {
\t\tif (ws->active)
\t\t\twakeup_source_deactivate(ws);
\t\treturn;
\t}

\tws->event_count++;""",
        "boeffla_wl_blocker filter in wakeup_source_report_event",
        optional_if_present="static void wakeup_source_deactivate(struct wakeup_source *ws);",
    )

    replace_exact(
        wk_c,
        """\twakeup_source_report_event(ws);

\tif (!msec) {""",
        """\twakeup_source_report_event(ws);

\tif (!ws->active)
\t\tgoto unlock;

\tif (!msec) {""",
        "boeffla_wl_blocker skip timer setup when blocked in __pm_wakeup_event",
        optional_if_present="if (!ws->active)\n\t\tgoto unlock;",
    )

    replace_exact(
        wk_c,
        "postcore_initcall(wakeup_sources_debugfs_init);",
        """postcore_initcall(wakeup_sources_debugfs_init);

static ssize_t wakelock_blocker_show(struct device *dev,
\t\t\t\t     struct device_attribute *attr,
\t\t\t\t     char *buf)
{
\tunsigned long flags;
\tssize_t len;

\tspin_lock_irqsave(&wl_blocker_lock, flags);
\tlen = scnprintf(buf, PAGE_SIZE, "%s\\n", wl_blocker_list);
\tspin_unlock_irqrestore(&wl_blocker_lock, flags);
\treturn len;
}

static ssize_t wakelock_blocker_store(struct device *dev,
\t\t\t\t      struct device_attribute *attr,
\t\t\t\t      const char *buf, size_t count)
{
\tchar kbuf[NYX_WL_BUF_LEN];
\tsize_t n = min_t(size_t, count, sizeof(kbuf) - 1);

\tmemcpy(kbuf, buf, n);
\tkbuf[n] = '\\0';
\tnyx_wl_rebuild_tokens(kbuf);
\treturn count;
}

static ssize_t wl_blocker_version_show(struct device *dev,
\t\t\t\t       struct device_attribute *attr,
\t\t\t\t       char *buf)
{
\treturn scnprintf(buf, PAGE_SIZE, "%s\\n", NYX_WL_VERSION);
}

static DEVICE_ATTR(wakelock_blocker, 0644,
\t\t   wakelock_blocker_show, wakelock_blocker_store);
static DEVICE_ATTR(version, 0444, wl_blocker_version_show, NULL);

static struct attribute *boeffla_wl_blocker_attrs[] = {
\t&dev_attr_wakelock_blocker.attr,
\t&dev_attr_version.attr,
\tNULL,
};

static struct attribute_group boeffla_wl_blocker_attr_group = {
\t.attrs = boeffla_wl_blocker_attrs,
};

static struct miscdevice boeffla_wl_blocker_dev = {
\t.minor = MISC_DYNAMIC_MINOR,
\t.name = "boeffla_wakelock_blocker",
};

static int __init boeffla_wl_blocker_init(void)
{
\tint ret;

\tret = misc_register(&boeffla_wl_blocker_dev);
\tif (ret) {
\t\tpr_err("boeffla_wl_blocker: misc_register failed: %d\\n", ret);
\t\treturn ret;
\t}
\tret = sysfs_create_group(&boeffla_wl_blocker_dev.this_device->kobj,
\t\t\t\t &boeffla_wl_blocker_attr_group);
\tif (ret)
\t\tpr_err("boeffla_wl_blocker: sysfs_create_group failed: %d\\n", ret);
\treturn 0;
}
device_initcall(boeffla_wl_blocker_init);""",
        "boeffla_wl_blocker sysfs interface",
        optional_if_present="boeffla_wl_blocker_init",
    )


def patch_bcmdhd_power(kernel_root: str) -> None:
    """Trim Wi-Fi RX/PNO wakelock timeout and remove diagnostic/bigdata overhead on BCM4339."""
    dhd_h = os.path.join(kernel_root, "drivers", "net", "wireless", "bcmdhd", "dhd.h")
    replace_exact(
        dhd_h,
        "#define DHD_PACKET_TIMEOUT_MS\t500",
        "#define DHD_PACKET_TIMEOUT_MS\t250",
        "bcmdhd reduce DHD_PACKET_TIMEOUT_MS 500 -> 250 ms",
        optional_if_present="#define DHD_PACKET_TIMEOUT_MS\t250",
    )

    mk = os.path.join(kernel_root, "drivers", "net", "wireless", "bcmdhd", "Makefile")
    replace_exact(
        mk,
        """# Enable wakelock debug function
DHDCFLAGS += -DDHD_TRACE_WAKE_LOCK
# Print out kernel panic point of file and line info when assertion happened
DHDCFLAGS += -DBCMASSERT_LOG
# Collect Current Assoc/Reject Status for Big Data logging
DHDCFLAGS += -DDHD_ENABLE_BIGDATA_LOGGING

# Print 8021X
DHDCFLAGS += -DDHD_8021X_DUMP

# VSDB""",
        """# Print out kernel panic point of file and line info when assertion happened
DHDCFLAGS += -DBCMASSERT_LOG

# VSDB""",
        "bcmdhd disable wake-lock tracing, bigdata logging, and 8021X hex dump",
    )

    replace_exact(
        mk,
        """  DHDCFLAGS += -DCUSTOM_PSPRETEND_THR=30
endif

ifneq ($(CONFIG_BCM43455),)""",
        """  DHDCFLAGS += -DCUSTOM_PSPRETEND_THR=30
  DHDCFLAGS += -DCUSTOM_BCN_TIMEOUT_IN_SUSPEND=10
  DHDCFLAGS += -DCUSTOM_ROAM_TIME_THRESH_IN_SUSPEND=6000
endif

ifneq ($(CONFIG_BCM43455),)""",
        "bcmdhd BCM4339 suspend beacon timeout and roam threshold",
        optional_if_present="CUSTOM_ROAM_TIME_THRESH_IN_SUSPEND=6000\nendif\n\nifneq ($(CONFIG_BCM43455)",
    )


def patch_power_defconfig(kernel_root: str) -> None:
    """Enable Westwood+ TCP, ROW iosched, wakelock GC, interactive default gov, and strip debug bloat."""
    desired = {
        "CONFIG_DEFAULT_CFQ": "# CONFIG_DEFAULT_CFQ is not set",
        "CONFIG_DEFAULT_ROW": "CONFIG_DEFAULT_ROW=y",
        "CONFIG_DEFAULT_IOSCHED": 'CONFIG_DEFAULT_IOSCHED="row"',
        "CONFIG_CPU_FREQ_DEFAULT_GOV_PERFORMANCE": "# CONFIG_CPU_FREQ_DEFAULT_GOV_PERFORMANCE is not set",
        "CONFIG_CPU_FREQ_DEFAULT_GOV_INTERACTIVE": "CONFIG_CPU_FREQ_DEFAULT_GOV_INTERACTIVE=y",
        "CONFIG_PM_WAKELOCKS_GC": "CONFIG_PM_WAKELOCKS_GC=y",
        "CONFIG_TCP_CONG_ADVANCED": "CONFIG_TCP_CONG_ADVANCED=y",
        "CONFIG_TCP_CONG_CUBIC": "CONFIG_TCP_CONG_CUBIC=y",
        "CONFIG_TCP_CONG_WESTWOOD": "CONFIG_TCP_CONG_WESTWOOD=y",
        "CONFIG_DEFAULT_CUBIC": "# CONFIG_DEFAULT_CUBIC is not set",
        "CONFIG_DEFAULT_WESTWOOD": "CONFIG_DEFAULT_WESTWOOD=y",
        "CONFIG_DEFAULT_TCP_CONG": 'CONFIG_DEFAULT_TCP_CONG="westwood"',
        "CONFIG_SCHED_DEBUG": "# CONFIG_SCHED_DEBUG is not set",
        "CONFIG_DEBUG_GPIO": "# CONFIG_DEBUG_GPIO is not set",
        "CONFIG_GPIO_QPNP_PIN_DEBUG": "# CONFIG_GPIO_QPNP_PIN_DEBUG is not set",
        "CONFIG_SCSI_LOGGING": "# CONFIG_SCSI_LOGGING is not set",
        "CONFIG_MMC_PERF_PROFILING": "# CONFIG_MMC_PERF_PROFILING is not set",
        "CONFIG_MMC_BLOCK_TEST": "# CONFIG_MMC_BLOCK_TEST is not set",
        "CONFIG_KEYS_DEBUG_PROC_KEYS": "# CONFIG_KEYS_DEBUG_PROC_KEYS is not set",
        "CONFIG_MSM_SMP2P_TEST": "# CONFIG_MSM_SMP2P_TEST is not set",
    }
    update_defconfig(kernel_root, desired)


def patch_battery_tweaks(kernel_root: str) -> None:
    patch_adreno_idler_c(kernel_root)
    patch_boeffla_wl_blocker_c(kernel_root)
    patch_bcmdhd_power(kernel_root)
    patch_power_defconfig(kernel_root)


def main() -> int:
    ap = argparse.ArgumentParser(description="Patch MSM8974 Nyx-hlte kernel with verified power/battery optimizations")
    ap.add_argument("--kernel-root", required=True)
    args = ap.parse_args()
    patch_battery_tweaks(os.path.abspath(args.kernel_root))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
