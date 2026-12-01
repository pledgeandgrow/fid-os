; user/elfcount.asm — an ELF program that takes its time: a line and a count
; every 500 ticks, for ever, until it is ended (Esc, `end`, or a watchdog:
; the start-up file's, scripts/qemu-regress.sh's `startup` case). The form
; of elfhello.asm: the headers are written by hand, the file is one loadable
; segment.
	bits 64
	org 0x10000

ehdr:						; Elf64_Ehdr, 64 bytes
	db 0x7F, "ELF"			; the magic
	db 2, 1, 1, 0			; 64-bit, little-endian, version 1, the System V ABI
	times 8 db 0			; the rest of the padding
	dw 2					; e_type: an executable
	dw 0x3E					; e_machine: x86-64
	dd 1					; e_version
	dq entry				; e_entry
	dq phdr - $$			; e_phoff
	dq 0					; e_shoff: no sections
	dd 0					; e_flags
	dw ehdr_end - $$		; e_ehsize
	dw phdr_end - phdr		; e_phentsize
	dw 1					; e_phnum
	dw 0, 0, 0				; e_shentsize, e_shnum, e_shstrndx
ehdr_end:

phdr:						; Elf64_Phdr, 56 bytes
	dd 1					; p_type: loadable
	dd 5					; p_flags: read and execute
	dq 0					; p_offset: the file, from its start
	dq ehdr					; p_vaddr
	dq ehdr					; p_paddr
	dq prog_end - $$		; p_filesz
	dq prog_end - $$		; p_memsz: no .bss
	dq 0x1000				; p_align
phdr_end:

entry:
	xor r13, r13			; the count so far

loop:
	mov rdi, line0
	call print_str
	mov rdi, r13
	call print_dec
	mov rdi, nl
	call print_str

	mov rax, 7				; sleep(500)
	mov rdi, 500
	int 0x80

	inc r13
	jmp loop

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
	mov rax, 1				; write(console, buffer, length)
	mov rdi, 1
	int 0x80
	ret

; print_dec(rdi): unsigned, in decimal. The digits are made on the stack:
; the segment is mapped to be read and run, not written.
print_dec:
	sub rsp, 40
	lea rsi, [rsp + 31]
	mov byte [rsi], 0
	mov rax, rdi
	mov rcx, 10
.digits:
	xor rdx, rdx
	div rcx
	add dl, '0'
	dec rsi
	mov [rsi], dl
	test rax, rax
	jnz .digits
	mov rdi, rsi
	call print_str
	add rsp, 40
	ret

line0:	db "elf count ", 0
nl:		db 10, 0

prog_end:
