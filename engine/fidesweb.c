// fidesweb: WebKit (WPE) behind the browser of Fides OS
//
// A program built for Linux, run in ring 3 by kernel/linux.fd. The browser
// (kernel/browser.fd, through kernel/webengine.fd) starts it, and the two have
// one piece of memory in common (/dev/fides-view): what the person does goes
// in, the page's pixels, its address and its title come out. This program can
// reach nothing else of the browser, and the kernel believes nothing it finds
// there without looking (webengine.fd).
//
// The piece of memory, as webengine.fd has it (numbers of 32 bits, low byte first):
//   0x000 the header, H_*          0x100 a record of 64 bytes for each tab, T_*
//   0x1000 what the person did: a ring of 128 events of 8 numbers
//   0x2000 each tab's address (2048) and title (1024), 4096 bytes a tab
//   0xA000 four slots of 4096: the text that goes with an event
//   0xE000 the address of the link under the pointer
//   0xF000 what was copied (16 KB)   0x13000 the list of a <select> (16 KB)
//   0x20000 three pictures of the page, the header says how large
//
// There are no headers of the library here: what is used of it is declared by
// hand below (libwpewebkit-2.0, its new platform API, 2.48 and later).
#include <linux/futex.h>
#include <fcntl.h>
#include <pthread.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <sys/stat.h>
#include <sys/syscall.h>
#include <time.h>
#include <unistd.h>

typedef void *P;
typedef unsigned long T;

P g_main_loop_new(P, int); void g_main_loop_run(P); unsigned g_idle_add(P, P); unsigned g_timeout_add(unsigned, P, P);
P g_object_new(T, const char *, ...); P g_object_ref(P); void g_object_unref(P); void g_object_set(P, const char *, ...); void g_free(P);
unsigned long g_signal_connect_data(P, const char *, P, P, P, int); int g_type_check_instance_is_a(P, T);
const void *g_bytes_get_data(P, T *); void g_bytes_unref(P); void g_error_free(P);
P wpe_display_headless_new(void); int wpe_display_connect(P, P *);
P wpe_view_get_toplevel(P); int wpe_toplevel_resize(P, int, int); void wpe_view_set_visible(P, int); void wpe_view_focus_in(P); void wpe_view_focus_out(P);
void wpe_view_event(P, P); void wpe_event_unref(P);
P wpe_event_pointer_button_new(int, P, int, uint32_t, unsigned, unsigned, double, double, unsigned);
P wpe_event_pointer_move_new(int, P, int, uint32_t, unsigned, double, double, double, double);
P wpe_event_scroll_new(P, int, uint32_t, unsigned, double, double, int, int, double, double);
P wpe_event_keyboard_new(int, P, int, uint32_t, unsigned, unsigned, unsigned);
unsigned wpe_view_compute_press_count(P, double, double, unsigned, uint32_t);
int wpe_buffer_get_width(P); int wpe_buffer_get_height(P); T wpe_buffer_shm_get_type(void); P wpe_buffer_shm_get_data(P); unsigned wpe_buffer_shm_get_stride(P); P wpe_buffer_import_to_pixels(P, P *);
T webkit_web_view_get_type(void); P webkit_web_view_get_wpe_view(P);
void webkit_web_view_load_uri(P, const char *); void webkit_web_view_go_back(P); void webkit_web_view_go_forward(P); int webkit_web_view_can_go_back(P); int webkit_web_view_can_go_forward(P);
void webkit_web_view_reload(P); void webkit_web_view_stop_loading(P); void webkit_web_view_try_close(P); void webkit_web_view_set_zoom_level(P, double);
const char *webkit_web_view_get_uri(P); const char *webkit_web_view_get_title(P); double webkit_web_view_get_estimated_load_progress(P); int webkit_web_view_get_tls_info(P, P *, unsigned *);
void webkit_web_view_execute_editing_command(P, const char *); void webkit_web_view_execute_editing_command_with_argument(P, const char *, const char *);
void webkit_web_view_evaluate_javascript(P, const char *, long, const char *, const char *, P, P, P); P webkit_web_view_evaluate_javascript_finish(P, P, P *); char *jsc_value_to_string(P);
P webkit_web_context_get_default(void); void webkit_web_context_set_cache_model(P, int);
P webkit_network_session_new_ephemeral(void); void webkit_network_session_set_itp_enabled(P, int);
P webkit_navigation_action_get_request(P); const char *webkit_uri_request_get_uri(P);
int webkit_hit_test_result_context_is_link(P); const char *webkit_hit_test_result_get_link_uri(P); void webkit_permission_request_deny(P);
P webkit_web_view_get_find_controller(P); void webkit_find_controller_search(P, const char *, unsigned, unsigned); void webkit_find_controller_search_next(P); void webkit_find_controller_search_previous(P); void webkit_find_controller_search_finish(P);
int webkit_response_policy_decision_is_mime_type_supported(P); void webkit_policy_decision_ignore(P);
unsigned webkit_option_menu_get_n_items(P); P webkit_option_menu_get_item(P, unsigned); const char *webkit_option_menu_item_get_label(P); int webkit_option_menu_item_is_group_label(P); int webkit_option_menu_item_is_enabled(P); int webkit_option_menu_item_is_selected(P); void webkit_option_menu_activate_item(P, unsigned); void webkit_option_menu_close(P);

