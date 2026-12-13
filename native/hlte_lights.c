/*
 * Native Samsung One UI 2.0 Lights HAL (lights.MSM8974.so) for Galaxy Note 3 (hlte).
 *
 * Bridges vendor.samsung.hardware.light@3.0-impl.so (ISehLight@3.0) to Note 3's
 * PM8941 QPNP RGB LED driver (/sys/class/sec/led/led_pattern, led_blink, led_r/g/b),
 * LCD backlight (/sys/class/leds/lcd-backlight/brightness), and
 * capacitive touchkey backlight (/sys/class/sec/sec_touchkey/brightness).
 *
 * Design notes (verified against hlte kernel leds-qpnp.c & Samsung LightsService):
 *  - Samsung One UI 2.0 LightsService (config_using_patterned_svc_led=true) already
 *    arbitrates battery (id=3) & notifications (id=4) into a single SvcLED stream and
 *    only calls turnOff on mLastSvcLedId. Driving the single SvcLED directly avoids
 *    stale battery/notification slots fighting LightsService (e.g. stuck red LED).
 *  - Maps Samsung SvcLED flashMode 10..14 -> kernel led_pattern 1..5:
 *      10 -> 1 (CHARGING: solid red)
 *      11 -> 2 (CHARGING_ERROR: blinking red 500/500)
 *      12 -> 3 (MISSED_NOTIFICATION: blinking blue 500/5000)
 *      13 -> 4 (LOW_BATTERY: blinking red 500/5000)
 *      14 -> 5 (FULLY_CHARGED: solid green)
 *  - Maps blinking custom RGB notifications -> /sys/class/sec/led/led_blink ("0x%08x %d %d\n").
 *  - Maps pure solid single-channel custom RGB -> led_r / led_g / led_b (true steady solid)
 *    and mixed solid RGB -> led_blink ("0x%08x 0 0\n").
 *  - Unconditionally clears /sys/class/sec/led/led_pattern to "0\n" on init & off.
 */

#include <stdint.h>
#include <stddef.h>

/* Android hardware HAL ABI (32-bit ARM, exact match to <hardware/hardware.h> & <hardware/lights.h>) */
#define HARDWARE_MODULE_TAG 0x48574d54u /* 'HWMT' */
#define HARDWARE_DEVICE_TAG 0x48574454u /* 'HWDT' */

#define LIGHT_FLASH_NONE                     0
#define LIGHT_FLASH_TIMED                    1
#define LIGHT_FLASH_HARDWARE                 2
#define LIGHT_SEC_FLASH_CHARGING             10
#define LIGHT_SEC_FLASH_CHARGING_ERROR       11
#define LIGHT_SEC_FLASH_MISSED_NOTIFICATION  12
#define LIGHT_SEC_FLASH_LOW_BATTERY          13
#define LIGHT_SEC_FLASH_FULLY_CHARGED        14

#define O_RDONLY 0
#define O_WRONLY 1
#define EINVAL   22
#define ENOMEM   12

#define ANDROID_LOG_INFO  4
#define ANDROID_LOG_ERROR 6

/* Bionic libc + liblog imports */
extern int open(const char *path, int flags, ...);
extern int read(int fd, void *buf, size_t count);
extern int write(int fd, const void *buf, size_t count);
extern int close(int fd);
extern int *__errno(void);
extern int snprintf(char *str, size_t size, const char *format, ...);
extern int strcmp(const char *s1, const char *s2);
extern void *malloc(size_t size);
extern void free(void *ptr);
extern int pthread_once(int *once_control, void (*init_routine)(void));
extern int pthread_mutex_init(void *mutex, const void *attr);
extern int pthread_mutex_lock(void *mutex);
extern int pthread_mutex_unlock(void *mutex);
extern int __android_log_print(int prio, const char *tag, const char *fmt, ...);

#define LOG_TAG "lights.hlte"
#define ALOGI(...) __android_log_print(ANDROID_LOG_INFO, LOG_TAG, __VA_ARGS__)
#define ALOGE(...) __android_log_print(ANDROID_LOG_ERROR, LOG_TAG, __VA_ARGS__)

