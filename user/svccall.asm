; user/svccall.asm — a program makes the calls that belong to a service that
; is a program (the numbers from 24: kernel/user.fd, services/svc.fd) and
; reads a port. None of that is open to a program: every call is to answer
; -1, and the port read is a fault — the processor refuses it, the kernel
; ends the program and goes on.
;
; Run it in the foreground (`run svccall`) or beside the shell (`spawn
; SVCCALL.BIN`, `spawn 19`).
	bits 64
	org 0x10000

FIRST	equ 24				; the first of a service's numbers
LAST	equ 64				; one past the last tried
TRIED	equ LAST - FIRST

start:
	mov rax, 1			; write(console, buffer, length)
	mov rdi, 1
	lea rsi, [rel message]
	mov rdx, message_end - message
	int 0x80

	; The calls, one after the other, each with a buffer of this program's
	; own: each is to answer -1
	mov r12, FIRST
	xor r13, r13			; how many answered -1
.next:
	cmp r12, LAST
	jae .done
	mov rax, r12
	lea rdi, [rel own]
	mov rsi, own_end - own
	xor rdx, rdx
	int 0x80
	cmp rax, -1
	jne .opened
	inc r13
.opened:
	inc r12
	jmp .next

.done:
	; The count, in decimal, written from the end of its room
	lea rdi, [rel count_end]
	mov rax, r13
	mov rsi, 10
.digits:
	xor rdx, rdx
	div rsi
	add dl, '0'
	dec rdi
	mov [rdi], dl
	test rax, rax
	jnz .digits
	mov r14, count_end
	sub r14, rdi			; how many digits
	mov rax, 1			; write(console, the digits, how many)
	mov rsi, rdi
	mov rdi, 1
	mov rdx, r14
	int 0x80

	mov rax, 1
	mov rdi, 1
	lea rsi, [rel after]
	mov rdx, after_end - after
	int 0x80

	; A port, as a service with a device reads one (in al, dx): not reached
	; past this
	mov dx, 0x80
	in al, dx

	mov rax, 1			; only if the read did not fault
	mov rdi, 1
	lea rsi, [rel reached]
	mov rdx, reached_end - reached
	int 0x80
	mov rax, 0			; exit(1)
	mov rdi, 1
	int 0x80

message:	db "svccall: a program's calls at a service's numbers: "
message_end:
count:		db "      "			; room for the count's digits
count_end:
after:		db " of 40 answered -1", 10
		db "svccall: reading a port, which a program may not...", 10
after_end:
reached:	db "svccall: it read a port! (it must not)", 10
reached_end:
own:		db "a program's own", 10
own_end:
