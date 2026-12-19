/*
 * repack_qcdt_boot.c - Minimal, zero-dependency AOSP v0 + Qualcomm QCDT boot image repacker.
 *
 * Replaces the ARM32 zImage kernel payload (and optionally the Qualcomm QCDT device tree
 * blob) in an existing boot image (or dumped boot partition), preserving page size, load
 * addresses, cmdline, os_version, ramdisk, second, and Samsung SEANDROIDENFORCE footer
 * verbatim while updating kernel_size / dt_size and recomputing the standard SHA-1 boot id.
 *
 * Why this exists:
 * Newer AnyKernel3/magiskboot builds detect ARM32 zImage headers and re-compress kernels
 * inside the stock zImage's decompressor wrapper, whose Rust zimage relocator misses GCC 4.9
 * PC-relative GOT loads (`ldr rX, [pc, rX]`) in hlte's kernel stub and crashes at boot
 * before decompressing the kernel. Writing the Kbuild-linked zImage directly avoids all
 * decompressor-stub rewriting.
 *
 * Usage: repack_qcdt_boot <orig_boot.img> <new_zImage> <out_boot.img> [new_dt.img]
 */

#include <stdint.h>
#include <stddef.h>

#define BOOT_MAGIC "ANDROID!"
#define BOOT_MAGIC_SIZE 8
#define SEANDROID_MAGIC "SEANDROIDENFORCE"
#define SEANDROID_MAGIC_SIZE 16
#define QCDT_MAGIC "QCDT"
#define QCDT_MAGIC_SIZE 4
#define ARM_ZIMAGE_MAGIC 0x016f2818u
#define MAX_PAGE_SIZE 16384u
#define MAX_PART_BYTES (128u * 1024u * 1024u)
#define MAX_SECT_BYTES (64u * 1024u * 1024u)
#define IO_BUF_SIZE 65536u

#if defined(__arm__) && !defined(HOST_POSIX)
/* Pure Linux ARM EABI freestanding syscalls (no libc/Bionic runtime needed in recovery). */
#define O_RDONLY 0
#define O_WRONLY 1
#define O_CREAT 0100
#define O_TRUNC 01000
#define SEEK_SET 0
#define SEEK_END 2
#define EINTR 4

void *memset(void *dst, int c, size_t n) {
    uint8_t *d = (uint8_t *)dst;
    uint8_t v = (uint8_t)c;
    for (size_t i = 0; i < n; i++) {
        d[i] = v;
    }
    return dst;
}

void *memcpy(void *dst, const void *src, size_t n) {
    uint8_t *d = (uint8_t *)dst;
    const uint8_t *s = (const uint8_t *)src;
    for (size_t i = 0; i < n; i++) {
        d[i] = s[i];
    }
    return dst;
}

int memcmp(const void *a, const void *b, size_t n) {
    const uint8_t *pa = (const uint8_t *)a;
    const uint8_t *pb = (const uint8_t *)b;
    for (size_t i = 0; i < n; i++) {
        if (pa[i] != pb[i]) {
            return (int)pa[i] - (int)pb[i];
        }
    }
    return 0;
}

static inline long arm_syscall3(long nr, long a0, long a1, long a2) {
    register long r0 __asm__("r0") = a0;
    register long r1 __asm__("r1") = a1;
    register long r2 __asm__("r2") = a2;
    register long r7 __asm__("r7") = nr;
    __asm__ volatile("swi #0" : "+r"(r0) : "r"(r1), "r"(r2), "r"(r7) : "memory");
    return r0;
}

static int sys_open(const char *path, int flags, int mode) {
    return (int)arm_syscall3(5 /* __NR_open */, (long)path, (long)flags, (long)mode);
}

static long sys_read(int fd, void *buf, size_t len) {
    return arm_syscall3(3 /* __NR_read */, (long)fd, (long)buf, (long)len);
}

static long sys_write(int fd, const void *buf, size_t len) {
    return arm_syscall3(4 /* __NR_write */, (long)fd, (long)buf, (long)len);
}

