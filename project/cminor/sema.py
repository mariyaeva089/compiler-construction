"""Semantic analysis: scopes, name resolution and type checks (SRS sections 6-8).

Annotates the AST in place: every Name/Call gets .sym, every expression gets
.type ('int' or 'void') and .lvalue, and every variable gets a unique IR name.
"""

from dataclasses import dataclass, field

from .ast_nodes import (Assign, Binary, Block, Break, Call, Continue, ExprStmt, For,
                        If, Name, Num, Return, Unary, VarDecl, While)
from .errors import CompileError, Failed

MAX_PARAMS = 6


@dataclass
class Symbol:
    name: str
    kind: str               # 'function', 'param' or 'local'
    pos: tuple
    scope: int = 0
    ir_name: str = ''       # variables only, e.g. 'sum.2'
    ret: str = 'int'        # functions only
    nparams: int = 0
    def_pos: tuple = None   # functions only: where the body is


@dataclass
class Scope:
    id: int
    parent: object
    what: str
    names: dict = field(default_factory=dict)


def at(pos):
    return f'{pos[0]}:{pos[1]}'


class Checker:
    def __init__(self):
        self.errors = []
        self.scopes = []        # every scope ever opened, for --dump-symbols
        self.stack = []
        self.uses = []          # (pos, name, symbol) for --dump-symbols
        self.functions = self.push('file').names
        self.func = None
        self.loop_depth = 0
        self.name_count = {}

    def error(self, category, message, pos):
        self.errors.append(CompileError(category, message, pos))

    def push(self, what):
        parent = self.stack[-1].id if self.stack else None
        scope = Scope(len(self.scopes), parent, what)
        self.scopes.append(scope)
        self.stack.append(scope)
        return scope

    def pop(self):
        self.stack.pop()

    def lookup(self, name):
        for scope in reversed(self.stack):
            if name in scope.names:
                return scope.names[name]
        return None

    def declare_var(self, name, kind, pos):
        scope = self.stack[-1]
        if name in scope.names:
            self.error('NAME_ERROR', f"'{name}' is already declared in this scope "
                                     f"(at {at(scope.names[name].pos)})", pos)
        n = self.name_count.get(name, 0) + 1
        self.name_count[name] = n
        sym = Symbol(name, kind, pos, scope.id, f'{name}.{n}')
        scope.names.setdefault(name, sym)
        return sym

    # ---- functions ----

    def check_program(self, program):
        for f in program.functions:
            self.function(f)
        for sym in self.functions.values():
            if sym.def_pos is None:
                self.error('NAME_ERROR', f"function '{sym.name}' is declared but never defined", sym.pos)
        if 'main' not in self.functions:
            self.error('NAME_ERROR', "the program has no 'int main(void)' function", None)

    def function(self, f):
        if len(f.params) > MAX_PARAMS:
            self.error('UNSUPPORTED_FEATURE', f"'{f.name}' has {len(f.params)} parameters; "
                                              f"C Minor allows at most {MAX_PARAMS}", f.pos)
        if f.name == 'main' and (f.ret != 'int' or f.params):
            self.error('TYPE_ERROR', "main must be declared exactly as 'int main(void)'", f.pos)

        sym = self.functions.get(f.name)
        if sym is None:
            sym = Symbol(f.name, 'function', f.pos, ret=f.ret, nparams=len(f.params))
            self.functions[f.name] = sym
        elif sym.ret != f.ret or sym.nparams != len(f.params):
            self.error('TYPE_ERROR', f"'{f.name}' does not match its earlier declaration "
                                     f"at {at(sym.pos)}", f.pos)
        f.sym = sym
        if f.body is None:
            # Prototype parameter names are optional, but a name may not repeat.
            seen = {}
            for p in f.params:
                if p.name in seen:
                    self.error('NAME_ERROR', f"parameter '{p.name}' is already declared "
                                             f"(at {at(seen[p.name])})", p.pos)
                elif p.name:
                    seen[p.name] = p.pos
            return
        if sym.def_pos is not None:
            self.error('NAME_ERROR', f"function '{f.name}' is already defined at {at(sym.def_pos)}", f.pos)
            return
        sym.def_pos = f.pos

        self.func = f
        self.name_count = {}
        self.push(f'function {f.name}')
        for p in f.params:
            p.sym = self.declare_var(p.name, 'param', p.pos)
        # Parameters and the outermost block of the body share one scope, as in C.
        for item in f.body.items:
            self.stmt(item)
        self.pop()

        # CM-STM-006: an int function must end with an explicit return.
        if f.ret == 'int':
            last = f.body.items[-1] if f.body.items else None
            if not isinstance(last, Return):
                self.error('RETURN_ERROR', f"int function '{f.name}' must end with "
                                           "'return <expression>;'", f.body.end)

    # ---- statements ----

    def stmt(self, s):
        match s:
            case Block():
                self.push(f'block at {at(s.pos)}')
                for item in s.items:
                    self.stmt(item)
                self.pop()
            case VarDecl():
                s.sym = self.declare_var(s.name, 'local', s.pos)
                if s.init is not None:
                    self.value(s.init)
            case ExprStmt():
                if s.expr is not None:
                    self.expr(s.expr)       # a void call is fine as a statement
            case If():
                self.value(s.cond)
                self.stmt(s.then)
                if s.otherwise is not None:
                    self.stmt(s.otherwise)
            case While():
                self.value(s.cond)
                self.loop_body(s.body)
            case For():
                self.push(f'for at {at(s.pos)}')
                if s.init is not None:
                    self.stmt(s.init)
                if s.cond is not None:
                    self.value(s.cond)
                if s.step is not None:
                    self.expr(s.step)
                self.loop_body(s.body)
                self.pop()
            case Break() | Continue():
                if self.loop_depth == 0:
                    word = 'break' if isinstance(s, Break) else 'continue'
                    self.error('CONTROL_FLOW_ERROR', f"'{word}' is only allowed inside a loop", s.pos)
            case Return():
                f = self.func
                if f.ret == 'int' and s.value is None:
                    self.error('RETURN_ERROR', f"int function '{f.name}' must return a value", s.pos)
                elif f.ret == 'void' and s.value is not None:
                    self.error('RETURN_ERROR', f"void function '{f.name}' cannot return a value", s.pos)
                if s.value is not None:
                    self.value(s.value)

    def loop_body(self, body):
        self.loop_depth += 1
        self.stmt(body)
        self.loop_depth -= 1

    # ---- expressions ----

    def value(self, e):
        """Check an expression whose result is used, so it must be int."""
        if self.expr(e) == 'void':
            self.error('TYPE_ERROR', 'the result of a void function cannot be used as a value', e.pos)

    def expr(self, e):
        e.type = 'int'
        e.lvalue = False
        match e:
            case Num():
                pass
            case Name():
                e.sym = self.lookup(e.name)
                self.uses.append((e.pos, e.name, e.sym))
                if e.sym is None:
                    self.error('NAME_ERROR', f"'{e.name}' is not declared", e.pos)
                    e.lvalue = True     # already reported, don't add a second error
                elif e.sym.kind == 'function':
                    self.error('TYPE_ERROR', f"function '{e.name}' is used as a value; "
                                             "call it with ( )", e.pos)
                else:
                    e.lvalue = True
            case Unary():
                self.value(e.operand)
            case Binary():
                self.value(e.left)
                self.value(e.right)
            case Assign():
                self.assign_target(e.target)
                self.value(e.value)
            case Call():
                self.call(e)
        return e.type

    def assign_target(self, target):
        if isinstance(target, Name):
            sym = self.lookup(target.name)
            if sym is not None and sym.kind == 'function':
                self.error('TYPE_ERROR', f"cannot assign to function '{target.name}'", target.pos)
                return
        self.expr(target)
        if not target.lvalue:
            self.error('TYPE_ERROR', "the left side of '=' must be a variable", target.pos)

    def call(self, e):
        sym = e.sym = self.lookup(e.name)
        self.uses.append((e.pos, e.name, sym))
        if sym is None:
            self.error('NAME_ERROR', f"function '{e.name}' is called before it is declared", e.pos)
        elif sym.kind != 'function':
            self.error('CALL_ERROR', f"'{e.name}' is a variable, not a function", e.pos)
        else:
            e.type = sym.ret
            if len(e.args) != sym.nparams:
                self.error('CALL_ERROR', f"'{e.name}' takes {sym.nparams} argument(s) "
                                         f"but {len(e.args)} were given", e.pos)
        for arg in e.args:
            self.value(arg)


