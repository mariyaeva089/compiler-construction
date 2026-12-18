PYTHON ?= python3
LLC ?= llc
CC = ./cminorcc
TRACE_SRC ?= tests/pos/sum_of_factorials.cm
TRACE_DIR = build/trace
EVIDENCE = docs/evidence

.PHONY: all tools test fuzz trace evidence clean

# Nothing to compile: cminorcc is a Python program. This just checks it runs.
all:
	@chmod +x cminorcc
	@$(CC) --version

# Record the versions of every tool used (CM-VER-004).
tools:
	@$(PYTHON) --version
	@$(LLC) --version | grep -i 'llvm version'
	@gcc --version | head -n 1
	@as --version | head -n 1

test: all
	$(PYTHON) tests/run_tests.py

fuzz: all
	$(PYTHON) tests/fuzz.py

# Every stage for one program: source -> tokens -> AST -> symbols -> IR ->
# LLVM IR -> assembly -> object -> executable -> exit status (CM-SCP-006).
trace: all
	@mkdir -p $(TRACE_DIR)
	cp $(TRACE_SRC) $(TRACE_DIR)/program.cm
	$(CC) --dump-tokens  $(TRACE_DIR)/program.cm > $(TRACE_DIR)/1_tokens.txt
	$(CC) --dump-ast     $(TRACE_DIR)/program.cm > $(TRACE_DIR)/2_ast.txt
	$(CC) --dump-symbols $(TRACE_DIR)/program.cm > $(TRACE_DIR)/3_symbols.txt
	$(CC) --dump-ir      $(TRACE_DIR)/program.cm > $(TRACE_DIR)/4_ir.txt
	$(CC) --emit-backend-ir $(TRACE_DIR)/program.cm -o $(TRACE_DIR)/5_program.ll
	$(CC) $(TRACE_DIR)/program.cm -o $(TRACE_DIR)/6_program.s
	gcc -c $(TRACE_DIR)/6_program.s -o $(TRACE_DIR)/7_program.o
	gcc -no-pie $(TRACE_DIR)/7_program.o -o $(TRACE_DIR)/8_program
	@$(TRACE_DIR)/8_program; echo "exit status $$?" | tee $(TRACE_DIR)/9_exit_status.txt

# Text evidence for the submission (CM-DEL-004, CM-DEL-005): the trace, the
# full test and fuzz log with tool versions, and every negative diagnostic.
evidence: trace
	@mkdir -p $(EVIDENCE)
	cp $(TRACE_DIR)/program.cm $(TRACE_DIR)/[1-6]_* $(TRACE_DIR)/9_exit_status.txt $(EVIDENCE)/
	{ date -u; echo; $(MAKE) -s tools; echo; \
	  $(PYTHON) tests/run_tests.py -v; echo; $(PYTHON) tests/fuzz.py; } > $(EVIDENCE)/test_results.txt 2>&1
	for f in tests/neg/*.cm; do echo "> ./cminorcc --check $$f"; ./cminorcc --check $$f; \
	  echo "exit status $$?"; echo; done > $(EVIDENCE)/diagnostics.txt 2>&1
	@echo "evidence written to $(EVIDENCE)/"

clean:
	rm -rf build tests/fuzz_failures
	find . -name __pycache__ -type d -exec rm -rf {} +
