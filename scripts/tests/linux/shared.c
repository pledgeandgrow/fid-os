// shared.c: memory that programs give each other (memfd_create), many areas,
// many threads, and what /proc says: what an engine of the web asks of Linux
#define _GNU_SOURCE
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#include <errno.h>
#include <signal.h>
#include <fcntl.h>
#include <pthread.h>
#include <sys/mman.h>
#include <sys/socket.h>
#include <sys/stat.h>
#include <sys/wait.h>
#include <sys/syscall.h>
#include <linux/futex.h>

static void give(int s, int fd) {
  char c = 'f', b[CMSG_SPACE(4)] = {0}; struct iovec v = {&c, 1};
  struct msghdr m = {.msg_iov = &v, .msg_iovlen = 1, .msg_control = b, .msg_controllen = sizeof b};
  struct cmsghdr *h = CMSG_FIRSTHDR(&m);
  h->cmsg_level = SOL_SOCKET; h->cmsg_type = SCM_RIGHTS; h->cmsg_len = CMSG_LEN(4); memcpy(CMSG_DATA(h), &fd, 4);
  sendmsg(s, &m, 0);
}
static int take(int s) {
  char c, b[CMSG_SPACE(4)]; struct iovec v = {&c, 1}; int fd = -1;
  struct msghdr m = {.msg_iov = &v, .msg_iovlen = 1, .msg_control = b, .msg_controllen = sizeof b};
  if (recvmsg(s, &m, 0) != 1) return -1;
  memcpy(&fd, CMSG_DATA(CMSG_FIRSTHDR(&m)), 4); return fd;
}
static pthread_barrier_t bar; static int sum;
static void *one(void *x) { pthread_barrier_wait(&bar); __sync_fetch_and_add(&sum, 1); pthread_barrier_wait(&bar); return 0; }

// The upper halves of AVX's registers, through signals and turns of threads
static void on(int n) { __asm__ volatile("vxorps %%ymm9, %%ymm9, %%ymm9" ::: "xmm9"); sum++; }
static void *avx(void *x) {
  long a[4], b[4], me = (long)x, bad = 0; int i, k;
  for (i = 0; i < 4; i++) a[i] = me * 1000 + i;
  __asm__ volatile("vmovdqu (%0), %%ymm9" :: "r"(a) : "xmm9");
  for (k = 0; k < 3000; k++) {
    if (k % 50 == 0) syscall(SYS_tgkill, getpid(), syscall(SYS_gettid), 10);
    if (k % 100 == 0) syscall(SYS_sched_yield);
    for (volatile int w = 0; w < 2000; w++);
    __asm__ volatile("vmovdqu %%ymm9, (%0)" :: "r"(b) : "memory");
    for (i = 0; i < 4; i++) bad += ((volatile long *)a)[i] != ((volatile long *)b)[i];   // (memcmp itself clears them)
  }
  return (void *)bad;
}

