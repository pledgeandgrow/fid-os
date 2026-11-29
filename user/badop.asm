; user/badop.asm — executes ud2, an instruction no processor has. The
; processor raises an invalid-opcode fault, and the kernel ends the program
; and goes on.
	bits 64
	org 0x10000

start:
	mov rax, 1			; say what is about to happen
	mov rdi, 1
	lea rsi, [rel message]
	mov rdx, message_end - message
	int 0x80

	ud2					; not reached past this

	mov rax, 1			; never printed
	mov rdi, 1
	lea rsi, [rel reached]
	mov rdx, reached_end - reached
	int 0x80
	jmp start

message:	db "badop: executing an instruction no processor has...", 10
message_end:
reached:	db "badop: it ran! (it must not)", 10
reached_end:
