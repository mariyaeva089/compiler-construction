"""The student IR: three-address code with labels and jumps (SRS section 9).

Instructions are tuples:

    ('copy', dst, src)            dst = src
    ('bin', dst, op, a, b)        dst = a op b     (comparisons give 0 or 1)
    ('neg', dst, a)               dst = -a
    ('not', dst, a)               dst = !a         (1 if a is 0, otherwise 0)
    ('call', dst, name, args)     dst = call name(args...), dst is None for void
    ('label', L)                  L:
    ('jump', L)                   goto L
    ('branch', a, L1, L2)         if a goto L1 else L2   (a != 0 means true)
    ('ret', a)                    return a, a is None in void functions

Operands are int constants, temporaries (t1, t2, ...) or variables.
Variable names always carry a number (x.1, x.2, ...) so shadowed variables
stay separate and can never clash with a temporary.

&& and || become jumps, so the right side is only evaluated when needed.
"""

from dataclasses import dataclass, field

from .ast_nodes import (Assign, Binary, Block, Break, Call, Continue, ExprStmt, For,
                        If, Name, Num, Return, Unary, VarDecl, While)


@dataclass
class IRFunction:
    name: str
    ret: str
    params: list
    locals: list = field(default_factory=list)
    code: list = field(default_factory=list)


class FunctionGen:
    def __init__(self, func):
        self.func = func
        self.fn = IRFunction(func.name, func.ret, [p.sym.ir_name for p in func.params])
        self.temps = 0
        self.labels = 0
        self.loops = []     # (continue label, break label) for each enclosing loop

    def run(self):
        for item in self.func.body.items:
            self.stmt(item)
        return self.fn

    def emit(self, *ins):
        code = self.fn.code
        if ins[0] == 'jump' and code and code[-1][0] in ('jump', 'ret'):
            return      # unreachable, e.g. the jump past an else after a return
        code.append(ins)

    def temp(self):
        self.temps += 1
        return f't{self.temps}'

    def label(self):
        self.labels += 1
        return f'L{self.labels}'

    def stmt(self, s):
        match s:
            case Block():
                for item in s.items:
                    self.stmt(item)
            case VarDecl():
                self.fn.locals.append(s.sym.ir_name)
                if s.init is not None:
                    self.emit('copy', s.sym.ir_name, self.expr(s.init))
            case ExprStmt():
                if s.expr is not None:
                    self.expr(s.expr)
            case If():
                then = self.label()
                otherwise = self.label() if s.otherwise is not None else None
                end = self.label()
                self.cond(s.cond, then, otherwise or end)
                self.emit('label', then)
                self.stmt(s.then)
                self.emit('jump', end)
                if otherwise:
                    self.emit('label', otherwise)
                    self.stmt(s.otherwise)
                    self.emit('jump', end)
                self.emit('label', end)
            case While():
                top, body, end = self.label(), self.label(), self.label()
                self.emit('label', top)
                self.cond(s.cond, body, end)
                self.emit('label', body)
                self.loop_body(s.body, top, end)
                self.emit('jump', top)
                self.emit('label', end)
            case For():
                if s.init is not None:
                    self.stmt(s.init)
                top, body, step, end = self.label(), self.label(), self.label(), self.label()
                self.emit('label', top)
                if s.cond is not None:          # a missing condition means true
                    self.cond(s.cond, body, end)
                self.emit('label', body)
                self.loop_body(s.body, step, end)
                self.emit('label', step)
                if s.step is not None:
                    self.expr(s.step)
                self.emit('jump', top)
                self.emit('label', end)
            case Break():
                self.emit('jump', self.loops[-1][1])
            case Continue():
                self.emit('jump', self.loops[-1][0])
            case Return():
                self.emit('ret', None if s.value is None else self.expr(s.value))

    def loop_body(self, body, continue_label, break_label):
        self.loops.append((continue_label, break_label))
        self.stmt(body)
        self.loops.pop()

    def expr(self, e):
        """Emit code for e and return the operand holding its value."""
        match e:
            case Num():
                return e.value
            case Name():
                # Copy into a temporary now, so a later assignment in the same
                # expression cannot change a value that was already read (CM-EXP-006).
                t = self.temp()
                self.emit('copy', t, e.sym.ir_name)
                return t
            case Unary(op='+'):
                return self.expr(e.operand)
            case Unary():
                a = self.expr(e.operand)
                t = self.temp()
                self.emit('neg' if e.op == '-' else 'not', t, a)
                return t
            case Binary(op='&&' | '||'):
                return self.bool_value(e)
            case Binary():
                a = self.expr(e.left)
                b = self.expr(e.right)
                t = self.temp()
                self.emit('bin', t, e.op, a, b)
                return t
            case Assign():
                v = self.expr(e.value)
                self.emit('copy', e.target.sym.ir_name, v)
                return v
            case Call():
                args = [self.expr(a) for a in e.args]
                t = self.temp() if e.type == 'int' else None
                self.emit('call', t, e.name, args)
                return t

    def bool_value(self, e):
        """&& or || used as a value: jump to code that stores 1 or 0."""
        t = self.temp()
        yes, no, end = self.label(), self.label(), self.label()
        self.cond(e, yes, no)
        self.emit('label', yes)
        self.emit('copy', t, 1)
        self.emit('jump', end)
        self.emit('label', no)
        self.emit('copy', t, 0)
        self.emit('jump', end)
        self.emit('label', end)
        return t

    def cond(self, e, yes, no):
        """Jump to yes if e is true (non-zero), otherwise to no."""
        match e:
            case Binary(op='&&'):
                mid = self.label()
                self.cond(e.left, mid, no)
                self.emit('label', mid)
                self.cond(e.right, yes, no)
            case Binary(op='||'):
                mid = self.label()
                self.cond(e.left, yes, mid)
                self.emit('label', mid)
                self.cond(e.right, yes, no)
            case Unary(op='!'):
                self.cond(e.operand, no, yes)
            case _:
                self.emit('branch', self.expr(e), yes, no)


def generate(program):
    return [FunctionGen(f).run() for f in program.functions if f.body is not None]


def defined_name(ins):
    """The operand an instruction writes to, or None."""
    if ins[0] in ('copy', 'bin', 'neg', 'not', 'call'):
        return ins[1]
    return None


def format_instr(ins):
    match ins:
        case ('label', name):
            return f'{name}:'
        case ('copy', dst, src):
            return f'    {dst} = {src}'
        case ('bin', dst, op, a, b):
            return f'    {dst} = {a} {op} {b}'
        case ('neg', dst, a):
            return f'    {dst} = -{a}'
        case ('not', dst, a):
            return f'    {dst} = !{a}'
        case ('call', dst, name, args):
            call = f"call {name}({', '.join(map(str, args))})"
            return f'    {dst} = {call}' if dst else f'    {call}'
        case ('jump', target):
            return f'    goto {target}'
        case ('branch', a, yes, no):
            return f'    if {a} goto {yes} else {no}'
        case ('ret', a):
            return '    return' if a is None else f'    return {a}'


def format_ir(functions):
    lines = []
    for f in functions:
        lines.append(f"function {f.ret} {f.name}({', '.join(f.params) or 'void'})")
        if f.locals:
            lines.append(f"    locals {', '.join(f.locals)}")
        lines += [format_instr(ins) for ins in f.code]
        lines += ['end', '']
    return '\n'.join(lines).rstrip('\n')
