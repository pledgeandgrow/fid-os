# gen_kwords.py — the words the tree builder of HTML knows by name, each with
# its number and its properties, as a table for engine/kwords.fd.
#
#   python -I -B engine/tools/gen_kwords.py <engine root>
#
# The file written is generated: do not edit it. Its reader is engine/htmltree.fd
# (ht_init): every word is put in the table of names and its value is kept by
# that number. A value is <number> * 4096 + <properties>, where the properties
# are these bits:
#   1     special (the element ends the search of "any other end tag")
#   2     a formatting element (kept in the list of active formatting elements)
#   4     ends every scope but the table's and the select's
#   8     ends the list scope in addition (ol, ul)
#    16   ends the button scope in addition (button)
#    32   ends the table scope
#    64   an implied end tag is generated for it
#    128   the same, thoroughly
#    256   a paragraph is closed before it
#    512   its start tag breaks out of foreign content
import os
import sys

# The words, in the order of the TN_ numbers of engine/htmlbase.fd. The groups
# are comments only.
WORDS = [
    # the frame of a document
    'html', 'head', 'body', 'frameset', 'frame', 'noframes', 'iframe', 'title',
    'base', 'basefont', 'bgsound', 'link', 'meta', 'style', 'script', 'noscript',
    'template', 'plaintext',
    # tables
    'table', 'caption', 'colgroup', 'col', 'tbody', 'tfoot', 'thead', 'tr', 'td', 'th',
    # forms
    'form', 'p', 'li', 'dd', 'dt', 'select', 'optgroup', 'option', 'input', 'textarea',
    'button', 'keygen', 'image',
    # formatting elements
    'a', 'b', 'big', 'code', 'em', 'font', 'i', 'nobr', 's', 'small', 'strike', 'strong', 'tt', 'u',
    # headings, one after the other
    'h1', 'h2', 'h3', 'h4', 'h5', 'h6',
    # others a rule names
    'applet', 'marquee', 'object', 'br', 'hr', 'img', 'area', 'embed', 'param', 'source', 'track',
    'wbr', 'xmp', 'listing', 'pre', 'noembed', 'span', 'sub', 'sup', 'var', 'ruby', 'rb', 'rp', 'rt', 'rtc',
    # foreign content
    'svg', 'foreignobject', 'desc', 'math', 'mi', 'mo', 'mn', 'ms', 'mtext', 'annotation-xml',
    'mglyph', 'malignmark',
    # the rest of the lists a rule holds
    'address', 'article', 'aside', 'blockquote', 'center', 'details', 'dialog', 'dir', 'div', 'dl',
    'fieldset', 'figcaption', 'figure', 'footer', 'header', 'hgroup', 'main', 'menu', 'nav', 'ol',
    'search', 'section', 'summary', 'ul',
]

