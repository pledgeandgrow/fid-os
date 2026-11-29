; user/forktest.asm — a program beside the shell makes a copy of itself
; (fork), the copy goes on from the same place with memory of its own, and
; the first waits for it and learns how it ended (wait).
;
; System calls are int 0x80: rax the number, rdi, rsi, rdx the arguments:
; 0 exit, 1 write, 3 getpid, 7 sleep, 13 fork, 15 wait.
; `spawn 14` runs it; `run 14` has no fork to give (one address space).
	bits 64
	org 0x10000

start:
	mov rax, 3				; getpid()
	int 0x80
	mov r12, rax
	mov rax, 13				; fork()
	int 0x80
	cmp rax, -1
	je .nofork
	test rax, rax
	jz .child

	; The parent: its number, the copy's, then a wait for it
	mov r13, rax
	mov rdi, parent0
	call print_str
	mov rdi, r12
	call print_dec
	mov rdi, parent1
	call print_str
	mov rdi, r13
	call print_dec
	mov rdi, nl
	call print_str
	mov rax, 15				; wait(child)
	mov rdi, r13
	int 0x80
	mov r14, rax				; kept: printing uses rax
	mov rdi, waited
	call print_str
	mov rdi, r14
	call print_dec
	mov rdi, marker_msg
	call print_str
	mov rdi, [rel marker]
	call print_dec
	mov rdi, nl
	call print_str
	mov rax, 0				; exit(0)
	xor rdi, rdi
	int 0x80

.child:
	; The copy: its own number, a write of its own (the parent's marker
	; stays 0: the memory is a copy), a moment, then its end
	mov rdi, child0
	call print_str
	mov rax, 3
	int 0x80
	mov rdi, rax
	call print_dec
	mov rdi, nl
	call print_str
	mov rax, 1
	mov [rel marker], rax
	mov rax, 7				; sleep(30)
	mov rdi, 30
	int 0x80
	mov rax, 0				; exit(42)
	mov rdi, 42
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

parent0:	db "forktest: I am ", 0
parent1:	db "; my copy is ", 0
waited:		db "; my copy ended with ", 0
marker_msg:	db"; my own marker is still ", 0
child0:		db "forktest: the copy, number ", 0
nofork:		db "forktest: no copy was made (run it beside the shell: spawn 14)", 10, 0
nl:			db 10, 0
numbuf:		times 32 db 0
align 8
marker:		dq 0
