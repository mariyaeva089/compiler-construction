"""Lowering from the student IR to textual LLVM IR (SRS section 10).

Variables (and the few temporaries that are assigned on more than one path,
i.e. the results of && and ||) get a stack slot: alloca at the start of the
function, then load/store. Every other temporary is assigned exactly once, so
it maps directly to an LLVM value %tN. llc does register allocation and the
rest of the machine-level work.
"""

from collections import Counter

from .ir import defined_name

ARITH = {'+': 'add', '-': 'sub', '*': 'mul', '/': 'sdiv', '%': 'srem'}
COMPARE = {'<': 'slt', '<=': 'sle', '>': 'sgt', '>=': 'sge', '==': 'eq', '!=': 'ne'}


class FunctionLowering:
    def __init__(self, fn):
        self.fn = fn
        self.lines = []
        self.regs = 0
        self.dead_blocks = 0
        self.terminated = False     # the current block already ends in br/ret

        defs = Counter(defined_name(ins) for ins in fn.code)
        multi = [t for t, n in defs.items() if t and n > 1 and t not in fn.locals and t not in fn.params]
        self.slots = fn.params + fn.locals + multi
        self.in_memory = set(self.slots)

    def run(self):
        fn = self.fn
        ret = 'i32' if fn.ret == 'int' else 'void'
        # Only main is exported; the other functions can't clash with libc names.
        linkage = '' if fn.name == 'main' else 'internal '
        params = ', '.join(f'i32 %{p}' for p in fn.params)
        # With an explicit alignment llc 23 writes .p2align, which GNU as
        # accepts, instead of its newer .prefalign directive, which it rejects.
        self.lines.append(f'define {linkage}{ret} @{fn.name}({params}) align 16 {{')
        self.lines.append('entry:')
        for name in self.slots:
            self.put(f'%{name}.addr = alloca i32')
        for p in fn.params:
            self.put(f'store i32 %{p}, ptr %{p}.addr')
        for ins in fn.code:
            self.lower(ins)
        if not self.terminated:
            # sema guarantees int functions end in a return, so only void
            # functions can fall off the end.
            self.put('ret void' if fn.ret == 'void' else 'unreachable')
        self.lines.append('}')
        return self.lines

    def put(self, text):
        if self.terminated:
            # Code after a return or goto can never run, but LLVM still needs
            # it to be in a block of its own.
            self.dead_blocks += 1
            self.lines.append(f'dead{self.dead_blocks}:')
            self.terminated = False
        self.lines.append('  ' + text)

    def reg(self):
        self.regs += 1
        return f'%r{self.regs}'

    def val(self, x):
        if isinstance(x, int):
            return str(x)
        if x in self.in_memory:
            r = self.reg()
            self.put(f'{r} = load i32, ptr %{x}.addr')
            return r
        return f'%{x}'

    def define(self, dst, rhs):
        if dst in self.in_memory:
            r = self.reg()
            self.put(f'{r} = {rhs}')
            self.put(f'store i32 {r}, ptr %{dst}.addr')
        else:
            self.put(f'%{dst} = {rhs}')

    def bool_to_int(self, dst, i1):
        # Comparisons give an i1; C Minor values are i32 0 or 1 (CM-CG-003).
        self.define(dst, f'zext i1 {i1} to i32')

    def lower(self, ins):
        match ins:
            case ('label', name):
                if not self.terminated:
                    self.put(f'br label %{name}')
                self.lines.append(f'{name}:')
                self.terminated = False
            case ('copy', dst, src):
                if dst in self.in_memory:
                    self.put(f'store i32 {self.val(src)}, ptr %{dst}.addr')
                elif src in self.in_memory:
                    self.put(f'%{dst} = load i32, ptr %{src}.addr')
                else:
                    self.put(f'%{dst} = add i32 {self.val(src)}, 0')
            case ('bin', dst, op, a, b):
                a, b = self.val(a), self.val(b)
                if op in ARITH:
                    self.define(dst, f'{ARITH[op]} i32 {a}, {b}')
                else:
                    c = self.reg()
                    self.put(f'{c} = icmp {COMPARE[op]} i32 {a}, {b}')
                    self.bool_to_int(dst, c)
            case ('neg', dst, a):
                self.define(dst, f'sub i32 0, {self.val(a)}')
            case ('not', dst, a):
                c = self.reg()
                self.put(f'{c} = icmp eq i32 {self.val(a)}, 0')
                self.bool_to_int(dst, c)
            case ('call', dst, name, args):
                arg_text = ', '.join(f'i32 {self.val(a)}' for a in args)
                if dst is None:
                    self.put(f'call void @{name}({arg_text})')
                else:
                    self.define(dst, f'call i32 @{name}({arg_text})')
            case ('jump', target):
                self.put(f'br label %{target}')
                self.terminated = True
            case ('branch', a, yes, no):
                c = self.reg()
                self.put(f'{c} = icmp ne i32 {self.val(a)}, 0')
                self.put(f'br i1 {c}, label %{yes}, label %{no}')
                self.terminated = True
            case ('ret', a):
                self.put('ret void' if a is None else f'ret i32 {self.val(a)}')
                self.terminated = True


def emit_module(functions, source_name='input.cm'):
    # Characters LLVM does not allow in a quoted string are left out of the name.
    name = ''.join(c for c in source_name if c.isprintable() and c not in '"\\')
    lines = ['; generated by cminorcc',
             f'source_filename = "{name}"',
             'target triple = "x86_64-pc-linux-gnu"', '']
    for fn in functions:
        lines += FunctionLowering(fn).run()
        lines.append('')
    return '\n'.join(lines)
