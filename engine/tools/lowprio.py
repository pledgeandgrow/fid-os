# lowprio.py <command...> — run a command at the idle priority class.
#
#   python -I -B tools/lowprio.py python -I -B tools/buildtool.py <fid.exe> . parsedump
#
# Why (December 18, 2026): the emulator this host shares with other sessions
# slows down while something compiles beside it, and a case's cap in time
# then cuts its output. The children of this process inherit the idle class,
# so the build takes only the processor time the emulator leaves: the
# compiler, the assembler and the linker of one build. A kernel's build is
# still never made beside a run that counts.
#
# (The handle of the current process is -1: ctypes must be told it is a
# pointer-sized value, or the call is made with half of it.)
import ctypes
import subprocess
import sys

IDLE_PRIORITY_CLASS = 0x40

if len(sys.argv) < 2:
    print(__doc__)
    return_code = 2
else:
    kernel32 = ctypes.WinDLL('kernel32', use_last_error=True)
    kernel32.GetCurrentProcess.restype = ctypes.c_void_p
    kernel32.SetPriorityClass.argtypes = [ctypes.c_void_p, ctypes.c_uint32]
    kernel32.SetPriorityClass.restype = ctypes.c_int
    kernel32.GetPriorityClass.argtypes = [ctypes.c_void_p]
    kernel32.GetPriorityClass.restype = ctypes.c_uint32
    me = kernel32.GetCurrentProcess()
    if not kernel32.SetPriorityClass(me, IDLE_PRIORITY_CLASS):
        print('lowprio: the priority class was not set (error %d)' % ctypes.get_last_error())
    return_code = subprocess.call(sys.argv[1:])
sys.exit(return_code)
