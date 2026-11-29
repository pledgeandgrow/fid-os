; user/exectest.asm — a program beside the shell puts another program in
; its place from a file (exec): its number stays, its memory becomes the
; new program's. HELLO.BIN of the test disk (scripts/mkdisk.sh) is the one.
;
; `spawn 15` runs it, with that disk on the machine.
	bits 64
	org 0x10000

start:
	mov rax, 13				; fork()
	int 0x80
	cmp rax, -1
	je .nofork
	test rax, rax
	jz .child

	; The parent waits for the copy, which will have become the other program
	mov r13, rax
	mov rdi, parent0
	call print_str
	mov rdi, r13
	call print_dec
	mov rdi, nl
	call print_str
	mov rax, 15				; wait(copy)
	mov rdi, r13
	int 0x80
	mov r14, rax				; kept: printing uses rax
	mov rdi, waited
	call print_str
	mov rdi, r14
	call print_dec
	mov rdi, nl
	call print_str
	mov rax, 0
	xor rdi, rdi
	int 0x80

.child:
	mov rdi, trying
	call print_str
	mov rax, 14				; exec("HELLO.BIN")
	mov rdi, program
	int 0x80
	; Here only when the file is not a program to be loaded
	mov rdi, failed
	call print_str
	mov rax, 0
	mov rdi, 3
	int 0x80

.nofork:
	mov rdi, nofork
	call print_str
	mov rax, 0
	mov rdi, 1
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

parent0:	db "exectest: my copy is ", 0
waited:		db "exectest: my copy ended with ", 0
trying:		db "exectest: the copy becomes HELLO.BIN now", 10, 0
failed:		db "exectest: exec did not take (no such file on a disk?)", 10, 0
nofork:		db "exectest: no copy was made (run it beside the shell: spawn 15)", 10, 0
program:	db "HELLO.BIN", 0
nl:			db 10, 0
numbuf:		times 32 db 0
