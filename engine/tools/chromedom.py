# chromedom.py — what Chrome makes of an HTML page: its tree of nodes, the
# place and size of every element's box, the style rules its elements meet,
# and the values its elements compute to. The reference's half of the
# comparison of the page layer (tools/htmldiff.py and tools/cssdiff.py are
# the comparisons).
#
#   python -I -B -X utf8 engine/tools/chromedom.py <page.html> <out lines> [--boxes] [--rules] [--styles] [--width=W] [--height=H] [--budget=ms]
#
# Chrome, installed on the host by the user (nothing is downloaded), in its
# headless form loads the page and prints the document (`--dump-dom`); it
# is told to resolve no name, so that nothing the page links to is fetched
# from the network. The
# page's tree is written by a probe, a script of ours that is part of the
# page both sides of the comparison read (tools/htmldiff.py puts it in the
# copy it writes, in the head). A copy of the page is made in the page's own
# directory (so that what the page refers to relatively is found; the copy is
# removed after). The probe walks the tree when the page has loaded and
# writes the lines into an attribute of the root element, as JSON; they are
# read back from the dump.
#
# The page's own scripts are not to run (the tree compared is the tree before
# any script's doing): tools/htmldiff.py gives this script a copy of the page
# whose head holds a Content-Security-Policy meta that allows no script, and
# the probe carries the nonce that policy allows (the attribute is harmless
# on a page without the policy).
#
# The form of a line (the page layer's dump writes the same):
#   <depth> document CSS1Compat|BackCompat
#   <depth> doctype <name> <public id as JSON> <system id as JSON>
#   <depth> comment <text as JSON>
#   <depth> instruction <target as JSON> <data as JSON>
#   <depth> text <text as JSON>
#   <depth> element <name>[ <attribute>=<value as JSON>]...
# with --boxes, after a " | " on the line of an element:
#   <x>,<y> <width>x<height> display position fontFamily fontSize/lineHeight
#   fontWeight fontStyle color backgroundColor visibility float
#   margins paddings borders (top right bottom left) textAlign whiteSpace
# and on the line of a text node: a rectangle a line of text (<x>,<y> <w>x<h>,
# many joined by ";").
# with --styles, after a " | " on the line of an element:
#   styles: {"<property>": <computed value as JSON>, ...}
# for the properties of STYLE_PROPS below, as Chrome prints them.
# A name is the local name in the HTML namespace, `svg|name` or `mathml|name`
# elsewhere. In a string of JSON every character beyond ASCII is written
# \uXXXX, a half of a pair by itself (tools/htmldump.fd writes the same).
# Chrome's own copies of the tree are not held: the template's content is
# walked where the template stands.
#
# Exit 0 when the lines were had.
import html
import json
import os
import re
import shutil
import subprocess
import sys
import urllib.parse

CHROMES = (
    r'C:\Program Files\Google\Chrome\Application\chrome.exe',
    r'C:\Program Files (x86)\Google\Chrome\Application\chrome.exe',
    r'C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe',
    r'C:\Program Files\Microsoft\Edge\Application\msedge.exe',
)

NONCE = 'fides-probe'
PROBE_MARK = 'data-fides="probe"'

# With --styles: the properties whose computed value stands on the line of
# every element (the cascade's fourth part). The first comparison is of
# computed values where no box is needed.
STYLE_PROPS = [
    'color', 'background-color', 'font-family', 'font-size', 'font-style', 'font-weight', 'font-stretch',
    'font-variant-caps', 'line-height', 'letter-spacing', 'word-spacing', 'text-align', 'text-align-last',
    'text-transform', 'text-decoration-line', 'text-decoration-color', 'text-decoration-style', 'text-indent',
    'white-space', 'white-space-collapse', 'text-overflow', 'overflow-wrap', 'word-break',
    'vertical-align', 'visibility', 'opacity', 'direction', 'unicode-bidi',
    'display', 'position', 'float', 'clear', 'box-sizing', 'overflow-x', 'overflow-y', 'z-index',
    'margin-top', 'margin-right', 'margin-bottom', 'margin-left',
    'padding-top', 'padding-right', 'padding-bottom', 'padding-left',
    'border-top-style', 'border-right-style', 'border-bottom-style', 'border-left-style',
    'border-top-width', 'border-right-width', 'border-bottom-width', 'border-left-width',
    'border-top-color', 'border-right-color', 'border-bottom-color', 'border-left-color',
    'border-top-left-radius', 'border-top-right-radius', 'border-bottom-right-radius', 'border-bottom-left-radius',
    'width', 'height', 'min-width', 'min-height', 'max-width', 'max-height',
    'list-style-type', 'list-style-position', 'list-style-image',
    'border-collapse', 'border-spacing', 'empty-cells', 'caption-side', 'table-layout',
    'widows', 'orphans', 'tab-size', 'cursor', 'quotes', 'content',
    'outline-style', 'outline-width', 'outline-color', 'outline-offset',
]

