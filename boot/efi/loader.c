/* boot/efi/loader.c — how Fides OS is started from a USB stick.
 *
 * A PC with UEFI firmware starts \EFI\BOOT\BOOTX64.EFI from a FAT partition
 * on removable media: this program, which the firmware runs in its own
 * environment, in 64-bit long mode, with the display already set up.
 *
 * It does what a boot loader does for this kernel, and nothing more:
 *
 *   1. Switch the firmware's watchdog off (it would reset the machine five
 *      minutes into whatever runs next).
 *   2. Say what it found, on the firmware's own screen and on the serial
 *      port: a laptop has no serial port, and a loader that fails in
 *      silence looks like a machine that will not start.
 *   3. Note the display: where the linear framebuffer is, how wide, how deep.
 *      The kernel cannot set a mode on its own yet, and needs none: it
 *      draws into the one the firmware left.
 *   4. Read \kernel.bin, the image `fid emit --boot` makes, into memory,
 *      and take its load address and entry point from its Multiboot header.
 *      It is not started larger than the place it goes (the kernel's image
 *      ends where its screen's back buffer begins). A loader that is itself
 *      signed (for a PC that keeps Secure Boot on) starts it only if the
 *      kernel is signed with the same key: the signature is after the kernel
 *      on the stick (boot/efi/verify.c).
 *      An update that waits beside it (\KERNEL.NEW, \UPDATE.TRY) is
 *      started in its place, once: if the kernel in it does not say that it
 *      came up, the next start is the kernel of before again (see "An
 *      update, tried once").
 *   5. Ask the firmware what memory it still holds. If any of it lies inside
 *      the kernel's own memory (the kernel's table of it: kernel/boot.fd,
 *      written for this program by scripts/kernel-map.py), the kernel is not
 *      started: on a real machine that can hang it, or break its sleep and
 *      restart. The menu says where and offers to start anyway (F).
 *   6. Ask, for four seconds, whether a part of the start is to be left out
 *      this time (a machine that stops while starting is started again with
 *      less of it).
 *   7. Leave the firmware (ExitBootServices): from here the machine is ours.
 *   8. Put the image where it wants to be, write a Multiboot 2 information
 *      structure holding the framebuffer (the kernel reads it: it is how
 *      GRUB would hand one over) and a block of what was asked and found,
 *      and take the processor down from long mode to plain 32-bit protected
 *      mode — the state the kernel's own entry code starts from, as it does
 *      under QEMU -kernel — and enter it, through a few instructions copied
 *      to a low address first (see "The hand-over").
 *
 * Built by scripts/build-efi.sh with any x86-64 gcc that makes Windows
 * programs (MinGW): UEFI uses that calling convention.
 */
#include "efi.h"
#include "verify.h"
/* The kernel's own memory, region by region, and where its image ends: from
 * the kernel's table of it (scripts/kernel-map.py writes this file from
 * kernel/boot.fd before the loader is compiled) */
#include "kmap.h"

/* Where the kernel image is loaded (its header says so too; this is the
 * default) and where the information structure is written: a free page of
 * conventional memory (kernel/layout.fd uses nothing from 0x9000 up) */
#define KERNEL_LOAD_ADDRESS KERNEL_IMAGE_LOAD
#define MBI_ADDRESS 0x9000ULL

/* A block of 64 bytes for the kernel at this address, in the kernel's low
 * memory (nothing of kernel/layout.fd is there): the magic, where the
 * firmware's memory map was copied and how to read it, and where the ACPI
 * tables begin; then what was asked here and what was found */
#define BOOT_INFO_ADDRESS 0x58000ULL
#define BOOT_INFO_MAGIC 0x0000B007F1DE0001ULL
/* A line of text, 256 bytes at most, with the firmware's name and the rest:
 * read by the kernel's report */
#define LOADER_TEXT_ADDRESS 0x58100ULL
/* The hand-over's own instructions, copied here, and their stack */
#define HANDOVER_ADDRESS 0x60000ULL

/* What may be left out of the start: the bits of the choice, as kernel/boot.fd
 * reads them */
#define OPT_NO_SMP 0x001ULL     /* the other processors */
#define OPT_NO_XHCI 0x002ULL    /* USB 3: the stick itself, and keyboards on it */
#define OPT_NO_HDA 0x004ULL     /* the sound controller */
#define OPT_NO_DISKS 0x008ULL   /* NVMe, SATA and ATA disks */
#define OPT_SMALL_DISPLAY 0x020ULL /* a larger display mode: asked for unless this is set */
#define OPT_NO_MOUSE 0x080ULL   /* the PS/2 mouse */
#define OPT_TRACE 0x100ULL      /* the kernel says each step of the start on its screen */
#define OPT_START_ANYWAY 0x200ULL /* the firmware keeps memory inside the kernel's own, and it was asked to start all the same */
#define OPT_ALL (OPT_NO_SMP | OPT_NO_XHCI | OPT_NO_HDA | OPT_NO_DISKS | OPT_NO_MOUSE)

static efi_system_table_t *st;
static void **bs;
/* The firmware's screen, until the firmware is left: then NULL */
static efi_simple_text_output_t *con_out;

/* ─── What the loader says ─────────────────────────────────────────────── */

/* Everything goes to the serial port (COM1), as the kernel's own log does.
 * On a machine without one, writing to these ports does nothing. The port is
 * set to 115200 8N1 first. What the user should see goes to the firmware's
 * screen as well (say). */
static void outb(uint16_t port, uint8_t value)
{
    __asm__ __volatile__("outb %0, %1" : : "a"(value), "Nd"(port));
}

static uint8_t inb(uint16_t port)
{
    uint8_t value;
    __asm__ __volatile__("inb %1, %0" : "=a"(value) : "Nd"(port));
    return value;
}

static void serial_init(void)
{
    outb(0x3FB, 0x80);      /* divisor latch */
    outb(0x3F8, 1);         /* 115200 baud */
    outb(0x3F9, 0);
    outb(0x3FB, 3);         /* 8 bits, no parity, one stop bit */
    outb(0x3FA, 0xC7);      /* FIFO on */
}

static void serial(const char *s)
{
    while (*s) {
        while ((inb(0x3FD) & 0x20) == 0) {
            /* until the transmitter is free */
        }
        outb(0x3F8, (uint8_t)*s++);
    }
}

/* A line of the firmware's screen: its characters are 16-bit */
static int screen_silent;         /* set when the display's mode was changed: the text console is not told */

static void screen(const char *s)
{
    char16_t line[160];
    size_t n = 0;
    if (con_out == NULL || screen_silent) {
        return;
    }
    while (*s && n < 159) {
        line[n++] = (char16_t)(unsigned char)*s++;
    }
    line[n] = 0;
    con_out->output_string(con_out, line);
}

/* Said on the serial port, and on the screen while there is one */
static void say(const char *s)
{
    serial(s);
    screen(s);
}

static char num_buf[21];

static const char *hex(uint64_t v)
{
    static const char digits[] = "0123456789abcdef";
    int i;
    num_buf[0] = '0';
    num_buf[1] = 'x';
    for (i = 0; i < 16; i++) {
        num_buf[2 + i] = digits[(v >> (60 - 4 * i)) & 0xF];
    }
    num_buf[18] = 0;
    return num_buf;
}

static const char *dec(uint64_t v)
{
    int i = sizeof(num_buf) - 1;
    num_buf[i] = 0;
    do {
        num_buf[--i] = (char)('0' + v % 10);
        v /= 10;
    } while (v != 0);
    return num_buf + i;
}

/* gcc may make these itself out of loops and assignments */
void *memset(void *dst, int c, size_t n)
{
    unsigned char *d = dst;
    while (n--) {
        *d++ = (unsigned char)c;
    }
    return dst;
}

void *memcpy(void *dst, const void *src, size_t n)
{
    unsigned char *d = dst;
    const unsigned char *s = src;
    while (n--) {
        *d++ = *s++;
    }
    return dst;
}

/* Append to a text being built: `at` is where its end is */
static size_t append(char *to, size_t at, const char *from)
{
    while (*from && at < 250) {
        to[at++] = *from++;
    }
    to[at] = 0;
    return at;
}

/* The Multiboot header of the kernel image, as `fid emit --boot` writes it
 * at file offset 8: the fields of the a.out kludge are what matter here */
#define MULTIBOOT_HEADER_MAGIC 0x1BADB002u
#define MULTIBOOT_HEADER_FLAG_KLUDGE 0x00010000u

static uint32_t read32(const unsigned char *p)
{
    return (uint32_t)p[0] | ((uint32_t)p[1] << 8) | ((uint32_t)p[2] << 16) | ((uint32_t)p[3] << 24);
}

/* ─── Files ────────────────────────────────────────────────────────────── */

/* A step that failed, and what the firmware answered */
static void said(const char *step, efi_status_t status)
{
    say("The loader could not go on: ");
    say(step);
    say(", the firmware answered ");
    say(hex(status));
    say("\r\n");
}

