#!/usr/bin/env python3
"""C Minor test suite.

  tests/pos/*.cm   compiled with cminorcc, assembled and linked with gcc, then
                   run; the program must exit with status 0.
  tests/neg/*.cm   must fail with exit status 1. Each "// expect: CATEGORY L:C"
                   line at the top names a diagnostic that must be reported.
  limit tests      generated programs at the SRS section 12 minimums.
  driver tests     command line, exit codes, output files, determinism.

Usage: python3 tests/run_tests.py [-v]
"""

import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CC = str(ROOT / 'cminorcc')
TESTS = ROOT / 'tests'

results = []
verbose = '-v' in sys.argv


def record(name, error):
    results.append((name, error))
    if error or verbose:
        print(f"{'FAIL' if error else 'PASS'}  {name}" + (f'\n      {error}' if error else ''))


def run(cmd, timeout=30, **kw):
    return subprocess.run([str(c) for c in cmd], capture_output=True, text=True, timeout=timeout, **kw)


def build_and_run(src, work):
    """Compile src all the way to an executable and run it. Returns an error or None."""
    asm, obj, exe = work / 'prog.s', work / 'prog.o', work / 'prog'
    for cmd in ([CC, src, '-o', asm],
                ['gcc', '-c', asm, '-o', obj],
                ['gcc', '-no-pie', obj, '-o', exe]):
        r = run(cmd)
        if r.returncode != 0:
            return f'{os.path.basename(cmd[0])} failed: {r.stderr.strip()}'
    try:
        status = run([exe], timeout=5).returncode
    except subprocess.TimeoutExpired:
        return 'program timed out'
    return None if status == 0 else f'program exited with status {status}'


def check_negative(src, work):
    expected = re.findall(r'^// expect: (\w+)(?: (\d+):(\d+))?', src.read_text(), re.M)
    if not expected:
        return 'no "// expect:" line'
    out = work / 'prog.s'
    out.unlink(missing_ok=True)
    r = run([CC, src, '-o', out])
    if r.returncode != 1:
        return f'exit status {r.returncode}, expected 1'
    if out.exists():
        return 'an assembly file was written for a bad program'
    for category, line, col in expected:
        where = f':{line}:{col}: ' if line else ': '
        if f'{where}error[{category}]' not in r.stderr:
            return f'missing {category} at {line or "-"}:{col or "-"}; got:\n      {r.stderr.strip()}'
    return None


# ---- programs at the SRS section 12 minimum limits ----

def limit_programs():
    progs = {}

    funcs = [f'int f{i}(int a, int b, int c, int d, int e, int g) {{ return a + {i}; }}' for i in range(31)]
    calls = ' + '.join(f'f{i}(0, 0, 0, 0, 0, 0)' for i in range(31))
    progs['32 functions, 6 parameters'] = '\n'.join(funcs) + \
        f'\nint main(void) {{\n    if ({calls} != 465) return 1;\n    return 0;\n}}\n'

    decls = '\n'.join(f'    int v{i} = {i};' for i in range(1, 65))
    total = ' + '.join(f'v{i}' for i in range(1, 65))
    progs['64 locals in one block'] = \
        f'int main(void) {{\n{decls}\n    if ({total} != 2080) return 1;\n    return 0;\n}}\n'

    opens = ''.join('{ ' for _ in range(15))
    closes = ''.join('} ' for _ in range(15))
    nested = '(' * 16 + '1' + ' + 1)' * 16
    progs['16 nested blocks and expressions'] = \
        f'int main(void) {{ int x = 0; {opens}x = {nested}; {closes}if (x != 17) return 1; return 0; }}\n'

    body = '1' + ' + 1' * 508
    line = f'    int x = {body};'
    line += ' ' * (2048 - len(line))
    assert len(line) == 2048
    progs['2048-character line'] = f'int main(void) {{\n{line}\n    if (x != 509) return 1;\n    return 0;\n}}\n'

    stmts = '\n'.join(f'    x = x + 1; /* {"padding " * 3} */' for _ in range(700))
    src = f'int main(void) {{\n    int x = 0;\n{stmts}\n    if (x != 700) return 1;\n    return 0;\n}}\n'
    src += '// ' + 'p' * max(0, 32 * 1024 - len(src) - 4) + '\n'
    progs['32 KiB source, 4000+ tokens'] = src
    return progs


# ---- driver tests ----

