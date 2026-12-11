#!/bin/bash
# stable-check.sh — what "stable" means for this tree, as a script.
#
# A tree is stable when the whole regression (scripts/qemu-regress.sh, every
# case) has passed twice in a row on one and the same copy of the tree, with
# nothing changed in that copy between the two runs or since. One clean run
# says that the tree passed once; a fault fixed after a run leaves a tree
# that has not run yet. So the copy is made once (freeze), the whole
# regression runs in it twice (run), and the verdict says whether both runs
# were clean and the copy is still what ran (verdict). A checkpoint is
# committed only of a tree with that verdict, and only while the working tree
# still is that content (same).
#
# Usage:
#   bash scripts/stable-check.sh freeze DIR    the tree as it is, copied to DIR/tree; says its digest
#   bash scripts/stable-check.sh run DIR N     the whole regression, once, in DIR/tree (logs in DIR/run-N)
#   bash scripts/stable-check.sh verdict DIR   exit 0 when the copy is stable; else why not
#   bash scripts/stable-check.sh same DIR      exit 0 when the working tree is the copy's content
#
#   DIR is outside the repository (the suite builds in its own build/
#   directory, and the compiler cannot write a path of WSL's). A whole run is
#   about an hour and a quarter on an idle machine: run it in the background.
#   FID, where the compiler is (else ../p-lang/release/fid, then fid on the
#   PATH, as the suite looks for it); BOOT as the suite knows it.
#
# The copy is what git knows in the working tree (files tracked, or untracked
# and not ignored), carriage returns out of its text files (the repository
# holds LF), without __pycache__ directories. It is not a git repository:
# nothing can be merged into it. Its digest is taken over every file of it
# but the suite's own build directory and the keys its tests generate
# (scripts/tests/tlspki, scripts/tests/sshhostkey.pem), so that a run cannot
# change what it says of the tree.
#
# One emulator at a time: run waits, up to WAIT seconds (1800), until no
# other regression, test or QEMU is running on either side of a Windows host.
set -u

case "$(uname -s)" in MINGW*|MSYS*|CYGWIN*) HOST=windows; PY="${PYTHON:-python}" ;; *) HOST=other; PY="${PYTHON:-python3}" ;; esac
NL=$'\n'
# Of the tree the script is in (the repository, or the copy: run and verdict
# may be asked of the copy's own script)
cd "$(dirname "$0")/.." || exit 2

# The files of the working tree that go into a copy
tree_files() { git ls-files -co --exclude-standard | grep -v '__pycache__/'; }

# The digest of a copy: its files' names and contents, in order
digest() {
  ( cd "$1/tree" 2>/dev/null || exit 1
    find . -type f ! -path './build/*' ! -path '*/__pycache__/*' \
                 ! -path './scripts/tests/tlspki/*' ! -name sshhostkey.pem -print0 \
      | LC_ALL=C sort -z | xargs -0 sha256sum | sha256sum | cut -c1-16 )
}

# 0 when no other emulator, regression or test is running (two looks in a
# row, five seconds apart: one is started by a script an instant before)
others() {
  if [ "$HOST" = windows ]; then
    ps -ef 2>/dev/null | grep -E "scripts/qemu-(regress|try|boot-test)\.sh" | grep -v grep | wc -l
  else
    pgrep -f "scripts/qemu-(regress|try|boot-test)\.sh" | grep -v -x "$$" | wc -l
  fi
}
qemus() {
  if [ "$HOST" = windows ]; then
    wsl ${WSL_DISTRO:+-d "$WSL_DISTRO"} -e sh -c 'ps -eo args | grep -c "[q]emu-system"' 2>/dev/null | tr -d '\r '
  else
    pgrep -c qemu-system || true
  fi
}
quiet() {
  local w=0 q=0
  while [ $w -lt "${WAIT:-1800}" ]; do
    if [ "$(others)" != 0 ] || [ "$(qemus)" != 0 ]; then q=0; else q=$((q + 1)); [ $q -ge 2 ] && return 0; fi
    sleep 5; w=$((w + 5))
  done
  return 1
}

