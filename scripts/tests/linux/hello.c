#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#include <time.h>
#include <sys/utsname.h>
int main(int argc,char**argv){
  struct utsname u; uname(&u);
  printf("hello from %s %s %s, pid %d\n",u.sysname,u.release,u.machine,getpid());
  for(int i=0;i<argc;i++) printf("arg %d: %s\n",i,argv[i]);
  printf("PATH=%s\n",getenv("PATH"));
  char*p=malloc(3000000); memset(p,7,3000000); long s=0; for(int i=0;i<3000000;i+=1000)s+=p[i];
  printf("malloc sum %ld, float %.3f\n",s,22.0/7); free(p);
  FILE*f=fopen("/tmp/a.txt","w"); if(f){fprintf(f,"written %d\n",42);fclose(f);} f=fopen("/tmp/a.txt","r"); char b[64]="";
  if(f){fgets(b,64,f);fclose(f);} printf("file: %s",b);
  struct timespec t={0,20000000}; int r=nanosleep(&t,0); printf("slept %d\n",r);
  return 7;
}
