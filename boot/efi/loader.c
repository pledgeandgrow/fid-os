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
 *   2. Note the display: where the linear framebuffer is, how wide, how deep.
 *      The kernel cannot set a mode on its own yet, and needs none: it
 *      draws into the one the firmware left.
 *   3. Read \kernel.bin, the image `fid emit --boot` makes, into memory,
 *      and take its load address and entry point from its Multiboot header.
 *   4. Leave the firmware (ExitBootServices): from here the machine is ours.
 *   5. Put the image where it wants to be, write a Multiboot 2 information
 *      structure holding the framebuffer (the kernel reads it: it is how
 *      GRUB would hand one over), and take the processor down from long mode
 *      to plain 32-bit protected mode — the state the kernel's own entry
 *      code starts from, as it does under QEMU -kernel — and enter it.
 *
 * Built by scripts/build-efi.sh with any x86-64 gcc that makes Windows
 * programs (MinGW): UEFI uses that calling convention.
 */
#include "efi.h"

/* Where the kernel image is loaded (its header says so too; this is the
 * default) and where the information structure is written: a free page of
 * conventional memory (kernel/layout.fd uses nothing from 0x9000 up) */
#define KERNEL_LOAD_ADDRESS 0x1000000ULL
#define MBI_ADDRESS 0x9000ULL
/* The kernel's own memory, as far as it uses any below its image: the loader
 * warns when the firmware keeps something in it */
#define KERNEL_LOW_END 0x4000000ULL

static efi_system_table_t *st;
static void **bs;

/* ─── What the loader says ─────────────────────────────────────────────── */

/* The messages go to the serial port (COM1), not through the firmware's
 * console: that console did not show them under OVMF, and the serial port
 * is where the kernel's own log goes too. On a machine without one, writing
 * to these ports does nothing. The port is set to 115200 8N1 first. */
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

static void put(const char *s)
{
    while (*s) {
        while ((inb(0x3FD) & 0x20) == 0) {
            /* until the transmitter is free */
        }
        outb(0x3F8, (uint8_t)*s++);
    }
}

static void put_hex(uint64_t v)
{
    static const char digits[] = "0123456789abcdef";
    char out[19];
    int i;
    put("0x");
    for (i = 0; i < 16; i++) {
        out[i] = digits[(v >> (60 - 4 * i)) & 0xF];
    }
    out[16] = 0;
    put(out);
}

static void put_dec(uint64_t v)
{
    char out[21];
    int i = sizeof(out) - 1;
    out[i] = 0;
    do {
        out[--i] = (char)('0' + v % 10);
        v /= 10;
    } while (v != 0);
    put(out + i);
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
    put("The loader could not go on: ");
    put(step);
    put(", the firmware answered ");
    put_hex(status);
    put("\r\n");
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

/* ─── The display ──────────────────────────────────────────────────────── */

static uint64_t fb_address;
static uint64_t fb_size;
static uint32_t fb_pitch, fb_width, fb_height, fb_bpp, fb_format;

static void describe_display(void)
{
    efi_guid_t gop_guid = EFI_GUID_GRAPHICS_OUTPUT;
    efi_gop_t *gop = NULL;
    efi_gop_mode_info_t *info;
    efi_status_t status;

    status = ((efi_status_t (*)(efi_guid_t *, void *, void **))bs[BS_LOCATE_PROTOCOL])(&gop_guid, NULL, (void **)&gop);
    if (status != EFI_SUCCESS || gop == NULL || gop->mode == NULL || gop->mode->info == NULL) {
        put("No graphics output protocol: the kernel will have no display.\r\n");
        return;
    }
    info = gop->mode->info;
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
        put("The display is in a mode the kernel cannot draw in.\r\n");
        fb_address = 0;
        return;
    }

    put("Display: framebuffer at ");
    put_hex(fb_address);
    put(", ");
    put_dec(fb_width);
    put(" by ");
    put_dec(fb_height);
    put(", ");
    put_dec(fb_bpp);
    put(" bits, ");
    put_dec(fb_pitch);
    put(" bytes a line\r\n");
}

