# gen_doctypes.py — the documents of the document-type corpus: a page a
# document type, for tools/htmldiff.py to compare with Chrome. The document's
# type decides the quirks mode, which changes how a page is laid out; the
# comparison reads the mode from the "document" line of both sides (Chrome's
# compatMode says BackCompat for quirks and CSS1Compat for the two others, so
# "limited quirks" against "no quirks" is not seen by it).
#
#   python -I -B -X utf8 engine/tools/gen_doctypes.py [<directory>]
#
# The pages are written to engine/build/page-doctype/ unless a directory is
# given. The body of each page is the same; only the first line differs. The
# list of the public identifiers of the first days is gen_kwords.py's: a page
# for each, without a system identifier and with one.
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import gen_kwords  # noqa: E402

# the first line of the page; None for no document type at all
DOCTYPES = [
    # without a document type, or with white space and comments only
    None,
    '   <!DOCTYPE html>',
    '<!-- c --><!DOCTYPE html>',
    # the HTML document type
    '<!DOCTYPE html>',
    '<!DOCTYPE HTML>',
    '<!doctype  html  >',
    '<!DOCTYPE\thtml>',
    '<!DOCTYPE html SYSTEM "about:legacy-compat">',
    "<!DOCTYPE html SYSTEM 'about:legacy-compat'>",
    '<!DOCTYPE html SYSTEM "ABOUT:LEGACY-COMPAT">',
    '<!DOCTYPE html SYSTEM "about:legacy-compat ">',
    '<!DOCTYPE html SYSTEM "about:legacy-comppat">',
    '<!DOCTYPE html SYSTEM "http://www.w3.org/TR/html4/strict.dtd">',
    '<!DOCTYPE html SYSTEM "">',
    '<!DOCTYPE html SYSTEM>',
    # a name that is not html
    '<!DOCTYPE>',
    '<!DOCTYPE foo>',
    '<!DOCTYPE mathml system "about:legacy-compat">',
    '<!DOCTYPE html2>',
    '<!DOCTYPE "html">',
    '<!DOCTYPE HTML>',
    # a public identifier without its string: the document is quirky
    '<!DOCTYPE html PUBLIC>',
    '<!DOCTYPE HTML PUBLIC "-//W3C//DTD HTML 4.01//EN" >',
    # HTML 4.01 and XHTML 1.0: strict
    '<!DOCTYPE HTML PUBLIC "-//W3C//DTD HTML 4.01//EN">',
    '<!DOCTYPE HTML PUBLIC "-//W3C//DTD HTML 4.01//EN" "http://www.w3.org/TR/html4/strict.dtd">',
    '<!DOCTYPE HTML PUBLIC "-//W3C//DTD HTML 4.01//EN" "about:legacy-compat">',
    '<!DOCTYPE HTML PUBLIC "-//W3C//DTD HTML 4.01//EN" "">',
    '<!DOCTYPE HTML PUBLIC "-//W3C//DTD XHTML 1.0//EN">',
    '<!DOCTYPE HTML PUBLIC "-//W3C//DTD XHTML 1.0//EN" "http://www.w3.org/TR/xhtml1/DTD/xhtml1-strict.dtd">',
    '<!DOCTYPE HTML PUBLIC "-//W3C//DTD XHTML 1.0 Strict//EN" "http://www.w3.org/TR/xhtml1/DTD/xhtml1-strict.dtd">',
    '<!DOCTYPE HTML PUBLIC "-//W3C//DTD XHTML 1.1//EN" "http://www.w3.org/TR/xhtml11/DTD/xhtml11.dtd">',
    '<!DOCTYPE HTML PUBLIC "-//W3C//DTD XHTML Basic 1.0//EN" "http://www.w3.org/TR/xhtml-basic/xhtml-basic10.dtd">',
    '<!DOCTYPE HTML PUBLIC "-//w3c//dtd html 4.01//en">',
    '<!DOCTYPE HTML PUBLIC "-//W3C//DTD HTML 4.01//XX">',
    '<!DOCTYPE HTML PUBLIC "-//W3C//DTD HTML 4.01//ENx" "about:legacy-compat">',
    '<!DOCTYPE HTML PUBLIC "-//W3C//DTD HTML 4.01//">',
    # HTML 4.01 and XHTML 1.0: transitional and frameset, each with a system
    # identifier missing, present, empty
    '<!DOCTYPE HTML PUBLIC "-//W3C//DTD HTML 4.01 Transitional//EN">',
    '<!DOCTYPE HTML PUBLIC "-//W3C//DTD HTML 4.01 Transitional//EN" "http://www.w3.org/TR/html4/loose.dtd">',
    '<!DOCTYPE HTML PUBLIC "-//W3C//DTD HTML 4.01 Transitional//EN" "about:legacy-compat">',
    '<!DOCTYPE HTML PUBLIC "-//W3C//DTD HTML 4.01 Transitional//EN" "ABOUT:LEGACY-COMPAT">',
    '<!DOCTYPE HTML PUBLIC "-//W3C//DTD HTML 4.01 Transitional//EN" "">',
    '<!DOCTYPE HTML PUBLIC "-//W3C//DTD HTML 4.01 Frameset//EN">',
    '<!DOCTYPE HTML PUBLIC "-//W3C//DTD HTML 4.01 Frameset//EN" "http://www.w3.org/TR/html4/frameset.dtd">',
    '<!DOCTYPE HTML PUBLIC "-//W3C//DTD HTML 4.01 Frameset//EN" "about:legacy-compat">',
    '<!DOCTYPE HTML PUBLIC "-//W3C//DTD HTML 4.01 Frameset//EN" "">',
    "<!DOCTYPE HTML PUBLIC '-//W3C//DTD XHTML 1.0 Transitional//EN'>",
    '<!DOCTYPE HTML PUBLIC "-//W3C//DTD XHTML 1.0 Transitional//EN" "http://www.w3.org/TR/xhtml1/DTD/xhtml1-transitional.dtd">',
    '<!DOCTYPE HTML PUBLIC "-//W3C//DTD XHTML 1.0 Transitional//EN" "about:legacy-compat">',
    '<!DOCTYPE HTML PUBLIC "-//W3C//DTD XHTML 1.0 Transitional//EN" "">',
    '<!DOCTYPE HTML PUBLIC "-//W3C//DTD XHTML 1.0 Frameset//EN">',
    '<!DOCTYPE HTML PUBLIC "-//W3C//DTD XHTML 1.0 Frameset//EN" "http://www.w3.org/TR/xhtml1/DTD/xhtml1-frameset.dtd">',
    # the identifier of IBM
    '<!DOCTYPE html SYSTEM "http://www.ibm.com/data/dtd/v11/ibmxhtml1-transitional.dtd">',
    '<!DOCTYPE html SYSTEM "http://www.ibm.com/data/dtd/v11/ibmxhtml1-transitional.dtd ">',
    '<!DOCTYPE HTML PUBLIC "-//W3C//DTD HTML 4.01//EN" "http://www.ibm.com/data/dtd/v11/ibmxhtml1-transitional.dtd">',
    # an empty public identifier
    '<!DOCTYPE HTML PUBLIC "" "about:legacy-compat">',
    '<!DOCTYPE HTML PUBLIC \'\' "http://www.w3.org/TR/html4/strict.dtd">',
    '<!DOCTYPE HTML PUBLIC "" "">',
    # the identifiers as the tokenizer reads them: what they hold is compared too
    '<!DOCTYPE HTML PUBLIC "-//W3C//DTD//EN bad" "sys>id">',
    '<!DOCTYPE html PUBLIC "-//W3C//DTD HTML&#32;4.01//EN">',
]

