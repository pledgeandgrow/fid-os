// What the calls about sockets between programs answer, a line each; the same
// text must come out of a Linux and of this kernel
#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <poll.h>
#include <signal.h>
#include <stddef.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <sys/socket.h>
#include <sys/stat.h>
#include <sys/time.h>
#include <sys/uio.h>
#include <sys/un.h>
#include <sys/wait.h>
#include <unistd.h>
static int piped; static void onpipe(int s) { piped++; }
static const char *er(long r) { return r < 0 ? strerrorname_np(errno) : "ok"; }
static int givefd(int s, int fd, const char *t) {
  struct iovec v = {(void *)t, strlen(t)}; union { char b[CMSG_SPACE(4)]; struct cmsghdr h; } c; memset(&c, 0, sizeof c);
  struct msghdr m = {.msg_iov = &v, .msg_iovlen = 1, .msg_control = c.b, .msg_controllen = sizeof c.b};
  struct cmsghdr *h = CMSG_FIRSTHDR(&m); h->cmsg_level = SOL_SOCKET; h->cmsg_type = SCM_RIGHTS; h->cmsg_len = CMSG_LEN(4); memcpy(CMSG_DATA(h), &fd, 4);
  return sendmsg(s, &m, 0);
}
static int takefd(int s, char *buf, int n, int *fl) {
  struct iovec v = {buf, n}; union { char b[CMSG_SPACE(4)]; struct cmsghdr h; } c;
  struct msghdr m = {.msg_iov = &v, .msg_iovlen = 1, .msg_control = c.b, .msg_controllen = sizeof c.b};
  int r = recvmsg(s, &m, MSG_CMSG_CLOEXEC), fd = -1; if (r < 0) return -1; *fl = m.msg_flags & ~MSG_CMSG_CLOEXEC; buf[r] = 0;
  struct cmsghdr *h = CMSG_FIRSTHDR(&m); if (h && h->cmsg_type == SCM_RIGHTS) memcpy(&fd, CMSG_DATA(h), 4); return fd;
}
int main() {
  int p[2], q[2]; char b[70000]; long r; struct stat st; int n; socklen_t l;
  signal(SIGPIPE, onpipe);
  // a pair: a stream
  r = socketpair(AF_UNIX, SOCK_STREAM, 0, p); printf("pair: %s\n", er(r));
  fstat(p[0], &st); printf("is a socket: %d\n", S_ISSOCK(st.st_mode));
  write(p[0], "one", 3); write(p[0], "two", 3); ioctl(p[1], FIONREAD, &n);
  r = recv(p[1], b, 2, MSG_PEEK); printf("peek %ld %.2s\n", r, b);
  r = read(p[1], b, 100); printf("joined %ld %.6s\n", r, b);
  r = recv(p[1], b, 9, MSG_DONTWAIT); printf("empty: %s\n", er(r));
  struct iovec v[3] = {{"ab", 2}, {"", 0}, {"cdef", 4}}; r = writev(p[1], v, 3); char x[3], y[9]; struct iovec w[2] = {{x, 3}, {y, 9}}; r = readv(p[0], w, 2); printf("vectors %ld %.3s %.3s\n", r, x, y);
  shutdown(p[0], SHUT_WR); r = read(p[1], b, 9); printf("after shutdown: %ld\n", r); write(p[1], "back", 4); r = read(p[0], b, 9); printf("the other way: %ld\n", r);
  r = write(p[0], "x", 1); printf("write after shutdown: %s, signals %d\n", er(r), piped);
  close(p[1]); r = send(p[0], "x", 1, MSG_NOSIGNAL); printf("peer gone: %s, signals %d\n", er(r), piped);
  struct pollfd pf = {p[0], POLLIN | POLLOUT | POLLRDHUP, 0}; poll(&pf, 1, 0); printf("poll: %x\n", pf.revents & (POLLIN | POLLHUP | POLLRDHUP)); close(p[0]);
  // packets keep their edges
  socketpair(AF_UNIX, SOCK_SEQPACKET, 0, p); write(p[0], "first", 5); write(p[0], "second", 6);
  r = recv(p[1], b, 3, MSG_TRUNC); printf("packet cut, was %ld\n", r); r = read(p[1], b, 100); printf("next packet %ld %.6s\n", r, b); close(p[0]); r = read(p[1], b, 9); printf("end %ld\n", r); close(p[1]);
  socketpair(AF_UNIX, SOCK_DGRAM, 0, p); write(p[0], "d1", 2); write(p[0], "", 0); write(p[0], "d3", 2); r = read(p[1], b, 9); printf("datagram %ld", r); r = read(p[1], b, 9); printf(" %ld", r); r = read(p[1], b, 9); printf(" %ld\n", r); close(p[0]); close(p[1]);
  // a file handed over, used after its owner closed it; and one across a fork
  socketpair(AF_UNIX, SOCK_STREAM, 0, p); pipe(q); r = givefd(p[0], q[0], "here"); printf("gave: %ld\n", r); close(q[0]); int fl; int g = takefd(p[1], b, 99, &fl); printf("took: %s %d flags %x cloexec %d\n", b, g >= 0, fl, fcntl(g, F_GETFD)); write(q[1], "through", 7); r = read(g, b, 9); printf("through it: %ld %.7s\n", r, b); close(g); close(q[1]);
  pid_t k = fork(); if (!k) { int f = open("/tmp/handed", O_CREAT | O_RDWR | O_TRUNC, 0600); write(f, "from a child", 12); lseek(f, 5, 0); givefd(p[1], f, "f"); _exit(0); } waitpid(k, 0, 0); g = takefd(p[0], b, 99, &fl); r = read(g, b, 99); printf("child's file: %ld %.7s\n", r, b); close(g);
  // sockets that hold each other: let go at the end
  int c[2]; socketpair(AF_UNIX, SOCK_STREAM, 0, c); givefd(c[0], c[1], "a"); givefd(c[1], c[0], "b"); close(c[0]); close(c[1]);
  givefd(p[0], p[1], "s"); r = read(p[1], b, 9); printf("file not asked for: %ld\n", r); close(p[0]); close(p[1]);
  // a name
  int s = socket(AF_UNIX, SOCK_STREAM | SOCK_CLOEXEC, 0); struct sockaddr_un a = {AF_UNIX, "/tmp/sock"}; unlink(a.sun_path);
  int t = socket(AF_UNIX, SOCK_STREAM, 0); r = connect(t, (void *)&a, sizeof a); printf("nobody there: %s\n", er(r));
  r = bind(s, (void *)&a, sizeof a); printf("bind %s\n", er(r)); r = connect(t, (void *)&a, sizeof a); printf("not listening: %s\n", er(r)); r = listen(s, 5); printf("listen %s\n", er(r));
  int o = socket(AF_UNIX, SOCK_STREAM, 0); r = bind(o, (void *)&a, sizeof a); printf("taken: %s\n", er(r)); close(o);
  r = stat("/tmp/sock", &st); printf("stat %s, socket %d\n", er(r), r == 0 && S_ISSOCK(st.st_mode));
  fcntl(s, F_SETFL, O_NONBLOCK); r = accept(s, 0, 0); printf("none yet: %s\n", er(r)); fcntl(s, F_SETFL, 0);
  if (!(k = fork())) { int f = socket(AF_UNIX, SOCK_STREAM, 0); connect(f, (void *)&a, sizeof a); write(f, "hello", 5); r = read(f, b, 99); _exit(r); }
  struct sockaddr_un from; l = sizeof from; g = accept4(s, (void *)&from, &l, SOCK_CLOEXEC); printf("accepted %d, name length %d\n", g >= 0, (int)l);
  struct ucred cr; l = sizeof cr; r = getsockopt(g, SOL_SOCKET, SO_PEERCRED, &cr, &l); printf("peer is the child: %d\n", r == 0 && cr.pid == k);
  l = sizeof from; getsockname(g, (void *)&from, &l); printf("its name: %s\n", from.sun_path); r = read(g, b, 99); printf("it said %ld\n", r); write(g, "seven..", 7); int ws; waitpid(k, &ws, 0); printf("child read %d\n", WEXITSTATUS(ws)); close(g); close(t);
  unlink("/tmp/sock"); r = stat("/tmp/sock", &st); printf("unlinked: %s\n", er(r)); close(s);
  // abstract names, datagrams with a name
  int d1 = socket(AF_UNIX, SOCK_DGRAM, 0), d2 = socket(AF_UNIX, SOCK_DGRAM, 0); struct sockaddr_un n1 = {AF_UNIX}, n2 = {AF_UNIX}; memcpy(n1.sun_path, "\0fides-1", 8); memcpy(n2.sun_path, "\0fides-2", 8); l = offsetof(struct sockaddr_un, sun_path) + 8;
  bind(d1, (void *)&n1, l); bind(d2, (void *)&n2, l); r = sendto(d1, "to you", 6, 0, (void *)&n2, l); printf("sendto %s\n", er(r)); int one = 1; setsockopt(d2, SOL_SOCKET, SO_PASSCRED, &one, 4);
  l = sizeof from; r = recvfrom(d2, b, 99, 0, (void *)&from, &l); printf("from %ld @%.7s\n", r, from.sun_path + 1); close(d1); r = sendto(d2, "x", 1, 0, (void *)&n1, 10); printf("gone: %s\n", er(r)); close(d2);
  // much, through a small queue, each way at once
  socketpair(AF_UNIX, SOCK_STREAM, 0, p); if (!(k = fork())) { close(p[0]); long sum = 0; while ((r = read(p[1], b, sizeof b)) > 0) for (long i = 0; i < r; i++) sum = (sum * 31 + (unsigned char)b[i]) & 0xffffff; write(p[1], &sum, 8); _exit(0); }
  close(p[1]); long sum = 0, i = 0; for (int j = 0; j < 40; j++) { for (int m = 0; m < 50000; m++, i++) { b[m] = i * 7 + (i >> 9); sum = (sum * 31 + (unsigned char)b[m]) & 0xffffff; } r = send(p[0], b, 50000, 0); if (r != 50000) printf("short %ld\n", r); } shutdown(p[0], SHUT_WR); long got = 0; recv(p[0], &got, 8, MSG_WAITALL); printf("2 MB: %s\n", got == sum ? "right" : "wrong"); waitpid(k, 0, 0); close(p[0]);
  // times
  socketpair(AF_UNIX, SOCK_STREAM, 0, p); struct timeval tv = {0, 50000}, t0, t1; setsockopt(p[0], SOL_SOCKET, SO_RCVTIMEO, &tv, sizeof tv); gettimeofday(&t0, 0); r = read(p[0], b, 9); int e = errno; gettimeofday(&t1, 0); long ms = (t1.tv_sec - t0.tv_sec) * 1000 + (t1.tv_usec - t0.tv_usec) / 1000; fprintf(stderr, "(waited %ld ms)\n", ms); errno = e; printf("late: %s %s\n", er(r), ms >= 45 && ms < 2000 ? "in time" : "off");
  l = 4; getsockopt(p[0], SOL_SOCKET, SO_TYPE, &n, &l); printf("type %d\n", n); getsockopt(p[0], SOL_SOCKET, SO_ERROR, &n, &l); printf("error %d\n", n);
  r = connect(0, (void *)&a, sizeof a); printf("not a socket: %s\n", er(r)); r = connect(99, (void *)&a, sizeof a); printf("not open: %s\n", er(r)); r = socket(77, SOCK_STREAM, 0); printf("no such kind: %s\n", er(r));
  r = send(p[0], (void *)8, 5, 0); printf("bad address: %s\n", er(r));
  puts("sockets done"); return 0;
}