SPECIAL = [
    'applet', 'area', 'article', 'aside', 'base', 'basefont', 'bgsound', 'blockquote', 'body', 'br',
    'button', 'caption', 'center', 'col', 'colgroup', 'dd', 'details', 'dir', 'div', 'dl', 'dt', 'embed',
    'fieldset', 'figcaption', 'figure', 'footer', 'form', 'frame', 'frameset', 'h1', 'h2', 'h3', 'h4',
    'h5', 'h6', 'head', 'header', 'hgroup', 'hr', 'html', 'iframe', 'img', 'input', 'keygen', 'li', 'link',
    'listing', 'main', 'marquee', 'menu', 'meta', 'nav', 'noembed', 'noframes', 'noscript', 'object', 'ol',
    'p', 'param', 'plaintext', 'pre', 'script', 'search', 'section', 'select', 'source', 'style', 'summary',
    'table', 'tbody', 'td', 'template', 'textarea', 'tfoot', 'th', 'thead', 'title', 'tr', 'track', 'ul',
    'wbr', 'xmp',
]
FORMATTING = ['a', 'b', 'big', 'code', 'em', 'font', 'i', 'nobr', 's', 'small', 'strike', 'strong', 'tt', 'u']
SCOPE_BASE = [
    'applet', 'caption', 'html', 'table', 'td', 'th', 'marquee', 'object', 'template', 'mi', 'mo', 'mn',
    'ms', 'mtext', 'annotation-xml', 'foreignobject', 'desc', 'title',
]
SCOPE_LIST = ['ol', 'ul']
SCOPE_BUTTON = ['button']
SCOPE_TABLE = ['html', 'table', 'template']
IMPLIED = ['dd', 'dt', 'li', 'optgroup', 'option', 'p', 'rb', 'rp', 'rt', 'rtc']
IMPLIED_THOROUGH = ['caption', 'colgroup', 'tbody', 'td', 'th', 'thead', 'tr']
CLOSES_P = [
    'address', 'article', 'aside', 'blockquote', 'center', 'details', 'dialog', 'dir', 'div', 'dl',
    'fieldset', 'figcaption', 'figure', 'footer', 'header', 'hgroup', 'main', 'menu', 'nav', 'ol', 'p',
    'search', 'section', 'summary', 'ul',
]
BREAKOUT = [
    'b', 'big', 'blockquote', 'body', 'br', 'center', 'code', 'dd', 'div', 'dl', 'dt', 'em', 'embed',
    'h1', 'h2', 'h3', 'h4', 'h5', 'h6', 'head', 'hr', 'i', 'img', 'li', 'listing', 'menu', 'meta', 'nobr',
    'ol', 'p', 'pre', 'ruby', 's', 'small', 'span', 'strong', 'strike', 'sub', 'sup', 'table', 'tt', 'u',
    'ul', 'var',
]
LISTS = [SPECIAL, FORMATTING, SCOPE_BASE, SCOPE_LIST, SCOPE_BUTTON, SCOPE_TABLE, IMPLIED,
         IMPLIED_THOROUGH, CLOSES_P, BREAKOUT]

