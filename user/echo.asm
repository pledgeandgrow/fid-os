; user/echo.asm — reads the keyboard one character at a time and prints
; each one back; a newline or q ends it.
	bits 64
	org 0x10000

start:
	mov rax, 1			; the prompt
	mov rdi, 1
	lea rsi, [rel prompt]
	mov rdx, prompt_end - prompt
	int 0x80

loop:
	mov rax, 2			; read(console, buffer, 1)
	xor rdi, rdi
	lea rsi, [rel buffer]
	mov rdx, 1
	int 0x80
	test rax, rax
	jle exit				; nothing more to read
	mov al, [rel buffer]
	cmp al, 'q'
	je exit
	cmp al, 10
	je exit
	mov rax, 1			; write it back
	mov rdi, 1
	lea rsi, [rel buffer]
	mov rdx, 1
	int 0x80
	jmp loop

exit:
	mov rax, 1			; a line of its own for what the kernel says
	mov rdi, 1
	lea rsi, [rel nl]
	mov rdx, 1
	int 0x80
	mov rax, 0			; exit(0)
	xor rdi, rdi
	int 0x80

prompt:		db "echo> ", 0
prompt_end:
nl:			db 10, 0
buffer:		db 0
