# Requirement Traceability Ledger

One row per COMPULSORY requirement of the C Minor SRS v1.0 (CM-VER-001).

- **Verified by** names the tests (`pos/`, `neg/` = files in `tests/`; `driver:` and
  `limit:` = checks inside `tests/run_tests.py`; `fuzz` = `tests/fuzz.py`) or, for
  rules about the code or process, what to inspect.
- **Observed** is the result of `make evidence` on 2026-12-17 on Ubuntu 26.04.1
  (WSL2) with Python 3.14.4, LLVM llc 23.1.3, gcc 15.2.0 and GNU as 2.46:
  114/114 tests passed, 150/150 fuzz inputs handled. The full log is `docs/evidence/test_results.txt`, and every
  negative diagnostic is in `docs/evidence/diagnostics.txt`.
- Rows marked **TO DO** cannot be completed by code and must be done by the
  author before submission. This is a one-person project (Mariya Islam Eva).

Re-run `make evidence` on the submission machine and update the date and
versions above if they differ.

## 1. Scope

| ID | Requirement (short) | Verified by | Expected | Observed |
|----|--------------------|-------------|----------|----------|
| CM-SCP-001 | accept every valid program, reject invalid input with diagnostics | all `pos/` and `neg/` tests, fuzz | pos exit 0; neg exit 1 with diagnostic | pass |
| CM-SCP-002 | students implement lexer, parser/AST, sema, IR, IR→backend lowering | inspect `cminor/lexer.py`, `parser.py`, `sema.py`, `ir.py`, `llvm.py` | all stages are own code | implemented; the author must be able to explain each (walkthrough) |
| CM-SCP-003 | exactly one .cm/.c input, no preprocessor | driver: two input files, wrong file extension, .c extension accepted; `neg/directive_*`, `neg/line_splicing` | other inputs rejected, directives rejected | pass |
| CM-SCP-004 | produce .s; demonstrate .o, link, run | every `pos/` test (cminorcc → gcc -c → gcc -no-pie → run); `make trace` | executable exits 0 | pass |
| CM-SCP-005 | C Minor, not C23; unsupported features reported as outside C Minor | `neg/do_while`, `neg/float_type`, `neg/increment`, `neg/global_variable` | UNSUPPORTED_FEATURE naming C Minor | pass |
| CM-SCP-006 | trace source → tokens → AST → symbols → IR → IL → .s → .o → exe, with loop and call | `make trace` / `docs/evidence/` (program has a `for` loop and recursive `fact`) | all stage files, exit status 0 | pass |
| CM-SCP-007 | public dependencies, reproducible build and test | README "Requirements", Makefile `tools`/`test` | build from public packages | pass (inspection) |

## 2. External tools

| ID | Requirement (short) | Verified by | Expected | Observed |
|----|--------------------|-------------|----------|----------|
| EXT-001 | implementation in C, C++, Java or Python | inspection: Python 3, standard library only | approved language | pass |
| EXT-002 | handwritten or Flex/Bison/ANTLR lexer and parser; no third-party frontend | inspection: `lexer.py`, `parser.py` handwritten | own lexer/parser | pass |
| EXT-003 | own name/scope/type rules, IR, lowering; no existing C frontend | inspection: `sema.py`, `ir.py`, `llvm.py`; no imports outside the standard library | no prohibited substitutes | pass |
| EXT-004 | exactly one backend (LLVM llc or QBE); other release only if documented and tested | `make tools`; README "Backend version"; user guide §1; whole suite run with llc 23.1.3 | llvm only, reference release 23.1.3 | pass |
| EXT-005 | backend only does machine-level work | inspection: branches, calls, returns, scopes and variables are lowered in `ir.py`/`llvm.py`; llc run with `-O0` | no source semantics in llc | pass |
| EXT-006 | gcc only assembles/links generated .s/.o | inspection: `run_tests.py: build_and_run`, Makefile `trace` | gcc never gets C Minor source | pass |
| EXT-007 | no preprocessing of C Minor source | inspection: driver never runs `gcc -E`/`cpp`; `neg/directive_*` | directives rejected, not expanded | pass |
| EXT-008 | own build/test procedures with commands, versions, results | Makefile, `tests/`, `docs/evidence/test_results.txt` | recorded | pass |
| EXT-009 | disclose libraries, generated code, copied material, AI assistance | `docs/disclosure.md` | disclosure per course policy | written; **TO DO**: the author's own statement on how the work was reviewed |
| EXT-010 | no runtime library; calls only to functions in the same file | `neg/call_before_declaration`, `neg/undefined_function`; pos tests link with plain gcc | no extra runtime | pass |