# The lines of a run's log that say what became of it
run_ok() { grep -c '^ok ' "$1/run.log" 2>/dev/null || true; }
run_bad() { grep -c '^FAIL' "$1/run.log" 2>/dev/null || true; }

freeze() {
  local dir=$1 n=0 fid=""
  [ -e "$dir/tree" ] && { echo "stable-check: $dir/tree is there already: give a new directory"; return 2; }
  mkdir -p "$dir/tree" || return 2
  tree_files > "$dir/files.txt" || return 2
  local f
  while IFS= read -r f; do
    [ -f "$f" ] || continue
    mkdir -p "$dir/tree/$(dirname "$f")" || return 2
    cp "$f" "$dir/tree/$f" || return 2
    n=$((n + 1))
  done < "$dir/files.txt"
  # Carriage returns out of the text files, in bytes (a file whose first
  # 8000 bytes hold no NUL is text, as to git): an image, a key or a program
  # is left as it is
  "$PY" -B - "$dir" <<'PYEOF'
import os
import sys

t = sys.argv[1]
base = t + '/tree/'
done = 0
for line in open(t + '/files.txt', encoding='utf-8').read().splitlines():
    p = base + line
    if not os.path.isfile(p):
        continue
    b = open(p, 'rb').read()
    if b'\0' in b[:8000]:
        continue
    if b'\r\n' in b:
        open(p, 'wb').write(b.replace(b'\r\n', b'\n'))
        done += 1
print('carriage returns out of %d text files' % done)
PYEOF
  find "$dir/tree" -name '__pycache__' -type d -prune -exec rm -rf {} + 2>/dev/null
  # Where the compiler is, for the runs (the copy has no sibling p-lang)
  fid="${FID:-}"
  if [ -z "$fid" ]; then
    for f in ../p-lang/release/fid.exe ../p-lang/release/fid; do
      [ -x "$f" ] && { fid="$(cd "$(dirname "$f")" && pwd)/$(basename "$f")"; break; }
    done
  fi
  [ -n "$fid" ] || fid="$(command -v fid || true)"
  [ -n "$fid" ] && [ -x "$fid" ] || { echo "stable-check: no compiler found (set FID)"; return 2; }
  printf '%s\n' "$fid" > "$dir/fid.txt"
  echo "copied $n files to $dir/tree; the compiler $fid"
  echo "digest $(digest "$dir")"
}