def driver_tests(work):
    sample = TESTS / 'pos' / 'sum_of_factorials.cm'
    bad = TESTS / 'neg' / 'undeclared_variable.cm'
    tests = []

    def status(args, code, text=None, stream='stderr', env=None):
        def test():
            r = run([CC, *args], env=env)
            if r.returncode != code:
                return f'exit status {r.returncode}, expected {code}: {r.stderr.strip()}'
            if text and text not in getattr(r, stream):
                return f'{text!r} not in {stream}'
            return None
        return test

    no_llc = dict(os.environ, CMINOR_LLC=str(work / 'no-such-llc'))
    llc_cmd = f"{work / 'no-such-llc'} -O0 -mtriple=x86_64-pc-linux-gnu -filetype=asm"

    tests += [
        ('--help', status(['--help'], 0, 'usage', 'stdout')),
        ('--version', status(['--version'], 0, 'cminorcc', 'stdout')),
        ('--capabilities', status(['--capabilities'], 0, 'backend:', 'stdout')),
        ('no input file', status([], 2, 'COMMAND_ERROR')),
        ('two input files', status([sample, sample], 2, 'COMMAND_ERROR')),
        ('two stage options', status(['--dump-ast', '--dump-ir', sample], 2, 'COMMAND_ERROR')),
        ('--check with a dump', status(['--check', '--dump-tokens', sample], 2, 'COMMAND_ERROR')),
        ('unknown option', status(['--optimize', sample], 2, 'COMMAND_ERROR')),
        ('unsupported backend', status(['--backend=qbe', sample], 2, 'COMMAND_ERROR')),
        ('wrong file extension', status([TESTS / 'run_tests.py'], 2, 'COMMAND_ERROR')),
        ('missing input file', status([work / 'nope.cm'], 1, 'IO_ERROR')),
        ('--check on a good file', status(['--check', sample], 0)),
        ('--check on a bad file', status(['--check', bad], 1, 'NAME_ERROR')),
        ('--backend=llvm accepted', status(['--backend=llvm', '--check', sample], 0)),
        ('unwritable output directory', status([sample, '-o', work / 'no' / 'dir' / 'x.s'], 1, 'IO_ERROR')),
        ('missing llc shows the full command', status([sample, '-o', work / 'cmd.s'], 1, llc_cmd, env=no_llc)),
    ]

    def c_extension():
        c_file = work / 'prog.c'
        c_file.write_text(sample.read_text())
        return build_and_run(c_file, work)

    def default_output_name():
        copy = work / 'named.cm'
        copy.write_text(sample.read_text())
        r = run([CC, copy])
        return None if r.returncode == 0 and (work / 'named.s').exists() else 'named.s was not created'

    def dumps_are_deterministic():
        for opt in ('--dump-tokens', '--dump-ast', '--dump-symbols', '--dump-ir', '--emit-backend-ir'):
            first, second = run([CC, opt, sample]), run([CC, opt, sample])
            if first.returncode != 0 or first.stdout != second.stdout or not first.stdout:
                return f'{opt} output differs between runs or is empty'
        run([CC, sample, '-o', work / 'first.s'])
        run([CC, sample, '-o', work / 'second.s'])
        if (work / 'first.s').read_text() != (work / 'second.s').read_text():
            return 'assembly differs between runs'
        return None

    def dumps_write_no_assembly():
        copy = work / 'dumponly.cm'
        copy.write_text(sample.read_text())
        for opt in ('--dump-tokens', '--dump-ast', '--dump-symbols', '--dump-ir', '--emit-backend-ir', '--check'):
            run([CC, opt, copy])
        return 'a .s file was created by a dump option' if (work / 'dumponly.s').exists() else None

    def emit_backend_ir_to_file():
        out = work / 'out.ll'
        r = run([CC, '--emit-backend-ir', sample, '-o', out])
        if r.returncode != 0 or 'define i32 @main()' not in out.read_text():
            return 'LLVM IR was not written to the -o file'
        return None

    def backend_missing_keeps_old_output():
        out = work / 'keep.s'
        out.write_text('old contents\n')
        env = dict(os.environ, CMINOR_LLC=str(work / 'no-such-llc'))
        r = run([CC, sample, '-o', out], env=env)
        if r.returncode != 1 or 'BACKEND_ERROR' not in r.stderr:
            return f'expected BACKEND_ERROR, got {r.returncode}: {r.stderr.strip()}'
        if out.read_text() != 'old contents\n':
            return 'existing .s file was changed'
        if any(p.name.startswith('.cminorcc-') for p in work.iterdir()):
            return 'temporary file left behind'
        return None

    def failed_compile_keeps_old_output():
        out = work / 'keep2.s'
        out.write_text('old contents\n')
        r = run([CC, bad, '-o', out])
        return None if r.returncode == 1 and out.read_text() == 'old contents\n' else 'existing .s was changed'

    tests += [
        ('.c extension accepted', c_extension),
        ('default output is FILE.s', default_output_name),
        ('dumps are deterministic', dumps_are_deterministic),
        ('dump options write no .s', dumps_write_no_assembly),
        ('--emit-backend-ir -o FILE', emit_backend_ir_to_file),
        ('missing llc keeps old .s', backend_missing_keeps_old_output),
        ('failed compile keeps old .s', failed_compile_keeps_old_output),
    ]
    return tests


def main():
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        for src in sorted((TESTS / 'pos').glob('*.cm')):
            record(f'pos/{src.name}', build_and_run(src, work))
        for src in sorted((TESTS / 'neg').glob('*.cm')):
            record(f'neg/{src.name}', check_negative(src, work))
        for name, text in limit_programs().items():
            src = work / 'limit.cm'
            src.write_text(text)
            record(f'limit: {name}', build_and_run(src, work))
        for name, test in driver_tests(work):
            record(f'driver: {name}', test())

    failed = sum(1 for _, error in results if error)
    print(f'\n{len(results) - failed} passed, {failed} failed, {len(results)} total')
    return 1 if failed else 0


if __name__ == '__main__':
    sys.exit(main())
