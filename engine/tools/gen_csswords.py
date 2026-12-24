# gen_csswords.py — the words the style of a document knows by name: the
# names of elements and of attributes the matcher of selectors looks for,
# the names of the pseudo-classes, of the pseudo-elements, of the at-rules,
# and a few others (important, of, odd, even, i, s). With each word its
# length as a constant, so that no length is written by hand.
#
#   python -I -B -X utf8 engine/tools/gen_csswords.py
#
# Writes engine/csswords.fd. The modules of the style use a word as its
# pointer (`CW_LINK as i64`) and its length (`CW_LINK_LEN`), as the reader
# of HTML does with engine/kwords.fd: the core has no str_len.
# CW_ALL holds the words of CW_NAMES (the first group: the names of elements
# and attributes) separated by one space, and CW_NAMES their number: the
# document's table of names is given them all once (engine/cssbase.fd,
# sheet_words), and a word's number there is the word CWI_<NAME> of sh.words.

import os

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(os.path.dirname(HERE), 'csswords.fd')

# (the constant's name, the word)
NAMES = [
    ('A', 'a'), ('AREA', 'area'), ('INPUT', 'input'), ('SELECT', 'select'), ('TEXTAREA', 'textarea'),
    ('OPTION', 'option'), ('BUTTON', 'button'), ('OPTGROUP', 'optgroup'), ('FIELDSET', 'fieldset'), ('LEGEND', 'legend'),
    ('FORM', 'form'), ('TEMPLATE', 'template'), ('HTML', 'html'), ('BODY', 'body'), ('HEAD', 'head'),
    ('STYLE', 'style'), ('LINK', 'link'), ('META', 'meta'), ('SCRIPT', 'script'), ('TITLE', 'title'),
    ('ID', 'id'), ('CLASS', 'class'), ('HREF', 'href'), ('DISABLED', 'disabled'), ('CHECKED', 'checked'),
    ('SELECTED', 'selected'), ('REQUIRED', 'required'), ('READONLY', 'readonly'), ('PLACEHOLDER', 'placeholder'),
    ('TYPE', 'type'), ('NAME', 'name'), ('LANG', 'lang'), ('DIR', 'dir'), ('REL', 'rel'), ('MEDIA', 'media'),
    ('VALUE', 'value'), ('HIDDEN', 'hidden'), ('OPEN', 'open'), ('CONTENT', 'content'),
    ('CHECKBOX', 'checkbox'), ('RADIO', 'radio'), ('SUBMIT', 'submit'), ('RESET', 'reset'), ('FILE', 'file'),
    ('IMAGE', 'image'), ('PASSWORD', 'password'),
    ('MIN', 'min'), ('MAX', 'max'), ('MULTIPLE', 'multiple'), ('STEP', 'step'),
]
NAMED = len(NAMES)

