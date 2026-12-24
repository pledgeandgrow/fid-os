# gen_cssprops.py — the properties of style as Chrome knows them, measured
# and kept as a source file of the engine (cssprops.fd): for the cascade's
# fourth part (the values).
#
#   python -I -B -X utf8 engine/tools/gen_cssprops.py
#
# Chrome, installed on the host by the user (nothing is downloaded), runs
# headless on one page of ours, whose probe asks:
#  - the names: what getComputedStyle enumerates (Chrome's longhands, the
#    -webkit- ones among them), in its order;
#  - the initial value of each: what an element computes to under `all:
#    initial` (the reference is a div so set; the child asked of is a div
#    under it);
#  - whether a value set on a parent is the child's (inherited): the first
#    value of a list of candidates that Chrome accepts and that changes the
#    child's computed value ('?': no candidate showed anything: the property
#    may need a box, a list, a value the list has not);
#  - the shorthands (the names CSSStyleDeclaration has that are no longhand)
#    and, for each, the longhands whose computed value changes when it is
#    set on the element, with the value that was set.
# The raw answers are kept in build/css-props.json as well.
# Chrome 158.0.8127.90, December 23, 2026.
import html
import json
import os
import re
import shutil
import subprocess
import sys
import urllib.parse

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
OUT = os.path.join(ROOT, 'cssprops.fd')
RAW = os.path.join(ROOT, 'build', 'css-props.json')
PAGE = os.path.join(ROOT, 'build', 'css-props.html')

CHROMES = (
    r'C:\Program Files\Google\Chrome\Application\chrome.exe',
    r'C:\Program Files (x86)\Google\Chrome\Application\chrome.exe',
    r'C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe',
    r'C:\Program Files\Microsoft\Edge\Application\msedge.exe',
)

CANDIDATES = [
    'none', 'normal', 'auto', '1px', '1', '0', 'red', '10%', '1em', 'solid', 'block', 'center', 'wrap', 'uppercase',
    'hidden', 'visible', 'italic', '700', '16px', '1.5', '0.5', 'stretch', 'inline-block', '0 0', 'column', 'both',
    'rgba(1, 2, 3, 0.5)', 'a, b', 'monospace', 'small-caps', 'disc', '1px 2px', 'capitalize', 'nowrap', 'pre', 'pre-wrap',
    'break-word', 'rtl', 'vertical-rl', '2', '10px', '100', '50% 50%', 'space-between', 'flex', 'grid', 'table',
    'list-item', 'inline', 'baseline', 'middle', 'sub', 'justify', 'left', 'right', 'end', 'ellipsis', 'clip', 'scroll',
    'preserve-3d', 'avoid', 'landscape', 'portrait', 'fixed', 'absolute', 'relative', 'sticky', 'small', 'large',
    'larger', 'smaller', 'x-large', 'bold', 'bolder', 'lighter', '900', 'medium', 'thin', 'thick', 'dot', 'circle',
    'square', 'decimal', 'inside', 'collapse', 'separate', 'hide', 'top', 'bottom', 'ltr', 'isolate', 'bidi-override',
    'loose', 'strict', 'anywhere', 'manual', 'invert', '2px', '3', '-1', '50%', '0px', '1%', '999', 'contain', 'padding-box',
    'border-box', 'content-box', 'repeat', 'no-repeat', 'round', 'space', 'serif', 'sans-serif', 'oblique', '500',
    '400', 'justify-all', 'match-parent', 'start end', 'zero', 'first baseline', 'unsafe', 'safe', 'clone', 'slice',
    'digital', 'flat', 'smooth', 'optimizeSpeed', 'optimizeQuality', 'crispEdges', 'geometricPrecision', 'monthly',
    'yearly', 'compact', 'expand', 'min-content', 'max-content', 'fit-content', 'available', 'dotted', 'dashed', 'double',
    'groove', 'ridge', 'inset', 'outset', 'currentcolor', 'transparent', 'line-through', 'overline', 'underline',
    'url(a.png)', 'linear-gradient(red, blue)', 'rgb(1, 2, 3)', '"x"', '1s', 'min-content',
]

