"""Command-line driver for cminorcc (SRS section 11)."""

import os
import re
import shlex
import subprocess
import sys
import tempfile

from . import VERSION, ir, lexer, llvm, parser, sema
from .ast_nodes import format_ast
from .errors import CompileError, Failed

MAX_SOURCE_BYTES = 1024 * 1024
MAX_REPORTED = 20
LLC_FLAGS = ['-O0', '-mtriple=x86_64-pc-linux-gnu', '-filetype=asm']
STAGE_OPTIONS = ('--check', '--dump-tokens', '--dump-ast', '--dump-symbols',
                 '--dump-ir', '--emit-backend-ir')

USAGE = """\
usage: cminorcc [options] FILE.cm

  cminorcc FILE.cm [-o OUT.s]     compile to x86-64 assembly (default: FILE.s)
  --check                         stop after semantic analysis
  --dump-tokens                   print the tokens
  --dump-ast                      print the syntax tree
  --dump-symbols                  print scopes, symbols and name resolution
  --dump-ir                       print the student IR
  --emit-backend-ir [-o OUT.ll]   print or write the generated LLVM IR
  --backend=llvm                  choose the backend (llvm is the only one)
  --capabilities                  show what this compiler supports
  --version, --help

exit status: 0 success, 1 compile or tool error, 2 bad command line
The llc program can be overridden with the CMINOR_LLC environment variable.
"""


class CommandError(Exception):
    pass


def llc_path():
    return os.environ.get('CMINOR_LLC', 'llc')


def parse_args(argv):
    opts = {'input': None, 'output': None, 'stage': None, 'info': None}
    args = iter(argv)
    for arg in args:
        if arg in ('--help', '--version', '--capabilities'):
            opts['info'] = arg
        elif arg in STAGE_OPTIONS:
            if opts['stage']:
                raise CommandError(f"{opts['stage']} and {arg} cannot be used together")
            opts['stage'] = arg
        elif arg == '-o':
            opts['output'] = next(args, None)
            if opts['output'] is None:
                raise CommandError("'-o' needs a file name")
        elif arg.startswith('--backend='):
            backend = arg.split('=', 1)[1]
            if backend != 'llvm':
                raise CommandError(f"backend '{backend}' is not supported (only llvm is)")
        elif arg.startswith('-'):
            raise CommandError(f"unknown option '{arg}'")
        elif opts['input']:
            raise CommandError('only one input file is allowed')
        else:
            opts['input'] = arg

    if opts['info']:
        return opts
    if not opts['input']:
        raise CommandError('no input file')
    if not opts['input'].endswith(('.cm', '.c')):
        raise CommandError('the input file must end in .cm or .c')
    if opts['output'] and opts['stage'] not in (None, '--emit-backend-ir'):
        raise CommandError(f"'-o' cannot be used with {opts['stage']}")
    if opts['output'] and os.path.abspath(opts['output']) == os.path.abspath(opts['input']):
        raise CommandError('the output file would overwrite the input file')
    return opts


def main(argv):
    sys.setrecursionlimit(10000)
    try:
        opts = parse_args(argv)
    except CommandError as e:
        print(f'cminorcc: error[COMMAND_ERROR]: {e}', file=sys.stderr)
        print("run 'cminorcc --help' for usage", file=sys.stderr)
        return 2

    if opts['info'] == '--help':
        print(USAGE, end='')
        return 0
    if opts['info'] == '--version':
        print(f'cminorcc {VERSION}')
        return 0
    if opts['info'] == '--capabilities':
        print(capabilities())
        return 0

    path = opts['input']
    try:
        compile_file(path, opts['stage'], opts['output'])
    except Failed as e:
        report(path, e.errors)
        return 1
    except CompileError as e:
        report(path, [e])
        return 1
    except RecursionError:
        report(path, [CompileError('LIMIT_ERROR', 'the program is nested too deeply for this compiler')])
        return 1
    except Exception as e:      # a bug in the compiler: still fail cleanly
        report(path, [CompileError('INTERNAL_ERROR', f'internal compiler error: {type(e).__name__}: {e}')])
        return 1
    return 0


def report(path, errors):
    for e in errors[:MAX_REPORTED]:
        where = f'{path}:{e.pos[0]}:{e.pos[1]}' if e.pos else path
        print(f'{where}: error[{e.category}]: {e.message}', file=sys.stderr)
    if len(errors) > MAX_REPORTED:
        print(f'{path}: too many errors, only the first {MAX_REPORTED} are shown', file=sys.stderr)


