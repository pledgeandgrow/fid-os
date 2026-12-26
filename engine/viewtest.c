// viewtest <work folder> <address>: fidesweb driven as the browser of Fides OS
// drives it, on Linux: a page loaded, typed in, clicked, its pictures kept
#include <fcntl.h>
#include <linux/futex.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <sys/syscall.h>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>
static volatile uint32_t *h; static unsigned char *m; static uint32_t slot;
static void ev(uint32_t k, uint32_t a, uint32_t b, uint32_t c, const char *t, uint32_t mods) {
  uint32_t e[8] = {k, a, b, c, slot & 3, t ? strlen(t) : 0, mods, 0}; if (t) { memcpy(m + 0xA000 + (slot & 3) * 4096, t, strlen(t)); slot++; }
  memcpy(m + 0x1000 + (h[2] & 127) * 32, e, 32); __sync_synchronize(); h[2]++; syscall(SYS_futex, &h[2], FUTEX_WAKE, 1, 0, 0, 0);
}
static double now(void) { struct timespec t; clock_gettime(CLOCK_MONOTONIC, &t); return t.tv_sec + t.tv_nsec / 1e9; }
static void say(const char *w) { volatile uint32_t *r = (void *)(m + 0x100); printf("%s: frame %u %ux%u state %u back %u lock %u url %.*s title %.*s\n", w, h[5], h[6], h[7], r[0], r[2], r[4], (int)r[5], m + 0x2000, (int)r[6], m + 0x2800); fflush(stdout); }
static void pic(const char *d, const char *n) { char p[300]; sprintf(p, "%s/%s.ppm", d, n); FILE *f = fopen(p, "wb"); int w = h[6], q = h[7]; unsigned char *s = m + 0x20000 + (size_t)h[8] * w * q * 4; fprintf(f, "P6 %d %d 255\n", w, q); for (int i = 0; i < w * q; i++) { fputc(s[i * 4 + 2], f); fputc(s[i * 4 + 1], f); fputc(s[i * 4], f); } fclose(f); }
static void settle(double max) { double t0 = now(), q = t0; uint32_t f = h[5], n = h[4]; while (now() - t0 < max) { usleep(20000); if (h[5] != f || h[4] != n) { f = h[5]; n = h[4]; q = now(); } if (now() - q > .6 && ((volatile uint32_t *)(m + 0x100))[0] != 1) break; } }
int main(int c, char **v) {
  char p[300]; sprintf(p, "%s/view", v[1]); int fd = open(p, O_CREAT | O_RDWR | O_TRUNC, 0600); size_t len = 0x20000 + 3 * 1024 * 700 * 4; ftruncate(fd, len); m = mmap(0, len, 3, MAP_SHARED, fd, 0); h = (void *)m; h[9] = 3;
  setenv("FIDESWEB_VIEW", p, 1); double t0 = now(); pid_t k = fork(); if (!k) { execl(v[3], v[3], (char *)0); _exit(9); }
  while (h[0] != 0x42455746 && now() - t0 < 20) usleep(1000); printf("ready in %.2f s\n", now() - t0);
  ev(1, 1024, 700, 0, 0, 0); ev(2, 0, 0, 0, v[2], 0); settle(20); say("loaded"); { double a = now(); while (!h[5] && now() - a < 10) usleep(1000); printf("first picture %.2f s after that\n", now() - a); } settle(3); say("drawn"); pic(v[1], "1");
  // The page of the test: a field, a list, a button, a link (engine/test.html)
  ev(7, 100, 60, 0, 0, 0); ev(8, 100, 60, 1, 0, 0); ev(9, 100, 60, 1, 0, 0); usleep(100000); const char *t = "Hello, Fides"; unsigned sc[] = {35, 18, 38, 38, 24, 51, 57, 33, 23, 32, 18, 31}; for (int i = 0; t[i]; i++) ev(11, sc[i], t[i], 0, 0, t[i] >= 'A' && t[i] <= 'Z' ? 2 : 0); settle(3); say("typed"); pic(v[1], "2");
  ev(20, 0, 0, 0, 0, 0); ev(18, 0, 0, 0, 0, 0); settle(2); printf("copied: %.*s\n", (int)h[12], m + 0xF000); ev(19, 0, 0, 0, "pasted \xc3\xa9t\xc3\xa9", 0); settle(2);
  ev(8, 100, 110, 1, 0, 0); ev(9, 100, 110, 1, 0, 0); settle(2); printf("list: %u of", h[14]); for (unsigned i = 0, at = 0x13000; i < h[14]; i++) { printf(" [%d %.*s]", m[at], m[at + 1], m + at + 2); at += 2 + m[at + 1]; } puts(""); ev(22, 2, 0, 0, 0, 0); settle(2);
  ev(8, 60, 160, 1, 0, 0); ev(9, 60, 160, 1, 0, 0); settle(2); say("clicked"); pic(v[1], "3");
  ev(7, 30, 210, 0, 0, 0); settle(2); printf("link: %.*s\n", (int)h[11], m + 0xE000);
  ev(10, 500, 400, (uint32_t)-3, 0, 0); settle(3); say("scrolled"); pic(v[1], "4");
  ev(21, 0, 0, 0, 0, 0); int st; waitpid(k, &st, 0); printf("ended %d\n", WEXITSTATUS(st)); return 0;
}
