/*
 * Native capacitive touchkey backlight daemon for Galaxy Note 3 (hlte) One UI 2.0.
 * Replaces S5's s5port_keylight.
 *
 * Features:
 *  - Checks /sys/class/leds/lcd-backlight/brightness (fallback /sys/class/backlight/panel/brightness)
 *    for ALL input devices (fail-closed) -> capacitive buttons NEVER light when screen is off,
 *    and immediately turn off if screen blanks.
 *  - Watches sec_e-pen (KEY_MENU=139, KEY_BACK=158, BTN_TOUCH=330) so S-Pen taps light up
 *    capacitive buttons (without triggering on air hover).
 *  - Live configuration via /data/misc/hlte_buttons/keylight.cfg with Linux inotify (<1ms reload,
 *    0.0% idle CPU):
 *      enabled=0|1          Master backlight switch
 *      timeout_ms=<ms>|-1   Timeout in ms (e.g. 1500, 3000, 6000, 10000) or -1 (always on while screen on)
 *      touch_only=0|1       1 = only capacitive/Home/S-Pen keys trigger backlight (LOS-style);
 *                           0 = any touchscreen touch also triggers backlight (Samsung default)
 *      spen_light=0|1       1 = S-Pen taps trigger capacitive backlight; 0 = ignore S-Pen
 *  - Lightweight bionic-linked 32-bit ARM PIE ELF (~5 KB vs 555 KB static glibc).
 */

#include <stdint.h>
#include <stddef.h>

#define O_RDONLY   0
#define O_WRONLY   1
#define O_NONBLOCK 04000

#define IN_NONBLOCK    04000
#define IN_CLOEXEC     02000000
#define IN_MODIFY      0x00000002U
#define IN_CLOSE_WRITE 0x00000008U
#define IN_MOVED_TO    0x00000080U
#define IN_CREATE      0x00000100U

#define CLOCK_MONOTONIC 1

#define POLLIN 0x0001

#define EV_KEY 0x01
#define EV_ABS 0x03

#define KEY_HOME     102
#define KEY_POWER    116
#define KEY_MENU     139
#define KEY_BACK     158
#define KEY_HOMEPAGE 172
#define BTN_TOUCH    330

/* EVIOCGNAME(128) = _IOC(_IOC_READ, 'E', 0x06, 128) = 0x80804506 */
#define EVIOCGNAME_128 0x80804506UL

#define DEV_TOUCHKEY    0
#define DEV_TOUCHSCREEN 1
#define DEV_EPEN        2
#define DEV_GPIOKEYS    3
#define DEV_INOTIFY     4

#define MAX_DEVS 17

struct pollfd {
    int fd;
    short events;
    short revents;
};

/* 32-bit ARM Linux struct timespec & struct input_event (time_t = 32-bit long) */
struct timespec32 {
    int32_t tv_sec;
    int32_t tv_nsec;
};

struct input_event32 {
    int32_t tv_sec;
    int32_t tv_usec;
    uint16_t type;
    uint16_t code;
    int32_t value;
};

_Static_assert(sizeof(struct input_event32) == 16, "input_event must be 16 bytes on arm32");

extern int open(const char *path, int flags, ...);
extern int read(int fd, void *buf, size_t count);
extern int write(int fd, const void *buf, size_t count);
extern int close(int fd);
extern int ioctl(int fd, unsigned long req, ...);
extern int poll(struct pollfd *fds, unsigned long nfds, int timeout);
extern int clock_gettime(int clk_id, struct timespec32 *tp);
extern unsigned int sleep(unsigned int seconds);
extern int inotify_init1(int flags);
extern int inotify_add_watch(int fd, const char *pathname, uint32_t mask);
extern int snprintf(char *buf, size_t size, const char *fmt, ...);
extern int strcmp(const char *a, const char *b);
extern int strncmp(const char *a, const char *b, size_t n);
extern long strtol(const char *nptr, char **endptr, int base);

static const char *const KEYLIGHT_PATH = "/sys/class/sec/sec_touchkey/brightness";
static const char *const LCD_PATH_1    = "/sys/class/leds/lcd-backlight/brightness";
static const char *const LCD_PATH_2    = "/sys/class/backlight/panel/brightness";
static const char *const CFG_DIR       = "/data/misc/hlte_buttons";
static const char *const CFG_PATH      = "/data/misc/hlte_buttons/keylight.cfg";

struct keylight_cfg {
    int enabled;
    int64_t timeout_ms; /* >0 = timeout in ms, <0 = always on while screen is on */
    int touch_only;
    int spen_light;
};

static int64_t now_ms(void) {
    struct timespec32 ts;
    if (clock_gettime(CLOCK_MONOTONIC, &ts) != 0)
        return 0;
    return (int64_t)ts.tv_sec * 1000LL + (int64_t)(ts.tv_nsec / 1000000);
}

static void set_keylight(int on) {
    int fd = open(KEYLIGHT_PATH, O_WRONLY);
    if (fd >= 0) {
        const char c = on ? '1' : '0';
        (void)write(fd, &c, 1);
        close(fd);
    }
}