# The names the SVG namespace writes otherwise than the tokenizer lowercased
# them (WHATWG, "Elements in the SVG namespace"), and the attributes so.
SVG_TAGS = [
    ('altglyph', 'altGlyph'), ('altglyphdef', 'altGlyphDef'), ('altglyphitem', 'altGlyphItem'),
    ('animatecolor', 'animateColor'), ('animatemotion', 'animateMotion'),
    ('animatetransform', 'animateTransform'), ('clippath', 'clipPath'), ('feblend', 'feBlend'),
    ('fecolormatrix', 'feColorMatrix'), ('fecomponenttransfer', 'feComponentTransfer'),
    ('fecomposite', 'feComposite'), ('feconvolvematrix', 'feConvolveMatrix'),
    ('fediffuselighting', 'feDiffuseLighting'), ('fedisplacementmap', 'feDisplacementMap'),
    ('fedistantlight', 'feDistantLight'), ('fedropshadow', 'feDropShadow'), ('feflood', 'feFlood'),
    ('fefunca', 'feFuncA'), ('fefuncb', 'feFuncB'), ('fefuncg', 'feFuncG'), ('fefuncr', 'feFuncR'),
    ('fegaussianblur', 'feGaussianBlur'), ('feimage', 'feImage'), ('femerge', 'feMerge'),
    ('femergenode', 'feMergeNode'), ('femorphology', 'feMorphology'), ('feoffset', 'feOffset'),
    ('fepointlight', 'fePointLight'), ('fespecularlighting', 'feSpecularLighting'),
    ('fespotlight', 'feSpotLight'), ('fetile', 'feTile'), ('feturbulence', 'feTurbulence'),
    ('foreignobject', 'foreignObject'), ('glyphref', 'glyphRef'), ('lineargradient', 'linearGradient'),
    ('radialgradient', 'radialGradient'), ('textpath', 'textPath'),
]
SVG_ATTRS = [
    ('attributename', 'attributeName'), ('attributetype', 'attributeType'),
    ('basefrequency', 'baseFrequency'), ('baseprofile', 'baseProfile'), ('calcmode', 'calcMode'),
    ('clippathunits', 'clipPathUnits'), ('diffuseconstant', 'diffuseConstant'), ('edgemode', 'edgeMode'),
    ('filterunits', 'filterUnits'), ('glyphref', 'glyphRef'), ('gradienttransform', 'gradientTransform'),
    ('gradientunits', 'gradientUnits'), ('kernelmatrix', 'kernelMatrix'),
    ('kernelunitlength', 'kernelUnitLength'), ('keypoints', 'keyPoints'), ('keysplines', 'keySplines'),
    ('keytimes', 'keyTimes'), ('lengthadjust', 'lengthAdjust'), ('limitingconeangle', 'limitingConeAngle'),
    ('markerheight', 'markerHeight'), ('markerunits', 'markerUnits'), ('markerwidth', 'markerWidth'),
    ('maskcontentunits', 'maskContentUnits'), ('maskunits', 'maskUnits'), ('numoctaves', 'numOctaves'),
    ('pathlength', 'pathLength'), ('patterncontentunits', 'patternContentUnits'),
    ('patterntransform', 'patternTransform'), ('patternunits', 'patternUnits'),
    ('pointsatx', 'pointsAtX'), ('pointsaty', 'pointsAtY'), ('pointsatz', 'pointsAtZ'),
    ('preservealpha', 'preserveAlpha'), ('preserveaspectratio', 'preserveAspectRatio'),
    ('primitiveunits', 'primitiveUnits'), ('refx', 'refX'), ('refy', 'refY'),
    ('repeatcount', 'repeatCount'), ('repeatdur', 'repeatDur'), ('requiredextensions', 'requiredExtensions'),
    ('requiredfeatures', 'requiredFeatures'), ('specularconstant', 'specularConstant'),
    ('specularexponent', 'specularExponent'), ('spreadmethod', 'spreadMethod'),
    ('startoffset', 'startOffset'), ('stddeviation', 'stdDeviation'), ('stitchtiles', 'stitchTiles'),
    ('surfacescale', 'surfaceScale'), ('systemlanguage', 'systemLanguage'),
    ('tablevalues', 'tableValues'), ('targetx', 'targetX'), ('targety', 'targetY'),
    ('textlength', 'textLength'), ('viewbox', 'viewBox'), ('viewtarget', 'viewTarget'),
    ('xchannelselector', 'xChannelSelector'), ('ychannelselector', 'yChannelSelector'),
    ('zoomandpan', 'zoomAndPan'),
]


