// Calls with what no honest program gives: numbers at the ends of the range,
// addresses that are not there, lists that are too long, epolls in a chain.
// Nothing is asked of the answers; the kernel has to go on, and the parent
// after it. In every second round another thread writes over what the calls are
// given while they are served (on several processors: at the same moment).
// hostile [rounds] [seed] [a word: each call is said first]
#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <pthread.h>
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/epoll.h>
#include <sys/eventfd.h>
#include <sys/mman.h>
#include <sys/socket.h>
#include <sys/time.h>
#include <sys/timerfd.h>
#include <time.h>
#include <sys/wait.h>
#include <sys/syscall.h>
#include <unistd.h>
static unsigned long s; static unsigned long rnd() { s ^= s << 13; s ^= s >> 7; s ^= s << 17; return s; }
static char page[8192] __attribute__((aligned(4096)));
static long nasty() {
  static const long v[] = {0, 1, 2, 3, 4, 5, 6, 7, 8, 16, 24, 110, 128, 255, 256, 511, 512, 4096, 65535, 65536, 0x7fffffff, 0x80000000, 0xffffffff, 0x100000000, 0x7fffffffffff, 0x800000000000, 0x7ffffffffffffff0, 0x7ffffffffffffff8, 0x7fffffffffffffff, (long)0x8000000000000000, (long)0x8000000000000001, -1, -2, -8, -4096, -100, 0x1000000, 0xfee00000, 0xffff800000000000};
  unsigned long r = rnd(); if (r % 4 == 0) return (long)(page + (rnd() % 8192)); if (r % 7 == 0) return (long)page; return v[(r >> 8) % (sizeof v / sizeof *v)];
}
static void *scribble(void *a) {
  sigset_t all; sigfillset(&all); pthread_sigmask(SIG_BLOCK, &all, 0);
  unsigned long x = (unsigned long)a | 1; static const long v[] = {0, 1, 8, 255, 4096, 0x7ffff000, 0x7fffffff, 0xffffffff, 0x7fffffffffffffff, (long)0x8000000000000000, -1, -8, 0xfee00000};
  for (;;) { x ^= x << 13; x ^= x >> 7; x ^= x << 17; ((volatile long *)page)[x % 1024] = (x >> 20) % 3 ? v[(x >> 32) % (sizeof v / sizeof *v)] : (long)(page + (x >> 40) % 8192); }
  return 0;
}
static void on(int n) {}
static long *calls;
static void fill() { for (int i = 0; i < 128; i++) ((long *)page)[rnd() % 1024] = nasty(); }
int main(int c, char **a) {
  int rounds = c > 1 ? atoi(a[1]) : 40; unsigned long seed = c > 2 ? atol(a[2]) : 1; int ended = 0; calls = mmap(0, 4096, PROT_READ | PROT_WRITE, MAP_SHARED | MAP_ANONYMOUS, -1, 0); setvbuf(stdout, 0, _IOLBF, 0);
  for (int k = 0; k < rounds; k++) {
    pid_t p = fork(); if (p < 0) { puts("no more programs"); break; }
    if (!p) {
      s = (seed * 1000003 + k) * 0x9E3779B97F4A7C15ul | 1; int q[2]; pipe(q); socketpair(AF_UNIX, k % 2 ? SOCK_STREAM : SOCK_DGRAM, 0, q); socket(AF_INET, SOCK_STREAM, 0); socket(AF_INET, SOCK_DGRAM, 0); epoll_create1(0); eventfd(1, 0); timerfd_create(k % 2, 0); socket(AF_UNIX, SOCK_STREAM, 0);
      if (c > 3) dup2(2, 500); int nul = open("/dev/null", O_RDWR); for (int i = 0; i < 3; i++) dup2(nul, i); close(nul);
      struct sigaction sa = {.sa_handler = on}; sigaction(SIGALRM, &sa, 0); struct itimerval iv = {{0, 20000}, {0, 20000}}; setitimer(ITIMER_REAL, &iv, 0); struct timespec t0, t1; clock_gettime(CLOCK_MONOTONIC, &t0);
      pthread_t t; if (k % 2) pthread_create(&t, 0, scribble, (void *)s);
      for (int i = 0; i < 3000; i++) {
        clock_gettime(CLOCK_MONOTONIC, &t1); if (t1.tv_sec - t0.tv_sec > 2) break; (*calls)++;
        long nr = rnd() % 460; if (rnd() % 2) { static const short n[] = {0, 1, 7, 9, 10, 11, 12, 13, 16, 17, 18, 19, 20, 23, 25, 28, 32, 33, 40, 41, 42, 43, 44, 45, 46, 47, 48, 49, 50, 51, 52, 53, 54, 55, 72, 202, 213, 217, 228, 230, 232, 233, 257, 262, 270, 271, 281, 283, 284, 286, 287, 288, 290, 291, 292, 293, 299, 302, 307, 332, 436, 441}; nr = n[rnd() % (sizeof n / sizeof *n)]; }
        // not: the ends of programs, forks without end, waits without end, its own mask of signals
        if (nr == 60 || nr == 231 || nr == 56 || nr == 57 || nr == 58 || nr == 435 || nr == 62 || nr == 200 || nr == 234 || nr == 34 || nr == 130 || nr == 14 || nr == 13 || nr == 15 || nr == 37 || nr == 38 || nr == 59 || nr == 322 || nr == 61 || nr == 247 || nr == 109 || nr == 112) continue;
        if (i % 50 == 0) fill();
        long x = nasty(); if (rnd() % 3) x = rnd() % 12; if (x >= 0 && x <= 2 && (nr == 3 || nr == 1 || nr == 20 || nr == 33 || nr == 292 || nr == 16)) x = 3; if (nr == 436) x = 9;
        long g[5]; for (int j = 0; j < 5; j++) g[j] = nasty(); if (c > 3) { char t[200]; int l = sprintf(t, "%d.%d: %ld %lx %lx %lx %lx %lx %lx\n", k, i, nr, x, g[0], g[1], g[2], g[3], g[4]); syscall(1, 500, t, l); }
        syscall(nr, x, g[0], g[1], g[2], g[3], g[4]);
      }
      _exit(0);
    }
    int st; waitpid(p, &st, 0); ended += 1; if (c > 3) printf("round %d: %x\n", k, st);
  }
  printf("hostile calls: %d programs ended\n", ended); fprintf(stderr, "(%ld calls)\n", *calls);
  // epolls in a chain, made from the top down, and wide
  int e[60]; struct epoll_event v = {.events = EPOLLIN}; for (int i = 0; i < 60; i++) e[i] = epoll_create1(0); int ok = 0; for (int i = 0; i + 1 < 60; i++) ok += !epoll_ctl(e[i], EPOLL_CTL_ADD, e[i + 1], &v); struct epoll_event o; int n = epoll_wait(e[0], &o, 1, 0); printf("a chain of epolls: %s\n", n <= 0 ? "quiet" : "?"); int ef = eventfd(1, 0); epoll_ctl(e[59], EPOLL_CTL_ADD, ef, &v); epoll_wait(e[0], &o, 1, 0); int bad = 0; for (int i = 0; i < 60; i++) bad += !epoll_ctl(e[59], EPOLL_CTL_ADD, e[i], &v); printf("a circle: %s\n", bad ? "taken" : "refused"); for (int i = 0; i < 60; i++) close(e[i]);
  // sockets that hold sockets, deep
  int p[2]; socketpair(AF_UNIX, SOCK_STREAM, 0, p); for (int i = 0; i < 100; i++) { int q[2]; if (socketpair(AF_UNIX, SOCK_STREAM, 0, q)) break; struct iovec w = {"x", 1}; union { char b[CMSG_SPACE(8)]; struct cmsghdr h; } u; memset(&u, 0, sizeof u); struct msghdr m = {.msg_iov = &w, .msg_iovlen = 1, .msg_control = u.b, .msg_controllen = sizeof u.b}; struct cmsghdr *h = CMSG_FIRSTHDR(&m); h->cmsg_level = SOL_SOCKET; h->cmsg_type = SCM_RIGHTS; h->cmsg_len = CMSG_LEN(8); memcpy(CMSG_DATA(h), p, 8); sendmsg(q[0], &m, 0); close(p[0]); close(p[1]); p[0] = q[0]; p[1] = q[1]; } close(p[0]); close(p[1]); int r = socketpair(AF_UNIX, SOCK_STREAM, 0, p); printf("after a deep chain: %s\n", r ? "no socket" : "ok"); puts("hostile done"); return 0;
}
