; user/crash.asm — writes into the kernel's memory. Ring 3 may not: the
; processor raises a page fault, and the kernel ends the program and goes on.
	bits 64
	org 0x10000

start:
	mov rax, 1			; say what is about to happen
	mov rdi, 1
	lea rsi, [rel message]
	mov rdx, message_end - message
	int 0x80

	mov rax, 0x300000		; the kernel's heap
	mov qword [rax], 1		; not reached past this

	mov rax, 1			; never printed
	mov rdi, 1
	lea rsi, [rel reached]
	mov rdx, reached_end - reached
	int 0x80
	jmp start

message:	db "crash: writing into the kernel's memory at 0x300000...", 10
message_end:
reached:	db "crash: the write went through! (it must not)", 10
reached_end:
