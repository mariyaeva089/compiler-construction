# cminorcc: a C Minor compiler

Compiler for the C Minor language defined in `C_Minor_Compiler_SRS_v1_0.pdf`.
It turns one `.cm` (or `.c`) file into x86-64 assembly for Linux.

Author: Mariya Islam Eva (one-person project).

```
source -> lexer -> parser (AST) -> semantic checks -> student IR -> LLVM IR -> llc -> .s
```

The lexer, parser, semantic analysis, IR and the lowering to LLVM IR are
implemented in this project in Python (standard library only), with no
parser generator or compiler library. LLVM `llc` turns the LLVM IR into
assembly, and gcc assembles and links it. gcc never sees C Minor source.

## Requirements

- Linux x86-64
- Python 3.11 or newer
- LLVM `llc` 23.1.3, the SRS reference release (see "Backend version" below)
- gcc, GNU binutils and the C library startup files, for assembling and
  linking only

On Ubuntu: `sudo apt install python3 gcc libc6-dev make`, then install `llc`
as shown under "Backend version".

## Usage

```
./cminorcc prog.cm                 # writes prog.s
./cminorcc prog.cm -o out.s
gcc -c out.s -o out.o
gcc -no-pie out.o -o prog
./prog; echo $?
```

Other options: `--check`, `--dump-tokens`, `--dump-ast`, `--dump-symbols`,
`--dump-ir`, `--emit-backend-ir [-o file.ll]`, `--backend=llvm`,
`--capabilities`, `--help`, `--version`. Only one stage option can be given
at a time.

Exit status: 0 success, 1 compile or tool error, 2 bad command line.
Errors go to stderr in the form

```
prog.cm:3:13: error[UNSUPPORTED_FEATURE]: hexadecimal literal '0x10' is not supported; ...
```

Set `CMINOR_LLC=/path/to/llc` to use a specific llc.

## Make targets

| target       | what it does |
|--------------|--------------|
| `make tools` | prints the versions of python, llc, gcc and as |
| `make test`  | runs `tests/run_tests.py` |
| `make fuzz`  | runs `tests/fuzz.py` (150 malformed inputs, 5 s timeout each) |
| `make trace` | writes every stage for one program to `build/trace/` |
| `make evidence` | regenerates `docs/evidence/` (trace, test log, diagnostics) |
| `make clean` | removes `build/` |

## Documentation

- `docs/user_guide.md`: options, exit codes, diagnostics, the accepted language, limits
- `docs/developer_report.md`: how each stage works, with code pointers
- `docs/traceability.md`: every compulsory requirement and the test that covers it
- `docs/evidence/`: generated trace, test log and diagnostics
- `docs/disclosure.md`: tools, copied material and AI assistance (EXT-009)

## Layout

```
cminorcc            wrapper script (runs python3 -m cminor)
cminor/lexer.py     tokens, comments, directive/splicing/literal checks
cminor/parser.py    recursive-descent parser for Appendix A
cminor/ast_nodes.py AST classes and --dump-ast
cminor/sema.py      scopes, symbol table, type/call/return/loop checks
cminor/ir.py        student IR (three-address code) and --dump-ir
cminor/llvm.py      student IR -> LLVM IR
cminor/driver.py    command line, diagnostics, calling llc, output files
tests/pos/          programs that must compile, run and exit 0
tests/neg/          programs that must fail; line 1 says which error and where
tests/run_tests.py  test runner (also generates the section 12 limit tests)
tests/fuzz.py       robustness test with mutated programs
```

## Decisions the SRS leaves open

- A function's parameters and the outermost block of its body are one scope,
  as in C, so `int f(int a) { int a; ... }` is a NAME_ERROR.
- A local variable may have the same name as a function; inside that block
  the name means the variable.
- In `int x = <init>;` the new `x` is already in scope inside `<init>`, as in C.
- Unsupported C features that are recognisable (other C keywords, `++`, `[`,
  `?`, hex/octal/float literals, strings, globals, pointers) are reported as
  UNSUPPORTED_FEATURE rather than as a plain syntax error.

## Backend version

The backend is LLVM `llc` 23.1.3, the reference release named in the SRS
(EXT-004), taken from the official LLVM release
(https://github.com/llvm/llvm-project/releases/tag/llvmorg-23.1.3). Only
`llc` is needed from the archive; it is statically linked against LLVM.

```
curl -LO https://github.com/llvm/llvm-project/releases/download/llvmorg-23.1.3/LLVM-23.1.3-Linux-X64.tar.xz
sha256sum LLVM-23.1.3-Linux-X64.tar.xz
# ca9fe385a5d9e2d88132dc0e23a00e9f87f38fa75f67207b5e457d208e71d013
sudo mkdir -p /opt/llvm-23.1.3
sudo tar -xJf LLVM-23.1.3-Linux-X64.tar.xz -C /opt/llvm-23.1.3 --strip-components=1 \
    --no-same-owner --wildcards '*/bin/llc'
sudo ln -s /opt/llvm-23.1.3/bin/llc /usr/local/bin/llc
```

Tested on Ubuntu 26.04.1 (WSL2) with LLVM llc 23.1.3, Python 3.14.4,
gcc 15.2.0 and GNU as 2.46: `make test` passes all 114 tests and `make fuzz`
reports no failures.
