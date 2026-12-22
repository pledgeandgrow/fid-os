# gen_cssprobes.py — pages that ask Chrome which elements a selector meets.
#
#   python -I -B -X utf8 engine/tools/gen_cssprobes.py
#
# Each page holds a tree of many kinds of element (the stage) and one style
# sheet: a rule a selector, the selectors of one question a page (the
# combinators, the attributes, :nth-child(), the pseudo-classes of structure,
# those of a form, the case, the ones not valid, the nesting). Nothing is
# coloured: what is compared is which element meets which rule
# (tools/cssdiff.py), so the rule's declaration is nothing but `color: red`.
# The pages are written under build/css-probe/.
import os

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
OUT = os.path.join(ROOT, 'build', 'css-probe')

STAGE = '''<div id="stage" lang="en">
<h1 id="t1" class="a b" title="Hello World" data-x="A">T</h1>
<p id="p1" class="a">one</p>
<p id="p2" class="b" lang="en-US">two</p>
<p id="p3" dir="rtl" title="hello">three</p>
<p id="p4"></p>
<div id="d1" class="a">
<span id="s1">x</span><span id="s2" class="a">y</span><em id="e1">z</em>
<a id="l1" href="https://example.org/page">link</a>
<a id="l2">no href</a>
<ul id="ul1"><li id="li1">1</li><li id="li2" class="m">2</li><li id="li3">3</li><li id="li4">4</li><li id="li5" class="m">5</li><li id="li6">6</li><li id="li7">7</li></ul>
<ol id="ol1"><li id="oi1">a</li><p id="op1">p</p><li id="oi2">b</li><li id="oi3">c</li><p id="op2">p</p></ol>
</div>
<form id="f1">
<input id="i1" type="text" required placeholder="name">
<input id="i2" type="TEXT" value="x">
<input id="i3" type="checkbox" checked>
<input id="i4" type="radio" name="r" checked>
<input id="i5" type="radio" name="r">
<input id="i6" type="radio" name="q">
<input id="i7" disabled>
<input id="i8" type="hidden">
<input id="i11" readonly>
<textarea id="ta1" placeholder="t"></textarea>
<textarea id="ta2" readonly></textarea>
<select id="se1"><option id="o1">a</option><option id="o2" selected>b</option></select>
<fieldset id="fs1" disabled><legend id="lg1">L</legend><input id="i9"><div><input id="i10"></div></fieldset>
<fieldset id="fs2"><legend id="lg2">L</legend><input id="i12"><div><input id="i13"></div></fieldset>
<button id="b1" type="button">x</button>
</form>
<div id="empty1"></div><div id="ws1"> </div><div id="cm1"><!-- c --></div><div id="tx1">text</div>
<x-foo id="c1"></x-foo><foo id="c2"></foo>
<svg id="svg1"><rect id="r1"/><clipPath id="cp1"><rect id="r2"/></clipPath><foreignObject id="fo1"><div id="fd1">x</div></foreignObject></svg>
<math id="m1"><mi id="mi1">x</mi></math>
<table id="tb1"><tr id="tr1"><td id="td1">a</td><td id="td2">b</td></tr><tr id="tr2"><td id="td3">c</td><th id="th1">d</th></tr></table>
<div id="nest1" class="outer"><div class="inner"><p class="deep" id="deep1">deep</p></div><p id="shallow1">shallow</p></div>
<template id="tpl1"><div id="intpl"><p id="intplp">in template</p></div><style>.intpl { color: red }</style></template>
</div>
<div lang="fr" id="fr1"><p id="frp1">f</p><div lang="fr-CA" id="ca1"><span id="cas1">c</span></div><p lang="de-DE" id="dep1">d</p></div>
<div dir="rtl" id="rtl1"><p id="rtlp1">r</p><div dir="ltr" id="ltr1"><span id="ltrs1">l</span></div></div>
'''

BASIC = [
    'div', 'DIV', 'p', 'span', '*', '*|p', '*.a', 'p.a', '.a', '.b', '#p1', 'h1#t1', 'p#a', 'a.b.c',
    'div p', 'div > p', 'div + p', 'div ~ p', '#stage > p', '#d1 span + span', '#d1 span ~ em', '#d1 > *', 'h1 + p + p',
    'div div p', '#nest1 .inner .deep', '#nest1 > .deep', '.outer > .inner > .deep', '.outer .deep', '#stage * *',
    'ul li:nth-child(2)', 'li:first-child + li', 'li:last-child', 'p:not(.a)', '*|*', 'svg|rect',
]

