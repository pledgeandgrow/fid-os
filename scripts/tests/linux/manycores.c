// Threads on several processors: what goes wrong there when it goes wrong.
// Every line is the same on any machine but those in parentheses, which are
// times and go to the error output. manycores [seconds of work, in tenths]
#define _GNU_SOURCE
#include <pthread.h>
#include <sched.h>
#include <setjmp.h>
#include <signal.h>
#include <stdatomic.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>

// The processor's own counter, to hold the clock against
static double tsc() { unsigned a, d; __asm__ volatile("rdtsc" : "=a"(a), "=d"(d)); return (double)(((unsigned long)d << 32) | a); }
static double now() { struct timespec t; clock_gettime(CLOCK_MONOTONIC, &t); return t.tv_sec + t.tv_nsec / 1e9; }

// Work that touches nothing but registers
static volatile unsigned long kept;
static unsigned long spin(long n) { unsigned long x = 88172645463325252ul; for (long i = 0; i < n; i++) { x ^= x << 13; x ^= x >> 7; x ^= x << 17; } kept = x; return x; }
static long units;
static unsigned long want;
static void *work(void *a) { return (void *)(long)(spin(units) == want); }

// Work in doubles, long enough to be moved from one processor to another
static double series(int k) { double s = 0; for (int i = 1; i < 400000; i++) s += 1.0 / ((double)i * i + k); return s; }
static double swant[8];
static void *floats(void *a) { int k = (int)(long)a; long ok = 1; for (int r = 0; r < 6; r++) { ok &= series(k) == swant[k]; if (r % 2) sched_yield(); } return (void *)ok; }

static atomic_long at; static long plain; static pthread_mutex_t mu = PTHREAD_MUTEX_INITIALIZER;
static void *count(void *a) { for (int i = 0; i < 300000; i++) atomic_fetch_add(&at, 1); for (int i = 0; i < 3000; i++) { pthread_mutex_lock(&mu); plain++; pthread_mutex_unlock(&mu); } return 0; }

// Two that wake each other
static pthread_cond_t cv = PTHREAD_COND_INITIALIZER; static int turn;
static void *pong(void *a) { int me = (int)(long)a; for (int i = 0; i < 300; i++) { pthread_mutex_lock(&mu); while (turn != me) pthread_cond_wait(&cv, &mu); turn = !me; pthread_cond_signal(&cv); pthread_mutex_unlock(&mu); } return 0; }

// One writes a page all the time; it is made read-only under it
static volatile long *page; static atomic_int stop, faults, writes_ok; static __thread sigjmp_buf jb;
static void on_segv(int n) { siglongjmp(jb, 1); }
static void *writer(void *a) {
  while (!atomic_load(&stop)) {
    if (sigsetjmp(jb, 1)) { atomic_fetch_add(&faults, 1); sched_yield(); continue; }
    for (int i = 0; i < 1000; i++) (*page)++;
    atomic_store(&writes_ok, 1);
  }
  return 0;
}

// Each maps, fills, checks and unmaps its own, at once
static void *maps(void *a) {
  long me = (long)a, bad = 0;
  for (int r = 0; r < 60; r++) {
    size_t n = 4096 * (1 + (r + me) % 9);
    long *p = mmap(0, n, PROT_READ | PROT_WRITE, MAP_PRIVATE | MAP_ANONYMOUS, -1, 0);
    if (p == MAP_FAILED) { bad++; continue; }
    for (size_t i = 0; i < n / 8; i += 64) { bad += p[i] != 0; p[i] = me * 1000 + r; }
    for (size_t i = 0; i < n / 8; i += 64) bad += p[i] != me * 1000 + r;
    munmap(p, n);
  }
  return (void *)bad;
}

static void *forever(void *a) { for (;;) spin(1000); return 0; }

static int all(int n, void *(*f)(void *)) { pthread_t t[8]; int ok = 0; for (long i = 0; i < n; i++) pthread_create(&t[i], 0, f, (void *)i); for (int i = 0; i < n; i++) { void *r; pthread_join(t[i], &r); ok += (long)r; } return ok; }

