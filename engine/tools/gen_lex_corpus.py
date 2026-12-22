# gen_lex_corpus.py — the files of the lexer's corpus that each hold one
# error: written here, not by hand, so that every backslash is as meant.
#
#   python -I -B engine/tools/gen_lex_corpus.py
#
# They go to engine/tests/lex/. The name says what the file is:
#   x_  a LEXICAL error: Node refuses the file; the lexer must stop in the
#       token acorn's tokenizer was reading when it stopped (tools/lexdiff.py);
#   s_  what the PARSER refuses (strict code's octal escapes and reserved
#       words, an escape in an untagged template): Node refuses, acorn's
#       tokenizer reads on, the lexer reads on and only flags;
#   z_  what Node reads and acorn reads otherwise (none is known today): the
#       lexer reads it to its end as V8 does, and its tokens are not held
#       against acorn's;
#   m_  a module (m_x_: a module's lexical error, as its HTML-like comments).
# The others are read whole by Node, by acorn and by the lexer, token for token.
FILES = {
    'x_string_unterminated.js': 'var a = "abc;\nlet b = 1;\n',
    'x_string_newline.js': "var a = 'ab\ncd';\nlet b = 1;\n",
    'x_string_cr.js': "var a = 'ab\rcd';\nlet b = 1;\n",
    'x_comment_unterminated.js': 'var a = 1; /* never closed\nlet b = 2;\n',
    'x_template_unterminated.js': 'var a = `abc${1}def\nlet b = 2;\n',
    # the brace that ends the substitution never comes: V8's parser says it, its scanner and the lexer read on
    's_template_substitution_unterminated.js': 'var a = `abc${1 + \nlet b = 2;\n',
    'x_regexp_unterminated.js': 'var a = /abc\nlet b = 2;\n',
    # a backslash in a pattern is followed by what is not a line terminator (the grammar), and V8's scanner says "missing /"
    'x_regexp_backslash_newline.js': 'var a = /a\\\nb/;\nlet c = 2;\n',
    'x_regexp_class_unterminated.js': 'var a = /[abc/\nlet b = 2;\n',
    'x_escape_backslash.js': r'var a = "ab\q"; var b = \u;' + '\n',
    'x_escape_backslash_name.js': r'var a\b = 1;' + '\n',
    'x_escape_u_short.js': r'var a = "\u12";' + '\n',
    'x_escape_u_empty.js': r'var a = "\u{}";' + '\n',
    'x_escape_u_range.js': r'var a = "\u{110000}";' + '\n',
    'x_escape_u_no_brace.js': r'var a = "\u{41";' + '\n',
    'x_escape_x_short.js': r'var a = "\x4";' + '\n',
    'x_escape_x_nothing.js': r'var a = "\x";' + '\n',
    'x_escape_name.js': r'var \u0031 = 1;' + '\n',
    'x_escape_name_tail.js': r'var a\u002db = 1;' + '\n',
    'x_escape_name_surrogate.js': r'var \ud800 = 1;' + '\n',
    'x_number_ident.js': 'var a = 3in b;\n',
    'x_number_ident_hex.js': 'var a = 0x1if;\n',
    'x_number_ident_bigint.js': 'var a = 1nx;\n',
    # V8 refuses a name right after a number at the number's start ("Invalid or unexpected token")
    'x_number_name.js': 'x = 5.toString?.();\n',
    'x_number_name_dot.js': 'x = 5.toStringX;\n',
    'x_number_bigint_double.js': 'var a = 1.5n;\n',
    'x_number_bigint_exp.js': 'var a = 1e3n;\n',
    'x_number_bigint_n.js': 'var a = 0x1n2;\n',
    'x_number_bigint_legacy.js': 'var a = 08n;\n',
    'x_number_bigint_legacy_octal.js': 'var a = 017n;\n',
    'x_number_bigint_zeros.js': 'var a = 00n;\n',
    'x_number_sep_double.js': 'var a = 1__0;\n',
    'x_number_sep_end.js': 'var a = 1_;\n',
    'x_number_sep_start.js': 'var a = 1_.5;\n',
    'x_number_sep_point.js': 'var a = 1._5;\n',
    'x_number_sep_exp.js': 'var a = 1e_5;\n',
    'x_number_sep_exp_end.js': 'var a = 1e5_;\n',
    'x_number_sep_radix_start.js': 'var a = 0x_1;\n',
    'x_number_sep_radix_end.js': 'var a = 0x1_;\n',
    'x_number_sep_leading_zero.js': 'var a = 0_1;\n',
    # a leading-zero number ends before the point for V8's scanner too: the
    # second number is the parser's refusal ("Unexpected number"); the lexer reads on
    's_number_leading_zero_dot.js': 'var a = 017.5;\n',
    'x_number_leading_zero_exp.js': 'var a = 017e2;\n',
    's_number_zeros_dot.js': 'var a = 00.0;\n',
    'x_number_exp_nothing.js': 'var a = 1e;\n',
    'x_number_exp_sign_only.js': 'var a = 1e+;\n',
    'x_number_radix_nothing.js': 'var a = 0x;\n',
    'x_number_radix_nothing_bin.js': 'var a = 0b;\n',
    'x_number_radix_bad_digit.js': 'var a = 0b12;\n',
    'x_flag_unknown.js': 'var a = /x/z;\n',
    'x_flag_twice.js': 'var a = /x/gg;\n',
    'x_flag_u_v.js': 'var a = /x/uv;\n',
    # a pattern's flags are letters written plain: one written with an escape is refused (V8 and acorn)
    'x_flag_escape.js': r'var a = /x/\u0067\u0069;' + '\n',
    'x_flag_escape_bad.js': r'var a = /x/g\u0030;' + '\n',
    'x_flag_escape_bad_u.js': r'var a = /x/g\u00;' + '\n',
    'x_private_nothing.js': 'var a = #;\n',
    'x_private_digit.js': 'var a = #1;\n',
    'x_private_escape_bad.js': r'var a = #\u0031;' + '\n',
    'x_char_at.js': 'var a = 1; @decorator\n',
    'x_char_backslash.js': 'var a = 1; \\\n',
    'x_char_hash.js': 'var # = 1;\n',
    'x_char_grave_unterminated.js': 'var a = 1; `\n',
    'x_char_byte.js': 'var a = 1; \x01\n',
    'x_char_fffd.js': 'var a = 1; \ufffd\n',
    # HTML-like comments are a script's: in a module V8 says "HTML comments are not allowed in modules"
    'm_x_html_open.js': '<!-- a comment in a module\nlet a = 1;\n',
    'm_x_html_close.js': 'let a = 1;\n--> not a comment in a module\n',
    's_octal_strict.js': '"use strict";\nvar a = 1, b = 2;\nvar c = "\\1";\nvar d = 3;\n',
    's_eight_strict.js': '"use strict";\nvar c = "\\8";\nvar d = 3;\n',
    's_legacy_strict.js': '"use strict";\nvar c = 089;\nvar d = 3;\n',
    's_octal_number_strict.js': '"use strict";\nvar c = 077;\nvar d = 3;\n',
    's_let_strict.js': '"use strict";\nvar let = 1;\nvar d = 3;\n',
    's_escaped_keyword_name.js': r'var \u0069f = 1;' + '\n',
    's_template_untagged_escape.js': 'var a = `x\\8y`;\nvar b = 2;\n',
    's_template_untagged_escape_tail.js': 'var a = `x${1}\\uy`;\nvar b = 2;\n',
    's_eval_arguments.js': '"use strict";\nvar eval = 1;\n',
    's_parse_brace.js': 'var a = 1;\n}\nvar b = 2;\n',
    # (a file named z_ would be what Node reads and acorn reads otherwise: none is
    # known today. /ab/ then a new line and g is NOT one: V8 ends the flags at the
    # slash and inserts a semicolon, as acorn does; asked of Node by running it.)
}

if __name__ == '__main__':
    import os
    here = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'tests', 'lex')
    for name, text in FILES.items():
        with open(os.path.join(here, name), 'w', encoding='utf-8', newline='\n') as h:
            h.write(text)
    print('%d files written to %s' % (len(FILES), os.path.normpath(here)))
