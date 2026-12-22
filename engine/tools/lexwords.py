# lexwords.py — the words the engine knows by name, looked at as text: every
# word given to a text comparison with its length, is the length right; every
# word the lexer numbers, does its table give the number.
#
#   python -I -B -X utf8 engine/tools/lexwords.py <engine root>
#
# Why: on December 22, 2026, after the tree of 1,029 of npm's 1,031 files was
# held against acorn's, the word `using` stood in the lexer's table with a
# length of 6 for its 5 letters and `implements` with 11 for its 10, and
# `public` was not in the table at all. No comparison saw it: the tokens were
# right (a name is a name), and no file of the corpus had the words in strict
# code or a `using` declaration. So `var implements = 1` was read in a module,
# and `using x = ...` was no declaration.
#
# Exit 0 when every word is right.
import os
import re
import sys

# the words of the language the lexer must number (every keyword of
# ECMAScript 2025, reserved in every code, in strict code only, or asked
# about by name), in the spelling of the table
KEYWORDS = ('break case catch class const continue debugger default delete do else enum export extends false '
            'finally for function if import in instanceof new null return super switch this throw true try typeof '
            'var void while with '
            'await yield implements interface let package private protected public static '
            'async of get set as from using').split()


def main():
    where = sys.argv[1] if len(sys.argv) > 1 else '.'
    bad = 0
    seen = 0
    # 1. every "<word>" as i64, <n> beside a text comparison: n is the word's bytes
    for name in ('lex.fd', 'lexbase.fd', 'lexlit.fd', 'parse.fd', 'parsebase.fd', 'parsescope.fd',
                 'ast.fd', 'names.fd', 'uni.fd', 'unicode.fd', 'number.fd'):
        path = os.path.join(where, name)
        if not os.path.exists(path):
            continue
        with open(path, encoding='utf-8') as h:
            src = h.read()
        for m in re.finditer(r'"([^"\\]*)" as i64, (\d+)\)', src):
            word, n = m.group(1), int(m.group(2))
            if not word.isalpha():
                continue
            seen += 1
            if len(word.encode('utf-8')) != n:
                bad += 1
                line = src.count('\n', 0, m.start()) + 1
                print('%s:%d: "%s" has %d bytes, the code says %d' % (name, line, word, len(word.encode('utf-8')), n))
    # 2. the lexer's table: a word stands under the number of its letters,
    #    every word of the language gives a number, and a number the table
    #    gives is a word defined
    with open(os.path.join(where, 'lex.fd'), encoding='utf-8') as h:
        table = h.read()
    with open(os.path.join(where, 'lexbase.fd'), encoding='utf-8') as h:
        base = h.read()
    defined = set(re.findall(r'pub const (KW_[A-Z_]+): i64 = \d+', base))
    given = set(re.findall(r'return (KW_[A-Z_]+);', table))
    # the chain `else if n == K {` ... its words: each has K letters
    arms = list(re.finditer(r'\b(?:el)?se if n == (\d+) \{', table))
    longest = 0
    for i, arm in enumerate(arms):
        k = int(arm.group(1))
        longest = max(longest, k)
        end = arms[i + 1].start() if i + 1 < len(arms) else len(table)
        for m in re.finditer(r'lex_text_is\(lx, o, n, "([^"]*)" as i64, (\d+)\)', table[arm.end():end]):
            word, n = m.group(1), int(m.group(2))
            if len(word) != k or n != k:
                bad += 1
                line = table.count('\n', 0, arm.end() + m.start()) + 1
                print('lex.fd:%d: "%s" stands under n == %d and is given %d; it has %d letters'
                      % (line, word, k, n, len(word)))
    guard = re.search(r'if n < 2 \|\| n > (\d+) \{', table)
    if guard and int(guard.group(1)) != longest:
        bad += 1
        print('lex.fd: the table is entered for n up to %s, and its longest arm is n == %d' % (guard.group(1), longest))
    for w in KEYWORDS:
        if not re.search(r'lex_text_is\(lx, o, n, "%s" as i64, \d+\)' % re.escape(w), table):
            bad += 1
            print('the table of lex.fd has no line for "%s"' % w)
    for k in sorted(defined - given):
        bad += 1
        print('%s is defined in lexbase.fd and the table of lex.fd never gives it' % k)
    for k in sorted(given - defined):
        bad += 1
        print('%s is given by the table of lex.fd and defined nowhere' % k)
    print('%d words with their length, %d of the lexer numbered; %d faults' % (seen, len(defined), bad))
    return 1 if bad else 0


if __name__ == '__main__':
    sys.exit(main())
