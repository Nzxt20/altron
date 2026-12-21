"""Согласование числа и слова для голосовых ответов: pl(1, "файл", "файла", "файлов") → «1 файл».
21.12 bug-hunt: ответы звучали «1 файлов», «Фокус на 21 минут», «2 раз»."""
from __future__ import annotations


def word(n, one: str, few: str, many: str) -> str:
    try:
        k = abs(int(n))
    except (TypeError, ValueError):
        return many
    if k % 100 in (11, 12, 13, 14):
        return many
    return one if k % 10 == 1 else few if k % 10 in (2, 3, 4) else many


def pl(n, one: str, few: str, many: str) -> str:
    return f"{n} {word(n, one, few, many)}"


def selftest() -> bool:
    return (pl(1, "файл", "файла", "файлов") == "1 файл" and pl(3, "файл", "файла", "файлов") == "3 файла"
            and pl(11, "файл", "файла", "файлов") == "11 файлов" and pl(21, "раз", "раза", "раз") == "21 раз"
            and pl(22, "раз", "раза", "раз") == "22 раза" and pl(0, "письмо", "письма", "писем") == "0 писем")


if __name__ == "__main__":
    print(selftest())
