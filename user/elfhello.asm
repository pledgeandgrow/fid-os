; user/elfhello.asm — the same program as hello.asm, as an ELF executable:
; the form a compiler gives, which `elf /file` runs. The headers are written
; by hand; a program of Fid will come from fid codegen --elf.
;
; The file is one loadable segment, mapped where it says: the program's
; pages at 0x10000. The entry is its first instruction after the headers.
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
	mov rax, 1				; write(console, buffer, length)
	mov rdi, 1
	lea rsi, [rel message]
	mov rdx, message_end - message
	int 0x80

	mov rax, 0				; exit(7): a code the shell can be seen to pass on
	mov rdi, 7
	int 0x80

message:	db "Hello from an ELF program, loaded from a file on the disk!", 10
message_end:

prog_end:
