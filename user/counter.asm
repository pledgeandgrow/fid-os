; user/counter.asm — a program that takes its time: its number and a count
; every 500 ticks, twelve times. Two of them beside the shell (`spawn 11`,
; then `spawn 11` again) show programs taking turns: the kernel's timer
; moves from one to the other and the lines interleave.
;
; getpid() gives the kernel's number for the program (jobs lists it).
	bits 64
	org 0x10000

start:
	mov rax, 3			; getpid()
	int 0x80
	mov r12, rax			; the number
	xor r13, r13			; the count so far

loop:
	mov rdi, line0
	call print_str
	mov rdi, r12
	call print_dec
	mov rdi, line1
	call print_str
	mov rdi, r13
	call print_dec
	mov rdi, nl
	call print_str

	mov rax, 7			; sleep(500)
	mov rdi, 500
	int 0x80

	inc r13
	cmp r13, 12
	jb loop

	mov rax, 0			; exit(0)
	xor rdi, rdi
	int 0x80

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

; print_dec(rdi): unsigned, in decimal
print_dec:
	lea rsi, [rel numbuf + 31]
	mov byte [rsi], 0
	mov rax, rdi
	mov rcx, 10
.digit:
	xor rdx, rdx
	div rcx
	add dl, '0'
	dec rsi
	mov [rsi], dl
	test rax, rax
	jnz .digit
	mov rdi, rsi
	xor rdx, rdx
.len:
	cmp byte [rdi + rdx], 0
	je print_str.done
	inc rdx
	jmp .len

line0:		db "counter ", 0
line1:		db ": ", 0
nl:			db 10, 0
numbuf:		times 32 db 0
