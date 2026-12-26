// Every exception a program can raise by itself, each in a program of its own: the kernel ends that one and goes on
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <sys/wait.h>
#include <unistd.h>
static void go(int k) {
  switch (k) {
  case 0: __asm__ volatile("xor %%edx,%%edx; xor %%ecx,%%ecx; mov $1,%%eax; div %%ecx" ::: "eax", "ecx", "edx"); break;
  case 1: __asm__ volatile("pushfq; orq $0x100,(%rsp); popfq; nop; nop; nop"); break;
  case 2: __asm__ volatile("int3"); break;
  case 3: __asm__ volatile("int $4"); break;
  case 4: __asm__ volatile("ud2"); break;
  case 5: __asm__ volatile("mov $0x8000000000000000,%rsp; push %rax"); break;
  case 6: __asm__ volatile("mov $0x8000000000000000,%rbp; mov (%rbp),%rax"); break;
  case 7: { unsigned short cw = 0x340; __asm__ volatile("fninit; fldcw %0; fld1; fldz; fdivrp; fwait" :: "m"(cw)); break; }
  case 8: { unsigned m = 0; __asm__ volatile("ldmxcsr %0; xorps %%xmm0,%%xmm0; xorps %%xmm1,%%xmm1; divss %%xmm1,%%xmm0" :: "m"(m)); break; }
  case 9: __asm__ volatile("pushfq; orq $0x40000,(%rsp); popfq; mov %rsp,%rax; inc %rax; mov (%rax),%rbx; pushfq; andq $~0x40000,(%rsp); popfq"); break;
  case 10: __asm__ volatile("hlt"); break;
  case 11: __asm__ volatile("int $0x20"); break;
  case 12: __asm__ volatile("int $0x81"); break;
  case 13: __asm__ volatile("mov $0x33,%ax; mov %ax,%ss"); break;
  case 14: __asm__ volatile(".byte 0xf1"); break;
  }
}
int main(int c, char **a) {
  int from = c > 1 ? atoi(a[1]) : 0, to = c > 1 ? from : 14;
  for (int k = from; k <= to; k++) {
    fflush(stdout); pid_t p = fork(); if (!p) { go(k); _exit(3); }
    int st = 0; waitpid(p, &st, 0); printf("trap %d: %s %d\n", k, WIFSIGNALED(st) ? "signal" : "exit", WIFSIGNALED(st) ? WTERMSIG(st) : WEXITSTATUS(st));
  }
  puts("traps done"); return 0;
}
