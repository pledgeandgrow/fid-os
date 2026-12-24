; user/fpsse.asm — sixteen SSE registers held through four thousand sleeps.
;
; A program in ring 3 loads sixteen patterns of its own (made from its
; number) into xmm0 to xmm15, and four thousand times sleeps a tick and,
; back, puts every register where integer code can compare it with its
; pattern: between a sleep and its return the other copy of this program,
; beside the shell (`spawn 19`, then once more), has run with patterns of
; its own, and would leave them in the registers if the kernel did not keep
; the floating-point state of each at a switch (kernel/sched.fd, "The
; floating-point state"; until December 23, 2026 it kept none).
;
; Four thousand rounds, about four seconds: the second copy is started by a
; command typed after the first, and the two must be running together, their
; registers loaded, for most of the rounds. With a thousand the first had
; ended before the second began when its command was the longer (`spawn
; FPSSE.BIN`, from a file: seen on December 23, 2026, on a kernel that kept
; nothing, which the test then let pass).
;
; The copy whose number is odd says "fpsse-odd-held: 16 SSE registers kept
; through 4000 sleeps", the other "fpsse-even-held: ...", and both end with
; 0. A register that changed is said: "fpsse odd 1: xmmN changed with
; rounds to go: R", and the program ends with 1.
	bits 64
	org 0x10000

ROUNDS	equ 4000

start:
	mov rax, 3			; getpid()
	int 0x80
	mov r12, rax			; the number

	; the patterns: 256 bytes, the i-th is (i + 7 * the number) & 0xFF
	lea rdi, [rel table]
	xor rcx, rcx
	imul rdx, r12, 7
.fill:
	lea ebx, [rcx + rdx]
	mov [rdi + rcx], bl
	inc rcx
	cmp rcx, 256
	jb .fill

	movaps xmm0, [rel table]
	movaps xmm1, [rel table + 16]
	movaps xmm2, [rel table + 32]
	movaps xmm3, [rel table + 48]
	movaps xmm4, [rel table + 64]
	movaps xmm5, [rel table + 80]
	movaps xmm6, [rel table + 96]
	movaps xmm7, [rel table + 112]
	movaps xmm8, [rel table + 128]
	movaps xmm9, [rel table + 144]
	movaps xmm10, [rel table + 160]
	movaps xmm11, [rel table + 176]
	movaps xmm12, [rel table + 192]
	movaps xmm13, [rel table + 208]
	movaps xmm14, [rel table + 224]
	movaps xmm15, [rel table + 240]

	mov r13, ROUNDS			; rounds to go
.round:
	mov rax, 7			; sleep(1)
	mov rdi, 1
	int 0x80

	; every register where integer code can look at it (the stores change none)
	movaps [rel seen], xmm0
	movaps [rel seen + 16], xmm1
	movaps [rel seen + 32], xmm2
	movaps [rel seen + 48], xmm3
	movaps [rel seen + 64], xmm4
	movaps [rel seen + 80], xmm5
	movaps [rel seen + 96], xmm6
	movaps [rel seen + 112], xmm7
	movaps [rel seen + 128], xmm8
	movaps [rel seen + 144], xmm9
	movaps [rel seen + 160], xmm10
	movaps [rel seen + 176], xmm11
	movaps [rel seen + 192], xmm12
	movaps [rel seen + 208], xmm13
	movaps [rel seen + 224], xmm14
	movaps [rel seen + 240], xmm15

	lea rsi, [rel table]
	lea rdi, [rel seen]
	mov rcx, 256
	repe cmpsb
	jne .changed

	dec r13
	jnz .round

	; held through every round
	test r12, 1
	mov rdi, held_even
	jnz .odd
	jmp .held
.odd:
	mov rdi, held_odd
.held:
	call print_str
	mov rdi, r12
	call print_dec
	mov rdi, held_rest
	call print_str
	xor edi, edi
	jmp sys_exit

.changed:
	; rsi: one past the first byte that differs
	lea rsi, [rsi - 1]
	lea rax, [rel table]
	sub rsi, rax			; the byte's index
	shr rsi, 4			; the register's
	mov r14, rsi
	mov rdi, word_odd
	test r12, 1
	jnz .say
	mov rdi, word_even
.say:
	call print_str
	mov rdi, r12
	call print_dec
	mov rdi, changed_a
	call print_str
	mov rdi, r14
	call print_dec
	mov rdi, changed_b
	call print_str
	mov rdi, r13
	call print_dec
	mov rdi, nl
	call print_str
	mov edi, 1
	jmp sys_exit

%include "user/lib.inc"

held_odd:	db "fpsse-odd-held: ", 0
held_even:	db "fpsse-even-held: ", 0
held_rest:	db " 16 SSE registers kept through 4000 sleeps", 10, 0
word_odd:	db "fpsse odd ", 0
word_even:	db "fpsse even ", 0
changed_a:	db ": xmm", 0
changed_b:	db " changed with rounds to go: ", 0

	align 16
table:	times 256 db 0
seen:	times 256 db 0