static efi_status_t read_file(void *fs, const char16_t *name, void **buffer, size_t *size)
{
    efi_simple_file_system_t *volume = fs;
    efi_file_t *root = NULL;
    efi_file_t *file = NULL;
    efi_guid_t info_guid = EFI_GUID_FILE_INFO;
    /* EFI_FILE_INFO ends in the name: room for it is part of the size */
    uint8_t info_buffer[128];
    efi_file_info_t *info = (efi_file_info_t *)info_buffer;
    size_t info_size = sizeof(info_buffer);
    efi_status_t status;

    *buffer = NULL;
    *size = 0;
    status = volume->open_volume(volume, &root);
    if (status != EFI_SUCCESS) {
        said("opening the volume", status);
        return status;
    }
    status = root->open(root, &file, (char16_t *)name, EFI_FILE_MODE_READ, 0);
    if (status != EFI_SUCCESS) {
        said("opening the file", status);
        root->close(root);
        return status;
    }
    status = file->get_info(file, &info_guid, &info_size, info);
    if (status != EFI_SUCCESS || info->file_size == 0) {
        said("asking the file's size", status == EFI_SUCCESS ? EFI_LOAD_ERROR : status);
        file->close(file);
        root->close(root);
        return EFI_LOAD_ERROR;
    }
    *size = (size_t)info->file_size;
    status = ((efi_status_t (*)(uint32_t, size_t, void **))bs[BS_ALLOCATE_POOL])(EFI_BOOT_SERVICES_DATA, *size, buffer);
    if (status != EFI_SUCCESS) {
        said("memory for the file", status);
        file->close(file);
        root->close(root);
        return status;
    }
    status = file->read(file, size, *buffer);
    file->close(file);
    root->close(root);
    if (status != EFI_SUCCESS) {
        said("reading the file", status);
        ((efi_status_t (*)(void *))bs[BS_FREE_POOL])(*buffer);
        *buffer = NULL;
    }
    return status;
}

/* The volume the loader was started from: through the image's own device.
 * Returns EFI_SUCCESS and the file system protocol, or the error. */
static efi_status_t own_volume(efi_handle_t image, void **fs)
{
    efi_guid_t loaded_image_guid = EFI_GUID_LOADED_IMAGE;
    efi_guid_t file_system_guid = EFI_GUID_SIMPLE_FILE_SYSTEM;
    efi_loaded_image_t *loaded = NULL;
    efi_status_t status;

    status = ((efi_status_t (*)(efi_handle_t, efi_guid_t *, void **))bs[BS_HANDLE_PROTOCOL])(
        image, &loaded_image_guid, (void **)&loaded);
    if (status != EFI_SUCCESS) {
        return status;
    }
    return ((efi_status_t (*)(efi_handle_t, efi_guid_t *, void **))bs[BS_HANDLE_PROTOCOL])(
        loaded->device_handle, &file_system_guid, fs);
}

/* Whether this loader is itself signed: the certificate table of its own
 * image, as the firmware loaded it, says so. (The headers are read where the
 * firmware put them: it verified these very bytes before starting them. When
 * that cannot be told, the answer is that it is, and the kernel has to be
 * signed.) */
static int loader_is_signed(efi_handle_t image)
{
    efi_guid_t loaded_image_guid = EFI_GUID_LOADED_IMAGE;
    efi_loaded_image_t *loaded = NULL;
    const unsigned char *base, *directories;
    uint32_t pe, count, magic;

    if (((efi_status_t (*)(efi_handle_t, efi_guid_t *, void **))bs[BS_HANDLE_PROTOCOL])(
            image, &loaded_image_guid, (void **)&loaded) != EFI_SUCCESS
        || loaded == NULL || loaded->image_base == NULL || loaded->image_size < 0x40) {
        return 1;
    }
    base = loaded->image_base;
    if (base[0] != 'M' || base[1] != 'Z') {
        return 1;
    }
    pe = read32(base + 0x3c);
    if ((uint64_t)pe + 24 + 112 + 8 * 5 > loaded->image_size || read32(base + pe) != 0x00004550) {
        return 1;
    }
    magic = (uint32_t)base[pe + 24] | (uint32_t)base[pe + 25] << 8;
    if (magic == 0x20b) {
        /* PE32+: the count of the data directories, then the directories */
        count = read32(base + pe + 24 + 108);
        directories = base + pe + 24 + 112;
    } else if (magic == 0x10b) {
        count = read32(base + pe + 24 + 92);
        directories = base + pe + 24 + 96;
    } else {
        return 1;
    }
    /* The fifth directory is the certificate table: where it is, and its
     * size, which is none in a program not signed */
    return count < 5 || read32(directories + 4 * 8 + 4) != 0;
}

/* Whether a file is on the volume (nothing is said when it is not) */
static int file_there(void *fs, const char16_t *name)
{
    efi_simple_file_system_t *volume = fs;
    efi_file_t *root = NULL;
    efi_file_t *file = NULL;
    int there = 0;

    if (volume->open_volume(volume, &root) == EFI_SUCCESS) {
        if (root->open(root, &file, (char16_t *)name, EFI_FILE_MODE_READ, 0) == EFI_SUCCESS) {
            file->close(file);
            there = 1;
        }
        root->close(root);
    }
    return there;
}

static uint64_t options;            /* what is to be left out (OPT_*) */

/* ─── The display ──────────────────────────────────────────────────────── */

static uint64_t fb_address;
static uint64_t fb_size;
static uint32_t fb_pitch, fb_width, fb_height, fb_bpp, fb_format;

static uint32_t fw_width, fw_height;    /* the mode the firmware had the display in */

/* The mode in use, read into the framebuffer's facts; 0 when the kernel
 * cannot draw in it */
static int take_mode(efi_gop_t *gop)
{
    efi_gop_mode_info_t *info = gop->mode->info;

    fb_address = gop->mode->frame_buffer_base;
    fb_size = gop->mode->frame_buffer_size;
    fb_pitch = info->pixels_per_scan_line;
    fb_width = info->horizontal_resolution;
    fb_height = info->vertical_resolution;
    fb_format = info->pixel_format;
    if (fb_format == EFI_PIXEL_RED_GREEN_BLUE_RESERVED || fb_format == EFI_PIXEL_BLUE_GREEN_RED_RESERVED) {
        fb_pitch *= 4;
        fb_bpp = 32;
    } else if (fb_format == EFI_PIXEL_BIT_MASK) {
        /* The masks of a pixel bit mask format are three 32-bit words */
        const uint32_t *mask = (const uint32_t *)info->pixel_information;
        uint32_t bits = 0;
        int i;
        for (i = 0; i < 3; i++) {
            uint32_t m = mask[i];
            while (m) {
                bits += m & 1;
                m >>= 1;
            }
        }
        if (bits != 32 && bits != 24) {
            fb_format = EFI_PIXEL_BLT_ONLY;    /* not what the kernel draws */
        }
        fb_bpp = bits;
        fb_pitch *= bits / 8;
    }
    if (fb_format == EFI_PIXEL_BLT_ONLY) {
        fb_address = 0;
        return 0;
    }
    return 1;
}

static efi_gop_t *find_gop(void)
{
    efi_guid_t gop_guid = EFI_GUID_GRAPHICS_OUTPUT;
    efi_gop_t *gop = NULL;
    efi_status_t status;

    status = ((efi_status_t (*)(efi_guid_t *, void *, void **))bs[BS_LOCATE_PROTOCOL])(&gop_guid, NULL, (void **)&gop);
    if (status != EFI_SUCCESS || gop == NULL || gop->mode == NULL || gop->mode->info == NULL) {
        return NULL;
    }
    return gop;
}

static void describe_display(void)
{
    efi_gop_t *gop = find_gop();

    if (gop == NULL) {
        say("No graphics output protocol: the kernel will have no display.\r\n");
        return;
    }
    if (take_mode(gop) == 0) {
        say("The display is in a mode the kernel cannot draw in.\r\n");
        return;
    }
    fw_width = fb_width;
    fw_height = fb_height;
    say("Display: ");
    say(dec(fb_width));
    say(" by ");
    say(dec(fb_height));
    say(", ");
    say(dec(fb_bpp));
    say(" bits, at ");
    say(hex(fb_address));
    say(" (mode ");
    say(dec(gop->mode->mode));
    say(" of ");
    say(dec(gop->mode->max_mode));
    say(")\r\n");
}

/* A mode of the display's own size, where the firmware has one: of its modes
 * with the pixel format of the one in use (and the masks, with a pixel bit
 * mask), at most 1920 by 1200 and at least 640 wide, the one with the most
 * pixels, if that has more than the mode in use. The kernel's desktop is
 * laid out for such a size; many a firmware starts at a small one. Not
 * asked for when OPT_SMALL_DISPLAY is set (key 6 at the menu): a firmware
 * whose mode change is faulty then keeps the one it has. */
