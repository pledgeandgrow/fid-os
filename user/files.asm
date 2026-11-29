; user/files.asm — files through the gate: make one in the memory
; filesystem, write to it, read it back, read a /proc file, and the disk's
; if there is one. And a name that is not the program's: refused.
	bits 64
	org 0x10000

start:
	mov rdi, open_msg
	call print_str
	mov rdi, name_greeting
	mov rsi, 2				; open(name, new file)
	call sys_open
	mov r12, rax			; the descriptor
	mov rdi, rax
	call print_dec
	call newline

	mov rdi, write_msg
	call print_str
	mov rdi, r12
	mov rsi, text1
	mov rdx, text1_end - text1
	call sys_write
	mov rdi, rax
	call print_dec
	mov rdi, bytes_msg
	call print_str
	mov rdi, r12
	call sys_close
	mov rdi, rax
	call yes_no
	call newline

	mov rdi, read_msg
	call print_str
	mov rdi, name_greeting
	xor rsi, rsi				; open(name, read)
	call sys_open
	mov r13, rax
	mov rdi, rax
	call print_dec
	mov rdi, gave_msg
	call print_str
	mov rdi, r13
	mov rsi, buffer
	mov rdx, 256
	call sys_read
	mov r14, rax
	mov rdi, rax
	call print_dec
	mov rdi, bytes_msg2
	call print_str
	mov rdi, buffer
	mov rsi, r14
	call print
	mov rdi, r13
	call sys_close

	; A /proc file is made when it is opened
	mov rdi, proc_msg
	call print_str
	mov rdi, name_uptime
	xor rsi, rsi
	call sys_open
	mov r13, rax
	mov rdi, r13
	mov rsi, buffer
	mov rdx, 256
	call sys_read
	mov r14, rax
	mov rdi, buffer
	mov rsi, r14
	call print
	mov rdi, r13
	call sys_close

	; The disk's
	mov rdi, disk_msg
	call print_str
	mov rdi, name_readme
	xor rsi, rsi
	call sys_open
	test rax, rax
	js no_disk
	mov r13, rax
	mov rdi, r13
	mov rsi, buffer
	mov rdx, 48				; its first line, with the newline
	call sys_read
	mov r14, rax
	mov rdi, buffer
	mov rsi, r14
	call print
	mov rdi, r13
	call sys_close
	jmp bad_name

no_disk:
	mov rdi, rax
	call yes_no
	call newline

	; A name in the kernel's memory is not the program's to hand over
bad_name:
	mov rdi, bad_msg
	call print_str
	mov rdi, 0x300000
	xor rsi, rsi
	call sys_open
	mov rdi, rax
	call yes_no
	call newline

	xor rdi, rdi
	jmp sys_exit

open_msg:	db 'files: open("/tmp/greeting.txt", new file) gave descriptor ', 0
write_msg:	db "files: write: ", 0
bytes_msg:	db " bytes; close: ", 0
read_msg:	db "files: open it to read: descriptor ", 0
gave_msg:	db "; read ", 0
bytes_msg2:	db " bytes:", 10, 0
proc_msg:	db "files: /proc/uptime: ", 0
disk_msg:	db "files: the disk's README.TXT, its first line:", 10, 0
bad_msg:	db "files: open() of a name in the kernel's memory: ", 0

name_greeting:	db "/tmp/greeting.txt", 0
name_uptime:	db "/proc/uptime", 0
name_readme:	db "README.TXT", 0
text1:		db "made by a program in ring 3, through the gate", 10
text1_end:

buffer:		times 512 db 0

%include "user/lib.inc"
