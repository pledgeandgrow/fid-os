/* boot/efi/verify.h — the loader's check of the kernel's signature. */
#ifndef FIDES_VERIFY_H
#define FIDES_VERIFY_H

#include <stdint.h>
#include <stddef.h>

/* The SHA-256 digest of the certificate this loader is signed with, then one
 * byte that says whether a key is in: 'F' while the mark stands there, 'K'
 * once scripts/sign-efi.py has put the digest in (it does so before it signs
 * the loader, so the digest is under the loader's own signature). A loader
 * that keeps the mark was signed by no tool of ours, and starts no kernel. */
extern uint8_t verify_own_key[33];

/* Whether a key is in this loader: 1, or 0 while its mark stands */
int verify_has_key(void);

/* Whether `file` (of `size` bytes) is a kernel signed with this loader's key.
 * The kernel on a signed stick is its bytes, then a PKCS#7 signature of them
 * made with the loader's certificate, then eight bytes: the mark "FSG1" and
 * the signature's length. 1, and the kernel's own size is put through
 * `kernel_size`; 0 otherwise. */
int verify_kernel(const uint8_t *file, size_t size, size_t *kernel_size);

#endif /* FIDES_VERIFY_H */
