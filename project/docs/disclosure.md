# Disclosure of assistance and reused material

Required by EXT-009 and CM-DEL-005.

Author: Mariya Islam Eva. This is a one-person project; there are no other
team members. The part marked **TO DO** must be written by the author before
submission.

## Third-party libraries

None. The compiler and the test scripts use only the Python standard library.

## External tools (not part of the submission)

| Tool | Version tested | Licence | Used for |
|------|----------------|---------|----------|
| Python | 3.14.4 | PSF-2.0 | running `cminorcc` and the tests |
| LLVM `llc` | 23.1.3 | Apache-2.0 with LLVM exception | LLVM IR to assembly |
| gcc, GNU binutils | 15.2.0, 2.46 | GPL-3.0 | assembling `.s` and linking `.o` only |
| GNU make | 4.4.1 | GPL-3.0 | running the build and test targets |

## Copied material

- The SRS acceptance examples B.1 to B.4 are used unchanged as tests
  (`tests/pos/b1_*.cm` to `tests/pos/b4_*.cm`). Several negative tests follow
  the rows of the B.5 table.
- The grammar in user guide §5 is the SRS Appendix A grammar.

## AI assistance

I used Claude Code (Anthropic), an AI coding assistant, from 11 to 18
December 2026. Working from the SRS, it wrote the first version of the
compiler code (`cminor/`), the tests, the Makefile and the documents in
`docs/`, and ran the test suite.

On 17 and 18 December it also set up the toolchain on Ubuntu (WSL2), moved
the backend to the reference release llc 23.1.3, fixed the assembly problem
that release causes (`align 16`, developer report §6), added a regression
check, and wrote study notes for the walkthrough. The notes are not part of
the submission.

Near the end, the assistant ran the same edge-case programs through two other
students' compilers to compare behaviour against the SRS. No code was taken
from them. This found two defects in this compiler, which were fixed with
regression tests: a repeated parameter name in a prototype was accepted
(`tests/neg/prototype_duplicate_parameter.cm`), and the error for a missing
`llc` did not show the full command (driver check "missing llc shows the full
command").

**TO DO (author):** say in your own words how you reviewed, tested and
changed what the assistant produced, and anything you wrote yourself.

## Ownership

As the only author, I must be able to explain each compulsory stage: lexer,
parser and AST, semantic analysis, student IR, LLVM lowering and the driver
(CM-SCP-002, CM-VER-006). `docs/developer_report.md` describes each one with
code pointers.