struct hw_module_t;
struct hw_device_t;

typedef struct hw_module_methods_t {
    int (*open)(const struct hw_module_t *module, const char *id, struct hw_device_t **device);
} hw_module_methods_t;

typedef struct hw_module_t {
    uint32_t tag;
    uint16_t module_api_version;
    uint16_t hal_api_version;
    const char *id;
    const char *name;
    const char *author;
    struct hw_module_methods_t *methods;
    void *dso;
    uint32_t reserved[32 - 7];
} hw_module_t;

typedef struct hw_device_t {
    uint32_t tag;
    uint32_t version;
    struct hw_module_t *module;
    uint32_t reserved[12];
    int (*close)(struct hw_device_t *device);
} hw_device_t;

typedef struct light_state_t {
    unsigned int color;
    int flashMode;
    int flashOnMS;
    int flashOffMS;
    int brightnessMode;
} light_state_t;

typedef struct light_device_t {
    struct hw_device_t common;
    int (*set_light)(struct light_device_t *dev, const struct light_state_t *state);
} light_device_t;

/* Compile-time ABI assertions (must match 32-bit Android HAL & vendor.samsung.hardware.light@3.0-impl.so) */
_Static_assert(sizeof(struct hw_module_t) == 128, "hw_module_t must be 128 bytes");
_Static_assert(sizeof(struct hw_device_t) == 64, "hw_device_t must be 64 bytes");
_Static_assert(sizeof(struct light_device_t) == 68, "light_device_t must be 68 bytes");
_Static_assert(offsetof(struct light_device_t, set_light) == 64, "set_light must be at offset 0x40");

static const char *const LCD_BRIGHTNESS_PATH     = "/sys/class/leds/lcd-backlight/brightness";
static const char *const LCD_MAX_BRIGHTNESS_PATH = "/sys/class/leds/lcd-backlight/max_brightness";
static const char *const BUTTON_BRIGHTNESS_PATH  = "/sys/class/sec/sec_touchkey/brightness";
static const char *const LED_PATTERN_PATH        = "/sys/class/sec/led/led_pattern";
static const char *const LED_BLINK_PATH          = "/sys/class/sec/led/led_blink";
static const char *const LED_R_PATH              = "/sys/class/sec/led/led_r";
static const char *const LED_G_PATH              = "/sys/class/sec/led/led_g";
static const char *const LED_B_PATH              = "/sys/class/sec/led/led_b";

static int g_once = 0;
static uint32_t g_lock[16];
static int g_max_brightness = 255;
static int g_led_inited = 0;

static int write_str(const char *path, const char *str) {
    int fd = open(path, O_WRONLY);
    if (fd < 0) {
        int e = *__errno();
        ALOGE("open(%s) failed: errno=%d", path, e);
        return -e ? -e : -1;
    }
    size_t len = 0;
    while (str[len] != '\0') {
        len++;
    }
    int n = write(fd, str, len);
    int e = (n < 0) ? *__errno() : 0;
    close(fd);
    if (n < 0) {
        ALOGE("write(%s, %s) failed: errno=%d", path, str, e);
        return e ? -e : -1;
    }
    return 0;
}

static int write_int(const char *path, int val) {
    char buf[24];
    snprintf(buf, sizeof(buf), "%d\n", val);
    return write_str(path, buf);
}

static int read_int(const char *path, int fallback) {
    int fd = open(path, O_RDONLY);
    if (fd < 0) {
        return fallback;
    }
    char buf[32];
    int n = read(fd, buf, sizeof(buf) - 1);
    close(fd);
    if (n <= 0) {
        return fallback;
    }
    buf[n] = '\0';
    int val = 0;
    int any = 0;
    for (int i = 0; i < n; i++) {
        if (buf[i] >= '0' && buf[i] <= '9') {
            val = val * 10 + (buf[i] - '0');
            any = 1;
        } else if (any) {
            break;
        }
    }
    return any ? val : fallback;
}

static void init_globals(void) {
    pthread_mutex_init(g_lock, NULL);
    int max_b = read_int(LCD_MAX_BRIGHTNESS_PATH, 255);
    g_max_brightness = (max_b > 0) ? max_b : 255;
}