enum { H_MAGIC, H_VERSION, H_PUT, H_TOOK, H_NEWS, H_FRAME, H_W, H_H, H_SLOT, H_READING, H_SHOWN, H_LINK, H_CLIP, H_CLIPS, H_MENU, H_MENUS, H_SIZE };
enum { T_STATE, T_PROGRESS, T_BACK, T_FORWARD, T_LOCK, T_URL, T_TITLE, T_LOADS };           // T_STATE: 0 none, 1 loading, 2 there, 3 failed, 4 its program ended
enum { E_SIZE = 1, E_LOAD, E_BACK, E_FORWARD, E_RELOAD, E_STOP, E_MOVE, E_DOWN, E_UP, E_WHEEL, E_KEY, E_SHOW, E_CLOSE, E_ZOOM, E_FIND, E_FIND_NEXT, E_FIND_END, E_COPY, E_PASTE, E_EDIT, E_QUIT, E_CHOSE };
#define TABS 8
#define FRAMES 0x20000

static volatile uint32_t *hd; static unsigned char *mem; static size_t mem_len;
static P display, session, menu; static P view[TABS]; static int shown = -1, W = 1024, H = 700, zoom[TABS]; static uint32_t taken; static double px, py; static unsigned held;
static volatile int draining;

static volatile uint32_t *rec(int t) { return (volatile uint32_t *)(mem + 0x100 + t * 64); }
static void news(void) { __sync_synchronize(); hd[H_NEWS]++; }
static uint32_t ms(void) { struct timespec t; clock_gettime(CLOCK_MONOTONIC, &t); return t.tv_sec * 1000 + t.tv_nsec / 1000000; }
static int tab_of(P v) { for (int i = 0; i < TABS; i++) if (view[i] == v) return i; return -1; }
static unsigned text(unsigned at, const char *s, unsigned max) { unsigned n = s ? strlen(s) : 0; if (n > max) { n = max; while (n && (s[n] & 0xC0) == 0x80) n--; } memcpy(mem + at, s ? s : "", n); return n; }

// ─── What comes out ──────────────────────────────────────────────────────

