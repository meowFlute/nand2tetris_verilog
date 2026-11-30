# Hack C89 implementation status and roadmap

**As of:** 2026-11-29
**Status:** Prototype subset; target ABI is prospective.

This page separates the intended C89 ABI from behavior already demonstrated
by the compiler. See [the ABI](hack-c89-abi.md) and
[conformance profile](c89-conformance.md) for target requirements.

## Last known validation

The last recorded full validation passed:

- 35 emulator tests;
- 37 vbcc-to-Hack compiler integration tests;
- `git diff --check`.

These tests cover a useful subset; they do not establish C89 conformance. The
latest full test run includes the IC-audit regressions documented below.

## Demonstrated implementation

- Hack backend in `~/vbcc/machines/hack/machine.c`, built serially for
  `TARGET=hack`.
- 16-bit `char`/`short`/`int` and data pointers; upward-growing stack with
  `SP` in RAM[0], `LCL` in RAM[1], and stack starting at 256.
- Function prologue/epilogue, direct calls, single-word arguments, recursion,
  nested calls, and six-argument tests.
- 16-bit arithmetic/bitwise operations, unary minus/complement, signed and
  unsigned comparisons, shifts, multiplication, division, and modulo.
- Global/static storage, arrays, zero-fill, scalar initializers, strings, and
  simple data-pointer relocations.
- Multi-translation-unit compilation/linking, translation-unit-local
  namespacing, and unresolved-symbol rejection.
- `scripts/hack-cc` has incremental `-I`, `-D`, `-c`, and `-o` support.
- Partial two-word `long`: constants, add/subtract, bitwise operations,
  equality/ordered comparisons, 32-to-16 conversion, and basic parameter and
  return paths. Carry/borrow boundaries and multiword argument offsets have
  focused coverage. This is not complete `long` support.

The current return convention uses RAM[13] for one-word results and RAM[13]
(low)/RAM[9] (high) for tested two-word results. The current assembler/driver
uses textual vbcc assembly for `-c` artifacts, not a conventional relocatable
object format.

## Major target gaps

- Complete all C89 integer operations, conversions, diagnostics, ranks, and
  edge cases for 32-bit `long`; multiplication, division, modulo, shifts, and
  unary 32-bit operations remain unimplemented.
- Implement binary32/binary64 soft-float operations, conversions, constants,
  comparisons, ABI arguments/returns, and exact `float.h` values.
- Implement full C89 object semantics: structs/unions, by-value aggregates,
  bit-fields, enums, `sizeof`, casts, qualifiers/`volatile`, pointer arithmetic,
  function pointers, `switch`, `goto`, and complete initializers.
- Implement the selected right-to-left variadic ABI and `<stdarg.h>`.
- Implement encoded function-pointer values, relocations, null checks, and
  indirect calls; these paths now fail explicitly instead of jumping to an
  unencoded ROM address.
- Complete register-slot and frame handling to satisfy the documented
  caller-clobber/reentrancy rules. The target ABI does not maintain an `ARG`
  register; parameter addresses are compile-time offsets from `LCL`.
- Implement static function-pointer relocations using ROM-address-plus-one.
- Verify vbcc's C89 diagnostics and minimum translation limits with focused
  tests rather than reimplementing frontend checks in the driver. Expand the
  driver/linker for its own responsibilities: deterministic symbol handling,
  ROM/RAM bounds, relocations, and the selected startup ABI.
- Preserve C file/line locations through compilation and linking so `.hack.map`
  can map ROM PCs to C source instead of the combined generated assembly
  (`<stdin>`); update the assembler/debugger to consume that metadata.
- Implement the required freestanding C89 headers and conformance macros.
- Implement `libhack` headers/functions, MMIO objects, screen console, and
  allocator with the specified collision behavior.
- Add target-format arithmetic tests, C89 language/diagnostic/translation-limit
  tests, linker resource-bound tests, and compiler-to-ROM tests for every
  standard feature as it is completed. Differential tests must avoid undefined
  behavior; use an independent host model for 32-bit integer arithmetic and a
  target-format reference (or Berkeley TestFloat where practical) for
  floating-point.

## Immediate engineering sequence

1. Continue auditing all `machine.c` IC cases, especially scratch-slot liveness
   across nested expressions and calls.
2. Finalize the call-frame and variadic rules, including hidden result pointers
   and parameter offsets from `LCL`; verify recursion, caller cleanup, and
   reentrancy.
3. Prioritize usable C object/control-flow features: structs and unions,
   aggregate copies/results, function pointers, `switch`, and static
   initialization.
4. Complete 32-bit `long` multiplication, division, modulo, shifts, and unary
   operations with end-to-end boundary tests, excluding undefined cases from
   differential comparisons.
5. Add selective runtime-helper linking and measure ROM use before implementing
   soft-float; then implement soft-float and the `float.h` values with
   target-format reference tests.
6. Add the freestanding headers, `libhack`, startup/linker checks, and C89
   conformance gates. Verify vbcc's diagnostics and translation limits with
   tests; keep driver checks focused on linking and target-specific limits.
7. Carry source file/line metadata through `vbcc` and `hack-cc`, then emit C
   source locations in `.hack.map` for the TUI debugger.

## Recent IC-audit fixes

- Corrected 32-bit addition carry propagation, subtraction borrow propagation,
  and XOR storage across both words.
- Corrected two-word parameter addressing and stores using the call frame.
- Added compiler diagnostics for floating-point arithmetic/conversions and
  function-pointer values/calls that are not implemented, preventing silent
  integer lowering or invalid ROM jumps.
- Added ROM-execution coverage for unsigned wrap/carry/borrow, signed
  multiword arithmetic, XOR, mixed-width multiword arguments, and explicit
  rejection of unsupported floating-point/function-pointer paths.

All work remains local. Do not commit, push, reset, or revert workspace
changes.
