#!/bin/bash
# mklinux.sh — a disk with a small Linux on it, for kernel/linux.fd: an ext4
# volume holding programs of the Linux this runs in (as they are, with the
# loader and the libraries they name) and the test programs of
# scripts/tests/linux, built here by its gcc.
# Usage (inside Linux, or WSL): mklinux.sh <image> <folder of the test programs' sources> [size in MB]
# Nothing is downloaded: what is not installed here is left out and said.
set -e
img=$1; src=$2; size=${3:-64}
root=$(mktemp -d); trap 'rm -rf "$root"' EXIT
r=$root/vol; lib=$r/usr/lib/x86_64-linux-gnu
mkdir -p "$r/usr/bin" "$lib" "$r/usr/lib64" "$r/etc"
ln -s usr/bin "$r/bin"; ln -s usr/lib "$r/lib"; ln -s usr/lib64 "$r/lib64"
ln -s ../lib/x86_64-linux-gnu/ld-linux-x86-64.so.2 "$r/usr/lib64/ld-linux-x86-64.so.2"
for b in ls cat dash wc head uname sort grep date seq sleep curl wget nc openssl; do
  p=$(readlink -f "$(command -v $b)") && cp "$p" "$r/usr/bin/$b" || echo "left out: $b"
done
ln -s dash "$r/usr/bin/sh"
gcc -O1 -o "$r/usr/bin/hello" "$src/hello.c"
gcc -O1 -static-pie -o "$r/usr/bin/hello-static" "$src/hello.c"
gcc -O1 -no-pie -o "$r/usr/bin/hello-fixed" "$src/hello.c"
gcc -O1 -w -o "$r/usr/bin/signals" "$src/signals.c"
gcc -O1 -w -pthread -o "$r/usr/bin/threads" "$src/threads.c"
for t in sockets events inet hostile manycores shared files; do gcc -O1 -w -pthread -o "$r/usr/bin/$t" "$src/$t.c"; done
gcc -O1 -w -static-pie -o "$r/usr/bin/traps" "$src/traps.c"
for b in "$r"/usr/bin/*; do ldd "$b" 2>/dev/null | grep -o '/[^ ]*' || true; done | sort -u |
  while read -r l; do cp -L "$l" "$lib/"; done
echo 'root:x:0:0:root:/:/bin/sh' > "$r/etc/passwd"
echo '127.0.0.1 localhost' > "$r/etc/hosts"
echo 'hosts: files dns' > "$r/etc/nsswitch.conf"
[ -f "$src/../tlspki/a.pem" ] && cp "$src/../tlspki/a.pem" "$r/etc/testroot.pem"
mkdir -p "$r/etc/ssl/certs"; [ -f /etc/ssl/certs/ca-certificates.crt ] && cp /etc/ssl/certs/ca-certificates.crt "$r/etc/ssl/certs/"
echo 'nothing here but text' > "$r/etc/motd"
cat > "$r/usr/bin/try.sh" <<'END'
#!/bin/sh
echo script $1
for i in 1 2 3; do echo n$i; done | wc -l
seq 1 20 | sort -rn | head -2
x=$(cat /etc/motd | grep -c text); echo "found $x"
echo kept > /tmp/note; cat < /tmp/note
false || echo "status $?"
ls /etc
END
cat > "$r/usr/bin/many.sh" <<'END'
#!/bin/sh
i=0
a=$(date +%s)
while [ $i -lt $1 ]; do uname > /dev/null; i=$((i+1)); done
echo did $i in $(($(date +%s)-a)) s
END
chmod 755 "$r/usr/bin/try.sh" "$r/usr/bin/many.sh"
# A stand-in for the engine of the web, in a WEBKIT.PAK of its own
# (scripts/webpack.py; kernel/pack.fd reads it, the case linuxeng starts it)
e=$root/engine; mkdir -p "$e/opt/webkit/bin" "$e/usr/lib64" "$e/usr/lib/x86_64-linux-gnu" "$e/etc"
ln -s usr/lib "$e/lib"; ln -s usr/lib64 "$e/lib64"
gcc -O1 -w -pthread -o "$e/opt/webkit/bin/fidesweb" "$src/engine.c"
for l in $(ldd "$e/opt/webkit/bin/fidesweb" | grep -o '/[^ ]*'); do cp -L "$l" "$e/usr/lib/x86_64-linux-gnu/"; done
ln -s ../lib/x86_64-linux-gnu/ld-linux-x86-64.so.2 "$e/usr/lib64/ld-linux-x86-64.so.2"
echo 'read from the pack' > "$e/etc/engine.txt"
python3 -B "$src/../../webpack.py" "$e" "$r/WEBKIT.PAK"
rm -f "$img"; truncate -s "${size}M" "$img"
mkfs.ext4 -q -F -L LINUX -d "$r" "$img"
echo "linux image: $img ($size MB, $(du -sm "$r" | cut -f1) MB used)"
