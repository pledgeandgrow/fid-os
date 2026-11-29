; user/fuzz.asm — the system-call gate under hostile arguments: tens of
; thousands of calls whose numbers, pointers, lengths and descriptors are
; chosen at random from what must be refused (addresses of the kernel's own
; memory, addresses nothing maps, negatives, huge lengths, descriptors
; nobody opened) and from what should work. The kernel must answer each one
; and stay up. If it faults on the program's behalf, it ends the program and
; says so ("inside the kernel's side of its call"): that would be a bug.
;
; The program never reads its own memory itself: the kernel does, and that
; is what is tested. The `read` call never asks for the keyboard (it would
; wait), and a `write` that could succeed is made rare and short (the
; console is not to be flooded).
;
; Run it in the foreground (`run 13`) or beside the shell (`spawn 13`):
; both layouts of memory are then fuzzed.
	bits 64
	org 0x10000

ROUNDS equ 50000

start:
	mov rdi, intro
	call print_str

	mov rax, 4			; ticks(): the seed
	int 0x80
	mov [rel state], rax
	add rax, 0x7F4A7C15
	mov [rel state2], rax

	xor r13, r13			; the round
	xor r14, r14			; answered (not -1)
	xor r15, r15			; refused (-1)

.round:
	call rand
	mov rbx, rax			; the choices of this round

	; the call's number: one of eleven
	mov rax, rbx
	and rax, 15
	lea rcx, [rel calls]
	movzx eax, byte [rcx + rax]
	mov [rel nr], rax

	call arg
	mov [rel a1], rax
	call arg
	mov [rel a2], rax
	call arg
	mov [rel a3], rax

	; Shaped so that nothing waits or floods: read never asks for the
	; keyboard; sleep is at most one tick; a write with a buffer of the
	; program's own is one in 256 and at most 3 bytes
	mov rax, [rel nr]
	cmp rax, 2
	jne .not_read
	mov rcx, [rel a1]
	test rcx, 3
	jnz .shaped
	or qword [rel a1], 4		; 0, 1, 2 become 4, 5, 6: no keyboard
	jmp .shaped
.not_read:
	cmp rax, 7
	jne .not_sleep
	and qword [rel a1], 1
	jmp .shaped
.not_sleep:
	cmp rax, 1
	jne .shaped
	mov rcx, [rel a2]
	cmp rcx, 0x30000			; of the program's memory?
	jae .shaped
	mov rdx, rbx
	shr rdx, 8
	and rdx, 0xFF
	test rdx, rdx
	jz .short
	mov rcx, 0x5000000000
	mov [rel a2], rcx			; where nothing maps: to be refused
	jmp .shaped
.short:
	and qword [rel a3], 3
.shaped:

	mov rax, [rel nr]
	mov rdi, [rel a1]
	mov rsi, [rel a2]
	mov rdx, [rel a3]
	int 0x80
	cmp rax, -1
	je .refused
	inc r15
	jmp .counted
.refused:
	inc r14
.counted:
	inc r13

	mov rax, r13
	xor rdx, rdx
	mov rcx, 10000
	div rcx
	test rdx, rdx
	jnz .round

	mov rdi, at_msg
	call print_str
	mov rdi, r13
	call print_dec
	mov rdi, refused_msg
	call print_str
	mov rdi, r14
	call print_dec
	mov rdi, answered_msg
	call print_str
	mov rdi, r15
	call print_dec
	call newline

	cmp r13, ROUNDS
	jb .round

	mov rdi, done_msg
	call print_str
	mov rax, 0			; exit(0)
	xor rdi, rdi
	int 0x80

; The calls made, by a number from 0 to 15 (the harmless ones twice, since
; the number is random)
calls:
	db 1, 2, 3, 4, 5, 6, 7, 8, 9, 12, 1, 5, 6, 9, 3, 4

; arg: a random argument in rax, one of eight kinds
arg:
	call rand
	mov rcx, rax
	and rcx, 7
	mov rax, [rel spare]
	cmp rcx, 0
	je .done			; 0: the kernel's memory (0x1000000 and on)
	cmp rcx, 1
	je .unmapped			; 1: where nothing maps
	cmp rcx, 2
	je .negative			; 2: negative
	cmp rcx, 3
	je .huge				; 3: a huge positive number
	cmp rcx, 4
	je .small			; 4: a small number
	cmp rcx, 5
	je .user				; 5: the program's memory
	cmp rcx, 6
	je .edge				; 6: the last bytes of the program's last page
	xor rax, rax			; 7: zero
	ret
.done:
	call rand
	and rax, 0xFFFFF
	add rax, 0x1000000
	ret
.unmapped:
	call rand
	and rax, 0xFFFFF
	add rax, 0x5000000000
	ret
.negative:
	call rand
	and rax, 0xFF
	not rax
	ret
.huge:
	call rand
	shr rax, 1
	or rax, 0x4000000000000000
	ret
.small:
	call rand
	and rax, 0xFF
	ret
.user:
	call rand
	and rax, 0x1FFFF
	add rax, 0x10000
	ret
.edge:
	call rand
	and rax, 0xF
	add rax, 0x12FF0
	ret

; rand: xorshift64*: a 64-bit number in rax
rand:
	mov rax, [rel state]
	mov rdx, rax
	shr rdx, 12
	xor rax, rdx
	mov rdx, rax
	shl rdx, 25
	xor rax, rdx
	mov rdx, rax
	shr rdx, 27
	xor rax, rdx
	mov [rel state], rax
	mov rcx, 0x2545F4914F6CDD1D
	imul rax, rcx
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

newline:
	mov rdi, nl
	jmp print_str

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

intro:		db "fuzz: 50000 calls with hostile arguments (the kernel must stay up)", 10, 0
at_msg:		db "fuzz: at ", 0
refused_msg:	db " calls: refused ", 0
answered_msg:	db ", answered ", 0
done_msg:	db "fuzz: done; the kernel is still up", 10, 0
nl:			db 10, 0
numbuf:		times 32 db 0
align 8
nr:		dq 0
a1:		dq 0
a2:		dq 0
a3:		dq 0
state:		dq 0
state2:		dq 0
spare:		dq 0
