"""Lexical analysis (SRS section 4)."""

import re
from dataclasses import dataclass

from .errors import CompileError, Failed

KEYWORDS = {'int', 'void', 'if', 'else', 'while', 'for', 'break', 'continue', 'return'}

# The rest of the C23 keywords. C Minor does not support them and they
# cannot be used as names either (CM-LEX-001).
C23_KEYWORDS = {
    'alignas', 'alignof', 'auto', 'bool', 'case', 'char', 'const', 'constexpr',
    'default', 'do', 'double', 'enum', 'extern', 'false', 'float', 'goto',
    'inline', 'long', 'nullptr', 'register', 'restrict', 'short', 'signed',
    'sizeof', 'static', 'static_assert', 'struct', 'switch', 'thread_local',
    'true', 'typedef', 'typeof', 'typeof_unqual', 'union', 'unsigned',
    'volatile', '_Alignas', '_Alignof', '_Atomic', '_BitInt', '_Bool',
    '_Complex', '_Decimal128', '_Decimal32', '_Decimal64', '_Generic',
    '_Imaginary', '_Noreturn', '_Static_assert', '_Thread_local',
}

OPERATORS = {'(', ')', '{', '}', ';', ',', '+', '-', '*', '/', '%',
             '<', '<=', '>', '>=', '==', '!=', '!', '&&', '||', '='}

# C operators that C Minor leaves out. We still recognise them so that
# "x++" is reported as '++' instead of being split into two '+' tokens.
UNSUPPORTED_OPERATORS = {'++', '--', '+=', '-=', '*=', '/=', '%=', '&=', '|=', '^=',
                         '<<=', '>>=', '<<', '>>', '&', '|', '^', '~', '?', ':',
                         '[', ']', '.', '->', '...'}

# Longest first, so matching is longest-match.
ALL_OPERATORS = sorted(OPERATORS | UNSUPPORTED_OPERATORS, key=len, reverse=True)

IDENT = re.compile(r'[A-Za-z_][A-Za-z0-9_]*')
NUMBER = re.compile(r'[0-9][A-Za-z0-9_.]*')
INT_MAX = 2147483647

MAX_NESTING = 256
MAX_ERRORS = 20


@dataclass
class Token:
    kind: str       # 'keyword', 'ident', 'number', 'op' or 'eof'
    text: str
    line: int
    col: int

    @property
    def pos(self):
        return (self.line, self.col)