# for the shorthands, before those: a value that sets as many of their longhands as can be
SH_CANDIDATES = [
    '1px solid red', 'red', 'italic bold 16px serif', '1px 2px', 'underline red', 'disc inside', '0 0 0',
    'none 1s ease', 'row wrap', 'hidden', '10px 20px', 'small-caps', '1px dashed blue', 'stretch round 0',
    'linear-gradient(red, blue)', 'center / cover no-repeat', 'capitalize', 'padding-box content-box',
    '0 1px 2px rgba(0, 0, 0, 0.5)', 'balance', 'column', 'landscape', 'always', '1em', '50%', 'left top',
    'circle(1px)', '900', 'clone', 'subgrid', 'min-content', 'space-between', 'baseline', 'small', 'larger',
    'xx-large', 'loose', 'strict', 'anywhere', 'double', 'ease-in-out', '1s', '2s 1s', 'alternate reverse',
    'both', 'forwards', 'paused', 'a', 'a 1s', 'a 1s b 2s', 'thin', 'medium', 'thick', 'wrap', '2px', 'scroll',
    'stretch', 'inline', 'block', 'flex', 'grid', 'ellipse', 'start', 'invert', '100', 'solid', 'dotted',
]

SCRIPT = r"""<script data-fides="probe">(function () {
  function run() {
    var p = document.createElement('div'), c = document.createElement('div'), out = {}, i, j, n;
    p.appendChild(c);
    document.body.appendChild(p);
    // the names are the indexed ones of the computed style (the longhands as Chrome enumerates
    // them: Object.keys gives the camelCase forms and the shorthands besides)
    var cs0 = getComputedStyle(c), names = [];
    for (i = 0; i < cs0.length; i++) { names.push(cs0[i]); }
    function cv(el, name) { return getComputedStyle(el).getPropertyValue(name); }
    var C = __CANDIDATES__;
    var S = __SH_CANDIDATES__;
    p.style.setProperty('all', 'initial');
    var init = {}, child0 = {};
    // the initial values are the parent's (it has `all: initial`): the child is a div, and Chrome's
    // own sheet gives a div `display: block`
    for (i = 0; i < names.length; i++) { init[names[i]] = cv(p, names[i]); child0[names[i]] = cv(c, names[i]); }
    var props = [];
    for (i = 0; i < names.length; i++) {
      n = names[i];
      var test = '', childv = '', accepted = '', pv0 = cv(p, n);
      for (j = 0; j < C.length; j++) {
        p.style.setProperty(n, C[j]);
        if (p.style.getPropertyValue(n) !== '') {
          if (accepted === '') { accepted = C[j]; }
          // the question is asked only of a value that changes the parent's computed value
          if (cv(p, n) !== pv0) { test = C[j]; childv = cv(c, n); break; }
        }
      }
      p.style.removeProperty(n);
      props.push({ n: n, i: init[n], a: accepted, t: test, c: childv, k: child0[n] });
    }
    // the shorthands: the own names of a computed style that are no indexed longhand. (Chrome 158
    // keeps the accessors of the properties on the instance, not on CSSStyleDeclaration.prototype:
    // 1,230 own names, of which 480 are numbers and the rest camelCase and dashed forms)
    var isLong = {};
    for (i = 0; i < names.length; i++) { isLong[names[i]] = true; }
    var inst = Object.getOwnPropertyNames(getComputedStyle(p)), shorts = [], seen = {};
    for (i = 0; i < inst.length; i++) {
      var on = inst[i], kebab;
      if (/^[0-9]+$/.test(on)) { continue; }
      if (on.indexOf('-') >= 0) { kebab = on; }
      else {
        kebab = on.replace(/[A-Z]/g, function (x) { return '-' + x.toLowerCase(); });
        if (on.slice(0, 6) === 'webkit') { kebab = '-' + kebab; }
      }
      if (isLong[kebab] || kebab === 'all' || seen[kebab]) { continue; }
      seen[kebab] = true;
      var before = {}, best = 0;
      for (j = 0; j < names.length; j++) { before[names[j]] = cv(p, names[j]); }
      // the longhands are those any value of the list changes; the value kept is the one that
      // changes the most of them
      var taken = [], st = '', changed = [], seenL = {}, k2, ch;
      for (j = 0; j < S.length; j++) {
        p.style.setProperty(kebab, S[j]);
        if (p.style.getPropertyValue(kebab) !== '') { taken.push(S[j]); }
      }
      p.style.removeProperty(kebab);
      for (j = 0; j < taken.length; j++) {
        p.style.setProperty(kebab, taken[j]);
        ch = [];
        for (k2 = 0; k2 < names.length; k2++) {
          if (cv(p, names[k2]) !== before[names[k2]]) {
            ch.push(names[k2]);
            if (!seenL[names[k2]]) { seenL[names[k2]] = true; changed.push(names[k2]); }
          }
        }
        p.style.removeProperty(kebab);
        if (ch.length > best) { best = ch.length; st = taken[j]; }
      }
      if (st !== '') { shorts.push({ n: kebab, t: st, l: changed }); }
    }
    out.props = props;
    out.shorts = shorts;
    document.documentElement.setAttribute('data-fides-out', JSON.stringify(out));
  }
  if (document.readyState === 'complete') { setTimeout(run, 0); }
  else { window.addEventListener('load', function () { setTimeout(run, 0); }); }
})();
</script>"""


