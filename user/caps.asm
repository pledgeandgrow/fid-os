; user/caps.asm — a program may do only what it was granted. The kernel
; derives each program's capabilities from its own when it runs it, and the
; gate asks for one before it serves a call. `grant` in the shell takes one
; away; this program tries the console, a file and memory, and reports.
;
; The exit code says the same without the console: bit 0 the console write
; was refused, bit 1 the file, bit 2 memory.
	bits 64
	org 0x10000

start:
	mov rdi, console_msg
	call print_str
	mov r12, rax			; -1 if the console was refused
	test rax, rax
	js file_part			; nothing more can be said, but the rest is tried
	mov rdi, rax
	call yes_no
	call newline

file_part:
	mov rdi, file_msg
	call print_str
	mov rdi, caps_name
	mov rsi, 2				; open("/tmp/caps.txt", new file)
	call sys_open
	mov r13, rax
	mov rdi, rax
	call yes_no
	call newline

	mov rdi, memory_msg
	call print_str
	xor rdi, rdi				; brk(0)
	call sys_brk
	mov r14, rax
	mov rdi, 4096				; mmap(4096)
	call sys_mmap
	mov r15, rax
	mov rdi, r14
	call yes_no
	mov rdi, comma_msg
	call print_str
	mov rdi, r15
	call yes_no
	call newline

	; The exit code
	xor rbx, rbx
	test r12, r12
	jns console_ok
	or rbx, 1
console_ok:
	test r13, r13
	jns file_ok
	or rbx, 2
file_ok:
	test r14, r14
	js memory_refused
	test r15, r15
	jns tally
memory_refused:
	or rbx, 4

tally:
	test r12, r12
	js exit					; nothing more can be said
	mov rdi, code_msg
	call print_str
	mov rdi, rbx
	call print_dec
	mov rdi, code_end
	call print_str

exit:
	mov rdi, rbx
	jmp sys_exit

console_msg:	db "caps: writing to the console: ", 0
file_msg:		db 'caps: open("/tmp/caps.txt", new file): ', 0
memory_msg:	db "caps: brk(0): ", 0
comma_msg:		db "; mmap(4096): ", 0
code_msg:		db "caps: exit code ", 0
code_end:		db " (bits: 0 console, 1 file, 2 memory refused)", 10, 0
caps_name:		db "/tmp/caps.txt", 0

%include "user/lib.inc"
