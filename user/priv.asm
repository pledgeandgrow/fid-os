; user/priv.asm — executes cli, which only ring 0 may. The processor raises a
; general protection fault, and the kernel ends the program and goes on with
; its interrupts as they were.
	bits 64
	org 0x10000

start:
	mov rax, 1			; say what is about to happen
	mov rdi, 1
	lea rsi, [rel message]
	mov rdx, message_end - message
	int 0x80

	cli					; not reached past this

	mov rax, 1			; never printed
	mov rdi, 1
	lea rsi, [rel reached]
	mov rdx, reached_end - reached
	int 0x80
	jmp start

message:	db "priv: executing cli, which ring 3 may not...", 10
message_end:
reached:	db "priv: the interrupts were masked! (they must not be)", 10
reached_end:
