"""The code runs on the oldest Python the package declares, with the dependencies it declares.

2026-12-21: README, pyproject and `paperfig doctor` said 3.10, the suite only ever ran on 3.13, and `paperfig` died
with a SyntaxError on 3.10 and 3.11 (a backslash inside an f-string expression); numpy was imported by the render path
and declared nowhere. Both are read off the sources here, so the check does not depend on which Pythons are installed.
"""
import ast
import io
import re
import sys
import tokenize
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
SHIPPED = sorted([*ROOT.glob("paperfig/**/*.py"), *ROOT.glob("scripts/*.py")])
PYPROJECT = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
FLOOR = tuple(int(n) for n in re.search(r'requires-python = ">=(\d+)\.(\d+)"', PYPROJECT).groups())
IMPORT_NAME = {"pillow": "PIL"}  # pip name → import name, where they differ


def new_fstring_syntax(src: str) -> list[str]:
    """What an f-string's {expression} holds that only Python 3.12+ parses: a backslash, the string's own quote, a
    comment, a line break in a single-quoted one. (Before 3.12 the parser itself refuses them on import.)"""
    if sys.version_info < (3, 12):
        return []
    bad, stack = [], []  # stack: [quote of the enclosing f-string, brace depth]
    for t in tokenize.generate_tokens(io.StringIO(src).readline):
        kind = tokenize.tok_name[t.type]
        if stack and stack[-1][1] and kind != "FSTRING_MIDDLE" and (
                "\\" in t.string or kind == "COMMENT"
                or kind in ("STRING", "FSTRING_START") and t.string.lstrip("rRbBfFuU").startswith(stack[-1][0])
                or kind == "NL" and len(stack[-1][0]) == 1):
            bad.append(f"line {t.start[0]}: {t.string.strip() or 'a line break'}")
        if kind == "FSTRING_START":
            stack.append([t.string.lstrip("rRbBfFuU"), 0])
        elif kind == "FSTRING_END":
            stack.pop()
        elif stack and kind == "OP" and t.string == "{":
            stack[-1][1] += 1
        elif stack and kind == "OP" and t.string == "}":
            stack[-1][1] -= 1
    return bad


@pytest.mark.skipif(sys.version_info < (3, 12), reason="older parsers refuse it themselves")
def test_the_fstring_check_sees_what_only_new_pythons_parse():
    assert new_fstring_syntax("f\"{'\\\\a' if x else 'b'}\"\n")
    assert new_fstring_syntax('f"{d["k"]}"\n')
    assert not new_fstring_syntax("f\"{d['k']}\\n {x:.2f} {{}}\"\n")


@pytest.mark.parametrize("path", SHIPPED, ids=lambda p: str(p.relative_to(ROOT)))
def test_sources_parse_on_the_declared_python(path):
    src = path.read_text(encoding="utf-8")
    ast.parse(src, feature_version=FLOOR)
    assert new_fstring_syntax(src) == []


MAINTAINER_ONLY = {"fitz"}  # kb.measure_density: re-measures the shipped density table, no run calls it


def third_party() -> set[str]:
    """Imports a run cannot do without: everything that is not standard, ours, or guarded by `except ImportError`."""
    names = set()
    for path in SHIPPED:
        tree = ast.parse(path.read_text(encoding="utf-8"))
        guarded = {id(n) for t in ast.walk(tree) if isinstance(t, ast.Try)
                   and any(isinstance(h.type, ast.Name) and h.type.id == "ImportError" for h in t.handlers)
                   for b in t.body for n in ast.walk(b)}
        for n in ast.walk(tree):
            if id(n) in guarded:
                continue
            if isinstance(n, ast.Import):
                names |= {a.name.split(".")[0] for a in n.names}
            elif isinstance(n, ast.ImportFrom) and not n.level and n.module:
                names.add(n.module.split(".")[0])
    local = {"paperfig"} | {p.stem for p in SHIPPED}
    return names - set(sys.stdlib_module_names) - local - MAINTAINER_ONLY


def test_every_third_party_import_is_declared_and_checked_by_doctor():
    deps = re.search(r"dependencies = \[(.*?)\]", PYPROJECT, re.S).group(1)
    declared = {re.match(r"[A-Za-z0-9_]+", d).group(0) for d in re.findall(r'"([^"]+)"', deps)}
    assert third_party() == {IMPORT_NAME.get(d.lower(), d) for d in declared}
    from paperfig.doctor import check
    assert declared <= {c["name"] for c in check()}
    for readme in ("README.md", "README.zh-CN.md"):
        line = re.search(r"^pip install (.+)$", (ROOT / readme).read_text(encoding="utf-8"), re.M).group(1)
        assert set(line.split()) == declared, readme
