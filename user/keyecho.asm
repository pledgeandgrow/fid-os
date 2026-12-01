; user/keyecho.asm — the keyboard for a program beside the shell.
;
; It asks for keys (read(0, buffer, 1)), echoes each one, and ends at
; Enter with what it was given. In the foreground (`run 17`) the keyboard
; is its own. Beside the shell a program's read(0) answers -1 unless the
; keyboard was given to it (`focus N`, N its number as `jobs` says it): it
; asks again for five seconds, and says so if nobody gave it the keyboard.
; Esc ends it, as it ends any program.
;
; System calls are int 0x80: rax the number, rdi, rsi, rdx the arguments:
; 0 exit, 1 write, 2 read, 4 ticks, 7 sleep.
; `spawn 17`, then at once `focus 1`: the keys typed then are its.
	bits 64
	org 0x10000

start:
	mov rax, 4			; ticks(): when it began to ask
	int 0x80
	mov r13, rax
	xor r12, r12			; the keys it was given
	mov rdi, asking
	call print_str

.ask:
	mov rax, 2			; read(0, buffer, 1)
	xor rdi, rdi
	lea rsi, [rel buffer]
	mov rdx, 1
	int 0x80
	cmp rax, 1
	jl .refused
	mov al, [rel buffer]
	cmp al, 10			; Enter: the end
	je .done
	; Kept (a flat program at 0x10000: an absolute address is right), then
	; echoed: the call answers in rax
	cmp r12, 60
	jae .echo				; full: the rest is not kept
	mov [text + r12], al
	inc r12
.echo:
	mov rax, 1			; echo it
	mov rdi, 1
	lea rsi, [rel buffer]
	mov rdx, 1
	int 0x80
	jmp .ask

.refused:
	; -1: not this program's keyboard yet. Asked again for five seconds
	mov rax, 4
	int 0x80
	sub rax, r13
	cmp rax, 5000
	jge .none
	mov rdi, 20			; sleep(20)
	call sys_sleep
	jmp .ask

.none:
	mov rdi, none_msg
	call print_str
	mov rdi, 1
	jmp sys_exit

.done:
	mov byte [text + r12], 0
	mov rdi, got_msg
	call print_str
	mov rdi, text
	call print_str
	call newline
	mov rdi, r12			; exit(the keys it was given)
	jmp sys_exit

%include "user/lib.inc"

asking:		db "keyecho: asking for the keyboard", 10, 0
none_msg:	db "keyecho: no keyboard came (spawn it, then focus N)", 10, 0
got_msg:	db "keyecho: ", 0
align 8
text:		times 64 db 0
buffer:		db 0