/* ─── The memory map ───────────────────────────────────────────────────── */

static efi_memory_descriptor_t *memory_map;
static size_t memory_map_size, map_key, descriptor_size, descriptor_version;

/* What the firmware still holds inside the low 64 MB the kernel uses */
static void warn_about_low_memory(void)
{
    size_t at;
    int warnings = 0;
    for (at = 0; at + descriptor_size <= memory_map_size; at += descriptor_size) {
        efi_memory_descriptor_t *d = (efi_memory_descriptor_t *)((char *)memory_map + at);
        uint64_t start = d->physical_start;
        uint64_t end = start + d->number_of_pages * 4096;
        if (start >= KERNEL_LOW_END) {
            continue;
        }
        if (d->type == EFI_RUNTIME_SERVICES_CODE || d->type == EFI_RUNTIME_SERVICES_DATA ||
            d->type == EFI_ACPI_MEMORY_NVS || d->type == EFI_MEMORY_MAPPED_IO) {
            warnings++;
            put("Warning: the firmware keeps memory of type ");
            put_dec(d->type);
            put(" at ");
            put_hex(start);
            put("-");
            put_hex(end);
            put(", inside the kernel's low memory\r\n");
        }
    }
    if (warnings == 0) {
        put("The kernel's low memory is free.\r\n");
    }
}

static efi_status_t leave_firmware(efi_handle_t image)
{
    efi_status_t status;
    int tries;

    memory_map_size = 0;
    ((efi_status_t (*)(size_t *, void *, size_t *, size_t *, size_t *))bs[BS_GET_MEMORY_MAP])(
        &memory_map_size, NULL, &map_key, &descriptor_size, &descriptor_version);
    memory_map_size += 8192;
    status = ((efi_status_t (*)(uint32_t, size_t, void **))bs[BS_ALLOCATE_POOL])(
        EFI_BOOT_SERVICES_DATA, memory_map_size, (void **)&memory_map);
    if (status != EFI_SUCCESS) {
        return status;
    }
    /* The map changes as the firmware works: the one the call wants is the
     * latest, so both are done again if it is refused */
    for (tries = 0; tries < 5; tries++) {
        status = ((efi_status_t (*)(size_t *, void *, size_t *, size_t *, size_t *))bs[BS_GET_MEMORY_MAP])(
            &memory_map_size, memory_map, &map_key, &descriptor_size, &descriptor_version);
        if (status != EFI_SUCCESS) {
            return status;
        }
        if (tries == 0) {
            warn_about_low_memory();     /* the console is still there */
        }
        status = ((efi_status_t (*)(efi_handle_t, size_t))bs[BS_EXIT_BOOT_SERVICES])(image, map_key);
        if (status == EFI_SUCCESS) {
            return status;
        }
    }
    return status;
}

/* ─── The hand-over ────────────────────────────────────────────────────── */

/* The segments of 32-bit protected mode: nothing, code, data. They are
 * written to only by assembly here, so the compiler is told to keep them. */
static __attribute__((used)) uint64_t gdt[3] = { 0, 0x00cf9a000000ffffULL, 0x00cf92000000ffffULL };
static __attribute__((used)) struct {
    uint16_t limit;
    uint32_t base_low;
    uint32_t base_high;
} __attribute__((packed)) gdtr;

/* From long mode to 32-bit protected mode, and into the kernel's entry:
 * eax the Multiboot 2 magic, ebx the information structure, as the kernel's
 * entry code expects of its loader. Not returned from. */
