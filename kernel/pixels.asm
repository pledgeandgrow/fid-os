; kernel/pixels.asm — the work on many pixels, in the machine's own
; instructions (pixels.fd copies these bytes to a page and calls them).
;
; Called with rdx at a block of numbers that says what to do; every register
; but rax is as it was after. No stack but a few words, no SSE, nothing of the
; kernel's: so the same block can be given to several processors at once. The
; rows are cut into bands; whoever comes takes the next band that is left, and
; goes when there is none. It has no loop that waits.
;
; The block (each number 8 bytes):
;   0 what   8 dst   16 its bytes a row   24 src   32 its bytes a row
;   40 pixels a row   48 rows   56 colour   64 a third place (what the screen
;   has; the mask)   72 its bytes a row   80 bands   88 the next band
;   96 bands done   104 rows a band
;   120 1: all is written, changed or not   128 steps of a scaled row (32.32)
;   136 steps of the rows (32.32)
;   512 + 32 b  what band b changed: from column, from row, to column, to row
;               (column: in pixels; to: one past; from row -1: nothing)
; What: 1 fill, 2 copy, 3 show what changed, 4 the same twice as large, 5 a
; colour through a mask of bytes, 6 a colour, `56`, by an amount, `64` of 256,
; 7 three bytes a pixel to four, 8 the same scaled.
;
; Assembled by scripts/build-pixels.sh into kernel/pixels_code.fd.

	bits 64
	org 0

%define B r15
start:
	push rbx
	push rcx
	push rdx
	push rsi
	push rdi
	push rbp
	push r8
	push r9
	push r10
	push r11
	push r12
	push r13
	push r14
	push r15
	pushfq
	cld
	mov B, rdx
next_band:
	mov eax, 1
	lock xadd [B+88], rax
	cmp rax, [B+80]			; (unsigned: a finished block has a huge one)
	jae gone
	mov r14, rax				; the band
	mov rcx, [B+104]
	mov r12, rax
	imul r12, rcx				; its first row
	mov r13, [B+48]
	sub r13, r12
	jle band_done
	cmp r13, rcx
	jle .rows
	mov r13, rcx				; how many
.rows:
	mov rdi, r12
	imul rdi, [B+16]
	add rdi, [B+8]				; dst, at the band
	mov rsi, r12
	imul rsi, [B+32]
	add rsi, [B+24]				; src
	mov r8, r12
	imul r8, [B+72]
	add r8, [B+64]				; the third
	mov rax, [B]
	cmp eax, 1
	je fill
	cmp eax, 2
	je copy
	cmp eax, 3
	je show
	cmp eax, 4
	je show2
	cmp eax, 5
	je mask
	cmp eax, 6
	je shade
	cmp eax, 7
	je three
	cmp eax, 8
	je scaled
band_done:
	lock inc qword [B+96]
	jmp next_band
gone:
	popfq
	pop r15
	pop r14
	pop r13
	pop r12
	pop r11
	pop r10
	pop r9
	pop r8
	pop rbp
	pop rdi
	pop rsi
	pop rdx
	pop rcx
	pop rbx
	xor eax, eax
	ret

; ─── A rectangle of one colour ───
fill:
	mov eax, [B+56]
	mov rbx, rax
	shl rbx, 32
	or rax, rbx
	mov r9, rdi
.row:
	mov rdi, r9
	mov rcx, [B+40]
	mov rdx, rcx
	shr rcx, 1
	rep stosq
	test dl, 1
	jz .next
	mov [rdi], eax
.next:
	add r9, [B+16]
	dec r13
	jnz .row
	jmp band_done

; ─── Rows copied as they are ───
copy:
	mov r9, rdi
	mov r10, rsi
	mov rdx, [B+40]
.row:
	mov rdi, r9
	mov rsi, r10
	mov rcx, rdx
	shr rcx, 1
	rep movsq
	test dl, 1
	jz .next
	mov eax, [rsi]
	mov [rdi], eax
.next:
	add r9, [B+16]
	add r10, [B+32]
	dec r13
	jnz .row
	jmp band_done

; ─── What differs from what the screen has, written to both ───
; rdi the screen, rsi what is wanted, r8 what the screen has, rbx the pair
; of pixels, rdx how many pairs; r9, r10 the columns and r11, rbp the rows
; changed so far
%macro changed 0
	cmp rbx, r9
	jae %%a
	mov r9, rbx
%%a:	cmp r11, -1
	jne %%b
	mov r11, r12
