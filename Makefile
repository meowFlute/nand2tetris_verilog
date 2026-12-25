SHELL := /bin/bash

CC    = iverilog
FLAGS = -g2012

RTL_ROOT  = rtl
TEST_ROOT = test
BUILD_DIR = build
STATS_DIR = $(BUILD_DIR)/stats

# --- Discovery ---------------------------------------------------------------
RTL_DIRS     = $(sort $(wildcard $(RTL_ROOT)/chapter_*))
CHAPTERS     = $(sort $(patsubst $(TEST_ROOT)/chapter_%,%,$(wildcard $(TEST_ROOT)/chapter_*)))
RTL_SRCS     = $(wildcard $(RTL_ROOT)/chapter_*/*.v)
TEST_SRCS    = $(wildcard $(TEST_ROOT)/chapter_*/*.v)

# test/chapter_1/test_and_gate.v -> build/chapter_1/test_and_gate
SIM_BINARIES = $(patsubst $(TEST_ROOT)/%.v,$(BUILD_DIR)/%,$(TEST_SRCS))
CH_BINS      = $(filter $(BUILD_DIR)/chapter_$(CHAPTER)/%,$(SIM_BINARIES))

# iverilog finds modules by filename in these dirs
IV_LIBS = $(addprefix -y ,$(RTL_DIRS))

# --- Synthesis (yosys) settings ----------------------------------------------
NAND_SRC   = $(RTL_ROOT)/chapter_1/nand_gate.v
MODULES    = $(filter-out nand_gate,$(basename $(notdir $(RTL_SRCS))))
YS_LIBDIRS = $(addprefix -libdir ,$(RTL_DIRS))
YS_FLAT    = flatten -noscopeinfo; rename -hide w:*; rename -hide c:*; opt_clean -purge
# $(call ys_read,<module>): black-box nand, read the top, auto-load the rest
ys_read    = read_verilog -lib $(NAND_SRC); \
             read_verilog $(firstword $(wildcard $(RTL_ROOT)/chapter_*/$(1).v)); \
             hierarchy $(YS_LIBDIRS) -top $(1)

# --- Simulation --------------------------------------------------------------
all: $(SIM_BINARIES)

# --- Compiler, emulators, operating system, games ----------------------------
# Repositories of their own, included as git submodules.
SUBMODULES = hackcc hackemu hackos hack-games
export HACKCC  = $(CURDIR)/hackcc
export HACKEMU = $(CURDIR)/hackemu
export HACK_EMULATOR = $(HACKEMU)/emulator
export HACK_RTL = $(CURDIR)/$(RTL_ROOT)

hackcc/Makefile:
	git submodule update --init

hackcc: hackcc/Makefile
	$(MAKE) -C hackcc
hackemu: hackcc/Makefile
	$(MAKE) -C hackemu
hackos hack-games: hackcc hackemu
	$(MAKE) -C $@
tools: $(SUBMODULES)

# The newest commit of each; `git commit` then records them here. Their own submodules
# (mcu-max in hack-games) stay at the commit that they name.
update:
	git submodule update --init --remote
	git submodule foreach -q 'git submodule update --init'

# --- Tests -------------------------------------------------------------------
test: test-rtl test-shared $(SUBMODULES:%=test-%)

# One target for each testbench, so that `make -j4 test-rtl` runs four at a time.
# test_computer_Fill runs a program for 370,000 cycles, gate by gate: over ten minutes.
SLOW = $(BUILD_DIR)/chapter_5/test_computer_Fill
FAST = $(filter-out $(SLOW),$(SIM_BINARIES))

test-rtl: $(FAST:%=%.log)
	@echo "$(words $(FAST)) Verilog testbenches passed; make test-slow runs $(notdir $(SLOW))"

test-slow: $(SLOW:%=%.log)
	@echo "$(notdir $(SLOW)) passed"

%.log: %
	@./$< > $@.tmp 2>&1 && ! grep -q FAIL $@.tmp && grep -q PASS $@.tmp || \
		{ cat $@.tmp; echo "$< failed"; exit 1; }
	@mv $@.tmp $@