static long sys_lseek(int fd, long off, int whence) {
    return arm_syscall3(19 /* __NR_lseek */, (long)fd, off, (long)whence);
}

static int sys_close(int fd) {
    return (int)arm_syscall3(6 /* __NR_close */, (long)fd, 0, 0);
}

int c_main(int argc, char **argv) __attribute__((used));

__attribute__((naked, noreturn, used)) void _start(void) {
    __asm__ volatile(
        "ldr r0, [sp]\n"
        "add r1, sp, #4\n"
        "bic sp, sp, #7\n"
        "bl c_main\n"
        "mov r7, #248\n" /* __NR_exit_group */
        "swi #0\n"
        "b .\n"
        ::: "memory");
}
#else
#include <errno.h>
#include <fcntl.h>
#include <string.h>
#include <unistd.h>

static int sys_open(const char *path, int flags, int mode) {
    int r;
    do {
        r = open(path, flags, (mode_t)mode);
    } while (r < 0 && errno == EINTR);
    return r;
}

static long sys_read(int fd, void *buf, size_t len) {
    ssize_t r;
    do {
        r = read(fd, buf, len);
    } while (r < 0 && errno == EINTR);
    return (long)r;
}

static long sys_write(int fd, const void *buf, size_t len) {
    ssize_t r;
    do {
        r = write(fd, buf, len);
    } while (r < 0 && errno == EINTR);
    return (long)r;
}

static long sys_lseek(int fd, long off, int whence) {
    off_t r = lseek(fd, (off_t)off, whence);
    return (long)r;
}

static int sys_close(int fd) {
    return close(fd);
}
#endif

static uint8_t g_hdr[MAX_PAGE_SIZE];
static uint8_t g_buf[IO_BUF_SIZE];
static uint8_t g_zero[MAX_PAGE_SIZE];

static size_t c_strlen(const char *s) {
    size_t n = 0;
    while (s[n] != '\0') {
        n++;
    }
    return n;
}

static int write_all_fd(int fd, const void *buf, size_t len) {
    const uint8_t *p = (const uint8_t *)buf;
    size_t rem = len;
    while (rem > 0) {
        long w = sys_write(fd, p, rem);
#if defined(__arm__) && !defined(HOST_POSIX)
        if (w == -EINTR) {
            continue;
        }
#endif
        if (w <= 0) {
            return -1;
        }
        p += (size_t)w;
        rem -= (size_t)w;
    }
    return 0;
}

static void log_str(const char *s) {
    (void)write_all_fd(2, s, c_strlen(s));
}

static void log_u32(uint32_t v) {
    static const uint32_t pow10[10] = {
        1000000000u, 100000000u, 10000000u, 1000000u, 100000u,
        10000u, 1000u, 100u, 10u, 1u
    };
    char out[12];
    int n = 0;
    int started = 0;
    for (int i = 0; i < 10; i++) {
        uint32_t base = pow10[i];
        int digit = 0;
        while (v >= base) {
            v -= base;
            digit++;
        }
        if (digit > 0 || started || i == 9) {
            out[n++] = (char)('0' + digit);
            started = 1;
        }
    }
    (void)write_all_fd(2, out, (size_t)n);
}

static int read_exact_fd(int fd, void *buf, size_t len) {
    uint8_t *p = (uint8_t *)buf;
    size_t rem = len;
    while (rem > 0) {
        long r = sys_read(fd, p, rem);
#if defined(__arm__) && !defined(HOST_POSIX)
        if (r == -EINTR) {
            continue;
        }
#endif
        if (r <= 0) {
            return -1;
        }
        p += (size_t)r;
        rem -= (size_t)r;
    }
    return 0;
}

static int seek_set(int fd, uint64_t pos) {
    if (pos > 0x7fffffffULL) {
        return -1;
    }
    long r = sys_lseek(fd, (long)pos, SEEK_SET);
    return (r < 0) ? -1 : 0;
}