static void choose_display_mode(void)
{
    efi_gop_t *gop;
    efi_gop_mode_info_t *info;
    efi_status_t status;
    uint32_t now, best, i, now_format;
    const uint32_t *now_masks;
    uint64_t best_pixels;

    if (options & OPT_SMALL_DISPLAY) {
        return;
    }
    gop = find_gop();
    if (gop == NULL || gop->query_mode == NULL || gop->set_mode == NULL || fb_address == 0) {
        return;
    }
    now = gop->mode->mode;
    now_format = gop->mode->info->pixel_format;
    now_masks = (const uint32_t *)gop->mode->info->pixel_information;
    best = now;
    best_pixels = (uint64_t)fb_width * fb_height;
    if (gop->mode->max_mode > 200) {
        return;
    }
    for (i = 0; i < gop->mode->max_mode; i++) {
        uint64_t pixels;
        size_t size = 0;

        info = NULL;
        status = ((efi_status_t (*)(efi_gop_t *, uint32_t, size_t *, efi_gop_mode_info_t **))gop->query_mode)(gop, i, &size, &info);
        if (status != EFI_SUCCESS || info == NULL || size < sizeof(efi_gop_mode_info_t)) {
            continue;
        }
        if (info->pixel_format == now_format
            && (now_format != EFI_PIXEL_BIT_MASK
                || (info->pixel_information[0] == now_masks[0] && info->pixel_information[1] == now_masks[1]
                    && info->pixel_information[2] == now_masks[2]))
            && info->pixels_per_scan_line != 0
            && info->horizontal_resolution >= 640 && info->horizontal_resolution <= 1920
            && info->vertical_resolution >= 480 && info->vertical_resolution <= 1200) {
            pixels = (uint64_t)info->horizontal_resolution * info->vertical_resolution;
            if (pixels > best_pixels) {
                best_pixels = pixels;
                best = i;
            }
        }
        ((efi_status_t (*)(void *))bs[BS_FREE_POOL])(info);
    }
    if (best == now) {
        return;
    }
    status = ((efi_status_t (*)(efi_gop_t *, uint32_t))gop->set_mode)(gop, best);
    if (status != EFI_SUCCESS || gop->mode->info == NULL || take_mode(gop) == 0) {
        /* Not changed: back to what there was, if the firmware will */
        serial("The display's mode was not changed: ");
        serial(hex((uint64_t)status));
        if (gop->mode->mode != now) {
            ((efi_status_t (*)(efi_gop_t *, uint32_t))gop->set_mode)(gop, now);
            take_mode(gop);
        }
        return;
    }
    /* Changed behind the firmware's text console, which still goes by the
     * old mode: nothing more is drawn by the firmware */
    screen_silent = 1;
    serial("Display mode changed: ");
    serial(dec(fb_width));
    serial(" by ");
    serial(dec(fb_height));
    serial(", ");
    serial(dec(fb_bpp));
    serial(" bits, at ");
    serial(hex(fb_address));
    serial(" (mode ");
    serial(dec(gop->mode->mode));
    serial(" of ");
    serial(dec(gop->mode->max_mode));
    serial(")\r\n");
}

/* ─── The memory map ───────────────────────────────────────────────────── */

static efi_memory_descriptor_t *memory_map;
static size_t memory_map_size, map_key, descriptor_size, descriptor_version;
static size_t map_room;           /* what the buffer of the map holds */
static int kept_count;            /* where the firmware keeps memory inside the kernel's own */

/* The kinds of memory the firmware tells of in its map (its numbering). What
 * was the loader's and its boot services' is the kernel's once the firmware is
 * left, as conventional memory is. (Not efi.h's EFI_BOOT_SERVICES_DATA: that
 * is the kind the loader asks pool memory for, and is 3 there.) */
#define MAP_LOADER_CODE 1
#define MAP_LOADER_DATA 2
#define MAP_BOOT_SERVICES_CODE 3
#define MAP_BOOT_SERVICES_DATA 4

/* Whether a kind of memory stays the firmware's once it is left (the kernel's
 * own rule, kernel/boot.fd: everything but conventional memory and what the
 * loader and the boot services used) */
static int type_is_kept(uint32_t type)
{
    return !(type == EFI_CONVENTIONAL_MEMORY || type == MAP_LOADER_CODE || type == MAP_LOADER_DATA ||
             type == MAP_BOOT_SERVICES_CODE || type == MAP_BOOT_SERVICES_DATA);
}

/* Where the firmware keeps memory inside the kernel's own (kernel_regions):
 * how many places, each one said when `show` is set. What the firmware keeps
 * it may use at any time (its runtime services, its sleep and restart, what
 * it keeps from the operating system altogether): inside the kernel's own it
 * would be written over by the kernel at its start, or the kernel by it. */
static int kept_inside(int show)
{
    size_t at;
    int r, kept = 0;
    for (r = 0; r < KERNEL_REGIONS; r++) {
        for (at = 0; at + descriptor_size <= memory_map_size; at += descriptor_size) {
            efi_memory_descriptor_t *d = (efi_memory_descriptor_t *)((char *)memory_map + at);
            uint64_t start = d->physical_start;
            uint64_t end = start + d->number_of_pages * 4096;
            if (kernel_regions[r].start < end && kernel_regions[r].end > start && type_is_kept(d->type)) {
                kept++;
                if (show) {
                    say("  the firmware keeps ");
                    say(hex(start < kernel_regions[r].start ? kernel_regions[r].start : start));
                    say("-");
                    say(hex(end > kernel_regions[r].end ? kernel_regions[r].end : end));
                    say(" (of kind ");
                    say(dec(d->type));
                    say("): inside the ");
                    say(kernel_regions[r].name);
                    say("\r\n");
                }
            }
        }
    }
    return kept;
}

/* The firmware's memory map as it is now, into a buffer of the firmware's:
 * how big it is, then room for 8 KB more (it grows as the firmware works),
 * then the map itself */
static efi_status_t take_map(void)
{
    efi_status_t status;
    map_room = 0;
    ((efi_status_t (*)(size_t *, void *, size_t *, size_t *, size_t *))bs[BS_GET_MEMORY_MAP])(
        &map_room, NULL, &map_key, &descriptor_size, &descriptor_version);
    if (map_room == 0) {
        return EFI_LOAD_ERROR;
    }
    map_room += 8192;
    status = ((efi_status_t (*)(uint32_t, size_t, void **))bs[BS_ALLOCATE_POOL])(
        EFI_BOOT_SERVICES_DATA, map_room, (void **)&memory_map);
    if (status != EFI_SUCCESS) {
        memory_map = NULL;
        return status;
    }
    memory_map_size = map_room;
    return ((efi_status_t (*)(size_t *, void *, size_t *, size_t *, size_t *))bs[BS_GET_MEMORY_MAP])(
        &memory_map_size, memory_map, &map_key, &descriptor_size, &descriptor_version);
}

/* Say what the map holds, on the serial port: every entry. Said before the
 * firmware is left, from the map that matters (what the firmware still holds
 * inside the kernel's own was said before the menu, which had to know). */
static void describe_map(void)
{
    size_t at;
    int n = 0;
    serial("The firmware's memory map (");
    serial(dec(descriptor_size));
    serial(" bytes an entry):\r\n");
    for (at = 0; at + descriptor_size <= memory_map_size; at += descriptor_size) {
        efi_memory_descriptor_t *d = (efi_memory_descriptor_t *)((char *)memory_map + at);
        n++;
        serial("  ");
        serial(dec(d->type));
        serial(" at ");
        serial(hex(d->physical_start));
        serial(", pages ");
        serial(dec(d->number_of_pages));
        serial(", attribute ");
        serial(hex(d->attribute));
        serial("\r\n");
    }
    serial("  (");
    serial(dec(n));
    serial(" entries, ");
    serial(dec(memory_map_size));
    serial(" bytes)\r\n");
}

/* The memory map, and the firmware left. The map was taken before the menu;
 * it is read again into the same buffer (the firmware has worked since, and
 * the menu may have put a key into it), into a bigger one if it no longer
 * fits. From the last map to the leaving nothing of the firmware is called
 * but these two: the map changes with anything the firmware does, and leaving
 * is refused (the key is not the latest) until it is taken again. */
static efi_status_t leave_firmware(efi_handle_t image)
{
    efi_status_t status;
    int tries;

    if (memory_map == NULL) {
        return EFI_LOAD_ERROR;
    }
    memory_map_size = map_room;
    status = ((efi_status_t (*)(size_t *, void *, size_t *, size_t *, size_t *))bs[BS_GET_MEMORY_MAP])(
        &memory_map_size, memory_map, &map_key, &descriptor_size, &descriptor_version);
    if (status == EFI_BUFFER_TOO_SMALL) {
        ((efi_status_t (*)(void *))bs[BS_FREE_POOL])(memory_map);
        memory_map = NULL;
        status = take_map();
    }
    if (status != EFI_SUCCESS) {
        return status;
    }
    describe_map();
    for (tries = 0; tries < 5; tries++) {
        memory_map_size = map_room;
        status = ((efi_status_t (*)(size_t *, void *, size_t *, size_t *, size_t *))bs[BS_GET_MEMORY_MAP])(
            &memory_map_size, memory_map, &map_key, &descriptor_size, &descriptor_version);
        if (status != EFI_SUCCESS) {
            return status;
        }
        status = ((efi_status_t (*)(efi_handle_t, size_t))bs[BS_EXIT_BOOT_SERVICES])(image, map_key);
        if (status == EFI_SUCCESS) {
            return status;
        }
    }
    return status;
}

/* ─── What was asked and found ─────────────────────────────────────────── */

static char loader_text[256];       /* the line the kernel's report reads */

/* The place of a GUID, written as the header's macros have them (the braces
 * of the macro are the compound literal's own: a second pair would put the
 * whole into its first field and leave the rest zero) */
#define GUID_HERE(g) (&(efi_guid_t)g)

/* A variable of the firmware's, read: its name, the GUID it is kept under,
 * and how many bytes there is room for; the firmware says how many it holds.
 * (EFI keeps its own variables, SecureBoot among them, under the GUID of its
 * global variables; the lists of keys and the switches of a maker have GUIDs
 * of their own: one under another GUID is not found.) Reading one is a
 * service of the firmware's runtime table (not of its boot services); like
 * them, it answers only until the firmware is left. */