static int rgb_to_brightness(const struct light_state_t *state) {
    /* Matches S5 lights.MSM8974.so (0x0d08..0x0d20): works for both 0xFFBBBBBB and 0xFF0000BB */
    return (int)(state->color & 0xffu);
}

static int set_light_backlight(struct light_device_t *dev, const struct light_state_t *state) {
    (void)dev;
    int b = rgb_to_brightness(state);
    int out_b = b;
    if (g_max_brightness != 255) {
        out_b = (b * g_max_brightness) / 255;
        if (b > 0 && out_b == 0) {
            out_b = 1;
        }
    }
    pthread_mutex_lock(g_lock);
    int err = write_int(LCD_BRIGHTNESS_PATH, out_b);
    pthread_mutex_unlock(g_lock);
    return err;
}

static int set_light_buttons(struct light_device_t *dev, const struct light_state_t *state) {
    (void)dev;
    int on = (state->color & 0x00ffffffu) ? 1 : 0;
    pthread_mutex_lock(g_lock);
    int err = write_int(BUTTON_BRIGHTNESS_PATH, on);
    pthread_mutex_unlock(g_lock);
    return err;
}

static int turn_off_led_locked(void) {
    int err1 = write_str(LED_PATTERN_PATH, "0\n");
    int err2 = write_str(LED_BLINK_PATH, "0x00000000 0 0\n");
    return (err1 == 0 || err2 == 0) ? 0 : err1;
}

static int apply_svc_led_locked(const struct light_state_t *state) {
    if (state == NULL || state->flashMode == LIGHT_FLASH_NONE) {
        /*
         * Samsung One UI 2.0 LightsService (config_using_patterned_svc_led=true)
         * clears mSvcLedState to 0 without zeroing mSvcLedColor, then calls the HAL
         * with flashMode=LIGHT_FLASH_NONE (0) and the stale previous notification color.
         * All active SvcLED states use flashMode 10..14 or LIGHT_FLASH_TIMED/HARDWARE,
         * so LIGHT_FLASH_NONE (0) must always turn the LED off unconditionally.
         */
        return turn_off_led_locked();
    }

    if (state->flashMode >= LIGHT_SEC_FLASH_CHARGING &&
        state->flashMode <= LIGHT_SEC_FLASH_FULLY_CHARGED) {
        /*
         * Map Samsung LightsService modes 10..14 -> Note 3 leds-qpnp.c led_pattern 1..5:
         *   10 -> 1 (CHARGING: solid red)
         *   11 -> 2 (CHARGING_ERR: blinking red 500/500)
         *   12 -> 3 (MISSED_NOTI: blinking blue 500/5000)
         *   13 -> 4 (LOW_BATTERY: blinking red 500/5000)
         *   14 -> 5 (FULLY_CHARGED: solid green)
         */
        int pattern = state->flashMode - 9;
        return write_int(LED_PATTERN_PATH, pattern);
    }

    unsigned int rgb = state->color & 0x00ffffffu;
    if (rgb == 0u) {
        return turn_off_led_locked();
    }

    int on_ms = 0;
    int off_ms = 0;
    if (state->flashMode == LIGHT_FLASH_TIMED || state->flashMode == LIGHT_FLASH_HARDWARE) {
        on_ms = (state->flashOnMS > 0) ? state->flashOnMS : 0;
        off_ms = (state->flashOffMS > 0) ? state->flashOffMS : 0;
    }

    if (rgb == 0x000000ffu && on_ms == 500 && off_ms == 5000) {
        /* Default Samsung blue notification blink -> led_pattern 3 (supports led_lowpower dimming) */
        return write_int(LED_PATTERN_PATH, 3);
    }

    /* Reset on_patt to 0 before driving custom RGB via led_r/g/b or led_blink */
    (void)write_str(LED_PATTERN_PATH, "0\n");

    if (on_ms == 0 && off_ms == 0) {
        unsigned int r = (rgb >> 16) & 0xffu;
        unsigned int g = (rgb >> 8) & 0xffu;
        unsigned int b = rgb & 0xffu;
        /* Pure single-channel solid colors use led_r/led_g/led_b (steady 100% LUT) */
        if (r > 0u && g == 0u && b == 0u) {
            return write_int(LED_R_PATH, (int)r);
        }
        if (g > 0u && r == 0u && b == 0u) {
            return write_int(LED_G_PATH, (int)g);
        }
        if (b > 0u && r == 0u && g == 0u) {
            return write_int(LED_B_PATH, (int)b);
        }
    }

    char buf[40];
    snprintf(buf, sizeof(buf), "0x%08x %d %d\n", rgb, on_ms, off_ms);
    return write_str(LED_BLINK_PATH, buf);
}