static int get_file_size(int fd, uint64_t *out_sz) {
    long end = sys_lseek(fd, 0, SEEK_END);
    if (end < 0) {
        return -1;
    }
    if (sys_lseek(fd, 0, SEEK_SET) < 0) {
        return -1;
    }
    *out_sz = (uint64_t)end;
    return 0;
}

static uint32_t get_u32_le(const uint8_t *p) {
    return (uint32_t)p[0]
        | ((uint32_t)p[1] << 8)
        | ((uint32_t)p[2] << 16)
        | ((uint32_t)p[3] << 24);
}

static void put_u32_le(uint8_t *p, uint32_t v) {
    p[0] = (uint8_t)(v & 0xffu);
    p[1] = (uint8_t)((v >> 8) & 0xffu);
    p[2] = (uint8_t)((v >> 16) & 0xffu);
    p[3] = (uint8_t)((v >> 24) & 0xffu);
}

static uint64_t page_align_u64(uint32_t sz, uint32_t ps) {
    uint64_t mask = (uint64_t)(ps - 1u);
    return ((uint64_t)sz + mask) & ~mask;
}

/* --- Minimal RFC 3174 SHA-1 --- */
struct sha1_ctx {
    uint32_t state[5];
    uint64_t total_bytes;
    uint8_t block[64];
    size_t buf_len;
};

static inline uint32_t rol32(uint32_t x, uint32_t n) {
    return (x << n) | (x >> (32u - n));
}

static void sha1_transform(uint32_t state[5], const uint8_t block[64]) {
    uint32_t w[80];
    for (int i = 0; i < 16; i++) {
        int j = i * 4;
        w[i] = ((uint32_t)block[j] << 24)
             | ((uint32_t)block[j + 1] << 16)
             | ((uint32_t)block[j + 2] << 8)
             | (uint32_t)block[j + 3];
    }
    for (int i = 16; i < 80; i++) {
        w[i] = rol32(w[i - 3] ^ w[i - 8] ^ w[i - 14] ^ w[i - 16], 1u);
    }

    uint32_t a = state[0];
    uint32_t b = state[1];
    uint32_t c = state[2];
    uint32_t d = state[3];
    uint32_t e = state[4];

    for (int i = 0; i < 80; i++) {
        uint32_t f, k;
        if (i < 20) {
            f = (b & c) | ((~b) & d);
            k = 0x5A827999u;
        } else if (i < 40) {
            f = b ^ c ^ d;
            k = 0x6ED9EBA1u;
        } else if (i < 60) {
            f = (b & c) | (b & d) | (c & d);
            k = 0x8F1BBCDCu;
        } else {
            f = b ^ c ^ d;
            k = 0xCA62C1D6u;
        }
        uint32_t tmp = rol32(a, 5u) + f + e + k + w[i];
        e = d;
        d = c;
        c = rol32(b, 30u);
        b = a;
        a = tmp;
    }

    state[0] += a;
    state[1] += b;
    state[2] += c;
    state[3] += d;
    state[4] += e;
}

static void sha1_init(struct sha1_ctx *ctx) {
    ctx->state[0] = 0x67452301u;
    ctx->state[1] = 0xEFCDAB89u;
    ctx->state[2] = 0x98BADCFEu;
    ctx->state[3] = 0x10325476u;
    ctx->state[4] = 0xC3D2E1F0u;
    ctx->total_bytes = 0;
    ctx->buf_len = 0;
}

static void sha1_update(struct sha1_ctx *ctx, const void *data, size_t len) {
    const uint8_t *p = (const uint8_t *)data;
    ctx->total_bytes += (uint64_t)len;
    while (len > 0) {
        size_t take = 64u - ctx->buf_len;
        if (take > len) {
            take = len;
        }
        memcpy(ctx->block + ctx->buf_len, p, take);
        ctx->buf_len += take;
        p += take;
        len -= take;
        if (ctx->buf_len == 64u) {
            sha1_transform(ctx->state, ctx->block);
            ctx->buf_len = 0;
        }
    }
}

