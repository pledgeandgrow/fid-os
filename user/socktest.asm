; user/socktest.asm — sockets for a program beside the shell: the kernel's
; TCP stream and its queue of datagrams, through the gate (system calls 16
; to 23; user/lib.inc says each).
;
;   1. a page fetched over TCP: connect, send, receive, close;
;   2. a datagram sent, and its answer taken: sendto, recvfrom;
;   3. a connection served: listen, accept, receive, send, close.
;
; `spawn 18` runs it, with the host side of the emulator listening
; (scripts/tests/sock_peers.py): on 10.0.2.2 a page on port 8096 and every
; datagram answered on 8097; and a client of this program's own server on
; 8098, which a forward of the emulator's reaches
; (`hostfwd=tcp:127.0.0.1:8098-:8098`). In the foreground every call
; answers -1. Ends with 0 when all three went, 1, 2 or 3 with the first
; that did not.
	bits 64
	org 0x10000

%define HOST 0x0A000202

start:
	; ─── 1. a page over TCP ───────────────────────────────────────────
	mov rdi, HOST
	mov rsi, 8096
	call sys_connect
	cmp rax, 0
	jge .connected
	mov rdi, fail1c_msg
	jmp .say_fail1
.connected:
	mov rdi, request
	mov rsi, request_end - request
	call sys_send
	cmp rax, request_end - request
	je .sent
	mov rdi, fail1s_msg
	jmp .say_fail1
.sent:
	xor r12, r12			; the bytes that came
.recv1:
	mov rdi, buf
	mov rsi, 1024
	mov rdx, 3000
	call sys_recv
	cmp rax, 0
	jle .got1				; the other side ended, or nothing more in time
	add r12, rax
	cmp r12, 3072
	jb .recv1
.got1:
	call sys_tcpclose
	test r12, r12
	jnz .fetched
	mov rdi, fail1r_msg
.say_fail1:
	call print_str
	mov rdi, 1
	jmp sys_exit
.fetched:
	call line_begin
	mov rdi, tcp_msg
	call line_str
	call first_line
	call line_end
	call line_begin
	mov rdi, bytes_msg
	call line_str
	mov rdi, r12
	call line_dec
	call line_end

	; ─── 2. a datagram, and its answer ───────────────────────────────
	mov rdi, dgram
	mov rsi, dgram_end - dgram
	mov rdx, 8099			; from this port: the answer comes back to it
	call sys_sendto
	cmp rax, dgram_end - dgram - 6
	jne .fail2
	mov rdi, 8099
	mov rsi, buf
	mov rdx, 3000
	call sys_recvfrom
	cmp rax, 6
	jl .fail2
	mov r13, rax			; what came, the six bytes in front included
	call line_begin
	mov rdi, udp_msg
	call line_str
	lea rdi, [rel buf + 6]
	lea rsi, [r13 - 6]
	cmp rsi, 200			; (at most 200 characters of it, as the first line)
	jbe .shown
	mov rsi, 200
.shown:
	call line_mem
	mov rdi, from_msg
	call line_str
	; (r14 counts: the line helpers use rax, rcx, rdx, rsi and rdi)
	xor r14, r14
.ips:
	movzx edi, byte [buf + r14]		; (flat, at 0x10000: an absolute address is right)
	call line_dec
	cmp r14, 3
	je .ipd
	mov rdi, dot
	call line_str
.ipd:
	inc r14
	cmp r14, 4
	jb .ips
	mov rdi, colon
	call line_str
	movzx edi, byte [buf + 4]
	shl rdi, 8
	movzx eax, byte [buf + 5]
	add rdi, rax
	call line_dec
	call line_end

	; ─── 3. a connection served ──────────────────────────────────────
	mov rdi, 8098
	call sys_listen
	cmp rax, 0
	jl .fail3
	mov rdi, serving_msg
	call print_str
	mov rdi, 20000			; accept(20000): twenty seconds for a client
	call sys_accept
	cmp rax, 0
	jge .accepted
	mov rdi, fail3a_msg
	call print_str
	mov rdi, 3
	jmp sys_exit
.accepted:
	mov rdi, connected_msg
	call print_str
	xor r12, r12
.recv3:
	mov rdi, buf
	mov rsi, 1024
	mov rdx, 3000
	call sys_recv
	cmp rax, 0
	jle .got3
	add r12, rax
	; The end of a request is an empty line: CR LF CR LF
	lea rbx, [rel buf]
	xor rsi, rsi
.find:
	lea rax, [rsi + 4]
	cmp rax, r12
	ja .notyet
	cmp byte [rbx + rsi], 13
	jne .next
	cmp byte [rbx + rsi + 1], 10
	jne .next
	cmp byte [rbx + rsi + 2], 13
	jne .next
	cmp byte [rbx + rsi + 3], 10
	je .got3
.next:
	inc rsi
	jmp .find
