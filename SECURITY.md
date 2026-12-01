# Security policy

State on December 1, 2026.

## Supported versions

None. Nothing has been released: the kernel is developed on the `main` branch,
nothing is run on hardware other than an emulator, and no build of it is
signed. There is nothing to be supported yet.

## What counts as a security fault

`docs/threat-model.md` says what the system tries to protect and from whom. A
fault is a way to defeat one of those, for example:

- a program in ring 3 reaching memory that is not its own, or what it was not
  granted;
- a packet that makes the kernel fault, or leave the machine where the
  firewall or the kill-switch says nothing leaves;
- something of the user's left in memory or on a disk after power-off where
  the documentation says it is not;
- a command doing something else than `docs/command-reference.md` says.

## What does not count, today

These are known and written down, not faults to report:

- the names that promise more than the code (the threat model's list, and the
  command reference's);
- kernel modules not isolated from one another;
- Secure Boot off, an unsigned loader and kernel;
- anything that needs physical access to a running machine.

## How to report

**There is no address yet.** Until the maintainers publish one, do not put
the details of a fault in a public issue: open an issue that says what it
concerns and that you have details, and wait to be asked where to send them.

## What to expect

The project is small and unpaid: a report will be read, and answered, but
there is no period fixed for a fix, and no bounty.
