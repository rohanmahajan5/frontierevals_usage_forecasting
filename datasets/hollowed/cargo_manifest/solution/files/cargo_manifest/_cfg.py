"""Normalisation of ``[target.<spec>]`` keys.

A spec is either a target triple (kept as written) or ``cfg(<expr>)``. The
expression is re-printed the way the ``cargo-platform`` crate prints it.
"""

from __future__ import annotations

from dataclasses import dataclass

from .errors import ManifestError


@dataclass
class _Tok:
    kind: str  # "ident", "str", "(", ")", ",", "="
    text: str


def _is_ident_start(ch: str) -> bool:
    return ch == "_" or (ch.isascii() and ch.isalpha())


def _is_ident_char(ch: str) -> bool:
    return ch == "_" or (ch.isascii() and ch.isalnum())


def _tokenize(text: str) -> list[_Tok]:
    toks: list[_Tok] = []
    i = 0
    n = len(text)
    while i < n:
        ch = text[i]
        if ch.isspace():
            i += 1
        elif ch in "(),=":
            toks.append(_Tok(ch, ch))
            i += 1
        elif ch == '"':
            end = text.find('"', i + 1)
            if end < 0:
                raise ManifestError(f"unterminated string in cfg expression `{text}`")
            toks.append(_Tok("str", text[i + 1 : end]))
            i = end + 1
        elif _is_ident_start(ch):
            j = i
            if text.startswith("r#", i) and i + 2 < n and _is_ident_start(text[i + 2]):
                j = i + 2
            while j < n and _is_ident_char(text[j]):
                j += 1
            toks.append(_Tok("ident", text[i:j]))
            i = j
        else:
            raise ManifestError(f"unexpected character `{ch}` in cfg expression `{text}`")
    return toks


class _Parser:
    def __init__(self, text: str) -> None:
        self.text = text
        self.toks = _tokenize(text)
        self.pos = 0

    def _peek(self) -> _Tok | None:
        return self.toks[self.pos] if self.pos < len(self.toks) else None

    def _fail(self, message: str) -> ManifestError:
        return ManifestError(f"failed to parse `{self.text}` as a cfg expression: {message}")

    def _expect(self, kind: str) -> None:
        tok = self._peek()
        if tok is None or tok.kind != kind:
            found = "end of expression" if tok is None else f"`{tok.text}`"
            raise self._fail(f"expected `{kind}`, found {found}")
        self.pos += 1

    def parse_all(self) -> str:
        out = self.expr()
        if self._peek() is not None:
            raise self._fail("unexpected content found after cfg expression")
        return out

    def expr(self) -> str:
        tok = self._peek()
        if tok is None:
            raise self._fail("expected start of a cfg expression, but cfg expression ended")
        if tok.kind != "ident":
            raise self._fail(f"expected identifier, found `{tok.text}`")
        self.pos += 1
        nxt = self._peek()
        if tok.text in ("all", "any", "not"):
            if nxt is None or nxt.kind != "(":
                raise self._fail("expected `(`, but cfg expression ended" if nxt is None else f"expected `(`, found `{nxt.text}`")
            self.pos += 1
            if tok.text == "not":
                inner = self.expr()
                self._expect(")")
                return f"not({inner})"
            items: list[str] = []
            while True:
                nxt = self._peek()
                if nxt is not None and nxt.kind == ")":
                    self.pos += 1
                    break
                items.append(self.expr())
                nxt = self._peek()
                if nxt is not None and nxt.kind == ",":
                    self.pos += 1
                elif nxt is not None and nxt.kind == ")":
                    continue
                else:
                    raise self._fail("expected `)` or `,`")
            return f"{tok.text}({', '.join(items)})"
        if nxt is not None and nxt.kind == "=":
            self.pos += 1
            value = self._peek()
            if value is None or value.kind != "str":
                raise self._fail("expected a string")
            self.pos += 1
            return f'{tok.text} = "{value.text}"'
        return tok.text


def normalize_target(spec: str) -> str:
    """Return the ``target`` string ``cargo metadata`` reports for a target key."""
    if spec.startswith("cfg(") and spec.endswith(")"):
        return f"cfg({_Parser(spec[4:-1]).parse_all()})"
    for ch in spec:
        if not (ch.isalnum() or ch in "_-."):
            raise ManifestError(f"invalid character {ch!r} in target name `{spec}`")
    return spec
