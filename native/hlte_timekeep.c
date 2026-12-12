/*
 * Native time persistence daemon & boot restore helper for Galaxy Note 3 (hlte) One UI 2.0.
 * Installed to /system/vendor/bin/hlte_timekeep so it runs in the vendor linker namespace
 * and can invoke Qualcomm's /vendor/lib/libtime_genoff.so directly alongside /vendor/bin/time_daemon.
 *
 * Modes:
 *   hlte_timekeep restore  - Early boot (post-fs-data): restores CLOCK_REALTIME from RTC + saved offset.
 *   hlte_timekeep save     - Shutdown/reboot trigger: persists current RTC offset & syncs time_daemon.
 *   hlte_timekeep daemon   - Boot-completed monitor: verifies restored clock and saves offset every 60s
 *                            whenever system clock is valid (> 2023-11-14) and offset changed (> 2s).
 */

#include <stdint.h>
#include <stddef.h>

#define O_RDONLY 0
#define O_WRONLY 1
#define O_CREAT  0100
#define O_TRUNC  01000

#define CLOCK_REALTIME 0
#define RTLD_NOW       2

#define MIN_VALID_EPOCH 1700000000LL

/* Qualcomm time_genoff_operation ABI (verified from hlte libTimeService.so) */
#define ATS_USER  2
#define TIME_MSEC 1
#define T_SET     0

typedef struct {
    int base;
    void *ts_val;
    int unit;
    int operation;
} time_genoff_info_type;

_Static_assert(sizeof(time_genoff_info_type) == 16, "time_genoff_info_type must be 16 bytes");

struct timespec32 {
    int32_t tv_sec;
    int32_t tv_nsec;
};

extern int open(const char *path, int flags, ...);
extern int read(int fd, void *buf, size_t count);
extern int write(int fd, const void *buf, size_t count);
extern int close(int fd);
extern int fsync(int fd);
extern int rename(const char *oldpath, const char *newpath);
extern int mkdir(const char *path, uint32_t mode);
extern int clock_gettime(int clk_id, struct timespec32 *tp);
extern int clock_settime(int clk_id, const struct timespec32 *tp);
extern unsigned int sleep(unsigned int seconds);
extern int snprintf(char *buf, size_t size, const char *fmt, ...);
extern int strcmp(const char *a, const char *b);
extern long long strtoll(const char *nptr, char **endptr, int base);
extern void *dlopen(const char *filename, int flag);
extern void *dlsym(void *handle, const char *symbol);
extern int dlclose(void *handle);

static const char *const RTC_EPOCH_PATH = "/sys/class/rtc/rtc0/since_epoch";
static const char *const TIME_DIR_1     = "/data/vendor";
static const char *const TIME_DIR_2     = "/data/vendor/time";
static const char *const ADJ_FILE       = "/data/vendor/time/hlte_timeadjust";
static const char *const ADJ_TMP        = "/data/vendor/time/hlte_timeadjust.tmp";
static const char *const GENOFF_LIB     = "/vendor/lib/libtime_genoff.so";

typedef int (*genoff_fn_t)(time_genoff_info_type *);

static int read_ll_file(const char *path, int64_t *out) {
    char buf[64];
    int fd = open(path, O_RDONLY);
    if (fd < 0)
        return -1;
    int n = read(fd, buf, sizeof(buf) - 1);
    close(fd);
    if (n <= 0)
        return -1;
    buf[n] = '\0';
    *out = (int64_t)strtoll(buf, NULL, 10);
    return 0;
}

static int write_adj_file(int64_t adj) {
    char buf[48];
    (void)mkdir(TIME_DIR_1, 0771);
    (void)mkdir(TIME_DIR_2, 0770);
    int len = snprintf(buf, sizeof(buf), "%lld\n", (long long)adj);
    if (len <= 0)
        return -1;
    int fd = open(ADJ_TMP, O_WRONLY | O_CREAT | O_TRUNC, 0644);
    if (fd < 0)
        return -1;
    int w = write(fd, buf, (size_t)len);
    (void)fsync(fd);
    close(fd);
    if (w != len)
        return -1;
    return rename(ADJ_TMP, ADJ_FILE);
}

