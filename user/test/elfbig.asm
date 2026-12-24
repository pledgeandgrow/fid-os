; user/test/elfbig.asm — an ELF executable of 3 MB: its code at 0x5100000 and
; a segment of 3 MB of data at 0x5200000, all of it in the file (the bytes 0
; to 255 again and again: 12288 times). The headers are written by hand, as
; in user/elfhigh.asm. It is linked where nothing is the kernel's (kernel/
; boot.fd): the loader refuses a segment over the kernel's own memory since
; December 23, 2026 (until then this one was at 0x600000, over the buddy
; allocator's and the tools' memory).
;
; It is a test of the loader, not a program of the system: scripts/build-
; user.sh builds user/*.asm into the kernel's image, and this one is kept
; under test/ so that it stays out of it. The case `bigelf` of the suite
; (scripts/qemu-regress.sh) assembles it and puts it on a disk as BIG.ELF.
;
; It sums every byte of its data and says the sum (401080320 = 12288 x 32640:
; a byte left out or read twice would be seen), and its last byte. So it is
; proven that a program is loaded from a file of any size, a page at a time
; (until December 22, 2026 the whole file had to be in a buffer of 64 KB).
;
; On a disk as BIG.ELF: `elf BIG.ELF` runs it in the foreground, `spawn
; BIG.ELF` beside the shell.
	bits 64
	org 0x5100000

DATA	equ 0x5200000				; the data segment
DATA_BYTES	equ 3 * 1024 * 1024
DATA_OFF	equ 0x1000				; where it is in the file
numbuf	equ DATA + DATA_BYTES + 0x100		; print_dec's digits: beyond what the file holds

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
	dq code_end - $$			; p_filesz
	dq code_end - $$			; p_memsz: no .bss
	dq 0x1000				; p_align

phdr2:						; the data: 3 MB, every byte in the file
	dd 1					; p_type: loadable
	dd 6					; p_flags: read and write
	dq DATA_OFF				; p_offset
	dq DATA					; p_vaddr
	dq DATA					; p_paddr
	dq DATA_BYTES				; p_filesz
	dq DATA_BYTES + 0x1000			; p_memsz: a page more for the digits
	dq 0x1000				; p_align
phdr_end:

entry:
	mov rdi, where0
	call print_str
	; every byte of the data, summed
	mov rsi, DATA
	mov rcx, DATA_BYTES
	xor rax, rax
	xor r11, r11			; the last byte
.sum:
	movzx r11d, byte [rsi]
	add rax, r11
	inc rsi
	dec rcx
	jnz .sum
	mov r12, rax			; (print_dec and the calls use rax)
	mov r13, r11
	mov rdi, DATA_BYTES
	call print_dec
	mov rdi, where1
	call print_str
	mov rdi, r12
	call print_dec
	mov rdi, where2
	call print_str
	mov rdi, r13
	call print_dec
	mov rdi, where3
	call print_str
	mov rax, 0				; exit(5)
	mov rdi, 5
	int 0x80

where0:	db "elfbig: ", 0
where1:	db " bytes, sum ", 0
where2:	db ", last ", 0
where3:	db 10, 0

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
	mov rsi, numbuf + 31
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
	; what ends at numbuf + 31 and starts at rsi: write(console, rsi, rdx)
	mov rdx, numbuf + 31
	sub rdx, rsi
	mov rdi, 1
	mov rax, 1
	int 0x80
	ret

code_end:
	times DATA_OFF - ($ - $$) db 0		; the data begins at its place in the file

data_start:
; the bytes 0 to 255, 12288 times
%assign outer 0
%rep 12288
	%assign inner 0
	%rep 256
		db inner
		%assign inner inner+1
	%endrep
%endrep
data_end:
