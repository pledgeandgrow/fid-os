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

# A field whose pattern the value must fit: what Chrome says needs the regular expressions,
# which the engine does not hold yet (the page differs until it does)
PATTERN_STAGE = '''<div id="stage"><form id="pf">
<input id="p1" type="text" pattern="[0-9]+" value="12"><input id="p2" type="text" pattern="[0-9]+" value="ab">
<input id="p3" type="text" pattern=""><input id="p4" type="text" pattern="a.c" value="abc"><input id="p5" type="text" pattern="a.c" value="ac">
<input id="p6" type="text" pattern="^[a-z]+$" value="Ab"><input id="p7" type="text" pattern="\\d{2,3}" value="12">
<input id="p8" type="text" pattern="(foo|bar)" value="bar"><input id="p9" type="text" pattern="[" value="x">
<input id="p10" type="email" pattern=".+@x" value="a@y"><input id="p11" type="date" pattern="x" value="2020-01-01">
<input id="p12" type="text" pattern="[0-9]+" value=""><input id="p13" type="text" pattern="[0-9]+" required="" value="">
</form></div>
'''

PATTERN = [':valid', ':invalid', 'input:valid', 'input:invalid', 'form:valid', 'form:invalid', 'input:optional:invalid']

# The forms of An+B, as they are asked of Chrome one selector a page (tools/gen_cssgolden.py)
NTH_FORMS = [
    '1', '+1', '-1', '0', '-0', '+0', '2n', '-3n', '+n', 'n', '-n', 'N', '+N', '2n+1', '2n-1', '2n - 1', '2n -1',
    '2n+0', 'n+3', 'n-3', 'n - 3', 'n- 3', '+n-3', '-n+4', '-n-3', '3n-2', '0n+2', '2N+1', '-N+1', 'EVEN', 'Odd', 'even', 'odd',
    'odd of .m', '1 of .m', '-n+2 of .m', '2n of li', '2n+1 of .m .n', '  2n+1  ', '(2n+1)', '+2n-1', '2n + 1', 'n +3',
    '+n+1', '+n of .m', '+N-3', '2n+1 of .m,.n', '2n+1 of #a, #b',
    '2n 1', '3 n', '-n 3', 'n 3', '+ n', '- n', '+ 2n', '- 2n', '- 5', '+ 5', '1e3', '2.5', '', 'n+', '+', 'n+-1',
    # after a sign (in the word or alone) the number is written without its own sign
    'n+ +1', 'n- -3', 'n-+3', '2n + +1', '2n- -3', 'n - 3',
    '2n+0.5', 'odd, even', 'of .m', '2n+1 of', '2n+1 OF .m', '2n+1!important', '(2n+1)', '((2n+1))', '(odd)',
    '+odd', 'even of .m', '2n+1 of li,', '2n+1 of ,li', '2n+1 of li, ', '2n+1 of @media', '2n+1 of {}', '2n+1 of > .m',
]