static void sync_time_daemon(uint64_t now_ms) {
    void *h = dlopen(GENOFF_LIB, RTLD_NOW);
    if (!h)
        return;
    genoff_fn_t fn = (genoff_fn_t)dlsym(h, "time_genoff_operation");
    if (fn) {
        uint64_t ts_val = now_ms;
        time_genoff_info_type info;
        info.base = ATS_USER;
        info.ts_val = &ts_val;
        info.unit = TIME_MSEC;
        info.operation = T_SET;
        (void)fn(&info);
    }
    dlclose(h);
}

static int do_restore(int notify_daemon) {
    int64_t rtc = 0, adj = 0;
    if (read_ll_file(RTC_EPOCH_PATH, &rtc) != 0 || rtc < 0)
        return -1;
    if (read_ll_file(ADJ_FILE, &adj) != 0 || adj == 0)
        return -1;

    int64_t target = rtc + adj;
    if (target < MIN_VALID_EPOCH || target > 2147483000LL)
        return -1;

    struct timespec32 now;
    if (clock_gettime(CLOCK_REALTIME, &now) == 0 && (int64_t)now.tv_sec >= MIN_VALID_EPOCH) {
        /* System clock is already valid */
        return 0;
    }

    struct timespec32 ts;
    ts.tv_sec = (int32_t)target;
    ts.tv_nsec = 0;
    if (clock_settime(CLOCK_REALTIME, &ts) != 0)
        return -1;

    if (notify_daemon)
        sync_time_daemon((uint64_t)target * 1000ULL);
    return 0;
}

static int do_save(int64_t *saved_adj_out, int have_prev, int64_t prev_adj) {
    struct timespec32 now;
    if (clock_gettime(CLOCK_REALTIME, &now) != 0)
        return -1;
    int64_t now_sec = (int64_t)now.tv_sec;
    if (now_sec < MIN_VALID_EPOCH)
        return -1;

    int64_t rtc = 0;
    if (read_ll_file(RTC_EPOCH_PATH, &rtc) != 0 || rtc < 0)
        return -1;

    int64_t adj = now_sec - rtc;
    if (have_prev) {
        int64_t diff = adj - prev_adj;
        if (diff < 0)
            diff = -diff;
        if (diff <= 2)
            return 0;
    }

    (void)write_adj_file(adj);
    uint64_t now_ms = (uint64_t)now_sec * 1000ULL + (uint64_t)(now.tv_nsec / 1000000);
    sync_time_daemon(now_ms);
    if (saved_adj_out)
        *saved_adj_out = adj;
    return 1;
}

int main(int argc, char **argv) {
    if (argc >= 2 && strcmp(argv[1], "restore") == 0) {
        return do_restore(0) == 0 ? 0 : 0;
    }
    if (argc >= 2 && strcmp(argv[1], "save") == 0) {
        (void)do_save(NULL, 0, 0);
        return 0;
    }

    /* Daemon mode (boot_completed): ensure restored clock survived time_daemon init, then track changes */
    (void)do_restore(1);

    int64_t last_adj = 0;
    int have_saved = (read_ll_file(ADJ_FILE, &last_adj) == 0 && last_adj != 0);

    /* Brief initial wait for NTP / NITZ sync, then save promptly */
    sleep(15);
    int r = do_save(&last_adj, have_saved, last_adj);
    if (r > 0)
        have_saved = 1;

    for (;;) {
        sleep(60);
        r = do_save(&last_adj, have_saved, last_adj);
        if (r > 0)
            have_saved = 1;
    }
    return 0;
}

typedef struct {
    void (**preinit_array)(void);
    void (**init_array)(void);
    void (**fini_array)(void);
} structors_array_t;

extern void __libc_init(void *raw_args, void (*onexit)(void),
                        int (*slingshot)(int, char **, char **),
                        const structors_array_t *structors) __attribute__((noreturn));

static void (*empty_ctors[2])(void) = { (void (*)(void))(uintptr_t)-1, (void (*)(void))0 };

__attribute__((used, noinline))
static void _start_main(void *raw_args) {
    structors_array_t array = { empty_ctors, empty_ctors, empty_ctors };
    __libc_init(raw_args, NULL, (int (*)(int, char **, char **))main, &array);
}

__attribute__((naked, used))
void _start(void) {
    __asm__ volatile(
        "mov r0, sp\n"
        "b _start_main\n"
    );
}
