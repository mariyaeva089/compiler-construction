# cminorcc User Guide

`cminorcc` compiles a program written in C Minor (SRS v1.0) into x86-64
assembly for Linux. You then assemble and link that assembly with gcc to get
an executable.

## 1. Reference environment

| Item            | Version used for testing |
|-----------------|--------------------------|
| OS / target     | Linux x86-64, System V AMD64 ABI, ELF (`x86_64-pc-linux-gnu`); tested on Ubuntu 26.04.1 under WSL2 |
| Python          | 3.14.4 (3.11 or newer is required) |
| Backend         | LLVM `llc` 23.1.3 (official LLVM release) |
| Assembler/linker| GNU as 2.46 (binutils), gcc 15.2.0 |
| Build/test      | GNU make 4.4.1, bash |

LLVM 23.1.3 is the reference release named in the SRS (EXT-004). The full
test suite passes with the versions above (`docs/evidence/test_results.txt`).
Run `make tools` to print the versions on your own machine.

Installing on Ubuntu:

```
sudo apt install python3 gcc libc6-dev make
```

`llc` 23.1.3 comes from the official LLVM release archive
`LLVM-23.1.3-Linux-X64.tar.xz`
(https://github.com/llvm/llvm-project/releases/tag/llvmorg-23.1.3). The
README ("Backend version") gives the commands to check its SHA-256, unpack
`llc` into `/opt/llvm-23.1.3` and link it as `/usr/local/bin/llc`.

Everything works offline once these are installed. There is nothing to
build: `cminorcc` is a Python program and only uses the standard library.

## 2. Compiling and running a program

```
./cminorcc prog.cm -o prog.s     # C Minor -> assembly
gcc -c prog.s -o prog.o          # assemble
gcc -no-pie prog.o -o prog       # link
./prog; echo "exit=$?"           # the result is the exit status of main
```

Without `-o` the output is written next to the input with the extension
changed to `.s` (`prog.cm` -> `prog.s`). Files ending in `.c` are accepted
too. They are still compiled as C Minor, never handed to gcc.

The only output of a C Minor program is the exit status of `main`. By
convention, test programs return 0 when they pass.

## 3. Command-line options

| Option | Effect |
|--------|--------|
| *(none)* | full compile to assembly (`-o OUT.s` or `FILE.s`) |
| `-o PATH` | output file for a full compile or for `--emit-backend-ir` |
| `--check` | lex, parse and check semantics only; prints nothing on success |
| `--dump-tokens` | print the token list (line:column, kind, text) |
| `--dump-ast` | print the syntax tree with source positions |
| `--dump-symbols` | print functions, scopes, symbols and what every name refers to |
| `--dump-ir` | print the student IR (three-address code) |
| `--emit-backend-ir` | print the LLVM IR, or write it to `-o PATH` |
| `--backend=llvm` | select the backend; `llvm` is the only one this compiler has |
| `--capabilities` | list the language, target, backend version, limits and exclusions |
| `--help`, `--version` | usage text and version |

Only one of `--check`, `--dump-*` and `--emit-backend-ir` can be used at a
time. The dump options write to stdout and never create a `.s` file.
`-o` cannot be combined with `--check` or a dump option.

The environment variable `CMINOR_LLC` selects a different `llc` executable,
for example `CMINOR_LLC=/opt/llvm-23.1.3/bin/llc`.

## 4. Exit status and diagnostics

| Exit status | Meaning |
|-------------|---------|
| 0 | the requested action succeeded |
| 1 | error in the source file, unsupported feature, file error, or backend error |
| 2 | invalid command line |

Diagnostics go to stderr, one per line:

```
FILE:LINE:COLUMN: error[CATEGORY]: explanation
```

Lines and columns start at 1, and a tab counts as one column. When an error
has no source location (a missing `main`, a backend failure), only the file
name is shown. At most 20 errors are printed per run. Nothing is written to
the output file when there is any error, and an existing output file is left
unchanged.

| Category | Reported for |
|----------|-------------|
| `LEXICAL_ERROR` | unknown characters, non-ASCII bytes, unterminated comments or literals, a stray `#` or `\` |
| `SYNTAX_ERROR` | input that does not match the grammar |
| `NAME_ERROR` | undeclared names, redeclarations, missing or duplicate function definitions, missing `main` |
| `TYPE_ERROR` | void results used as values, assigning to a function or non-variable, wrong `main` signature, prototype mismatch |
| `CALL_ERROR` | wrong number of arguments, calling a variable |
| `RETURN_ERROR` | wrong `return` form, `int` function without a final `return <expr>;` |
| `CONTROL_FLOW_ERROR` | `break` or `continue` outside a loop |
| `UNSUPPORTED_FEATURE` | C features outside C Minor: other C keywords, pointers, arrays, globals, `++`, `+=`, `?:`, `&`, `[`, hex/octal/float/suffixed literals, too-large literals, strings, more than 6 parameters |
| `UNSUPPORTED_PREPROCESSING_DIRECTIVE` | `#...` or `%:...` at the start of a line |
| `UNSUPPORTED_LINE_SPLICING` | backslash followed by a newline |
| `LIMIT_ERROR` | input beyond the limits in section 6 |
| `IO_ERROR` | input cannot be read or output cannot be written |
| `BACKEND_ERROR` | `llc` missing or failing; the message shows the command and its exit status |
| `COMMAND_ERROR` | invalid command line (exit status 2) |

`INTERNAL_ERROR` means a bug in the compiler itself. It still exits with 1
and never produces output.

## 5. The C Minor language accepted

### 5.1 Summary

- **Type**: `int` only, a signed 32-bit two's complement integer. `void` is
  allowed only as a function return type or as the whole parameter list `(void)`.
- **Program**: one or more functions; exactly one `int main(void)`; no
  global variables. Every declared function must be defined in the same
  file, and must be declared (by a prototype or its definition) before it is
  called. Recursion and mutual recursion work.
- **Functions**: 0 to 6 `int` parameters. Empty lists are written `(void)`
  in declarations and `f()` in calls. Prototype parameters may omit names;
  definitions may not.
- **Locals**: `int name;` or `int name = expr;`, one name per declaration,
  anywhere in a block or as a `for` initializer. An inner block may reuse a
  name (shadowing). The same scope may not declare it twice.
- **Statements**: blocks, declarations, expression statements, `;`,
  `if`/`else`, `while`, `for`, `break`, `continue`, `return`.
- **Expressions**: decimal literals `0` to `2147483647`, names, calls,
  parentheses, unary `+ - !`, `* / %`, `+ -`, `< <= > >=`, `== !=`, `&&`,
  `||`, `=`.
- **Comments**: `//` to end of line and non-nested `/* */`. A comment
  separates tokens, so `int/**/x` is `int x`.

### 5.2 Rules worth knowing

- Comparisons, `!`, `&&` and `||` give exactly 0 or 1. A condition is true
  when it is not 0.
- `/` truncates toward zero and `a % b` has the sign of `a`.
- `&&` and `||` do not evaluate their right side when the left side already
  decides the result.
- Operands and call arguments are evaluated left to right, and each one is
  finished before the next starts. In `a + (a = 5)`, the left `a` is read
  before the assignment.
- The left side of `=` must be a variable, optionally in parentheses:
  `(a) = 1` is allowed.
- `else` belongs to the nearest unmatched `if`.
- In a `for` loop, `continue` runs the update expression and then the
  condition. A missing condition means "true". A variable declared in the
  `for` initializer exists only inside the loop.
- Every `int` function must have `return <expression>;` as the last item of
  its body, even if every earlier path already returns. A `void` function may
  use `return;` and may fall off its end.
- Signed overflow, division by zero, `INT_MIN / -1` and reading an
  uninitialized variable are undefined. The compiler does not detect them.

### 5.3 Grammar (Appendix A of the SRS)

```
program            = { external } ;
external           = function_decl | function_def ;
return_type        = "int" | "void" ;
function_decl      = return_type identifier "(" prototype_params ")" ";" ;
function_def       = return_type identifier "(" definition_params ")" block ;
prototype_params   = "void" | prototype_param { "," prototype_param } ;
prototype_param    = "int" [ identifier ] ;
definition_params  = "void" | definition_param { "," definition_param } ;
definition_param   = "int" identifier ;
local_decl         = "int" identifier [ "=" assignment_expr ] ";" ;
block              = "{" { block_item } "}" ;
block_item         = local_decl | statement ;
statement          = block | expr_stmt | if_stmt | while_stmt | for_stmt
                   | "break" ";" | "continue" ";"
                   | "return" [ assignment_expr ] ";" ;
expr_stmt          = [ assignment_expr ] ";" ;
if_stmt            = "if" "(" assignment_expr ")" statement [ "else" statement ] ;
while_stmt         = "while" "(" assignment_expr ")" statement ;
for_stmt           = "for" "(" for_init [ assignment_expr ] ";"
                     [ assignment_expr ] ")" statement ;
for_init           = local_decl | [ assignment_expr ] ";" ;

assignment_expr    = logical_or [ "=" assignment_expr ] ;
logical_or         = logical_and { "||" logical_and } ;
logical_and        = equality { "&&" equality } ;
equality           = relational { ( "==" | "!=" ) relational } ;
relational         = additive { ( "<" | "<=" | ">" | ">=" ) additive } ;
additive           = multiplicative { ( "+" | "-" ) multiplicative } ;
multiplicative     = unary { ( "*" | "/" | "%" ) unary } ;
unary              = ( "+" | "-" | "!" ) unary | primary ;
primary            = integer_literal | identifier [ "(" [ arg_list ] ")" ]
                   | "(" assignment_expr ")" ;
arg_list           = assignment_expr { "," assignment_expr } ;
identifier         = ( ASCII letter | "_" ) { ASCII letter | digit | "_" } ;
integer_literal    = "0" | ( "1" ... "9" ) { "0" ... "9" } ;
```

Keywords: `int void if else while for break continue return`. The other C23
keywords (`char`, `float`, `do`, `switch`, `goto`, `struct`, ...) cannot be
used as names and are reported as unsupported.

### 5.4 Not supported

`char`, `bool`, `unsigned`, `float`/`double`, pointers, arrays, structs,
global variables, string and character literals, hex/octal/binary/float
literals and literal suffixes, `++ --`, compound assignment, bitwise and
shift operators, `?:`, casts, the comma operator, `do`/`while`, `switch`,
`goto` and labels, variadic functions, function pointers, calls to functions
outside the file (including `printf`), the preprocessor and backslash line
splicing.

## 6. Limits

| Limit | Value | SRS minimum |
|-------|-------|-------------|
| Source file size | 1 MiB (1,048,576 bytes) | 32 KiB |
| Tokens | no fixed limit | 4,000 |
| Nesting of `(` and `{` together | 256 levels | 16 blocks, 16 expressions |
| Functions | no fixed limit | 32 |
| Parameters per function | 6 | 6 |
| Locals per block | no fixed limit | 64 |
| Line length | no fixed limit | 2,048 characters |

Input beyond a limit fails with `LIMIT_ERROR`. That includes extremely long
operator chains that are too deep to analyse. Every SRS minimum is covered
by a generated test in `tests/run_tests.py`.

## 7. Backend and optional extensions

The backend is LLVM. `cminorcc` writes LLVM IR and runs

```
llc -O0 -mtriple=x86_64-pc-linux-gnu -filetype=asm <module.ll> -o <output.s>
```

Every function in the LLVM IR is given `align 16`. Without an explicit
alignment, llc 23.1.3 emits a `.prefalign` directive that GNU as 2.46 rejects;
this also happens to the SRS Appendix C.2 smoke-test sample, which has no
alignment. With `align 16` llc writes the usual `.p2align 4`.

The new `.s` file only replaces the old one after `llc` succeeds. QBE is not
supported (`--backend=qbe` is a command-line error). No optional extensions
from SRS section 14 are implemented, and there is no student optimization
pass.

## 8. Make targets

| Target | Purpose |
|--------|---------|
| `make tools` | print the tool versions |
| `make test` | run the test suite (`tests/run_tests.py`) |
| `make fuzz` | run the robustness test (`tests/fuzz.py`) |
| `make trace` | run every stage for `tests/pos/sum_of_factorials.cm` into `build/trace/` |
| `make evidence` | regenerate `docs/evidence/` (trace, test log, diagnostics) |
| `make clean` | remove generated files |