# valid, one that is; a number outside its range; radios no one has chosen),
# and lists of elements for `of S`, :has() from the left, and the case of a
# type selector outside HTML
FORM_STAGE = '''<div id="wrap">
<p id="p1" class="a">x</p><p id="p2">y</p><p id="p3" class="b">z</p>
<ul id="u1"><li id="l1" class="m">1</li><li id="l2">2</li><li id="l3" class="m">3</li><li id="l4">4</li><li id="l5">5</li><li id="l6">6</li><li id="l7">7</li></ul>
<div id="d1"><ul id="u2"><li id="m1">1</li><li id="m2">2</li><li id="m3">3</li><li id="m4">4</li><li id="m5">5</li><li id="m6">6</li><li id="m7">7</li></ul></div>
<form id="f1">
<input id="i1" required><input id="i2" disabled><input id="i3" readonly>
<fieldset id="fs1"><legend>L</legend><input id="i4"></fieldset>
<input id="i5" type="checkbox"><input id="i6" type="radio" name="r"><input id="i7" type="radio" name="r">
<input id="i8" type="radio" name="q" checked><input id="i9" type="radio" name="s">
<button id="b1">go</button>
<input id="i10" type="number" min="1" max="5" value="9"><input id="i11" type="number" min="1" max="5" value="3"><input id="i12" type="range">
<input id="i13" type="email"><input id="i14" type="url" value="x">
<textarea id="t1"></textarea><textarea id="t2" readonly></textarea><select id="s1"><option></option></select>
<select id="s2"><option id="o1">a</option><option id="o2" selected="">b</option><option id="o3" disabled="">c</option></select>
<select id="s3"><option id="o4" disabled="">d</option><option id="o5">e</option></select>
<select id="s4" multiple=""><option id="o6">f</option><option id="o7" selected="">g</option></select>
<output id="out1">x</output><datalist id="dl1"><option id="o8">h</option></datalist>
<progress id="pg1" value="3" max="10"></progress><meter id="mt1" value="3" min="0" max="10"></meter>
<button id="b2" disabled="">x</button><button id="b3" type="submit" required="">x</button><button id="b4" type="reset">x</button>
<input id="i16" type="hidden"><input id="i17" type="reset"><input id="i18" type="button"><input id="i19" type="submit">
<input id="i20" type="number"><input id="i21" type="number" min="2" value="1"><input id="i22" type="date"><input id="i23" type="color">
<input id="i26" type="text" maxlength="2" value="abc">
<input id="i27" type="text" required="" value="x"><input id="i28" type="checkbox" required=""><input id="i29" type="email" value="a@b">
<input id="i30" type="text" placeholder="p"><input id="i31" type="text" placeholder=""><input id="i32" type="text" placeholder="p" value="v">
<input id="i33" step="2" type="number" value="3"><input id="i34" type="number" value="x"><input id="i35" type="url" value="http://x">
<input id="i36" type="file" required=""><input id="i37" type="file" multiple=""><input id="i38" type="image"><input id="i39" type="text" readonly="" required="">
</form>
<div id="out"><input id="k1"><input id="k2" required=""><textarea id="k3" required=""></textarea><select id="k4"><option></option></select><button id="k5">x</button></div>
<form id="f3"><input id="j2" required=""><input id="j3" type="checkbox" checked=""><button id="j4">x</button></form>
<form id="f4"><input id="j5" type="text" value=""><input id="j6" type="radio" name="z"><button id="j7" disabled="">x</button></form>
<svg id="sv"><clipPath id="cp1"></clipPath><rect id="r1" viewBox="0 0 1 1"></rect></svg>
</div>
'''