## 3. Language profile

| ID | Requirement (short) | Verified by | Expected | Observed |
|----|--------------------|-------------|----------|----------|
| CM-LANG-001 | only int; void only as return type or (void) | `neg/float_type`, `neg/pointer`, `neg/array`, `neg/void_parameter`, `neg/void_variable`, `pos/b4_void_functions_arguments` | others rejected | pass |
| CM-LANG-002 | functions only, exactly one int main(void), no globals, every declared function defined | `neg/missing_main`, `neg/wrong_main_signature`, `neg/global_variable`, `neg/undefined_function`, `neg/function_defined_twice` | errors as listed | pass |
| CM-LANG-003 | 0..6 int parameters, declared before call, recursion | `pos/six_parameters`, `pos/mutual_recursion`, `pos/b2_prototypes_recursion`, `neg/too_many_parameters`, `neg/call_before_declaration` | as specified | pass |
| CM-LANG-004 | one name per declaration, optional initializer, shadowing, no same-scope redeclaration, for-init scope | `pos/scopes`, `pos/for_loops`, `neg/redeclared_same_scope`, `neg/two_names_in_declaration`, `neg/for_variable_out_of_scope` | as specified | pass |
| CM-LANG-005 | only output is main's exit status | every `pos/` test checks exit status 0 | — | pass |
| CM-LANG-006 | --capabilities documents exclusions and limits | driver: --capabilities; user guide §5.4, §6 | listed | pass |

## 4. Lexical analysis

| ID | Requirement (short) | Verified by | Expected | Observed |
|----|--------------------|-------------|----------|----------|
| CM-LEX-001 | ASCII identifiers, 1-based line/column, only 9 keywords, other C23 words not identifiers | `pos/comments_and_whitespace`, `neg/keyword_as_name`, `neg/do_while`, `neg/float_type`; positions checked in every `neg/` test; `--dump-tokens` | as specified | pass |
| CM-LEX-002 | literals 0 or [1-9][0-9]* ≤ 2147483647; 00, 012, 0x10, 0b10, 4u, 1.0, 2147483648 rejected as one literal | `neg/hex_literal`, `neg/leading_zero_literal`, `neg/float_literal`, `neg/suffixed_literal`, `neg/literal_out_of_range`, `pos/int_limits` | UNSUPPORTED_FEATURE at the literal | pass |
| CM-LEX-003 | whitespace incl. VT/FF and CRLF; // and /* */ comments; a/**/b separates; # and %: allowed in comments | `pos/comments_and_whitespace`, `pos/b1_precedence_comments`, `neg/unterminated_comment` | as specified | pass |
| CM-LEX-004 | required operators with longest match; ++ -- += << ? reported, not split | `pos/precedence`, `pos/comparisons_logical`, `neg/increment`, `neg/compound_assignment`, `neg/ternary`, `neg/bitwise_and` | UNSUPPORTED_FEATURE naming the operator | pass |
| CM-LEX-005 | # or %: at directive position → UNSUPPORTED_PREPROCESSING_DIRECTIVE; elsewhere lexical error | `neg/directive_include`, `neg/directive_digraph`, `neg/directive_after_spaces`, `neg/directive_after_comment`, `neg/hash_mid_line` | as specified | pass |
| CM-LEX-006 | backslash-newline → UNSUPPORTED_LINE_SPLICING; LF/CRLF positions correct; non-ASCII diagnosed | `neg/line_splicing`, `neg/crlf_position`, `neg/non_ascii`, `pos/comments_and_whitespace` (CRLF file) | as specified | pass |
| CM-LEX-007 | unknown characters, strings, bad literals, unterminated tokens → controlled errors; nothing silently dropped | `neg/unknown_character`, `neg/string_literal`, `neg/unterminated_char`, `neg/unterminated_comment`, fuzz | diagnostic, exit 1 | pass |

## 5. Syntax and AST

| ID | Requirement (short) | Verified by | Expected | Observed |
|----|--------------------|-------------|----------|----------|
| CM-SYN-001 | every Appendix A production, precedence and associativity | all `pos/` tests together use every production; `pos/precedence`, `pos/assignment` | correct results | pass |
| CM-SYN-002 | inspectable AST: prototypes, bodies, params, locals, blocks, exprs, calls, conditionals, loops, jumps | `--dump-ast`, `docs/evidence/2_ast.txt` | tree shown | pass |
| CM-SYN-003 | AST keeps source spans; stable --dump-ast showing grouping and precedence | driver: dumps are deterministic; every AST line ends with `<line:col>` | identical output on repeated runs | pass |
| CM-SYN-004 | declarations only as block item or for-init; else binds to nearest if | `neg/declaration_as_statement`, `pos/if_else` | as specified | pass |
| CM-SYN-005 | report later independent errors; never accept invalid input or write .s | `neg/two_syntax_errors`; every `neg/` test checks no .s is written | both errors, no .s | pass |

## 6. Semantic analysis

| ID | Requirement (short) | Verified by | Expected | Observed |
|----|--------------------|-------------|----------|----------|
| CM-SEM-001 | function table, parameter scope, nested block scopes, for-init scope; resolve every use | `pos/scopes`, `pos/for_loops`, `pos/b3_loops_shadowing_short_circuit`, `--dump-symbols` | correct resolution | pass |
| CM-SEM-002 | declare before use, unique per scope, prototype/definition compatible, no undefined function | `neg/used_before_declaration`, `neg/undeclared_variable`, `neg/redeclared_same_scope`, `neg/parameter_redeclared`, `neg/prototype_duplicate_parameter`, `neg/conflicting_prototype`, `neg/undefined_function` | errors as listed | pass |
| CM-SEM-003 | annotate int/void and lvalue; reject undeclared, assignment to function or non-lvalue, void as value | `neg/assign_to_function`, `neg/assign_to_expression`, `neg/void_result_used`, `neg/function_as_value`, `pos/assignment` (`(a) = 3`) | as specified | pass |
| CM-SEM-004 | argument counts, function vs variable, loop-only break/continue, return forms, main signature, final return | `neg/wrong_argument_count`, `neg/call_a_variable`, `neg/break_outside_loop`, `neg/continue_outside_loop`, `neg/wrong_main_signature`, `neg/missing_final_return` | errors as listed | pass |
| CM-SEM-005 | semantic errors before emission; no .s for failing source | every `neg/` test; driver: failed compile keeps old .s | no .s | pass |
| CM-SEM-006 | --dump-symbols: names, kinds, scopes, locations, signatures, resolution; reproducible | driver: dumps are deterministic; `docs/evidence/3_symbols.txt` | complete, stable | pass |
| CM-SEM-007 | no proof of initialization/termination/UB required | inspection: positive tests contain no undefined behaviour | — | pass (inspection) |

## 7. Expressions

