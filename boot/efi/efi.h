/* boot/efi/efi.h — the little of UEFI (Unified Extensible Firmware Interface)
 * that the loader needs, for a freestanding C program built with a normal
 * x86-64 compiler. Only the Microsoft x86-64 calling convention is used,
 * which is the one UEFI specifies and the one a Windows-targeted gcc emits.
 *
 * The tables are reached through arrays of function pointers, at the offsets
 * the specification fixes, rather than through complete structures: only a
 * few of the entries are used, and the order is what matters.
 */
#ifndef FIDES_EFI_H
#define FIDES_EFI_H

#include <stdint.h>
#include <stddef.h>

typedef uint64_t efi_status_t;
typedef void *efi_handle_t;
typedef uint16_t char16_t;

typedef struct {
    uint32_t data1;
    uint16_t data2;
    uint16_t data3;
    uint8_t data4[8];
} __attribute__((packed)) efi_guid_t;

/* Status codes */
#define EFI_SUCCESS 0
#define EFI_LOAD_ERROR 1
#define EFI_INVALID_PARAMETER 2
#define EFI_UNSUPPORTED 3
#define EFI_BUFFER_TOO_SMALL 5
#define EFI_NOT_FOUND 14

typedef struct {
    uint64_t signature;
    uint32_t revision;
    uint32_t header_size;
    uint32_t crc32;
    uint32_t reserved;
} efi_table_header_t;

typedef struct {
    efi_table_header_t header;
    char16_t *firmware_vendor;
    uint32_t firmware_revision;
    uint32_t pad;              /* pointers are 8-byte aligned in the firmware */
    efi_handle_t console_in_handle;
    void *con_in;
    efi_handle_t console_out_handle;
    void *con_out;
    efi_handle_t standard_error_handle;
    void *std_err;
    void *runtime_services;
    void **boot_services;
    size_t number_of_table_entries;
    void *configuration_table;
} __attribute__((packed)) efi_system_table_t;

/* con_out: Revision, Reset, OutputString, ... */
typedef struct {
    uint64_t revision;
    efi_status_t (*reset)(void *this, int extended_verification);
    efi_status_t (*output_string)(void *this, char16_t *string);
} efi_simple_text_output_t;

/* boot_services, by index */
enum {
    BS_ALLOCATE_PAGES = 2,
    BS_FREE_PAGES = 3,
    BS_GET_MEMORY_MAP = 4,
    BS_ALLOCATE_POOL = 5,
    BS_FREE_POOL = 6,
    BS_HANDLE_PROTOCOL = 16,
    BS_LOCATE_HANDLE = 19,
    BS_EXIT_BOOT_SERVICES = 26,
    BS_STALL = 28,
    BS_SET_WATCHDOG_TIMER = 29,
    BS_LOCATE_PROTOCOL = 37,
};

#define EFI_LOADER_IMAGE 1
#define EFI_BOOT_SERVICES_DATA 3

typedef struct {
    uint32_t type;
    uint32_t pad;              /* addresses are 8-byte aligned */
    uint64_t physical_start;
    uint64_t virtual_start;
    uint64_t number_of_pages;
    uint64_t attribute;
} __attribute__((packed)) efi_memory_descriptor_t;

/* Memory types the OS must leave alone */
#define EFI_CONVENTIONAL_MEMORY 7
#define EFI_RUNTIME_SERVICES_CODE 5
#define EFI_RUNTIME_SERVICES_DATA 6
#define EFI_ACPI_RECLAIM_MEMORY 9
#define EFI_ACPI_MEMORY_NVS 10
#define EFI_MEMORY_MAPPED_IO 11

typedef struct {
    uint32_t revision;
    uint32_t pad;
    efi_handle_t parent_handle;
    efi_system_table_t *system_table;
    efi_handle_t device_handle;
    void *file_path;
    void *reserved;
    uint32_t load_options_size;
    uint32_t pad2;
    void *load_options;
    void *image_base;
    uint64_t image_size;
    uint8_t image_code_type;
    uint8_t image_data_type;
    efi_status_t (*unload)(efi_handle_t image);
} __attribute__((packed)) efi_loaded_image_t;

