# chromedom.py — what Chrome makes of an HTML page: its tree of nodes, and the
# place and size of every element's box. The reference's half of the comparison
# of the page layer (tools/htmldiff.py is the comparison).
#
#   python -I -B -X utf8 engine/tools/chromedom.py <page.html> <out lines> [--boxes] [--width=W] [--height=H]
#
# Chrome, installed on the host by the user (nothing is downloaded), in its
# headless form loads the page, runs its scripts, and prints the document
# (`--dump-dom`). A script of ours is added to a copy of the page, in the
# page's own directory (so that what the page refers to relatively is found;
# the copy is removed after). The script walks the tree when the page has
# loaded and writes the lines into an attribute of the root element, as JSON;
# they are read back from the dump.
#
# The form of a line (the page layer's dump writes the same):
#   <depth> document
#   <depth> doctype <name> <public id as JSON> <system id as JSON>
#   <depth> comment <text as JSON>
#   <depth> text <text as JSON>
#   <depth> element <name>[ <attribute>=<value as JSON>]...
# with --boxes, after a " | " on the line of an element:
#   <x>,<y> <width>x<height> display position fontFamily fontSize/lineHeight
#   fontWeight fontStyle color backgroundColor visibility float
#   margins paddings borders (top right bottom left) textAlign whiteSpace
# and on the line of a text node: a rectangle a line of text (<x>,<y> <w>x<h>,
# many joined by ";").
# A name is the local name in the HTML namespace, `ns|name` elsewhere (svg,
# mathml, xlink, xml, xmlns, or the namespace's URI).
# Chrome's own copies of the tree are not held: the template's content is
# walked where the template stands.
#
# Exit 0 when the lines were had.
import html
import json
import os
import re
import subprocess
import sys
import urllib.parse

CHROMES = (
    r'C:\Program Files\Google\Chrome\Application\chrome.exe',
    r'C:\Program Files (x86)\Google\Chrome\Application\chrome.exe',
    r'C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe',
    r'C:\Program Files\Microsoft\Edge\Application\msedge.exe',
)

SCRIPT = r"""
<script data-fides="probe">(function () {
  function r2(x) { return Math.round(x * 100) / 100; }
  function rect(e) { var q = e.getBoundingClientRect(); return r2(q.left) + ',' + r2(q.top) + ' ' + r2(q.width) + 'x' + r2(q.height); }
  var NS = { 'http://www.w3.org/2000/svg': 'svg', 'http://www.w3.org/1998/Math/MathML': 'mathml',
             'http://www.w3.org/1999/xlink': 'xlink', 'http://www.w3.org/XML/1998/namespace': 'xml',
             'http://www.w3.org/2000/xmlns/': 'xmlns' };
  var out = [];
  function walk(n, d) {
    var k = n.nodeType, line, i, a, cs, q;
    if (k === 9) {
      out.push(d + ' document');
      for (n = n.firstChild; n; n = n.nextSibling) walk(n, d + 1);
      return;
    }
    if (k === 10) { out.push(d + ' doctype ' + n.name + ' ' + JSON.stringify(n.publicId || '') + ' ' + JSON.stringify(n.systemId || '')); return; }
    if (k === 8) { out.push(d + ' comment ' + JSON.stringify(n.data)); return; }
    if (k === 3) {
      line = d + ' text ' + JSON.stringify(n.data);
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
    line = d + ' element ' + (n.namespaceURI === 'http://www.w3.org/1999/xhtml' ? n.localName : ns + '|' + n.localName);
    a = n.attributes;
    for (i = 0; i < a.length; i++) {
      if (a[i].name === 'data-fides-out') continue;
      line += ' ' + a[i].name + '=' + JSON.stringify(a[i].value);
    }
    if (__BOXES__) {
      cs = getComputedStyle(n);
      line += ' | ' + rect(n) + ' ' + cs.display + ' ' + cs.position + ' ' + cs.fontFamily + ' ' + cs.fontSize + '/' + cs.lineHeight
            + ' ' + cs.fontWeight + ' ' + cs.fontStyle + ' ' + cs.color + ' ' + cs.backgroundColor + ' ' + cs.visibility + ' ' + cs.cssFloat
            + ' ' + cs.marginTop + ' ' + cs.marginRight + ' ' + cs.marginBottom + ' ' + cs.marginLeft
            + ' ' + cs.paddingTop + ' ' + cs.paddingRight + ' ' + cs.paddingBottom + ' ' + cs.paddingLeft
            + ' ' + cs.borderTopWidth + ' ' + cs.borderRightWidth + ' ' + cs.borderBottomWidth + ' ' + cs.borderLeftWidth
            + ' ' + cs.textAlign + ' ' + cs.whiteSpace;
    }
    out.push(line);
    for (n = n.firstChild; n; n = n.nextSibling) walk(n, d + 1);
  }
  function run() {
    // the probe is not part of the page: gone before the tree is walked
    var s = document.querySelector('script[data-fides="probe"]');
    if (s) s.remove();
    walk(document, 0);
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
    profile = os.path.join(os.environ.get('LOCALAPPDATA', r'C:\Users\pledg\AppData\Local'), 'fides-stable', 'chrome-profile')
    os.makedirs(profile, exist_ok=True)
    with open(page, 'rb') as h:
        raw = h.read()
    if raw.lstrip()[:5].lower() == b'<?xml':
        print('chromedom: an XML document: not held')
        return 2
    text = raw.decode('utf-8', 'replace')
    script = SCRIPT.replace('__BOXES__', 'true' if boxes else 'false')
    # before the last </body>, else before the last </html>, else at the end
    at = -1
    for word in ('</body', '</html'):
        m = None
        for m in re.finditer(re.escape(word), text, re.I):
            pass
        if m:
            at = m.start()
            break
    copy = text[:at] + script + text[at:] if at >= 0 else text + script
    name, ext = os.path.splitext(page)
    probe = name + '.chromedom-probe' + ext
    with open(probe, 'w', encoding='utf-8', newline='\n') as h:
        h.write(copy)
    url = 'file:///' + urllib.parse.quote(probe.replace('\\', '/'), safe='/:')
    try:
        r = subprocess.run([chrome, '--headless=new', '--disable-gpu', '--no-first-run', '--no-default-browser-check',
                            '--disable-extensions', '--allow-file-access-from-files',
                            '--user-data-dir=' + profile, '--window-size=%d,%d' % (width, height),
                            '--virtual-time-budget=%d' % budget, '--dump-dom', url],
                           capture_output=True, text=True, errors='replace', timeout=120)
    finally:
        try:
            os.remove(probe)
        except OSError:
            pass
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
