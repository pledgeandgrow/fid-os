# Compiler patch: hardware capabilities

A change to the Fid compiler that the kernel's `use` lines rely on. It is
kept here, as a patch, because the compiler's working tree
(`p-lang`) had hundreds of uncommitted files and builds in flight from other
sessions when it was made, so it was not applied there.

## What it does

`0001-hardware-capabilities.patch` adds four capabilities to the typechecker
(`compiler/typechecker.fd`, 89 lines added, none removed), one for each
kind of hardware a bare-metal intrinsic reaches:

| Capability | Intrinsics |
|------------|------------|
| `Port` | `p_inb`, `p_outb`, `p_inw`, `p_outw`, `p_inl`, `p_outl` |
| `PhysMem` | `p_mem_*`, `p_phys_*`, `p_volatile_*` |
| `Irq` | `p_cli`, `p_sti`, `p_lidt`, `p_idt_set_entry` |
| `Paging` | `p_cr0_write`, `p_cr3_write`, `p_cr4_write`, `p_invlpg`, `p_page_map`, `p_page_unmap`, `p_lgdt`, `p_gdt_set_entry`, `p_enter_user_mode` |

They are checked like `IO` or `Alloc`: only in strict capability mode (a
`use .. with { .. }` somewhere in the program) and never inside `sandbox`.
For these four, a grant belongs to the module it is given to:

- a module may call an intrinsic only if an import of that module lists the
  capability (`use ata with { Port, PhysMem };`); a plain `use ata;`, or an
  empty `with { }`, grants none;
- the module whose program holds the `use` lines (the root) may use what it
  grants, and nothing else.

So the root's import lines are a manifest of what each module is allowed to
touch, and the compiler enforces it:

```
error: Capability error: 'p_cr3_write()' requires 'Paging' capability
       (not granted to module 'vm') (module 'vm', line 180)
    Fix: grant it where that module is imported: `use vm with { Paging }`
```

What it does not do:

- It does not follow calls. A module that calls a function of another
  module is not asked to hold what that function needs. The lines say what
  each module does itself. Making the check follow calls needs a
  per-function summary of the capabilities it needs, computed across the
  call graph the way inferred effects are.
- It is a compile-time check on source. It does not stop kernel code from
  writing a table at run time.

## Applying it

```bash
git -C ../p-lang apply compiler-patch/0001-hardware-capabilities.patch
# then rebuild the compiler so release/fid.exe has it:
cd ../p-lang && ./scripts/build-selfhost.sh      # or the bootstrap you use
# and check the result:
bash compiler-patch/tests/run.sh ../p-lang/release/fid.exe
```

The patch was made against `p-lang`'s working tree on November 28, 2026
(HEAD `37b73c6f` with uncommitted changes to `typechecker.fd`). If
`git apply` reports that a hunk no longer fits, the three insertion points
are: next to `TypeChecker_check_capability` (the table and the check), in
`TypeChecker_collect_capabilities`, and after the `Alloc` check in the
call type-checking.

## The tests

`tests/run.sh <fid>` compiles eight small programs with the compiler it is
given. Three must build and five must be refused with a capability error:

| Case | Expects |
|------|---------|
| `build_no_strict` | no `with` clause anywhere: a function declared `!{}` may do port I/O, raw writes, `cli` and a CR3 switch; nothing is checked |
| `build_granted` | every module, the root included, holds what it uses |
| `build_mid_import` | the grant is on the import of a module that is not the root |
| `refuse_none_granted` | strict mode is on (another import has a grant); the module has none |
| `refuse_wrong_cap` | granted `PhysMem`, uses `Port` |
| `refuse_empty_list` | an empty list on its import |
| `refuse_plain_use` | a plain `use`, while another module was granted the capability |
| `refuse_root_ungranted` | the root uses a capability it grants nowhere |

With a compiler that lacks the patch the five `refuse_*` cases fail, since
everything compiles.

## How it was verified

A compiler was built three times from a copy of `p-lang`'s `compiler/` and
`stdlib/` with the patch applied (`fid emit compiler/main.fd`, about five
minutes each; the six `unresolved label` warnings were the known ones, and
one build died for lack of memory in the building compiler and was simply
run again). Testing mattered: each of the first two builds had a defect
that the tests caught. The first treated every module without a grant as
the root, so a module imported with an empty list could use whatever
another module had been granted. The second lost the grants before the
imported modules were checked, because the compiler collects capabilities
once for the program and once more for every imported module. The patch
here is the third.

With the final build:

| Check | Result |
|-------|--------|
| `tests/run.sh` | 8 of 8 |
| The compiler's own 11 capability tests (`tests/bootstrap/capability`, two diagnostics tests), `fid check` | the same result as with the unpatched compiler |
| The kernel with the grants on its 27 `use` lines | builds; the image is byte for byte the one the unpatched compiler makes |
| The kernel with one grant removed: `serial` without `Port`, `vm` without `Paging`, `isr` without `Irq`, `net` or `kalloc` without `PhysMem` | refused each time, naming the module and the first intrinsic |

Not run: the compiler's full test suite (`fid test`), the bootstrap
fixpoint, and anything under QEMU.

## The kernel side

`kernel/shell.fd` imports every module with its grant:

```fid
use serial with { Port };
use vm with { PhysMem, Paging };
```

A compiler without the patch accepts the names and checks nothing, so the
kernel builds with both. To change what a module may touch, change its
line; the compiler says what is missing.