MATCH = [
    ':has(> ul li:nth-child(7))', ':has(> div > p)', 'body > div > p:has(+ p)', ':has(+ ul)', 'ul:has(+ ul)', 'div:has(+ ul)', 'div:has(~ ul)',
    'form:has(> input:required)', 'form:has(input:invalid)', 'fieldset:has(+ input)', 'ul:has(> :nth-child(7))',
    ':has(> ul > li:nth-child(2):nth-child(odd))', ':has(> ul > li:nth-child(7))', ':has(> ul > li:nth-child(8))', ':has(li:nth-child(7))',
    'li:nth-child(2n of .m)', 'li:nth-child(odd of .m)', '#wrap li:nth-child(even of .m)', 'li:nth-child(-n+2 of .m)', ':nth-child(1 of li.m)',
    'ul > :nth-child(2n of li:not(.m))', 'li:nth-child(2n)', 'li:nth-last-child(1)', 'li:nth-last-child(1 of .m)', 'li:first-of-type',
    'li:nth-last-of-type(2n+1 of .m)', 'li:nth-child(2n of)', 'li:nth-child(2n OF .m)', 'li:nth-child(2n+1 of .m .n)', 'li:nth-child(0 of .m)',
    'p:is(div, > p)', '#wrap p:is(div, > p)', 'p:not(.b)', '#wrap > p:not(.b)', ':is(ul, ol) > :is(li, p)', 'ul:is(:nth-child(4))',
    ':is(#wrap ul li):nth-child(3)', 'li:is(:nth-child(2n)):not(.m)', 'li:not(.m):nth-child(odd)', ':is(div form, #f1) input:disabled',
    ':valid', ':invalid', 'form:valid', 'form:invalid', 'input:valid', 'input:invalid', 'fieldset:valid', 'fieldset:invalid', ':user-valid', ':user-invalid',
    'button:valid', 'button:invalid', 'output:valid', 'option:valid', 'select:valid', 'select:invalid', 'textarea:valid', 'textarea:invalid',
    ':required', ':optional', 'button:optional', 'input:optional', 'button:required', ':optional:disabled', 'input:required:invalid', 'input:optional:invalid',
    'input:in-range', 'input:out-of-range', 'input[type=number]:in-range', 'input[type=number]:out-of-range', 'input[min]:in-range', 'input[min][max]:invalid',
    ':read-write', 'input:read-write', 'textarea:read-write', ':read-only', 'input:read-only', 'svg:read-only', 'rect:read-only', 'textarea:read-only', 'select:read-only',
    'input:is([type=radio], [type=checkbox]):indeterminate', 'input:not([type=radio]):not([type=checkbox]):read-write',
    ':indeterminate', 'input:indeterminate', ':checked', ':disabled', ':enabled', 'option:checked', 'option:default', 'input:default', ':default',
    ':indeterminate:checked', 'input[type=checkbox]:indeterminate', 'form:has(> button:disabled)', 'form:has(> input:checked)',
    ':placeholder-shown', 'input:placeholder-shown', 'textarea:placeholder-shown',
    'clippath', 'CLIPPATH', '[viewbox]', '*|p', '|p', 'svg|rect', '*|clipPath', 'svg > :first-child', 'svg :nth-child(2)', 'clipPath > rect', 'rect[viewBox]',
    'p:nth-child(2)', 'ul > li:nth-child(odd)', 'li + li', 'li ~ li:nth-child(7)', 'legend + input', 'input ~ button', 'button + input',
    ':root', ':empty', 'div:empty', 'input:empty', 'option:empty', ':lang(en)', ':dir(ltr)',
]

# Which style elements are sheets of the document, and which links: one
# rule a sheet, named by it (.z9 is the head's own style element). The
# links of the head point each to a file of its own (t/a.css, t/b.css...:
# SHEETS2_LINKS), so that which of them is read is seen by its rule
SHEETS2_HEAD = '''<style>.a1 { color: red; }</style>
<style type="text/css">.a2 { color: red; }</style>
<style type="text/plain">.a3 { color: red; }</style>
<style type="TEXT/CSS">.a4 { color: red; }</style>
<style type="text/css; charset=utf-8">.a5 { color: red; }</style>
<style media="print">.a6 { color: red; }</style>
<style disabled="">.a7 { color: red; }</style>
<style title="x">.a8 { color: red; }</style>
<link rel="stylesheet" type="text/plain" href="t/a.css">
<link rel="stylesheet" href="t/b.css">
<link rel="stylesheet alternate" href="t/c.css">
<link rel="alternate stylesheet" href="t/d.css">
<link rel="stylesheet" href="t/e.css" disabled="">
<link rel="stylesheet" href="t/f.css" media="print">
<link rel="stylesheet" href="t/g.css" title="t">
<link rel="stylesheet" href="t/h.css" type="text/css">
<link rel="stylesheet" href="t/i.css" type="TEXT/CSS">
<link rel="stylesheet" href="t/j.css" type="text/css; charset=utf-8">
<link rel="stylesheet" href="t/k.css" type=" text/css ">
<link rel="  stylesheet  " href="t/l.css">
<link rel="stylesheet" href="t/m.css" media="print, screen">
<link rel="stylesheet" href="t/n.css" type="">
<link rel="STYLESHEET" href="t/o.css">
<link rel="stylesheet" href="t/p.css" id="lp">
<link rel="stylesheet" href="t/q.css" async="">
<link rel="icon stylesheet" href="t/r.css">
<link rel="stylesheet icon" href="t/s.css">
<link rel="stylesheet" href="t/nope.css">
<link rel="stylesheet" href="https://example.org/x.css">
'''