static int set_light_svc_led(struct light_device_t *dev, const struct light_state_t *state) {
    (void)dev;
    pthread_mutex_lock(g_lock);
    int err = apply_svc_led_locked(state);
    pthread_mutex_unlock(g_lock);
    return err;
}

static int set_light_attention(struct light_device_t *dev, const struct light_state_t *state) {
    (void)dev;
    struct light_state_t st;
    pthread_mutex_lock(g_lock);
    int err;
    if (state != NULL) {
        st = *state;
        if (st.flashMode == LIGHT_FLASH_HARDWARE) {
            if (st.flashOnMS > 0 && st.flashOffMS == 0) {
                st.flashOnMS = 0;
                st.flashOffMS = 0;
            }
            st.color = 0x000000ffu;
        } else if (st.flashMode == LIGHT_FLASH_NONE) {
            st.color = 0;
        }
        err = apply_svc_led_locked(&st);
    } else {
        err = turn_off_led_locked();
    }
    pthread_mutex_unlock(g_lock);
    return err;
}

static int close_lights(struct hw_device_t *dev) {
    if (dev != NULL) {
        free(dev);
    }
    return 0;
}

static int open_lights(const struct hw_module_t *module, const char *id, struct hw_device_t **device) {
    int (*set_light_fn)(struct light_device_t *, const struct light_state_t *) = NULL;
    int is_led = 0;

    if (strcmp(id, "backlight") == 0) {
        set_light_fn = set_light_backlight;
    } else if (strcmp(id, "buttons") == 0) {
        set_light_fn = set_light_buttons;
    } else if (strcmp(id, "battery") == 0 || strcmp(id, "notifications") == 0) {
        set_light_fn = set_light_svc_led;
        is_led = 1;
    } else if (strcmp(id, "attention") == 0) {
        set_light_fn = set_light_attention;
        is_led = 1;
    } else {
        return -EINVAL;
    }

    pthread_once(&g_once, init_globals);

    if (is_led) {
        pthread_mutex_lock(g_lock);
        if (!g_led_inited) {
            if (turn_off_led_locked() == 0) {
                g_led_inited = 1;
                ALOGI("hlte PM8941 QPNP LED HAL initialized (led_pattern + led_blink + led_rgb)");
            }
        }
        pthread_mutex_unlock(g_lock);
    }

    struct light_device_t *dev = (struct light_device_t *)malloc(sizeof(struct light_device_t));
    if (dev == NULL) {
        return -ENOMEM;
    }
    uint8_t *p = (uint8_t *)dev;
    for (size_t i = 0; i < sizeof(struct light_device_t); i++) {
        p[i] = 0;
    }
    dev->common.tag = HARDWARE_DEVICE_TAG;
    dev->common.version = 0;
    dev->common.module = (struct hw_module_t *)module;
    dev->common.close = close_lights;
    dev->set_light = set_light_fn;

    *device = (struct hw_device_t *)dev;
    return 0;
}

static struct hw_module_methods_t lights_module_methods = {
    .open = open_lights,
};

struct hw_module_t HMI __attribute__((visibility("default"))) = {
    .tag = HARDWARE_MODULE_TAG,
    .module_api_version = 1,
    .hal_api_version = 0,
    .id = "lights",
    .name = "Galaxy Note 3 (hlte) Samsung One UI 2.0 Lights HAL",
    .author = "hlte-oneui2",
    .methods = &lights_module_methods,
    .dso = NULL,
};
