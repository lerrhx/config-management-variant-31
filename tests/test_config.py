"""Проверки грамматики, вычислений, примеров и запуска из консоли."""

import subprocess
import sys
import unittest
from pathlib import Path

import yaml


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from main import ConfigError, convert


def run_cli(source):
    """Запустить CLI с раздельным захватом потоков."""
    return subprocess.run(
        [sys.executable, "-X", "utf8", str(ROOT / "src" / "main.py")],
        input=source, capture_output=True, encoding="utf-8", check=False,
    )


class ConfigTests(unittest.TestCase):
    """Проверки конструкций варианта 31."""

    def test_numeric_literals(self):
        """Поддерживаются целые, дробные и экспоненциальные числа."""
        source = "({0, -17, 7., .25, -.25, 2e+3, -3E-2, 1.5e1})"
        result = yaml.safe_load(convert(source))
        self.assertEqual(result, [0, -17, 7., .25, -.25, 2000., -.03, 15.])
        self.assertIs(type(result[0]), int)
        self.assertIs(type(result[2]), float)

    def test_comments_and_nested_arrays(self):
        """Комментарии игнорируются внутри и вне массивов."""
        source = "*> начало\n({({}), ({1, *> строка\n({2})})}) *> конец"
        self.assertEqual(yaml.safe_load(convert(source)), [[], [1, [2]]])

    def test_constants_and_expressions(self):
        """Выражения работают в объявлениях и вложенных массивах."""
        source = (
            "const A = 5\n"
            "const B = ({$(A-2), $(A--2), $(A * -2)})\n"
            "const C = $(len(B) + min(B))\n"
            "({$(B), $(C), $(A+2*3), $((A+2)*3), $(10-3-2),"
            " $(min(3, A, len(B))), $(len(({8, 9})))})"
        )
        expected = [[3, 7, -10], -7, 11, 21, 5, 3, 2]
        self.assertEqual(yaml.safe_load(convert(source)), expected)

    def test_output_shapes(self):
        """Проверить пустой ввод, скаляр и несколько значений."""
        for source, expected in [
            ("const A = 2", []), ("", []), ("-2", -2), ("1\n2", [1, 2]),
        ]:
            with self.subTest(source=source):
                self.assertEqual(yaml.safe_load(convert(source)), expected)

    def test_syntax_errors(self):
        """Неверные формы и лишние токены отклоняются с координатами."""
        for source in [
            "({1 2})", "({1,})", "({1", "const lower = 1",
            "$(1 / 2)", "min()", "$(len())", "$(len(1, 2))",
            "A", "1e", "1e+", "$(2 + )", "[1, 2]",
        ]:
            with self.subTest(source=source):
                with self.assertRaisesRegex(ConfigError, "синтаксическая"):
                    convert(source)

    def test_evaluation_errors(self):
        """Проверить таблицу имён, типы аргументов и числовой диапазон."""
        for source, message in [
            ("$(A) const A = 1", "неизвестная константа"),
            ("const A = 1 const A = 2", "уже объявлена"),
            ("$(len(1))", "len"),
            ("$(min(({})))", "непустой"),
            ("$(min(({({1}), 2})))", "ожидалось число"),
            ("$(1 + ({2}))", "ожидалось число"),
            ("$(1e308 * 1e308)", "диапазон"),
        ]:
            with self.subTest(source=source):
                with self.assertRaisesRegex(ConfigError, message):
                    convert(source)

    def test_examples(self):
        """Все три примера дают описанное в README значение."""
        examples = {
            "weather": [[-3.5, 0, 2.5, 4.], 4, -3.5, -3.],
            "warehouse": [[12, 8, 24], 32, 27],
            "greenhouse": [[[3, 5], [2, 4]], 2, 10., [8, 6]],
        }
        for name, expected in examples.items():
            with self.subTest(name=name):
                path = ROOT / "examples" / f"{name}.cfg"
                self.assertEqual(
                    yaml.safe_load(convert(path.read_text(encoding="utf-8"))),
                    expected,
                )

    def test_cli_success(self):
        """При успехе YAML записывается только в stdout."""
        result = run_cli("({1, $(2*3)})")
        self.assertEqual(result.returncode, 0)
        self.assertEqual(result.stderr, "")
        self.assertEqual(yaml.safe_load(result.stdout), [1, 6])

    def test_cli_failure(self):
        """При ошибке YAML не печатается, процесс завершается с кодом 1."""
        result = run_cli("1\n({2 3})")
        self.assertEqual(result.returncode, 1)
        self.assertEqual(result.stdout, "")
        self.assertIn("строка 2", result.stderr)