class Lexer:
    def __init__(self, src):
        self.src = src
        self.i = 0
        self.line = 1
        self.col = 1
        self.at_line_start = True   # only whitespace/comments so far on this line
        self.depth = 0              # current ( and { nesting
        self.tokens = []
        self.errors = []

    def peek(self, k=0):
        j = self.i + k
        return self.src[j] if j < len(self.src) else ''

    def advance(self, n=1):
        for c in self.src[self.i:self.i + n]:
            if c == '\n':
                self.line += 1
                self.col = 1
            else:
                self.col += 1
        self.i += n

    def add(self, kind, text, pos):
        self.tokens.append(Token(kind, text, *pos))

    def error(self, category, message, pos):
        self.errors.append(CompileError(category, message, pos))

    def run(self):
        while self.i < len(self.src) and len(self.errors) < MAX_ERRORS:
            c = self.peek()
            pos = (self.line, self.col)

            if c in ' \t\v\f':
                self.advance()
            elif c == '\n' or (c == '\r' and self.peek(1) == '\n'):
                self.advance(1 if c == '\n' else 2)
                self.at_line_start = True
            elif self.src.startswith('//', self.i):
                end = self.src.find('\n', self.i)
                self.advance((len(self.src) if end < 0 else end) - self.i)
            elif self.src.startswith('/*', self.i):
                end = self.src.find('*/', self.i + 2)
                if end < 0:
                    self.error('LEXICAL_ERROR', 'unterminated /* comment', pos)
                    break
                if '\n' in self.src[self.i:end]:
                    self.at_line_start = True
                self.advance(end + 2 - self.i)
            else:
                self.token(c, pos)
                self.at_line_start = False

        self.add('eof', '', (self.line, self.col))

    def token(self, c, pos):
        if c == '#' or self.src.startswith('%:', self.i):
            self.directive(c, pos)
        elif c == '\\':
            if self.peek(1) == '\n' or self.src.startswith('\r\n', self.i + 1):
                self.error('UNSUPPORTED_LINE_SPLICING',
                           'backslash-newline line splicing is not supported in C Minor', pos)
            else:
                self.error('LEXICAL_ERROR', "stray '\\' in program", pos)
            self.advance()
        elif c.isascii() and (c.isalpha() or c == '_'):
            self.word(pos)
        elif '0' <= c <= '9':
            self.number(pos)
        elif c in '"\'':
            self.quoted(c, pos)
        else:
            self.operator(pos)

    def directive(self, c, pos):
        if not self.at_line_start:
            text = '#' if c == '#' else '%:'
            self.error('LEXICAL_ERROR', f"stray '{text}' in program", pos)
            self.advance(len(text))
            return
        end = self.src.find('\n', self.i)
        end = len(self.src) if end < 0 else end
        name = re.match(r'(#|%:)[ \t]*[A-Za-z_]*', self.src[self.i:end]).group()
        name = name.replace(' ', '').replace('\t', '')
        self.error('UNSUPPORTED_PREPROCESSING_DIRECTIVE',
                   f"'{name}' is a preprocessing directive; C Minor has no preprocessor", pos)
        self.advance(end - self.i)    # skip the rest of the directive line

    def word(self, pos):
        text = IDENT.match(self.src, self.i).group()
        self.advance(len(text))
        if text in KEYWORDS:
            self.add('keyword', text, pos)
        elif text in C23_KEYWORDS:
            self.error('UNSUPPORTED_FEATURE', f"'{text}' is a C keyword that C Minor does not support", pos)
        else:
            self.add('ident', text, pos)

    def number(self, pos):
        # Take the whole run of letters/digits/dots so that 0x10 or 1.0 is one bad
        # literal instead of several valid-looking tokens (CM-LEX-002).
        text = NUMBER.match(self.src, self.i).group()
        self.advance(len(text))
        if re.fullmatch(r'0|[1-9][0-9]*', text):
            if len(text) > 10 or int(text) > INT_MAX:
                self.error('UNSUPPORTED_FEATURE',
                           f'integer literal {text} is out of range (the largest is {INT_MAX})', pos)
            else:
                self.add('number', text, pos)
            return
        lower = text.lower()
        if lower.startswith('0x'):
            kind = 'hexadecimal'
        elif lower.startswith('0b'):
            kind = 'binary'
        elif '.' in text:
            kind = 'floating-point'
        elif text.isdigit():
            kind = 'leading-zero (octal)'
        elif re.fullmatch(r'[0-9]+[uUlL]+', text):
            kind = 'suffixed'
        else:
            self.error('LEXICAL_ERROR', f"malformed number '{text}'", pos)
            return
        self.error('UNSUPPORTED_FEATURE',
                   f"{kind} literal '{text}' is not supported; C Minor only has decimal int literals", pos)

    def quoted(self, quote, pos):
        what = 'string' if quote == '"' else 'character'
        j = self.i + 1
        while j < len(self.src) and self.src[j] not in (quote, '\n'):
            j += 2 if self.src[j] == '\\' else 1
        if j < len(self.src) and self.src[j] == quote:
            self.error('UNSUPPORTED_FEATURE', f'{what} literals are not supported in C Minor', pos)
            j += 1
        else:
            self.error('LEXICAL_ERROR', f'unterminated {what} literal', pos)
        self.advance(min(j, len(self.src)) - self.i)

    def operator(self, pos):
        op = next((op for op in ALL_OPERATORS if self.src.startswith(op, self.i)), None)
        if op is None:
            self.unknown(pos)
            return
        self.advance(len(op))
        if op in UNSUPPORTED_OPERATORS:
            self.error('UNSUPPORTED_FEATURE', f"'{op}' is not supported in C Minor", pos)
            return
        if op in ('(', '{'):
            self.depth += 1
            if self.depth > MAX_NESTING:
                self.error('LIMIT_ERROR', f'brackets are nested more than {MAX_NESTING} levels deep', pos)
                self.i = len(self.src)
                return
        elif op in (')', '}'):
            self.depth = max(0, self.depth - 1)
        self.add('op', op, pos)

    def unknown(self, pos):
        c = self.peek()
        if not c.isascii():
            j = self.i
            while j < len(self.src) and not self.src[j].isascii():
                j += 1
            self.error('LEXICAL_ERROR', 'non-ASCII characters are not allowed in C Minor source', pos)
            self.advance(j - self.i)
        else:
            shown = c if c.isprintable() else f'\\x{ord(c):02x}'
            self.error('LEXICAL_ERROR', f"unexpected character '{shown}'", pos)
            self.advance()


def tokenize(src):
    lexer = Lexer(src)
    lexer.run()
    if lexer.errors:
        raise Failed(lexer.errors)
    return lexer.tokens


def format_tokens(tokens):
    return '\n'.join(f'{t.line:>4}:{t.col:<4} {t.kind:<8} {t.text}' for t in tokens)
