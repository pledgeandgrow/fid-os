# kwords_check.py — that the numbers of the words in engine/htmlbase.fd are
# the places of the same words in engine/tools/gen_kwords.py, and that the
# generated engine/kwords.fd says the same.
#
#   python -I -B engine/tools/kwords_check.py <engine root>
#
# A TN_ number is had from its name by lowercasing it and writing a hyphen
# for an underscore (TN_ANNOTATION_XML is annotation-xml). A number may be
# left out of htmlbase.fd (TN_H2 to TN_H5 stand between TN_H1 and TN_H6);
# one that is there must be right. Exit 0 when all agree.
import os
import re
import sys


def main():
    where = sys.argv[1] if len(sys.argv) > 1 else '.'
    with open(os.path.join(where, 'tools', 'gen_kwords.py'), encoding='utf-8') as h:
        gen = h.read()
    m = re.search(r'^WORDS = \[(.*?)^\]', gen, re.S | re.M)
    words = re.findall(r"'([^']+)'", m.group(1))
    with open(os.path.join(where, 'htmlbase.fd'), encoding='utf-8') as h:
        base = h.read()
    faults = 0
    seen = 0
    for name, num in re.findall(r'^pub const (TN_[A-Z0-9_]+): i64 = (\d+);', base, re.M):
        word = name[3:].lower().replace('_', '-')
        num = int(num)
        if num < 1 or num > len(words):
            print('kwords_check: %s is %d: there are %d words' % (name, num, len(words)))
            faults += 1
        elif words[num - 1] != word:
            print('kwords_check: %s is %d, but word %d is %s' % (name, num, num, words[num - 1]))
            faults += 1
        seen += 1
    # the generated file: the same words, the same numbers
    path = os.path.join(where, 'kwords.fd')
    if not os.path.exists(path):
        print('kwords_check: no %s (run gen_kwords.py)' % os.path.relpath(path, where))
        return 1
    with open(path, encoding='utf-8') as h:
        text = h.read()
    m = re.search(r'pub const KW_TABLE: str = "([^"]*)"', text)
    table = [p.split('=') for p in m.group(1).split(' ')]
    if [p[0] for p in table] != words:
        print('kwords_check: kwords.fd is not what gen_kwords.py writes now: run it again')
        faults += 1
    for word, value in table:
        if int(value) >> 12 != words.index(word) + 1:
            print('kwords_check: %s has number %d in kwords.fd' % (word, int(value) >> 12))
            faults += 1
    # the lengths the reader reads by: the strings' own
    for const, length in re.findall(r'pub const (\w+_LEN): i64 = (\d+);', text):
        m2 = re.search(r'pub const %s: str = "([^"]*)"' % const[:-4], text)
        if m2 is None or int(length) != len(m2.group(1)):
            print('kwords_check: %s does not say the length of %s' % (const, const[:-4]))
            faults += 1
    print('kwords_check: %d words, %d numbers in htmlbase.fd; %d faults' % (len(words), seen, faults))
    return 1 if faults else 0


if __name__ == '__main__':
    sys.exit(main())