static void drawn(P wv, P buf, P d) {
  int t = (int)(long)d; if (t != shown) return;
  int w = wpe_buffer_get_width(buf), h = wpe_buffer_get_height(buf); unsigned st = w * 4; P b, e = 0; T n = 0;
  if (w <= 0 || h <= 0 || FRAMES + 3 * (size_t)w * h * 4 > mem_len) return;
  int own = g_type_check_instance_is_a(buf, wpe_buffer_shm_get_type());
  if (own) { b = wpe_buffer_shm_get_data(buf); st = wpe_buffer_shm_get_stride(buf); } else b = wpe_buffer_import_to_pixels(buf, &e);
  if (!b) { if (e) g_error_free(e); return; }
  const unsigned char *p = g_bytes_get_data(b, &n); if (!p || (T)st * h > n) return;
  // One of the three that is neither the last given nor the one being read
  uint32_t s = 0; while (s == hd[H_SLOT] || s == hd[H_READING]) s++;
  if (s > 2) s = 2;
  size_t row = (size_t)w * 4; unsigned char *to = mem + FRAMES + s * row * h;
  if (st == row) memcpy(to, p, row * h); else for (int y = 0; y < h; y++) memcpy(to + y * row, p + (size_t)y * st, row);
  hd[H_W] = w; hd[H_H] = h; __sync_synchronize(); hd[H_SLOT] = s; __sync_synchronize(); hd[H_FRAME]++; news();
}

static void state(P v, P what, P d) {
  int t = tab_of(v); if (t < 0) return; volatile uint32_t *r = rec(t); P cert = 0; unsigned bad = 0;
  const char *u = webkit_web_view_get_uri(v);
  r[T_URL] = text(0x2000 + t * 4096, u, 2047); r[T_TITLE] = text(0x2000 + t * 4096 + 2048, webkit_web_view_get_title(v), 1023);
  r[T_BACK] = webkit_web_view_can_go_back(v); r[T_FORWARD] = webkit_web_view_can_go_forward(v); r[T_PROGRESS] = webkit_web_view_get_estimated_load_progress(v) * 100;
  r[T_LOCK] = u && !strncmp(u, "https:", 6) ? (webkit_web_view_get_tls_info(v, &cert, &bad) && !bad ? 1 : 2) : 0; news();
}
static void load(P v, int e, P d) { int t = tab_of(v); if (t < 0) return; if (e == 0) rec(t)[T_STATE] = 1; if (e == 3) { if (rec(t)[T_STATE] == 1) rec(t)[T_STATE] = 2; rec(t)[T_LOADS]++; } state(v, 0, 0); }
static int failed(P v, int e, char *u, P err, P d) { int t = tab_of(v); if (t >= 0) rec(t)[T_STATE] = 3; news(); return 0; }
static int bad_cert(P v, char *u, P cert, unsigned why, P d) { int t = tab_of(v); if (t >= 0) { rec(t)[T_STATE] = 3; rec(t)[T_LOCK] = 2; } news(); return 0; }
static void dead(P v, int why, P d) { int t = tab_of(v); if (t >= 0) rec(t)[T_STATE] = 4; news(); }
static int no(P v, P what, P d) { return 1; }
static int deny(P v, P ask, P d) { webkit_permission_request_deny(ask); return 1; }
static void hover(P v, P hit, unsigned mods, P d) { hd[H_LINK] = webkit_hit_test_result_context_is_link(hit) ? text(0xE000, webkit_hit_test_result_get_link_uri(hit), 2047) : 0; news(); }
static int policy(P v, P dec, int type, P d) {
  if (type == 2 && !webkit_response_policy_decision_is_mime_type_supported(dec)) { webkit_policy_decision_ignore(dec); int t = tab_of(v); if (t >= 0) rec(t)[T_STATE] = 3; news(); return 1; }
  return 0;
}
static int choose(P v, P m, P rect, P d) {
  if (menu) { webkit_option_menu_close(menu); g_object_unref(menu); }
  menu = g_object_ref(m); unsigned n = webkit_option_menu_get_n_items(m), at = 0x13000, i;
  for (i = 0; i < n && at < 0x13000 + 16384 - 260; i++) {
    P it = webkit_option_menu_get_item(m, i); mem[at] = webkit_option_menu_item_is_enabled(it) | webkit_option_menu_item_is_selected(it) << 1 | webkit_option_menu_item_is_group_label(it) << 2;
    mem[at + 1] = text(at + 2, webkit_option_menu_item_get_label(it), 250); at += 2 + mem[at + 1];
  }
  hd[H_MENU] = i; __sync_synchronize(); hd[H_MENUS]++; news(); return 1;
}
static P opened(P v, P act, P d);