static int read_int_file(const char *path, int *out) {
    char buf[32];
    int fd = open(path, O_RDONLY);
    if (fd < 0)
        return -1;
    int n = read(fd, buf, sizeof(buf) - 1);
    close(fd);
    if (n <= 0)
        return -1;
    buf[n] = '\0';
    *out = (int)strtol(buf, NULL, 10);
    return 0;
}

static int screen_is_on(void) {
    int val = 0;
    if (read_int_file(LCD_PATH_1, &val) == 0)
        return val > 0;
    if (read_int_file(LCD_PATH_2, &val) == 0)
        return val > 0;
    /* Fail closed: never light capacitive buttons if backlight state is unreadable */
    return 0;
}

static void load_config(struct keylight_cfg *cfg, int64_t default_timeout_ms) {
    cfg->enabled = 1;
    cfg->timeout_ms = default_timeout_ms;
    cfg->touch_only = 0;
    cfg->spen_light = 1;

    char buf[512];
    int fd = open(CFG_PATH, O_RDONLY);
    if (fd < 0)
        return;
    int n = read(fd, buf, sizeof(buf) - 1);
    close(fd);
    if (n <= 0)
        return;
    buf[n] = '\0';

    char *p = buf;
    while (*p) {
        char *line = p;
        while (*p && *p != '\n' && *p != '\r')
            p++;
        if (*p) {
            *p = '\0';
            p++;
        }
        while (*p == '\n' || *p == '\r')
            p++;

        if (strncmp(line, "enabled=", 8) == 0) {
            cfg->enabled = (strtol(line + 8, NULL, 10) != 0) ? 1 : 0;
        } else if (strncmp(line, "timeout_ms=", 11) == 0) {
            long t = strtol(line + 11, NULL, 10);
            if (t < 0) {
                cfg->timeout_ms = -1;
            } else if (t == 0) {
                cfg->enabled = 0;
                cfg->timeout_ms = default_timeout_ms;
            } else {
                if (t < 500) t = 500;
                if (t > 60000) t = 60000;
                cfg->timeout_ms = (int64_t)t;
            }
        } else if (strncmp(line, "touch_only=", 11) == 0) {
            cfg->touch_only = (strtol(line + 11, NULL, 10) != 0) ? 1 : 0;
        } else if (strncmp(line, "spen_light=", 11) == 0) {
            cfg->spen_light = (strtol(line + 11, NULL, 10) != 0) ? 1 : 0;
        }
    }
}

static int classify_device(const char *name) {
    if (strcmp(name, "sec_touchkey") == 0)
        return DEV_TOUCHKEY;
    if (strcmp(name, "sec_touchscreen") == 0)
        return DEV_TOUCHSCREEN;
    if (strcmp(name, "sec_e-pen") == 0)
        return DEV_EPEN;
    if (strcmp(name, "gpio-keys") == 0)
        return DEV_GPIOKEYS;
    return -1;
}

static int event_triggers_light(int dev_type, const struct input_event32 *ev,
                                const struct keylight_cfg *cfg) {
    if (!cfg->enabled)
        return 0;
    switch (dev_type) {
        case DEV_TOUCHKEY:
            return (ev->type == EV_KEY && ev->value == 1);
        case DEV_TOUCHSCREEN:
            if (cfg->touch_only)
                return 0;
            return (ev->type == EV_ABS) || (ev->type == EV_KEY && ev->value == 1);
        case DEV_EPEN:
            if (!cfg->spen_light)
                return 0;
            /* Always light on S-Pen capacitive button tap; light on screen contact only if !touch_only */
            if (ev->type == EV_KEY && ev->value == 1) {
                if (ev->code == KEY_MENU || ev->code == KEY_BACK)
                    return 1;
                if (!cfg->touch_only && ev->code == BTN_TOUCH)
                    return 1;
            }
            return 0;
        case DEV_GPIOKEYS:
            return (ev->type == EV_KEY && ev->value == 1 &&
                    (ev->code == KEY_HOMEPAGE || ev->code == KEY_HOME));
        default:
            return 0;
    }
}

