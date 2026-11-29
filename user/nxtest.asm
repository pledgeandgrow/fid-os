; user/nxtest.asm — a page that is not code is not code. mmap gives a page;
; a return instruction is written into it, and it is called. The page is
; writable data, which the processor is told not to execute: it refuses, and
; the kernel ends the program (a page fault). A line says so before the
; call; the line after it is printed only if the call came back, which it
; must not.
	bits 64
	org 0x10000

start:
	mov rdi, intro
	call print_str

	mov rax, 6			; mmap(4096): a page of data
	mov rdi, 4096
	int 0x80
	cmp rax, -1
	je no_page
	mov r12, rax
	mov byte [r12], 0xC3		; a return instruction, as data

	mov rdi, calling
	call print_str
	call r12				; into a page marked not executable

	mov rdi, came_back
	call print_str
	mov rax, 0			; exit(1): the call came back
	mov rdi, 1
	int 0x80

no_page:
	mov rdi, no_page_msg
	call print_str
	mov rax, 0
	mov rdi, 2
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

intro:		db "nxtest: a page from mmap holds a return instruction; calling into it", 10, 0
calling:	db "nxtest: the page is data, not code: the kernel should end this program", 10, 0
came_back:	db "nxtest: the call came back: data was executed!", 10, 0
no_page_msg:	db "nxtest: mmap gave no page", 10, 0