int main(int c, char **a) {
  int tenths = c > 1 ? atoi(a[1]) : 5;
  cpu_set_t set; sched_getaffinity(0, sizeof set, &set); int cpus = CPU_COUNT(&set);
  setvbuf(stdout, 0, _IOLBF, 0);

  // How long one takes, then four at once
  double t0, one;
  units = 1; want = spin(1); all(1, work); units = 0;       // (the first thread of a program costs more: its code is read)
  spin(2000000); t0 = now(); spin(20000000); one = now() - t0; units = (long)(20000000 * (tenths / 10.0) / one); want = spin(units);
  double c0 = tsc(); usleep(300000); double c1 = tsc(); double hz0 = (c1 - c0) / 0.3;
  c0 = tsc(); t0 = now(); int ok = all(1, work); one = now() - t0; double hz1 = (tsc() - c0) / one;
  c0 = tsc(); t0 = now(); ok += all(4, work); double four = now() - t0; double hz4 = (tsc() - c0) / four;
  printf("work: %d of 5 right\n", ok);
  fprintf(stderr, "(%d processors; one thread %.0f million steps a second, four at once %.0f: %.2f times)\n", cpus, units / one / 1e6, 4 * units / four / 1e6, 4 * one / four);

  fprintf(stderr, "(the counter in a second of the clock: %.0f million asleep, %.0f with one thread at work, %.0f with four)\n", hz0 / 1e6, hz1 / 1e6, hz4 / 1e6);
  for (int i = 0; i < 6; i++) swant[i] = series(i);
  printf("doubles: %d of 6 right\n", all(6, floats));
  all(4, count); printf("counted: %ld and %ld\n", (long)at, plain);
  all(2, pong); puts("two that wake each other: done");
  printf("maps at once: %d wrong\n", all(4, maps));

  // Read-only means read-only on every processor, at once
  signal(SIGSEGV, on_segv);
  page = mmap(0, 4096, PROT_READ | PROT_WRITE, MAP_PRIVATE | MAP_ANONYMOUS, -1, 0);
  pthread_t t; pthread_create(&t, 0, writer, 0); int late = 0, dead = 0;
  for (int r = 0; r < 30; r++) {
    atomic_store(&writes_ok, 0); t0 = now(); while (!atomic_load(&writes_ok) && now() - t0 < 5) usleep(500);
    dead += !atomic_load(&writes_ok);
    mprotect((void *)page, 4096, PROT_READ);
    long v = *page; spin(200000); late += *page != v;
    mprotect((void *)page, 4096, PROT_READ | PROT_WRITE);
  }
  printf("written after read-only: %d times, the writer stuck: %d times\n", late, dead);

  // A copy of the program stands still while the thread writes on
  int moved = 0;
  for (int r = 0; r < 8; r++) {
    pid_t p = fork();
    if (!p) { long v = *page; spin(300000); _exit(*page != v); }
    int st; waitpid(p, &st, 0); moved += st != 0;
  }
  printf("copies that moved: %d of 8\n", moved);
  atomic_store(&stop, 1); pthread_join(t, 0);

  // Threads that never ask the kernel for anything are ended all the same
  pid_t p = fork(); int st;
  if (!p) { pthread_t x; for (int i = 0; i < 3; i++) pthread_create(&x, 0, forever, 0); forever(0); }
  usleep(200000); kill(p, SIGKILL); waitpid(p, &st, 0); printf("killed: %d by signal %d\n", WIFSIGNALED(st), WTERMSIG(st));
  p = fork();
  if (!p) { pthread_t x; for (int i = 0; i < 3; i++) pthread_create(&x, 0, forever, 0); usleep(100000); exit(7); }
  waitpid(p, &st, 0); printf("left with three at work: %d\n", WEXITSTATUS(st));
  puts("cores done");
  return 0;
}