int main(int argc, char **argv) {
    int64_t default_timeout_ms = 1500;
    if (argc >= 2) {
        long t = strtol(argv[1], NULL, 10);
        if (t > 0)
            default_timeout_ms = (int64_t)t;
    }

    set_keylight(0);

    struct keylight_cfg cfg;
    load_config(&cfg, default_timeout_ms);

    struct pollfd pfds[MAX_DEVS];
    int dev_types[MAX_DEVS];
    int nfds = 0;

    /* Wait up to 60s for input devices to appear at boot */
    for (int attempt = 0; attempt < 30 && nfds == 0; attempt++) {
        for (int i = 0; i < 32 && nfds < (MAX_DEVS - 1); i++) {
            char path[32];
            char name[128];
            snprintf(path, sizeof(path), "/dev/input/event%d", i);
            int fd = open(path, O_RDONLY | O_NONBLOCK);
            if (fd < 0)
                continue;
            name[0] = '\0';
            if (ioctl(fd, EVIOCGNAME_128, name) >= 0) {
                name[sizeof(name) - 1] = '\0';
                int dtype = classify_device(name);
                if (dtype >= 0) {
                    pfds[nfds].fd = fd;
                    pfds[nfds].events = POLLIN;
                    pfds[nfds].revents = 0;
                    dev_types[nfds] = dtype;
                    nfds++;
                    continue;
                }
            }
            close(fd);
        }
        if (nfds == 0)
            sleep(2);
    }

    if (nfds == 0)
        return 1;

    /* Set up inotify on /data/misc/hlte_buttons for instant (<1ms) live config reload */
    int ifd = inotify_init1(IN_NONBLOCK | IN_CLOEXEC);
    int iwd = -1;
    if (ifd >= 0) {
        iwd = inotify_add_watch(ifd, CFG_DIR,
                                IN_CLOSE_WRITE | IN_MOVED_TO | IN_CREATE | IN_MODIFY);
        if (iwd >= 0 && nfds < MAX_DEVS) {
            pfds[nfds].fd = ifd;
            pfds[nfds].events = POLLIN;
            pfds[nfds].revents = 0;
            dev_types[nfds] = DEV_INOTIFY;
            nfds++;
        }
    }

    int light_on = 0;
    int64_t deadline_ms = 0;

    for (;;) {
        int wait_ms = -1;
        if (!cfg.enabled) {
            if (light_on) {
                set_keylight(0);
                light_on = 0;
            }
            wait_ms = -1;
        } else if (cfg.timeout_ms < 0) {
            /* Always-on while screen is on */
            if (screen_is_on()) {
                if (!light_on) {
                    set_keylight(1);
                    light_on = 1;
                }
                wait_ms = 200;
            } else {
                if (light_on) {
                    set_keylight(0);
                    light_on = 0;
                }
                wait_ms = 300;
            }
        } else if (light_on) {
            int64_t rem = deadline_ms - now_ms();
            if (rem <= 0 || !screen_is_on()) {
                set_keylight(0);
                light_on = 0;
                continue;
            }
            /* Poll at <=150 ms while lit so lights shut off immediately if screen locks */
            wait_ms = (rem < 150) ? (int)rem : 150;
        }

        int ret = poll(pfds, (unsigned long)nfds, wait_ms);
        if (ret < 0)
            continue;

        int triggered = 0;
        int cfg_changed = 0;
        if (ret > 0) {
            struct input_event32 evs[32];
            char ibuf[512];
            for (int i = 0; i < nfds; i++) {
                if (!(pfds[i].revents & POLLIN))
                    continue;
                if (dev_types[i] == DEV_INOTIFY) {
                    while (read(pfds[i].fd, ibuf, sizeof(ibuf)) > 0) {
                        cfg_changed = 1;
                    }
                    continue;
                }
                for (;;) {
                    int n = read(pfds[i].fd, evs, sizeof(evs));
                    if (n < (int)sizeof(struct input_event32))
                        break;
                    int cnt = n / (int)sizeof(struct input_event32);
                    for (int k = 0; k < cnt; k++) {
                        if (event_triggers_light(dev_types[i], &evs[k], &cfg))
                            triggered = 1;
                    }
                }
            }
        }

        /* Lazy attach inotify watch if /data/misc/hlte_buttons didn't exist at early boot */
        if (ifd >= 0 && iwd < 0) {
            iwd = inotify_add_watch(ifd, CFG_DIR,
                                    IN_CLOSE_WRITE | IN_MOVED_TO | IN_CREATE | IN_MODIFY);
            if (iwd >= 0 && nfds < MAX_DEVS) {
                pfds[nfds].fd = ifd;
                pfds[nfds].events = POLLIN;
                pfds[nfds].revents = 0;
                dev_types[nfds] = DEV_INOTIFY;
                nfds++;
                cfg_changed = 1;
            }
        }

        if (cfg_changed) {
            load_config(&cfg, default_timeout_ms);
            if (!cfg.enabled) {
                if (light_on) {
                    set_keylight(0);
                    light_on = 0;
                }
            } else if (screen_is_on()) {
                /* Give immediate visual feedback on config change */
                set_keylight(1);
                light_on = 1;
                deadline_ms = (cfg.timeout_ms > 0) ? (now_ms() + cfg.timeout_ms) : 0;
            }
            continue;
        }

        if (!cfg.enabled) {
            if (light_on) {
                set_keylight(0);
                light_on = 0;
            }
        } else if (cfg.timeout_ms < 0) {
            if (screen_is_on()) {
                if (!light_on) {
                    set_keylight(1);
                    light_on = 1;
                }
            } else if (light_on) {
                set_keylight(0);
                light_on = 0;
            }
        } else if (triggered) {
            if (screen_is_on()) {
                if (!light_on) {
                    set_keylight(1);
                    light_on = 1;
                }
                deadline_ms = now_ms() + cfg.timeout_ms;
            } else if (light_on) {
                set_keylight(0);
                light_on = 0;
            }
        } else if (light_on) {
            if (now_ms() >= deadline_ms || !screen_is_on()) {
                set_keylight(0);
                light_on = 0;
            }
        }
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
