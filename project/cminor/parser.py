"""Recursive-descent parser for the Appendix A grammar (SRS section 5).

Each grammar rule is one method. Errors inside a block are recorded and the
parser skips to the end of the statement, so later independent errors are
still reported (CM-SYN-005).
"""

from .ast_nodes import (Assign, Binary, Block, Break, Call, Continue, ExprStmt, For,
                        Function, If, Name, Num, Param, Program, Return, Unary,
                        VarDecl, While)
from .errors import CompileError, Failed

# Binary operators from lowest to highest precedence (Appendix A.2).
# All of them are left associative; '=' is handled separately.
BINARY_LEVELS = [
    ('||',),
    ('&&',),
    ('==', '!='),
    ('<', '<=', '>', '>='),
    ('+', '-'),
    ('*', '/', '%'),
]


def describe(tok):
    return 'end of file' if tok.kind == 'eof' else f"'{tok.text}'"


class Parser:
    def __init__(self, tokens):
        self.tokens = tokens
        self.i = 0
        self.errors = []

    @property
    def tok(self):
        return self.tokens[self.i]

    def at(self, text):
        return self.tok.kind in ('op', 'keyword') and self.tok.text == text

    def next(self):
        tok = self.tok
        if tok.kind != 'eof':
            self.i += 1
        return tok

    def expect(self, text):
        if not self.at(text):
            self.fail(f"expected '{text}' but found {describe(self.tok)}")
        return self.next()

    def fail(self, message, category='SYNTAX_ERROR', pos=None):
        raise CompileError(category, message, pos or self.tok.pos)

    def no_pointer(self):
        if self.at('*'):
            self.fail('pointers are not supported in C Minor', 'UNSUPPORTED_FEATURE')

    # ---- file level ----

    def program(self):
        functions = []
        while self.tok.kind != 'eof':
            try:
                functions.append(self.function())
            except CompileError as e:
                # A file-level error leaves us unable to find the next function,
                # so stop. If a body error was already reported, this one is most
                # likely a follow-on of it, so it is dropped.
                if not self.errors:
                    self.errors.append(e)
                break
        return Program(functions)

    def function(self):
        if not (self.at('int') or self.at('void')):
            self.fail(f'expected a function declaration but found {describe(self.tok)}')
        ret = self.next().text
        self.no_pointer()
        name = self.tok
        if name.kind != 'ident':
            self.fail(f'expected a function name but found {describe(name)}')
        self.next()
        if not self.at('('):
            self.fail(f"global variable '{name.text}' is not supported; "
                      "only functions can appear at file level",
                      'UNSUPPORTED_FEATURE', name.pos)
        self.next()
        params = self.params()
        self.expect(')')
        if self.at(';'):
            self.next()
            return Function(name.pos, ret, name.text, params, None)
        for p in params:
            if not p.name:
                self.fail('parameter name missing in a function definition', pos=p.pos)
        return Function(name.pos, ret, name.text, params, self.block())

    def params(self):
        if self.at('void') and self.tokens[self.i + 1].text == ')':
            self.next()
            return []
        if self.at(')'):
            self.fail("an empty parameter list must be written as '(void)' in C Minor")
        params = []
        while True:
            if self.at('void'):
                self.fail("'void' can only be used alone, as '(void)'")
            start = self.expect('int')
            self.no_pointer()
            if self.tok.kind == 'ident':
                name = self.next()
                params.append(Param(name.pos, name.text))
            else:
                params.append(Param(start.pos, ''))
            if not self.at(','):
                return params
            self.next()

    # ---- statements ----

    def block(self):
        start = self.expect('{')
        items = []
        while not self.at('}'):
            if self.tok.kind == 'eof':
                self.fail("expected '}' but found end of file")
            try:
                items.append(self.block_item())
            except CompileError as e:
                self.record(e)
                self.skip_statement()
        end = self.next()
        return Block(start.pos, items, end.pos)

    def record(self, error):
        # An error at end of file passes through every open block; keep one copy.
        if not any(e.pos == error.pos and e.message == error.message for e in self.errors):
            self.errors.append(error)

    def skip_statement(self):
        depth = 0
        while self.tok.kind != 'eof':
            if self.at('{'):
                depth += 1
            elif self.at('}'):
                if depth == 0:
                    return
                depth -= 1
                if depth == 0:
                    self.next()
                    return
            elif self.at(';') and depth == 0:
                self.next()
                return
            self.next()

    def block_item(self):
        if self.at('int'):
            return self.local_decl()
        return self.statement()

    def local_decl(self):
        self.expect('int')
        self.no_pointer()
        name = self.tok
        if name.kind != 'ident':
            self.fail(f'expected a variable name but found {describe(name)}')
        self.next()
        init = None
        if self.at('='):
            self.next()
            init = self.expr()
        self.expect(';')
        return VarDecl(name.pos, name.text, init)

    def statement(self):
        tok = self.tok
        if self.at('{'):
            return self.block()
        if self.at('if'):
            self.next()
            cond = self.paren_expr()
            then = self.statement()
            otherwise = None
            if self.at('else'):
                self.next()
                otherwise = self.statement()
            return If(tok.pos, cond, then, otherwise)
        if self.at('while'):
            self.next()
            cond = self.paren_expr()
            return While(tok.pos, cond, self.statement())
        if self.at('for'):
            return self.for_stmt()
        if self.at('break') or self.at('continue'):
            self.next()
            self.expect(';')
            return Break(tok.pos) if tok.text == 'break' else Continue(tok.pos)
        if self.at('return'):
            self.next()
            value = None if self.at(';') else self.expr()
            self.expect(';')
            return Return(tok.pos, value)
        if self.at('int'):
            self.fail('a declaration is not allowed here; put it inside { } (CM-SYN-004)')
        if self.at(';'):
            self.next()
            return ExprStmt(tok.pos, None)
        expr = self.expr()
        self.expect(';')
        return ExprStmt(tok.pos, expr)

    def paren_expr(self):
        self.expect('(')
        expr = self.expr()
        self.expect(')')
        return expr

    def for_stmt(self):
        start = self.next()
        self.expect('(')
        if self.at('int'):
            init = self.local_decl()
        elif self.at(';'):
            self.next()
            init = None
        else:
            init = ExprStmt(self.tok.pos, self.expr())
            self.expect(';')
        cond = None if self.at(';') else self.expr()
        self.expect(';')
        step = None if self.at(')') else self.expr()
        self.expect(')')
        return For(start.pos, init, cond, step, self.statement())

    # ---- expressions ----

    def expr(self):
        left = self.binary(0)
        if self.at('='):
            op = self.next()
            return Assign(op.pos, left, self.expr())     # right associative
        return left

    def binary(self, level):
        if level == len(BINARY_LEVELS):
            return self.unary()
        left = self.binary(level + 1)
        while self.tok.kind == 'op' and self.tok.text in BINARY_LEVELS[level]:
            op = self.next()
            left = Binary(op.pos, op.text, left, self.binary(level + 1))
        return left

    def unary(self):
        if self.tok.kind == 'op' and self.tok.text in ('+', '-', '!'):
            op = self.next()
            return Unary(op.pos, op.text, self.unary())
        return self.primary()

    def primary(self):
        tok = self.tok
        if tok.kind == 'number':
            self.next()
            return Num(tok.pos, int(tok.text))
        if tok.kind == 'ident':
            self.next()
            if not self.at('('):
                return Name(tok.pos, tok.text)
            self.next()
            args = []
            if not self.at(')'):
                args.append(self.expr())
                while self.at(','):
                    self.next()
                    args.append(self.expr())
            self.expect(')')
            return Call(tok.pos, tok.text, args)
        if self.at('('):
            return self.paren_expr()
        self.fail(f'expected an expression but found {describe(tok)}')


def parse(tokens):
    parser = Parser(tokens)
    program = parser.program()
    if parser.errors:
        raise Failed(parser.errors)
    return program