# The public identifiers of document types (a prefix of the identifier is
# enough, whatever its case) that make a document quirky whatever its system
# identifier: those of HTML before 4.01 and of the browsers of the first
# days. The list is what Chrome measured on 2026-12-22 (a page an identifier
# in the corpus of tools/gen_doctypes.py). Fifteen that are told quirky
# elsewhere are not in Chrome and are left out: "-//W3C//DTD HTML 2.0//EN",
# "-//W3C//DTD HTML 3.2 S//EN", "-//IETF//DTD HTML 2.1//EN",
# "-//Microsoft//DTD Internet Explorer 3.0 Strict//EN", "-//SQ//DTD HTML 2.0
# HoTMac + BD//EN", "-//W3C//DTD HTML Experimental 19960512//EN", and every
# identifier with one slash but the last (-/W3C/DTD ...).
LEGACY_PUBLIC = [
    '-//W3C//DTD HTML 3.2 Draft//EN', '-//W3C//DTD HTML 3.2 Final//EN',
    '-//W3C//DTD HTML 3.2//EN', '-//W3C//DTD HTML 4.0 Frameset//EN',
    '-//W3C//DTD HTML 4.0 Transitional//EN', '-//IETF//DTD HTML 2.0 Level 1//EN',
    '-//IETF//DTD HTML 2.0 Level 2//EN', '-//IETF//DTD HTML 2.0 Strict//EN', '-//IETF//DTD HTML 2.0//EN',
    '-//IETF//DTD HTML 3.0//EN', '-//IETF//DTD HTML 3.2//EN', '-//IETF//DTD HTML 3//EN',
    '-//IETF//DTD HTML Level 0//EN', '-//IETF//DTD HTML Level 1//EN', '-//IETF//DTD HTML Level 2//EN',
    '-//IETF//DTD HTML Level 3//EN', '-//IETF//DTD HTML Strict Level 0//EN', '-//IETF//DTD HTML Strict Level 1//EN',
    '-//IETF//DTD HTML Strict Level 2//EN', '-//IETF//DTD HTML Strict Level 3//EN', '-//IETF//DTD HTML Strict//EN',
    '-//IETF//DTD HTML//EN', '-//Metrius//DTD Metrius Presentational//EN',
    '-//Microsoft//DTD Internet Explorer 2.0 HTML Strict//EN', '-//Microsoft//DTD Internet Explorer 2.0 HTML//EN',
    '-//Microsoft//DTD Internet Explorer 2.0 Tables//EN', '-//Microsoft//DTD Internet Explorer 3.0 HTML//EN',
    '-//Microsoft//DTD Internet Explorer 3.0 Tables//EN',
    '-//Netscape Comm. Corp.//DTD HTML//EN', '-//Netscape Comm. Corp.//DTD Strict HTML//EN',
    "-//O'Reilly and Associates//DTD HTML 2.0//EN", "-//O'Reilly and Associates//DTD HTML Extended 1.0//EN",
    "-//O'Reilly and Associates//DTD HTML Extended Relaxed 1.0//EN",
    '-//SoftQuad Software//DTD HoTMetaL PRO 6.0::19990601::extensions to HTML 4.0//EN',
    '-//SoftQuad//DTD HoTMetaL PRO 4.0::19971010::extensions to HTML 4.0//EN', '-//Spyglass//DTD HTML 2.0 Extended//EN',
    '-//Sun Microsystems Corp.//DTD HotJava HTML//EN', '-//Sun Microsystems Corp.//DTD HotJava Strict HTML//EN',
    '-//W3C//DTD HTML 3 1995-03-24//EN',
    '-//W3C//DTD HTML Experimental 970421//EN', '-//W3C//DTD W3 HTML//EN', '-//W3O//DTD W3 HTML 3.0//EN',
    '-//WebTechs//DTD Mozilla HTML 2.0//EN', '-//WebTechs//DTD Mozilla HTML//EN',
    '-/W3C/DTD HTML 4.0 Transitional/EN',
]
# Those of HTML 4.01 that make it quirky when the system identifier is missing,
# and of limited quirks when there is one
QUIRKS_NO_SYSTEM_PUBLIC = ['-//W3C//DTD HTML 4.01 Frameset//', '-//W3C//DTD HTML 4.01 Transitional//']
# Those of XHTML 1.0 that make it of limited quirks when the system identifier is not missing
LIMITED_SYSTEM_PUBLIC = ['-//W3C//DTD XHTML 1.0 Frameset//', '-//W3C//DTD XHTML 1.0 Transitional//']
# Those of HTML 4.01 and XHTML 1.0 strict that make it of limited quirks when the system identifier is missing
LIMITED_NO_SYSTEM_PUBLIC = ['-//W3C//DTD HTML 4.01//', '-//W3C//DTD XHTML 1.0//']
# The one system identifier that makes a document quirky
IBM_SYSTEM = 'http://www.ibm.com/data/dtd/v11/ibmxhtml1-transitional.dtd'


