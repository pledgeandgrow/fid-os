/* boot/efi/probe.c — a diagnostic in place of the loader, to find out what
 * the firmware does with a program of ours. It writes straight to the
 * serial port (COM1), so that nothing depends on the firmware's console:
 * what it was handed, and what its calls return. Then it returns
 * EFI_INVALID_PARAMETER, to see whether the shell reports it.
 *
 * Build (scripts/build-efi.sh explains the flags):
 *   gcc -std=c11 -O2 -Wall -ffreestanding -fno-stack-protector -fno-stack-check -fno-builtin \
 *      -mno-red-zone -maccumulate-outgoing-args -Iboot/efi -c boot/efi/probe.c -o probe.obj
 *   gcc -nostdlib -Wl,-dll -shared -Wl,--subsystem,10 -Wl,--entry,efi_main -Wl,--image-base,0 \
 *      -Wl,--exclude-all-symbols -Wl,--strip-all probe.obj -o PROBE.EFI
 */
#include "efi.h"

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

/* The serial port at 115200 8N1, whatever state the firmware left it in */
static void serial_init(void)
{
    outb(0x3FB, 0x80);      /* divisor latch */
    outb(0x3F8, 1);         /* 115200 baud */
    outb(0x3F9, 0);
    outb(0x3FB, 3);         /* 8 bits, no parity, one stop bit */
    outb(0x3FA, 0xC7);      /* FIFO on */
    outb(0x3FC, 3);         /* DTR and RTS */
}

static void putc_serial(char c)
{
    while ((inb(0x3FD) & 0x20) == 0) {
        /* until the transmitter is free */
    }
    outb(0x3F8, (uint8_t)c);
}

static void put(const char *s)
{
    while (*s) {
        putc_serial(*s++);
    }
}

static void put_hex(uint64_t v)
{
    static const char digits[] = "0123456789abcdef";
    int i;
    putc_serial('0');
    putc_serial('x');
    for (i = 0; i < 16; i++) {
        putc_serial(digits[(v >> (60 - 4 * i)) & 0xF]);
    }
}

void *memset(void *dst, int c, size_t n)
{
    unsigned char *d = dst;
    while (n--) {
        *d++ = (unsigned char)c;
    }
    return dst;
}