static efi_status_t get_variable(const char16_t *name, const efi_guid_t *guid, size_t *size, void *data)
{
    void **rs = (void **)((char *)st->runtime_services + sizeof(efi_table_header_t));
    return ((efi_status_t (*)(char16_t *, efi_guid_t *, uint32_t *, size_t *, void *))rs[RS_GET_VARIABLE])(
        (char16_t *)name, (efi_guid_t *)guid, NULL, size, data);
}

/* How many bytes a variable of the firmware holds; 0 when there is none or
 * the firmware does not say. Asked with no room for it: one that is there
 * answers EFI_BUFFER_TOO_SMALL and its size. */
static size_t variable_size(const char16_t *name, const efi_guid_t *guid)
{
    size_t size = 0;
    efi_status_t status = get_variable(name, guid, &size, NULL);
    return (status == EFI_BUFFER_TOO_SMALL || status == EFI_SUCCESS) ? size : 0;
}

/* A variable of one byte of the firmware's: EFI_SUCCESS when it is read.
 * (Asked once, with room for the byte. What the firmware answered is kept,
 * for the line of diagnosis on the serial port.) */
static efi_status_t read_answer;

static efi_status_t read_u8(const char16_t *name, const efi_guid_t *guid, uint8_t *value)
{
    size_t size = 1;
    read_answer = get_variable(name, guid, &size, value);
    return read_answer == EFI_SUCCESS && size == 1 ? EFI_SUCCESS : EFI_NOT_FOUND;
}

static int secure_boot_state = 2;  /* asked before the firmware is left (write_loader_text) */
static int setup_mode_state = 2;   /* the same */
static int audit_mode_state = 2;   /* the same */
static size_t pk_size;             /* the bytes of the key of the platform, 0 when there is none */

/* Whether Secure Boot is on: 1, 0, or 2 when the firmware does not say. A
 * call into the firmware: only while it is still there. */
static int secure_boot(void)
{
    uint8_t v = 0;
    efi_status_t status;
    if (st->header.revision < 0x20000) {
        return 2;
    }
    status = read_u8(u"SecureBoot", GUID_HERE(EFI_GUID_GLOBAL_VARIABLE), &v);
    if (status != EFI_SUCCESS) {
        return 2;
    }
    return v ? 1 : 0;
}

/* Whether the firmware has no key of the platform yet (any program may put
 * one in): 1, 0, or 2 when it does not say. Asked of the key itself rather
 * than of the variable that says the same (SetupMode). */
static int setup_mode(void)
{
    if (st->header.revision < 0x20000) {
        return 2;
    }
    /* (EFI_NOT_FOUND is how one that is not there answers) */
    pk_size = variable_size(u"PK", GUID_HERE(EFI_GUID_GLOBAL_VARIABLE));
    return pk_size != 0 ? 0 : 1;
}

/* Whether the firmware goes through the check of signatures only to record
 * their outcome: 1, 0, or 2 when it does not say */
static int audit_mode(void)
{
    uint8_t v = 0;
    return read_u8(u"AuditMode", GUID_HERE(EFI_GUID_GLOBAL_VARIABLE), &v) == EFI_SUCCESS ? (v ? 1 : 0) : 2;
}

/* The certificate of Fides OS's key (FIDES.CER on the stick next to this
 * loader), read before the menu when the firmware's lists of keys are open;
 * NULL otherwise */
static void *cert_buffer;
static size_t cert_size;

/* The key of the platform ready to go in (FIDES.PK on the stick, next to the
 * loader): the same list of the one certificate, with a time stamp and a
 * signature of it made by that very key before it, for a firmware that takes
 * the key of the platform in no other way (scripts/sign-efi.py makes it).
 * NULL when the stick has none, or when what it holds is not this key */
static void *pk_buffer;
static size_t pk_size;

/* Whether two ranges of bytes are the same */
static int same(const void *a, const void *b, size_t n)
{
    const uint8_t *x = a, *y = b;
    while (n--) {
        if (*x++ != *y++) {
            return 0;
        }
    }
    return 1;
}

/* A 32-bit count, least significant byte first */
static uint32_t get_4(const uint8_t *at)
{
    return (uint32_t)at[0] | (uint32_t)at[1] << 8 | (uint32_t)at[2] << 16 | (uint32_t)at[3] << 24;
}

/* Whether what the stick has as the key of the platform is the key of this
 * stick: a time stamp and a signature, then the one list holding the
 * certificate FIDES.CER holds. (The signature cannot be checked here: the
 * firmware does. This is that no other key goes in from a file of another
 * stick, which would close this machine to this one.) */
static int pk_is_ours(const uint8_t *pk, size_t size)
{
    efi_guid_t type = EFI_GUID_CERT_X509;
    const uint8_t *listing;
    uint32_t length;
    if (pk == NULL || cert_buffer == NULL || cert_size < 64) {
        return 0;
    }
    /* (A time stamp of 16 bytes, the descriptor of a signature whose length
     * counts the whole of it from its own beginning, then the list) */
    if (size < 40 + 28 + 16 + cert_size || pk[22] != 0xf1 || pk[23] != 0x0e) {
        return 0;
    }
    length = get_4(pk + 16);
    if (length < 24 || 16 + (size_t)length + 28 + 16 + cert_size != size) {
        return 0;
    }
    listing = pk + 16 + length;
    if (!same(listing, &type, 16)) {
        return 0;
    }
    return get_4(listing + 16) == size - (16 + length) && get_4(listing + 20) == 0
        && get_4(listing + 24) == 16 + cert_size && same(listing + 44, cert_buffer, cert_size);
}

/* One variable of the firmware's, written for good (kept over restarts,
 * readable by the system that starts later) */
static efi_status_t put_variable(const char16_t *name, efi_guid_t guid, uint32_t attributes, size_t size, void *data)
{
    void **rs = (void **)((char *)st->runtime_services + sizeof(efi_table_header_t));
    return ((efi_status_t (*)(char16_t *, efi_guid_t *, uint32_t, size_t, void *))rs[RS_SET_VARIABLE])(
        (char16_t *)name, &guid, attributes, size, data);
}

/* What a list of keys goes in with: kept, readable by the firmware's services
 * and by the system, and written as with a signature (one with a time stamp:
 * the firmware takes the lists in no other form, signed or, while they are
 * open, with the descriptor of a signature and nothing in it) */
#define VARIABLE_KEPT 0x00000007
#define VARIABLE_TIME_BASED_AUTH 0x00000020

/* A 32-bit count into the three bytes a list keeps it in */
static void put_3(uint8_t *at, size_t value)
{
    at[0] = (uint8_t)value;
    at[1] = (uint8_t)(value >> 8);
    at[2] = (uint8_t)(value >> 16);
}

/* The key of Fides OS put into the firmware's three lists: db (the
 * signatures in it start programs), KEK (who may change db), and PK, the key
 * of the platform, last: with it Secure Boot is on for good. Each list holds
 * the one certificate. Before each stands a time stamp and the descriptor of
 * a signature, as the firmware's own tools of enrollment put them there; the
 * time stamp is none, as theirs is. The key of the platform goes in as the
 * stick has it, signed by the key in it, when the stick has it so. The
 * machine is restarted at the end; a firmware whose restart does not happen
 * comes back here. */
