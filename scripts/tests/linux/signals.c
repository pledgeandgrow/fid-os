#define _GNU_SOURCE
#include <stdio.h>
#include <signal.h>
#include <stdlib.h>
#include <unistd.h>
#include <setjmp.h>
#include <sys/wait.h>
#include <sys/mman.h>
#include <string.h>
static volatile int hits; static volatile double keep=1.5; static sigjmp_buf jb;
static void h(int n){hits++; keep=keep*1.0;}
static void sv(int n,siginfo_t*si,void*c){ siglongjmp(jb, si->si_addr==(void*)0x10?2:1);}
int main(){
  double d=3.25; signal(SIGUSR1,h); raise(SIGUSR1); kill(getpid(),SIGUSR1); printf("usr1 hits %d d=%.2f\n",hits,d*2);
  struct sigaction a={0}; a.sa_sigaction=sv; a.sa_flags=SA_SIGINFO; sigaction(SIGSEGV,&a,0);
  int j=sigsetjmp(jb,1); if(!j){ *(volatile int*)0x10=1; } printf("segv caught %d\n",j); signal(SIGSEGV,SIG_DFL);
  int p[2]; pipe(p); pid_t c=fork(); if(!c){ close(p[0]); write(p[1],"from the child",14); _exit(5);} close(p[1]);
  char b[32]={0}; int n=read(p[0],b,31); int st; pid_t w=waitpid(c,&st,0); printf("pipe %d '%s' wait %d code %d\n",n,b,w==c,WEXITSTATUS(st));
  c=fork(); if(!c){ for(;;) pause(); } usleep(20000); kill(c,SIGTERM); waitpid(c,&st,0); printf("killed by %d\n",WTERMSIG(st));
  c=fork(); if(!c){ signal(SIGSEGV,SIG_DFL); *(volatile int*)0x20=1; _exit(0);}
  waitpid(c,&st,0); printf("segv ends it: %d\n",WTERMSIG(st));
  char*m=mmap(0,8192,PROT_READ|PROT_WRITE,MAP_PRIVATE|MAP_ANONYMOUS,-1,0); m[0]=1; printf("ro %d wx %d\n",mprotect(m,4096,PROT_READ),mprotect(m,4096,7));
  m=mmap(0,8192,PROT_READ|PROT_WRITE,MAP_PRIVATE|MAP_ANONYMOUS,-1,0); m[0]=1; m=mremap(m,8192,3*8192,MREMAP_MAYMOVE); printf("mremap keeps %d\n",m[0]);
  char*argv[]={"hello","x y",0}; c=fork(); if(!c){ execv("/bin/hello",argv); _exit(99);} waitpid(c,&st,0); printf("exec code %d\n",WEXITSTATUS(st));
  puts("signals done"); return 0; }