SHEETS2_STAGE = '''<div id="stage"><span id="s1">x</span><table id="t1"><tr><td id="d1">t</td></tr></table></div>
<div><style>.b1 { color: red; }</style></div>
<svg><style>.b2 { color: red; }</style></svg>
<svg><foreignObject><div><style>.b3 { color: red; }</style></div></foreignObject></svg>
<svg><link rel="stylesheet" href="linked2.css"/></svg>
<template><style>.b4 { color: red; }</style></template>
<noscript><style>.b5 { color: red; }</style></noscript>
<p><style>.b6 { color: red; }</style></p>
<table><style>.b7 { color: red; }}</style><tr><td><style>.b8 { color: red; }</style></td></tr></table>
<math><style>.b9 { color: red; }</style></math>
<div><style type="text/css" media="screen">.c1 { color: red; }</style></div>
<style scoped="">.c2 { color: red; }</style>
<svg><style type="text/css">.c3 { color: red; }</style></svg>
<svg><style type="text/plain">.c4 { color: red; }</style></svg>
<div><style title="" media="">.c5 { color: red; }</style></div>
<style></style><style>/* nothing */</style><style>@import url(linked.css);</style><style>@charset "utf-8"; .c6 { color: red; }</style>
<style>@import "sub/imp1.css"; .d1 { color: red; }</style>
<style>@import url(sub/imp2.css) print; .d2 { color: red; }</style>
<style>.d3 { color: red; } @import url(linked.css); .d4 { color: red; }</style>
<style>@import url(nothere.css); .d5 { color: red; }</style>
<style>@import url('sub/imp3.css') screen and (min-width: 1px);</style>
<style>@import url(sub/imp4.css);@import url(linked.css);</style>
<style>@import url("sub/imp6.css") layer(x); .d6 { color: red; }</style>
<style>@import supports(display: block) url("sub/imp7.css"); .d7 { color: red; }</style>
<link rel="stylesheet" href="t/u.css"><link rel="stylesheet" href="t/v.css">
'''

# the sheets the page links and imports (sub/imp1.css imports one more, beside it)
SHEETS2_FILES = {
    'linked2.css': '#stage { color: red; }\n',
    'sub/imp1.css': '@import url(imp5.css);\n/* a sheet imported by a string */\n.i1a { color: red; }\n@media screen { .i1b { color: red; } }\n',
    'sub/imp2.css': '/* imported for print only */\n.i2 { color: red; }\n',
    'sub/imp3.css': '/* imported for a screen wide enough */\n.i3 { color: red; }\n',
    'sub/imp4.css': '/* the first of two imports in one sheet */\n.i4 { color: red; }\n',
    'sub/imp5.css': '/* imported by an imported sheet: found beside it */\n.i5 { color: red; }\n',
    'sub/imp6.css': '/* imported into a layer */\n.i6 { color: red; }\n',
    'sub/imp7.css': '/* imported under a condition of support */\n.i7 { color: red; }\n',
}
for _n in 'abcdefghijklmnopqrstuv':
    SHEETS2_FILES['t/%s.css' % _n] = '.l%s { color: red; }\n' % _n