static void sha1_final(struct sha1_ctx *ctx, uint8_t digest[20]) {
    uint64_t bit_len = ctx->total_bytes << 3;
    uint8_t pad = 0x80u;
    sha1_update(ctx, &pad, 1);
    pad = 0x00u;
    while (ctx->buf_len != 56u) {
        sha1_update(ctx, &pad, 1);
    }
    uint8_t len_be[8];
    for (int i = 0; i < 8; i++) {
        len_be[i] = (uint8_t)((bit_len >> (56 - i * 8)) & 0xffu);
    }
    sha1_update(ctx, len_be, 8);
    for (int i = 0; i < 5; i++) {
        digest[i * 4 + 0] = (uint8_t)((ctx->state[i] >> 24) & 0xffu);
        digest[i * 4 + 1] = (uint8_t)((ctx->state[i] >> 16) & 0xffu);
        digest[i * 4 + 2] = (uint8_t)((ctx->state[i] >> 8) & 0xffu);
        digest[i * 4 + 3] = (uint8_t)(ctx->state[i] & 0xffu);
    }
}

static int hash_section(struct sha1_ctx *sha, int fd, uint64_t offset, uint32_t size) {
    uint8_t sz_le[4];
    if (size > 0) {
        if (seek_set(fd, offset) < 0) {
            return -1;
        }
        uint32_t rem = size;
        while (rem > 0) {
            size_t chunk = (rem > IO_BUF_SIZE) ? IO_BUF_SIZE : (size_t)rem;
            if (read_exact_fd(fd, g_buf, chunk) < 0) {
                return -1;
            }
            sha1_update(sha, g_buf, chunk);
            rem -= (uint32_t)chunk;
        }
    }
    put_u32_le(sz_le, size);
    sha1_update(sha, sz_le, 4);
    return 0;
}

static int copy_padded_section(int in_fd, uint64_t in_off, uint32_t size, int out_fd, uint32_t ps) {
    if (size > 0) {
        if (seek_set(in_fd, in_off) < 0) {
            return -1;
        }
        uint32_t rem = size;
        while (rem > 0) {
            size_t chunk = (rem > IO_BUF_SIZE) ? IO_BUF_SIZE : (size_t)rem;
            if (read_exact_fd(in_fd, g_buf, chunk) < 0) {
                return -1;
            }
            if (write_all_fd(out_fd, g_buf, chunk) < 0) {
                return -1;
            }
            rem -= (uint32_t)chunk;
        }
    }
    uint64_t aligned = page_align_u64(size, ps);
    uint32_t pad = (uint32_t)(aligned - (uint64_t)size);
    if (pad > 0) {
        if (write_all_fd(out_fd, g_zero, pad) < 0) {
            return -1;
        }
    }
    return 0;
}