%%b:	lea rbp, [r12+1]
%endmacro
%macro show_begin 0
	mov r9, 0x7FFFFFFF
	xor r10d, r10d
	mov r11, -1
	xor ebp, ebp
%endmacro
%macro show_end 0
	mov rax, r14
	shl rax, 5
	lea rax, [B+rax+512]
	add r9, r9
	add r10, r10
	mov [rax], r9
	mov [rax+8], r11
	mov [rax+16], r10
	mov [rax+24], rbp
	jmp band_done
%endmacro

show:
	show_begin
.row:
	xor ebx, ebx
	mov rdx, [B+40]
	shr rdx, 1
	cmp qword [B+120], 0
	jne .every
.scan:
	lea rax, [rbx+4]
	cmp rax, rdx
	ja .one
	mov rax, [rsi+rbx*8]
	xor rax, [r8+rbx*8]
	mov rcx, [rsi+rbx*8+8]
	xor rcx, [r8+rbx*8+8]
	or rax, rcx
	mov rcx, [rsi+rbx*8+16]
	xor rcx, [r8+rbx*8+16]
	or rax, rcx
	mov rcx, [rsi+rbx*8+24]
	xor rcx, [r8+rbx*8+24]
	or rax, rcx
	jnz .one
	add rbx, 4
	jmp .scan
.one:
	cmp rbx, rdx
	jae .odd
	mov rax, [rsi+rbx*8]
	cmp rax, [r8+rbx*8]
	jne .run
	inc rbx
	test bl, 3
	jz .scan
	jmp .one
.run:
	changed
.more:
	mov [r8+rbx*8], rax
	mov [rdi+rbx*8], rax
	inc rbx
	cmp rbx, rdx
	jae .ran
	mov rax, [rsi+rbx*8]
	cmp rax, [r8+rbx*8]
	jne .more
.ran:
	cmp rbx, r10
	jbe .one
	mov r10, rbx
	jmp .one
.every:
	changed
	push rsi
	push rdi
	mov rcx, rdx
	rep movsq
	pop rdi
	pop rsi
	push rsi
	push rdi
	mov rdi, r8
	mov rcx, rdx
	rep movsq
	pop rdi
	pop rsi
	mov rbx, rdx
	cmp rbx, r10
	jbe .odd
	mov r10, rbx
.odd:
	test qword [B+40], 1
	jz .next
	mov eax, [rsi+rdx*8]
	cmp qword [B+120], 0
	jne .odd2
	cmp eax, [r8+rdx*8]
	je .next
.odd2:
	mov rbx, rdx
	changed
	mov [r8+rdx*8], eax
	mov [rdi+rdx*8], eax
	lea r10, [rdx+1]
.next:
	add rsi, [B+32]
	add rdi, [B+16]
	add r8, [B+72]
	inc r12
	dec r13
	jnz .row
	show_end

