"""Entrada/salida de consola desacoplada (inyectable en tests)."""

from __future__ import annotations

import sys
from collections.abc import Callable, Sequence
from typing import TextIO, TypeVar, overload

from samacademy.domain.errors import ValidationError

T = TypeVar("T")


class Console:
    def __init__(
        self,
        input_fn: Callable[[str], str] = input,
        out: TextIO | None = None,
        err: TextIO | None = None,
    ) -> None:
        self._input = input_fn
        self._out = out
        self._err = err

    def say(self, text: str = "") -> None:
        print(text, file=self._out or sys.stdout)

    def error(self, text: str) -> None:
        print(text, file=self._err or sys.stderr)

    def title(self, text: str) -> None:
        self.say()
        self.say(f"== {text} ==")

    @overload
    def ask(self, label: str, *, default: str | None = None) -> str: ...
    @overload
    def ask(self, label: str, parse: Callable[[str], T], *, default: str | None = None) -> T: ...
    def ask(self, label: str, parse: Callable[[str], object] | None = None, *, default: str | None = None) -> object:
        """Campo obligatorio: pregunta hasta obtener un valor válido según ``parse``."""
        return self._ask(label, parse, required=True, default=default)

    @overload
    def ask_optional(self, label: str) -> str | None: ...
    @overload
    def ask_optional(self, label: str, parse: Callable[[str], T]) -> T | None: ...
    def ask_optional(self, label: str, parse: Callable[[str], object] | None = None) -> object:
        """Campo opcional: una respuesta vacía devuelve ``None``."""
        return self._ask(label, parse, required=False, default=None)

    def _ask(self, label: str, parse: Callable[[str], object] | None, *, required: bool, default: str | None) -> object:
        if default is not None:
            suffix = f" [{default}]"
        else:
            suffix = "" if required else " (opcional)"
        while True:
            raw = self._input(f"{label}{suffix}: ").strip()
            if not raw and default is not None:
                raw = default
            if not raw:
                if not required:
                    return None
                self.say("  ✗ Este campo es obligatorio.")
                continue
            if parse is None:
                return raw
            try:
                return parse(raw)
            except ValidationError as exc:
                self.say(f"  ✗ {exc}")

    def confirm(self, label: str, default: bool = False) -> bool:
        hint = "S/n" if default else "s/N"
        while True:
            raw = self._input(f"{label} ({hint}): ").strip().lower()
            if not raw:
                return default
            if raw in {"s", "si", "sí", "y", "yes"}:
                return True
            if raw in {"n", "no"}:
                return False
            self.say("  ✗ Responde 's' o 'n'.")

    def choose(self, label: str, options: Sequence[tuple[T, str]]) -> T:
        for i, (_, text) in enumerate(options, start=1):
            self.say(f"  {i}) {text}")
        while True:
            raw = self._input(f"{label} [1-{len(options)}]: ").strip()
            if raw.isdigit() and 1 <= int(raw) <= len(options):
                return options[int(raw) - 1][0]
            self.say("  ✗ Opción no válida.")


def table(headers: Sequence[str], rows: Sequence[Sequence[object]]) -> str:
    cells = [[str(c) for c in headers]] + [[("" if c is None else str(c)) for c in r] for r in rows]
    widths = [max(len(row[i]) for row in cells) for i in range(len(headers))]
    lines = ["  ".join(c.ljust(w) for c, w in zip(row, widths, strict=True)).rstrip() for row in cells]
    lines.insert(1, "  ".join("-" * w for w in widths))
    return "\n".join(lines)
