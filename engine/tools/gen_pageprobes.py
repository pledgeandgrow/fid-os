# gen_pageprobes.py — the probe pages of the page layer: each asks Chrome
# one question about what a token makes, and tools/htmldiff.py compares the
# answer with the page layer's reader. A probe is a line or two: the shorter,
# the more surely the difference says which rule.
#
#   python -I -B -X utf8 engine/tools/gen_pageprobes.py [<directory>]
#
# Two directories are written under engine/build/ (or under the directory
# given): page-probe/, whose pages are compared with Chrome's probe in the
# head (the usual place, tools/htmldiff.py), and page-probe-end/, whose pages
# are compared with the probe at their end (FIDES_PROBE=end, or
# tools/pagesuite.py): the probe in the head makes the html and head elements
# before what follows the document type, and these pages ask what becomes of
# a token met before they are made. A frameset or a template left open
# swallows a probe placed at the end (Chrome never runs it), so those pages
# are in page-probe/.
#
# What the probes taught (December 22, 2026) is in engine/README.md.
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# The probe in the head. Each set: what it asks.
HEAD = {
    # a select: what comes in it by the rules of "in body", what closes it
    'select': [
        '<!DOCTYPE html><body><select><div>x</select>y',
        '<!DOCTYPE html><body><select><table><tr><td>c</select>y',
        '<!DOCTYPE html><body><select><option></select>y',
        '<!DOCTYPE html><body><select><b></select>y',
        '<!DOCTYPE html><body><select><div><select>s</select></div></select>',
        '<!DOCTYPE html><body><select><b><select>s',
        '<!DOCTYPE html><body><select><option><select>s',
        '<!DOCTYPE html><body><select><div><input>i</div></select>',
        '<!DOCTYPE html><body><select><div><hr></div></select>',
        '<!DOCTYPE html><body><select><div><table><tr><td>c</td></tr></table></div></select>',
        '<!DOCTYPE html><body><select><div><p>1</div>2</select>',
        '<!DOCTYPE html><body><select><div><li>1</div>2</select>',
        '<!DOCTYPE html><body><select><div><h1>h</div>2</select>',
        '<!DOCTYPE html><body><select><div><button>b</button></div></select>',
        '<!DOCTYPE html><body><select><div><textarea>t</textarea></div></select>',
        '<!DOCTYPE html><body><select><div><pre>p</pre></div></select>',
        '<!DOCTYPE html><body><select><div><form>f</form></div></select>',
        '<!DOCTYPE html><body><select><div><frameset></frameset></div></select>',
        '<!DOCTYPE html><body><select><div><body>b</body></div></select>',
        '<!DOCTYPE html><body><select><div><html>x</html></div></select>',
        '<!DOCTYPE html><body><select><div><li>1<li>2</div></select>',
        '<!DOCTYPE html><body><select><div><ul><li>1</ul></div></select>',
        '<!DOCTYPE html><body><select><div><option>o</option></div></select>',
        '<!DOCTYPE html><body><select><option>o<div>d</div></option></select>',
        '<!DOCTYPE html><body><select><optgroup><div>d</div></optgroup></select>',
        '<!DOCTYPE html><body><select><optgroup label=a><option>1<div>d</div>2</select>',
    ],
    # raw text: only the element's own end tag ends it; a select in a table
    'rawtext-select': [
        '<!DOCTYPE html><body><style>x</sty<</style>after',
        '<!DOCTYPE html><body><style>x</sty y>z</style>after',
        '<!DOCTYPE html><body><title>x</tit<</title>',
        '<!DOCTYPE html><body><table><select><tr><td>x</td></tr></select></table>',
        '<!DOCTYPE html><body><table><tr><td><select><tr><td>x</select>',
        '<!DOCTYPE html><body><table><select><td>x</select></table>',
        '<!DOCTYPE html><body><table><caption><select><tr><td>x</select></table>',
        '<!DOCTYPE html><body><table><colgroup><select><tr><td>x</select></table>',
        '<!DOCTYPE html><body><select><table><tr><td>c</td></tr></table><tr><td>d</tr></select>',
        '<!DOCTYPE html><body><table><tr><td><select><tr><td>x',
    ],
    # the end tags of a table met in a select that is in it
    'select-end': [
        '<!DOCTYPE html><body><table><select></table>x',
        '<!DOCTYPE html><body><table><select></tr>x',
        '<!DOCTYPE html><body><table><select></td>x',
        '<!DOCTYPE html><body><table><select><div></table>x',
        '<!DOCTYPE html><body><table><select></caption>x',
        '<!DOCTYPE html><body><table><select></colgroup>x',
        '<!DOCTYPE html><body><table><select></tbody>x',
        '<!DOCTYPE html><body><table><select></tfoot>x',
        '<!DOCTYPE html><body><table><select></thead>x',
        '<!DOCTYPE html><body><table><select></col>x',
        '<!DOCTYPE html><body><table><select></th>x',
        '<!DOCTYPE html><body><table><select><div></tr>x',
        '<!DOCTYPE html><body><table><tr><td><select></table>x',
        '<!DOCTYPE html><body><table><select><table></table>x',
        '<!DOCTYPE html><body><table><select><caption></table>x',
    ],
    # a table met in a select: only when the select stands directly in the
    # table's own structure does the table close it
    'select-table': [
        '<!DOCTYPE html><body><table><select><table>y',
        '<!DOCTYPE html><body><table><tr><td><select><table>y',
        '<!DOCTYPE html><body><table><caption><select><table>y',
        '<!DOCTYPE html><body><table><tbody><select><table>y',
        '<!DOCTYPE html><body><table><tr><select><table>y',
        '<!DOCTYPE html><body><table><tr><td><table><tr><td><select><table>y',
        '<!DOCTYPE html><body><div><select><table>y',
        '<!DOCTYPE html><body><table><select><b><table>y',
        '<!DOCTYPE html><body><table><select><div><table>y',
        '<!DOCTYPE html><body><table><tr><td><select><div><table>y',
        '<!DOCTYPE html><body><table><select><table><tr><td>t',
        '<!DOCTYPE html><body><table><tr><td><select><table><tr><td>t',
        '<!DOCTYPE html><body><table><select><option><table>y',
        '<!DOCTYPE html><body><table><select><table>y</table>z',
        '<!DOCTYPE html><body><table><tr><td><select><table>y</table>z',
    ],
    # a comment before the html tag (as the page of esbuild's bundle analyzer has them)
    'comment-before-html': [
        '<!doctype html>\n<!-- a -->\n<!-- b -->\n<html lang="en"><head><title>t</title></head><body>x</body></html>',
        '<!doctype html>\n<!-- a -->\n<html lang="en"><head><title>t</title></head><body>x</body></html>',
        '<!DOCTYPE html>\n<!-- a -->\n<!-- b -->\n<html lang="en"><head><title>t</title></head><body>x</body></html>',
        '<!doctype html>\n\n<!-- a -->\n\n<!-- b -->\n\n<html lang="en" data-theme="null">\n  <head>\n    <title>t</title>\n  </head>\n  <body>x</body>\n</html>',
        '<!doctype html>\r\n<!-- a -->\r\n<!-- b -->\r\n<html lang="en"><head><title>t</title></head><body>x</body></html>',
        '<!doctype html>\n<!-- saved from url=(0034)https://esbuild.github.io/analyze/ -->\n<!-- b -->\n<html lang="en"><head><title>t</title></head><body>x</body></html>',
        '<!doctype html>\n<!-- Open this file in your browser for an interactive view of your bundle  -->\n<html lang="en"><head><title>t</title></head><body>x</body></html>',
    ],
    # an html end tag met when the head was just closed, and what follows
    'after-head': [
        '<!DOCTYPE html><html></head></html>x',
        '<!DOCTYPE html><html></head></html>',
        '<!DOCTYPE html><html></head></html>x<body>y',
        '<!DOCTYPE html><html></head></html><body>y',
        '<!DOCTYPE html><html></head></head></html><body>y',
        '<!DOCTYPE html></head></html><body>y',
        '<!DOCTYPE html><html><head></head></html><body>y',
        '<!DOCTYPE html><html><head></head></html>y',
        '<!DOCTYPE html><html><head><title>t</title></head></html><body><p>y',
        '<!DOCTYPE html><html><head></head></head><body>y',
        '<!DOCTYPE html><html></head><!-- c --><body>y',
        '<!DOCTYPE html><html></head><html><body>y',
        '<!DOCTYPE html><html></head><frameset></frameset>',
        '<!DOCTYPE html><html><head></head><frameset><frame src="a"></frameset>',
        '<!DOCTYPE html><html></head></html>x<meta charset="x">',
        '<!DOCTYPE html><html></head></html>x<script>1</script>',
        '<!DOCTYPE html><html></head></html><meta charset="x">',
        '<!DOCTYPE html><html></head></html><script>1</script>',
        '<!DOCTYPE html><html></head></html>x<title>t</title>',
        '<!DOCTYPE html><html></head></html>x<p>y',
        '<!DOCTYPE html><html><head></head></html>x<meta charset="x">',
        '<!DOCTYPE html><html><head></head></html><meta charset="x">',
        '<!DOCTYPE html><html><body>a</html><meta charset="x">',
        '<!DOCTYPE html><html><body></html><meta charset="x">',
    ],
    # what is still open when </body> or </html> comes, and what follows
    'after-body': [
        '<!DOCTYPE html><html><body><p>a</html>b',
        '<!DOCTYPE html><html><body><p>a</body>b',
        '<!DOCTYPE html><html><body><b>a</html>b',
        '<!DOCTYPE html><html><body><b>a</body>b',
        '<!DOCTYPE html><html><body><ul><li>a</body>b',
        '<!DOCTYPE html><html><body><p>a</html></html>b',
        '<!DOCTYPE html><html><body><p>a</body><p>b',
        '<!DOCTYPE html><html><body><b>a</body><i>b',
        '<!DOCTYPE html><html><body><p>a</html><p>b',
        '<!DOCTYPE html><html><body><b>a</html><i>b',
        '<!DOCTYPE html><html><body><table><tr><td>a</body>b',
        '<!DOCTYPE html><html><body><table><tr><td>a</html>b',
        '<!DOCTYPE html><html><body><div><p>a</body>b</div>',
        '<!DOCTYPE html><html><body><p>a</body></p>b',
        '<!DOCTYPE html><html><body><p>a</html></p>b',
        '<!DOCTYPE html><html><body>a</body><table><tr><td>b',
        '<!DOCTYPE html><html><body>a</body><!-- c --><p>b',
        '<!DOCTYPE html><html><body>a</html><!-- c --><p>b',
        '<!DOCTYPE html><html><body>a</body><!-- c --><!-- d --><!-- e -->',
        '<!DOCTYPE html><html><body>a</html><!-- c --><!-- d --><!-- e -->',
        '<!DOCTYPE html><html><body>a</body></html><!-- c --><p>b</html><!-- d -->',
        '<!DOCTYPE html><html><body>a</body></html></html><!-- c --><p>b',
        '<!DOCTYPE html><html><body>a</html></body><!-- c -->b',
        '<!DOCTYPE html><html><body>a</html></head><!-- c -->b',
        '<!DOCTYPE html><html><body><template><p>a</body>b',
        '<!DOCTYPE html><html><body><template><p>a</html>b',
        '<!DOCTYPE html><html><body><select><option>a</body>b',
        '<!DOCTYPE html><html><body><select><option>a</html>b',
        '<!DOCTYPE html><html><body><h1>a</body>b',
        '<!DOCTYPE html><html><body><h1>a</html>b',
        '<!DOCTYPE html><html><body><dl><dt>a</body>b',
        '<!DOCTYPE html><html><body><dl><dt>a</html>b',
        '<!DOCTYPE html><html><body><button>a</body>b',
        '<!DOCTYPE html><html><body><button>a</html>b',
        '<!DOCTYPE html><html><body><a href="x">a</body>b',
        '<!DOCTYPE html><html><body><a href="x">a</html>b',
        '<!DOCTYPE html><html><body><nobr>a</body>b',
        '<!DOCTYPE html><html><body><nobr>a</html>b',
    ],
    # framesets: the comment after </frameset> and after </html>, what follows
    'frameset': [
        '<!DOCTYPE html><frameset></frameset><!-- x -->',
        '<!DOCTYPE html><frameset></frameset></html><!-- x -->',
        '<!DOCTYPE html><frameset></frameset>b',
        '<!DOCTYPE html><frameset></frameset><p>b',
        '<!DOCTYPE html><frameset><frame src="a"><!-- x --></frameset>',
        '<!DOCTYPE html><frameset><noframes>a</noframes></frameset>',
        '<!DOCTYPE html><frameset><frame src="a"></frameset></html>b',
        '<!DOCTYPE html><html><head></head><frameset></frameset>',
        '<!DOCTYPE html><html><frameset></frameset>',
        '<!DOCTYPE html><html><head><title>t</title></head><body></body><frameset></frameset>',
        '<frameset><frame src="a"></frameset>',
        '<!DOCTYPE html><frameset><!-- a --><frame src="b"></frameset>',
        '<!DOCTYPE html><frameset><frame src="a"></frameset><!-- b --><frame src="c">',
    ],
    # a template left open when </html> comes
    'template-html': [
        '<!DOCTYPE html><html><body><template><p>a</html>b',
        '<!DOCTYPE html><html><body><template><p>a</html></html>b',
        '<!DOCTYPE html><html><body><template><p>a</html><p>b',
        '<!DOCTYPE html><html><body><template><p>a</body></html>b',
        '<!DOCTYPE html><html><body><template></body>x',
        '<!DOCTYPE html><html><body><template></html>x',
        '<!DOCTYPE html><html><body><table><tr><td><template><p>a</html>b',
    ],
    # the end of the file met in each mode
    'eof': [
        '<script src="a.js"></script>',
        '',
        '<html>',
        '<html><head>',
        '<html><head></head>',
        '<html><head><title>t',
        '<title>t</title>',
        '<html><head><title>t</title></head>',
        '<html> <!-- c -->',
        '<html><head><!-- c -->',
        '<table>',
        '<html><head><style>',
        '<html><body>',
        '<html><frameset>',
        '<html><head><script>',
        '<html><head><template>',
        '<html><head><meta charset="x">',
        '<html lang="e">',
        '<!-- c -->',
        '<!DOCTYPE html>',
        '<html><head><title>t</title><body>',
        '<html><head><div>',
        '<html><body><table><tr><td>',
        '<html><body><p>',
        '<html><head></head><!-- c -->',
        '<html><head><title>t</title></head> \n ',
        '<html><head></head></html>',
        '<html><head></head></html> \n ',
        '<html><body><table><tr><td>',
        '<!DOCTYPE html><html><head><script src="a.js"></script>',
    ],
    # an SVG element whose name is camelCased, closed by its end tag
    'svg-case': [
        '<!DOCTYPE html><html><head><title>t</title></head><body><svg><defs><clipPath id="a"></clipPath> x</defs></svg>',
        '<!DOCTYPE html><html><head><title>t</title></head><body><svg><defs><clipPath clipPathUnits="objectBoundingBox"></clipPath> x</defs></svg>',
        '<!DOCTYPE html><html><head><title>t</title></head><body><svg><defs><clippath></clippath> x</defs></svg>',
        '<!DOCTYPE html><html><head><title>t</title></head><body><svg><defs><CLIPPATH></CLIPPATH> x</defs></svg>',
        '<!DOCTYPE html><html><head><title>t</title></head><body><svg><defs><clipPath></clippath> x</defs></svg>',
        '<!DOCTYPE html><html><head><title>t</title></head><body><svg><defs><linearGradient id="g"></linearGradient> x</defs></svg>',
        '<!DOCTYPE html><html><head><title>t</title></head><body><svg><defs><textPath></textPath> x</defs></svg>',
        '<!DOCTYPE html><html><head><title>t</title></head><body><svg><foreignObject></foreignObject> x</svg>',
        '<!DOCTYPE html><html><head><title>t</title></head><body><svg><g><clipPath></clipPath></g> x</svg>',
        '<!DOCTYPE html><html><head><title>t</title></head><body><svg><g><clipPath></clipPath> y</g> x</svg>',
        '<!DOCTYPE html><html><head><title>t</title></head><body><svg><clipPath><g></clipPath> x</svg>',
        '<!DOCTYPE html><html><head><title>t</title></head><body><svg><g><clipPath></g> x</svg>',
        '<!DOCTYPE html><html><head><title>t</title></head><body><svg><clipPath/></clipPath> x</svg>',
        '<!DOCTYPE html><html><head><title>t</title></head><body><svg><clipPath></clipPath></clipPath> x</svg>',
        '<!DOCTYPE html><html><head><title>t</title></head><body><svg><clipPath clip-path="u"></clipPath> x</svg>',
        '<!DOCTYPE html><html><head><title>t</title></head><body><svg><defs><clipPath clipPathUnits="objectBoundingBox"></clipPath>\n <!-- c -->\n </defs></svg>',
        '<!DOCTYPE html><html><head><title>t</title></head><body><svg height="0" width="0"><defs><clipPath clipPathUnits="objectBoundingBox"></clipPath>\n              <!-- clipPath filled by ElementScreenshotRenderer.renderClipPath -->\n            </defs></svg>',
        '<!DOCTYPE html><html><head><title>t</title></head><body><math><ms></ms> x</math>',
        '<!DOCTYPE html><html><head><title>t</title></head><body><svg><a></a> x</svg>',
        '<!DOCTYPE html><html><head><title>t</title></head><body><svg><desc></desc> x</svg>',
    ],
    # templates met before the html element is made (they go into the head)
    'template-head': [
        '<!--x--><template id="a"><div><svg height="0" width="0"><defs><clipPath clipPathUnits="objectBoundingBox"></clipPath>\n              <!-- clipPath filled by ElementScreenshotRenderer.renderClipPath -->\n            </defs></svg></div></template>',
        '<!DOCTYPE html><!--x--><template id="a"><div><svg height="0" width="0"><defs><clipPath clipPathUnits="objectBoundingBox"></clipPath>\n              <!-- clipPath filled by ElementScreenshotRenderer.renderClipPath -->\n            </defs></svg></div></template>',
        '<template id="a"><p>a</p></template><template id="b"><div><svg height="0" width="0"><defs><clipPath clipPathUnits="objectBoundingBox"></clipPath>\n              <!-- clipPath filled by ElementScreenshotRenderer.renderClipPath -->\n            </defs></svg></div></template>',
        '<!DOCTYPE html><template id="a"><p>a</p></template><template id="b"><div><svg height="0" width="0"><defs><clipPath clipPathUnits="objectBoundingBox"></clipPath>\n              <!-- clipPath filled by ElementScreenshotRenderer.renderClipPath -->\n            </defs></svg></div></template>',
        '<!DOCTYPE html><html><head><template id="b"><div><svg height="0" width="0"><defs><clipPath clipPathUnits="objectBoundingBox"></clipPath>\n              <!-- clipPath filled by ElementScreenshotRenderer.renderClipPath -->\n            </defs></svg></div></template></head><body>x',
        '<!DOCTYPE html><html><head><template id="b"><div><svg height="0" width="0"><defs><clipPath clipPathUnits="objectBoundingBox"></clipPath>\n              <!-- clipPath filled by ElementScreenshotRenderer.renderClipPath -->\n            </defs></svg></div></template>',
        '<!DOCTYPE html><html><body><template id="b"><div><svg height="0" width="0"><defs><clipPath clipPathUnits="objectBoundingBox"></clipPath>\n              <!-- clipPath filled by ElementScreenshotRenderer.renderClipPath -->\n            </defs></svg></div></template>',
        '<!DOCTYPE html><html><head><template id="a"><div><svg><defs><clipPath></clipPath> x</defs></svg></div></template>',
        '<!DOCTYPE html><html><head><template id="a"><svg><defs><clipPath></clipPath> x</defs></svg></template>',
        '<!DOCTYPE html><html><head><template id="a"><svg><clipPath></clipPath> x</svg></template>',
        '<!DOCTYPE html><html><head><template id="a"><clipPath></clipPath> x</template>',
        '<!DOCTYPE html><html><head><template id="a"><div></div> x</template>',
        '<!DOCTYPE html><html><head><template id="a"><svg></svg> x</template>',
        '<!DOCTYPE html><html><head><template id="a"><svg><defs></defs> x</svg></template>',
        '<!DOCTYPE html><html><head><svg><defs><clipPath></clipPath> x</defs></svg>',
    ],
}

