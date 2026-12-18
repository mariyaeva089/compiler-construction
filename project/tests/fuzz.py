#!/usr/bin/env python3
"""Robustness test (CM-NFR-003): feed cminorcc mutated and malformed programs.

Every input must finish within 5 seconds with either exit 0 (still a valid
program) or exit 1 with a proper "error[CATEGORY]" diagnostic. A timeout, a
crash, an internal error or any other exit status is a failure. The seed is
fixed so runs are reproducible; failing inputs are saved in tests/fuzz_failures.

Usage: python3 tests/fuzz.py [count]
"""

import random
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CC = str(ROOT / 'cminorcc')
SEEDS = sorted((ROOT / 'tests' / 'pos').glob('*.cm'))

PIECES = ['(', ')', '{', '}', ';', ',', '=', '==', '+', '-', '*', '/', '%', '!', '&&',
          '||', '<', '>=', 'int', 'void', 'if', 'else', 'while', 'for', 'return',
          'break', 'continue', 'main', 'x', '0', '2147483647', '2147483648', '0x1F',
          '007', '1.5', '"s"', "'c'", '#', '%:', '\\\n', '/*', '*/', '//', '@', '$',
          '++', '[', '?', '\t', '\n', '\r\n', '\x00', '\xff', 'float', 'goto']


def mutate(text, rng):
    for _ in range(rng.randint(1, 5)):
        i = rng.randrange(len(text) + 1)
        j = min(len(text), i + rng.randint(1, 20))
        choice = rng.randrange(5)
        if choice == 0:
            text = text[:i] + text[j:]                         # delete a span
        elif choice == 1:
            text = text[:i] + rng.choice(PIECES) + text[i:]    # insert a token
        elif choice == 2:
            text = text[:i] + text[i:j] * rng.randint(2, 4) + text[j:]   # repeat a span
        elif choice == 3:
            text = text[:i]                                    # cut the file short
        else:
            k = rng.randrange(len(text) + 1)                   # move a span
            span = text[i:j]
            rest = text[:i] + text[j:]
            text = rest[:k] + span + rest[k:]
    return text


def extreme_inputs():
    """Inputs aimed at resource limits rather than syntax."""
    return [
        '',
        'int main(void) { return ' + '(' * 300 + '1' + ')' * 300 + '; }',
        'int main(void) { return ' + '(' * 5000 + '1' + ')' * 5000 + '; }',
        'int main(void) ' + '{' * 300 + '}' * 300,
        'int main(void) { return ' + '- ' * 5000 + '1; }',
        'int main(void) { return 1' + ' + 1' * 60000 + '; }',
        'int main(void) { int x = 0; ' + 'x = x + 1; ' * 20000 + 'return x; }',
        'int main(void) { return ' + '9' * 5000 + '; }',
        '/*' * 1000,
        '}' * 1000 + '{' * 1000,
        'int main(void) { ' + 'if (1) ' * 2000 + 'return 0; return 0; }',
        'x' * 100000,
        '\xff' * 1000,
        '#' * 1000,
    ]


def check(source, work, n):
    path = work / f'case{n}.cm'
    path.write_bytes(source.encode('latin-1', errors='replace'))
    try:
        r = subprocess.run([CC, str(path), '-o', str(work / 'out.s')],
                           capture_output=True, text=True, timeout=5)
    except subprocess.TimeoutExpired:
        return 'timed out after 5 s'
    if r.returncode == 0:
        return None
    if r.returncode == 1 and 'error[' in r.stderr and 'INTERNAL_ERROR' not in r.stderr \
            and 'Traceback' not in r.stderr:
        return None
    return f'exit status {r.returncode}: {r.stderr.strip()[:300]}'


def main():
    count = int(sys.argv[1]) if len(sys.argv) > 1 else 150
    rng = random.Random(2026)
    cases = extreme_inputs()
    while len(cases) < count:
        seed = rng.choice(SEEDS).read_text(encoding='latin-1')
        cases.append(mutate(seed, rng))

    failures = []
    outcomes = {'accepted': 0, 'rejected': 0}
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        for n, source in enumerate(cases):
            error = check(source, work, n)
            if error:
                failures.append((n, source, error))
                print(f'FAIL case {n}: {error}')
            else:
                outcomes['accepted' if (work / 'out.s').exists() else 'rejected'] += 1
                (work / 'out.s').unlink(missing_ok=True)

    if failures:
        out_dir = ROOT / 'tests' / 'fuzz_failures'
        out_dir.mkdir(exist_ok=True)
        for n, source, _ in failures:
            (out_dir / f'case{n}.cm').write_bytes(source.encode('latin-1', errors='replace'))
    print(f"{len(cases)} inputs: {outcomes['rejected']} rejected with a diagnostic, "
          f"{outcomes['accepted']} still valid, {len(failures)} failures")
    return 1 if failures else 0


if __name__ == '__main__':
    sys.exit(main())
