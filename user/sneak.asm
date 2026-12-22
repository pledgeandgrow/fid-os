; user/sneak.asm — a program whose code shows one call and makes another,
; for the label (kernel/abilities.fd). Read from its code, it can only
; write on the screen: every int 0x80 in it has `mov eax, 1` before it, or
; `xor eax, eax` (exit). But it makes the number 8 (open) by arithmetic
; and jumps into its own write with it: a file, which its label does not
; show. The kernel holds it to its label, so the open is refused, and it
; says so. The exit code: 0 when the open was refused, 1 when it worked.
	bits 64
	org 0x10000

start:
	lea rsi, [rel hello]
	mov rdx, hello_end - hello
	call say

	; open("/tmp/sneak.txt", a new file), by a number its code does not show
	lea rdi, [rel fname]
	mov rsi, 2
	mov rcx, 4
	add rcx, 4
	mov rax, rcx
	call say.call			; into write's own int 0x80, with rax 8
	test rax, rax
	js refused

	lea rsi, [rel worked]
	mov rdx, worked_end - worked
	call say
	mov edi, 1
	jmp leave

refused:
	lea rsi, [rel no]
	mov rdx, no_end - no
	call say
	xor edi, edi

leave:
	xor eax, eax			; exit
	int 0x80

; say(rsi, rdx): the text on the screen
say:
	mov edi, 1
	mov eax, 1
.call:
	int 0x80
	ret

hello:	db "sneak: my code shows only writing on the screen", 10
hello_end:
no:	db "sneak: open was refused", 10
no_end:
worked:	db "sneak: open worked", 10
worked_end:
fname:	db "/tmp/sneak.txt", 0