# Pages of many elements: 2,100 of one form, as the page that showed the
# host's run time reading past a short string had them (engine/README.md).
# The class changes with each element in the third: every value is a new
# run of the text store.
MANY = '<span class="c">l</span>'


def many_pages():
    head = '<!DOCTYPE html><html><head><title>t</title></head><body>'
    return [
        head + MANY * 2100 + '</body></html>',
        head + '<div class="cc">l</div>' * 2100 + '</body></html>',
        head + ''.join('<span class="c%d">l</span>' % i for i in range(2100)) + '</body></html>',
    ]


HEAD['many-elements'] = many_pages()

# The probe at the end of the page.
END = {
    # tokens met before the html element is made: comments, end tags
    'before-html': [
        '<!DOCTYPE html></p><!-- a --><html><body>x',
        '<!DOCTYPE html></br><!-- a --><html><body>x',
        '<!DOCTYPE html></head><!-- a --><html><body>x',
        '<!DOCTYPE html></body><!-- a --><html><body>x',
        '<!DOCTYPE html></html><!-- a --><html><body>x',
        '<!DOCTYPE html></div><p>x',
        '<!DOCTYPE html><html></p><p>x',
        '<!DOCTYPE html><html></br>x',
        '<!DOCTYPE html><html></head>x',
        '<!DOCTYPE html><html></body>x',
        '<!DOCTYPE html><html></html>x',
        '</p>x',
        '<!-- a --><html><body>x',
        '<!DOCTYPE html><!-- a --><!-- b --><html><body>x',
        '<!DOCTYPE html><!-- a -->x',
        '<!DOCTYPE html><html><!-- a --><body>x',
        '<!DOCTYPE html><!DOCTYPE html PUBLIC "x"><html><body>x',
        '<!DOCTYPE html><html><!DOCTYPE html><body>x',
        '<!DOCTYPE html><head><!-- a --></head><body>x',
        '<!DOCTYPE html>\n<!-- a -->\n<html>\n<!-- b -->\n<head>\n<!-- c -->\n</head>\n<body>x</body></html>',
        '<!DOCTYPE html><html><body>x</body></html><!-- a -->',
        '<!DOCTYPE html><html><body>x</body></html><!-- a --><!-- b -->',
        '<!DOCTYPE html><html><body>x</body></html>\n<!-- a -->\n<html></html>',
        '<!DOCTYPE html><html><body><p>a</p></body></html></body></html>y<!-- c -->',
        '<!DOCTYPE html></template><p>x',
        '<!DOCTYPE html><html></template><p>x',
        '<!DOCTYPE html></title><!-- a --><p>x',
        '<!DOCTYPE html>\n\n<!-- a -->\n\n<html lang="en">\n  <head>\n    <title>t</title>\n  </head>\n  <body>x</body>\n</html>',
        '<!DOCTYPE html><html></head></body></html><p>x',
        '<!DOCTYPE html><html><head></head></head><p>x',
    ],
    'modes': [
        '<!DOCTYPE html></p>x',
        '<!DOCTYPE html></div>x',
        '<!DOCTYPE html></br>x',
        '<!DOCTYPE html></head>x',
        '<!DOCTYPE html></body>x',
        '<!DOCTYPE html></html>x',
        '<!DOCTYPE html></template>x',
        '<!DOCTYPE html></title>x',
        '<!DOCTYPE html></table>x',
        '<!DOCTYPE html></p><!-- a -->x',
        '<!DOCTYPE html></br><!-- a -->x',
        '<!DOCTYPE html></head><!-- a -->x',
        '<!DOCTYPE html></body><!-- a -->x',
        '<!DOCTYPE html></html><!-- a -->x',
        '<!DOCTYPE html><!-- a --><!-- b -->x',
        '<!-- a --><!-- b -->x',
        '<!DOCTYPE html><! x><?y ><!-- a -->x',
        '<!DOCTYPE html><!-- a --><!DOCTYPE html PUBLIC "p">x',
        '<!-- a --><!DOCTYPE html>x',
        '<!DOCTYPE html> \n <!-- a --> \n x',
        '<!DOCTYPE html><html></p>x',
        '<!DOCTYPE html><html></div>x',
        '<!DOCTYPE html><html></br>x',
        '<!DOCTYPE html><html></head>x',
        '<!DOCTYPE html><html></body>x',
        '<!DOCTYPE html><html></html>x',
        '<!DOCTYPE html><html><!-- a --></head>x',
        '<!DOCTYPE html><html></head><!-- a -->x',
        '<!DOCTYPE html><html></head></p>x',
        '<!DOCTYPE html><html></head></br>x',
        '<!DOCTYPE html><html></head></body>x',
        '<!DOCTYPE html><html></head></html>x',
        '<!DOCTYPE html><html></head></html><p>x',
        '<!DOCTYPE html><html><body>a</body>b',
        '<!DOCTYPE html><html><body>a</body><!-- x -->',
        '<!DOCTYPE html><html><body>a</body><p>b',
        '<!DOCTYPE html><html><body>a</body><div>b</div>',
        '<!DOCTYPE html><html><body>a</body><!-- x --><p>b',
        '<!DOCTYPE html><html><body>a</body><!-- x --><!-- y -->b',
        '<!DOCTYPE html><html><body>a</body></p>b',
        '<!DOCTYPE html><html><body>a</body><html lang="e"><body class="c">b',
        '<!DOCTYPE html><html><body>a</body></body>b',
        '<!DOCTYPE html><html><body>a</body></html>b',
        '<!DOCTYPE html><html><body>a</body></html><!-- x -->',
        '<!DOCTYPE html><html><body>a</body></html><p>b',
        '<!DOCTYPE html><html><body>a</html>b',
        '<!DOCTYPE html><html><body>a</html><!-- x -->',
        '<!DOCTYPE html><html><body>a</html><p>b',
        '<!DOCTYPE html><html><body>a</html><div>b</div>',
        '<!DOCTYPE html><html><body>a</html><!-- x --><p>b',
        '<!DOCTYPE html><html><body>a</html><!-- x --><!-- y -->b',
        '<!DOCTYPE html><html><body>a</html></p>b',
        '<!DOCTYPE html><html><body>a</html><html lang="e"><body class="c">b',
        '<!DOCTYPE html><html><body>a</html></html>b',
        '<!DOCTYPE html><html><body>a</html></html><!-- x -->',
        '<!DOCTYPE html><html><body>a</html></html><p>b',
        '<!DOCTYPE html><html><body>a</html></body>b',
        '<!DOCTYPE html><html><body>a</html></head>b',
        '<!DOCTYPE html><html><body>a</html></br>b',
        '<!DOCTYPE html><html><body><p>a</html></p>b',
        '<!DOCTYPE html><html><body><p>a</html><li>b',
        '<!DOCTYPE html><html><body><p>a</html><b>c</b>',
        '<!DOCTYPE html><html><body>a</html></html></html>b',
        '<!DOCTYPE html><html><body>a</html><frameset></frameset>',
        '<!DOCTYPE html><html><body>a</body><frameset></frameset>',
        '<!DOCTYPE html><html><body>a</body></html><frameset></frameset>',
        '<!DOCTYPE html><html><head><title>t</title></head><body></body><frameset></frameset>',
    ],
    'lead-space': [
        '<!DOCTYPE html> \n <!-- a --> \n x',
        '<!DOCTYPE html> \n x',
        '<!DOCTYPE html><html> \n x',
        '<!DOCTYPE html><html><head> \n x',
        '<!DOCTYPE html><html><head> \n <!-- a --> \n x',
        '<!DOCTYPE html><html><head></head> \n x',
        '<!DOCTYPE html><html><head><title>t</title> \n <body>x',
        '<!DOCTYPE html>\t\n x',
        '<!-- c --> \n x',
        '<!DOCTYPE html><html> \n <head> \n </head> \n <body>x',
        '<!DOCTYPE html><html><body><!-- a --><!-- b -->x',
        '<!DOCTYPE html><!-- a --><!-- b -->x',
        '<!DOCTYPE html><html><!-- a --><!-- b --><body>x',
    ],
}


def write(where, sets):
    os.makedirs(where, exist_ok=True)
    n = 0
    for name, pages in sets.items():
        for i, text in enumerate(pages, 1):
            with open(os.path.join(where, '%s-%02d.html' % (name, i)), 'w', encoding='utf-8', newline='') as h:
                h.write(text)
            n = n + 1
    return n


def main():
    base = sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, 'build')
    a = write(os.path.join(base, 'page-probe'), HEAD)
    b = write(os.path.join(base, 'page-probe-end'), END)
    print('%d pages in %s (the probe in the head), %d in %s (the probe at the end)'
          % (a, os.path.join(base, 'page-probe'), b, os.path.join(base, 'page-probe-end')))
    return 0


if __name__ == '__main__':
    sys.exit(main())