# tests/css_checks.fd): what stands, and what is dropped without taking
# the rule that follows with it
VALID = [
    'p', '*', '*|*', '*|p', 'p.a', 'p#b', 'p:hover', ':HOVER', ':NOT(p)', ':Is(p)', ':ROOT', ':before',
    'p::Selection', 'p:hover::before', '::cue', '::cue(b)', '::-webkit-before', '::view-transition-group(root)',
    '::part(x)', '::part()', '::highlight(x)', '::slotted(p)', '::slotted()', ':-webkit-any(p, span)',
    'p:dir(auto)', 'p:dir(ltr)', 'p:lang(en)', 'p:nth-child(odd of .x)', 'p:nth-child(2n+1 of .m .n)', 'p:nth-of-type(+3)',
    'p:nth-last-child(-n+4)', 'p:is()', 'p:where()', 'p:is(.a, :foo)', 'p:is(div, > p)', ':has(> p)', ':has(> :is(span, em))',
    ':has(+ p ~ span)', "html:not([data-theme='dark'])",
    '[ href ]', "[title = 'hello']", '[title=hello i ]', "[data-x='a'i]", '[data-x=a i/*c*/]',
    "[href^='']", "[href$='']", "[href*='']", "[href='']", "[href~='']", "[href~='a b']", "[lang|='']", "[href='x' I]", '[a=b i]',
    'p, q', 'p:is(.a, .b)', ':is(p):is(q)', '*|*:is(*)',
    'p::file-selector-button', 'p::placeholder', 'dialog::backdrop', 'li::marker', 'p::first-line', 'p::first-letter',
    'a:any-link', 'input:autofill', 'input:user-valid', 'div:popover-open', ':focus-visible', 'video:playing', 'video:paused',
    'input:user-invalid', ':target', 'input:default', 'details:open', ':modal', ':fullscreen', ':picture-in-picture',
    'x-foo:defined', 'input:placeholder-shown', 'fieldset:disabled', ':current', ':past', ':future',
    'audio:seeking', 'audio:buffering', 'audio:stalled', 'audio:muted', 'audio:volume-locked', 'input:-webkit-autofill',
    '::view-transition-old(root)', '::view-transition', '::-webkit-input-placeholder', '::search-text', '::target-text',
    '::scroll-marker', '::scroll-marker-group', '::details-content', '::spelling-error', '::grammar-error', ':focus-within', ':open',
    'p:nth-child(2n +1)', 'p:nth-child(2n - 1)', 'p:nth-child(n +3)', 'p:nth-child(n- 3)', 'p:nth-child(+2n)', 'p:nth-child(+n-3)',
    'p:nth-child(2N+1)', 'p:nth-child(-N+1)', 'p:nth-child(+N)', 'p:nth-child(n+0)', 'p:nth-child(0)', 'p:nth-child(-0)', 'p:nth-child(+0)',
    'p:nth-child(Odd)', 'p:nth-child(EVEN)', 'p:nth-child(1 of .m)', 'p:nth-child(-n+2 of .m)', 'p:nth-child(2n of li)',
    'p:nth-child(  2n+1  )', 'p:nth-child(3n-2)', '[data-x=A i][data-y=b I]', '[|href]', '[|lang|=en]', '::slotted(*)',
    'p:nth-child(even of .m)', 'p:nth-child(2n+1 of .m, .n)', '::view-transition-image-pair(x)', 'p:horizontal', 'p:vertical',
    'p:window-inactive', '.x::-webkit-scrollbar', '.x::-webkit-scrollbar-track:horizontal', '.x::-webkit-scrollbar-thumb:disabled',
    '::-webkit-scrollbar-button:hover', '::-webkit-scrollbar-corner:enabled', '::-webkit-scrollbar-track-piece:window-inactive',
    '::-webkit-resizer:vertical', '::-webkit-scrollbar-track:Vertical',
    '::-webkit-scrollbar-track:horizontal:vertical:enabled:disabled:hover:window-inactive', '::-webkit-scrollbar:active',
    '::-webkit-scrollbar-track:is(.x)', '::-webkit-scrollbar:where(.x)', '::-webkit-scrollbar:hover:hover', 'div::-webkit-scrollbar-track:horizontal',
    'input::-webkit-scrollbar:disabled', '::-webkit-scrollbar:disabled:hover', '#a::-webkit-scrollbar-track:hover:disabled',
    'x:horizontal:vertical',
    # asked after the first comparison of this page (December 22, 2026)
    'p:dir(er)', 'p:dir(LTR)', 'p:dir( ltr )', 'p:dir(ltr )', 'p:lang( en )', 'p:lang(en )', 'p:is(::before)', 'p:where(::before, p::after)',
    'li:nth-child(+n+1)', 'li:nth-child(+n)', 'li:nth-child(+N-3)', 'li:nth-child(+n of .m)', 'p:nth-child(2n+1 of .m,.n)',
    'p:nth-child(2n+1 of & .m)', 'p:nth-child(even of li)', 'p:nth-child(N of li)', 'p:nth-child(0 of li)', 'p:nth-child(-1 of li)',
    'p:nth-child(+2n-1 of li)', 'p:nth-child(2n+1 of li:hover)', 'p:nth-child(2n+1 of ::before)', 'p:nth-child(2n+1 of #a, #b)',
    '::cue(a)', '::cue(p)', '::cue(*)', '::cue( a , b )', '::part(a b)', '::part( a )', '::slotted(p)', '::slotted(:hover)', '::slotted(|a)',
    '::slotted(*|p)', '::highlight(a)', '::highlight(*)', '::view-transition-group(a)', '::view-transition-group(root)',
    '::view-transition-image-pair(a)', '::view-transition-old(a)', '::view-transition-new(a)', '[*|lang]', "[*|href='x']", 'a[*|href]',
    "a[|href]", "[href='x' i/*c*/]", "[href='x'/*c*/i]",
]