SCRIPT = r"""<script data-fides="probe" nonce="__NONCE__">(function () {
  function r2(x) { return Math.round(x * 100) / 100; }
  function rect(e) { var q = e.getBoundingClientRect(); return r2(q.left) + ',' + r2(q.top) + ' ' + r2(q.width) + 'x' + r2(q.height); }
  // A string as JSON has it, every character beyond ASCII an escape (a half of a pair by itself)
  function esc(s) {
    var out = '', i, u;
    for (i = 0; i < s.length; i++) {
      u = s.charCodeAt(i);
      if (u === 34) out += '\\"';
      else if (u === 92) out += '\\\\';
      else if (u === 8) out += '\\b';
      else if (u === 9) out += '\\t';
      else if (u === 10) out += '\\n';
      else if (u === 12) out += '\\f';
      else if (u === 13) out += '\\r';
      else if (u < 0x20 || u >= 0x7F) out += '\\u' + ('0000' + u.toString(16)).slice(-4);
      else out += s.charAt(i);
    }
    return out;
  }
  function jstr(s) { return '"' + esc(String(s == null ? '' : s)) + '"'; }
  var NS = { 'http://www.w3.org/2000/svg': 'svg', 'http://www.w3.org/1998/Math/MathML': 'mathml',
             'http://www.w3.org/1999/xlink': 'xlink', 'http://www.w3.org/XML/1998/namespace': 'xml',
             'http://www.w3.org/2000/xmlns/': 'xmlns' };
  var XHTML = 'http://www.w3.org/1999/xhtml';
  var out = [];
  // With rules: the style rules of the page in the order of its style sheets
  // (a sheet where its @import stands, the rules of a group inside it, the
  // rules nested in a style rule after it), and on the line of every element
  // the rules it meets (`--rules`). The nesting selector of a nested rule
  // stands for the list of its rule, as :is() does.
  var RULES = [];
  // With styles: the properties asked for (STYLE_PROPS of the tool)
  var STYLE_PROPS = __STYLE_PROPS__;
  // A selector with a pseudo-element stands for the element it comes from.
  // For the comparison the pseudo-element is taken out of the selector and
  // :where(*) put in its place (matches() says no to it, since the element is
  // no pseudo-element; querySelectorAll() would say which elements can have
  // such a box, which is for the boxes to tell)
  var PE = /::[\w-]+|(^|[^:]):(before|after|first-line|first-letter)(?![\w-])/;
  function stripPe(sel) {
    return sel.replace(/::[\w-]+(\([^)]*\))?/g, ':where(*)')
              .replace(/(^|[^:]):(before|after|first-line|first-letter)(?![\w-])(\([^)]*\))?/g, '$1:where(*)');
  }
  function nest(sel, parent) {
    if (parent) return sel.split('&').join(':is(' + parent + ')');
    if (sel.indexOf('&') >= 0) return sel.split('&').join(':root');
    return sel;
  }
  function collect(list, parentIdx, parentSel) {
    if (!list) return;
    var ci, r, idx, sel;
    for (ci = 0; ci < list.length; ci++) {
      r = list[ci];
      idx = parentIdx;
      sel = parentSel;
      if (r.type === 1) {
        sel = nest(r.selectorText, parentSel);
        idx = RULES.length;
        RULES.push({ sel: sel, match: PE.test(sel) ? stripPe(sel) : sel, parent: parentIdx });
      }
      if (r.cssRules) { try { collect(r.cssRules, idx, sel); } catch (e) {} }
      else if (r.cssNestedRules) collect(r.cssNestedRules, idx, sel);
      if (r.styleSheet) { try { collect(r.styleSheet.cssRules, parentIdx, parentSel); } catch (e) {} }
    }
  }
  // (the sheets are read when the page has loaded: the probe stands before them in the head)
  function collectSheets() {
    var si;
    for (si = 0; si < document.styleSheets.length; si++) { try { collect(document.styleSheets[si].cssRules, -1, ''); } catch (e) {} }
  }
  function meets(n, q) {
    try { return n.matches(RULES[q].match); } catch (e) { return false; }
  }
  function walk(n, d) {
    var k = n.nodeType, line, i, a, cs, q;
    if (k === 9) {
      out.push(d + ' document ' + document.compatMode);
      for (n = n.firstChild; n; n = n.nextSibling) walk(n, d + 1);
      return;
    }
    if (k === 10) { out.push(d + ' doctype ' + esc(n.name) + ' ' + jstr(n.publicId || '') + ' ' + jstr(n.systemId || '')); return; }
    if (k === 8) { out.push(d + ' comment ' + jstr(n.data)); return; }
    // Chrome makes a processing instruction of what begins with "<?" (the standard: a comment)
    if (k === 7) { out.push(d + ' instruction ' + jstr(n.target) + ' ' + jstr(n.data)); return; }
    if (k === 3) {
      line = d + ' text ' + jstr(n.data);
      if (__BOXES__) {
        var rg = document.createRange(); rg.selectNodeContents(n);
        var rs = rg.getClientRects(), parts = [];
        for (i = 0; i < rs.length; i++) parts.push(r2(rs[i].left) + ',' + r2(rs[i].top) + ' ' + r2(rs[i].width) + 'x' + r2(rs[i].height));
        line += ' | ' + parts.join(';');
      }
      out.push(line); return;
    }
    if (k !== 1) return;
    var ns = NS[n.namespaceURI] || '';
    line = d + ' element ' + (n.namespaceURI === XHTML ? esc(n.localName) : esc(ns + '|' + n.localName));
    a = n.attributes;
    for (i = 0; i < a.length; i++) {
      if (a[i].name === 'data-fides-out') continue;
      line += ' ' + esc(a[i].name) + '=' + jstr(a[i].value);
    }
    if (__BOXES__ || __STYLES__) {
      cs = getComputedStyle(n);
    }
    if (__BOXES__) {
      line += ' | ' + rect(n) + ' ' + cs.display + ' ' + cs.position + ' ' + cs.fontFamily + ' ' + cs.fontSize + '/' + cs.lineHeight
            + ' ' + cs.fontWeight + ' ' + cs.fontStyle + ' ' + cs.color + ' ' + cs.backgroundColor + ' ' + cs.visibility + ' ' + cs.cssFloat
            + ' ' + cs.marginTop + ' ' + cs.marginRight + ' ' + cs.marginBottom + ' ' + cs.marginLeft
            + ' ' + cs.paddingTop + ' ' + cs.paddingRight + ' ' + cs.paddingBottom + ' ' + cs.paddingLeft
            + ' ' + cs.borderTopWidth + ' ' + cs.borderRightWidth + ' ' + cs.borderBottomWidth + ' ' + cs.borderLeftWidth
            + ' ' + cs.textAlign + ' ' + cs.whiteSpace;
    }
    if (__RULES__) {
      var mq = [];
      for (q = 0; q < RULES.length; q++) { if (meets(n, q)) mq.push(q); }
      line += ' | rules:' + mq.join(' ');
    }
    // With styles: the computed values of the properties asked for, as JSON,
    // as Chrome prints them (the cascade's fourth part: the values)
    if (__STYLES__) {
      var sv = [];
      for (q = 0; q < STYLE_PROPS.length; q++) { sv.push('"' + STYLE_PROPS[q] + '":' + jstr(cs[STYLE_PROPS[q]])); }
      line += ' | styles: {' + sv.join(',') + '}';
    }
    out.push(line);
    // a template's children are not in the tree: its content is walked where it stands
    if (n.namespaceURI === XHTML && n.localName === 'template') {
      for (n = n.content.firstChild; n; n = n.nextSibling) walk(n, d + 1);
      return;
    }
    for (n = n.firstChild; n; n = n.nextSibling) walk(n, d + 1);
  }
  function run() {
    if (__RULES__) collectSheets();
    walk(document, 0);
    if (__RULES__) { var rq; for (rq = 0; rq < RULES.length; rq++) out.push('rule ' + rq + ' parent ' + RULES[rq].parent + ' | ' + RULES[rq].sel); }
    document.documentElement.setAttribute('data-fides-out', JSON.stringify(out.join('\n')));
  }
  var done = false;
  function go() { if (done) return; done = true; run(); }
  // A timer, not a frame: in the headless form, with the virtual clock, no
  // frame is asked for before the dump (December 22, 2026). The page's own
  // scripts have run by its load; the second timer is for a page whose load
  // never comes.
  if (document.readyState === 'complete') setTimeout(go, 0);
  else { window.addEventListener('load', function () { setTimeout(go, 0); }); setTimeout(go, 3000); }
})();
</script>"""