; The same, each pixel two by two on the screen (dst's bytes a row are those
; of two of the screen's rows; the half of it leads to the second)
show2:
	show_begin
.row:
	xor ebx, ebx
	mov rdx, [B+40]
	shr rdx, 1
.one:
	cmp rbx, rdx
	jae .odd
	mov rax, [rsi+rbx*8]
	cmp qword [B+120], 0
	jne .put
	cmp rax, [r8+rbx*8]
	jne .put
	inc rbx
	jmp .one
.put:
	changed
	mov [r8+rbx*8], rax
	push rbx
	push rdx
	mov rdx, [B+16]
	shr rdx, 1
	add rdx, rdi				; the second row
	shl rbx, 4
	mov ecx, eax
	push rax
	mov rax, rcx
	shl rax, 32
	or rcx, rax
	mov [rdi+rbx], rcx
	mov [rdx+rbx], rcx
	pop rax
	shr rax, 32
	mov rcx, rax
	shl rcx, 32
	or rax, rcx
	mov [rdi+rbx+8], rax
	mov [rdx+rbx+8], rax
	pop rdx
	pop rbx
	inc rbx
	cmp rbx, r10
	jbe .one
	mov r10, rbx
	jmp .one
.odd:
	test qword [B+40], 1
	jz .next
	mov eax, [rsi+rdx*8]
	cmp qword [B+120], 0
	jne .odd2
	cmp eax, [r8+rdx*8]
	je .next
.odd2:
	mov rbx, rdx
	changed
	mov [r8+rdx*8], eax
	mov rcx, rax
	shl rcx, 32
	or rax, rcx
	shl rbx, 4
	mov [rdi+rbx], rax
	mov rcx, [B+16]
	shr rcx, 1
	add rcx, rdi
	mov [rcx+rbx], rax
	lea r10, [rdx+1]
.next:
	add rsi, [B+32]
	add rdi, [B+16]
	add r8, [B+72]
	inc r12
	dec r13
	jnz .row
	show_end

; ─── A colour through a mask: 0 leaves a pixel, 255 is the colour ───
; Red and blue together, sixteen bits apart; the division by 255 is exact
; to the nearest
mask:
	mov r9d, [B+56]
	mov r10d, r9d
	and r9d, 0xFF00FF			; red and blue of it
	shr r10d, 8
	and r10d, 0xFF				; green
.row:
	xor ebx, ebx
	mov rdx, [B+40]
.pixel:
	cmp rbx, rdx
	jae .next
	movzx eax, byte [r8+rbx]
	test eax, eax
	jz .skip
	cmp eax, 255
	je .full
	mov ecx, 255
	sub ecx, eax				; what is left of what is there
	mov r11d, r9d
	imul r11d, eax
	mov ebp, [rdi+rbx*4]
	mov esi, ebp
	and ebp, 0xFF00FF
	imul ebp, ecx
	add r11d, ebp
	add r11d, 0x800080
	mov ebp, r11d
	shr ebp, 8
	and ebp, 0xFF00FF
	add r11d, ebp
	shr r11d, 8
	and r11d, 0xFF00FF
	shr esi, 8
	and esi, 0xFF
	imul esi, ecx
	imul eax, r10d
	lea esi, [rsi+rax+128]
	mov eax, esi
	shr eax, 8
	add esi, eax
	and esi, 0xFF00
	or esi, r11d
	mov [rdi+rbx*4], esi
	inc rbx
	jmp .pixel
.full:
	mov eax, [B+56]
	mov [rdi+rbx*4], eax
.skip:
	inc rbx
	jmp .pixel
.next:
	add rdi, [B+16]
	add r8, [B+72]
	dec r13
	jnz .row
	jmp band_done

; ─── A colour over a rectangle, the same amount everywhere (of 256) ───
shade:
	mov r9d, [B+56]
	mov r10d, r9d
	and r9d, 0xFF00FF
	and r10d, 0xFF00
	mov eax, [B+64]
	mov ecx, 256
	sub ecx, eax
	imul r9, rax				; (64 bits: red times 256 does not fit in 32)
	imul r10, rax
	mov rdx, [B+40]
.row:
	xor ebx, ebx
.pixel:
	mov eax, [rdi+rbx*4]
	mov ebp, eax
	and eax, 0xFF00FF
	and ebp, 0xFF00
	imul rax, rcx
	imul rbp, rcx
	add rax, r9
	add rbp, r10
	shr rax, 8
	shr rbp, 8
	and eax, 0xFF00FF
	and ebp, 0xFF00
	or eax, ebp
	mov [rdi+rbx*4], eax
	inc rbx
	cmp rbx, rdx
	jb .pixel
	add rdi, [B+16]
	dec r13
	jnz .row
	jmp band_done

; ─── Pixels of three bytes (red first) to pixels of the screen ───
three:
	mov rdx, [B+40]
.row:
	xor ebx, ebx
	mov r9, rsi
.pixel:
	movzx eax, word [r9]		; red, green
	movzx ecx, byte [r9+2]		; (three bytes read, not four)
	xchg al, ah
	shl eax, 8
	or eax, ecx
	mov [rdi+rbx*4], eax
	add r9, 3
	inc rbx
	cmp rbx, rdx
	jb .pixel
	add rdi, [B+16]
	add rsi, [B+32]
	dec r13
	jnz .row
	jmp band_done

; The same, of another size: the nearest pixel
scaled:
	mov rdx, [B+40]
	mov r10, [B+128]
.row:
	mov rsi, r12
	imul rsi, [B+136]
	shr rsi, 32
	imul rsi, [B+32]
	add rsi, [B+24]				; the row it comes from
	xor ebx, ebx
	xor r11d, r11d
.pixel:
	mov rax, r11
	shr rax, 32
	lea rax, [rax+rax*2]
	lea r9, [rsi+rax]
	movzx eax, word [r9]
	movzx ecx, byte [r9+2]
	xchg al, ah
	shl eax, 8
	or eax, ecx
	mov [rdi+rbx*4], eax
	add r11, r10
	inc rbx
	cmp rbx, rdx
	jb .pixel
	add rdi, [B+16]
	inc r12
	dec r13
	jnz .row
	jmp band_done
