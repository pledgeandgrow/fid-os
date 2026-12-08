/* boot/efi/enroll.c — tell a firmware's Secure Boot of Fides OS's own key.
 *
 * With Secure Boot on, a PC starts only programs signed with a key its
 * firmware knows. Ours are signed with a key of our own
 * (scripts/sign-efi.py); this program puts that key's certificate into the
 * three lists of the firmware: db (whose signatures start programs), KEK
 * (who may change db), and PK (the key of the platform itself, which turns
 * Secure Boot on). It can do so only while the firmware has no key of the
 * platform yet (Setup Mode): on a PC whose firmware has Microsoft's keys,
 * they are cleared in its setup first ("Clear Secure Boot keys", "Custom
 * mode"). The lists are set in the order db, KEK, PK: the last one closes
 * the door, and nothing more can be put in without a signature.
 *
 * The loader does the same from its own menu (E in boot/efi/loader.c), and
 * is what the stick starts; this is the same as a program on its own, for a
 * firmware whose menu of files starts it. Built as the loader is
 * (scripts/build-efi.sh: a freestanding C program with the x86-64 gcc on the
 * PATH), into ENROLL.EFI. On the stick it is signed like the loader, and
 * reads next to itself the certificate \EFI\BOOT\FIDES.CER and the key of
 * the platform ready to go in, \EFI\BOOT\FIDES.PK (signed by the key in it:
 * some firmware takes it in no other way).
 */
#include "efi.h"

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

static void outb(uint16_t port, uint8_t value)
{
    __asm__ __volatile__ ("outb %0, %1" : : "a"(value), "Nd"(port));
}

static uint8_t inb(uint16_t port)
{
    uint8_t value;
    __asm__ __volatile__ ("inb %1, %0" : "=a"(value) : "Nd"(port));
    return value;
}