def main():
    a = sys.argv[1:]
    if len(a) < 2:
        print(__doc__)
        return 2
    page, out_path = os.path.abspath(a[0]), os.path.abspath(a[1])
    boxes = '--boxes' in a
    rules = '--rules' in a
    styles = '--styles' in a
    width, height, budget = 800, 600, 2000
    for x in a[2:]:
        if x.startswith('--width='):
            width = int(x[8:])
        elif x.startswith('--height='):
            height = int(x[9:])
        elif x.startswith('--budget='):
            budget = int(x[10:])
    chrome = os.environ.get('CHROME', '')
    if not chrome:
        for c in CHROMES:
            if os.path.exists(c):
                chrome = c
                break
    if not chrome or not os.path.exists(chrome):
        print('chromedom: no Chrome or Edge found (set CHROME=<path>)')
        return 2
    # a profile of its own for each run (under the user's local application
    # data), removed after: two runs sharing one profile give no lines
    # (Chrome exits at once when its profile is in use)
    profile = os.path.join(os.environ.get('LOCALAPPDATA', r'C:\Users\pledg\AppData\Local'), 'fides-stable',
                           'chrome-profile-%d' % os.getpid())
    os.makedirs(profile, exist_ok=True)
    with open(page, 'rb') as h:
        raw = h.read()
    if raw.lstrip()[:5].lower() == b'<?xml':
        print('chromedom: an XML document: not held')
        return 2
    text = raw.decode('utf-8', 'replace')
    # The probe is part of the tree both sides read: tools/htmldiff.py puts it
    # in the copy it gives to both, right after the policy's meta (in the
    # head). Alone (with --boxes) this tool adds it where that tool would:
    # at the end of a page it could be swallowed by an element of raw text
    # still open. The probe waits for the page's load, so the head is early
    # enough.
    if PROBE_MARK in text:
        copy = raw
    else:
        script = (SCRIPT.replace('__BOXES__', 'true' if boxes else 'false').replace('__RULES__', 'true' if rules else 'false')
                  .replace('__STYLES__', 'true' if styles else 'false')
                  .replace('__STYLE_PROPS__', json.dumps(STYLE_PROPS) if styles else '[]')
                  .replace('__NONCE__', NONCE)).encode('ascii')
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        import htmldiff
        at = htmldiff.probe_offset(raw)
        # in bytes (the offset is one of bytes, and a character beyond ASCII
        # is more than one of them); the page's addresses are made dead as in
        # the copies of tools/htmldiff.py (not the probe's: its text holds the
        # names of the namespaces)
        dead = htmldiff.dead_network(raw)
        copy = dead[:at] + script + dead[at:]
    name, ext = os.path.splitext(page)
    probe = name + '.chromedom-probe' + ext
    with open(probe, 'wb') as h:
        h.write(copy)
    url = 'file:///' + urllib.parse.quote(probe.replace('\\', '/'), safe='/:')
    # No name is resolved: nothing of the page is fetched from the network
    # (a style sheet, a script, an image), and a script the head waits for
    # fails at once instead of leaving the page half read when the document
    # is dumped (measured on December 22, 2026: a page with a script of the
    # network in its head gave 74 elements, 1086 with every name not found)
    try:
        r = subprocess.run([chrome, '--headless=new', '--disable-gpu', '--no-first-run', '--no-default-browser-check',
                            '--disable-extensions', '--allow-file-access-from-files', '--host-resolver-rules=MAP * ~NOTFOUND',
                            '--user-data-dir=' + profile, '--window-size=%d,%d' % (width, height),
                            '--virtual-time-budget=%d' % budget, '--dump-dom', url],
                           capture_output=True, text=True, errors='replace', timeout=120)
    finally:
        try:
            os.remove(probe)
        except OSError:
            pass
        shutil.rmtree(profile, ignore_errors=True)
    m = re.search(r'data-fides-out="([^"]*)"', r.stdout)
    if not m:
        print('chromedom: no lines came back (exit %d): %s' % (r.returncode, r.stdout[:300].replace('\n', ' ')))
        return 1
    try:
        lines = json.loads(html.unescape(m.group(1)))
    except ValueError as e:
        print('chromedom: what came back is not JSON: %s' % e)
        return 1
    with open(out_path, 'w', encoding='utf-8', newline='\n') as h:
        h.write(lines.replace('\r\n', '\n') + '\n')
    return 0


if __name__ == '__main__':
    sys.exit(main())