// ─── The tabs ─────────────────────────────────────────────────────────────

static void fit(int t) { P w = webkit_web_view_get_wpe_view(view[t]), top = w ? wpe_view_get_toplevel(w) : 0; if (top) wpe_toplevel_resize(top, W, H); }
static P make(int t) {
  if (view[t]) return view[t];
  P v = view[t] = g_object_new(webkit_web_view_get_type(), "display", display, "network-session", session, (void *)0), w = webkit_web_view_get_wpe_view(v);
  fit(t);
  g_signal_connect_data(w, "buffer-rendered", drawn, (P)(long)t, 0, 0);
  const char *n[] = {"notify::title", "notify::uri", "notify::estimated-load-progress"}; for (int i = 0; i < 3; i++) g_signal_connect_data(v, n[i], state, 0, 0, 0);
  g_signal_connect_data(v, "load-changed", load, 0, 0, 0); g_signal_connect_data(v, "load-failed", failed, 0, 0, 0); g_signal_connect_data(v, "load-failed-with-tls-errors", bad_cert, 0, 0, 0);
  g_signal_connect_data(v, "web-process-terminated", dead, 0, 0, 0); g_signal_connect_data(v, "mouse-target-changed", hover, 0, 0, 0); g_signal_connect_data(v, "context-menu", no, 0, 0, 0);
  g_signal_connect_data(v, "permission-request", deny, 0, 0, 0); g_signal_connect_data(v, "decide-policy", policy, 0, 0, 0); g_signal_connect_data(v, "show-option-menu", choose, 0, 0, 0); g_signal_connect_data(v, "create", opened, 0, 0, 0);
  if (zoom[t]) webkit_web_view_set_zoom_level(v, zoom[t] / 100.0);
  memset((void *)rec(t), 0, 64); rec(t)[T_STATE] = 1; return v;
}
// A page that asks for a window of its own is shown where it was asked (the
// browser of Fides opens tabs itself)
static P opened(P v, P act, P d) { const char *u = webkit_uri_request_get_uri(webkit_navigation_action_get_request(act)); if (u && *u) webkit_web_view_load_uri(v, u); return 0; }
static void show(int t) {
  if (t == shown) return;
  for (int i = 0; i < TABS; i++) if (view[i] && i != t) { P w = webkit_web_view_get_wpe_view(view[i]); wpe_view_focus_out(w); wpe_view_set_visible(w, 0); }
  shown = t; hd[H_SHOWN] = t; hd[H_LINK] = 0; if (t < 0 || !view[t]) return;
  P w = webkit_web_view_get_wpe_view(view[t]); fit(t); wpe_view_set_visible(w, 1); wpe_view_focus_in(w); state(view[t], 0, 0);
}
static void end(int t) { if (!view[t]) return; P v = view[t]; view[t] = 0; if (shown == t) shown = -1; memset((void *)rec(t), 0, 64); zoom[t] = 0; webkit_web_view_try_close(v); g_object_unref(v); news(); }

static void copied(P v, P r, P d) {
  P e = 0, val = webkit_web_view_evaluate_javascript_finish(v, r, &e); if (!val) { if (e) g_error_free(e); return; }
  char *s = jsc_value_to_string(val); hd[H_CLIP] = text(0xF000, s, 16383); __sync_synchronize(); hd[H_CLIPS]++; news(); g_free(s); g_object_unref(val);
}

