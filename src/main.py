"""Преобразование учебного конфигурационного языка в YAML."""

import math
import operator
import sys
from pathlib import Path

import yaml
from lark import Lark, Transformer, UnexpectedInput, v_args
from lark.exceptions import VisitError


GRAMMAR = Path(__file__).with_name("config.lark").read_text(encoding="utf-8")
PARSER = Lark(
    GRAMMAR, parser="lalr", propagate_positions=True, maybe_placeholders=False
)
NO_OUTPUT = object()


class ConfigError(ValueError):
    """Ошибка вычисления или разбора конфигурации."""


def fail(meta, message):
    """Добавить координаты конструкции к сообщению об ошибке."""
    raise ConfigError(f"строка {meta.line}, столбец {meta.column}: {message}")


def numbers(meta, values):
    """Проверить, что операнды являются числами."""
    if any(not isinstance(value, (int, float)) for value in values):
        fail(meta, "ожидалось число")


def finite(meta, value):
    """Проверить, что результат представим конечным числом."""
    if isinstance(value, float) and not math.isfinite(value):
        fail(meta, "число выходит за допустимый диапазон")
    return value


def arithmetic(meta, operands, operation):
    """Вычислить бинарную числовую операцию."""
    numbers(meta, operands)
    try:
        result = operation(*operands)
    except OverflowError:
        fail(meta, "число выходит за допустимый диапазон")
    return finite(meta, result)


@v_args(meta=True)
class Evaluator(Transformer):
    """Вычисляет выражения в порядке чтения документа."""

    def __init__(self):
        """Создать таблицу констант для одного документа."""
        super().__init__()
        self.constants = {}

    def start(self, _meta, items):
        """Собрать значения верхнего уровня."""
        values = [item for item in items if item is not NO_OUTPUT]
        return values[0] if len(values) == 1 else values

    def declaration(self, meta, items):
        """Запомнить вычисленное значение константы."""
        name, value = items
        if name in self.constants:
            fail(meta, f"константа {name} уже объявлена")
        self.constants[name] = value
        return NO_OUTPUT

    def reference(self, meta, items):
        """Найти ранее объявленную константу."""
        (name,) = items
        if name not in self.constants:
            fail(meta, f"неизвестная константа {name}")
        return self.constants[name]

    def array(self, _meta, items):
        """Сохранить порядок элементов массива."""
        return items

    def number(self, meta, items):
        """Преобразовать литерал в целое или вещественное число."""
        (token,) = items
        if set(".eE").intersection(token):
            return finite(meta, float(token))
        try:
            return int(token)
        except ValueError:
            fail(meta, "слишком длинный целочисленный литерал")

    def evaluation(self, _meta, items):
        """Вернуть результат выражения."""
        return items[0]

    def add(self, meta, items):
        """Сложить числа."""
        return arithmetic(meta, items, operator.add)

    def subtract(self, meta, items):
        """Вычесть правый операнд из левого."""
        return arithmetic(meta, items, operator.sub)

    def multiply(self, meta, items):
        """Перемножить числа."""
        return arithmetic(meta, items, operator.mul)

    def length(self, meta, items):
        """Вычислить длину массива."""
        (value,) = items
        if not isinstance(value, list):
            fail(meta, "len() ожидает массив")
        return len(value)

    def minimum(self, meta, items):
        """Найти минимум массива или нескольких числовых аргументов."""
        values = items[0] if len(items) == 1 else items
        if not isinstance(values, list):
            values = items
        if not values:
            fail(meta, "min() ожидает непустой набор чисел")
        numbers(meta, values)
        return min(values)


class ConfigDumper(yaml.SafeDumper):
    """Представляет повторяющиеся массивы без YAML-якорей."""

    def ignore_aliases(self, _data):
        """Выводить одинаковые значения полностью."""
        return True


def convert(source):
    """Разобрать входной текст и вернуть YAML."""
    try:
        value = Evaluator().transform(PARSER.parse(source))
    except UnexpectedInput as error:
        line = error.line or 1
        column = error.column or 1
        context = error.get_context(source).rstrip()
        raise ConfigError(
            f"строка {line}, столбец {column}: синтаксическая ошибка\n"
            f"{context}"
        ) from error
    except VisitError as error:
        if isinstance(error.orig_exc, ConfigError):
            raise error.orig_exc from error
        raise
    return yaml.dump(value, Dumper=ConfigDumper, default_flow_style=True)


def main():
    """Прочитать stdin, записать YAML в stdout или ошибку в stderr."""
    try:
        result = convert(sys.stdin.read())
    except ConfigError as error:
        print(f"Ошибка: {error}", file=sys.stderr)
        return 1
    sys.stdout.write(result)
    return 0


if __name__ == "__main__":
    sys.exit(main())