static efi_system_table_t *st;
static void **bs;
static void **rs;
static efi_simple_text_output_t *con_out;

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
static void screen(const char *s)
{
    char16_t line[160];
    size_t n = 0;
    if (con_out == NULL) {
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

static const char *hex(uint64_t v)
{
    static const char digits[] = "0123456789abcdef";
    static char buf[19];
    int i;
    for (i = 0; i < 16; i++) {
        buf[i] = digits[(v >> (60 - 4 * i)) & 0xF];
    }
    buf[16] = 0;
    return buf;
}

static const char *dec(uint64_t v)
{
    static char buf[21];
    int i = sizeof(buf) - 1;
    buf[i] = 0;
    do {
        buf[--i] = (char)('0' + v % 10);
        v /= 10;
    } while (v != 0);
    return buf + i;
}

/* ─── The firmware's variables and lists ───────────────────────────────── */

/* The two of the runtime services this needs (the variables and the reset)
 * are in efi.h */

#define EFI_OUT_OF_RESOURCES 0x8000000000000009

#define EFI_VARIABLE_NON_VOLATILE 0x00000001
#define EFI_VARIABLE_BOOTSERVICE_ACCESS 0x00000002
#define EFI_VARIABLE_RUNTIME_ACCESS 0x00000004
#define EFI_RESET_COLD 0

/* The variables of the specification itself, the lists of signatures
 * programs are started by, and the kind of a list that holds certificates:
 * their GUIDs are in efi.h */

/* The attributes of the lists of keys: kept, and written as with a signature
 * (a time-based one: the firmware takes the lists in no other form) */
#define VARIABLE_KEPT (EFI_VARIABLE_NON_VOLATILE | EFI_VARIABLE_BOOTSERVICE_ACCESS | EFI_VARIABLE_RUNTIME_ACCESS)
#define VARIABLE_TIME_BASED_AUTH 0x00000020

static efi_status_t get_byte(const char16_t *name, efi_guid_t guid, uint8_t *value)
{
    size_t size = 1;
    return ((efi_status_t (*)(char16_t *, efi_guid_t *, uint32_t *, size_t *, void *))rs[RS_GET_VARIABLE])(
        (char16_t *)name, &guid, NULL, &size, value);
}

static efi_status_t put(const char16_t *name, efi_guid_t guid, uint32_t attributes, size_t size, void *data)
{
    return ((efi_status_t (*)(char16_t *, efi_guid_t *, uint32_t, size_t, void *))rs[RS_SET_VARIABLE])(
        (char16_t *)name, &guid, attributes, size, data);
}

/* A list of one X.509 certificate: the list's head, then the owner and the
 * certificate; before it a time stamp (none) and the descriptor of a
 * signature (none in it: the lists are open), as the firmware's own tools of
 * enrollment put them there */
static void *certificate_list(const uint8_t *cert, size_t cert_size, size_t *list_size)
{
    efi_guid_t type = EFI_GUID_CERT_X509;
    efi_guid_t owner = EFI_GUID_FIDES_ENROLL_OWNER;
    efi_guid_t pkcs7 = EFI_GUID_CERT_PKCS7;
    uint8_t *list;
    const size_t head = 40;
    size_t one = 16 + cert_size;
    size_t total = head + 28 + one;

    *list_size = 0;
    if (((efi_status_t (*)(uint32_t, size_t, void **))bs[BS_ALLOCATE_POOL])(2 /* EfiRuntimeServicesData */, total, (void **)&list) != 0) {
        return NULL;
    }
    memset(list, 0, total);
    list[16] = 24;                                /* the descriptor's own length */
    list[20] = 0x02;                              /* its revision, 0x0200 */
    list[22] = 0xf1;                              /* its kind, 0x0EF1 */
    list[23] = 0x0e;
    memcpy(list + 24, &pkcs7, 16);
    memcpy(list + head, &type, 16);
    *(uint32_t *)(list + head + 16) = (uint32_t)(28 + one);   /* SignatureListSize */
    *(uint32_t *)(list + head + 20) = 0;                     /* SignatureHeaderSize */
    *(uint32_t *)(list + head + 24) = (uint32_t)one;         /* SignatureSize */
    memcpy(list + head + 28, &owner, 16);
    memcpy(list + head + 28 + 16, cert, cert_size);
    *list_size = total;
    return list;
}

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

/* Whether what the stick has as the key of the platform (FIDES.PK) is the
 * key of the certificate: a time stamp and a signature, then the one list
 * holding that certificate (the loader has the same check) */
static int pk_is_ours(const uint8_t *pk, size_t size, const uint8_t *cert, size_t cert_size)
{
    efi_guid_t type = EFI_GUID_CERT_X509;
    const uint8_t *listing;
    uint32_t length;
    if (pk == NULL || size < 40 + 28 + 16 + cert_size || pk[22] != 0xf1 || pk[23] != 0x0e) {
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
        && get_4(listing + 24) == 16 + cert_size && same(listing + 44, cert, cert_size);
}

/* ─── Files ────────────────────────────────────────────────────────────── */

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
        return status;
    }
    status = root->open(root, &file, (char16_t *)name, EFI_FILE_MODE_READ, 0);
    if (status != EFI_SUCCESS) {
        root->close(root);
        return status;
    }
    status = file->get_info(file, &info_guid, &info_size, info);
    if (status != EFI_SUCCESS || info->file_size == 0 || info->file_size > 65536) {
        file->close(file);
        root->close(root);
        return EFI_LOAD_ERROR;
    }
    *size = (size_t)info->file_size;
    status = ((efi_status_t (*)(uint32_t, size_t, void **))bs[BS_ALLOCATE_POOL])(2 /* EfiRuntimeServicesData */, *size, buffer);
    if (status != EFI_SUCCESS) {
        file->close(file);
        root->close(root);
        return status;
    }
    status = file->read(file, size, *buffer);
    file->close(file);
    root->close(root);
    if (status != EFI_SUCCESS) {
        ((efi_status_t (*)(void *))bs[BS_FREE_POOL])(*buffer);
        *buffer = NULL;
    }
    return status;
}

static void pause(int seconds)
{
    ((efi_status_t (*)(size_t))bs[BS_STALL])((size_t)seconds * 1000000);
}

efi_status_t efi_main(efi_handle_t image, efi_system_table_t *system_table)
{
    efi_guid_t global = EFI_GUID_GLOBAL_VARIABLE;
    efi_guid_t image_db = EFI_GUID_IMAGE_SECURITY_DATABASE;
    void *fs = NULL;
    uint8_t *cert = NULL;
    uint8_t *ready = NULL;
    size_t cert_size = 0, ready_size = 0, list_size = 0, pk_size = 0;
    void *list;
    uint8_t secure = 0, setup = 0, enable = 0;
    efi_status_t status, r;
    efi_guid_t secure_enable = EFI_GUID_SECURE_BOOT_ENABLE;

    st = system_table;
    bs = (void **)((char *)st->boot_services + sizeof(efi_table_header_t));
    rs = (void **)((char *)st->runtime_services + sizeof(efi_table_header_t));
    con_out = (efi_simple_text_output_t *)st->con_out;
    (void)st;

    /* The firmware resets the machine after five minutes unless told not to */
    ((efi_status_t (*)(size_t, uint64_t, size_t, char16_t *))bs[BS_SET_WATCHDOG_TIMER])(0, 0, 0, NULL);

    serial_init();
    say("\r\nFides OS: its key into this machine's firmware\r\n\r\n");

    /* How the firmware stands: what it says, and whether a key of the
     * platform is set (which is what the lists being open comes from) */
    r = get_byte(L"SecureBoot", global, &secure);
    say("Secure Boot is ");
    if (r == EFI_SUCCESS) {
        say(secure == 1 ? "on" : "off");
    } else {
        say("not said (the firmware answered ");
        say(hex(r));
        say(")");
    }
    say(".\r\nA key of the platform ");
    r = ((efi_status_t (*)(char16_t *, efi_guid_t *, uint32_t *, size_t *, void *))rs[RS_GET_VARIABLE])(
        L"PK", &global, NULL, &pk_size, NULL);
    if (r == EFI_BUFFER_TOO_SMALL) {
        say("is set: the lists are closed.\r\n");
        pk_size = 1;
    } else {
        say("is not set: the lists are open (Setup Mode).\r\n");
        pk_size = 0;
    }
    r = get_byte(L"SetupMode", global, &setup);
    if (r == EFI_SUCCESS) {
        say("The firmware says Setup Mode is ");
        say(dec(setup));
        say(".\r\n");
    }
    /* Some firmwares (the emulator's, for one) have a switch of their own
     * for Secure Boot in their setup: it is on before anything else */
    r = get_byte(L"SecureBootEnable", secure_enable, &enable);
    if (r == EFI_SUCCESS && enable == 0 && pk_size == 0) {
        enable = 1;
        status = put(L"SecureBootEnable", secure_enable, VARIABLE_KEPT, 1, &enable);
        if (status == EFI_SUCCESS) {
            say("Secure Boot was switched off in this machine's setup: switched on.\r\n");
            say("The machine restarts in 3 seconds.\r\n");
            pause(3);
            ((void (*)(uint32_t, efi_status_t, size_t, char16_t *))rs[RS_RESET_SYSTEM])(EFI_RESET_COLD, EFI_SUCCESS, 0, NULL);
        }
    }
    if (pk_size != 0) {
        say("A key can be put in only while no key of the platform is set. In this\r\n");
        say("machine's setup (the key pressed at its start), clear the keys of\r\n");
        say("Secure Boot, or set it to its custom mode, and start this again.\r\n");
        pause(20);
        return EFI_SECURITY_VIOLATION;
    }

    /* The certificate, next to this program */
    status = own_volume(image, &fs);
    if (status == EFI_SUCCESS) {
        status = read_file(fs, L"\\EFI\\BOOT\\FIDES.CER", (void **)&cert, &cert_size);
    }
    if (status != EFI_SUCCESS || cert == NULL || cert[0] != 0x30 || cert_size < 64) {
        say("The certificate of Fides OS is not next to this program:\r\n");
        say("\\EFI\\BOOT\\FIDES.CER is missing or is not one (the stick is not whole).\r\n");
        pause(10);
        return EFI_LOAD_ERROR;
    }
    say("The certificate (");
    say(dec(cert_size));
    say(" bytes) goes into the lists: db ... ");
    list = certificate_list(cert, cert_size, &list_size);
    if (list == NULL) {
        say("\r\nThe firmware gave no memory for the lists.\r\n");
        pause(10);
        return EFI_OUT_OF_RESOURCES;
    }
    status = put(L"db", image_db, VARIABLE_KEPT | VARIABLE_TIME_BASED_AUTH, list_size, list);
    say(status == EFI_SUCCESS ? "done" : hex(status));
    if (status == EFI_SUCCESS) {
        status = put(L"KEK", global, VARIABLE_KEPT | VARIABLE_TIME_BASED_AUTH, list_size, list);
        say("; KEK ... ");
        say(status == EFI_SUCCESS ? "done" : hex(status));
    }
    ((efi_status_t (*)(void *))bs[BS_FREE_POOL])(list);
    if (status != EFI_SUCCESS) {
        say(".\r\nThe firmware would not take them: Secure Boot is left as it was.\r\n");
        pause(10);
        return status;
    }
    /* The key of the platform last: with it Secure Boot is on for good. As
     * the stick has it, signed by the key in it (some firmware takes it in no
     * other way), when it is this key's; else as the other lists */
    ready = NULL;
    status = read_file(fs, L"\\EFI\\BOOT\\FIDES.PK", (void **)&ready, &ready_size);
    if (status != EFI_SUCCESS || !pk_is_ours(ready, ready_size, cert, cert_size)) {
        if (ready != NULL) {
            ((efi_status_t (*)(void *))bs[BS_FREE_POOL])(ready);
        }
        ready = NULL;
    }
    if (ready != NULL) {
        status = put(L"PK", global, VARIABLE_KEPT | VARIABLE_TIME_BASED_AUTH, ready_size, ready);
        ((efi_status_t (*)(void *))bs[BS_FREE_POOL])(ready);
    } else {
        status = EFI_OUT_OF_RESOURCES;
        list = certificate_list(cert, cert_size, &list_size);
        if (list != NULL) {
            status = put(L"PK", global, VARIABLE_KEPT | VARIABLE_TIME_BASED_AUTH, list_size, list);
            ((efi_status_t (*)(void *))bs[BS_FREE_POOL])(list);
        }
    }
    say("; PK ... ");
    say(status == EFI_SUCCESS ? "done" : hex(status));
    say(".\r\n");
    if (status != EFI_SUCCESS) {
        say("The key of the platform was not taken: Secure Boot stays off.\r\n");
        pause(10);
        return status;
    }
    /* (What the firmware says of Secure Boot now it may only say after its
     * restart) */
    secure = 2;
    r = get_byte(L"SecureBoot", global, &secure);
    (void)r;
    say(secure == 0 ? "The firmware still says Secure Boot is off"
                    : secure == 1 ? "Secure Boot is now on"
                                  : "The firmware does not say yet whether Secure Boot is on");
    say(": after the restart this machine starts only what Fides OS signed.\r\n");
    say("The machine restarts in 5 seconds.\r\n");
    pause(5);
    ((void (*)(uint32_t, efi_status_t, size_t, char16_t *))rs[RS_RESET_SYSTEM])(EFI_RESET_COLD, EFI_SUCCESS, 0, NULL);
    pause(5);
    return EFI_SUCCESS;
}