WORDS = [
    ('IMPORTANT', 'important'), ('OF', 'of'), ('ODD', 'odd'), ('EVEN', 'even'), ('I', 'i'), ('S', 's'),
    ('T_NUMBER', 'number'), ('T_RANGE', 'range'), ('T_EMAIL', 'email'), ('T_URL', 'url'),
    ('T_DATE', 'date'), ('T_TIME', 'time'), ('T_MONTH', 'month'), ('T_WEEK', 'week'),
    ('T_DATETIME_LOCAL', 'datetime-local'), ('T_COLOR', 'color'), ('T_SEARCH', 'search'),
    ('LTR', 'ltr'), ('RTL', 'rtl'), ('AUTO', 'auto'), ('NOT', 'not'), ('AND', 'and'), ('OR', 'or'), ('ONLY', 'only'),
    # pseudo-classes
    ('ANY_LINK', 'any-link'), ('VISITED', 'visited'), ('TARGET', 'target'), ('ROOT', 'root'), ('EMPTY', 'empty'),
    ('FIRST_CHILD', 'first-child'), ('LAST_CHILD', 'last-child'), ('ONLY_CHILD', 'only-child'),
    ('FIRST_OF_TYPE', 'first-of-type'), ('LAST_OF_TYPE', 'last-of-type'), ('ONLY_OF_TYPE', 'only-of-type'),
    ('NTH_CHILD', 'nth-child'), ('NTH_LAST_CHILD', 'nth-last-child'), ('NTH_OF_TYPE', 'nth-of-type'),
    ('NTH_LAST_OF_TYPE', 'nth-last-of-type'), ('IS', 'is'), ('WHERE', 'where'), ('HAS', 'has'),
    ('ENABLED', 'enabled'), ('OPTIONAL', 'optional'), ('READ_ONLY', 'read-only'), ('READ_WRITE', 'read-write'),
    ('PLACEHOLDER_SHOWN', 'placeholder-shown'), ('DEFAULT', 'default'), ('INDETERMINATE', 'indeterminate'),
    ('DEFINED', 'defined'), ('WEBKIT_ANY', '-webkit-any'), ('WEBKIT_AUTOFILL', '-webkit-autofill'),
    ('HOVER', 'hover'), ('ACTIVE', 'active'), ('FOCUS', 'focus'), ('FOCUS_WITHIN', 'focus-within'),
    ('FOCUS_VISIBLE', 'focus-visible'), ('AUTOFILL', 'autofill'), ('MODAL', 'modal'),
    ('FULLSCREEN', 'fullscreen'), ('PIP', 'picture-in-picture'), ('USER_VALID', 'user-valid'), ('USER_INVALID', 'user-invalid'),
    ('POPOVER_OPEN', 'popover-open'), ('VALID', 'valid'), ('INVALID', 'invalid'),
    ('IN_RANGE', 'in-range'), ('OUT_OF_RANGE', 'out-of-range'), ('CURRENT', 'current'),
    ('PAST', 'past'), ('FUTURE', 'future'), ('PLAYING', 'playing'), ('PAUSED', 'paused'), ('SEEKING', 'seeking'),
    ('BUFFERING', 'buffering'), ('STALLED', 'stalled'), ('MUTED', 'muted'), ('VOLUME_LOCKED', 'volume-locked'),
    # of the pseudo-element of a scroll bar (Chrome 158 keeps these after it, and no other pseudo-class)
    ('HORIZONTAL', 'horizontal'), ('VERTICAL', 'vertical'), ('WINDOW_INACTIVE', 'window-inactive'),
    ('P_WEBKIT', '-webkit-'), ('P_MOZ', '-moz-'), ('P_MS', '-ms-'), ('P_O', '-o-'), ('P_BLINK', '-blink-'),
    # pseudo-elements
    ('BEFORE', 'before'), ('AFTER', 'after'), ('FIRST_LINE', 'first-line'), ('FIRST_LETTER', 'first-letter'),
    ('MARKER', 'marker'), ('SELECTION', 'selection'), ('BACKDROP', 'backdrop'), ('PE_PLACEHOLDER', 'placeholder'),
    ('FILE_SELECTOR_BUTTON', 'file-selector-button'), ('DETAILS_CONTENT', 'details-content'),
    ('SCROLL_MARKER', 'scroll-marker'), ('SCROLL_MARKER_GROUP', 'scroll-marker-group'), ('SEARCH_TEXT', 'search-text'),
    ('SPELLING_ERROR', 'spelling-error'), ('GRAMMAR_ERROR', 'grammar-error'), ('TARGET_TEXT', 'target-text'),
    ('VT_GROUP', 'view-transition-group'), ('VT_IMAGE_PAIR', 'view-transition-image-pair'),
    ('VT_OLD', 'view-transition-old'), ('VT_NEW', 'view-transition-new'), ('VIEW_TRANSITION', 'view-transition'),
    ('PART', 'part'), ('HIGHLIGHT', 'highlight'), ('SLOTTED', 'slotted'), ('CUE', 'cue'),
    # the pseudo-elements of a scroll bar (their names tell what may follow them)
    ('SBAR', '-webkit-scrollbar'), ('SBAR_BUTTON', '-webkit-scrollbar-button'), ('SBAR_THUMB', '-webkit-scrollbar-thumb'),
    ('SBAR_TRACK', '-webkit-scrollbar-track'), ('SBAR_TRACK_PIECE', '-webkit-scrollbar-track-piece'),
    ('SBAR_CORNER', '-webkit-scrollbar-corner'), ('RESIZER', '-webkit-resizer'),
    # at-rules
    ('AT_MEDIA', 'media'), ('AT_SUPPORTS', 'supports'), ('AT_IMPORT', 'import'), ('AT_LAYER', 'layer'),
    ('AT_FONT_FACE', 'font-face'), ('AT_PAGE', 'page'), ('AT_PROPERTY', 'property'), ('AT_CHARSET', 'charset'),
    ('AT_NAMESPACE', 'namespace'), ('AT_KEYFRAMES', 'keyframes'), ('AT_CONTAINER', 'container'),
    ('AT_STARTING_STYLE', 'starting-style'), ('AT_SCOPE', 'scope'), ('AT_NEST', 'nest'),
    ('AT_COUNTER_STYLE', 'counter-style'), ('AT_FONT_PALETTE_VALUES', 'font-palette-values'),
    ('AT_SELECTOR', 'selector'), ('AT_FUNCTIONS', 'functions'), ('AT_VIEW_TRANSITION', 'view-transition'),
]

# The attributes of HTML whose value is whatever the case for a selector
# (HTML 4's list): one string, one space between
CI_ATTRS = ('accept accept-charset align alink axis bgcolor charset checked clear codetype color compact '
            'declare defer dir direction disabled enctype face frame hreflang http-equiv lang language link '
            'media method multiple readonly rel rev rules scope scrolling selected shape target text type '
            'valign valuetype vlink')


def main():
    out = [
        '// engine/csswords.fd — the words the style of a document knows by name.\n'
        '\n// Generated by engine/tools/gen_csswords.py: do not edit here. Each word is a\n'
        '// constant and its length another: the core has no str_len.\n\n'
        'module csswords;\n\n',
        '// %d names of elements and of attributes: CW_ALL holds them, one space between\n' % NAMED,
        'pub const CW_NAMES: i64 = %d;\n' % NAMED,
        'pub const CW_ALL: str = "%s";\n' % ' '.join(w for _, w in NAMES),
        'pub const CW_ALL_LEN: i64 = %d;\n\n' % len(' '.join(w for _, w in NAMES)),
    ]
    for k, (name, word) in enumerate(NAMES):
        out.append('pub const CWI_%s: i64 = %d;\n' % (name, k))
    out.append('\n')
    for name, word in NAMES + WORDS:
        out.append('pub const CW_%s: str = "%s";\n' % (name, word))
        out.append('pub const CW_%s_LEN: i64 = %d;\n' % (name, len(word)))
    out.append('\n// The attributes of HTML whose value is whatever the case for a selector\n')
    out.append('pub const CW_CI_ATTRS: str = "%s";\n' % CI_ATTRS)
    out.append('pub const CW_CI_ATTRS_LEN: i64 = %d;\n' % len(CI_ATTRS))
    with open(OUT, 'w', encoding='utf-8', newline='\n') as h:
        h.write(''.join(out))
    print('csswords.fd: %d names, %d words' % (NAMED, len(WORDS)))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