| ID | Requirement (short) | Verified by | Expected | Observed |
|----|--------------------|-------------|----------|----------|
| CM-EXP-001 | literals, names, parentheses, calls, unary + - !, binary arithmetic, relational, equality, && \|\|, = | `pos/arithmetic`, `pos/precedence`, `pos/comparisons_logical`, `pos/assignment` | exit 0 | pass |
| CM-EXP-002 | Appendix A precedence; left assoc binaries; right assoc =; left side must be a variable | `pos/precedence`, `pos/assignment`, `neg/assign_to_expression` | as specified | pass |
| CM-EXP-003 | comparisons and logic give exactly 0/1; !x is 1 iff x is 0 | `pos/comparisons_logical` | exit 0 | pass |
| CM-EXP-004 | division truncates toward zero; a == (a/b)*b + a%b | `pos/arithmetic`, `pos/int_limits` | exit 0 | pass |
| CM-EXP-005 | && and \|\| short-circuit, including calls and assignments on the right | `pos/short_circuit`, `pos/b3_loops_shadowing_short_circuit` | exit 0 | pass |
| CM-EXP-006 | operands and arguments left to right; assignment evaluates right side first | `pos/evaluation_order` | exit 0 | pass |
| CM-EXP-007 | the order is kept through student IR and backend IL | `pos/evaluation_order`; inspection `ir.py` (variables copied to temporaries when read) | exit 0 | pass |
| CM-EXP-008 | signed 32-bit results; i32 values, i1 branch tests, 0/1 normalization | `pos/int_limits`; inspection `llvm.py` (`bool_to_int`, `branch`) | as specified | pass |

## 8. Statements and functions

| ID | Requirement (short) | Verified by | Expected | Observed |
|----|--------------------|-------------|----------|----------|
| CM-STM-001 | blocks, mixed declarations/statements, expression and empty statements, if/else, while, for, break, continue, return | `pos/while_loops`, `pos/for_loops`, `pos/if_else`, `pos/empty_statements`, `pos/scopes` | exit 0 | pass |
| CM-STM-002 | for init optional/expr/declaration; cond and update optional; missing cond is true; for variable invisible after the loop | `pos/for_loops`, `neg/for_variable_out_of_scope` | as specified | pass |
| CM-STM-003 | break leaves innermost loop; continue → condition (while) or update (for); invalid outside loops | `pos/while_loops`, `pos/for_loops`, `pos/nested_loops`, `neg/break_outside_loop`, `neg/continue_outside_loop` | as specified | pass |
| CM-STM-004 | int and void functions, up to 6 args, early returns, prototypes, recursion, main is int main(void) | `pos/six_parameters`, `pos/void_functions`, `pos/early_returns`, `pos/mutual_recursion`, `pos/b4_void_functions_arguments`, `neg/wrong_main_signature` | as specified | pass |
| CM-STM-005 | int return needs a value; void return has none; reaching } in void is fine | `neg/return_without_value`, `neg/void_returns_value`, `pos/void_functions` | as specified | pass |
| CM-STM-006 | last top-level item of every int function is return <expr>; | `neg/missing_final_return`, `neg/final_return_in_block`, `pos/if_else` | RETURN_ERROR / accepted | pass |

## 9. Student IR

| ID | Requirement (short) | Verified by | Expected | Observed |
|----|--------------------|-------------|----------|----------|
| CM-IR-001 | documented, inspectable IR separate from AST and LLVM IR | `ir.py` docstring, developer report §5, `--dump-ir` | own IR | pass |
| CM-IR-002 | constants, unique variables, assignment, arithmetic, comparison, boolean normalization, branches, labels, calls, arguments, returns, function boundaries | `docs/evidence/4_ir.txt`; instruction list in `ir.py` | all present | pass |
| CM-IR-003 | control flow keeps if/else, loops, break/continue, early return, recursion, short-circuit | all `pos/` tests run through the IR | exit 0 | pass |
| CM-IR-004 | deterministic --dump-ir, not a copy of LLVM IR | driver: dumps are deterministic; compare `4_ir.txt` with `5_program.ll` | stable, distinct | pass |

## 10. Lowering and backend

