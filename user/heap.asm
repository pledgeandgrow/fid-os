; user/heap.asm — what a program has of its own: the stack (a recursive
; factorial), the heap (brk), pages from mmap, and time (sleep).
;
; System calls are int 0x80: rax the number, rdi, rsi, rdx the arguments.
	bits 64
	org 0x10000

start:
	mov rdi, stack_msg
	call print_str
	mov rdi, 10
	call factorial			; 10! on the stack, by recursion
	mov rdi, rax
	call print_dec
	call newline

	mov rax, 5			; brk(0): the break
	xor rdi, rdi
	int 0x80
	cmp rax, -1
	je brk_failed
	mov r12, rax
	mov rdi, heap_msg
	mov rsi, r12
	call strcpy			; the heap holds it now
	mov rdi, r12
	call print_str
	mov rax, 5			; brk(4096): a page more
	mov rdi, 4096
	int 0x80
	mov r13, rax

	mov rdi, brk_msg
	call print_str
	mov rdi, r12
	call print_hex
	mov rdi, arrow
	call print_str
	mov rdi, r13
	call print_hex
	call newline
	jmp after_brk

brk_failed:
	mov rdi, brk_denied_msg
	call print_str
after_brk:
	mov rax, 6			; mmap(8192): two pages
	mov rdi, 8192
	int 0x80
	cmp rax, -1
	je mmap_failed
	mov r14, rax
	mov rax, 0x4142434445464748
	mov [r14 + 8184], rax		; the last word of the last page
	mov rdi, mmap_msg
	call print_str
	mov rdi, r14
	call print_hex
	mov rdi, holds
	call print_str
	mov rdi, [r14 + 8184]
	call print_hex
	call newline

mmap_failed:
	mov rax, 4			; ticks()
	int 0x80
	mov r12, rax
	mov rdi, sleep_msg
	call print_str
	mov rdi, r12
	call print_dec
	mov rdi, sleep_mid
	call print_str
	mov rax, 7			; sleep(2)
	mov rdi, 2
	int 0x80
	mov rax, 4
	int 0x80
	mov r13, rax
	mov rdi, r13
	call print_dec
	mov rdi, sleep_mid2
	call print_str
	sub r13, r12
	mov rdi, r13
	call print_dec
	mov rdi, sleep_end
	call print_str

	mov rax, 0			; exit(0)
	xor rdi, rdi
	int 0x80

; factorial(rdi) -> rax
factorial:
	cmp rdi, 1
	jbe fact_base
	push rdi
	dec rdi
	call factorial
	pop rdi
	imul rax, rdi
	ret
fact_base:
	mov rax, 1
	ret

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
.loop:
	xor rdx, rdx
	div rcx
	add dl, '0'
	dec rsi
	mov [rsi], dl
	test rax, rax
	jnz .loop
	mov rax, 1
	mov rdi, 1
	mov rdx, numbuf + 31
	sub rdx, rsi
	int 0x80
	ret

; print_hex(rdi): 0x and the hex digits without leading zeros
print_hex:
	lea rsi, [rel numbuf + 31]
	mov byte [rsi], 0
	mov rax, rdi
	mov rcx, 16
.loop:
	xor rdx, rdx
	div rcx
	add dl, '0'
	cmp dl, '9'
	jbe .digit
	add dl, 'a' - '0' - 10
.digit:
	dec rsi
	mov [rsi], dl
	test rax, rax
	jnz .loop
	dec rsi
	mov byte [rsi], 'x'
	dec rsi
	mov byte [rsi], '0'
	mov rax, 1
	mov rdi, 1
	mov rdx, numbuf + 31
	sub rdx, rsi
	int 0x80
	ret

newline:
	mov rdi, nl
	jmp print_str

; strcpy(rdi = from, rsi = to)
strcpy:
	mov al, [rdi]
	mov [rsi], al
	inc rdi
	inc rsi
	test al, al
	jnz strcpy
	ret

stack_msg:	db "stack: 10! by recursion is ", 0
heap_msg:	db "heap: this line lives in memory brk gave", 10, 0
brk_msg:		db "brk: ", 0
brk_denied_msg:	db "brk: denied (no memory capability)", 10, 0
arrow:		db " -> ", 0
mmap_msg:		db "mmap: 8192 bytes at ", 0
holds:		db ", last word ", 0
sleep_msg:	db "ticks: ", 0
sleep_mid:	db "; sleep(2) ends at ", 0
sleep_mid2:	db"; it took ", 0
sleep_end:	db " ticks", 10, 0
nl:			db 10, 0
numbuf:		times 32 db 0