def chrome_at():
    c = os.environ.get('CHROME', '')
    if c:
        return c
    for c in CHROMES:
        if os.path.exists(c):
            return c
    return ''


def ask():
    chrome = chrome_at()
    if not chrome:
        print('gen_cssprops: no Chrome or Edge found (set CHROME=<path>)')
        return None
    os.makedirs(os.path.dirname(PAGE), exist_ok=True)
    with open(PAGE, 'w', encoding='utf-8', newline='\n') as h:
        h.write('<!DOCTYPE html>\n<html><head><meta charset="utf-8"><title>properties</title></head><body>\n'
                + SCRIPT.replace('__CANDIDATES__', json.dumps(CANDIDATES))
                         .replace('__SH_CANDIDATES__', json.dumps(SH_CANDIDATES + CANDIDATES)) + '\n</body></html>\n')
    profile = os.path.join(os.environ.get('LOCALAPPDATA', r'C:\Users\pledg\AppData\Local'), 'fides-stable',
                           'chrome-profile-%d' % os.getpid())
    os.makedirs(profile, exist_ok=True)
    url = 'file:///' + urllib.parse.quote(PAGE.replace('\\', '/'), safe='/:')
    try:
        r = subprocess.run([chrome, '--headless=new', '--disable-gpu', '--no-first-run', '--no-default-browser-check',
                            '--disable-extensions', '--host-resolver-rules=MAP * ~NOTFOUND',
                            '--user-data-dir=' + profile, '--window-size=800,600', '--virtual-time-budget=2000',
                            '--dump-dom', url], capture_output=True, text=True, errors='replace', timeout=180)
    finally:
        shutil.rmtree(profile, ignore_errors=True)
    m = re.search(r'data-fides-out="([^"]*)"', r.stdout)
    if not m:
        print('gen_cssprops: Chrome gave no answer (exit %d): %s' % (r.returncode, r.stdout[:300].replace('\n', ' ')))
        return None
    return json.loads(html.unescape(m.group(1)))


def literal(text):
    """A string of Fid from a text (as tools/gen_cssgolden.py writes one)."""
    out = []
    for ch in text:
        o = ord(ch)
        if ch == '"':
            out.append('\\"')
        elif ch == '\\':
            out.append('\\\\')
        elif ch == '\n':
            out.append('\\n')
        elif 32 <= o < 127:
            out.append(ch)
        else:
            out.append('\\u%04x' % o)
    return '"' + ''.join(out) + '"'


