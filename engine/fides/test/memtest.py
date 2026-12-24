# memtest.py — the form of mem for Fides OS (engine/fides/mem.fd) tried on
# the host.
#
#   python -I -B engine/fides/test/memtest.py [<fid.exe that has the standard library>]
#
# A module is looked for from the directory of the root main file
# (tools/buildtool.py says the same), so the three files are put in a
# directory of their own for the build: mem.fd as it is, os_fake.fd as its
# os (os_brk answered from a block of the host's), memtest_main.fd as the
# root; the hosted compiler builds them into one program, which is run once.
# Exit 0 when all passed; what it says is shown either way.
#
#   KEEP=1   leaves the directory and what the compiler put beside it

import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
FIDES = os.path.dirname(HERE)
FID_DEFAULT = os.path.join(FIDES, '..', '..', '..', 'p-lang', 'release', 'fid.exe')


def main():
    args = sys.argv[1:]
    fid = args[0] if args else FID_DEFAULT
    if not os.path.exists(fid):
        print(__doc__)
        print('memtest.py: no compiler at %s (give one as the argument)' % fid)
        return 2
    work = tempfile.mkdtemp(prefix='memtest-')
    try:
        shutil.copyfile(os.path.join(FIDES, 'mem.fd'), os.path.join(work, 'mem.fd'))
        shutil.copyfile(os.path.join(HERE, 'os_fake.fd'), os.path.join(work, 'os.fd'))
        shutil.copyfile(os.path.join(HERE, 'memtest_main.fd'), os.path.join(work, 'main.fd'))
        exe = os.path.join(work, 'memtest.exe')
        r = subprocess.run([fid, 'emit', 'main.fd', '-o', 'memtest.exe'],
                           cwd=work, capture_output=True, text=True, errors='replace')
        if r.returncode != 0 or not os.path.exists(exe):
            said = [ln for ln in (r.stdout + r.stderr).splitlines() if 'rror' in ln]
            print('memtest.py: the test does not build:\n  ' + '\n  '.join(said[:15]))
            return 1
        r = subprocess.run([exe], capture_output=True, text=True, errors='replace')
        sys.stdout.write(r.stdout)
        sys.stderr.write(r.stderr)
        return r.returncode
    finally:
        if not os.environ.get('KEEP'):
            subprocess.run([sys.executable, '-I', '-c',
                            'import shutil,sys; shutil.rmtree(sys.argv[1], ignore_errors=True)', work])


if __name__ == '__main__':
    sys.exit(main())
