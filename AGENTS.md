# nand2tetris_verilog — notes for agents

The [nand2tetris](https://www.nand2tetris.org/) computer in **Verilog**, with Icarus Verilog
for simulation and Yosys for counting NAND gates and drawing schematics; and, as git
submodules, a C compiler, emulators, an operating system and a game for it. This
repository is the place where someone can get and test all of it.

The owner prefers **C** for tools. System: Ubuntu 26.04, Icarus Verilog 12.0, Yosys 0.52,
GCC, Python 3.14.

## Layout

| | |
|---|---|
| `rtl/chapter_N/` | the Verilog modules; `chapter_5/computer.v` is the whole machine |
| `test/chapter_N/` | a testbench `test_MODULE.v` for each |
| `src/chapter_4/` | assembly programs, assembled: Mult, Fill |
| `scripts/` | `generate_test.py` (testbench skeletons), `pick_module.sh` |
| `docs/` | [instruction set](docs/hack_language_spec.md), [hardware](docs/hack_hardware_spec.md) |
| `vim/` | syntax highlighting for `.hack`, `.hack.dis`, `.hasm` |
| [`hackcc/`](https://github.com/meowFlute/hackcc) | submodule: C89 and C99 compiler, assembler, binutils, [ABI](https://github.com/meowFlute/hackcc/blob/main/toolchain/docs/hack-c89-abi.md) |
| [`hackemu/`](https://github.com/meowFlute/hackemu) | submodule: hackemu, hackdbg (terminal debugger), hackgui |
| [`hackos/`](https://github.com/meowFlute/hackos) | submodule: HackOS |
| [`hack-games/`](https://github.com/meowFlute/hack-games) | submodule: Invaders, Pong, Hacktris, Snake, 2048, Robots, Chess |

**Each submodule has its own AGENTS.md. Read that before working in one.** They find each
other as `../NAME`, or by the variables `HACKCC` and `HACKEMU` that this Makefile exports.

## Commands

```sh
make help
make                        # build the testbenches
make run CHAPTER=3          # run one chapter's, with their output
make -j4 tools              # build the submodules (fetches them if missing)
make -j4 test               # test everything; also test-rtl, test-hackcc, test-hackemu, ...
make test-slow              # Fill on the gate-level computer: over ten minutes
make stats                  # NAND gates of every module
make show TOP=alu           # schematic; or make svg TOP=alu
make update                 # the newest commit of each submodule
hackcc/scripts/hackasm.py asm Mult.asm -o Mult.hack -g      # -g: debug map
hackcc/scripts/hack-cc prog.c     # every format; prog.asm and prog.hack are for the web IDE
hackemu/emulator/hackdbg prog.elf
hackcc/binutils/hack-objcopy prog.elf prog.mem              # then: vvp ... +hex=prog.mem
```

## Chapter Completion Status

| Chapter | Topic | Status |
|---------|-------|--------|
| 1 | Boolean Logic (gates, buses, MUX, DMUX) | ✅ Complete — all RTL + tests |
| 2 | Boolean Arithmetic (adders, ALU) | ✅ Complete — all RTL + tests |
| 3 | Sequential Logic (DFF, registers, RAM, PC) | ✅ Complete — all RTL + tests |
| 4 | Machine Language (Mult.asm, Fill.asm) | ✅ Complete — programs written + assembled |
| 5 | Computer Architecture (CPU, Memory, Computer) | ✅ Complete — runs Mult and Fill |
| 6 | Assembler | ✅ Complete — `hackcc/scripts/hackasm.py` (Python) |

## Hack Architecture Quick Reference

- **ROM:** 32K × 16-bit instruction memory (A- and C-instructions)
- **RAM:** 24577 words: data (0–16383), screen (16384–24575), keyboard (24576)
- **Registers:** A (address/value), D (data), PC (program counter)
- **Screen:** 512×256 monochrome, 32 words/row, LSB = leftmost pixel
- **Keyboard:** Single word at RAM[24576], read-only
- **A-instruction:** `0vvvvvvvvvvvvvvv` — loads 15-bit value into A
- **C-instruction:** `111accccccdddjjj` — comp/dest/jump

See [docs/hack_language_spec.md](docs/hack_language_spec.md) for the full ISA tables.

## Conventions

- **NAND is the primitive.** `nand_gate.v` wraps Verilog's `nand`; everything else in `rtl/` is
  built from gates, except `rom32k.v` and the memory cells of the large RAMs. Yosys
  treats it as a black box and counts it.
- `iverilog` finds modules by file name (`-y`), so one module per file, named like it.
- A testbench prints a line with `PASS`, and `FAIL` for a failure; `make test-rtl` looks for
  these words.
- hackgui's diagrams name the wires of `rtl/chapter_5`, `alu.v`, `add16.v` and `pc.v`. After renaming one, or
  changing the structure, change `hackemu/gui/chips.h` and `chips.c`; `make test-hackemu`
  compares them.

## Working with the submodules

- Commit and push in the submodule first, on its `main` (after `git submodule update` it
  is on no branch: `git checkout main`, `git pull`). Then `git add` the submodule here and commit.
- Before pushing here: `make -j4 test`, and `git submodule status` must show commits that are pushed.
- hackcc and hackemu have releases with packages for Linux, macOS and Windows, made by their
  workflows on GitHub; see *Releases* in their AGENTS.md. This repository has none.
- hackcc and hackemu share six files; `make test-shared` compares them.
- An earlier compiler of this project was based on vbcc, whose licence forbids publishing
  modified versions. Never commit vbcc, vasm or vlink code, patches or binaries here or in a
  submodule.
- Single branch, `main`; commits by topic.
