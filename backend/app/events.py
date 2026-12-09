"""Ponto único de notificação de alteração de dados (usado pelo backup)."""
from collections.abc import Callable

_ouvintes: list[Callable[[], None]] = []


def ao_alterar(fn: Callable[[], None]) -> None:
    _ouvintes.append(fn)


def alterado() -> None:
    for fn in _ouvintes:
        fn()