static void enroll_key(void)
{
    efi_guid_t image_db = EFI_GUID_IMAGE_SECURITY_DATABASE;
    efi_guid_t global = EFI_GUID_GLOBAL_VARIABLE;
    efi_guid_t type = EFI_GUID_CERT_X509;
    efi_guid_t owner = EFI_GUID_FIDES_ENROLL_OWNER;
    efi_guid_t pkcs7 = EFI_GUID_CERT_PKCS7;
    efi_status_t status;
    uint8_t *list;
    const size_t head = 40;        /* 16 of time stamp, then the descriptor */
    const size_t one = 28 + 16 + cert_size;
    size_t total = head + one;
    size_t i;

    say("\r\n\r\nPutting the key of Fides OS into this machine's firmware: db ... ");
    status = ((efi_status_t (*)(uint32_t, size_t, void **))bs[BS_ALLOCATE_POOL])(EFI_BOOT_SERVICES_DATA, total, (void **)&list);
    if (status == EFI_SUCCESS) {
        for (i = 0; i < total; i++) {
            list[i] = 0;
        }
        /* The descriptor of a signature: its own length, its revision and its
         * kind (a GUID names what would follow), and the GUID of a PKCS#7
         * signature; nothing follows it here: the lists are open */
        list[16] = 24;
        list[20] = 0x02;
        list[22] = 0xf1;
        list[23] = 0x0e;
        memcpy(list + 24, &pkcs7, 16);
        /* The list of signatures: its kind (a certificate), its size, the size
         * of the header before the first (none), the size of one (who put it
         * in, then the certificate), then the one; the sizes are 32-bit,
         * least first */
        memcpy(list + head, &type, 16);
        put_3(list + head + 16, one);
        put_3(list + head + 24, 16 + cert_size);
        memcpy(list + head + 28, &owner, 16);
        memcpy(list + head + 44, cert_buffer, cert_size);
        status = put_variable(u"db", image_db, VARIABLE_KEPT | VARIABLE_TIME_BASED_AUTH, total, list);
        say(status == EFI_SUCCESS ? "done" : hex(status));
        if (status == EFI_SUCCESS) {
            say("; KEK ... ");
            status = put_variable(u"KEK", global, VARIABLE_KEPT | VARIABLE_TIME_BASED_AUTH, total, list);
            say(status == EFI_SUCCESS ? "done" : hex(status));
        }
        if (status == EFI_SUCCESS) {
            say("; PK ... ");
            /* (Some firmware, the emulator's among it, takes the key of the
             * platform only signed by the key in it: the stick has it so.
             * The rest take it as the other lists; tried when the first is
             * not taken.) */
            if (pk_buffer != NULL) {
                status = put_variable(u"PK", global, VARIABLE_KEPT | VARIABLE_TIME_BASED_AUTH, pk_size, pk_buffer);
            }
            if (pk_buffer == NULL || status != EFI_SUCCESS) {
                status = put_variable(u"PK", global, VARIABLE_KEPT | VARIABLE_TIME_BASED_AUTH, total, list);
            }
            say(status == EFI_SUCCESS ? "done" : hex(status));
        }
        ((efi_status_t (*)(void *))bs[BS_FREE_POOL])(list);
    } else {
        say("no memory for the lists");
    }
    ((efi_status_t (*)(void *))bs[BS_FREE_POOL])(cert_buffer);
    cert_buffer = NULL;
    if (pk_buffer != NULL) {
        ((efi_status_t (*)(void *))bs[BS_FREE_POOL])(pk_buffer);
        pk_buffer = NULL;
    }
    say(".\r\n");
    if (status != EFI_SUCCESS) {
        say("The firmware would not take all of it (its answers are above).\r\n");
        say("Nothing is different for this machine until the key of the platform\r\n");
        say("is in: Secure Boot is as it was.\r\n");
    } else {
        /* Some firmwares (the emulator's, for one) have a switch of their own
         * for Secure Boot in its setup: it is on before anything else */
        uint8_t enable = 0;
        efi_guid_t secure_enable = EFI_GUID_SECURE_BOOT_ENABLE;
        if (read_u8(u"SecureBootEnable", &secure_enable, &enable) == EFI_SUCCESS && enable == 0) {
            enable = 1;
            put_variable(u"SecureBootEnable", secure_enable, VARIABLE_KEPT, 1, &enable);
            say("Secure Boot was switched off in this machine's setup: switched on.\r\n");
        }
        /* (The firmware may say it only after its restart) */
        if (secure_boot() == 1) {
            say("The firmware says Secure Boot is on now.\r\n");
        }
        say("\r\nThe key is in. Restarting the machine: from now on it starts,\r\n");
        say("with Secure Boot on, only what Fides OS signed.\r\n");
        ((void (*)(uint32_t, efi_status_t, size_t, char16_t *))((void **)((char *)st->runtime_services + sizeof(efi_table_header_t)))[RS_RESET_SYSTEM])(
            0, EFI_SUCCESS, 0, NULL);
        say("The firmware did not restart: switch the machine off and on.\r\n");
    }
    /* A moment to read it: the menu comes again */
    ((efi_status_t (*)(size_t))bs[BS_STALL])(3000000);
}

/* Whether \KERNEL.OLD is on this disk, and whether it is to be started this
 * time: for a new version that came up, and is found not to be liked, on a
 * machine where `update back` cannot be typed in it */
static int old_there, old_wanted;

/* The menu, as it stands */
static void show_options(int seconds)
{
    con_out->clear_screen(con_out);
    say("Fides OS loader\r\n\r\n");
    say("Leave a part of the start out this time, for a machine that stops\r\n");
    say("while starting. The choice is not kept.\r\n\r\n");
    say("  1  other processors                     ");
    say(options & OPT_NO_SMP ? "out" : "in");
    say("\r\n  2  USB 3 (the stick, USB keyboards)   ");
    say(options & OPT_NO_XHCI ? "out" : "in");
    say("\r\n  3  sound                               ");
    say(options & OPT_NO_HDA ? "out" : "in");
    say("\r\n  4  NVMe, SATA and ATA disks            ");
    say(options & OPT_NO_DISKS ? "out" : "in");
    say("\r\n  5  PS/2 mouse                          ");
    say(options & OPT_NO_MOUSE ? "out" : "in");
    say("\r\n  6  a larger display mode (1920 by 1200 at most)  ");
    say(options & OPT_SMALL_DISPLAY ? "out" : "in");
    say("\r\n  T  the kernel says each step on screen  ");
    say(options & OPT_TRACE ? "on" : "off");
    if (old_there) {
        say("\r\n  O  start the version of before the last update, this once  ");
        say(old_wanted ? "yes" : "no");
    }
    if (cert_buffer != NULL) {
        say("\r\n  E  put the key of Fides OS into this machine's firmware. Its lists");
        say("\r\n     of keys are open now (no key of the platform is set). Once");
        say("\r\n     ours is in, Secure Boot is on for good here: this machine");
        say("\r\n     starts only what Fides OS signed, and no other system,");
        say("\r\n     Windows or another, until their keys are put back in its");
        say("\r\n     setup.");
    }
    if (kept_count > 0) {
        say("\r\n\r\nWARNING: this machine's firmware keeps memory inside the kernel's own, in");
        say("\r\n");
        say(dec(kept_count));
        say(" place");
        say(kept_count == 1 ? "" : "s");
        say(" (said before this menu). While it does, the kernel is not started:");
        say("\r\non a real machine that can hang it, or break its sleep and restart.");
        say("\r\n  F  start anyway. For a machine that is to be looked at, not to work on.");
    }
    say("\r\n\r\nA key of 1 to 6 turns a part over, 0 all of them, Enter starts at\r\n");
    if (kept_count > 0) {
        say("once only after F; without F, the machine goes back to the firmware.\r\n\r\n");
        say("  Without F, not starting for ");
    } else {
        say("once; with no key, everything starts.\r\n\r\n");
        say("  Starting in ");
    }
    say(dec(seconds));
    say(" s");
}

/* A key of the keyboard, from the controller itself (ports 0x64 and 0x60):
 * no call into the firmware for it (the firmware's own reading of a key
 * made the emulator's firmware fault). The firmware's keyboard driver looks
 * at the same buffer every 20 ms or so; the loader looks every millisecond
 * while it waits, so that it is nearly always the first.
 *
 * The controller's buffer is full when bit 0 of its status is 1; bit 5 says
 * the byte is the mouse's (left for the firmware's mouse driver). The
 * keyboard's make codes come as the controller translates them (set 1) or as
 * the keyboard sends them (set 2); a break code is a make code with its
 * highest bit (set 1) or 0xF0 before it (set 2). What is answered: the
 * character of a key of the menu ('1' to '6', '0', 't', 'o', 'e', 'f'), 13
 * for Enter, and 0 for anything else, a break code, or no key. */
static int key_skip;        /* the keyboard said a break code follows (its set 2) */

static char key_read(void)
{
    uint8_t status = inb(0x64);
    uint8_t c;
    if ((status & 0x21) != 0x01) {
        return 0;
    }
    c = inb(0x60);
    if (c == 0xF0) {
        key_skip = 1;
        return 0;
    }
    if (c >= 0x80 || key_skip != 0) {
        key_skip = 0;
        return 0;
    }
    switch (c) {
    case 0x02: case 0x16: return '1';
    case 0x03: case 0x1E: return '2';
    case 0x04: case 0x26: return '3';
    case 0x05: case 0x25: return '4';
    case 0x06: case 0x2E: return '5';
    case 0x07: case 0x36: return '6';
    case 0x0B: case 0x45: return '0';
    case 0x12: case 0x24: return 'e';
    case 0x14: case 0x2C: return 't';
    case 0x18: case 0x44: return 'o';
    case 0x21: case 0x2B: return 'f';
    case 0x1C: case 0x5A: return 13;
    default: return 0;
    }
}

/* After a refusal, before the firmware is given the machine back (it would
 * go on to its next start-up choice, which may be another system): wait for
 * Enter, as long as it takes. Without a screen there is no one to ask: five
 * seconds. */
static void wait_before_leaving(void)
{
    if (con_out == NULL) {
        ((efi_status_t (*)(size_t))bs[BS_STALL])(5000000);
        return;
    }
    say("\r\nPress Enter to give the machine back to the firmware.\r\n");
    while (key_read() != 13) {
        ((efi_status_t (*)(size_t))bs[BS_STALL])(1000);
    }
}

/* The menu: what is to be left out this time. A key of 1 to 6 turns one part
 * over, 0 all of them, T the kernel's trace on the screen, Enter starts at
 * once; with no key in four seconds, everything starts. With the firmware
 * keeping memory inside the kernel's own, nothing starts without F, which
 * says to start all the same, and the wait is half a minute. (Only the
 * keyboard on the machine's own controller: a keyboard on USB is the
 * firmware's to read, and is not asked.) */
static uint64_t ask_options(void)
{
    int seconds, slice, i;
    int wait = kept_count > 0 ? 30 : 4;

    if (con_out == NULL) {
        return options;
    }
    show_options(wait);
    for (seconds = wait; seconds > 0; seconds--) {
        /* A second: a thousand waits of a millisecond, the keys looked for
         * after each (the firmware's timer keeps running through a wait) */
        for (slice = 0; slice < 1000; slice++) {
            for (i = 0; i < 16; i++) {
                char c = key_read();
                if (c == 0) {
                    break;
                }
                if (c >= '1' && c <= '6') {
                    options ^= 1ULL << (c - '1');
                } else if (c == '0') {
                    options |= OPT_ALL;
                } else if (c == 't') {
                    options ^= OPT_TRACE;
                } else if (c == 'o' && old_there) {
                    old_wanted = !old_wanted;
                } else if (c == 'e' && cert_buffer != NULL) {
                    enroll_key();
                } else if (c == 'f' && kept_count > 0) {
                    options |= OPT_START_ANYWAY;
                    say("\r\n  Starting all the same, as asked.\r\n");
                    return options;
                } else if (c == 13) {
                    return options;
                } else {
                    continue;
                }
                /* A part was turned over: shown again, and this second
                 * begins again */
                show_options(seconds);
                slice = 0;
                break;
            }
            ((efi_status_t (*)(size_t))bs[BS_STALL])(1000);
        }
        if (seconds > 1) {
            /* A line of its own each second: the number one less */
            say(kept_count > 0 ? "  Without F, not starting for " : "  Starting in ");
            say(dec(seconds - 1));
            say(" s\r\n");
        }
    }
    return options;
}

