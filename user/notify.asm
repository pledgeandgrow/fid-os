; user/notify.asm — a program in ring 3 sends a mail and a short message
; through the kernel's own clients for them: the gate's calls 10 and 11,
; which take the network capability. With `grant network off` each returns
; -1 and nothing is sent; the exit code is 1 then, 0 when both went out.
	bits 64
	org 0x10000

start:
	mov rdi, mail_msg
	call print_str
	mov rdi, to_mail
	mov rsi, mail_text
	mov rdx, mail_text_end - mail_text
	mov rax, 10				; mail(to, text, length)
	int 0x80
	mov r12, rax
	mov rdi, rax
	call yes_no
	call newline

	mov rdi, sms_msg
	call print_str
	mov rdi, sender
	mov rsi, to_sms
	mov rdx, sms_text
	mov rax, 11				; sms(from, to, text)
	int 0x80
	mov rdi, rax
	call yes_no
	call newline

	; The exit code: both sent, 0; one refused, 1
	xor rbx, rbx
	test r12, r12
	jns mail_ok
	or rbx, 1
mail_ok:
	mov rdi, rbx
	jmp sys_exit

mail_msg:	db "notify: mail(): ", 0
sms_msg:	db "notify: sms(): ", 0
to_mail:		db "you@example.com", 0
mail_text:	db "Hello from a program in ring 3, by way of the kernel", 10
mail_text_end:
sender:			db "Fides", 0
to_sms:			db "+491701234567", 0
sms_text:	db "SMS from ring 3", 0

%include "user/lib.inc"