int __attribute__((used)) c_main(int argc, char **argv) {
    int fd_orig = -1;
    int fd_kern = -1;
    int fd_dt = -1;
    int fd_out = -1;
    int rc = 1;

    if (argc != 4 && argc != 5) {
        log_str("usage: repack_qcdt_boot <orig_boot.img> <new_zImage> <out_boot.img> [new_dt.img]\n");
        return 1;
    }

    const char *orig_path = argv[1];
    const char *kern_path = argv[2];
    const char *out_path = argv[3];
    const char *dt_path = (argc == 5) ? argv[4] : NULL;

    fd_orig = sys_open(orig_path, O_RDONLY, 0);
    if (fd_orig < 0) {
        log_str("err: cannot open orig boot image\n");
        goto cleanup;
    }

    uint64_t orig_sz = 0;
    if (get_file_size(fd_orig, &orig_sz) < 0 || orig_sz < 2048ULL || orig_sz > MAX_PART_BYTES) {
        log_str("err: invalid orig boot image size\n");
        goto cleanup;
    }

    memset(g_hdr, 0, sizeof(g_hdr));
    memset(g_zero, 0, sizeof(g_zero));
    if (read_exact_fd(fd_orig, g_hdr, 2048u) < 0) {
        log_str("err: failed reading boot header\n");
        goto cleanup;
    }

    if (memcmp(g_hdr, BOOT_MAGIC, BOOT_MAGIC_SIZE) != 0) {
        log_str("err: missing ANDROID! magic\n");
        goto cleanup;
    }

    uint32_t orig_ksz = get_u32_le(g_hdr + 8);
    uint32_t rsz = get_u32_le(g_hdr + 16);
    uint32_t ssz = get_u32_le(g_hdr + 24);
    uint32_t ps = get_u32_le(g_hdr + 36);
    uint32_t dtsz = get_u32_le(g_hdr + 40);

    if (ps < 2048u || ps > MAX_PAGE_SIZE || (ps & (ps - 1u)) != 0u) {
        log_str("err: unsupported boot page_size\n");
        goto cleanup;
    }
    if (ps > 2048u) {
        if (read_exact_fd(fd_orig, g_hdr + 2048u, ps - 2048u) < 0) {
            log_str("err: failed reading extended header page\n");
            goto cleanup;
        }
    }

    if (orig_ksz > MAX_SECT_BYTES || rsz > MAX_SECT_BYTES || ssz > MAX_SECT_BYTES || dtsz > MAX_SECT_BYTES) {
        log_str("err: boot header section size too large\n");
        goto cleanup;
    }

    uint64_t orig_k_off = (uint64_t)ps;
    uint64_t orig_r_off = orig_k_off + page_align_u64(orig_ksz, ps);
    uint64_t orig_s_off = orig_r_off + page_align_u64(rsz, ps);
    uint64_t orig_dt_off = orig_s_off + page_align_u64(ssz, ps);
    uint64_t orig_end_off = orig_dt_off + page_align_u64(dtsz, ps);

    if (orig_end_off > orig_sz) {
        log_str("err: orig boot image truncated\n");
        goto cleanup;
    }

    int has_seandroid = 0;
    if (orig_end_off + SEANDROID_MAGIC_SIZE <= orig_sz) {
        uint8_t tail[SEANDROID_MAGIC_SIZE];
        if (seek_set(fd_orig, orig_end_off) == 0 && read_exact_fd(fd_orig, tail, sizeof(tail)) == 0) {
            if (memcmp(tail, SEANDROID_MAGIC, SEANDROID_MAGIC_SIZE) == 0) {
                has_seandroid = 1;
            }
        }
    }

    fd_kern = sys_open(kern_path, O_RDONLY, 0);
    if (fd_kern < 0) {
        log_str("err: cannot open new zImage\n");
        goto cleanup;
    }

    uint64_t new_ksz_u64 = 0;
    if (get_file_size(fd_kern, &new_ksz_u64) < 0 || new_ksz_u64 < 64ULL || new_ksz_u64 > MAX_SECT_BYTES) {
        log_str("err: invalid new zImage size\n");
        goto cleanup;
    }
    uint32_t new_ksz = (uint32_t)new_ksz_u64;

    uint8_t zhdr[64];
    if (read_exact_fd(fd_kern, zhdr, sizeof(zhdr)) < 0 || get_u32_le(zhdr + 0x24) != ARM_ZIMAGE_MAGIC) {
        log_str("err: new kernel is not a valid ARM zImage\n");
        goto cleanup;
    }

    uint32_t new_dtsz = dtsz;
    if (dt_path != NULL) {
        fd_dt = sys_open(dt_path, O_RDONLY, 0);
        if (fd_dt < 0) {
            log_str("err: cannot open new dt image\n");
            goto cleanup;
        }
        uint64_t new_dtsz_u64 = 0;
        if (get_file_size(fd_dt, &new_dtsz_u64) < 0 || new_dtsz_u64 < 12ULL || new_dtsz_u64 > MAX_SECT_BYTES) {
            log_str("err: invalid new dt image size\n");
            goto cleanup;
        }
        uint8_t dthdr[8];
        if (read_exact_fd(fd_dt, dthdr, sizeof(dthdr)) < 0 || memcmp(dthdr, QCDT_MAGIC, QCDT_MAGIC_SIZE) != 0) {
            log_str("err: new dt is not a valid QCDT image\n");
            goto cleanup;
        }
        new_dtsz = (uint32_t)new_dtsz_u64;
    }

    uint64_t new_end_off = (uint64_t)ps
        + page_align_u64(new_ksz, ps)
        + page_align_u64(rsz, ps)
        + page_align_u64(ssz, ps)
        + page_align_u64(new_dtsz, ps);
    uint64_t new_total_sz = new_end_off + (has_seandroid ? SEANDROID_MAGIC_SIZE : 0ULL);

    if (new_total_sz > orig_sz) {
        log_str("err: new boot image exceeds partition size\n");
        goto cleanup;
    }

    /* Update header kernel_size, optional dt_size, and SHA-1 id */
    put_u32_le(g_hdr + 8, new_ksz);
    if (dt_path != NULL) {
        put_u32_le(g_hdr + 40, new_dtsz);
    }

    int dt_src_fd = (dt_path != NULL) ? fd_dt : fd_orig;
    uint64_t dt_src_off = (dt_path != NULL) ? 0ULL : orig_dt_off;

    struct sha1_ctx sha;
    sha1_init(&sha);
    if (hash_section(&sha, fd_kern, 0ULL, new_ksz) < 0
        || hash_section(&sha, fd_orig, orig_r_off, rsz) < 0
        || hash_section(&sha, fd_orig, orig_s_off, ssz) < 0) {
        log_str("err: SHA-1 computation failed\n");
        goto cleanup;
    }
    if (new_dtsz > 0) {
        if (hash_section(&sha, dt_src_fd, dt_src_off, new_dtsz) < 0) {
            log_str("err: SHA-1 dt computation failed\n");
            goto cleanup;
        }
    }
    memset(g_hdr + 576, 0, 32);
    sha1_final(&sha, g_hdr + 576);

    fd_out = sys_open(out_path, O_WRONLY | O_CREAT | O_TRUNC, 0644);
    if (fd_out < 0) {
        log_str("err: cannot create out boot image\n");
        goto cleanup;
    }

    if (write_all_fd(fd_out, g_hdr, ps) < 0
        || copy_padded_section(fd_kern, 0ULL, new_ksz, fd_out, ps) < 0
        || copy_padded_section(fd_orig, orig_r_off, rsz, fd_out, ps) < 0
        || copy_padded_section(fd_orig, orig_s_off, ssz, fd_out, ps) < 0
        || copy_padded_section(dt_src_fd, dt_src_off, new_dtsz, fd_out, ps) < 0) {
        log_str("err: writing repacked boot image failed\n");
        goto cleanup;
    }

    if (has_seandroid) {
        if (write_all_fd(fd_out, SEANDROID_MAGIC, SEANDROID_MAGIC_SIZE) < 0) {
            log_str("err: writing SEANDROIDENFORCE failed\n");
            goto cleanup;
        }
    }

    log_str("repack_qcdt_boot: ok ksz=");
    log_u32(orig_ksz);
    log_str("->");
    log_u32(new_ksz);
    log_str(" rsz=");
    log_u32(rsz);
    log_str(" dt=");
    if (dt_path != NULL) {
        log_u32(dtsz);
        log_str("->");
        log_u32(new_dtsz);
    } else {
        log_u32(dtsz);
    }
    log_str(has_seandroid ? " SEANDROID=1\n" : " SEANDROID=0\n");

    rc = 0;

cleanup:
    if (fd_out >= 0) sys_close(fd_out);
    if (fd_dt >= 0) sys_close(fd_dt);
    if (fd_kern >= 0) sys_close(fd_kern);
    if (fd_orig >= 0) sys_close(fd_orig);
    return rc;
}

#if !(defined(__arm__) && !defined(HOST_POSIX))
int main(int argc, char **argv) {
    return c_main(argc, argv);
}
#endif