# Dropped by Chrome, and the rule that follows stands
DROPPED = [
    'p:foo', 'p::foo', 'p:', 'p::', 'p >', '> p', 'p,,q', 'p,', ',p', ', p, q',
    'p:not(.a, :foo)', 'p:has(> p, .a:foo)', 'ns|p', 'p || q', '::selection p', 'p::before p', 'p::before::first-line',
    'p::before::before', 'p::before:hover', 'p:hover()', 'p::before()', 'p:nth-child(2)(3)', 'p:lang', 'p:dir', 'p:is', 'p:where',
    'p:has', 'p:nth-child', '::part', '::slotted', '::highlight', "p:lang('fr')", 'p:lang(fr, de)', 'p:lang(*)', ':closed',
    ':-webkit-foo', ':-moz-hover', ':-ms-anything', ':-o-bar', ':-blink-x', '::-moz-selection', '::-moz-after', '::cue-region',
    '::region', '[href==x]', '[href=]', '[=x]', '[*]', "[href='x' z]", '[data-x=a s]', '[data-x=a S]', '[data-x=a x]', '[data-x=a i s]',
    'p.#a', 'p:*', 'p:[href]', '*p', 'p*', ':-webkit-any()', 'p:-moz-any(p)', 'p:matches(a)', 'p:any(p)',
    'p:lang(fr de)', 'p:dir()', ':hover(:focus)', '::before(x)', '::marker(x)', '::selection(p)', '::first-line(p)',
    '::placeholder(x)', '::backdrop(x)', '::file-selector-button(x)', '::view-transition-group()', '::view-transition-group(root) p',
    'p::first-line:first-child', '[a|b]', '[*a]',
    'p:nth-child(2n 1)', 'p:nth-child(3 n)', 'p:nth-child(-n 3)', 'p:nth-child(n 3)', 'p:nth-child(+ n)', 'p:nth-child(- n)',
    'p:nth-child(+ 2n)', 'p:nth-child(- 2n)', 'p:nth-child(- 5)', 'p:nth-child(+ 5)', 'p:nth-child(1e3)', 'p:nth-child(2.5)',
    'p:nth-child(of .m)', 'p:nth-child(2n+1 .m)', 'p:nth-child(2n+1 of)', 'p:nth-child(2n+1 OF .m)', 'p:nth-child(2n+1!important)',
    'p:nth-child(+)', 'p:nth-child(n+)', 'p:nth-child(-+-1)', 'p:nth-child(2n+0.5)', 'p:nth-child(odd, even)',
    'p:nth-child(odd .m)', 'p:nth-child(2n+1 of, .m)', 'p:nth-child(2n+1 of )', 'p:nth-child(n of 3)',
    'p:nth-of-type(2n of .x)', 'p:nth-child(*|li)', 'p:is(div, > p))', 'p:has(>)', 'p:has(+)', 'p:has(~)',
    'p:has(!)', 'p:has(.a:)', 'p:has(:)', 'p:has(::before)', 'p:has(::first-line)', 'p:not(::before)', ':has(p, ::before)',
    'p:dir(LTR auto)', 'p:lang(en) p:lang', 'p:lang(3x)', '::part(*)',
    'p:nth-child(1) p:nth-child', 'p, q:r', 'p:-webkit-any(p, :foo)', ':has(p, :foo)',
    '[href=1x]', '[1href]', '[.href]', '[href.0]',
    'p::after::first-letter', '::first-letter::selection', 'p:hover::first-line:hover', 'p::selection::selection',
    '::visted', ':visited(x)', ':root(x)', ':empty(x)', ':first-child(1)', ':link(x)', ':defined(x)', ':modal(x)', ':open(x)',
    ':fullscreen(x)', ':checked(x)', ':disabled(x)', ':enabled(x)', ':required(x)', ':optional(x)', ':read-only(x)', ':read-write(x)',
    ':default(x)', ':indeterminate(x)', ':placeholder-shown(x)', ':focus(x)', ':hover(x)', ':active(x)', ':target-within(x)',
    ':-webkit-any(p, q, r))', '::cue-region(b)', '::view-transition(x)', 'p:not(div, span))',
    # what may follow the pseudo-element of a scroll bar: six pseudo-classes, and :is() with nothing kept of it
    '::-webkit-scrollbar-track::before', '::-webkit-scrollbar-track:focus', '::-webkit-scrollbar-track:horizontal:focus',
    '::-webkit-scrollbar-track:horizontal::before', '::before:horizontal', '::-webkit-scrollbar-track:horizontal:not(.x)',
    '.x::-webkit-scrollbar-track:horizontal:not(.x)', '::-webkit-scrollbar:focus-visible', '::-webkit-scrollbar:visited',
    '::-webkit-scrollbar:link', '::-webkit-scrollbar:checked', '::-webkit-scrollbar:read-only', '::-webkit-scrollbar:required',
    '::-webkit-scrollbar:indeterminate', '::-webkit-scrollbar:valid', '::-webkit-scrollbar:target', '::-webkit-scrollbar:lang(en)',
    '::-webkit-scrollbar:dir(ltr)', '::-webkit-scrollbar:nth-child(1)', '::-webkit-scrollbar:root', '::-webkit-scrollbar:empty',
    '::-webkit-scrollbar:any-link', '::-webkit-scrollbar:autofill', '::-webkit-scrollbar:user-valid',
    '::-webkit-scrollbar:placeholder-shown', '::-webkit-scrollbar:default', '::-webkit-scrollbar:modal', '::-webkit-scrollbar:fullscreen',
    '::-webkit-scrollbar:defined', '::-webkit-scrollbar:open', '::-webkit-scrollbar:optional', '::-webkit-scrollbar-track:horizontal div',
    '::-webkit-input-placeholder:horizontal', '::-webkit-scrollbar-track::selection', '::-webkit-scrollbar-track:horizontal::-webkit-scrollbar-thumb',
    'p::first-line:horizontal', '::selection:horizontal', '::placeholder:disabled',
    # asked after the first comparison of this page (December 22, 2026): names Chrome 158 does not hold;
    # what a functional pseudo-element takes; An+B between one more pair of parentheses
    ':target-within', 'input:blank', ':nth-col(2)', ':nth-last-col(odd)', 'video:deferred', 'video:invisible', 'video:rendered',
    ':bottom', ':top', '::search-text()', '::target-text()', '::view-transition()', ':target-within(x)',
    "p:dir('ltr')", 'p:dir(3)', 'p:dir(*|ltr)', 'p:dir(ltr, rtl)', 'p:dir(ltr,, rtl)', 'p:lang()', "p:lang('en')", 'p:lang(,)',
    '::cue()', "::cue('b')", '::cue(a b)', '::cue(a, )', '::cue(,)', '::cue(a,)', '::cue(a, b, )', '::part(*)', "::part('a')", '::part(1a)',
    '::part(a,)', '::part(a, b)', '::slotted(p b)', '::slotted(::before)', '::slotted(a, b)', '::slotted()', '::slotted(p, )',
    '::highlight(a, b)', "::highlight('a')", '::highlight(:hover)', '::highlight(a, *)', '::highlight(*, a)',
    '::view-transition-group(a, b)', "::view-transition-group('a')", '::view-transition-group(:root)', '::view-transition-group(*, a)',
    '::view-transition-group(a, *)', '::-webkit-before(x)', '::-webkit-anything(a)', '::-webkit-scrollbar(x)', '::-webkit-input-placeholder()',
    '::scroll-marker(*)', '::scroll-marker-group(*)', '::details-content(a)', "[lang|='en'|]", "[href='x' i I]", "[href='x' I i]",
    'p:nth-child(2n+1 of > .m)', 'p:nth-child(2n+1 of li,)', 'p:nth-child(2n+1 of ,li)', 'p:nth-child(2n+1 of li, )',
    'p:nth-child(2n+1 of li))', 'p:nth-child(2n+1 of @media)', 'p:nth-child(2n+1 of {})', 'p:nth-child((2n+1))', 'p:nth-child((odd))',
    'p:nth-child((even))', 'p:nth-child((-n+3))', 'p:nth-child(((2n+1)))', 'p:nth-child((2n+1) )', 'p:nth-child( (2n+1) )',
    'p:nth-child(( 2n+1 ))', 'p:nth-child((1))', 'p:nth-child((+2n-1))', 'p:nth-child((2n+1 of .m))', 'p:nth-child((2n+1) of .m)',
    'p:nth-child(()2n+1)', 'p:nth-child((2n+1)(3))', 'p:nth-child((2n) + 1)', 'p:nth-child((n+3))', 'p:nth-child((3n-2) of li)',
    'li:nth-child(+odd)', 'li:nth-child(+-n)', 'li:nth-child(+ n-3)', 'li:nth-child(+N of .m)',
]