// A key: the PC's code (0x1xx: one of the extended ones), and the letter the
// layout of Fides OS makes of it
static unsigned keyval(unsigned sc, unsigned ch) {
  static const struct { unsigned sc, val; } k[] = {{1, 0xff1b}, {14, 0xff08}, {15, 0xff09}, {28, 0xff0d}, {0x11C, 0xff8d}, {0x148, 0xff52}, {0x150, 0xff54}, {0x14B, 0xff51}, {0x14D, 0xff53}, {0x147, 0xff50}, {0x14F, 0xff57}, {0x149, 0xff55}, {0x151, 0xff56}, {0x152, 0xff63}, {0x153, 0xffff}, {87, 0xffc8}, {88, 0xffc9}};
  for (unsigned i = 0; i < sizeof k / sizeof *k; i++) if (k[i].sc == sc) return k[i].val;
  if (sc >= 59 && sc <= 68) return 0xffbe + sc - 59;
  return ch < 256 ? ch : 0x01000000 | ch;
}
static unsigned keycode(unsigned sc) {
  static const unsigned short x[][2] = {{0x11C, 96}, {0x148, 103}, {0x150, 108}, {0x14B, 105}, {0x14D, 106}, {0x147, 102}, {0x14F, 107}, {0x149, 104}, {0x151, 109}, {0x152, 110}, {0x153, 111}};
  for (unsigned i = 0; i < sizeof x / sizeof *x; i++) if (x[i][0] == sc) return x[i][1] + 8;
  return (sc & 0x7F) + 8;
}

// ─── What the person did ─────────────────────────────────────────────────

static void one(const uint32_t *e) {
  static char buf[4097]; int a = e[1], b = e[2], c = e[3]; unsigned n = e[5] > 4096 ? 4096 : e[5]; memcpy(buf, mem + 0xA000 + (e[4] & 3) * 4096, n); buf[n] = 0;
  P v = shown >= 0 ? view[shown] : 0, w = v ? webkit_web_view_get_wpe_view(v) : 0, ev = 0; unsigned mods = e[6], btn[] = {0, 256, 512, 1024};
  switch (e[0]) {
  case E_SIZE: if (a > 0 && b > 0 && FRAMES + 3 * (size_t)a * b * 4 <= mem_len) { W = a; H = b; if (shown >= 0 && view[shown]) fit(shown); } break;
  case E_LOAD: if (a >= 0 && a < TABS) { if (b) end(a); P x = make(a); show(a); rec(a)[T_STATE] = 1; webkit_web_view_load_uri(x, buf); } break;
  case E_SHOW: if (a >= -1 && a < TABS) show(a); break;
  case E_CLOSE: if (a >= 0 && a < TABS) end(a); break;
  case E_QUIT: _exit(0);
  case E_CHOSE: if (menu) { if (a >= 0) webkit_option_menu_activate_item(menu, a); webkit_option_menu_close(menu); g_object_unref(menu); menu = 0; } break;
  }
  if (!v) return;
  switch (e[0]) {
  case E_BACK: webkit_web_view_go_back(v); break;
  case E_FORWARD: webkit_web_view_go_forward(v); break;
  case E_RELOAD: webkit_web_view_reload(v); break;
  case E_STOP: webkit_web_view_stop_loading(v); break;
  case E_ZOOM: zoom[shown] = a; webkit_web_view_set_zoom_level(v, a / 100.0); break;
  case E_MOVE: ev = wpe_event_pointer_move_new(3, w, 0, ms(), mods | held, a, b, a - px, b - py); px = a; py = b; break;
  case E_DOWN: held |= btn[c & 3]; ev = wpe_event_pointer_button_new(1, w, 0, ms(), mods | held, c, a, b, wpe_view_compute_press_count(w, a, b, c, ms())); break;
  case E_UP: ev = wpe_event_pointer_button_new(2, w, 0, ms(), mods | held, c, a, b, 0); held &= ~btn[c & 3]; break;
  case E_WHEEL: ev = wpe_event_scroll_new(w, 0, ms(), mods, 0, c, 0, 0, a, b); break;
  case E_KEY: { unsigned kv = keyval(a, b), kc = keycode(a); if (!kv) break; P k = wpe_event_keyboard_new(7, w, 2, ms(), mods, kc, kv); wpe_view_event(w, k); wpe_event_unref(k); ev = wpe_event_keyboard_new(8, w, 2, ms(), mods, kc, kv); break; }
  case E_FIND: webkit_find_controller_search(webkit_web_view_get_find_controller(v), buf, 1 | 16, 1000); break;
  case E_FIND_NEXT: if (a) webkit_find_controller_search_previous(webkit_web_view_get_find_controller(v)); else webkit_find_controller_search_next(webkit_web_view_get_find_controller(v)); break;
  case E_FIND_END: webkit_find_controller_search_finish(webkit_web_view_get_find_controller(v)); break;
  case E_PASTE: webkit_web_view_execute_editing_command_with_argument(v, "InsertText", buf); break;
  case E_EDIT: webkit_web_view_execute_editing_command(v, a == 0 ? "SelectAll" : a == 1 ? "Undo" : a == 2 ? "Redo" : "Delete"); break;
  case E_COPY: webkit_web_view_evaluate_javascript(v, "(()=>{const a=document.activeElement;return a&&a.value!=null&&a.selectionStart!=null&&a.type!='password'?a.value.substring(a.selectionStart,a.selectionEnd):String(getSelection())})()", -1, "fides", 0, 0, copied, 0); break;
  }
  if (ev) { wpe_view_event(w, ev); wpe_event_unref(ev); }
}