# hackcc and hackemu both have the code that reads debug information.
test-shared: hackcc/Makefile
	@for f in hackelf.c hackelf.h hackmap.c hackmap.h hackvar.c hackvar.h; do \
		cmp hackcc/binutils/lib/$$f hackemu/emulator/$$f || exit 1; \
	done

$(SUBMODULES:%=test-%): test-%: tools
	$(MAKE) -C $* test

# Only the testbench is named; iverilog pulls in what it needs via -y.
# Depends on all RTL for simplicity (cheap at this scale).
$(BUILD_DIR)/%: $(TEST_ROOT)/%.v $(RTL_SRCS)
	@mkdir -p $(@D)
	@echo "Compiling $@..."
	$(CC) $(FLAGS) $(IV_LIBS) -o $@ $<

# make run CHAPTER=1   (or no CHAPTER for a picklist)
run:
ifeq ($(CHAPTER),)
	@PS3="Chapter to test: "; \
	select c in $(CHAPTERS); do \
		[ -n "$$c" ] && $(MAKE) --no-print-directory run CHAPTER=$$c; break; \
	done
else
	@$(MAKE) --no-print-directory $(CH_BINS)
	@for bin in $(CH_BINS); do \
		echo "=== Running $$bin ==="; \
		./$$bin || exit 1; \
	done
endif

# --- Synthesis targets -------------------------------------------------------
stats:
	@mkdir -p $(STATS_DIR)
	@printf "%-24s %s\n" MODULE NANDS
	@for m in $(MODULES); do \
		yosys -q -p "read_verilog -lib $(NAND_SRC); \
			read_verilog $$(echo $(RTL_ROOT)/chapter_*/$$m.v); \
			hierarchy $(YS_LIBDIRS) -top $$m; $(YS_FLAT); \
			tee -o $(STATS_DIR)/$$m.txt stat" >/dev/null 2>&1; \
		printf "%-24s %s\n" $$m "$$(awk '/^ +nand_gate +[0-9]+/{n=$$2} END{print n+0}' $(STATS_DIR)/$$m.txt)"; \
	done

show:
ifeq ($(TOP),)
	@m=$$(scripts/pick_module.sh $(RTL_ROOT)) && $(MAKE) --no-print-directory show TOP=$$m
else
	PYTHONWARNINGS=ignore yosys -p "$(call ys_read,$(TOP)); $(YS_FLAT); stat; show -notitle -stretch $(TOP)"
endif

svg:
ifeq ($(TOP),)
	@m=$$(scripts/pick_module.sh $(RTL_ROOT)) && $(MAKE) --no-print-directory svg TOP=$$m
else
	@mkdir -p $(BUILD_DIR)
	PYTHONWARNINGS=ignore yosys -q -p "$(call ys_read,$(TOP)); $(YS_FLAT); show -format svg -viewer none -prefix $(BUILD_DIR)/$(TOP)"
endif

synth: stats

help:
	@echo "make                 build all testbenches"
	@echo "make run [CHAPTER=n] build and run one chapter (picklist if omitted)"
	@echo "make tools           build the compiler, emulators, HackOS and games (submodules)"
	@echo "make test            run every test; or make test-rtl, test-hackcc, test-hackemu,"
	@echo "                     test-hackos, test-hack-games"
	@echo "make test-slow       the full computer running Fill, gate by gate (over 10 minutes)"
	@echo "make update          take the newest commit of each submodule"
	@echo "make stats           NAND count for every module (no GUI)"
	@echo "make show [TOP=m]    schematic for one module (picklist if omitted)"
	@echo "make svg [TOP=m]     write build/<m>.svg (picklist if omitted)"
	@echo "make clean           remove build dir and VCD files"

clean:
	rm -rf $(BUILD_DIR) *.vcd

.PHONY: all run tools update test test-rtl test-slow test-shared $(SUBMODULES) $(SUBMODULES:%=test-%) stats show svg synth help clean