ATTRS = [
    '[title]', '[TITLE]', '[data-x]', '[data-x=A]', '[data-x=a]', '[data-x="A"]', '[data-x=a i]', '[data-x=A s]', '[data-x="a" I]',
    '[title~="Hello"]', '[title~="hello"]', '[title~="hello" i]', '[title~="Hello World"]', '[title~=""]', '[title~="a b"]',
    '[lang|="en"]', '[lang|=en]', '[lang|="en-US"]', '[lang|="e"]', '[LANG|=EN i]',
    '[href^="https"]', '[href^="http://"]', '[href$=".org"]', '[href$="/page"]', '[href*="example"]', '[href*=""]', '[href^=""]',
    '[href]', '[href=""]', '[class]', '[class=a]', '[class~="a"]', '[class~="b"]', '[type="text"]', '[type=TEXT]', '[type=text i]',
    '[type="checkbox"]', '[disabled]', '[checked]', '[selected]', '[required]', '[placeholder]', '[placeholder=""]',
    '[href^=https]', '[href$=page]', '[lang|=en i]', '[data-x=a b]', '[title="Hello World"]', '[title=Hello World]',
    '[id]', '[id=p1]', '[id="p1"]', '[id^="p"]', '[id$="1"]', '[name]', '[name="r"]', '[name=r]', '[dir]', '[dir=rtl]',
    '[ href ]', '[title = "hello"]', '[title=hello i ]', '[title="hello" s]', '[data-x*=""]',
]

NTH = [
    ':nth-child(1)', ':nth-child(2)', ':nth-child(odd)', ':nth-child(even)', ':nth-child(2n)', ':nth-child(2n+1)', ':nth-child(2N+1)',
    ':nth-child(-n+3)', ':nth-child(n)', ':nth-child(n+2)', ':nth-child(+3n-2)', ':nth-child(3n-1)', ':nth-child(0n+2)',
    ':nth-child( 2n + 1 )', ':nth-child(2n + 1)', ':nth-child(2n+ 1)', ':nth-child(2n +1)', ':nth-child(+2n+1)', ':nth-child(-2n+4)',
    ':nth-child(+ n)', ':nth-child(-n)', ':nth-child(- n)', ':nth-child(odd of .m)', ':nth-child(2n of li)', ':nth-child(1 of .m)',
    ':nth-child(n of .m)', ':nth-last-child(1)', ':nth-last-child(2)', ':nth-last-child(odd)', ':nth-last-child(2n+1)', ':nth-last-child(-n+2)',
    ':nth-last-child(2 of .m)', ':nth-of-type(1)', ':nth-of-type(2)', ':nth-of-type(odd)', ':nth-of-type(even)', ':nth-of-type(-n+2)',
    ':nth-last-of-type(1)', ':nth-last-of-type(2)', ':nth-last-of-type(2n+1)', 'li:nth-of-type(2n)', 'p:nth-of-type(1)',
    ':first-child', ':last-child', ':only-child', ':first-of-type', ':last-of-type', ':only-of-type',
    'li:first-of-type', 'li:last-of-type', 'li:only-of-type', 'td:first-of-type', 'th:first-of-type', 'tr:last-of-type',
]

PSEUDO = [
    ':root', 'html:root', ':not(div)', ':not(p)', ':not(.a):not(.b)', ':not(#stage)', 'p:not(#p1):not(#p2)',
    ':is(div)', ':is(p, span)', ':is(.a, #p2)', ':is(div, #stage p)', ':where(div)', ':where(p, span)', ':where(.a, #p2)',
    ':has(p)', ':has(> p)', ':has(+ p)', ':has(~ p)', ':has(> .inner)', ':has(> .deep)', ':has(.deep)', ':has(> p + p)', ':has(> a[href])',
    ':has(> div > p)', ':has(> span, > em)', ':has(> :is(span, em))', ':has(> p, > span)', ':has(p):has(li)', ':has(> ul li:nth-child(7))',
    ':lang(en)', ':lang(fr)', ':lang(en-US)', ':lang(en-us)', ':lang(de)', ':lang(*)', ':lang(fr, de)', ':lang("fr")', ':lang(e)',
    ':dir(ltr)', ':dir(rtl)', ':link', ':any-link', ':visited', 'a:link', 'a:any-link', ':target', ':empty', 'div:empty', ':hover', ':focus', 'a:hover',
    ':enabled', ':disabled', 'input:enabled', 'input:disabled', 'fieldset:disabled', ':checked', ':required', ':optional', 'input:optional',
    ':read-only', ':read-write', 'input:read-write', ':placeholder-shown', ':default', ':indeterminate', ':defined', 'x-foo:defined', 'foo:defined',
    ':modal', ':open', ':closed', ':valid', ':invalid', ':user-valid', ':autofill', ':focus-within', ':focus-visible', ':-webkit-any(p, span)',
    '::-moz-selection', ':-webkit-foo', ':-moz-hover', ':-ms-anything', ':-o-bar', ':-blink-x', ':HOVER', ':NOT(p)', ':Is(p)', ':ROOT',
    '::before', '::after', '::first-line', '::first-letter', '::marker', 'p::before', 'p::Selection', '::backdrop', '::placeholder', '::file-selector-button',
    ':before', ':after', ':first-line', ':first-letter', 'p:before', '::view-transition-group(root)', '::part(x)', '::highlight(x)', '::slotted(p)',
    '::before::first-line', '::after::first-letter', '::marker::first-line', '::before::after', '::first-line::before', '::first-letter::after',
    'p::before:hover', 'p:hover::before', '::before p', '::selection p', '::cue', '::cue-region', '::region', '::-webkit-before', '::-moz-after',
]

INVALID = [
    'p:foo', 'p::foo', 'p:', 'p::', 'p >', '> p', 'p,,q', 'p, q,', ', p', 'p:is()', 'p:where()', 'p:not()', 'p:has()',
    'p:nth-child()', 'p:nth-child(2n+)', 'p:nth-child(+)', 'p:nth-child(n+)', 'p:nth-child(3 n)', 'p:nth-child(2n 3)', 'p:nth-child(odd of .x)',
    'p:nth-of-type(2n of .x)', 'p:nth-child(of .x)', 'p:nth-child(2n+1!)', 'p:nth-child(-+-1)', 'p:nth-child(1e3)', 'p:nth-child(2.5)',
    ':has(> )', ':has(,)', '[href==x]', '[href=]', '[href~=""]', '[href~="a b"]', '[href^=""]', '[class~=a b]', '[=x]', '[*]', '[href="x" z]',
    'p:not(.a, :foo)', 'p:is(.a, p::before)', 'p:is(div, > p)', 'p:has(> p, .a:foo)', '*|p', '|p', 'ns|p', 'p || q', '::selection p',
    'p::before p', 'p:hover()', 'p::before()', 'p:nth-child(2)(3)', 'p:lang', 'p:dir', 'p:dir(auto)', 'p:is', 'p:where', 'p:has', 'p:nth-child',
    'p::first-line::first-line', 'p::before::before', '::part', '::part()', '::slotted', 'p:matches(a)', 'p:any-link(x)', 'p:-webkit-any()',
    'p:not(div, span', 'p:is(.a', '[href', '[href=x', 'p::', ':', '::', 'p: nth-child(2)', 'p.#a', 'p:*', 'p:[href]', 'p:[', '*p', 'p*',
]