def const_name(name):
    return 'CPI_' + re.sub(r'[^A-Z0-9]+', '_', name.upper()).strip('_')


def table(name, what, rows, empty):
    out = ['// %s\npub fn %s(i: i64) -> str {\n' % (what, name)]
    for i, value in enumerate(rows):
        out.append('    if i == %d {\n        return %s;\n    }\n' % (i, literal(value)))
    out.append('    return %s;\n}\n\n' % literal(empty))
    return out


def main():
    data = ask()
    if data is None:
        return 1
    props, shorts = data['props'], data['shorts']
    with open(RAW, 'w', encoding='utf-8', newline='\n') as h:
        json.dump(data, h, indent=1)
    # '1': a value that changed the parent's computed value changed the child's (inherited);
    # '0': it changed the parent's and not the child's; '?': no value of the list changed the parent's
    inherited = ''.join('1' if (x['t'] and x['c'] != x['k']) else ('0' if x['t'] else '?') for x in props)
    names = [x['n'] for x in props]
    out = [
        "// engine/cssprops.fd — the properties of style as Chrome knows them.\n"
        "// Generated by engine/tools/gen_cssprops.py: do not edit.\n"
        "//\n"
        "// CP_COUNT longhands (what getComputedStyle enumerates, in its order), their names\n"
        "// in CP_ALL separated by one space; CPI_<NAME> is a property's number.\n"        "// CP_INHERITED: a mark a property — '1' a value set on a parent is the child's\n"
        "// (inherited); '0' a value that changed the parent's did not change the child's;\n"
        "// '?' no value of the list changed the parent's (the property wants a form the list\n"
        "// has not, or a box): not asked.\n"
        "// cp_initial(i) is what an element computes to under `all: initial`, as Chrome prints it.\n"
        "// cp_test(i) is the value by which the property was asked (\"\" when none was).\n"
        "// CP_SHORTHANDS: the names that are no longhand (CSSStyleDeclaration has them),\n"
        "// cp_short_longhands(i) the longhands the shorthand changes on the element (one space\n"
        "// between), cp_short_test(i) the value by which it was asked.\n"
        "// Chrome 158.0.8127.90, December 23, 2026.\n"
        "module cssprops;\n\n",
        'pub const CP_COUNT: i64 = %d;\n' % len(names),
        'pub const CP_ALL: str = %s;\n' % literal(' '.join(names)),
        'pub const CP_ALL_LEN: i64 = %d;\n\n' % len(' '.join(names)),
    ]
    for i, n in enumerate(names):
        out.append('pub const %s: i64 = %d;\n' % (const_name(n), i))
    out.append('\npub const CP_INHERITED: str = "%s";\n\n' % inherited)
    out += table('cp_initial', "Chrome's initial value of the property i, as it prints it", [x['i'] for x in props], '')
    out += table('cp_test', 'The value by which the property i was asked of Chrome ("" when none was)', [x['t'] for x in props], '')
    out.append('pub const CP_SHORTHANDS: i64 = %d;\n' % len(shorts))
    out.append('pub const CP_SHORT_ALL: str = %s;\n\n' % literal(' '.join(x['n'] for x in shorts)))
    out += table('cp_short_longhands', 'The longhands the shorthand i changes on the element, one space between',
                 [' '.join(x['l']) for x in shorts], '')
    out += table('cp_short_test', 'The value by which the shorthand i was asked', [x['t'] for x in shorts], '')
    with open(OUT, 'w', encoding='utf-8', newline='\n') as h:
        h.write(''.join(out))
    n_in = inherited.count('1')
    n_no = inherited.count('?')
    print('%s: %d properties, %d inherited as measured, %d not asked; %d shorthands' % (os.path.relpath(OUT, ROOT), len(names), n_in, n_no, len(shorts)))
    print('not asked: %s' % ' '.join(names[i] for i in range(len(names)) if inherited[i] == '?'))
    return 0


if __name__ == '__main__':
    sys.exit(main())
