; user/hello.asm — the smallest user program: one line, then exit.
;
; A user program runs in ring 3 at 0x10000 and asks the kernel with int 0x80:
; rax holds the number, rdi, rsi and rdx the arguments (user/hello.doc). The
; numbers: 0 exit, 1 write, 2 read, 3 getpid, 4 ticks, 5 brk, 6 mmap, 7 sleep.
	bits 64
	org 0x10000

start:
	mov rax, 1			; write(console, buffer, length)
	mov rdi, 1			; the console
	lea rsi, [rel message]
	mov rdx, message_end - message
	int 0x80

	mov rax, 0			; exit(0)
	xor rdi, rdi
	int 0x80

message:	db "Hello from user mode (ring 3)!", 10
message_end:
