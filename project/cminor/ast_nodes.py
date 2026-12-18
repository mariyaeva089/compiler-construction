"""AST node classes and the --dump-ast printer.

Every node has pos = (line, column) of the token it starts at; binary
operators and assignments use the position of the operator itself.
Semantic analysis later adds .sym, .type and .lvalue attributes.
"""

from dataclasses import dataclass


@dataclass
class Program:
    functions: list


@dataclass
class Param:
    pos: tuple
    name: str           # '' when a prototype leaves the name out


@dataclass
class Function:
    pos: tuple
    ret: str            # 'int' or 'void'
    name: str
    params: list
    body: object        # Block, or None for a prototype


@dataclass
class Block:
    pos: tuple
    items: list
    end: tuple          # position of the closing brace


@dataclass
class VarDecl:
    pos: tuple
    name: str
    init: object


@dataclass
class ExprStmt:
    pos: tuple
    expr: object        # None for the empty statement ';'


@dataclass
class If:
    pos: tuple
    cond: object
    then: object
    otherwise: object


@dataclass
class While:
    pos: tuple
    cond: object
    body: object


@dataclass
class For:
    pos: tuple
    init: object        # VarDecl, ExprStmt or None
    cond: object
    step: object
    body: object


@dataclass
class Break:
    pos: tuple


@dataclass
class Continue:
    pos: tuple


@dataclass
class Return:
    pos: tuple
    value: object


@dataclass
class Num:
    pos: tuple
    value: int


@dataclass
class Name:
    pos: tuple
    name: str


@dataclass
class Unary:
    pos: tuple
    op: str
    operand: object


@dataclass
class Binary:
    pos: tuple
    op: str
    left: object
    right: object


@dataclass
class Assign:
    pos: tuple
    target: object
    value: object


@dataclass
class Call:
    pos: tuple
    name: str
    args: list


def format_ast(program):
    lines = []

    def out(depth, text, pos):
        lines.append(f"{'  ' * depth}{text}  <{pos[0]}:{pos[1]}>")

    def stmt(s, depth, label=''):
        match s:
            case Block():
                out(depth, label + 'Block', s.pos)
                for item in s.items:
                    stmt(item, depth + 1)
            case VarDecl():
                out(depth, f'{label}VarDecl int {s.name}', s.pos)
                if s.init is not None:
                    expr(s.init, depth + 1, 'init: ')
            case ExprStmt() if s.expr is None:
                out(depth, label + 'EmptyStmt', s.pos)
            case ExprStmt():
                out(depth, label + 'ExprStmt', s.pos)
                expr(s.expr, depth + 1)
            case If():
                out(depth, label + 'If', s.pos)
                expr(s.cond, depth + 1, 'cond: ')
                stmt(s.then, depth + 1, 'then: ')
                if s.otherwise is not None:
                    stmt(s.otherwise, depth + 1, 'else: ')
            case While():
                out(depth, label + 'While', s.pos)
                expr(s.cond, depth + 1, 'cond: ')
                stmt(s.body, depth + 1, 'body: ')
            case For():
                out(depth, label + 'For', s.pos)
                if s.init is not None:
                    stmt(s.init, depth + 1, 'init: ')
                if s.cond is not None:
                    expr(s.cond, depth + 1, 'cond: ')
                if s.step is not None:
                    expr(s.step, depth + 1, 'step: ')
                stmt(s.body, depth + 1, 'body: ')
            case Break():
                out(depth, label + 'Break', s.pos)
            case Continue():
                out(depth, label + 'Continue', s.pos)
            case Return():
                out(depth, label + 'Return', s.pos)
                if s.value is not None:
                    expr(s.value, depth + 1)

    def expr(e, depth, label=''):
        match e:
            case Num():
                out(depth, f'{label}Num {e.value}', e.pos)
            case Name():
                out(depth, f'{label}Name {e.name}', e.pos)
            case Unary():
                out(depth, f'{label}Unary {e.op}', e.pos)
                expr(e.operand, depth + 1)
            case Binary():
                out(depth, f'{label}Binary {e.op}', e.pos)
                expr(e.left, depth + 1)
                expr(e.right, depth + 1)
            case Assign():
                out(depth, f'{label}Assign', e.pos)
                expr(e.target, depth + 1, 'target: ')
                expr(e.value, depth + 1, 'value: ')
            case Call():
                out(depth, f'{label}Call {e.name}', e.pos)
                for arg in e.args:
                    expr(arg, depth + 1, 'arg: ')

    for f in program.functions:
        params = ', '.join(f'int {p.name}'.strip() for p in f.params) or 'void'
        kind = 'FunctionDecl' if f.body is None else 'FunctionDef'
        out(0, f'{kind} {f.ret} {f.name}({params})', f.pos)
        if f.body is not None:
            stmt(f.body, 1)
    return '\n'.join(lines)