| ID | Requirement (short) | Verified by | Expected | Observed |
|----|--------------------|-------------|----------|----------|
| CM-CG-001 | own translation from student IR to valid textual LLVM IR | `llvm.py`; every `pos/` test is accepted by llc | llc accepts it | pass |
| CM-CG-002 | variables, branches, temporaries, calls, entry/exit lowered by students (alloca/load/store allowed) | inspection `llvm.py`; `docs/evidence/5_program.ll` | as specified | pass |
| CM-CG-003 | i32 arithmetic, params and returns, i1 branches, explicit 0/1 normalization | inspection `llvm.py`; `pos/comparisons_logical` | as specified | pass |
| CM-CG-004 | backend writes .s; gcc builds .o and executable | every `pos/` test; `make trace` | exit 0 | pass |
| CM-CG-005 | backend named in --capabilities; --backend only selects implemented backends | driver: --capabilities, unsupported backend, --backend=llvm accepted | llvm listed; qbe rejected | pass |
| CM-CG-006 | llc -O0 -mtriple=x86_64-pc-linux-gnu -filetype=asm | inspection `driver.py: LLC_FLAGS`; shown by --capabilities | exact flags | pass |
| CM-CG-007 | backend errors fail; .s replaced atomically; existing .s kept; temporaries cleaned | driver: missing llc keeps old .s (also checks no temp file is left), failed compile keeps old .s | as specified | pass |
| CM-CG-008 | normal Linux startup and linking; main exported as int main(void) | every `pos/` test linked with plain `gcc -no-pie` | exit 0 | pass |
| CM-CG-009 | own IR-to-backend lowering; no third-party translator | inspection: standard library only | — | pass |

## 11. Driver and diagnostics

| ID | Requirement (short) | Verified by | Expected | Observed |
|----|--------------------|-------------|----------|----------|
| CM-CLI-001 | runnable cminorcc; one .cm/.c; -o out.s; default input.s | driver: default output is FILE.s, two input files, .c extension accepted | as specified | pass |
| CM-CLI-002 | --check, --dump-tokens/-ast/-symbols/-ir, --emit-backend-ir, --capabilities, --help, --version, --backend | driver: --help, --version, --capabilities, --check on a good/bad file, dumps are deterministic, --backend=llvm accepted | all work | pass |
| CM-CLI-003 | dumps to stdout, no .s; --emit-backend-ir to -o or stdout; stage options exclusive | driver: dump options write no .s, --emit-backend-ir -o FILE, two stage options, --check with a dump | as specified | pass |
| CM-CLI-004 | --capabilities: language, target, backend and version, sources, limits, no preprocessing, extensions | driver: --capabilities; inspection `driver.py: capabilities` | all fields | pass |
| CM-CLI-005 | exit 0 / 1 / 2; diagnostics on stderr; failure never reported as success | driver tests (0 and 2), every `neg/` test (1) | as specified | pass |
| CM-DIA-001 | category, severity, file, line, column, explanation; tool errors show command and status | every `neg/` test matches `file:L:C: error[CATEGORY]`; BACKEND_ERROR message includes command and exit status (`driver.py: run_tool`); driver: missing llc shows the full command | as specified | pass |
| CM-DIA-002 | the 13 listed categories | user guide §4; `neg/` covers LEXICAL, SYNTAX, NAME, TYPE, CALL, RETURN, CONTROL_FLOW, UNSUPPORTED_FEATURE, UNSUPPORTED_PREPROCESSING_DIRECTIVE, UNSUPPORTED_LINE_SPLICING; driver tests cover IO, BACKEND, COMMAND | all present | pass |
| CM-DIA-003 | directives not preprocessed; commented directives valid; C23 features reported | `neg/directive_*`, `pos/b1_precedence_comments`, `pos/comments_and_whitespace` | as specified | pass |
| CM-DIA-004 | bounded recovery; no crash, hang or .s for bad input; controlled response to missing input, permissions, resources, backend failure | fuzz (150 inputs incl. resource extremes); driver: missing input file, unwritable output directory, missing llc | no crash/hang | pass |