/* The line the kernel's report reads: the firmware, Secure Boot, and where
 * the firmware put things */
static void write_loader_text(void)
{
    size_t at = 0;
    const char16_t *v;
    char *to = (char *)(uintptr_t)LOADER_TEXT_ADDRESS;
    int i;

    at = append(loader_text, at, "firmware: ");
    /* The firmware's name, 16-bit characters to 8-bit */
    v = st->firmware_vendor;
    for (i = 0; v != NULL && v[i] != 0 && i < 48; i++) {
        char c = (char)v[i];
        loader_text[at++] = (c >= 32 && c < 127) ? c : '?';
    }
    loader_text[at] = 0;
    at = append(loader_text, at, "; revision: ");
    at = append(loader_text, at, hex(st->firmware_revision));
    i = secure_boot_state;
    at = append(loader_text, at, "; secure boot: ");
    at = append(loader_text, at, i == 1 ? "on" : i == 0 ? "off" : "not said");
    /* (With Secure Boot off and a key of the platform set, a firmware may
     * still refuse what is not signed: the emulator's does. In its audit
     * mode it only records.) */
    if (audit_mode_state == 1) {
        at = append(loader_text, at, " (auditing)");
    }
    i = setup_mode_state;
    at = append(loader_text, at, "; keys: ");
    at = append(loader_text, at, i == 1 ? "open" : i == 0 ? "closed" : "not said");
    at = append(loader_text, at, "; loader at: ");
    at = append(loader_text, at, hex((uint64_t)(uintptr_t)loader_text));
    at = append(loader_text, at, "; left out: ");
    at = append(loader_text, at, hex(options));
    at = append(loader_text, at, "; display: ");
    at = append(loader_text, at, dec(fb_width));
    at = append(loader_text, at, " by ");
    at = append(loader_text, at, dec(fb_height));
    at = append(loader_text, at, " (the firmware's: ");
    at = append(loader_text, at, dec(fw_width));
    at = append(loader_text, at, " by ");
    at = append(loader_text, at, dec(fw_height));
    at = append(loader_text, at, ")");
    for (i = 0; i < 256; i++) {
        to[i] = i < (int)at ? loader_text[i] : 0;
    }
}

/* ─── An update, tried once ────────────────────────────────────────────── */

/* The kernel that runs puts a new one beside itself (kernel/update.fd):
 * \KERNEL.NEW, whole and read back, and then \UPDATE.TRY, whose first letter
 * is the state of it:
 *
 *   N  it was never started. T is written over it, and only when that is on
 *      the disk is \KERNEL.NEW started
 *   T  it was started and never said that it came up (it stopped, or the
 *      power went): F is written, and \KERNEL.BIN is started, as before
 *   C  it came up, and was taking \KERNEL.BIN's place when the power went:
 *      it is started, and goes on with that
 *   F  it failed: \KERNEL.BIN (f, once the kernel has told of it)
 *
 * So nothing of a kernel that works is given up before the new one has run,
 * and a new one that stops anywhere costs one start. A letter is one byte of
 * a sector written whole: there is no half of it. A signed loader checks
 * the signature of whatever it starts. Where the letter cannot be written (a
 * stick locked against writing), the new one is not tried. */
#define UPDATE_NONE 0
#define UPDATE_TRIAL 1      /* \KERNEL.NEW, for the first time */
#define UPDATE_WENT_BACK 2  /* it had been tried and did not come up */
#define UPDATE_FINISH 3     /* it came up before, and is not yet \KERNEL.BIN */
#define UPDATE_OLD 4        /* \KERNEL.BIN could not be started: \KERNEL.OLD */
#define BOOT_UPDATE_MAGIC 0x5550445400000000ULL
static uint64_t boot_update = UPDATE_NONE;

/* The first letter of \UPDATE.TRY, or 0 */
static char try_letter(void *fs)
{
    void *text = NULL;
    size_t size = 0;
    char c;

    if (!file_there(fs, L"\\UPDATE.TRY") || read_file(fs, L"\\UPDATE.TRY", &text, &size) != EFI_SUCCESS) {
        return 0;
    }
    c = size > 0 ? *(char *)text : 0;
    ((efi_status_t (*)(void *))bs[BS_FREE_POOL])(text);
    return c;
}

/* The letter written over the first of \UPDATE.TRY: 1 when it is read back */
static int try_write(void *fs, char letter)
{
    efi_simple_file_system_t *volume = fs;
    efi_file_t *root = NULL;
    efi_file_t *file = NULL;
    size_t one = 1;
    int wrote = 0;

    if (volume->open_volume(volume, &root) != EFI_SUCCESS) {
        return 0;
    }
    if (root->open(root, &file, (char16_t *)L"\\UPDATE.TRY", EFI_FILE_MODE_READ | EFI_FILE_MODE_WRITE, 0) == EFI_SUCCESS) {
        wrote = file->set_position(file, 0) == EFI_SUCCESS
            && file->write(file, &one, &letter) == EFI_SUCCESS && one == 1
            && file->flush(file) == EFI_SUCCESS;
        file->close(file);
    }
    root->close(root);
    return wrote && try_letter(fs) == letter;
}

/* The kernel in the file `name` read into memory and looked at: whether it is
 * signed as it must be (a loader that is itself signed starts only a kernel
 * signed with the key it was signed with: boot/efi/verify.c), whether it is
 * one, and whether it fits where it goes. 1 when it can be started; else 0,
 * and why was said (`shown` is its name, for that). */
static int kernel_from(efi_handle_t image, void *fs, const char16_t *name, const char *shown, void **buffer, size_t *size)
{
    const unsigned char *header;
    uint32_t load_address;

    *buffer = NULL;
    *size = 0;
    if (!file_there(fs, name)) {
        say(shown);
        say(" is not on this disk.\r\n");
        return 0;
    }
    if (read_file(fs, name, buffer, size) != EFI_SUCCESS) {
        say(shown);
        say(" could not be read.\r\n");
        return 0;
    }
    if (loader_is_signed(image)) {
        size_t kernel_size = 0;
        if (!verify_kernel(*buffer, *size, &kernel_size)) {
            say(shown);
            say(" on this disk is not signed with the key of this loader,\r\n");
            say("or its signature is wrong: it is not started.\r\n");
            goto no;
        }
        serial("The kernel's signature is right (");
        serial(dec(*size - kernel_size));
        serial(" bytes of it)\r\n");
        *size = kernel_size;
    }
    if (*size < 40) {
        say(shown);
        say(" is too short to be the kernel.\r\n");
        goto no;
    }
    header = *buffer;
    if (read32(header + 8) != MULTIBOOT_HEADER_MAGIC || !(read32(header + 12) & MULTIBOOT_HEADER_FLAG_KLUDGE)) {
        say(shown);
        say(" has no Multiboot header where the loader looks for it.\r\n");
        goto no;
    }
    /* Where it goes is the kernel's own memory, laid out before it runs
     * (kernel/layout.fd): the image at KERNEL_IMAGE_LOAD, and past its end
     * the screen's back buffer, which an image reaching it would be copied
     * over. Every make of the kernel refuses a larger one
     * (scripts/kernel-size.sh); this asks again, for an image made elsewhere
     * or an old stick with a new loader. */
    load_address = read32(header + 24);
    if (load_address != KERNEL_IMAGE_LOAD || (uint64_t)load_address + (uint64_t)*size > KERNEL_IMAGE_END) {
        say(shown);
        say(" does not fit where the kernel goes: ");
        say(dec(*size));
        say(" bytes at ");
        say(hex(load_address));
        say(", and at most ");
        say(dec(KERNEL_IMAGE_END - KERNEL_IMAGE_LOAD));
        say(" bytes may be at ");
        say(hex(KERNEL_IMAGE_LOAD));
        say(". It is not started.\r\n");
        goto no;
    }
    return 1;
no:
    ((efi_status_t (*)(void *))bs[BS_FREE_POOL])(*buffer);
    *buffer = NULL;
    return 0;
}

/* The kernel to start, into memory: an update that waits, the kernel, or the
 * one of before. 1, or 0 when the disk has none that can be started. */
