// epoll, eventfd, timerfd, select, close_range: a line each, as on a Linux
#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <pthread.h>
#include <signal.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <sys/epoll.h>
#include <sys/eventfd.h>
#include <sys/select.h>
#include <sys/socket.h>
#include <sys/time.h>
#include <sys/timerfd.h>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>
static const char *er(long r) { return r < 0 ? strerrorname_np(errno) : "ok"; }
static long now() { struct timespec t; clock_gettime(CLOCK_MONOTONIC, &t); return t.tv_sec * 1000 + t.tv_nsec / 1000000; }
static int ef; static void *later(void *a) { usleep(40000); uint64_t v = 5; write(ef, &v, 8); return 0; }
static void on(int s) {}
int main() {
  struct epoll_event e = {0}, o[8]; uint64_t v; long r; int p[2], n; char b[100]; pthread_t t;
  ef = eventfd(3, EFD_NONBLOCK); r = read(ef, &v, 8); printf("eventfd %ld %lu\n", r, v); r = read(ef, &v, 8); printf("again: %s\n", er(r)); v = 2; write(ef, &v, 8); write(ef, &v, 8); read(ef, &v, 8); printf("sum %lu\n", v);
  int es = eventfd(2, EFD_SEMAPHORE | EFD_CLOEXEC); read(es, &v, 8); printf("semaphore %lu", v); read(es, &v, 8); printf(" %lu\n", v); r = write(es, &v, 4); printf("short: %s\n", er(r));
  int ep = epoll_create1(EPOLL_CLOEXEC); e.events = EPOLLIN; e.data.u64 = 0x1234567890abcdef; r = epoll_ctl(ep, EPOLL_CTL_ADD, ef, &e); printf("add %s\n", er(r)); r = epoll_ctl(ep, EPOLL_CTL_ADD, ef, &e); printf("twice: %s\n", er(r));
  n = epoll_wait(ep, o, 8, 0); printf("quiet %d\n", n); pthread_create(&t, 0, later, 0); long t0 = now(); n = epoll_wait(ep, o, 8, 3000); long ms = now() - t0; printf("woken %d %x %lx %s\n", n, o[0].events, (long)o[0].data.u64, ms >= 30 && ms < 2500 ? "in time" : "off"); pthread_join(t, 0);
  n = epoll_wait(ep, o, 8, 0); printf("level: still %d\n", n); e.events = EPOLLIN | EPOLLET; epoll_ctl(ep, EPOLL_CTL_MOD, ef, &e); n = epoll_wait(ep, o, 8, 0); printf("edge %d", n); n = epoll_wait(ep, o, 8, 0); printf(" %d", n); v = 1; write(ef, &v, 8); n = epoll_wait(ep, o, 8, 0); printf(" %d\n", n);
  e.events = EPOLLIN | EPOLLONESHOT; epoll_ctl(ep, EPOLL_CTL_MOD, ef, &e); n = epoll_wait(ep, o, 8, 0); printf("once %d", n); n = epoll_wait(ep, o, 8, 0); printf(" %d", n); epoll_ctl(ep, EPOLL_CTL_MOD, ef, &e); n = epoll_wait(ep, o, 8, 0); printf(" %d\n", n);
  r = epoll_ctl(ep, EPOLL_CTL_DEL, ef, 0); printf("del %s\n", er(r)); r = epoll_ctl(ep, EPOLL_CTL_DEL, ef, 0); printf("no more: %s\n", er(r));
  pipe(p); e.events = EPOLLIN | EPOLLET; e.data.fd = p[0]; epoll_ctl(ep, EPOLL_CTL_ADD, p[0], &e); write(p[1], "abc", 3); n = epoll_wait(ep, o, 8, 0); printf("pipe %d", n); read(p[0], b, 1); n = epoll_wait(ep, o, 8, 0); printf(" %d", n); write(p[1], "d", 1); n = epoll_wait(ep, o, 8, 0); printf(" %d", n); close(p[1]); n = epoll_wait(ep, o, 8, 0); printf(" %d %x\n", n, o[0].events); close(p[0]); n = epoll_wait(ep, o, 8, 0); printf("closed: gone %d\n", n);
  int s[2]; socketpair(AF_UNIX, SOCK_STREAM, 0, s); e.events = EPOLLIN | EPOLLOUT | EPOLLRDHUP; e.data.u32 = 7; epoll_ctl(ep, EPOLL_CTL_ADD, s[0], &e); n = epoll_wait(ep, o, 8, 0); printf("socket %d %x", n, o[0].events); write(s[1], "x", 1); epoll_wait(ep, o, 8, 0); printf(" %x", o[0].events); close(s[1]); epoll_wait(ep, o, 8, 0); printf(" %x\n", o[0].events);
  int e2 = epoll_create1(0); e.events = EPOLLIN; e.data.u32 = 9; r = epoll_ctl(e2, EPOLL_CTL_ADD, ep, &e); n = epoll_wait(e2, o, 8, 0); printf("nested %s %d %u\n", er(r), n, o[0].data.u32); r = epoll_ctl(ep, EPOLL_CTL_ADD, e2, &e); printf("circle: %s\n", er(r)); r = epoll_ctl(ep, EPOLL_CTL_ADD, ep, &e); printf("itself: %s\n", er(r));
  int f = open("/etc/passwd", O_RDONLY); r = epoll_ctl(ep, EPOLL_CTL_ADD, f, &e); printf("a file: %s\n", er(r)); close(f); close(s[0]);
  int tf = timerfd_create(CLOCK_MONOTONIC, TFD_NONBLOCK); struct itimerspec it = {{0, 20000000}, {0, 200000000}}, was; t0 = now(); r = timerfd_settime(tf, 0, &it, 0); long r2 = read(tf, &v, 8); int e2n = errno; printf("timer %s\n", er(r)); errno = e2n; printf("not yet: %s\n", er(r2)); e.events = EPOLLIN; epoll_ctl(ep, EPOLL_CTL_ADD, tf, &e); n = epoll_wait(ep, o, 8, 2000); ms = now() - t0; printf("rang %d %s\n", n, ms >= 195 && ms < 2500 ? "in time" : "off"); usleep(100000); read(tf, &v, 8); printf("times: %s\n", v >= 4 ? "several" : "few"); timerfd_gettime(tf, &was); printf("every %ld, left %d\n", was.it_interval.tv_nsec, was.it_value.tv_nsec > 0 && was.it_value.tv_nsec <= 20000000);
  memset(&it, 0, sizeof it); timerfd_settime(tf, 0, &it, 0); usleep(30000); n = epoll_wait(ep, o, 8, 0); printf("off %d\n", n); clock_gettime(CLOCK_REALTIME, &it.it_value); int tr = timerfd_create(CLOCK_REALTIME, 0); it.it_value.tv_sec -= 5; timerfd_settime(tr, TFD_TIMER_ABSTIME, &it, 0); r = read(tr, &v, 8); printf("past: %ld %lu\n", r, v);
  fd_set in, out; pipe(p); FD_ZERO(&in); FD_ZERO(&out); FD_SET(p[0], &in); FD_SET(p[1], &out); struct timeval tv = {0, 10000}; n = select(p[1] + 1, &in, &out, 0, &tv); printf("select %d in %d out %d\n", n, FD_ISSET(p[0], &in) != 0, FD_ISSET(p[1], &out) != 0); write(p[1], "z", 1); FD_ZERO(&in); FD_SET(p[0], &in); struct timespec ts = {1, 0}; n = pselect(p[0] + 1, &in, 0, 0, &ts, 0); printf("pselect %d %d\n", n, FD_ISSET(p[0], &in) != 0); read(p[0], b, 9); FD_ZERO(&in); FD_SET(p[0], &in); tv.tv_usec = 20000; t0 = now(); n = select(p[0] + 1, &in, 0, 0, &tv); printf("time out %d %d %s\n", n, FD_ISSET(p[0], &in) != 0, now() - t0 >= 15 ? "in time" : "off");
  struct sigaction sa = {.sa_handler = on}; sigaction(SIGUSR1, &sa, 0); pid_t me = getpid(), k = fork(); if (!k) { usleep(50000); kill(me, SIGUSR1); _exit(0); } n = epoll_wait(ep, o, 8, 5000); printf("signal: %d %s\n", n, er(n)); waitpid(k, 0, 0);
  sigaction(SIGALRM, &sa, 0); alarm(1); t0 = now(); r = read(p[0], b, 9); int ee = errno; ms = now() - t0; errno = ee; printf("alarm: %s %s\n", er(r), ms >= 900 && ms < 4000 ? "in time" : "off"); alarm(9); printf("nine: %u\n", alarm(0)); struct itimerval iv = {{0, 20000}, {0, 20000}}; setitimer(ITIMER_REAL, &iv, 0); for (n = 0; n < 3; n++) pause(); memset(&iv, 0, sizeof iv); setitimer(ITIMER_REAL, &iv, 0); puts("three of an itimer");
  r = close_range(p[0], p[1], 0); printf("close_range %s, then %d\n", er(r), fcntl(p[0], F_GETFD)); r = epoll_wait(ep, o, 0, 0); printf("no room: %s\n", er(r)); puts("events done"); return 0;
}