__attribute__((noreturn)) static void enter_kernel(uint32_t entry, uint32_t mbi)
{
    uint64_t base = (uint64_t)(uintptr_t)&gdt[0];
    gdtr.limit = sizeof(gdt) - 1;
    gdtr.base_low = (uint32_t)base;
    gdtr.base_high = (uint32_t)(base >> 32);
    __asm__ __volatile__ (
        "cli\n\t"
        "lgdt gdtr(%%rip)\n\t"
        /* A return to the 32-bit code segment: compatibility mode, where
         * long mode may be left */
        "leaq 1f(%%rip), %%rax\n\t"
        "pushq $0x08\n\t"
        "pushq %%rax\n\t"
        "lretq\n\t"
        ".code32\n\t"
        "1:\n\t"
        "movw $0x10, %%ax\n\t"
        "movw %%ax, %%ds\n\t"
        "movw %%ax, %%es\n\t"
        "movw %%ax, %%ss\n\t"
        /* Paging off, then long mode, then PAE: plain protected mode, where
         * linear addresses are physical ones */
        "movl %%cr0, %%eax\n\t"
        "andl $0x7fffffff, %%eax\n\t"
        "movl %%eax, %%cr0\n\t"
        "movl $0xc0000080, %%ecx\n\t"
        "rdmsr\n\t"
        "andl $0xfffffeff, %%eax\n\t"
        "wrmsr\n\t"
        "movl %%cr4, %%eax\n\t"
        "andl $0xffffffdf, %%eax\n\t"
        "movl %%eax, %%cr4\n\t"
        "movl %k0, %%edx\n\t"
        "movl %k1, %%ebx\n\t"
        "movl $0x36D76289, %%eax\n\t"
        "jmp *%%edx\n\t"
        ".code64\n\t"
        /* rsi and rdi: registers that 32-bit mode has too (the others of
         * this block, rax, rcx, rdx and rbx, are written in it) */
        : : "S"(entry), "D"(mbi) : "rax", "rcx", "rdx", "memory");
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

/* A block of 64 bytes at this address, in the kernel's low memory (nothing
 * of kernel/layout.fd is there): the magic, where the firmware's memory map
 * was copied and how to read it, and where the ACPI tables begin */
#define BOOT_INFO_ADDRESS 0x58000ULL
#define BOOT_INFO_MAGIC 0x0000B007F1DE0001ULL

static uint64_t rsdp_address;      /* the root of the ACPI tables, or 0 */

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
    memset(b, 0, 64);
    *(uint64_t *)(b + 0) = BOOT_INFO_MAGIC;
    *(uint64_t *)(b + 8) = map_at;
    *(uint64_t *)(b + 16) = memory_map_size;
    *(uint64_t *)(b + 24) = descriptor_size;
    *(uint64_t *)(b + 32) = rsdp_address;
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

    /* The firmware resets the machine after five minutes unless told not to */
    ((efi_status_t (*)(size_t, uint64_t, size_t, char16_t *))bs[BS_SET_WATCHDOG_TIMER])(0, 0, 0, NULL);

    serial_init();
    put("\r\nFides OS loader\r\n");
    describe_display();

    status = own_volume(image, &fs);
    if (status != EFI_SUCCESS) {
        put("The loader's own volume cannot be opened.\r\n");
        return status;
    }
    status = read_file(fs, L"\\kernel.bin", &image_buffer, &image_size);
    if (status != EFI_SUCCESS) {
        put("\\kernel.bin is not on this disk.\r\n");
        return status;
    }
    if (image_size < 32) {
        put("\\kernel.bin is too short to be the kernel.\r\n");
        return EFI_LOAD_ERROR;
    }
    header = (const unsigned char *)image_buffer;
    if (read32(header + 8) != MULTIBOOT_HEADER_MAGIC || !(read32(header + 12) & MULTIBOOT_HEADER_FLAG_KLUDGE)) {
        put("\\kernel.bin has no Multiboot header where the loader looks for it.\r\n");
        return EFI_LOAD_ERROR;
    }
    /* The header begins where its magic is; the address fields follow its
     * magic, flags and checksum: where to load (24), and the entry (36) */
    load_address = read32(header + 24);
    entry = read32(header + 36);

    put("Kernel: ");
    put_dec(image_size);
    put(" bytes, loaded at ");
    put_hex(load_address);
    put(", entry ");
    put_hex(entry);
    put("\r\n");
    find_rsdp();
    put("ACPI tables at ");
    put_hex(rsdp_address);
    put("\r\n");

    status = leave_firmware(image);
    if (status != EFI_SUCCESS) {
        put("The firmware would not let go of the machine.\r\n");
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
    write_mbi();
    enter_kernel(entry, (uint32_t)MBI_ADDRESS);
}
