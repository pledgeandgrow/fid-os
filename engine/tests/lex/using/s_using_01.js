// A using declaration without an initializer (in a block: acorn reads no using declaration at the top level of a script, and the lexer's tokens are held against acorn's)

{ using x; }
