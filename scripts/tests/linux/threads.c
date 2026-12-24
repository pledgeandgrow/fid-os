#define _GNU_SOURCE
#include <pthread.h>
#include <stdio.h>
#include <stdlib.h>
#include <unistd.h>
#include <time.h>
#include <signal.h>
#include <sys/wait.h>
static pthread_mutex_t m=PTHREAD_MUTEX_INITIALIZER; static pthread_cond_t c=PTHREAD_COND_INITIALIZER; static long n; static int turn; static __thread int mine;
static void*add(void*a){ mine=(int)(long)a; double d=mine+0.5; for(int i=0;i<20000;i++){ pthread_mutex_lock(&m); n++; pthread_mutex_unlock(&m); d+=1; } char*p=malloc(100000); p[99999]=1; free(p); return (void*)(long)(mine*2+(d==mine+20000.5)); }
static void*ping(void*a){ int me=(int)(long)a; for(int i=0;i<100;i++){ pthread_mutex_lock(&m); while(turn!=me) pthread_cond_wait(&c,&m); turn=!me; pthread_cond_broadcast(&c); pthread_mutex_unlock(&m);} return 0; }
static void*spin(void*a){ for(;;) sched_yield(); }
int main(){ pthread_t t[40]; long ok=0; void*r; struct timespec a,b;
 for(long i=0;i<8;i++) if(pthread_create(&t[i],0,add,(void*)i)) printf("create %ld failed\n",i);
 for(long i=0;i<8;i++){ pthread_join(t[i],&r); ok+=((long)r==i*2+1);} printf("8 threads: count %ld ok %ld\n",n,ok);
 clock_gettime(CLOCK_MONOTONIC,&a); pthread_create(&t[0],0,ping,(void*)0); pthread_create(&t[1],0,ping,(void*)1); pthread_join(t[0],0); pthread_join(t[1],0); clock_gettime(CLOCK_MONOTONIC,&b);
 printf("ping-pong 200 turns done\n"); fprintf(stderr,"(%ld ms)\n",(b.tv_sec-a.tv_sec)*1000+(b.tv_nsec-a.tv_nsec)/1000000);
 int made=0; n=0; for(long i=0;i<40;i++) if(!pthread_create(&t[i],0,add,(void*)i)) made++; else break; for(int i=0;i<made;i++) pthread_join(t[i],0); printf("many: %d made, count %s\n",made,n==made*20000L?"right":"wrong");
 struct timespec w; clock_gettime(CLOCK_REALTIME,&w); w.tv_nsec+=30000000; if(w.tv_nsec>=1000000000){w.tv_sec++;w.tv_nsec-=1000000000;} pthread_mutex_lock(&m); int e=pthread_cond_timedwait(&c,&m,&w); pthread_mutex_unlock(&m); printf("timed wait %s\n",e==110?"timed out":"?");
 pid_t k=fork(); if(!k){ pthread_create(&t[0],0,spin,0); pthread_create(&t[1],0,spin,0); usleep(20000); exit(3);} int st; waitpid(k,&st,0); printf("exit with threads running: %d\n",WEXITSTATUS(st));
 pthread_create(&t[0],0,spin,0); puts("threads done"); return 0; }
