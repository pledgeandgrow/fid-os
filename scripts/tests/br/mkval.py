#!/usr/bin/env python3
"""mkval.py -- writes scripts/tests/br/pages/p-val.html: a form whose values
are longer than 140 bytes (the most a value could be until December 16, 2026),
for the suite's case `values`. An area of many lines shows its last lines; a
hidden field and a text field hold 900 letters; the page's script says how
long each value is.
"""
import os

HERE = os.path.dirname(os.path.abspath(__file__))
lines = ''.join('LINE-%03d\n' % i for i in range(1, 101)).rstrip('\n')
page = ('<html><body><h1>P-VAL</h1>\n'
        '<form action="/x/leak" method="get">\n'
        '<textarea name="ta" id="ta" rows="3">%s</textarea>\n'
        '<input type="hidden" name="h" id="h" value="%s">\n'
        '<input type="text" name="t" id="t" value="%s">\n'
        '<input type="submit" value="Send">\n'
        '</form>\n'
        '<script>var a = document.getElementById("ta"); var b = document.getElementById("h"); var c = document.getElementById("t");\n'
        'console.log("V1 the area of many lines: " + a.value.length); console.log("V2 the hidden: " + b.value.length); console.log("V3 the text: " + c.value.length);</script>\n'
        '</body></html>\n') % (lines, 'H' * 900, 'T' * 900)
with open(os.path.join(HERE, 'pages', 'p-val.html'), 'w', newline='\n') as f:
    f.write(page)
print('p-val.html', len(page), 'bytes')
