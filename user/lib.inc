; user/lib.inc — what the user programs share: the system calls, and
; printing. A program has no runtime of any kind; this is the whole of it.
; Include it once, after the program's code:  %include "user/lib.inc"
;
; System calls are int 0x80: rax the number, rdi, rsi and rdx the arguments
; (user/hello.asm says which).

; exit(code)
sys_exit:
	mov rax, 0
	int 0x80

; write(fd, buffer, length) -> the bytes written, or -1
sys_write:
	mov rax, 1
	int 0x80
	ret

; read(fd, buffer, length) -> the bytes read (0 at the end of a file), or -1
sys_read:
	mov rax, 2
	int 0x80
	ret

; open(name, flags) -> a descriptor from 3 up, or -1
; flags: 0 to read, 1 to write after what the file has, 2 for a new file
sys_open:
	mov rax, 8
	int 0x80
	ret

; close(fd) -> 0
sys_close:
	mov rax, 9
	int 0x80
	ret

; brk(delta) -> the new break, or -1
sys_brk:
	mov rax, 5
	int 0x80
	ret

; mmap(length) -> where the pages are, or -1
sys_mmap:
	mov rax, 6
	int 0x80
	ret

; sleep(ticks): a tick is a millisecond
sys_sleep:
	mov rax, 7
	int 0x80
	ret

; ticks() -> the kernel's uptime
sys_ticks:
	mov rax, 4
	int 0x80
	ret

; ─── Sockets: for a program beside the shell (spawn N); in the foreground ───
; each answers -1. One TCP connection at a time, the program's while it has
; it; each needs the network capability (`grant network on|off`). The calls
; that wait let the shell and the other programs run meanwhile.

; connect(address, port) -> 0, or -1. address: the IPv4 address as a number
; (10.0.2.2 is 0x0A000202)
sys_connect:
	mov rax, 16
	int 0x80
	ret

; send(buffer, length) -> what was acknowledged (at most 1400 bytes), or -1
sys_send:
	mov rax, 17
	int 0x80
	ret

; receive(buffer, max, ms) -> the bytes that came (at most 16384); 0 the
; other side ended the connection; -1 nothing came in time
sys_recv:
	mov rax, 18
	int 0x80
	ret

; close() -> 0
sys_tcpclose:
	mov rax, 19
	int 0x80
	ret

; listen(port) -> 0, or -1
sys_listen:
	mov rax, 20
	int 0x80
	ret

; accept(ms) -> 0 a connection is open; -1 the socket was reset or is gone;
; -2 nothing came in time
sys_accept:
	mov rax, 21
	int 0x80
	ret

; sendto(buffer, length, port) -> the bytes sent, or -1. The buffer begins
; with the destination's address (4 bytes) and port (2), both big-endian as
; on the wire; the datagram follows (at most 512 bytes). It leaves from
; `port`, which is where an answer comes back.
sys_sendto:
	mov rax, 22
	int 0x80
	ret

; recvfrom(port, buffer, ms) -> what came: the sender's address (4 bytes)
; and port (2) in front of the datagram (at most 512 bytes); -1 nothing came
; in time
sys_recvfrom:
	mov rax, 23
	int 0x80
	ret

; print(rdi = address, rsi = length): to the console
print:
	mov rdx, rsi
	mov rsi, rdi
	mov rdi, 1
	jmp sys_write

; print_str(rdi): a NUL-ended string. Returns what write did.
print_str:
	xor rsi, rsi
.len:
	cmp byte [rdi + rsi], 0
	je print
	inc rsi
	jmp .len

newline:
	mov rdi, nl
	jmp print_str

; print_dec(rdi): unsigned, in decimal
print_dec:
	lea rsi, [rel numbuf + 31]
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
	jmp print_number

; print_hex(rdi): 0x and the digits, without leading zeros
print_hex:
	lea rsi, [rel numbuf + 31]
	mov byte [rsi], 0
	mov rax, rdi
	mov rcx, 16
.loop:
	xor rdx, rdx
	div rcx
	add dl, '0'
	cmp dl, '9'
	jbe .digit
	add dl, 'a' - '0' - 10
.digit:
	dec rsi
	mov [rsi], dl
	test rax, rax
	jnz .loop
	dec rsi
	mov byte [rsi], 'x'
	dec rsi
	mov byte [rsi], '0'
	; fall through

; print what ends at numbuf + 31 and starts at rsi
print_number:
	mov rdx, numbuf + 31
	sub rdx, rsi
	mov rdi, rsi
	mov rsi, rdx
	call print
	ret

; yes_no(rdi = a result): "ok" if it is 0 or more, "-1 (refused)" if not
yes_no:
	test rdi, rdi
	js .no
	mov rdi, ok_msg
	jmp print_str
.no:
	mov rdi, refused_msg
	jmp print_str

nl:			db 10, 0
ok_msg:		db "ok", 0
refused_msg:	db "-1 (refused)", 0
numbuf:		times 32 db 0