def main():
    where = sys.argv[1] if len(sys.argv) > 1 else '.'
    known = set(WORDS)
    for group in LISTS:
        missing = [w for w in group if w not in known]
        if missing:
            print('gen_kwords: not among the words: %s' % ' '.join(missing))
            return 1
    if len(known) != len(WORDS):
        print('gen_kwords: a word twice')
        return 1
    props = {w: 0 for w in WORDS}
    bit = 1
    for group in LISTS:
        for w in group:
            props[w] |= bit
        bit <<= 1
    table = ' '.join('%s=%d' % (w, ((i + 1) << 12) | props[w]) for i, w in enumerate(WORDS))
    legacy = '|'.join(LEGACY_PUBLIC) + '|'
    q_nosys = '|'.join(QUIRKS_NO_SYSTEM_PUBLIC) + '|'
    l_sys = '|'.join(LIMITED_SYSTEM_PUBLIC) + '|'
    l_nosys = '|'.join(LIMITED_NO_SYSTEM_PUBLIC) + '|'
    text = '''// engine/kwords.fd — the words the tree builder of HTML knows by name.

// Generated by engine/tools/gen_kwords.py: do not edit here. The reader is
// engine/htmltree.fd (ht_init). KW_TABLE holds <name>=<value>, separated by
// spaces; a value is <number> * 4096 + <properties>, the number being the
// TN_ number of engine/htmlbase.fd and the properties the bits the generator
// lists. The SVG pairs are the names the SVG namespace writes otherwise than
// the tokenizer lowercased them: a tag's and an attribute's, each lower form
// and its true form in the same place of the two strings.

module kwords;

// %d words
pub const KW_TABLE: str = "%s"
pub const KW_TABLE_LEN: i64 = %d;

// %d tag names of SVG: lower, then true
pub const SVG_TAG_LOW: str = "%s"
pub const SVG_TAG_LOW_LEN: i64 = %d
pub const SVG_TAG_TRUE: str = "%s"
pub const SVG_TAG_TRUE_LEN: i64 = %d

// %d attribute names of SVG: lower, then true
pub const SVG_ATTR_LOW: str = "%s"
pub const SVG_ATTR_LOW_LEN: i64 = %d
pub const SVG_ATTR_TRUE: str = "%s"
pub const SVG_ATTR_TRUE_LEN: i64 = %d

// The public identifiers of document types, each ending with "|" (the last
// too); a prefix of the identifier is enough, whatever its case. Those of the
// first days make a document quirky; the two others are read by
// engine/htmlmodes.fd (ht_doctype_mode) with the system identifier.
pub const LEGACY_PUBLIC: str = "%s"
pub const LEGACY_PUBLIC_LEN: i64 = %d
pub const QUIRKS_NO_SYSTEM_PUBLIC: str = "%s"
pub const QUIRKS_NO_SYSTEM_PUBLIC_LEN: i64 = %d
pub const LIMITED_SYSTEM_PUBLIC: str = "%s"
pub const LIMITED_SYSTEM_PUBLIC_LEN: i64 = %d
pub const LIMITED_NO_SYSTEM_PUBLIC: str = "%s"
pub const LIMITED_NO_SYSTEM_PUBLIC_LEN: i64 = %d
pub const IBM_SYSTEM: str = "%s"
pub const IBM_SYSTEM_LEN: i64 = %d
''' % (len(WORDS), table, len(table),
       len(SVG_TAGS), ' '.join(p[0] for p in SVG_TAGS), len(' '.join(p[0] for p in SVG_TAGS)),
       ' '.join(p[1] for p in SVG_TAGS), len(' '.join(p[1] for p in SVG_TAGS)),
       len(SVG_ATTRS), ' '.join(p[0] for p in SVG_ATTRS), len(' '.join(p[0] for p in SVG_ATTRS)),
       ' '.join(p[1] for p in SVG_ATTRS), len(' '.join(p[1] for p in SVG_ATTRS)),
       legacy, len(legacy), q_nosys, len(q_nosys), l_sys, len(l_sys), l_nosys, len(l_nosys),
       IBM_SYSTEM, len(IBM_SYSTEM))
    path = os.path.join(where, 'kwords.fd')
    with open(path, 'w', encoding='utf-8', newline='\n') as h:
        h.write(text)
    print('gen_kwords: %d words (%d special, %d formatting), %d SVG tag names, %d SVG attribute names, written to %s'
          % (len(WORDS), len(SPECIAL), len(FORMATTING), len(SVG_TAGS), len(SVG_ATTRS),
             os.path.relpath(path, where)))
    return 0


if __name__ == '__main__':
    sys.exit(main())
