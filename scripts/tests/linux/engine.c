// engine.c: stands where the engine of the web stands in WEBKIT.PAK, for the
// suite (scripts/qemu-regress.sh, linuxeng): it takes what the browser says
// through the memory they share, as engine/fidesweb.c does, says it, and shows
// a page of one colour. No page is fetched. The key x ends it with a trap.
#define _GNU_SOURCE
#include <fcntl.h>
#include <linux/futex.h>
#include <pthread.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <sys/stat.h>
#include <sys/syscall.h>
#include <sys/wait.h>
#include <unistd.h>

enum { H_MAGIC, H_VERSION, H_PUT, H_TOOK, H_NEWS, H_FRAME, H_W, H_H, H_SLOT, H_READING, H_SHOWN };
static volatile uint32_t *hd; static unsigned char *mem; static size_t len; static int W, H;

static void news(void) { __sync_synchronize(); hd[H_NEWS]++; }
static void page(uint32_t colour) {
  uint32_t s = 0; while (s == hd[H_SLOT] || s == hd[H_READING]) s++;
  uint32_t *p = (uint32_t *)(mem + 0x20000 + s * (size_t)W * H * 4); for (int i = 0; i < W * H; i++) p[i] = colour;
  hd[H_W] = W; hd[H_H] = H; __sync_synchronize(); hd[H_SLOT] = s; __sync_synchronize(); hd[H_FRAME]++; news();
}
static void *rest(void *b) { pthread_barrier_wait(b); pause(); return 0; }

int main(void) {
  struct stat st; int fd = open("/dev/fides-view", O_RDWR); if (fd < 0 || fstat(fd, &st)) { printf("engine: no view\n"); return 1; }
  len = st.st_size; mem = mmap(0, len, PROT_READ | PROT_WRITE, MAP_SHARED, fd, 0); hd = (void *)mem; if (mem == MAP_FAILED) return 1;
  char b[4097] = {0}; FILE *f = fopen("/etc/engine.txt", "r"); if (f) fgets(b, 80, f); printf("engine: of its file: %s", b);
  f = fopen("/etc/engine.txt", "w"); printf("engine: its file takes no writing: %d\n", !f);
  printf("engine: the volume's files are out of its sight: %d\n", access("/etc/motd", F_OK) != 0 && access("/WEBKIT.PAK", F_OK) != 0 && access("/usr/bin/try.sh", F_OK) != 0);
  // As many threads as six heavy sites have, in programs of its own
  int made[2], sum = 0; pipe(made);
  for (int k = 0; k < 4; k++) if (!fork()) {
    static pthread_barrier_t bar; pthread_barrier_init(&bar, 0, 101); pthread_attr_t a; pthread_attr_init(&a); pthread_attr_setstacksize(&a, 65536); pthread_t t; int n = 0;
    for (int i = 0; i < 100; i++) n += !pthread_create(&t, &a, rest, &bar);
    write(made[1], &n, 4); pause(); _exit(0);
  }
  for (int k = 0; k < 4; k++) { int n = 0; read(made[0], &n, 4); sum += n; } printf("engine: threads: %d\n", sum); fflush(stdout);
  hd[H_SLOT] = hd[H_READING] = 3; hd[H_SHOWN] = -1; hd[H_VERSION] = 1; uint32_t took = hd[H_TOOK]; __sync_synchronize(); hd[H_MAGIC] = 0x42455746; news();
  for (;;) {
    uint32_t p = hd[H_PUT];
    if (p == took) { syscall(SYS_futex, &hd[H_PUT], FUTEX_WAIT, p, 0, 0, 0); continue; }
    uint32_t e[8]; memcpy(e, mem + 0x1000 + (took & 127) * 32, 32); unsigned n = e[5] > 4096 ? 4096 : e[5]; memcpy(b, mem + 0xA000 + (e[4] & 3) * 4096, n); b[n] = 0; took++; __sync_synchronize(); hd[H_TOOK] = took;
    if (e[0] == 1) { W = e[1]; H = e[2]; if (0x20000 + 3 * (size_t)W * H * 4 > len) return 1; }
    if (e[0] == 2) { printf("engine: tab %d: %s\n", (int)e[1], b); volatile uint32_t *r = (void *)(mem + 0x100 + e[1] * 64); hd[H_SHOWN] = e[1]; r[1] = 100; r[0] = 2; r[7]++; page(0x204060); }
    if (e[0] == 5) printf("engine: again\n");
    if (e[0] == 11) { printf("engine: key %u %u\n", e[1], e[2]); fflush(stdout); if (e[2] == 'x') __asm__("int3"); }
    if (e[0] == 21) { printf("engine: asked to leave\n"); fflush(stdout); _exit(0); }
    fflush(stdout);
  }
}
