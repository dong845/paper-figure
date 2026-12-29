"""A LaTeX draft as the reader of its PDF sees it: inputs in place, commented-out text gone, the authors' own commands written out.

Twelve recent arXiv sources (2026-12-29): the authors' commands reached the analysis agents as they stand in the source — a method called only
`\\method`, 445 unknown commands in one chapter — and every heading with a brace in it was cut there."""
from __future__ import annotations

import re
import tempfile
import zipfile
from contextlib import contextmanager
from pathlib import Path

from .errors import PaperFigError

PASSES, MOST = 6, 400_000  # nesting of commands; a definition that grows past this many characters is left as it is
# commands LaTeX itself defines and a style file or a preamble sets again: what they do is layout
OWN = frozenset("""paragraph subparagraph section subsection subsubsection chapter part small footnotesize scriptsize tiny large normalsize
    times cdot arraystretch baselinestretch thefootnote thesection thesubsection thetable thefigure theequation today author title date
    maketitle includegraphics caption label ref cite citep citet item begin end input include""".split())


@contextmanager
def project(path: Path):
    """The folder (or file) to read: an Overleaf / arXiv .zip is unpacked into a temporary folder (members that would land
    outside it are refused) — its root, or its one top-level folder."""
    if path.suffix.lower() != ".zip":
        yield path
        return
    with tempfile.TemporaryDirectory() as tmp:
        dest = Path(tmp).resolve()
        try:
            with zipfile.ZipFile(path) as z:
                for m in z.infolist():
                    target = (dest / m.filename).resolve()
                    if target != dest and dest not in target.parents:
                        raise PaperFigError(f"archive member {m.filename!r} would land outside the extraction folder")
                z.extractall(dest)
        except zipfile.BadZipFile as e:
            raise PaperFigError(f"cannot read .zip {path}: {e}")
        top = [p for p in dest.iterdir() if not p.name.startswith(("__MACOSX", "."))]
        yield top[0] if len(top) == 1 and top[0].is_dir() else dest


def main_file(path: Path) -> Path:
    if path.is_file():
        return path
    cands = [p for p in path.glob("*.tex") if "\\documentclass" in p.read_text(encoding="utf-8", errors="replace")]
    if not cands:
        raise PaperFigError(f"no .tex file with \\documentclass in {path}")
    return sorted(cands, key=lambda p: -p.stat().st_size)[0]


def group(s: str, at: int) -> int:
    """Where the {…} that opens at `at` ends (the index after its closing brace), -1 when it never does."""
    depth, i = 0, at
    while i < len(s):
        c = s[i]
        if c == "\\":
            i += 1
        elif c == "{":
            depth += 1
        elif c == "}":
            depth -= 1
            if not depth:
                return i + 1
        i += 1
    return -1


def _strip_comments(s: str) -> str:
    s = re.sub(r"(?<!\\)%.*", "", s)
    return re.sub(r"\\begin\{comment\}.*?\\end\{comment\}|\\iffalse\b.*?\\fi\b", "", s, flags=re.S)


INPUT = re.compile(r"\\(?:input|include|subfile)\s*\{([^}]*)\}|\\input\s+([^\s{}\\]+)|\\(?:sub)?import\*?\s*\{([^}]*)\}\s*\{([^}]*)\}")


def resolve_inputs(path: Path, seen=None, root: Path | None = None, missing: list | None = None) -> str:
    """Inline \\input / \\include. LaTeX resolves them against the main file's folder (where it runs), not the
    including file's; the including file's folder is the fallback. An input that cannot be found is reported
    in `missing` — its text would silently be absent from the method text."""
    seen = seen if seen is not None else set()
    root = root or path.parent
    if path in seen:
        return ""
    seen.add(path)
    src = _strip_comments(path.read_text(encoding="utf-8", errors="replace"))

    def repl(m):
        name = (m[1] or m[2] or f"{(m[3] or '').rstrip('/')}/{m[4]}").strip()
        for base in dict.fromkeys((root, path.parent)):
            cand = base / name
            if not cand.is_file() and cand.suffix != ".tex":
                cand = cand.with_name(cand.name + ".tex")
            if cand.is_file():
                text = resolve_inputs(cand, seen, root, missing)
                return text.split("\\begin{document}", 1)[-1].split("\\end{document}", 1)[0]  # a subfile is a document of its own
        if missing is not None:
            missing.append(name)
        return ""

    return INPUT.sub(repl, src)


