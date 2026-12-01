; kernel/s3_wake.asm — ACPI S3 suspend & real-mode resume trampoline (at 0x9000)
;
; Firmware jumps to 0x9000 (FACS Firmware_Waking_Vector, real mode 0900:0000)
; on S3 wakeup. This stub transitions 16-bit real -> 32-bit protected ->
; 64-bit long mode, restores the BSP's CR0/CR4/GDT/TR/IDT/callee-saved
; registers/RSP/RFLAGS, and returns 0 from s3_go() as if the call just
; finished.
;
; Entry points (fixed offsets relative to 0x9000):
;   0x9000         wake_real (16-bit real mode: FACS Firmware_Waking_Vector)
;   0x9000 + 0x100 s3_go     (64-bit: save state, write PM1_CNT, wait; returns
;                             0 on S3 wakeup or -1 if hardware did not sleep)
;
; Parameter & save block (fixed offsets relative to 0x9000):
;   +0x200  pm1a_cnt (u16)   +0x202  val_a (u16)
;   +0x204  pm1b_cnt (u16)   +0x206  val_b (u16)
;   +0x208  pm1a_sts (u16)   +0x20A  pad
;   +0x210.. saved CPU state (filled by s3_go before writing PM1_CNT)

	bits 16
	org 0x9000

wake_real:
	cli
	cld
	xor ax, ax
	mov ds, ax
	mov es, ax
	mov ss, ax
	mov sp, 0x9FF0
	o32 lgdt [tmp_gdt_desc]
	mov eax, cr0
	or eax, 1
	mov cr0, eax
	jmp 0x18:wake_pm32

	bits 32
wake_pm32:
	mov ax, 0x10
	mov ds, ax
	mov es, ax
	mov ss, ax
	mov fs, ax
	mov gs, ax
	mov eax, [save_cr3]
	mov cr3, eax
	mov eax, cr4
	or eax, 0x20				; PAE
	mov cr4, eax
	mov ecx, 0xC0000080			; IA32_EFER
	rdmsr
	or eax, 0x100				; LME
	wrmsr
	mov eax, cr0
	or eax, 0x80000001			; PE | PG
	mov cr0, eax
	jmp 0x08:wake_lm64

	bits 64
wake_lm64:
	; Restore CR0 & CR4 (re-enabling SSE/OSFXSR/etc.)
	mov rax, [rel save_cr0]
	mov cr0, rax
	mov rax, [rel save_cr4]
	mov cr4, rax
	; Restore the kernel's own GDT and reload segments
	lgdt [rel save_gdtr]
	mov ax, 0x10
	mov ds, ax
	mov es, ax
	mov ss, ax
	mov fs, ax
	mov gs, ax
	push qword 0x08
	lea rax, [rel .cs_ok]
	push rax
	retfq
.cs_ok:
	; Restore TSS (clear the busy bit in its GDT descriptor first)
	movzx eax, word [rel save_tr]
	test eax, eax
	jz .no_tr
	mov rdx, [rel save_gdtr + 2]
	and eax, 0xFFF8
	and byte [rdx + rax + 5], 0xFD
	ltr word [rel save_tr]
.no_tr:
	lidt [rel save_idtr]
	; Restore callee-saved registers, RSP, and RFLAGS (keeping IF=0)
	mov rbx, [rel save_rbx]
	mov rbp, [rel save_rbp]
	mov rdi, [rel save_rdi]
	mov rsi, [rel save_rsi]
	mov r12, [rel save_r12]
	mov r13, [rel save_r13]
	mov r14, [rel save_r14]
	mov r15, [rel save_r15]
	mov rsp, [rel save_rsp]
	mov rax, [rel save_rflags]
	and rax, ~0x200
	push rax
	popfq
	xor eax, eax				; 0 = woke from S3
	ret

	align 8
tmp_gdt:
	dq 0
	dq 0x00AF9A000000FFFF			; 0x08: 64-bit code
	dq 0x00CF92000000FFFF			; 0x10: data
	dq 0x00CF9A000000FFFF			; 0x18: 32-bit code
tmp_gdt_end:
tmp_gdt_desc:
	dw tmp_gdt_end - tmp_gdt - 1
	dd tmp_gdt

; Pad to fixed offset 0x180 for s3_go
	times 0x180 - ($ - $$) db 0x90

	bits 64
s3_go:
	cli
	pushfq
	pop rax
	mov [rel save_rflags], rax
	mov [rel save_rbx], rbx
	mov [rel save_rbp], rbp
	mov [rel save_rdi], rdi
	mov [rel save_rsi], rsi
	mov [rel save_r12], r12
	mov [rel save_r13], r13
	mov [rel save_r14], r14
	mov [rel save_r15], r15
	mov [rel save_rsp], rsp
	mov rax, cr0
	mov [rel save_cr0], rax
	mov rax, cr3
	mov [rel save_cr3], eax
	mov rax, cr4
	mov [rel save_cr4], rax
	sgdt [rel save_gdtr]
	sidt [rel save_idtr]
	str word [rel save_tr]
	; Clear WAK_STS (bit 15) in PM1a_STS before entering sleep
	movzx edx, word [rel pm1a_sts]
	test edx, edx
	jz .no_sts
	mov ax, 0x8000
	out dx, ax
.no_sts:
	wbinvd
	; Request S3 sleep on PM1a_CNT (and PM1b_CNT if present)
	movzx edx, word [rel pm1a_cnt]
	mov ax, word [rel val_a]
	out dx, ax
	movzx edx, word [rel pm1b_cnt]
	test edx, edx
	jz .wait
	mov ax, word [rel val_b]
	out dx, ax
.wait:
	; Give chipset time to enter S3; if we survive the loop, S3 did not take
	mov ecx, 0x2000000
.spin:
	pause
	dec ecx
	jnz .spin
	mov rax, [rel save_rflags]
	and rax, ~0x200
	push rax
	popfq
	mov rax, -1
	ret

; Pad to fixed offset 0x280 for parameters & save state
	times 0x280 - ($ - $$) db 0

pm1a_cnt:	dw 0
val_a:		dw 0
pm1b_cnt:	dw 0
val_b:		dw 0
pm1a_sts:	dw 0
		dw 0
		dd 0
save_cr3:	dd 0
save_tr:	dw 0
		dw 0
save_cr0:	dq 0
save_cr4:	dq 0
save_gdtr:	times 16 db 0
save_idtr:	times 16 db 0
save_rbx:	dq 0
save_rbp:	dq 0
save_rdi:	dq 0
save_rsi:	dq 0
save_r12:	dq 0
save_r13:	dq 0
save_r14:	dq 0
save_r15:	dq 0
save_rsp:	dq 0
save_rflags:	dq 0
