# cminorcc Developer Report

This report explains how the compiler is built: the stages, the data
structures that connect them, how errors are handled, and the reasons for
the main design choices. Code pointers refer to `file.py: name` under
`cminor/`. Author: Mariya Islam Eva (one-person project).

## 1. Overview

```
            text            tokens          AST        annotated AST      student IR       LLVM IR       .s
source.cm ───────► lexer ───────► parser ───────► sema ──────────► ir ──────────► llvm ──────────► llc ──► gcc
                lexer.py        parser.py       sema.py            ir.py          llvm.py        (external)
```

| File | Responsibility |
|------|-------------------------|
| `driver.py` | command line, running the stages, printing diagnostics, calling `llc`, writing output files |
| `lexer.py` | characters to tokens; comments, directives, splicing, literal rules |
| `parser.py` | tokens to AST; one method per grammar rule; error recovery |
| `ast_nodes.py` | AST classes (dataclasses) and `--dump-ast` |
| `sema.py` | scopes, symbol table, every semantic rule; `--dump-symbols` |
| `ir.py` | the student IR, AST-to-IR translation and `--dump-ir` |
| `llvm.py` | student IR to textual LLVM IR |
| `errors.py` | `CompileError` (one diagnostic) and `Failed` (a stage's error list) |

Implementation language: Python 3, standard library only. No parser
generator, no third-party packages. Each stage is a plain function
(`tokenize`, `parse`, `analyze`, `generate`, `emit_module`) whose output is
the next stage's input. Any stage with errors raises `Failed`, and the driver
stops there. So a program with a lexical error never reaches the parser,
and nothing reaches `llc` unless every check passed (CM-SEM-005).

## 2. Lexical analysis (`lexer.py`)

**Token model.** `Token(kind, text, line, col)` where `kind` is `keyword`,
`ident`, `number`, `op` or `eof`. Lines and columns are 1-based. A tab is one
column. `\r\n` counts as one line break.

**Scanning loop** (`Lexer.run`). At each position, in this order:
1. space, tab, vertical tab, form feed are skipped;
2. `\n` or `\r\n` ends the line and sets `at_line_start`;
3. `//` skips to the end of the line; `/* ... */` is skipped with `str.find`
   (no nesting; a missing `*/` is a `LEXICAL_ERROR`);
4. anything else is a token (`Lexer.token`).

**Directives** (`Lexer.directive`). `at_line_start` stays true while only
whitespace and comments have been seen on the current line. A `#` or `%:`
seen while it is true is reported as `UNSUPPORTED_PREPROCESSING_DIRECTIVE`
and the rest of that line is skipped. Anywhere else it is a stray character
(`LEXICAL_ERROR`). Nothing is ever preprocessed. A `#` inside a comment never
reaches this code, because comments are skipped first.

**Line splicing.** A `\` directly followed by `\n` or `\r\n` is
`UNSUPPORTED_LINE_SPLICING`. Lines are never joined.

**Identifiers and keywords** (`Lexer.word`). `[A-Za-z_][A-Za-z0-9_]*`. The
nine C Minor keywords become `keyword` tokens. The other C23 keywords
(`C23_KEYWORDS`) are reported as `UNSUPPORTED_FEATURE`, so `float x;` gets a
clear message instead of "unknown type name".

**Integer literals** (`Lexer.number`). The lexer takes the whole run
`[0-9][A-Za-z0-9_.]*` first and classify it afterwards. That is what makes
`0x10`, `012`, `4u`, `1.0` and `2147483648` one bad literal each instead of
several valid-looking tokens (CM-LEX-002). Only `0` and `[1-9][0-9]*` up to
2147483647 are accepted. Recognisable C forms (hex, binary, octal, float,
suffixed, too large) are `UNSUPPORTED_FEATURE`; anything else is a malformed
number (`LEXICAL_ERROR`). `-2147483648` is written as unary minus on a
literal, so it cannot be spelled directly; `-2147483647 - 1` works.

**Operators** (`Lexer.operator`). Supported and unsupported C operators are
in one list sorted longest first, so matching is longest-match. `x++` is
reported as `'++'`, not silently split into `+ +` (CM-LEX-004).

**Other input.** String and character literals are skipped to their closing
quote and reported as unsupported (or unterminated). Non-ASCII bytes are
reported once per run of bytes. Any other character is a `LEXICAL_ERROR`.
The lexer never drops a character without either tokenizing it or
reporting it.

The driver decodes the file as latin-1 so every byte is one character. That
way a stray UTF-8 byte reaches the lexer and gets a location, instead of
crashing the decoder.

The lexer also counts `(` and `{` nesting and stops with `LIMIT_ERROR` past
256 levels. This keeps the recursive parser far away from Python's
recursion limit.

## 3. Syntax analysis and AST (`parser.py`, `ast_nodes.py`)

**Method per rule.** Appendix A maps directly onto methods: `program`,
`function`, `params`, `block`, `block_item`, `local_decl`, `statement`,
`for_stmt`, `expr` (assignment_expr), `binary`, `unary`, `primary`.

**Precedence.** The six left-associative binary levels are data
(`BINARY_LEVELS`) and handled by one method, `binary(level)`: it parses the
next level up, then loops while the current token is an operator of this
level. Assignment is right-associative because `expr` calls itself for the
right side. Unary operators recurse into `unary`, so `- - 4` works.

**Grammar details enforced**
- `else` binds to the nearest `if`. This falls out of recursive descent,
  because the innermost `statement()` call sees the `else` first.
- A declaration is only accepted as a block item or a `for` initializer. An
  `int` where a statement is required (for example `if (x) int y;`) is a
  `SYNTAX_ERROR` (CM-SYN-004).
- `(void)` is the only way to write an empty list. `int f()` is an error.
  Definitions need parameter names; prototypes do not.
- The left side of `=` is parsed as an ordinary expression. Whether it is
  assignable is a semantic check, as the SRS asks.

Some common mistakes get a more specific category than "syntax error":
`int x = 1;` at file level is a global variable (`UNSUPPORTED_FEATURE`), and
`int *p` is a pointer (`UNSUPPORTED_FEATURE`).

**AST.** One dataclass per construct (`Function`, `Block`, `VarDecl`, `If`,
`While`, `For`, `Return`, `Binary`, `Call`, ...). Every node stores
`pos = (line, column)`. For binary operators and assignments this is the
operator's position, otherwise the first token. Parentheses do not create a
node; the tree shape already shows the grouping. `--dump-ast` prints the
tree with one node per line and `<line:col>` at the end.

**Error recovery** (`Parser.block`, `Parser.skip_statement`). Each block
item is parsed inside `try`. On an error the parser records it, skips to
the end of the statement (the next `;` at the same brace depth, or past a
balanced `{ ... }`), and continues with the next item. This reports independent errors
in later statements (test `neg/two_syntax_errors.cm`). Two guards keep
cascades bounded:
- an identical error (same position and message) is only recorded once. This
  matters when an error at end of file passes through every open block;
- an error at file level ends parsing. If a body error was already reported,
  the file-level one is dropped as a probable follow-on.

## 4. Semantic analysis (`sema.py`)

**Symbols and scopes.** `Symbol` holds name, kind (`function`, `param`,
`local`), declaration position, scope id, and for variables a unique IR name.
`Scope` is a dict of names plus its parent. `Checker.stack` is the chain of
open scopes; `lookup` searches it innermost first. Every scope ever opened is
kept in `Checker.scopes`, and every name use in `Checker.uses`, so
`--dump-symbols` can print the full resolution afterwards.

Scope structure:
- scope 0 holds the functions;
- each function body opens one scope holding the parameters *and* the
  outermost block's locals, as in C. So `int f(int a) { int a; }` is a
  redeclaration;
- every inner `{ }` opens a scope;
- a `for` statement opens a scope for its initializer. The loop body, if it
  is a block, gets its own scope inside that one.

**Functions** (`Checker.function`). Functions are processed in source order.
A call only resolves to a function declared earlier, which enforces
"declared before calls". The current function is registered before its body
is checked, so recursion works. A second declaration must have the same
return type and parameter count (`TYPE_ERROR` otherwise). A second
definition is a `NAME_ERROR`. After all functions are checked,
`check_program` reports declared-but-undefined functions and a missing
`main`. `main` must be exactly `int main(void)`.

**Statements and expressions** (`Checker.stmt`, `Checker.expr`). Each
expression gets `.type` (`int` or `void`) and `.lvalue` (true only for a name
that resolves to a variable). `value(e)` is `expr(e)` plus the rule that the
result must be `int`. It is used everywhere a value is consumed (operands,
conditions, arguments, initializers, `return` values). The only place a
`void` call is allowed is an expression statement.

| Rule | Where | Category |
|------|-------|----------|
| name not declared / used before declaration | `expr` (Name), `call` | NAME_ERROR |
| same name twice in one scope | `declare_var` | NAME_ERROR |
| function used as a value / assigned to | `expr` (Name), `assign_target` | TYPE_ERROR |
| `=` with a non-variable on the left | `assign_target` | TYPE_ERROR |
| `void` result used as a value | `value` | TYPE_ERROR |
| calling a variable, wrong argument count | `call` | CALL_ERROR |
| `break`/`continue` outside a loop | `stmt` (loop depth counter) | CONTROL_FLOW_ERROR |
| `return;` in int / `return e;` in void | `stmt` (Return) | RETURN_ERROR |
| int function not ending in `return <expr>;` | `function` (checks `body.items[-1]`) | RETURN_ERROR |
| more than 6 parameters | `function` | UNSUPPORTED_FEATURE |

The final-return rule (CM-STM-006) checks the *last top-level item* of the
body, so `{ return 0; }` as the last item does not count, and neither does
an `if` where both branches return. The SRS asks for exactly this.

**Unique names.** Each variable gets `name.N`, numbered per function in
declaration order (`sum.1`, `sum.2` for a shadowing `sum`). After this
stage, scoping is resolved: the IR never needs to know about blocks.

All semantic errors are collected, not just the first one, and reported
together.

## 5. Student IR (`ir.py`)

A linear list of three-address instructions per function, written as
tuples (full list in the module docstring):

```
copy dst src | bin dst op a b | neg dst a | not dst a | call dst f args
label L | jump L | branch a Ltrue Lfalse | ret a
```

Operands are int constants, temporaries `t1, t2, ...` or variables
`x.1, ...`. Variables always contain a dot, so they can never clash with a
temporary. The IR is independent of LLVM: no types, no SSA, no basic blocks.
Labels and jumps are the only control flow.

Translation (`FunctionGen`):
- **Reading a variable** copies it into a fresh temporary at that point.
  This is how left-to-right evaluation (CM-EXP-006) survives: in
  `a + (a = 5)` the left operand is a copy taken before the assignment runs.
- **Assignment** evaluates the right side, then copies it into the variable.
  The expression's value is the right side's operand.
- **Calls** evaluate the arguments left to right into temporaries, then
  `call`.
- **Conditions** use jumping code (`cond(e, yes, no)`): `&&` and `||` branch
  to a middle label, `!` swaps the targets, anything else is evaluated and
  `branch`ed on. This gives short-circuiting (CM-EXP-005).
- **`&&`/`||` as a value** (`bool_value`) jumps to two small blocks that
  store 1 or 0 into the same temporary. This is the only case where a
  temporary is assigned twice.
- **`if`**: `cond` → then-label, else-label (if any), end-label.
- **`while`**: top label, `cond`, body, `jump top`. `continue` goes to
  top, `break` to the end label.
- **`for`**: init, top, `cond` (left out when the condition is missing),
  body, step label, step, `jump top`. `continue` goes to the step label,
  so the update always runs (CM-STM-003).
- A `jump` straight after a `ret` or another `jump` is dropped, since it can
  never run.

Example (`--dump-ir` of the factorial loop in `tests/pos/sum_of_factorials.cm`):

```
function int main(void)
    locals sum.1, i.1
    sum.1 = 0
    i.1 = 1
L1:
    t1 = i.1
    t2 = t1 <= 5
    if t2 goto L2 else L4
L2:
    t3 = sum.1
    t4 = i.1
    t5 = call fact(t4)
    t6 = t3 + t5
    sum.1 = t6
L3:
    t7 = i.1
    t8 = t7 + 1
    i.1 = t8
    goto L1
L4:
    ...
```

There is no optimization pass. OPT-IR-001 is optional and is not claimed.

## 6. Lowering to LLVM IR (`llvm.py`)

`FunctionLowering` walks the IR once and writes text.

**Storage.** Parameters, locals, and temporaries assigned more than once
(the `&&`/`||` results) get a stack slot `%name.addr = alloca i32` in the
`entry` block. Every other temporary is assigned exactly once, so it becomes
the LLVM value `%tN` directly. Reads of slots are `load`, writes are `store`.
This is the alloca/load/store style that CM-CG-002 allows. It means the
lowering never has to build SSA form or phi nodes. Because the IR is generated in
structured order, a single-assignment temporary is always defined in a block
that dominates its uses.

**Instruction mapping**

| IR | LLVM |
|----|------|
| `bin + - * / %` | `add sub mul sdiv srem i32` |
| `bin < <= > >= == !=` | `icmp slt/sle/sgt/sge/eq/ne i32`, then `zext i1 to i32` |
| `neg a` | `sub i32 0, a` |
| `not a` | `icmp eq i32 a, 0`, then `zext` |
| `branch a L1 L2` | `icmp ne i32 a, 0`, `br i1 ..., label %L1, label %L2` |
| `jump L` | `br label %L` |
| `call` | `call i32 @f(i32 ...)` or `call void @f(...)` |
| `ret` | `ret i32 v` / `ret void` |

`sdiv`/`srem` give C's truncating division. Comparisons produce `i1` for
branches, and `zext` normalizes them to `i32` 0/1 when used as values
(CM-CG-003, CM-EXP-008).

**Basic blocks.** LLVM requires every block to end with exactly one
terminator. The lowering keeps a `terminated` flag:
- a `label` after code that did not end in a branch gets an explicit
  `br label %L` (fall-through);
- any instruction after a terminator (dead code, e.g. after `return`) opens a
  new block `deadN:`. LLVM accepts unreachable blocks and `llc` removes them;
- at the end of a function that is still open, a `void` function gets
  `ret void`. An `int` function gets `unreachable`, which can never execute
  because sema already guarantees a final `return`.

**Linkage.** `main` is a normal global function so the C startup code can
call it. All other functions are `internal`, so a C Minor function named
like a libc function (`exit`, `abs`) cannot interfere with linking.

**Alignment.** Every function is defined with `align 16`. Without it, llc
23.1.3 starts each function with a `.prefalign` directive, which GNU as
(2.46) does not know, so the `.s` would not assemble. With an explicit
alignment llc writes the usual `.p2align 4` instead.

The module starts with `source_filename` (the input file name) and
`target triple = "x86_64-pc-linux-gnu"`.

## 7. Backend integration (`driver.py`)

`assemble` writes the module to a temporary directory and runs

```
llc -O0 -mtriple=x86_64-pc-linux-gnu -filetype=asm module.ll -o <tmp next to output>
```

through `subprocess.run` with an argument list. There is never a shell, so a
file name cannot be interpreted as a command (CM-NFR-005). If `llc` cannot be
started, exits non-zero, or takes more than 60 seconds, the result is
`BACKEND_ERROR` with the full command, exit status and `llc`'s own message.

Output files are never written in place. The new `.s` is created as a
temporary file in the same directory and moved over the target with
`os.replace` only after `llc` succeeded. A `finally` block deletes the
temporary on every path. So a failed compile leaves an existing `.s`
untouched and no stray files (CM-CG-007). `--emit-backend-ir -o` uses the
same scheme (`write_file`).

Assembling and linking are left to the user or the test scripts
(`gcc -c`, `gcc -no-pie`), as in the SRS Appendix C recipe. gcc only ever
receives the generated `.s` and `.o` files.

## 8. Error strategy

- Every diagnostic is a `CompileError(category, message, pos)`. Categories
  are the SRS names (CM-DIA-002). The driver prints them as
  `file:line:col: error[CATEGORY]: message`.
- The lexer, parser and sema each collect several errors before failing, so
  one run shows several independent problems. The driver prints at most 20.
- Command-line errors are detected before any file is read and give exit
  status 2. Everything else gives exit status 1.
- Resource limits: source size (1 MiB) and bracket nesting (256) are checked
  explicitly. The recursion limit is raised to 10,000, and a `RecursionError`
  from an absurdly deep expression becomes `LIMIT_ERROR` instead of a crash.
- Any unexpected Python exception is caught at the top and reported as
  `INTERNAL_ERROR` with exit status 1. It never produces output and is never
  reported as success. The fuzzer counts it as a failure.

## 9. Testing

`tests/run_tests.py` (`make test`) runs four groups:

| Group | What it checks |
|-------|----------------|
| `tests/pos/*.cm` (26) | full pipeline: cminorcc → gcc -c → gcc -no-pie → run; exit status must be 0 |
| `tests/neg/*.cm` (60) | exit status 1, every `// expect: CATEGORY L:C` line found in stderr, no `.s` written |
| limit programs (5) | generated at the SRS section 12 minimums |
| driver checks (23) | options, exit codes 0/1/2, `-o`, dumps writing no `.s`, deterministic output, missing `llc` (full command in the error) and failed compiles keeping the old `.s` |

`tests/fuzz.py` (`make fuzz`) runs 150 inputs with a fixed seed. 14 of them
target limits (5,000 nested parentheses, 60,000-term sums, 100 KB
identifiers, runs of 0xFF bytes); the rest are random edits of the positive
programs. Each must finish in 5 seconds with exit 0, or exit 1 with a
diagnostic. Inputs that fail are saved to `tests/fuzz_failures/`.

`make evidence` writes the trace, the test log with tool versions, and the
output of every negative test to `docs/evidence/`.

## 10. Decisions and open points

Decisions where the SRS does not say:
1. Parameters share a scope with the function's outermost block (as in C).
2. A local may hide a function name. Calling it in that scope is a
   `CALL_ERROR`.
3. In `int x = <init>;`, `x` is already in scope inside `<init>` (as in C).
4. Missing semicolons are reported at the token where the `;` was expected
   (the next token), which may be on the following line.

To confirm with the instructor: points 1 and 2.

Known limitations: columns count bytes, so a tab is one column; source
size is capped at 1 MiB.