def analyze(program):
    checker = Checker()
    checker.check_program(program)
    if checker.errors:
        raise Failed(checker.errors)
    return checker


def signature(sym):
    params = ', '.join(['int'] * sym.nparams) or 'void'
    return f'{sym.ret} {sym.name}({params})'


def format_symbols(checker):
    lines = ['functions:']
    for sym in checker.functions.values():
        where = f'defined {at(sym.def_pos)}'
        if sym.pos != sym.def_pos:
            where = f'declared {at(sym.pos)}, ' + where
        lines.append(f'  {signature(sym):<32} {where}')

    lines += ['', 'scopes:']
    for scope in checker.scopes[1:]:
        lines.append(f'  #{scope.id} {scope.what} (parent #{scope.parent})')
        for sym in scope.names.values():
            lines.append(f'      {sym.kind:<6} {sym.name:<16} {at(sym.pos):<8} ir name {sym.ir_name}')

    lines += ['', 'uses:']
    for pos, name, sym in checker.uses:
        if sym.kind == 'function':
            target = f'function {signature(sym)}'
        else:
            target = f'{sym.kind} {sym.ir_name} (scope #{sym.scope}, declared {at(sym.pos)})'
        lines.append(f'  {at(pos):<8} {name:<16} -> {target}')
    return '\n'.join(lines)