# Dropped by Chrome, and all that follows them too (a block is left open: the rest of the sheet is in it)
OPEN = [
    'p:not(div, span', 'p:is(.a', '[href', '[href=x', 'p:[', 'p:not(', 'p:is(.a, p', '[href="x',
    'p:nth-child(2n+1 of li', 'p:nth-child(2n+1 of [', 'p:nth-child(2n+1 of li{', 'p:nth-child((2n+1)',
]


def rules_page(rules):
    out = []
    for r in rules:
        if r.startswith(':') or r.startswith('::'):
            r = '*' + r
        out.append('%s { color: red; }' % r)
    return '\n'.join(out) + '\n'


def page(name, css, extra_head=''):
    return page_on(name, css, STAGE, extra_head)


def page_on(name, css, body, extra_head=''):
    return ('<!DOCTYPE html>\n<html lang="en"><head><meta charset="utf-8"><title>%s</title>\n%s<style>\n%s</style>\n</head>\n<body>\n%s</body></html>\n'
            % (name, extra_head, css, body))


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
        'match': page_on('match', rules_page(MATCH), FORM_STAGE),
        'pattern': page_on('pattern', rules_page(PATTERN), PATTERN_STAGE),
        # which style elements and links are sheets of the document, and in what order
        'sheets2': page_on('sheets2', '.z9 { color: red; }\n', SHEETS2_STAGE, SHEETS2_HEAD),
        'valid2': page('valid2', rules_page(VALID)),
        'invalid2': page('invalid2', ''.join('%s { color: red; }\ndiv { color: red; }\n' % r for r in DROPPED)),
    }
    # a selector that leaves a block open takes all that follows: one page each
    for i, r in enumerate(OPEN):
        pages['open%d' % (i + 1)] = page('open', '%s { color: red; }\ndiv { color: red; }\n' % r)
    for name, text in pages.items():
        with open(os.path.join(OUT, name + '.html'), 'w', encoding='utf-8', newline='\n') as h:
            h.write(text)
    with open(os.path.join(OUT, 'linked.css'), 'w', encoding='utf-8', newline='\n') as h:
        h.write('/* a linked sheet */\nspan { color: red; }\n@media screen { em { color: red; } }\n')
    with open(os.path.join(OUT, 'linked2.css'), 'w', encoding='utf-8', newline='\n') as h:
        h.write('#stage { color: red; }\n')
    for name, text in SHEETS2_FILES.items():
        os.makedirs(os.path.dirname(os.path.join(OUT, name)), exist_ok=True)
        with open(os.path.join(OUT, name), 'w', encoding='utf-8', newline='\n') as h:
            h.write(text)
    print('%d pages in %s' % (len(pages), OUT))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