def compile_file(path, stage, output):
    try:
        with open(path, 'rb') as f:
            data = f.read(MAX_SOURCE_BYTES + 1)
    except OSError as e:
        raise CompileError('IO_ERROR', f'cannot read {path}: {e.strerror}')
    if len(data) > MAX_SOURCE_BYTES:
        raise CompileError('LIMIT_ERROR', f'the source file is larger than {MAX_SOURCE_BYTES} bytes')

    # latin-1 turns every byte into exactly one character, so non-ASCII bytes
    # reach the lexer and are reported there with a proper location.
    tokens = lexer.tokenize(data.decode('latin-1'))
    if stage == '--dump-tokens':
        print(lexer.format_tokens(tokens))
        return

    program = parser.parse(tokens)
    if stage == '--dump-ast':
        print(format_ast(program))
        return

    checker = sema.analyze(program)
    if stage == '--dump-symbols':
        print(sema.format_symbols(checker))
        return
    if stage == '--check':
        return

    functions = ir.generate(program)
    if stage == '--dump-ir':
        print(ir.format_ir(functions))
        return

    module = llvm.emit_module(functions, os.path.basename(path))
    if stage == '--emit-backend-ir':
        if output:
            write_file(output, module)
        else:
            sys.stdout.write(module)
        return

    assemble(module, output or os.path.splitext(path)[0] + '.s')


# ---- output files ----
# New output is written to a temporary file in the same directory and renamed
# over the target only when everything worked, so a failed run never leaves a
# half-written file or destroys the previous one (CM-CG-007).

def temp_next_to(path):
    folder = os.path.dirname(os.path.abspath(path))
    try:
        fd, tmp = tempfile.mkstemp(dir=folder, prefix='.cminorcc-')
    except OSError as e:
        raise CompileError('IO_ERROR', f'cannot write to {folder}: {e.strerror}')
    os.close(fd)
    return tmp


def move_into_place(tmp, path):
    try:
        os.replace(tmp, path)
    except OSError as e:
        raise CompileError('IO_ERROR', f'cannot write {path}: {e.strerror}')


def write_file(path, text):
    tmp = temp_next_to(path)
    try:
        with open(tmp, 'w') as f:
            f.write(text)
        move_into_place(tmp, path)
    except OSError as e:
        raise CompileError('IO_ERROR', f'cannot write {path}: {e.strerror}')
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)


def assemble(module, out_path):
    tmp_s = temp_next_to(out_path)
    try:
        with tempfile.TemporaryDirectory(prefix='cminorcc-') as work:
            ll_path = os.path.join(work, 'module.ll')
            with open(ll_path, 'w') as f:
                f.write(module)
            run_tool([llc_path(), *LLC_FLAGS, ll_path, '-o', tmp_s])
        move_into_place(tmp_s, out_path)
    finally:
        if os.path.exists(tmp_s):
            os.remove(tmp_s)


def run_tool(cmd):
    # Arguments are passed as a list, never through a shell (CM-NFR-005).
    try:
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
    except OSError as e:
        raise CompileError('BACKEND_ERROR', f'cannot run {shlex.join(cmd)}: {e.strerror}')
    except subprocess.TimeoutExpired:
        raise CompileError('BACKEND_ERROR', f'{shlex.join(cmd)} timed out')
    if result.returncode != 0:
        detail = result.stderr.strip()
        raise CompileError('BACKEND_ERROR', f'{shlex.join(cmd)} failed with exit status '
                                            f'{result.returncode}' + (f'\n{detail}' if detail else ''))


def llc_version():
    try:
        out = subprocess.run([llc_path(), '--version'], capture_output=True, text=True, timeout=10).stdout
    except (OSError, subprocess.TimeoutExpired):
        return f'not found ({llc_path()})'
    m = re.search(r'LLVM version (\S+)', out)
    return m.group(1) if m else 'unknown'


def capabilities():
    return f"""\
cminorcc {VERSION}
language:       C Minor, compulsory profile of SRS 1.0 (not ISO C23)
target:         x86_64-pc-linux-gnu, System V AMD64 ABI, ELF
backend:        llvm (the only backend), installed llc version {llc_version()}
llc flags:      {' '.join(LLC_FLAGS)}
source files:   exactly one .cm or .c file; ASCII; LF or CRLF line endings
preprocessing:  disabled; directives and backslash line splicing are rejected
types:          int (signed 32-bit); void only as a return type or as (void)
limits:
  source size       {MAX_SOURCE_BYTES} bytes
  bracket nesting   {lexer.MAX_NESTING} levels of ( ) and {{ }} together
  parameters        6 per function
  other             no fixed limit on functions, locals, tokens or line
                    length; extremely deep expressions give LIMIT_ERROR
  errors shown      the first {MAX_REPORTED}
optional extensions: none
not supported:  char, bool, unsigned, float/double, pointers, arrays, structs,
                global variables, strings and character literals, ++ --,
                compound assignment, bitwise and shift operators, ?:, casts,
                the comma operator, do-while, switch, goto, labels, variadic
                functions, function pointers, external library calls"""