# the public identifiers of the first days, by what follows them
SYSTEMS = ['', 'http://www.w3.org/TR/html4/loose.dtd']
OLD = (gen_kwords.LEGACY_PUBLIC
       + [p + 'EN' for p in gen_kwords.QUIRKS_NO_SYSTEM_PUBLIC + gen_kwords.LIMITED_SYSTEM_PUBLIC
          + gen_kwords.LIMITED_NO_SYSTEM_PUBLIC])
for public in OLD:
    for system in SYSTEMS:
        if system:
            DOCTYPES.append('<!DOCTYPE HTML PUBLIC "%s" "%s">' % (public, system))
        else:
            DOCTYPES.append('<!DOCTYPE HTML PUBLIC "%s">' % public)

BODY = '<html><head><title>d</title></head><body><p id="b">x</p></body></html>\n'


def main():
    out = sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, 'build', 'page-doctype')
    os.makedirs(out, exist_ok=True)
    for i, dt in enumerate(DOCTYPES, 1):
        first = '' if dt is None else dt + '\n'
        with open(os.path.join(out, 'd%03d.html' % i), 'w', encoding='utf-8', newline='\n') as h:
            h.write(first + BODY)
    print('%d pages in %s' % (len(DOCTYPES), out))
    return 0


if __name__ == '__main__':
    sys.exit(main())