.notyet:
	cmp r12, 3072
	jb .recv3
.got3:
	test r12, r12
	jz .fail3
	call line_begin
	mov rdi, asked_msg
	call line_str
	call first_line
	call line_end
	mov rdi, page
	mov rsi, page_end - page
	call sys_send
	cmp rax, page_end - page
	jne .fail3
	call sys_tcpclose
	mov rdi, served_msg
	call print_str
	mov rdi, all_msg
	call print_str
	xor rdi, rdi
	jmp sys_exit

.fail2:
	mov rdi, fail2_msg
	call print_str
	mov rdi, 2
	jmp sys_exit
.fail3:
	mov rdi, fail3_msg
	call print_str
	mov rdi, 3
	jmp sys_exit

; first_line: the first line of what is in buf (at most 200 characters),
; added to the line being gathered (line_begin)
first_line:
	lea rbx, [rel buf]
	xor rsi, rsi
.fl:
	cmp rsi, 200
	jae .fle
	movzx eax, byte [rbx + rsi]
	test al, al
	jz .fle
	cmp al, 13
	je .fle
	cmp al, 10
	je .fle
	inc rsi
	jmp .fl
.fle:
	mov rdi, rbx
	; (as many as were found, without the line's end: rsi)
	call line_mem
	ret

; ─── a line said in one write ────────────────────────────────────────
; The shell beside which this runs prints its prompt whenever the scheduler
; gives it the processor. A line said in two writes had the prompt land
; between them ("bytes received: > 146"), and the check of the line failed.
; A line is gathered in `line` (r15: where its next character goes; 512
; bytes, so that the program stays within the kernel's 8192) and written
; whole at its end. The helpers use rax, rcx, rdx, rsi and rdi.

; line_begin: a line starts
line_begin:
	mov r15, line
	ret

; line_str(rdi = a NUL-ended string)
line_str:
	mov al, [rdi]
	test al, al
	jz .done
	mov [r15], al
	inc r15
	inc rdi
	jmp line_str
.done:
	ret

; line_mem(rdi = where, rsi = how many)
line_mem:
	test rsi, rsi
	jz .done
	mov al, [rdi]
	mov [r15], al
	inc r15
	inc rdi
	dec rsi
	jmp line_mem
.done:
	ret

; line_dec(rdi): unsigned, in decimal
line_dec:
	lea rsi, [rel decbuf + 31]
	mov byte [rsi], 0
	mov rax, rdi
	mov rcx, 10
.digit:
	xor rdx, rdx
	div rcx
	dec rsi
	add dl, '0'
	mov [rsi], dl
	test rax, rax
	jnz .digit
	mov rdx, decbuf + 31
	sub rdx, rsi
	mov rdi, rsi
	mov rsi, rdx
	jmp line_mem

; line_end: the line's end, and the line out whole
line_end:
	mov byte [r15], 10
	inc r15
	mov rdx, r15
	sub rdx, line
	mov rsi, rdx
	mov rdi, line
	mov r15, line
	jmp print

%include "user/lib.inc"

tcp_msg:	db "socktest: fetched over TCP: ", 0
bytes_msg:	db "socktest:   bytes received: ", 0
udp_msg:	db "socktest: datagram answered: ", 0
from_msg:	db "socktest:   from ", 0
serving_msg:	db "socktest: listening on 8098 for a client", 10, 0
connected_msg:	db "socktest: a client connected", 10, 0
asked_msg:	db "socktest: it asked: ", 0
served_msg:	db "socktest: served a page to it", 10, 0
all_msg:	db "socktest: all three went", 10, 0
fail1c_msg:	db "socktest: FAILED at 1: connect(10.0.2.2, 8096) answered -1 (no network capability, the stream is taken, no card or no answer to the address request)", 10, 0
fail1s_msg:	db "socktest: FAILED at 1: the request was not acknowledged", 10, 0
fail1r_msg:	db "socktest: FAILED at 1: nothing came back from the page", 10, 0
fail2_msg:	db "socktest: FAILED at 2 (the datagram)", 10, 0
fail3a_msg:	db "socktest: FAILED at 3: no client connected in time, or the socket was reset", 10, 0
fail3_msg:	db "socktest: FAILED at 3 (the connection served)", 10, 0
dot:		db ".", 0
colon:		db ":", 0
request:	db "GET /hello HTTP/1.0", 13, 10, "Host: socktest", 13, 10, 13, 10
request_end:
page:		db "HTTP/1.0 200 OK", 13, 10, "Content-Length: 20", 13, 10, 13, 10, "served by a program"
page_end:
dgram:		db 10, 0, 2, 2			; 10.0.2.2
		db 0x1F, 0xA1				; port 8097, big-endian
		db "knock from a program"
dgram_end:
align 8
buf:		times 4096 db 0
align 8
line:		times 512 db 0
decbuf:		times 32 db 0