NEST_CSS = '''#nest1 { color: red; }
#nest1 .inner { color: red; }
#nest1 { .deep { color: red; } }
#nest1 { & .deep { color: red; } }
#nest1 { > .inner { color: red; } }
#nest1 { + p { color: red; } }
#nest1 { ~ #fr1 { color: red; } }
#nest1 { .inner { .deep { color: red; } } }
#nest1 { .inner { & .deep { color: red; } } }
#nest1 { .inner { > .deep { color: red; } } }
#nest1 { &.outer { color: red; } }
#nest1 { &:is(.outer) { color: red; } }
#nest1 { :is(.inner) .deep { color: red; } }
#nest1 { :is(.inner) { color: red; } }
#nest1 { :where(.inner) { color: red; } }
#nest1 { :not(.inner) { color: red; } }
#nest1 { :has(.deep) { color: red; } }
#nest1 { @media screen { .deep { color: red; } } }
#nest1 { .deep { @media screen { color: red; } } }
#nest1 { color red; .deep { color: red; } }
#nest1 { .deep { color: red; } color red; }
#nest1 { & .deep { color: red; } & .inner { color: red; } }
@nest #nest1 .deep { color: red; }
@nest & .deep { color: red; }
#nest1 { .deep { color: red; } @media screen { .inner { color: red; } } .inner { color: red; } }
#nest1 { .inner { .deep { .nonexistent { color: red; } } } }
#nest1 { &:hover .deep { color: red; } }
#nest1 { .inner &:is(.outer) { color: red; } }
#nest1 { .inner & .deep { color: red; } }
& { color: red; }
& #nest1 { color: red; }
#nest1 { .deep:has(&) { color: red; } }
'''

NS_CSS = '''svg { color: red; }
SVG { color: red; }
rect { color: red; }
RECT { color: red; }
clipPath { color: red; }
clippath { color: red; }
CLIPPATH { color: red; }
foreignObject { color: red; }
foreignobject { color: red; }
math { color: red; }
mi { color: red; }
MI { color: red; }
svg rect { color: red; }
svg > rect { color: red; }
svg|rect { color: red; }
*|rect { color: red; }
|rect { color: red; }
div { color: red; }
DIV { color: red; }
[id] { color: red; }
[viewBox] { color: red; }
[viewbox] { color: red; }
'''

SHEETS_CSS = '''p { color: red; }
'''

SHEETS_LINK = 'linked.css'


def rules_page(rules):
    out = []
    for r in rules:
        if r.startswith(':') or r.startswith('::'):
            r = '*' + r
        out.append('%s { color: red; }' % r)
    return '\n'.join(out) + '\n'


def page(name, css, extra_head=''):
    return ('<!DOCTYPE html>\n<html lang="en"><head><meta charset="utf-8"><title>%s</title>\n%s<style>\n%s</style>\n</head>\n<body>\n%s</body></html>\n'
            % (name, extra_head, css, STAGE))


def main():
    os.makedirs(OUT, exist_ok=True)
    pages = {
        'basic': page('basic', rules_page(BASIC)),
        'attrs': page('attrs', rules_page([a for a in ATTRS if a])),
        # the pseudo-class alone (what stands before the first colon of an entry is dropped)
        'nth': page('nth', rules_page([e + n[n.index(':'):] for e in ('li', 'ol > *', 'td') for n in NTH])),
        'pseudo': page('pseudo', rules_page(PSEUDO)),
        'pseudo-el': page('pseudo-el', rules_page(PSEUDO[65:])),
        'invalid': page('invalid', rules_page(['p', 'div']) + '\n' + '\n'.join('%s { color: red; }' % r for r in INVALID) + '\np { color: blue; }\n'),
        'invalid-list': page('invalid-list', '\n'.join('p, %s { color: red; }' % r for r in INVALID[:20]) + '\ndiv { color: red; }\n'),
        'nest': page('nest', NEST_CSS),
        'ns': page('ns', NS_CSS),
        'sheets': page('sheets', SHEETS_CSS, '<link rel="stylesheet" href="%s">\n<link rel="alternate stylesheet" href="nope.css">\n<link rel="STYLESHEET " href="linked2.css">\n<link rel="stylesheet" href="https://example.org/x.css">\n' % SHEETS_LINK),
    }
    for name, text in pages.items():
        with open(os.path.join(OUT, name + '.html'), 'w', encoding='utf-8', newline='\n') as h:
            h.write(text)
    with open(os.path.join(OUT, 'linked.css'), 'w', encoding='utf-8', newline='\n') as h:
        h.write('/* a linked sheet */\nspan { color: red; }\n@media screen { em { color: red; } }\n')
    with open(os.path.join(OUT, 'linked2.css'), 'w', encoding='utf-8', newline='\n') as h:
        h.write('#stage { color: red; }\n')
    print('%d pages in %s' % (len(pages), OUT))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
