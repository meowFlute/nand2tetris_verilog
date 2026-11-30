import re
import subprocess
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
DRIVER = ROOT / "scripts" / "hack-cc"
EMULATOR = ROOT / "emulator" / "hackemu"


class HackBackendSmokeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not DRIVER.is_file():
            raise RuntimeError(f"missing compiler driver: {DRIVER}")
        subprocess.run(
            ["make", "-C", str(ROOT / "emulator"), "hackemu"],
            check=True,
            stdout=subprocess.DEVNULL,
        )

    def run_sources(self, source_texts, max_cycles=1000000, extra_args=None):
        work = ROOT / "toolchain" / "tests"
        token = self._testMethodName
        extra_args = extra_args or []
        sources = [
            work / f".vbcc_hack_{token}_{index}.c"
            for index in range(len(source_texts))
        ]
        rom = work / f".vbcc_hack_{token}.hack"
        try:
            for source, text in zip(sources, source_texts):
                source.write_text(text)
            subprocess.run(
                [str(DRIVER), *(str(source) for source in sources),
                 *extra_args, "-o", str(rom)],
                check=True,
                capture_output=True,
                text=True,
            )
            result = subprocess.run(
                [str(EMULATOR), "-n", str(max_cycles), "-d", "R13", str(rom)],
                check=True,
                capture_output=True,
                text=True,
            )
            match = re.search(r"RAM\[\s*13\]\s*=\s*(-?\d+)", result.stdout)
            self.assertIsNotNone(match, result.stdout)
            self.assertTrue(Path(str(rom) + ".map").is_file())
            return int(match.group(1)) & 0xFFFF
        finally:
            for path in (*sources, rom, Path(str(rom) + ".map")):
                path.unlink(missing_ok=True)

    def run_source(self, source_text, max_cycles=1000000, extra_args=None):
        return self.run_sources([source_text], max_cycles, extra_args)

    def test_constant_returns_survive_assemble_and_execute(self):
        for expression, expected in (
            ("0", 0),
            ("42", 42),
            ("-1", 0xFFFF),
            ("-32768", 0x8000),
            ("0x8000", 0x8000),
            ("0xFFFF", 0xFFFF),
        ):
            with self.subTest(expression=expression):
                result = self.run_source(
                    f"int main(void) {{ return {expression}; }}\n"
                )
                self.assertEqual(result, expected)

    def test_local_arithmetic_and_bitwise_operations(self):
        cases = (
            ("a + b", 150),
            ("a - b", 30),
            ("a & b", 0x18),
            ("a | b", 0x7E),
            ("a ^ b", 0x66),
            ("~a", 0xFFA5),
            ("-a", 0xFFA6),
        )
        for expression, expected in cases:
            with self.subTest(expression=expression):
                source = (
                    "int main(void) { int a = 0x5A; int b = 0x3C; "
                    f"return {expression}; }}\n"
                )
                self.assertEqual(self.run_source(source), expected)

    def test_signed_and_unsigned_branches(self):
        cases = (
            (
                "int a = -32768; int b = 1; "
                "if (a < b) return 7; return 9;",
                7,
            ),
            (
                "unsigned int a = 0xFFFF; unsigned int b = 1; "
                "if (a > b) return 11; return 9;",
                11,
            ),
            (
                "int a = 5; int b = 3; if (a > b) return a - b; return b;",
                2,
            ),
        )
        for body, expected in cases:
            with self.subTest(source=body):
                self.assertEqual(
                    self.run_source(f"int main(void) {{ {body} }}\n"),
                    expected,
                )

    def test_shift_operations(self):
        source = (
            "int main(void) { int a = 3; unsigned int u = 0x8001; "
            "int s = -16; return (a << 3) + (u >> 1) + (s >> 2); }\n"
        )
        self.assertEqual(self.run_source(source), 24 + 0x4000 - 4)

    def test_unsigned_division_and_modulo(self):
        source = (
            "int main(void) { unsigned int a = 100; unsigned int b = 7; "
            "return (a / b) * 10 + (a % b); }\n"
        )
        self.assertEqual(self.run_source(source), 142)

    def test_signed_division_and_modulo(self):
        source = (
            "int main(void) { int a = -100; int b = 7; "
            "return (a / b) * 10 + (a % b); }\n"
        )
        self.assertEqual(self.run_source(source), 0xFF72)

    def test_signed_division_sign_edges(self):
        cases = (
            ("int a = -100; int b = 7; return a / b;", 0xFFF2),
            ("int a = 100; int b = -7; return a / b;", 0xFFF2),
            ("int a = -100; int b = -7; return a / b;", 14),
            ("int a = -100; int b = 7; return a % b;", 0xFFFE),
            ("int a = 100; int b = -7; return a % b;", 2),
            ("int a = -100; int b = -7; return a % b;", 0xFFFE),
        )
        for body, expected in cases:
            with self.subTest(source=body):
                self.assertEqual(
                    self.run_source(f"int main(void) {{ {body} }}\n"),
                    expected,
                )

    def test_division_by_zero_is_bounded(self):
        cases = (
            ("int a = 100; int b = 0; return a / b;", 0),
            ("unsigned int a = 100; unsigned int b = 0; return a % b;", 0),
            ("int a = -100; int b = 0; return a / b;", 0),
        )
        for body, expected in cases:
            with self.subTest(source=body):
                self.assertEqual(
                    self.run_source(f"int main(void) {{ {body} }}\n"),
                    expected,
                )

    def test_large_unsigned_division(self):
        source = (
            "int main(void) { unsigned int a = 0xFFFF; unsigned int b = 7; "
            "return (a / b) * 10 + (a % b); }\n"
        )
        self.assertEqual(self.run_source(source), 93621 & 0xFFFF)

    def test_32_bit_local_constants_add_and_compare(self):
        source = (
            "int main(void) { long x = 65535L + 1L; "
            "long y = 65536L; if (x == y) return 47; return 0; }\n"
        )
        self.assertEqual(self.run_source(source), 47)

    def test_32_bit_local_subtract_and_compare(self):
        source = (
            "int main(void) { long x = 65536L - 1L; "
            "long y = 65535L; if (x == y) return 48; return 0; }\n"
        )
        self.assertEqual(self.run_source(source), 48)

    def test_32_bit_global_constant(self):
        source = (
            "long value = 65537L; "
            "int main(void) { return value; }\n"
        )
        self.assertEqual(self.run_source(source), 1)

    def test_32_bit_function_parameter_and_return(self):
        source = (
            "long ident(long x) { return x; } "
            "int main(void) { long y = ident(65537L); return y; }\n"
        )
        self.assertEqual(self.run_source(source), 1)

    def test_16_bit_values_extend_correctly_to_long(self):
        cases = (
            (
                "int input(void) { return -1; } "
                "long widen(int x) { return x; } "
                "int main(void) { long y = widen(input()); "
                "if (y == -1L) return 61; return 0; }\n",
                61,
            ),
            (
                "unsigned int input(void) { return 65535U; } "
                "unsigned long widen(unsigned int x) { return x; } "
                "int main(void) { unsigned long y = widen(input()); "
                "if (y == 65535UL) return 62; return 0; }\n",
                62,
            ),
        )
        for source, expected in cases:
            with self.subTest(source=source):
                self.assertEqual(self.run_source(source), expected)

    def test_32_bit_ordered_comparisons(self):
        cases = (
            ("long x = 65537L; long y = 65536L; if (x > y) return 51; return 0;", 51),
            ("long x = 65535L; long y = 65536L; if (x < y) return 52; return 0;", 52),
            ("unsigned long x = 65537UL; unsigned long y = 65536UL; "
             "if (x >= y) return 53; return 0;", 53),
        )
        for body, expected in cases:
            with self.subTest(source=body):
                self.assertEqual(
                    self.run_source(f"int main(void) {{ {body} }}\n"),
                    expected,
                )

    def test_32_bit_unsigned_addition_and_subtraction_boundaries(self):
        source = (
            "long signed_add(long a, long b) { return a + b; } "
            "long signed_sub(long a, long b) { return a - b; } "
            "int main(void) { unsigned long a = 65535UL, b = 1UL, r; "
            "r = a + b; if (r != 65536UL) return 71; "
            "a = 0xFFFFFFFFUL; r = a + b; if (r != 0UL) return 72; "
            "a = 0xFFFFUL; b = 0xFFFFUL; "
            "r = a + b; if (r != 0x1FFFEUL) return 84; "
            "b = 1UL; "
            "a = 65536UL; r = a - b; if (r != 65535UL) return 73; "
            "a = 0UL; r = a - b; if (r != 0xFFFFFFFFUL) return 74; "
            "if (signed_add(-65536L, -1L) != -65537L) return 81; "
            "if (signed_sub(0L, 65536L) != -65536L) return 82; "
            "return 0; }\n"
        )
        self.assertEqual(self.run_source(source), 0)

    def test_32_bit_xor_updates_both_words(self):
        source = (
            "int main(void) { unsigned long a = 0xAAAA5555UL; "
            "unsigned long b = 0x0F0FF0F0UL; "
            "return (a ^ b) == 0xA5A5A5A5UL ? 79 : 0; }\n"
        )
        self.assertEqual(self.run_source(source), 79)

    def test_32_bit_function_arguments_preserve_both_words(self):
        source = (
            "unsigned long ident(unsigned long x) { return x; } "
            "unsigned long add(unsigned long a, unsigned long b) "
            "{ return a + b; } "
            "unsigned long increment(unsigned long x) "
            "{ x = x + 1UL; return x; } "
            "unsigned long mixed(unsigned int a, unsigned long b, "
            "unsigned int c) { return b + a + c; } "
            "int main(void) { "
            "if (ident(65535UL) != 65535UL) return 75; "
            "if (ident(65537UL) != 65537UL) return 76; "
            "if (add(2UL, 3UL) != 5UL) return 77; "
            "if (add(65535UL, 1UL) != 65536UL) return 78; "
            "if (increment(65535UL) != 65536UL) return 80; "
            "if (mixed(7U, 65536UL, 5U) != 65548UL) return 83; "
            "return 0; }\n"
        )
        self.assertEqual(self.run_source(source), 0)

    def test_unimplemented_function_pointers_are_rejected(self):
        work = ROOT / "toolchain" / "tests"
        cases = (
            "int target(void) { return 7; } "
            "int main(void) { int (*fp)(void) = target; return fp(); }\n",
            "int target(void) { return 7; } "
            "int (*fp)(void) = target; "
            "int main(void) { return 0; }\n",
        )
        for index, source_text in enumerate(cases):
            source = work / f".vbcc_hack_function_pointer_{index}.c"
            rom = work / f".vbcc_hack_function_pointer_{index}.hack"
            try:
                source.write_text(source_text)
                result = subprocess.run(
                    [str(DRIVER), str(source), "-o", str(rom)],
                    capture_output=True,
                    text=True,
                )
                self.assertNotEqual(result.returncode, 0)
                self.assertIn("function-pointer", result.stderr)
            finally:
                source.unlink(missing_ok=True)
                rom.unlink(missing_ok=True)
                Path(str(rom) + ".map").unlink(missing_ok=True)

    def test_unimplemented_float_operations_are_rejected(self):
        work = ROOT / "toolchain" / "tests"
        cases = (
            "float add(float a, float b) { return a + b; } "
            "int main(void) { return 0; }\n",
            "float widen(int x) { return x; } "
            "int main(void) { return 0; }\n",
        )
        for index, source_text in enumerate(cases):
            source = work / f".vbcc_hack_float_{index}.c"
            rom = work / f".vbcc_hack_float_{index}.hack"
            try:
                source.write_text(source_text)
                result = subprocess.run(
                    [str(DRIVER), str(source), "-o", str(rom)],
                    capture_output=True,
                    text=True,
                )
                self.assertNotEqual(result.returncode, 0)
                self.assertIn("floating-point", result.stderr)
            finally:
                source.unlink(missing_ok=True)
                rom.unlink(missing_ok=True)
                Path(str(rom) + ".map").unlink(missing_ok=True)

    def test_include_and_define_driver_options(self):
        work = ROOT / "toolchain" / "tests"
        header = work / "vbcc_hack_probe.h"
        try:
            header.write_text("#define HEADER_VALUE 37\n")
            source = (
                "#include \"vbcc_hack_probe.h\"\n"
                "#ifndef DEFINE_VALUE\n"
                "#error missing define\n"
                "#endif\n"
                "int main(void) { return HEADER_VALUE + DEFINE_VALUE; }\n"
            )
            self.assertEqual(
                self.run_source(
                    source,
                    extra_args=["-I" + str(work), "-DDEFINE_VALUE=4"],
                ),
                41,
            )
        finally:
            header.unlink(missing_ok=True)

    def test_compile_only_object_can_be_relinked(self):
        work = ROOT / "toolchain" / "tests"
        source = work / ".vbcc_hack_object.c"
        obj = work / ".vbcc_hack_object.o"
        rom = work / ".vbcc_hack_object.hack"
        try:
            source.write_text(
                "#ifndef OBJECT_VALUE\n"
                "#error missing define\n"
                "#endif\n"
                "int main(void) { return OBJECT_VALUE; }\n"
            )
            subprocess.run(
                [str(DRIVER), str(source), "-DOBJECT_VALUE=43",
                 "-c", "-o", str(obj)],
                check=True,
                capture_output=True,
                text=True,
            )
            result = subprocess.run(
                [str(DRIVER), str(obj), "-o", str(rom)],
                check=True,
                capture_output=True,
                text=True,
            )
            dump = subprocess.run(
                [str(EMULATOR), "-n", "1000000", "-d", "R13", str(rom)],
                check=True,
                capture_output=True,
                text=True,
            )
            match = re.search(r"RAM\[\s*13\]\s*=\s*(-?\d+)", dump.stdout)
            self.assertIsNotNone(match, dump.stdout)
            self.assertEqual(int(match.group(1)) & 0xFFFF, 43)
        finally:
            for path in (source, obj, rom, Path(str(rom) + ".map")):
                path.unlink(missing_ok=True)

    def test_loop_with_local_updates(self):
        source = (
            "int main(void) { int i = 0; int sum = 0; "
            "while (i < 5) { sum = sum + i; i = i + 1; } "
            "return sum; }\n"
        )
        self.assertEqual(self.run_source(source), 10)

    def test_stack_calls_and_more_than_four_arguments(self):
        source = (
            "int sum6(int a, int b, int c, int d, int e, int f) { "
            "return a+b+c+d+e+f; } "
            "int main(void) { return sum6(1,2,3,4,5,6); }\n"
        )
        self.assertEqual(self.run_source(source), 21)

    def test_recursive_factorial_and_fibonacci(self):
        cases = (
            (
                "int fact(int n) { if (n <= 1) return 1; "
                "return n * fact(n - 1); } "
                "int main(void) { return fact(6); }\n",
                720,
            ),
            (
                "int fib(int n) { if (n <= 1) return n; "
                "return fib(n - 1) + fib(n - 2); } "
                "int main(void) { return fib(10); }\n",
                55,
            ),
        )
        for source, expected in cases:
            with self.subTest(expected=expected):
                self.assertEqual(self.run_source(source), expected)

    def test_local_pointers_arrays_and_pointer_arguments(self):
        source = (
            "int read_value(int *p) { return *p; } "
            "int main(void) { int a[3]; a[0] = 7; int *p = &a[0]; "
            "p[1] = 8; return read_value(p) + a[1]; }\n"
        )
        self.assertEqual(self.run_source(source), 15)

    def test_global_initialized_zeroed_arrays_and_pointer_relocations(self):
        source = (
            "int seed = 7; int zero; int values[3] = {2, 4, 6}; "
            "int *selected = &values[1]; "
            "int main(void) { zero = seed + *selected; return zero; }\n"
        )
        self.assertEqual(self.run_source(source), 11)

    def test_uninitialized_global_and_16_bit_overflow(self):
        source = (
            "int uninitialized; "
            "int main(void) { int x = 32767; uninitialized = x + 1; "
            "return uninitialized + uninitialized; }\n"
        )
        self.assertEqual(self.run_source(source), 0)

    def test_repeated_calls_reuse_frame_without_data_collision(self):
        source = (
            "int bump(int n) { return n + 3; } "
            "int main(void) { int i = 0; int sum = 0; "
            "while (i < 20) { sum = bump(sum); i = i + 1; } "
            "return sum; }\n"
        )
        self.assertEqual(self.run_source(source), 60)

    def test_larger_multi_file_program(self):
        main_source = (
            "int add(int a, int b); int mul(int a, int b); "
            "int main(void) { int i = 0; int sum = 0; "
            "while (i < 5) { sum = sum + add(i, 1) + mul(i, 2); i = i + 1; } "
            "return sum; }\n"
        )
        helper_source = (
            "int add(int a, int b) { return a + b; } "
            "int mul(int a, int b) { return a * b; }\n"
        )
        self.assertEqual(self.run_sources([main_source, helper_source]), 35)

    def test_static_ram_collision_is_rejected(self):
        work = ROOT / "toolchain" / "tests"
        source = work / ".vbcc_hack_collision.asm"
        rom = work / ".vbcc_hack_collision.hack"
        try:
            source.write_text(
                ".var collision 241\n"
                "(main)\n"
                "@collision\n0;JMP\n"
            )
            result = subprocess.run(
                [str(ROOT / "scripts" / "hackasm.py"), "asm", str(source),
                 "-o", str(rom)],
                capture_output=True,
                text=True,
            )
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("reserved for the stack", result.stderr)
        finally:
            source.unlink(missing_ok=True)
            rom.unlink(missing_ok=True)

    def test_string_and_character_array_initialization(self):
        source = (
            "char msg[] = \"OK\"; "
            "int main(void) { return msg[1]; }\n"
        )
        self.assertEqual(self.run_source(source), 75)

    def test_static_initialized_array_and_zeroed_element(self):
        source = (
            "static int values[4] = {10, 20, 30}; "
            "int main(void) { return values[0] + values[1] "
            "+ values[2] + values[3]; }\n"
        )
        self.assertEqual(self.run_source(source), 60)

    def test_static_pointer_relocation(self):
        source = (
            "static int value = 23; static int *selected = &value; "
            "int main(void) { return *selected; }\n"
        )
        self.assertEqual(self.run_source(source), 23)

    def test_static_local_storage_persists_across_calls(self):
        source = (
            "int next(void) { static int value = 4; value = value + 1; "
            "return value; } "
            "int main(void) { return next() + next(); }\n"
        )
        self.assertEqual(self.run_source(source), 11)

    def test_multi_file_linking_with_external_global_and_static_names(self):
        main_source = (
            "extern int shared; int helper(void); "
            "static int value = 3; "
            "int main(void) { return shared + helper() + value; }\n"
        )
        helper_source = (
            "int shared = 20; static int value = 7; "
            "int helper(void) { return shared + value; }\n"
        )
        self.assertEqual(self.run_sources([main_source, helper_source]), 50)

    def test_unresolved_external_is_rejected(self):
        source = ROOT / "toolchain" / "tests" / ".vbcc_hack_missing.c"
        rom = ROOT / "toolchain" / "tests" / ".vbcc_hack_missing.hack"
        try:
            source.write_text(
                "int missing(void); "
                "int main(void) { return missing(); }\n"
            )
            result = subprocess.run(
                [str(DRIVER), str(source), "-o", str(rom)],
                capture_output=True,
                text=True,
            )
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("unresolved symbol 'missing'", result.stderr)
        finally:
            for path in (source, rom, Path(str(rom) + ".map")):
                path.unlink(missing_ok=True)


if __name__ == "__main__":
    unittest.main()