typedef struct efi_file efi_file_t;

typedef struct {
    uint64_t revision;
    efi_status_t (*open_volume)(void *this, efi_file_t **root);
} efi_simple_file_system_t;

/* The file protocol, in the order the specification gives its functions
 * (checked against the firmware driver's own source: the new handle is the
 * second argument of open, before the name) */
struct efi_file {
    uint64_t revision;
    efi_status_t (*open)(efi_file_t *this, efi_file_t **new_handle, char16_t *name,
                         uint64_t mode, uint64_t attributes);
    efi_status_t (*close)(efi_file_t *this);
    efi_status_t (*delete)(efi_file_t *this);
    efi_status_t (*read)(efi_file_t *this, size_t *size, void *buffer);
    efi_status_t (*write)(efi_file_t *this, size_t *size, void *buffer);
    efi_status_t (*get_position)(efi_file_t *this, uint64_t *position);
    efi_status_t (*set_position)(efi_file_t *this, uint64_t position);
    efi_status_t (*get_info)(efi_file_t *this, efi_guid_t *info_type, size_t *size, void *info);
    efi_status_t (*set_info)(efi_file_t *this, efi_guid_t *info_type, size_t size, void *info);
    efi_status_t (*flush)(efi_file_t *this);
};

#define EFI_FILE_READ_ONLY 1
#define EFI_FILE_MODE_READ 1

typedef struct {
    uint64_t size;
    uint64_t file_size;
    uint64_t physical_size;
    uint8_t time[16];
    uint64_t attribute;
} __attribute__((packed)) efi_file_info_t;

typedef struct {
    uint32_t version;
    uint32_t horizontal_resolution;
    uint32_t vertical_resolution;
    uint32_t pixel_format;
    uint8_t pixel_information[16];
    uint32_t pixels_per_scan_line;
} __attribute__((packed)) efi_gop_mode_info_t;

#define EFI_PIXEL_BLT_ONLY 0
#define EFI_PIXEL_RED_GREEN_BLUE_RESERVED 1
#define EFI_PIXEL_BLUE_GREEN_RED_RESERVED 2
#define EFI_PIXEL_BIT_MASK 3

typedef struct {
    uint32_t max_mode;
    uint32_t mode;
    efi_gop_mode_info_t *info;
    size_t size_of_info;
    uint64_t frame_buffer_base;
    uint64_t frame_buffer_size;
} __attribute__((packed)) efi_gop_mode_t;

typedef struct {
    void *query_mode;
    void *set_mode;
    void *blt;
    efi_gop_mode_t *mode;
} efi_gop_t;

/* ByProtocol, for LocateHandle */
#define EFI_BY_PROTOCOL 2

/* An entry of the firmware's configuration table: whose table, and where */
typedef struct {
    efi_guid_t vendor_guid;
    void *vendor_table;
} efi_configuration_table_t;

/* Well-known GUIDs, in the order the structures hold them */
#define EFI_GUID_LOADED_IMAGE \
    { 0x5b1b31a1, 0x9562, 0x11d2, { 0x8e, 0x3f, 0x00, 0xa0, 0xc9, 0x69, 0x72, 0x3b } }
#define EFI_GUID_SIMPLE_FILE_SYSTEM \
    { 0x964e5b22, 0x6459, 0x11d2, { 0x8e, 0x39, 0x00, 0xa0, 0xc9, 0x69, 0x72, 0x3b } }
#define EFI_GUID_GRAPHICS_OUTPUT \
    { 0x9042a9de, 0x23dc, 0x4a38, { 0x96, 0xfb, 0x7a, 0xde, 0xd0, 0x80, 0x51, 0x6a } }
#define EFI_GUID_FILE_INFO \
    { 0x09576e92, 0x6d3f, 0x11d2, { 0x8e, 0x39, 0x00, 0xa0, 0xc9, 0x69, 0x72, 0x3b } }

#endif /* FIDES_EFI_H */
