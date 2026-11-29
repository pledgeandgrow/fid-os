; kernel/ap_trampoline.asm — how an application processor comes up
;
; The bootstrap processor (smp.fd) copies these bytes to the page at 0x8000,
; fills in the three words at the end, and points a STARTUP IPI at that page.
; The processor starts executing them in real mode at 0x8000. They take it to
; long mode on the kernel's own page tables and the kernel's IDT, and call
; the address at `target` as the kernel's compiler expects a call: rcx the
; environment, rdx the argument, and 32 bytes of shadow space above the
; return address. The function does not return.
;
; It keeps its own GDT, laid out as the kernel needs it: the IDT is the
; kernel's, and every gate in it selects code segment 0x08, so 0x08 has to be
; the 64-bit code segment here too, or an interrupt would land the processor
; in compatibility mode. The 32-bit code it runs on the way in gets another
; selector. There is no TSS: nothing runs in ring 3 on this processor.
; Assembled by scripts/build-ap.sh, which writes the bytes into
; kernel/ap_trampoline.fd.
;
;   nasm -f bin -o build/ap_trampoline.bin kernel/ap_trampoline.asm
	bits 16
	org 0x8000

start:
	cli
	xor ax, ax
	mov ds, ax
	mov ss, ax
	mov sp, 0x7000			; a stack under this page, for as long as one is needed
	o32 lgdt [gdt_desc]
	mov eax, cr0
	or eax, 1				; protected mode
	mov cr0, eax
	jmp 0x18:protect			; 32-bit code, on the way in

	bits 32
protect:
	mov ax, 0x10
	mov ds, ax
	mov es, ax
	mov ss, ax
	mov fs, ax
	mov gs, ax
	mov eax, [pml4]
	mov cr3, eax
	mov eax, cr4
	or eax, 0x20			; PAE
	mov cr4, eax
	mov ecx, 0xC0000080		; EFER
	rdmsr
	or eax, 0x100			; long mode
	wrmsr
	mov eax, cr0
	or eax, 0x80000000		; with paging on, it begins
	mov cr0, eax
	jmp 0x08:long_mode		; and the 64-bit code segment completes it

	bits 64
long_mode:
	mov rsp, [stack]
	lidt [idt_desc]
	mov rcx, 0
	mov rdx, [cpu_num]
	mov rax, [target]
	call rax
	hlt
	jmp $

	align 8
gdt:
	dq 0
	dq 0x00AF9A000000FFFF		; 0x08: 64-bit code, the selector of the IDT's gates
	dq 0x00CF92000000FFFF		; 0x10: data
	dq 0x00CF9A000000FFFF		; 0x18: 32-bit code, for the way in
gdt_end:
gdt_desc:
	dw gdt_end - gdt - 1
	dd gdt

idt_desc:
	dw 0x0FFF
	dq 0x1000				; the kernel's IDT, where the boot code put it

; What the bootstrap processor fills in
pml4:	dd 0x70000				; the kernel's page tables
cpu_num: dq 0					; the argument: the processor's number
stack:	dq 0					; the top of its own stack
target:	dq 0					; the kernel function to call
