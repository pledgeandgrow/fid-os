; user/spin.asm — a program that does not exit: a dot every two ticks.
;
; The shell is waiting for it, so nothing the user types reaches the shell;
; Esc is the way out. The kernel takes that key from the timer interrupt and
; ends the program (user.fd), which is reported as the exit code -2.
	bits 64
	org 0x10000

start:
	mov rdi, intro
	call print_str
	xor r12, r12			; the tick of the last dot

loop:
	mov rax, 4			; ticks()
	int 0x80
	mov rbx, rax
	sub rbx, r12
	cmp rbx, 2
	jb loop
	mov r12, rax
	mov rdi, dot
	call print_str
	jmp loop

; print_str(rdi): a NUL-ended string
print_str:
	xor rdx, rdx
.len:
	cmp byte [rdi + rdx], 0
	je .done
	inc rdx
	jmp .len
.done:
	mov rsi, rdi
	mov rax, 1
	mov rdi, 1
	int 0x80
	ret

intro:		db "spin: a dot every two ticks, until Esc", 10, 0
dot:		db ".", 0
