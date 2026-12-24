// TCP and UDP over IPv4 between two programs of the machine: a line each.
// inet [megabytes]: how much goes through each way (2)
#define _GNU_SOURCE
#include <arpa/inet.h>
#include <errno.h>
#include <fcntl.h>
#include <netinet/tcp.h>
#include <poll.h>
#include <pthread.h>
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/epoll.h>
#include <sys/socket.h>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>
static const char *er(long r) { return r < 0 ? strerrorname_np(errno) : "ok"; }
static long now() { struct timespec t; clock_gettime(CLOCK_MONOTONIC, &t); return t.tv_sec * 1000 + t.tv_nsec / 1000000; }
static struct sockaddr_in at(int port) { struct sockaddr_in a = {AF_INET, htons(port)}; a.sin_addr.s_addr = htonl(INADDR_LOOPBACK); return a; }
static int portof(int s) { struct sockaddr_in a; socklen_t l = sizeof a; getsockname(s, (void *)&a, &l); return ntohs(a.sin_port); }
static long much; static unsigned char pat(long i) { return i * 13 + (i >> 11); }
static void *pump(void *x) { int s = (long)x; static __thread unsigned char b[30000]; long i = 0; while (i < much) { long n = sizeof b; if (n > much - i) n = much - i; for (long j = 0; j < n; j++) b[j] = pat(i + j); long r = send(s, b, n, 0); if (r <= 0) { printf("send: %s\n", er(r)); break; } i += r; } shutdown(s, SHUT_WR); return 0; }
static long drain(int s) { static unsigned char b[50000]; long i = 0, r, bad = 0; while ((r = recv(s, b, sizeof b, 0)) > 0) { for (long j = 0; j < r; j++) bad += b[j] != pat(i + j); i += r; } if (r < 0) printf("recv: %s\n", er(r)); return bad ? -bad : i; }
int main(int c, char **v) {
  much = (c > 1 ? atol(v[1]) : 2) << 20; signal(SIGPIPE, SIG_IGN); setvbuf(stdout, 0, _IOLBF, 0);
  int s = socket(AF_INET, SOCK_STREAM, 0), one = 1, n; long r; char b[3000]; struct sockaddr_in a = at(0), f; socklen_t l; pthread_t t; pid_t k;
  setsockopt(s, SOL_SOCKET, SO_REUSEADDR, &one, 4); r = bind(s, (void *)&a, sizeof a); printf("bind %s\n", er(r)); r = listen(s, 16); printf("listen %s\n", er(r)); a = at(portof(s)); printf("a port of its own: %d\n", portof(s) > 1023);
  int u = socket(AF_INET, SOCK_STREAM, 0); r = bind(u, (void *)&a, sizeof a); printf("taken: %s\n", er(r)); close(u);
  if (!(k = fork())) { close(s); int x = socket(AF_INET, SOCK_STREAM, 0); connect(x, (void *)&a, sizeof a); pthread_create(&t, 0, pump, (void *)(long)x); r = drain(x); pthread_join(t, 0); _exit(r == much ? 0 : 1); }
  l = sizeof f; int g = accept(s, (void *)&f, &l); printf("accept %s from %s\n", er(g), inet_ntoa(f.sin_addr)); l = sizeof f; getpeername(g, (void *)&f, &l); printf("peer %s\n", inet_ntoa(f.sin_addr)); setsockopt(g, IPPROTO_TCP, TCP_NODELAY, &one, 4);
  long t0 = now(); pthread_create(&t, 0, pump, (void *)(long)g); r = drain(g); pthread_join(t, 0); int st; waitpid(k, &st, 0); printf("both ways at once: %s, child %d\n", r == much ? "right" : "wrong", WEXITSTATUS(st)); fprintf(stderr, "(%ld ms for %ld MB each way)\n", now() - t0, much >> 20); close(g);
  // refused, and told late
  int port = portof(s); close(s); a = at(port); s = socket(AF_INET, SOCK_STREAM, 0); r = connect(s, (void *)&a, sizeof a); printf("nobody there: %s\n", er(r)); close(s);
  s = socket(AF_INET, SOCK_STREAM, 0); a = at(0); bind(s, (void *)&a, sizeof a); listen(s, 4); a = at(portof(s)); int x = socket(AF_INET, SOCK_STREAM | SOCK_NONBLOCK, 0); r = connect(x, (void *)&a, sizeof a); printf("in progress: %d\n", r == 0 || errno == EINPROGRESS); struct pollfd p = {x, POLLOUT, 0}; n = poll(&p, 1, 3000); l = 4; getsockopt(x, SOL_SOCKET, SO_ERROR, &one, &l); printf("open: %d %x error %d\n", n, p.revents, one);
  r = recv(x, b, 9, 0); printf("nothing yet: %s\n", er(r)); g = accept(s, 0, 0); write(g, "abcdef", 6); p.events = POLLIN; poll(&p, 1, 3000); r = recv(x, b, 4, MSG_PEEK); printf("peek %ld %.4s\n", r, b); r = recv(x, b, 99, 0); printf("read %ld %.6s\n", r, b);
  // filled until it takes no more, then drained: told that there is room again
  memset(b, 'q', sizeof b); long in = 0; int ep = epoll_create1(0); struct epoll_event e = {.events = EPOLLOUT | EPOLLET}, o; epoll_ctl(ep, EPOLL_CTL_ADD, x, &e); epoll_wait(ep, &o, 1, 0); while ((r = send(x, b, sizeof b, 0)) > 0) in += r; printf("full: %s\n", er(r)); long outn = 0; static char big[100000]; while (outn < in) { r = read(g, big, sizeof big); if (r <= 0) break; outn += r; } printf("all came: %d\n", outn == in); n = epoll_wait(ep, &o, 1, 3000); printf("room again: %d %d\n", n, (o.events & EPOLLOUT) != 0);
  close(g); p.events = POLLIN | POLLRDHUP; n = poll(&p, 1, 3000); r = read(x, b, 9); printf("closed: %d %d, read %ld\n", n, (p.revents & POLLRDHUP) != 0, r); close(x);
  // closed with bytes not read: the other end is told so
  x = socket(AF_INET, SOCK_STREAM, 0); connect(x, (void *)&a, sizeof a); g = accept(s, 0, 0); write(x, "unread", 6); struct pollfd pg = {g, POLLIN, 0}; poll(&pg, 1, 3000); close(g); usleep(50000); r = read(x, b, 9); printf("reset: %s\n", er(r)); close(x); close(s);
  // datagrams
  int d1 = socket(AF_INET, SOCK_DGRAM, 0), d2 = socket(AF_INET, SOCK_DGRAM, 0); struct sockaddr_in a1 = at(0), a2 = at(0); bind(d1, (void *)&a1, sizeof a1); bind(d2, (void *)&a2, sizeof a2); a1 = at(portof(d1)); a2 = at(portof(d2));
  r = sendto(d1, "datagram", 8, 0, (void *)&a2, sizeof a2); printf("sendto %ld\n", r); l = sizeof f; r = recvfrom(d2, b, 4, MSG_TRUNC, (void *)&f, &l); printf("came %ld from its port %d\n", r, f.sin_port == a1.sin_port); r = recv(d2, b, 9, MSG_DONTWAIT); printf("none: %s\n", er(r));
  connect(d2, (void *)&a1, sizeof a1); r = send(d2, "back", 4, 0); r = recv(d1, b, 9, 0); printf("connected %ld\n", r); struct mmsghdr mm[2] = {0}; struct iovec iv[2] = {{"m1", 2}, {"m22", 3}}; for (int i = 0; i < 2; i++) mm[i].msg_hdr.msg_iov = &iv[i], mm[i].msg_hdr.msg_iovlen = 1; r = sendmmsg(d2, mm, 2, 0); printf("two sent %ld %u %u\n", r, mm[0].msg_len, mm[1].msg_len); r = recv(d1, b, 99, 0); printf("they came %ld", r); r = recv(d1, b, 99, 0); printf(" %ld\n", r); close(d1); close(d2);
  // many at once
  s = socket(AF_INET, SOCK_STREAM, 0); a = at(0); bind(s, (void *)&a, sizeof a); listen(s, 40); a = at(portof(s)); int many[30], ok = 0; for (int i = 0; i < 30; i++) { many[i] = socket(AF_INET, SOCK_STREAM, 0); ok += !connect(many[i], (void *)&a, sizeof a); b[0] = i; write(many[i], b, 1); } int ac[30], sum = 0; for (int i = 0; i < 30; i++) { ac[i] = accept(s, 0, 0); read(ac[i], b, 1); sum += b[0]; } printf("thirty: %d, sum %d\n", ok, sum); for (int i = 0; i < 30; i++) close(many[i]), close(ac[i]);
  ok = 0; for (int i = 0; i < 200; i++) { x = socket(AF_INET, SOCK_STREAM, 0); r = connect(x, (void *)&a, sizeof a); g = accept(s, 0, 0); ok += r == 0 && write(x, "k", 1) == 1 && read(g, b, 1) == 1; close(x); close(g); } printf("two hundred in turn: %d\n", ok); close(s);
  s = socket(AF_INET6, SOCK_STREAM, 0); if (s >= 0) close(s); puts("inet done"); return 0;
}
