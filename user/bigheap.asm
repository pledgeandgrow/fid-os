; user/bigheap.asm — a heap as large as the machine has memory for.
;
; The break goes up 2 MB at a time until the kernel has no more to give,
; and every page of it is written and read back. At 64 MB a copy of the
; program is made (fork): the copy checks that the heap it has is a copy
; (its own write does not reach the first one's), and the first waits for
; it (wait).
;
; System calls are int 0x80: rax the number, rdi, rsi, rdx the arguments:
; 0 exit, 1 write, 5 brk, 13 fork, 15 wait.
; `spawn 16` runs it. In the foreground (`run 16`) there is no fork and a
; program's heap is 48 KB: the program says so and ends.
	bits 64
	org 0x10000

%define MB 1024*1024

start:
	mov rax, 13				; fork(): -1 in the foreground
	int 0x80
	cmp rax, -1
	je .small
	test rax, rax
	jz .child0
	mov r14, rax
	mov rax, 15				; wait(copy): it ends at once
	mov rdi, r14
	int 0x80
	cmp rax, 79
	jne .nofork

	mov rax, 5				; brk(0): the break
	xor rdi, rdi
	int 0x80
	cmp rax, -1
	je .denied
	mov [rel heap0], rax			; where the heap begins
	mov r12, rax				; the break
	xor r13, r13				; MB of heap so far
	mov rdi, begin_msg
	call print_str
	mov rdi, r12
	call print_hex
	mov rdi, nl
	call print_str

.grow:
	mov rax, 5				; brk(2 MB)
	mov rdi, 2*MB
	int 0x80
	cmp rax, -1
	je .full
	mov r15, r12				; every page from the old break to the new one:
.pages						; its address in it, read back
	cmp r15, rax
	jae .grown
	mov rcx, r15
	mov [r15], rcx
	mov rdx, [r15]
	cmp rdx, rcx
	jne .bad
	add r15, 4096
	jmp .pages

.grown:
	mov r12, rax
	add r13, 2
	cmp r13, 64
	jne .report
	mov rax, 13				; fork(): a copy with a heap of its own
	int 0x80
	cmp rax, -1
	je .nofork
	test rax, rax
	jz .child
	mov r14, rax
	mov rax, 15				; wait(copy)
	mov rdi, r14
	int 0x80
	mov r15, rax				; kept: printing uses rax
	mov rdi, waited
	call print_str
	mov rdi, r15
	call print_dec
	mov rdi, nl
	call print_str
	cmp r15, 77
	jne .bad
	mov rax, [rel heap0]
	cmp [rax], rax				; the copy's write did not come here
	jne .bad

.report:
	mov rax, r13
	test al, 63				; every 64 MB (the 64 MB line says more)
	jz .say
	cmp r13, 66				; (and not right after it)
	je .grow
	jmp .grow
.say:
	mov rdi, grown_msg
	call print_str
	mov rdi, r13
	call print_dec
	mov rdi, nl
	call print_str
	jmp .grow

.child:
	; The copy: the heap begins where the first one's does and holds the
	; same (its last page read); a write of its own in the first page; then
	; its end with 77
	mov rax, [rel heap0]
	cmp [rax], rax
	jne .child_bad
	mov rcx, r12
	sub rcx, 4096
	cmp [rcx], rcx
	jne .child_bad
	mov qword [rax], 1
	mov rdi, 77
	jmp sys_exit
.child_bad:
	mov rdi, 78
	jmp sys_exit
.child0:
	mov rdi, 79
	jmp sys_exit

.full:
	mov rdi, full_msg
	call print_str
	mov rdi, r13
	call print_dec
	mov rdi, nl
	call print_str
	xor rdi, rdi
	jmp sys_exit

.bad:
	mov r15, r12
	mov rdi, bad_msg
	call print_str
	mov rdi, r15
	call print_hex
	mov rdi, nl
	call print_str
	mov rdi, 1
	jmp sys_exit

.nofork:
	mov rdi, nofork
	call print_str
	mov rdi, 2
	jmp sys_exit

.denied:
	mov rdi, denied
	call print_str
	mov rdi, 3
	jmp sys_exit

.small:
	mov rdi, small_msg
	call print_str
	xor rdi, rdi
	jmp sys_exit

%include "user/lib.inc"

small_msg:	db "bigheap: in the foreground there is no fork, and a program's heap is 48 KB (spawn 16 runs it beside the shell)", 10, 0
begin_msg:	db "bigheap: the heap begins at ", 0
grown_msg:	db "bigheap: ", 0
waited:		db "bigheap: the copy ended with ", 0
full_msg:	db "bigheap: no more memory 2 MB past ", 0
bad_msg:	db "bigheap: FAILED (a page, or the copy): the break was at ", 0
nofork:		db "bigheap: no copy was made, or the first one did not end as it should", 10, 0
denied:		db "bigheap: brk was refused (no memory capability)", 10, 0
align 8
heap0:		dq 0