## 12. Quality and verification

| ID | Requirement (short) | Verified by | Expected | Observed |
|----|--------------------|-------------|----------|----------|
| CM-NFR-001 | builds and runs offline on Linux x86-64 | inspection: no network access in compiler or tests | — | pass (inspection) |
| CM-NFR-002 | section 12 minimums work; beyond limits → LIMIT_ERROR | limit: 32 functions/6 parameters, 64 locals in one block, 16 nested blocks and expressions, 2048-character line, 32 KiB source with 4000+ tokens; fuzz extreme inputs | pass / LIMIT_ERROR | pass |
| CM-NFR-003 | no crash, hang or memory corruption; ≥100 malformed inputs with 5 s timeout | `make fuzz`: 150 inputs, 0 failures | 0 failures | pass |
| CM-NFR-004 | reproducible dumps, IR and .s | driver: dumps are deterministic (also compares two .s files) | identical | pass |
| CM-NFR-005 | external programs run with argument lists, never shell interpolation | inspection `driver.py: run_tool` (`subprocess.run` with a list, no shell) | — | pass |
| CM-VER-001 | traceability record for every compulsory requirement | this document | complete | pass |
| CM-VER-002 | ≥50 distinct positive/negative cases covering the listed areas | 26 pos + 60 neg + 5 limit + 23 driver = 114 | ≥50 | pass |
| CM-VER-003 | execution tests through own pipeline + backend + assembler/linker; no C compiled by GCC/Clang | `run_tests.py: build_and_run` | exit status compared | pass |
| CM-VER-004 | reproducible commands; tool versions and exit statuses recorded | Makefile; `docs/evidence/test_results.txt` | recorded | pass |
| CM-VER-005 | positive tests avoid UB; negative tests check nonzero status and location | inspection of `pos/`; `run_tests.py: check_negative` | as specified | pass |
| CM-VER-006 | clean build, all tests, evidence, documentation, walkthrough | this repository + `docs/` | complete | code and docs done; **TO DO**: walkthrough |

## 13. Deliverables and change control

| ID | Requirement (short) | Verified by | Expected | Observed |
|----|--------------------|-------------|----------|----------|
| CM-DEL-001 | source, cminorcc, dependency list, build steps, tests, sample programs, reproducibility | `cminor/`, `cminorcc`, README, Makefile, `tests/` | present | pass |
| CM-DEL-002 | user guide | `docs/user_guide.md` | present | pass |
| CM-DEL-003 | developer report | `docs/developer_report.md` | present | pass |
| CM-DEL-004 | evidence: tokens, AST, symbols, IR, LLVM IR, .s, .o and exe generation, failure diagnostics | `docs/evidence/` (`make evidence`) | present | pass |
| CM-DEL-005 | test results, traceability, reused packages and licenses, assistance disclosure | `docs/evidence/test_results.txt`, this document; `docs/disclosure.md` (no third-party packages; tools and licences; AI assistance) | present | results done; **TO DO**: the author's statement in the disclosure |
| CM-DEL-006 | submission self-contained except approved tools | inspection: only Python, llc, gcc/binutils, make needed | — | pass |
| CM-CHG-001 | baseline is SRS 1.0; changes only by course amendment | developer report §10 lists open points for the instructor | — | pass (process) |
| CM-CHG-002 | optional features keep baseline; --capabilities reports them | no optional features; --capabilities says "none" | — | pass |
| CM-CHG-003 | every fixed compulsory defect gets a regression test | process: add a `pos/` or `neg/` test with each fix (e.g. `neg/crlf_position`, `neg/prototype_duplicate_parameter`, driver: missing llc shows the full command; every `pos/` test for the `align 16` fix, since without it llc 23.1.3 output does not assemble with GNU as) | — | followed for every fix so far (ongoing) |