static int choose_kernel(efi_handle_t image, void *fs, void **buffer, size_t *size)
{
    char letter = try_letter(fs);
    int is_there = letter != 0 && file_there(fs, L"\\KERNEL.NEW");

    if (letter == 'N' && is_there) {
        if (!try_write(fs, 'T')) {
            say("An update waits, but this disk cannot be written to: it is not tried.\r\n");
        } else if (kernel_from(image, fs, L"\\KERNEL.NEW", "\\KERNEL.NEW", buffer, size)) {
            say("An update: it is started now for the first time. If it does not come up,\r\n");
            say("switch the machine off and on: the version before starts again.\r\n");
            boot_update = UPDATE_TRIAL;
            return 1;
        } else {
            try_write(fs, 'F');
            boot_update = UPDATE_WENT_BACK;
        }
    } else if (letter == 'T') {
        /* (Where F cannot be written, T stays, and says the same) */
        try_write(fs, 'F');
        say("The update did not come up the last time: the version before is started.\r\n");
        boot_update = UPDATE_WENT_BACK;
    } else if (letter == 'C' && is_there) {
        if (kernel_from(image, fs, L"\\KERNEL.NEW", "\\KERNEL.NEW", buffer, size)) {
            boot_update = UPDATE_FINISH;
            return 1;
        }
    }
    if (kernel_from(image, fs, L"\\KERNEL.BIN", "\\KERNEL.BIN", buffer, size)) {
        return 1;
    }
    if (file_there(fs, L"\\KERNEL.OLD") && kernel_from(image, fs, L"\\KERNEL.OLD", "\\KERNEL.OLD", buffer, size)) {
        say("The kernel kept from before the last update is started.\r\n");
        boot_update = UPDATE_OLD;
        return 1;
    }
    return 0;
}

/* ─── The hand-over ────────────────────────────────────────────────────── */

/* From long mode to 32-bit protected mode, and into the kernel's entry: eax
 * the Multiboot 2 magic, ebx the information structure, as the kernel's
 * entry code expects of its loader. Not returned from.
 *
 * These instructions are not run where the firmware loaded this program. A
 * firmware with much memory may load it above the first 4 GB, from where
 * long mode cannot be left: they are copied to a low, fixed address first,
 * with a stack of their own there. They refer to nothing outside themselves
 * (all their own references are relative to the instruction pointer) and to
 * what they are given in registers: esi the entry, edi the structure. */
__asm__(
    ".section .ho,\"ax\"\n"
    ".p2align 4\n"
    "ho_start:\n"
    "   cli\n"
    "   movabsq $0x6F000, %rsp\n"       /* a stack in low memory */
    "   lgdt ho_gdtr(%rip)\n"
    "   leaq 1f(%rip), %rax\n"
    "   pushq $0x08\n"
    "   pushq %rax\n"
    "   lretq\n"
    "   .code32\n"
    "1: movw $0x10, %ax\n"
    "   movw %ax, %ds\n"
    "   movw %ax, %es\n"
    "   movw %ax, %ss\n"
    "   movl %cr0, %eax\n"              /* paging off */
    "   andl $0x7fffffff, %eax\n"
    "   movl %eax, %cr0\n"
    "   movl $0xc0000080, %ecx\n"       /* long mode off */
    "   rdmsr\n"
    "   andl $0xfffffeff, %eax\n"
    "   wrmsr\n"
    "   movl %cr4, %eax\n"              /* PAE off: plain protected mode */
    "   andl $0xffffffdf, %eax\n"
    "   movl %eax, %cr4\n"
    "   movl %esi, %edx\n"
    "   movl %edi, %ebx\n"
    "   movl $0x36D76289, %eax\n"
    "   jmp *%edx\n"
    "   .code64\n"
    ".p2align 2\n"
    "ho_gdtr:\n"
    "   .word 23\n"
    "   .long 0\n"                      /* the table's address, in the copy */
    "   .long 0\n"
    ".p2align 3\n"
    "ho_gdt:\n"
    "   .quad 0\n"
    "   .quad 0x00cf9a000000ffff\n"
    "   .quad 0x00cf92000000ffff\n"
    "ho_end:\n"
    ".text\n"
);
extern const unsigned char ho_start[], ho_end[], ho_gdtr[], ho_gdt[];

__attribute__((noreturn)) static void enter_kernel(uint32_t entry, uint32_t mbi)
{
    unsigned char *ho = (unsigned char *)(uintptr_t)HANDOVER_ADDRESS;
    size_t n = (size_t)(ho_end - ho_start);
    size_t i;

    for (i = 0; i < n; i++) {
        ho[i] = ho_start[i];
    }
    /* Where the copy's own table of segments is */
    *(uint32_t *)(ho + (ho_gdtr - ho_start) + 2) = (uint32_t)(HANDOVER_ADDRESS + (ho_gdt - ho_start));
    __asm__ __volatile__ (
        "cli\n\t"
        "movabsq $0x60000, %%rax\n\t"
        "jmp *%%rax"
        : : "S"(entry), "D"(mbi) : "rax", "memory");
    __builtin_unreachable();
}

/* The information structure of Multiboot 2, at MBI_ADDRESS: the total size,
 * the framebuffer tag, the end tag */
static void write_mbi(void)
{
    unsigned char *m = (unsigned char *)(uintptr_t)MBI_ADDRESS;
    unsigned char *tag = m + 8;

    memset(m, 0, 64);
    *(uint32_t *)(m + 0) = 8 + 40 + 8;
    *(uint32_t *)(tag + 0) = 8;               /* the framebuffer */
    *(uint32_t *)(tag + 4) = 40;
    *(uint64_t *)(tag + 8) = fb_address;
    *(uint32_t *)(tag + 16) = fb_pitch;
    *(uint32_t *)(tag + 20) = fb_width;
    *(uint32_t *)(tag + 24) = fb_height;
    tag[28] = (unsigned char)fb_bpp;
    tag[29] = 1;                              /* RGB */
    /* Where each colour is in a pixel */
    if (fb_format == EFI_PIXEL_BLUE_GREEN_RED_RESERVED) {
        tag[31] = 16; tag[32] = 8;             /* red */
        tag[33] = 8;  tag[34] = 8;             /* green */
        tag[35] = 0;  tag[36] = 8;             /* blue */
    } else {
        tag[31] = 0;  tag[32] = 8;
        tag[33] = 8;  tag[34] = 8;
        tag[35] = 16; tag[36] = 8;
    }
    tag += 40;
    *(uint32_t *)(tag + 0) = 0;               /* the end */
    *(uint32_t *)(tag + 4) = 8;
}

/* ─── What the kernel is told of the firmware ─────────────────────────── */

static uint64_t rsdp_address;      /* the root of the ACPI tables, or 0 */
static uint64_t smbios_address;    /* SMBIOS 2.x's entry point ("_SM_"), or 0 */
static uint64_t smbios3_address;   /* SMBIOS 3's ("_SM3_"), or 0 */

/* Whether two GUIDs are the same */
static int guid_is(const efi_guid_t *a, const efi_guid_t *b)
{
    const unsigned char *x = (const unsigned char *)a;
    const unsigned char *y = (const unsigned char *)b;
    int i;
    for (i = 0; i < (int)sizeof(efi_guid_t); i++) {
        if (x[i] != y[i]) {
            return 0;
        }
    }
    return 1;
}

/* The firmware's configuration table holds it: the entry of the ACPI 2.0
 * GUID is the root pointer itself, the one of the ACPI 1.0 GUID too */
static void find_rsdp(void)
{
    efi_guid_t acpi20 = { 0x8868e871, 0xe4f1, 0x11d3, { 0xbc, 0x22, 0x00, 0x80, 0xc7, 0x3c, 0x88, 0x81 } };
    efi_guid_t acpi10 = { 0xeb9d2d30, 0x2e88, 0x11d3, { 0x9a, 0x16, 0x00, 0x90, 0x27, 0x3f, 0xc1, 0x4d } };
    /* And SMBIOS's entry points: the kernel's quirks are chosen by the
     * machine's maker and model, which SMBIOS says (kernel/quirks.fd) */
    efi_guid_t smbios2 = { 0xeb9d2d31, 0x2d88, 0x11d3, { 0x9a, 0x16, 0x00, 0x90, 0x27, 0x3f, 0xc1, 0x4d } };
    efi_guid_t smbios3 = { 0xf2fd1544, 0x9794, 0x4a2c, { 0x99, 0x2e, 0xe5, 0xbb, 0xcf, 0x20, 0xe3, 0x94 } };
    efi_configuration_table_t *table = (efi_configuration_table_t *)st->configuration_table;
    size_t i;

    if (table == NULL) {
        return;
    }
    for (i = 0; i < st->number_of_table_entries; i++) {
        if (guid_is(&table[i].vendor_guid, &acpi20)) {
            rsdp_address = (uint64_t)(uintptr_t)table[i].vendor_table;
        } else if (guid_is(&table[i].vendor_guid, &acpi10) && rsdp_address == 0) {
            rsdp_address = (uint64_t)(uintptr_t)table[i].vendor_table;
        } else if (guid_is(&table[i].vendor_guid, &smbios2)) {
            smbios_address = (uint64_t)(uintptr_t)table[i].vendor_table;
        } else if (guid_is(&table[i].vendor_guid, &smbios3)) {
            smbios3_address = (uint64_t)(uintptr_t)table[i].vendor_table;
        }
    }
}

/* Where the memory map is copied to: the top of the largest conventional
 * region below 4 GB (the kernel maps the first 4 GB), above its own low
 * memory; with little memory, just above the kernel image */
static uint64_t place_for_map(void)
{
    size_t at;
    uint64_t best_end = 0;
    for (at = 0; at + descriptor_size <= memory_map_size; at += descriptor_size) {
        efi_memory_descriptor_t *d = (efi_memory_descriptor_t *)((char *)memory_map + at);
        uint64_t start = d->physical_start;
        uint64_t end = start + d->number_of_pages * 4096;
        if (d->type != EFI_CONVENTIONAL_MEMORY || start >= 0x100000000ULL) {
            continue;
        }
        if (end > 0x100000000ULL) {
            end = 0x100000000ULL;
        }
        if (end > best_end) {
            best_end = end;
        }
    }
    if (best_end <= 0x1100000ULL + memory_map_size + 4096) {
        return 0x1100000ULL;
    }
    return (best_end - memory_map_size - 4096) & ~0xFFFULL;
}