run() {
  local dir=$1 n=$2 w rc d0 d1
  [ -d "$dir/tree" ] || { echo "stable-check: no copy in $dir (freeze first)"; return 2; }
  [ -f "$dir/fid.txt" ] || { echo "stable-check: $dir/fid.txt is not there (freeze first)"; return 2; }
  w="$dir/run-$n"
  [ -e "$w" ] && { echo "stable-check: $w is there already: give another number"; return 2; }
  mkdir -p "$w" || return 2
  quiet || { echo "stable-check: another emulator kept running (${WAIT:-1800} s waited)"; return 3; }
  d0=$(digest "$dir")
  echo "started $(date '+%F %T'); digest $d0" > "$w/done"
  ( cd "$dir/tree" && FID="$(cat "$dir/fid.txt")" BOOT="${BOOT:-30}" bash scripts/qemu-regress.sh > "$w/run.log" 2>&1 )
  rc=$?
  d1=$(digest "$dir")
  echo "ended $(date '+%F %T'); rc=$rc; digest after $d1" >> "$w/done"
  # What each case printed, kept: the suite's own logs are written over by its next run
  mkdir -p "$w/logs"
  cp "$dir"/tree/build/regress/*.log "$dir"/tree/build/regress/*.qemu "$w/logs/" 2>/dev/null
  grep -E '^(ok|FAIL|regress:)' "$w/run.log" >> "$w/done"
  echo "run $n in $dir: $(tail -n 1 "$w/done")"
  return "$rc"
}

verdict() {
  local dir=$1 why="" runs=0 clean=0 w want d a b rc ok bad name
  [ -d "$dir/tree" ] || { echo "stable-check: no copy in $dir"; return 2; }
  want=$(cd "$dir/tree" && bash scripts/qemu-regress.sh -l | wc -l)
  d=$(digest "$dir")
  for w in "$dir"/run-*; do
    [ -f "$w/done" ] && [ -f "$w/run.log" ] || continue
    name=$(basename "$w")
    runs=$((runs + 1))
    a=$(sed -n 's/^started .*; digest //p' "$w/done")
    b=$(sed -n 's/^ended .*; digest after //p' "$w/done")
    rc=$(sed -n 's/^ended .* rc=\([0-9]*\);.*/\1/p' "$w/done")
    ok=$(run_ok "$w"); bad=$(run_bad "$w")
    if [ -z "$rc" ]; then why="$why$name: it did not end$NL"; continue; fi
    if [ "$rc" != 0 ]; then why="$why$name: the suite ended with $rc case(s) failed$NL"; fi
    if [ "$ok" -lt "$want" ]; then why="$why$name: $ok of $want cases passed$NL"; fi
    if [ "$bad" != 0 ]; then why="$why$name: $(grep '^FAIL' "$w/run.log" | cut -c1-90 | tr '\n' ';')$NL"; fi
    if [ "$a" != "$d" ] || [ "$b" != "$d" ]; then why="$why$name: the copy is not what ran (digest $a before the run, $b after it, $d now)$NL"; fi
    if [ "$rc" = 0 ] && [ "$ok" -ge "$want" ] && [ "$bad" = 0 ] && [ "$a" = "$d" ] && [ "$b" = "$d" ]; then clean=$((clean + 1)); fi
  done
  if [ "$clean" -ge 2 ]; then
    echo "stable: $clean clean whole run(s) of $want cases on one copy, digest $d, unchanged since ($dir)"
    return 0
  fi
  echo "not stable: $clean clean whole run(s) of $want cases on the copy of digest $d ($dir); two in a row are needed"
  [ -n "$why" ] && printf '%s' "$why"
  return 1
}

same() {
  local dir=$1 f bad=0
  [ -d "$dir/tree" ] || { echo "stable-check: no copy in $dir"; return 2; }
  while IFS= read -r f; do
    [ -f "$f" ] || continue
    if [ ! -f "$dir/tree/$f" ]; then echo "new since the copy was made: $f"; bad=$((bad + 1)); continue; fi
    # Carriage returns aside: the copy has them out
    if ! cmp -s <(tr -d '\r' < "$f") <(tr -d '\r' < "$dir/tree/$f"); then
      echo "changed since the copy was made: $f"; bad=$((bad + 1))
    fi
  done < <(tree_files)
  while IFS= read -r f; do
    [ -f "$f" ] && [ ! -f "$dir/tree/$f" ] && { echo "not in the copy: $f"; bad=$((bad + 1)); }
  done < "$dir/files.txt"
  if [ "$bad" = 0 ]; then echo "the working tree is the content of the copy in $dir"; return 0; fi
  echo "$bad file(s) differ between the working tree and the copy in $dir"
  return 1
}

case "${1:-}" in
  freeze)  shift; [ $# -ge 1 ] || { sed -n '2,34p' "$0"; exit 2; }; freeze "$1" ;;
  run)     shift; [ $# -ge 2 ] || { sed -n '2,34p' "$0"; exit 2; }; run "$1" "$2" ;;
  verdict) shift; [ $# -ge 1 ] || { sed -n '2,34p' "$0"; exit 2; }; verdict "$1" ;;
  same)    shift; [ $# -ge 1 ] || { sed -n '2,34p' "$0"; exit 2; }; same "$1" ;;
  *) sed -n '2,34p' "$0"; exit 2 ;;
esac