DEFINE = re.compile(r"\\(newcommand|renewcommand|providecommand|DeclareRobustCommand|DeclareMathOperator)\*?\s*(?:\{\s*\\([A-Za-z]+)\s*\}|\\([A-Za-z]+))"
                    r"\s*(?:\[(\d)\])?\s*(?:\[([^\]]*)\])?\s*(?=\{)|\\def\s*\\([A-Za-z]+)((?:#\d)*)\s*(?=\{)")


def definitions(src: str) -> tuple[dict, str]:
    """({command: (number of arguments, default of the first, body)}, the source without those definitions)."""
    out, cuts = {}, []
    at = 0
    while m := DEFINE.search(src, at):
        end = group(src, m.end())
        if end < 0:
            at = m.end()
            continue
        body, name = src[m.end() + 1:end - 1], m[2] or m[3] or m[6]
        at = end
        cuts.append((m.start(), end))
        if name in OWN or m[1] == "renewcommand" and name not in out or re.search(r"@|\\(?:begin|end|def|if|fi|expandafter|csname)", body):
            continue
        if m[1] == "DeclareMathOperator":
            body = f"\\operatorname{{{body}}}"
        out[name] = (int(m[4] or 0) or (m[7] or "").count("#"), m[5], body.strip())
    keep, pos = [], 0
    for a, b in cuts:
        keep.append(src[pos:a])
        pos = b
    return out, "".join(keep) + src[pos:]


def _write_out(src: str, defs: dict) -> str:
    call = re.compile(r"\\(" + "|".join(sorted(map(re.escape, defs), key=len, reverse=True)) + r")(?![A-Za-z])")
    out, pos = [], 0
    while m := call.search(src, pos):
        n, default, body = defs[m[1]]
        out.append(src[pos:m.start()])
        at, args = m.end(), []
        if default is not None:
            opt = re.match(r"\s*\[([^\]]*)\]", src[at:])
            args.append(opt[1] if opt else default)
            at += opt.end() if opt else 0
        while len(args) < n:
            gap = re.match(r"\s*", src[at:]).end()
            if src[at + gap:at + gap + 1] == "{" and (end := group(src, at + gap)) > 0:
                args.append(src[at + gap + 1:end - 1])
                at = end
            else:  # a single token: \x a, \x\alpha
                tok = re.match(r"\s*(\\[A-Za-z]+|[^\s{}])", src[at:])
                if not tok:
                    break
                args.append(tok[1])
                at += tok.end()
        if len(args) < n:  # used in a way this reader does not follow: left as the authors wrote it
            out.append(src[m.start():m.end()])
            pos = m.end()
            continue
        text = re.sub(r"#(\d)", lambda k: args[int(k[1]) - 1] if 0 < int(k[1]) <= len(args) else "", body)
        # a letter right after the command's text would join it: "\\R d" is ℝ and d, "\\eps\\alpha" stays two commands
        out.append(text + (" " if re.search(r"\\[A-Za-z]+$", text) and src[at:at + 1].isalpha() else ""))
        pos = at
    return "".join(out) + src[pos:]


def written_out(src: str) -> str:
    """The source with the authors' own commands replaced by what they stand for."""
    defs, body = definitions(src)
    defs = {k: v for k, v in defs.items() if not re.search(rf"\\{k}(?![A-Za-z])", v[2])}  # one that calls itself never ends
    for _ in range(PASSES if defs else 0):
        new = _write_out(body, defs)
        if new == body or len(new) > max(MOST, 3 * len(src)):
            break
        body = new
    return re.sub(r"\\xspace(?![A-Za-z])", "", body)


def source(path, missing: list | None = None) -> str:
    """The whole draft, from \\documentclass on: `path` a .tex file, its folder or a .zip."""
    with project(Path(path)) as p:
        return written_out(resolve_inputs(main_file(p), missing=missing))