static void write_boot_info(uint64_t map_at)
{
    unsigned char *b = (unsigned char *)(uintptr_t)BOOT_INFO_ADDRESS;
    memset(b, 0, 128);
    *(uint64_t *)(b + 0) = BOOT_INFO_MAGIC;
    *(uint64_t *)(b + 8) = map_at;
    *(uint64_t *)(b + 16) = memory_map_size;
    *(uint64_t *)(b + 24) = descriptor_size;
    *(uint64_t *)(b + 32) = rsdp_address;
    *(uint64_t *)(b + 40) = options;
    *(uint64_t *)(b + 48) = LOADER_TEXT_ADDRESS;
    *(uint64_t *)(b + 56) = (uint64_t)(uintptr_t)loader_text;
    /* The second 64 bytes (since December 20, 2026): SMBIOS's entry points */
    *(uint64_t *)(b + 64) = smbios_address;
    *(uint64_t *)(b + 72) = smbios3_address;
    /* What became of an update (since December 26, 2026): the mark says that
     * this loader tries one, which the kernel asks before it leaves one */
    *(uint64_t *)(b + 80) = BOOT_UPDATE_MAGIC | boot_update;
}

/* ─── Main ─────────────────────────────────────────────────────────────── */

efi_status_t efi_main(efi_handle_t image, efi_system_table_t *system_table)
{
    void *fs = NULL;
    void *image_buffer = NULL;
    size_t image_size = 0;
    const unsigned char *header;
    uint32_t load_address, entry;
    efi_status_t status;

    st = system_table;
    /* The table begins with its 24-byte header; the functions follow */
    bs = (void **)((char *)st->boot_services + sizeof(efi_table_header_t));
    con_out = (efi_simple_text_output_t *)st->con_out;

    /* The firmware resets the machine after five minutes unless told not to */
    ((efi_status_t (*)(size_t, uint64_t, size_t, char16_t *))bs[BS_SET_WATCHDOG_TIMER])(0, 0, 0, NULL);

    serial_init();
    say("\r\nFides OS loader\r\n");
    describe_display();

    status = own_volume(image, &fs);
    if (status != EFI_SUCCESS) {
        say("The loader's own volume cannot be opened.\r\n");
        return status;
    }
    /* (A disk that has none says why for each, and is left on the screen a
     * while: the firmware goes on to its next disk) */
    if (!choose_kernel(image, fs, &image_buffer, &image_size)) {
        ((efi_status_t (*)(size_t))bs[BS_STALL])(5000000);
        return loader_is_signed(image) ? EFI_SECURITY_VIOLATION : EFI_LOAD_ERROR;
    }
    /* The header begins where its magic is; the address fields follow its
     * magic, flags and checksum: where to load (24), and the entry (36) */
    header = (const unsigned char *)image_buffer;
    load_address = read32(header + 24);
    entry = read32(header + 36);

    serial("Kernel: ");
    serial(dec(image_size));
    serial(" bytes, loaded at ");
    serial(hex(load_address));
    serial(", entry ");
    serial(hex(entry));
    serial("\r\n");
    find_rsdp();
    serial("ACPI tables at ");
    serial(hex(rsdp_address));
    serial("\r\n");
    /* Where the firmware put this loader, its stack and the kernel's image */
    serial("The loader itself at ");
    serial(hex((uint64_t)(uintptr_t)loader_text));
    serial(", its stack near ");
    serial(hex((uint64_t)(uintptr_t)&status));
    serial(", the kernel's image at ");
    serial(hex((uint64_t)(uintptr_t)image_buffer));
    serial("\r\n");

    /* Asked while the firmware still answers: for the menu, and for the
     * line of the kernel's report, written after it is left */
    secure_boot_state = secure_boot();
    setup_mode_state = setup_mode();
    audit_mode_state = audit_mode();
    /* Where the lists of keys are open, our certificate, if the stick has
     * it: the menu offers to put the key in then */
    serial("The firmware's lists of keys: ");
    serial(setup_mode_state == 1 ? "open (no key of the platform)" : setup_mode_state == 0 ? "closed" : "not said of");
    serial("; the key of the platform holds ");
    serial(dec((uint32_t)pk_size));
    serial(" bytes; the firmware says Secure Boot is ");
    serial(secure_boot_state == 1 ? "on" : secure_boot_state == 0 ? "off" : "not said of");
    serial(" (it answered ");
    serial(hex(secure_boot_state == 2 ? read_answer : 0));
    serial("); FIDES.CER on the stick: ");
    if (setup_mode_state == 1 && file_there(fs, L"\\EFI\\BOOT\\FIDES.CER")) {
        serial("yes\r\n");
        status = read_file(fs, L"\\EFI\\BOOT\\FIDES.CER", &cert_buffer, &cert_size);
        /* (A certificate begins with the tag of a SEQUENCE) */
        if (status != EFI_SUCCESS || cert_size < 64 || ((uint8_t *)cert_buffer)[0] != 0x30) {
            cert_buffer = NULL;
        }
    } else {
        serial("no, or not asked\r\n");
    }
    /* The key of the platform as the stick has it, if it is this key's */
    if (cert_buffer != NULL && file_there(fs, L"\\EFI\\BOOT\\FIDES.PK")) {
        status = read_file(fs, L"\\EFI\\BOOT\\FIDES.PK", &pk_buffer, &pk_size);
        if (status != EFI_SUCCESS || !pk_is_ours(pk_buffer, pk_size)) {
            if (pk_buffer != NULL) {
                ((efi_status_t (*)(void *))bs[BS_FREE_POOL])(pk_buffer);
            }
            pk_buffer = NULL;
            serial("FIDES.PK on the stick is not this key's: not used\r\n");
        } else {
            serial("FIDES.PK on the stick: this key's\r\n");
        }
    }

    /* What the firmware still holds, asked before the menu, which has to know
     * it: the map of now (read once more before the firmware is left) */
    status = take_map();
    if (status != EFI_SUCCESS || memory_map == NULL) {
        say("The firmware would not tell its memory map. Without it the kernel cannot know\r\n");
        say("which memory is its own: it is not started.\r\n");
        return EFI_LOAD_ERROR;
    }
    kept_count = kept_inside(1);
    if (kept_count == 0) {
        serial("The kernel's own memory is all its own.\r\n");
    }

    old_there = boot_update != UPDATE_OLD && file_there(fs, L"\\KERNEL.OLD");
    ask_options();
    if (old_wanted) {
        void *old_buffer;
        size_t old_size;
        if (kernel_from(image, fs, L"\\KERNEL.OLD", "\\KERNEL.OLD", &old_buffer, &old_size)) {
            /* (An update that was to be tried is to be tried still) */
            if (boot_update == UPDATE_TRIAL) {
                try_write(fs, 'N');
            }
            ((efi_status_t (*)(void *))bs[BS_FREE_POOL])(image_buffer);
            image_buffer = old_buffer;
            image_size = old_size;
            entry = read32((const unsigned char *)image_buffer + 36);
            boot_update = UPDATE_OLD;
        }
    }
    if (kept_count > 0 && !(options & OPT_START_ANYWAY)) {
        say("\r\nNot started: this machine's firmware keeps memory inside the kernel's own\r\n");
        say("(above), and starting all the same was not asked for.\r\n");
        wait_before_leaving();
        return EFI_LOAD_ERROR;
    }
    choose_display_mode();
    /* Asked again: the menu may have put the key into the firmware */
    secure_boot_state = secure_boot();
    setup_mode_state = setup_mode();
    audit_mode_state = audit_mode();

    status = leave_firmware(image);
    con_out = NULL;
    if (status != EFI_SUCCESS) {
        serial("The firmware would not let go of the machine.\r\n");
        return status;
    }
    /* Ours now. The image goes to its address, the screen is cleared, and
     * the information structures are written. Nothing of the firmware is
     * called from here: its services are gone. */
    {
        unsigned char *dst = (unsigned char *)(uintptr_t)load_address;
        unsigned char *src = (unsigned char *)image_buffer;
        size_t i;
        /* The firmware may have put the image anywhere, overlapping the
         * place it goes to: copy from the top when it lies below */
        if (src < dst) {
            for (i = image_size; i > 0; i--) {
                dst[i - 1] = src[i - 1];
            }
        } else {
            for (i = 0; i < image_size; i++) {
                dst[i] = src[i];
            }
        }
    }
    if (fb_address != 0) {
        volatile uint32_t *pixels = (volatile uint32_t *)(uintptr_t)fb_address;
        size_t count = (size_t)(fb_size / 4);
        size_t i;
        for (i = 0; i < count; i++) {
            pixels[i] = 0;
        }
    }
    /* The firmware's memory map, for the kernel to keep off what the
     * firmware still holds; and with it, where the ACPI tables begin */
    {
        uint64_t map_at = place_for_map();
        unsigned char *from = (unsigned char *)memory_map;
        unsigned char *to = (unsigned char *)(uintptr_t)map_at;
        size_t i;
        for (i = 0; i < memory_map_size; i++) {
            to[i] = from[i];
        }
        write_boot_info(map_at);
    }
    write_loader_text();
    write_mbi();
    enter_kernel(entry, (uint32_t)MBI_ADDRESS);
}