int main(int argc, char **argv) {
  int n = 3 << 20, st, i;
  if (argc > 1) {                                       // the program another started: the file is number 9, the socket 8
    int *p = mmap(0, n, 3, MAP_SHARED, 9, 0);
    if (p == MAP_FAILED) return 9;
    p[5] = 55; p[(n - 4) / 4] = 77; __sync_synchronize(); p[0] = 1;
    syscall(SYS_futex, p, FUTEX_WAKE, 1, 0, 0, 0);
    int g = take(8); char t[8] = {0}; pread(g, t, 5, 4096); return strcmp(t, "hello") ? 8 : 4;
  }
  int fd = memfd_create("a thing", MFD_ALLOW_SEALING);
  struct stat sb;
  printf("memfd: truncate %d", ftruncate(fd, n)); fstat(fd, &sb); printf(" size %ld regular %d\n", (long)sb.st_size, S_ISREG(sb.st_mode));
  int *p = mmap(0, n, 3, MAP_SHARED, fd, 0), *q = mmap(0, n, 1, MAP_SHARED, fd, 0), *w = mmap(0, n, 3, MAP_PRIVATE, fd, 0);
  p[100] = 7; w[200] = 9;
  printf("two views: %d, its own: %d %d, the file's: %d\n", q[100], w[100], w[200], q[200]);
  p[200] = 3; p[2000] = 4;
  printf("after: %d %d\n", w[200], w[2000]);
  int sv[2]; socketpair(AF_UNIX, SOCK_SEQPACKET, 0, sv); fflush(stdout);
  pid_t c = fork();
  if (!c) { dup2(fd, 9); dup2(sv[1], 8); execl("/proc/self/exe", "shared", "child", (char *)0); _exit(1); }
  while (!__atomic_load_n(p, __ATOMIC_SEQ_CST)) syscall(SYS_futex, p, FUTEX_WAIT, 0, 0, 0, 0);
  printf("from the other program: %d %d\n", q[5], q[(n - 4) / 4]);
  int g = memfd_create("b", MFD_CLOEXEC); lseek(g, 4096, 0); write(g, "hello", 5); give(sv[0], g); close(g);
  waitpid(c, &st, 0); printf("a file sent to it: %d\n", WEXITSTATUS(st));
  if (!fork()) { p[7] = 70; w[7] = 71; _exit(0); }
  wait(&st); printf("a copy writes: %d %d\n", q[7], w[7]);
  printf("seals %d", fcntl(fd, F_ADD_SEALS, F_SEAL_SHRINK | F_SEAL_SEAL)); printf(" %d", fcntl(fd, F_GET_SEALS));
  printf(" shorter %d", ftruncate(fd, 100)); printf(" longer %d", ftruncate(fd, n + 4096)); printf(" again %d\n", fcntl(fd, F_ADD_SEALS, F_SEAL_GROW));
  close(fd); munmap(p, n); munmap(w, n); printf("still there: %d\n", q[5]); munmap(q, n);
  fd = memfd_create("c", 0); ftruncate(fd, 9000); char *s = mmap(0, 9000, 3, MAP_SHARED, fd, 0); memset(s, 'x', 9000);
  ftruncate(fd, 5000); ftruncate(fd, 9000); char ch[2]; pread(fd, ch, 1, 4999); pread(fd, ch + 1, 1, 5000);
  printf("cut: %c %d %d\n", ch[0], ch[1], s[8200]);
  // Many areas: every other page of a run has other rights
  char *a = mmap(0, 6000 * 4096, 3, MAP_PRIVATE | MAP_ANONYMOUS, -1, 0); int bad = 0;
  for (i = 0; i < 6000; i += 2) { a[i * 4096] = i; if (mprotect(a + i * 4096, 4096, 1)) bad++; }
  for (i = 0; i < 6000; i += 2) if (a[i * 4096] != (char)i) bad++;
  for (i = 1; i < 6000; i += 2) a[i * 4096] = 1;
  printf("6000 areas: %d wrong\n", bad); munmap(a, 6000 * 4096);
  // A promise much larger than the machine
  char *big = mmap(0, 128L << 30, 3, MAP_PRIVATE | MAP_ANONYMOUS | MAP_NORESERVE, -1, 0);
  if (big != MAP_FAILED) { big[0] = 1; big[(128L << 30) - 1] = 2; printf("128 GB promised: %d\n", big[0] + big[(128L << 30) - 1]); munmap(big, 128L << 30); }
  pthread_attr_t at; void *lo; size_t sz; int here;
  printf("stack known: %d", pthread_getattr_np(pthread_self(), &at)); pthread_attr_getstack(&at, &lo, &sz);
  printf(" holds me %d\n", (char *)&here > (char *)lo && (char *)&here < (char *)lo + sz);
  pthread_t t[100]; pthread_barrier_init(&bar, 0, 101); pthread_attr_init(&at); pthread_attr_setstacksize(&at, 65536);
  int made = 0; for (i = 0; i < 100; i++) made += !pthread_create(&t[i], &at, one, 0);
  if (made == 100) { pthread_barrier_wait(&bar); pthread_barrier_wait(&bar); for (i = 0; i < 100; i++) pthread_join(t[i], 0); }
  printf("100 threads at once: %d %d\n", made, sum);
  long wrong = 0; sum = 0; signal(10, on);
  if (__builtin_cpu_supports("avx")) for (i = 0; i < 6; i++) pthread_create(&t[i], 0, avx, (void *)(long)(i + 1));
  if (__builtin_cpu_supports("avx")) for (i = 0; i < 6; i++) { void *r1; pthread_join(t[i], &r1); wrong += (long)r1; }
  printf("wide registers lost: %ld\n", wrong); fprintf(stderr, "(signals %d)\n", sum);
  char l[256]; FILE *f = fopen("/proc/meminfo", "r"); long kb = 0; if (f) { if (fgets(l, 256, f)) sscanf(l, "MemTotal: %ld kB", &kb); fclose(f); }
  f = fopen("/proc/self/statm", "r"); long v = 0, r = 0; if (f) { fscanf(f, "%ld %ld", &v, &r); fclose(f); }
  f = fopen("/sys/devices/system/cpu/online", "r"); i = f ? fgetc(f) : 0; if (f) fclose(f);
  printf("said: memory %d mine %d processors %c\n", kb > 100000, v > r && r > 10, i);
  printf("shared done\n"); return 0;
}