static int drain(P d) {
  draining = 0; __sync_synchronize();
  while (taken != hd[H_PUT]) { uint32_t e[8]; memcpy(e, mem + 0x1000 + (taken & 127) * 32, 32); one(e); taken++; __sync_synchronize(); hd[H_TOOK] = taken; }
  return 0;
}
static void *listen(void *x) {
  for (;;) {
    uint32_t p = hd[H_PUT];
    if (p != hd[H_TOOK] && __sync_bool_compare_and_swap(&draining, 0, 1)) g_idle_add(drain, 0);
    syscall(SYS_futex, &hd[H_PUT], FUTEX_WAIT, p, 0, 0, 0);
  }
}

int main(int argc, char **argv) {
  const char *f = getenv("FIDESWEB_VIEW"); int fd = open(f ? f : "/dev/fides-view", O_RDWR | O_CLOEXEC); struct stat s; P e = 0, loop; pthread_t th;
  if (fd < 0 || fstat(fd, &s) || s.st_size < FRAMES) { fprintf(stderr, "fidesweb: only the browser of Fides OS starts this program\n"); return 1; }
  mem_len = s.st_size; mem = mmap(0, mem_len, PROT_READ | PROT_WRITE, MAP_SHARED, fd, 0); close(fd); if (mem == MAP_FAILED) { perror("fidesweb"); return 1; } hd = (void *)mem;
  display = wpe_display_headless_new(); if (!wpe_display_connect(display, &e)) { fprintf(stderr, "fidesweb: no display\n"); return 1; }
  // Two pages back are kept whole, and no program of a site that was left is
  // kept for later: six sites one after the other were six programs of forty
  // threads each, and the seventh could not be started (December 26, 2026)
  webkit_web_context_set_cache_model(webkit_web_context_get_default(), 2);
  session = webkit_network_session_new_ephemeral(); webkit_network_session_set_itp_enabled(session, 1);
  loop = g_main_loop_new(0, 0); hd[H_SLOT] = hd[H_READING] = 3; hd[H_SHOWN] = -1; hd[H_VERSION] = 1; taken = hd[H_TOOK]; __sync_synchronize(); hd[H_MAGIC] = 0x42455746; news();
  pthread_create(&th, 0, listen, 0); g_main_loop_run(loop); return 0;
}
