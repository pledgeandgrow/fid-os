; user/elfhigh.asm — an ELF executable linked away from the start of memory:
; its code at 0x5000000, its data at 0x5001000, each a loadable segment of
; its own with its own permissions (the headers are written by hand, as in
; user/elfhello.asm). It is linked where nothing is the kernel's (kernel/
; boot.fd: between the place of a driver file and the tensors' arena): the
; loader refuses a segment over the kernel's own memory since December 23,
; 2026 (until then this one was at 0x400000, the buddy allocator's).
;
; It says where it is and writes into its data (as it may), then writes
; into its own code page: code is mapped read-only, so the processor
; refuses and the kernel ends the program.
;
; On a disk as HIGH.ELF (scripts/mkdisk.sh): `elf /HIGH.ELF` runs it in the
; foreground, `spawn /HIGH.ELF` beside the shell.
	bits 64
	org 0x5000000

scratch	equ 0x5001000			; the data segment: not in the file
numbuf	equ scratch + 0x100		; print_dec's digits: data, as the code page is not writable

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
	dw phdr2 - phdr			; e_phentsize: one header's size
	dw 2					; e_phnum: the code, the data
	dw 0, 0, 0				; e_shentsize, e_shnum, e_shstrndx
ehdr_end:

phdr:						; Elf64_Phdr, 56 bytes: the code
	dd 1					; p_type: loadable
	dd 5					; p_flags: read and execute
	dq 0					; p_offset: the file, from its start
	dq ehdr					; p_vaddr
	dq ehdr					; p_paddr
	dq prog_end - $$		; p_filesz
	dq prog_end - $$		; p_memsz: no .bss
	dq 0x1000				; p_align

phdr2:						; the data: nothing in the file, 4 KB zeroed
	dd 1					; p_type: loadable
	dd 6					; p_flags: read and write
	dq 0x2000				; p_offset: past the code's block
	dq scratch				; p_vaddr
	dq scratch				; p_paddr
	dq 0					; p_filesz
	dq 0x1000				; p_memsz
	dq 0x1000				; p_align
phdr_end:

entry:
	mov rdi, where0
	call print_str
	mov rax, 3				; getpid()
	int 0x80
	mov rdi, rax
	call print_dec
	mov rdi, where1
	call print_str

	; Where its stack is, and where mmap gives it a page: not the same
	; twice (the kernel scatters them)
	mov rdi, stack_at
	call print_str
	mov rdi, rsp
	call print_hex
	mov rax, 6				; mmap(4096)
	mov rdi, 4096
	int 0x80
	mov r12, rax				; kept: printing uses rax
	mov rdi, mmap_at
	call print_str
	mov rdi, r12
	call print_hex
	mov rdi, where1
	call print_str

	mov rax, 0x1122334455667788		; the data segment is the program's to write
	mov r8, scratch
	mov [r8], rax
	mov rdi, data_ok
	call print_str

	mov rdi, writing
	call print_str
	mov byte [rel patch], 0x90		; into the code page: refused

	mov rdi, came_back
	call print_str
	mov rax, 0				; exit(1): the write went through
	mov rdi, 1
	int 0x80
patch:
	nop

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

; print_hex(rdi): 0x and the digits
print_hex:
	lea rsi, [rel numbuf + 31]
	mov byte [rsi], 0
	mov rax, rdi
	mov rcx, 16
.hd:
	xor rdx, rdx
	div rcx
	add dl, '0'
	cmp dl, '9'
	jbe .hdone
	add dl, 'a' - '0' - 10
.hdone:
	dec rsi
	mov [rsi], dl
	test rax, rax
	jnz .hd
	dec rsi
	mov byte [rsi], 'x'
	dec rsi
	mov byte [rsi], '0'
	mov rdi, rsi
	xor rdx, rdx
.hlen:
	cmp byte [rdi + rdx], 0
	je print_str.done
	inc rdx
	jmp .hlen

; print_dec(rdi): unsigned, in decimal
print_dec:
	mov rsi, numbuf + 31		; in the data segment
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

where0:		db "elfhigh: code at 0x5000000, data at 0x5001000; its number is ", 0
where1:		db 10, 0
stack_at:	db "elfhigh: its stack is at ", 0
mmap_at:	db ", a page from mmap at ", 0
data_ok:	db "elfhigh: wrote into its data segment", 10, 0
writing:	db "elfhigh: now writing into its own code page: the kernel should end this program", 10, 0
came_back:	db "elfhigh: the write into code went through!", 10, 0
prog_end:					; the code segment ends here

	times 0x2000 - ($-$$) db 0		; the data's block of the file (empty)
