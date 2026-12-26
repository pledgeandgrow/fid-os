// Files and folders kept in memory (/tmp): what a program built for Linux does
// with them. Its answers are the same on Linux (scripts/qemu-regress.sh, linux)
#define _GNU_SOURCE
#include <dirent.h>
#include <errno.h>
#include <fcntl.h>
#include <ftw.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <sys/stat.h>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>

static const char *er(int r) { return r >= 0 ? "ok" : strerrorname_np(errno); }
static int cmp(const void *a, const void *b) { return strcmp(*(char **)a, *(char **)b); }
static void list(const char *d) {
  char *n[600]; int c = 0; DIR *q = opendir(d); struct dirent *e;
  if (!q) { printf("%s: %s\n", d, er(-1)); return; }
  while ((e = readdir(q))) if (e->d_name[0] != '.') { n[c] = malloc(300); sprintf(n[c++], "%s%s", e->d_name, e->d_type == DT_DIR ? "/" : ""); }
  closedir(q); qsort(n, c, sizeof *n, cmp); printf("%s:", d); for (int i = 0; i < c && i < 8; i++) printf(" %s", n[i]); printf(" (%d)\n", c);
}
static void put(const char *f, const char *t) { int d = open(f, O_CREAT | O_WRONLY | O_TRUNC, 0644); if (d < 0) { printf("%s: %s\n", f, er(d)); return; } write(d, t, strlen(t)); close(d); }
static const char *get(const char *f) { static char b[200]; int d = open(f, O_RDONLY); if (d < 0) return er(d); int n = read(d, b, 199); b[n < 0 ? 0 : n] = 0; close(d); return b; }
static int away(const char *p, const struct stat *s, int t, struct FTW *f) { return remove(p); }

int main(void) {
  struct stat s; char big[300], *m; int d, i, r; long bad = 0;
  umask(022); chdir("/tmp");
  printf("mkdir %s", er(mkdir("ft", 0755))); printf(" again %s", er(mkdir("ft", 0755))); printf(" no parent %s", er(mkdir("ft/x/y", 0755))); printf(" deep %s\n", er(mkdir("ft/x", 0700)));
  stat("ft/x", &s); printf("a folder %d rights %o\n", S_ISDIR(s.st_mode), s.st_mode & 0777);
  put("ft/a", "one"); put("ft/x/b", "two"); put("ft/none/c", "three"); list("ft"); list("ft/x");
  // More than 2 MB, written, read back, seen through a mapping, cut
  d = open("ft/large", O_CREAT | O_RDWR, 0600); int *w = malloc(1 << 20);
  for (i = 0; i < 9; i++) { for (int k = 0; k < 1 << 18; k++) w[k] = i * 1000003 + k; if (write(d, w, 1 << 20) != 1 << 20) bad++; }
  for (i = 8; i >= 0; i--) { pread(d, w, 1 << 20, (off_t)i << 20); for (int k = 0; k < 1 << 18; k++) bad += w[k] != i * 1000003 + k; }
  fstat(d, &s); printf("large: %ld bytes, wrong %ld, rights %o\n", (long)s.st_size, bad, s.st_mode & 0777);
  m = mmap(0, 9 << 20, PROT_READ | PROT_WRITE, MAP_SHARED, d, 0); m[5000000] = 'Z'; char c = 0; pread(d, &c, 1, 5000000); printf("through the mapping: %c\n", c);
  pid_t k = fork(); if (!k) { m[6000000] = 'Y'; _exit(0); } waitpid(k, 0, 0); pread(d, &c, 1, 6000000); printf("another program's: %c\n", c);
  printf("ftruncate %s", er(ftruncate(d, 5000))); fstat(d, &s); printf(" to %ld", (long)s.st_size); printf(", truncate %s", er(truncate("ft/large", 3 << 20))); pread(d, &c, 1, 5000); printf(", zeros %d\n", c);
  // A name gone, the file still there
  printf("unlink while open %s", er(unlink("ft/large"))); printf(", name %s", er(open("ft/large", O_RDONLY))); r = pwrite(d, "still", 5, 0); fstat(d, &s); printf(", written %d, names %d\n", r, (int)s.st_nlink); munmap(m, 9 << 20); close(d);
  // Appended to, by two
  d = open("ft/log", O_CREAT | O_WRONLY | O_APPEND, 0644); int d2 = open("ft/log", O_WRONLY | O_APPEND); write(d, "aa", 2); write(d2, "bb", 2); write(d, "cc", 2); close(d); close(d2); printf("appended: %s\n", get("ft/log"));
  // Names changed
  printf("rename %s", er(rename("ft/a", "ft/x/a"))); printf(" over %s", er(rename("ft/x/a", "ft/x/b"))); printf(": %s", get("ft/x/b")); printf(", none %s", er(rename("ft/a", "ft/q"))); printf(", nowhere %s\n", er(rename("ft/log", "ft/zz/log")));
  printf("a folder: %s", er(rename("ft/x", "ft/renamed-folder"))); printf(" %s", get("ft/renamed-folder/b")); printf(" old %s", get("ft/x/b")); printf(", into itself %s", er(rename("ft", "ft/renamed-folder/ft"))); printf(", over a file %s\n", er(rename("ft/renamed-folder", "ft/log")));
  // A second name
  printf("link %s", er(link("ft/log", "ft/second"))); stat("ft/second", &s); printf(" names %d", (int)s.st_nlink); put("ft/second", "changed"); printf(": %s", get("ft/log")); printf(", over %s", er(link("ft/log", "ft/second"))); unlink("ft/log"); printf(", left %s\n", get("ft/second"));
  // Rights, times
  chmod("ft/second", 0400); struct timespec t[2] = {{5, 0}, {1000000000, 7000000}}; utimensat(AT_FDCWD, "ft/second", t, 0); stat("ft/second", &s); printf("rights %o time %ld.%09ld\n", s.st_mode & 0777, (long)s.st_mtime, s.st_mtim.tv_nsec);
  time_t now = time(0); put("ft/new", "x"); stat("ft/new", &s); printf("a new file is new: %d\n", labs((long)(s.st_mtime - now)) < 3);
  // Long names, many files, taken away while the folder is read
  memset(big, 'n', 200); big[200] = 0; char p[400]; sprintf(p, "ft/%s", big); put(p, "long"); printf("a name of 200: %s\n", get(p)); unlink(p);
  mkdir("ft/many", 0755); for (i = 0; i < 500; i++) { sprintf(p, "ft/many/f%03d", i); put(p, "1"); } list("ft/many");
  printf("rmdir %s", er(rmdir("ft/many"))); DIR *q = opendir("ft/many"); struct dirent *e; int gone = 0; while ((e = readdir(q))) if (e->d_name[0] == 'f') { sprintf(p, "ft/many/%s", e->d_name); gone += unlink(p) == 0; } closedir(q);
  printf(", taken away while read %d", gone); printf(", rmdir %s\n", er(rmdir("ft/many")));
  printf("a file as a folder %s", er(open("ft/second/x", O_CREAT | O_RDWR, 0600))); printf(", rmdir of a file %s", er(rmdir("ft/second"))); printf(", unlink of a folder %s\n", er(unlink("ft/renamed-folder")));
  struct flock l = {F_WRLCK, SEEK_SET, 0, 0}; d = open("ft/new", O_RDWR); r = fcntl(d, F_SETLK, &l); l.l_type = F_WRLCK; fcntl(d, F_GETLK, &l); printf("a lock %d, held by another %d\n", r, l.l_type != F_UNLCK); close(d);
  fflush(stdout); nftw("/tmp/ft", away, 20, FTW_DEPTH | FTW_PHYS); list("/tmp/ft"); printf("files done\n"); return 0;
}
