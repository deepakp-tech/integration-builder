"""Minimal JSONPath: ``$``, ``.key``, ``[*]`` and ``[n]``. A missing key yields no match."""

import re
from functools import cache
from typing import Any

_TOKEN = re.compile(r"\.([A-Za-z_][A-Za-z0-9_\-]*)|\[(\*|\d+)\]")


@cache
def compile_path(path: str) -> tuple[str | int, ...]:
    if not path.startswith("$"):
        raise ValueError(f"JSONPath must start with $: {path!r}")
    tokens: list[str | int] = []
    pos = 1
    while pos < len(path):
        m = _TOKEN.match(path, pos)
        if not m:
            raise ValueError(f"unsupported JSONPath {path!r} at {pos}")
        key, idx = m.groups()
        tokens.append(key if key is not None else ("*" if idx == "*" else int(idx)))
        pos = m.end()
    return tuple(tokens)


def has_wildcard(path: str) -> bool:
    return "*" in compile_path(path)


def find(doc: Any, path: str) -> list[Any]:
    current = [doc]
    for tok in compile_path(path):
        nxt: list[Any] = []
        for node in current:
            if tok == "*":
                if isinstance(node, list):
                    nxt.extend(node)
            elif isinstance(tok, int):
                if isinstance(node, list) and -len(node) <= tok < len(node):
                    nxt.append(node[tok])
            elif isinstance(node, dict) and tok in node:
                nxt.append(node[tok])
        current = nxt
    return current
