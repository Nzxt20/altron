"""21.12 аудит #99: единая граница данных перед отправкой в облачную модель.
@cloud_guard.guard("имя") на функцию, принимающую messages: секреты вырезаются, карты/паспорта (а в строгом режиме
все личные данные) заменяются токенами; в ответе токены возвращаются обратно. Работает и для генераторов (поток)."""
from __future__ import annotations

import functools
import inspect
import re

_TOK = re.compile(r"<[A-Z_0-9]{0,24}$")


def _find(args: tuple, kwargs: dict):
    for k in ("messages", "msgs"):
        if isinstance(kwargs.get(k), list):
            return k, kwargs[k]
    for i, a in enumerate(args):
        if isinstance(a, list) and a and isinstance(a[0], dict) and "role" in a[0]:
            return i, a
    return None, None


def clean(messages: list[dict], provider: str, model: str = "") -> tuple[list[dict], dict]:
    try:
        import security_plus
        return security_plus.boundary(messages, provider, model)
    except Exception:  # noqa: BLE001 — фильтр не должен ронять ответ; запасной путь — хотя бы вырезать секреты
        try:
            import security
            return [({**m, "content": security.redact(m["content"])} if isinstance(m.get("content"), str) else m)
                    for m in messages], {}
        except Exception:  # noqa: BLE001
            return messages, {}


def _unmask(text, mp: dict):
    if not mp or not isinstance(text, str):
        return text
    for tok, val in sorted(mp.items(), key=lambda kv: -len(kv[0])):
        text = text.replace(tok, val)
    return text


def guard(provider: str):
    def deco(fn):
        def prep(args, kwargs):
            where, msgs = _find(args, kwargs)
            if where is None:
                return args, kwargs, {}
            model = next((a for a in args if isinstance(a, str) and a and a != provider), "") if isinstance(where, int) else ""
            new, mp = clean(msgs, provider, model[:60])
            if isinstance(where, str):
                kwargs = {**kwargs, where: new}
            else:
                args = args[:where] + (new,) + args[where + 1:]
            return args, kwargs, mp

        if inspect.isgeneratorfunction(fn):
            @functools.wraps(fn)
            def gen(*args, **kwargs):
                args, kwargs, mp = prep(args, kwargs)
                if not mp:
                    yield from fn(*args, **kwargs)
                    return
                carry = ""
                for piece in fn(*args, **kwargs):
                    if not isinstance(piece, str):
                        yield piece
                        continue
                    carry = _unmask(carry + piece, mp)
                    m = _TOK.search(carry)          # недописанный токен «<CARD_» держим до следующего куска
                    out, carry = (carry[:m.start()], carry[m.start():]) if m else (carry, "")
                    if out:
                        yield out
                if carry:
                    yield carry
            return gen

        @functools.wraps(fn)
        def call(*args, **kwargs):
            args, kwargs, mp = prep(args, kwargs)
            return _unmask(fn(*args, **kwargs), mp)
        return call
    return deco