efi_status_t efi_main(efi_handle_t image, efi_system_table_t *system_table)
{
    void **bs;
    efi_guid_t loaded_image_guid = EFI_GUID_LOADED_IMAGE;
    efi_guid_t file_system_guid = EFI_GUID_SIMPLE_FILE_SYSTEM;
    efi_guid_t gop_guid = EFI_GUID_GRAPHICS_OUTPUT;
    efi_loaded_image_t *loaded = NULL;
    void *fs = NULL;
    void *gop = NULL;
    efi_status_t status;

    serial_init();
    put("\r\nPROBE: entry called\r\n");
    put("PROBE: system table "); put_hex((uint64_t)system_table); put("\r\n");
    put("PROBE: image handle "); put_hex((uint64_t)image); put("\r\n");
    put("PROBE: table signature "); put_hex(system_table->header.signature); put("\r\n");
    put("PROBE: revision "); put_hex(system_table->header.revision); put("\r\n");
    put("PROBE: firmware vendor '");
    {
        char16_t *v = system_table->firmware_vendor;
        while (v && *v) {
            putc_serial((char)*v++);
        }
    }
    put("'\r\n");
    put("PROBE: boot services "); put_hex((uint64_t)system_table->boot_services); put("\r\n");
    {
        /* The table as it lies in memory, 8 bytes at a time from the
         * vendor pointer on: to see where each field really is */
        const uint64_t *raw = (const uint64_t *)system_table;
        int i;
        for (i = 3; i < 14; i++) {
            put("PROBE: table["); put_hex((uint64_t)i); put("] = "); put_hex(raw[i]); put("\r\n");
        }
    }
    put("PROBE: con out "); put_hex((uint64_t)system_table->con_out); put("\r\n");
    /* The table begins with its 24-byte header; the functions follow */
    bs = (void **)((char *)system_table->boot_services + sizeof(efi_table_header_t));
    put("PROBE: boot services signature "); put_hex(((efi_table_header_t *)bs)->signature); put("\r\n");

    status = ((efi_status_t (*)(size_t, uint64_t, size_t, char16_t *))bs[BS_SET_WATCHDOG_TIMER])(0, 0, 0, NULL);
    put("PROBE: watchdog off: "); put_hex(status); put("\r\n");

    /* A call with five arguments, the fifth on the stack: the firmware
     * answers BUFFER_TOO_SMALL (5) when all its pointers arrived, and
     * INVALID_PARAMETER (2) when the last one did not */
    {
        size_t map_size = 0, map_key = 0, descriptor_size = 0, descriptor_version = 0;
        status = ((efi_status_t (*)(size_t *, void *, size_t *, size_t *, size_t *))bs[BS_GET_MEMORY_MAP])(
            &map_size, NULL, &map_key, &descriptor_size, &descriptor_version);
        put("PROBE: memory map with five arguments: "); put_hex(status); put("\r\n");
    }

    status = ((efi_status_t (*)(efi_handle_t, efi_guid_t *, void **))bs[BS_HANDLE_PROTOCOL])(
        image, &loaded_image_guid, (void **)&loaded);
    put("PROBE: loaded image protocol: "); put_hex(status); put("\r\n");
    if (status == EFI_SUCCESS) {
        put("PROBE: image base "); put_hex((uint64_t)loaded->image_base); put("\r\n");
        put("PROBE: device handle "); put_hex((uint64_t)loaded->device_handle); put("\r\n");
        status = ((efi_status_t (*)(efi_handle_t, efi_guid_t *, void **))bs[BS_HANDLE_PROTOCOL])(
            loaded->device_handle, &file_system_guid, (void **)&fs);
        put("PROBE: file system of the device: "); put_hex(status); put("\r\n");
        if (status == EFI_SUCCESS) {
            efi_simple_file_system_t *volume = (efi_simple_file_system_t *)fs;
            efi_file_t *root = NULL;
            efi_file_t *file = NULL;
            static char16_t name[16];
            static const char plain[] = "\\kernel.bin";
            size_t k = 0;
            while (plain[k]) {
                name[k] = (char16_t)plain[k];
                k++;
            }
            name[k] = 0;
            put("PROBE: name as the program holds it:");
            for (k = 0; name[k]; k++) {
                putc_serial(' ');
                put_hex(name[k]);
            }
            put("\r\n");
            status = volume->open_volume(volume, &root);
            put("PROBE: open volume: "); put_hex(status); put(", root "); put_hex((uint64_t)root); put("\r\n");
            if (status == EFI_SUCCESS) {
                put("PROBE: root revision "); put_hex(root->revision); put("\r\n");
                status = root->open(root, &file, name, EFI_FILE_MODE_READ, 0);
                put("PROBE: open kernel.bin: "); put_hex(status); put("\r\n");
                if (status != EFI_SUCCESS) {
                    /* The file the shell itself starts: is it the call or the file? */
                    static char16_t other[16];
                    static const char plain_other[] = "\\loader.efi";
                    k = 0;
                    while (plain_other[k]) {
                        other[k] = (char16_t)plain_other[k];
                        k++;
                    }
                    other[k] = 0;
                    status = root->open(root, &file, other, EFI_FILE_MODE_READ, 0);
                    put("PROBE: open loader.efi instead: "); put_hex(status); put("\r\n");
                    status = root->open(root, &file, other, EFI_FILE_MODE_READ, 0);
                    put("PROBE: and once more: "); put_hex(status); put("\r\n");
                }
                if (status == EFI_SUCCESS) {
                    uint8_t info_buffer[128];
                    efi_guid_t info_guid = EFI_GUID_FILE_INFO;
                    size_t info_size = sizeof(info_buffer);
                    efi_file_info_t *info = (efi_file_info_t *)info_buffer;
                    status = file->get_info(file, &info_guid, &info_size, info);
                    put("PROBE: file info: "); put_hex(status); put(", size "); put_hex(info->file_size); put("\r\n");
                    file->close(file);
                }
                root->close(root);
            }
        }
    }
    status = ((efi_status_t (*)(efi_guid_t *, void *, void **))bs[BS_LOCATE_PROTOCOL])(&gop_guid, NULL, (void **)&gop);
    put("PROBE: graphics output: "); put_hex(status); put("\r\n");
    if (status == EFI_SUCCESS && gop != NULL) {
        efi_gop_t *video = (efi_gop_t *)gop;
        put("PROBE: framebuffer "); put_hex(video->mode->frame_buffer_base); put(" size "); put_hex(video->mode->frame_buffer_size); put("\r\n");
        put("PROBE: mode "); put_hex(video->mode->info->horizontal_resolution); put(" x ");
        put_hex(video->mode->info->vertical_resolution); put(" pitch ");
        put_hex(video->mode->info->pixels_per_scan_line); put(" format ");
        put_hex(video->mode->info->pixel_format); put("\r\n");
    }

    {
        /* The firmware's console, as the loader writes to it: the line must
         * appear on the screen and on the serial terminal, and the status
         * tells whether the call itself was taken */
        static char16_t line[64];
        static const char words[] = "PROBE: console line";
        size_t n = 0;
        efi_simple_text_output_t *con_out = (efi_simple_text_output_t *)system_table->con_out;
        while (words[n]) {
            line[n] = (char16_t)words[n];
            n++;
        }
        line[n++] = 13;
        line[n++] = 10;
        line[n] = 0;
        put("PROBE: console revision "); put_hex(con_out->revision); put("\r\n");
        {
            const uint64_t *raw = (const uint64_t *)con_out;
            int i;
            for (i = 0; i < 4; i++) {
                put("PROBE: conout["); put_hex((uint64_t)i); put("] = "); put_hex(raw[i]); put("\r\n");
            }
            put("PROBE: line[0] reads back "); put_hex(line[0]); put(", line[1] "); put_hex(line[1]); put("\r\n");
        }
        status = con_out->output_string(con_out, line);
        put("PROBE: console output: "); put_hex(status); put("\r\n");
    }

    put("PROBE: done, returning EFI_INVALID_PARAMETER\r\n");
    return EFI_INVALID_PARAMETER;
}
