"""Paper vs code: where the draft analysis and the code analysis disagree about the method.

It never decides which side is right — the author does. It lists each difference with both sides' evidence: a part
only one side has, a flow the paper states that the code does not connect (or the reverse), a flow the code makes
conditional on a flag the paper never mentions, and the code analyst's open questions. The MARS blind run
(2026-12-12) found such a difference only by chance: the code re-encodes the semantic frames only when
`semantic_early_norms` is set, while the paper describes the re-encoding as the method.

Both analyses share component ids (the code analyst reuses the draft's), so the comparison is mechanical.
"""
from __future__ import annotations

import hashlib
import json
from collections import deque
from pathlib import Path

from .errors import PaperFigError

DRAWN_ROLES = ("proposed", "reused")  # parts a figure draws; io / data / loss / op are judged through the flows


def _load(path) -> dict:
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        raise PaperFigError(f"cannot read {path}: {e}") from e


def _ev(item) -> str:
    """Evidence of an analysis item: the paper's quote or the code's file:line."""
    p = (item or {}).get("provenance") or {}
    if p.get("file"):
        return f"{p['file']}:{p.get('line', '?')} `{str(p.get('excerpt', ''))[:90]}`"
    if p.get("quote"):
        return f"{p.get('ref', '')} “{str(p['quote'])[:110]}”".strip()
    return ""


def _comps(an: dict) -> list[dict]:
    """Components with a string id; anything else is the analysis validator's to report, not a crash here."""
    cs = an.get("components") if isinstance(an, dict) else None
    return [c for c in cs or [] if isinstance(c, dict) and isinstance(c.get("id"), str) and c["id"]]


def _flows(an: dict) -> list[dict]:
    fs = an.get("data_flow") if isinstance(an, dict) else None
    return [e for e in fs or [] if isinstance(e, dict) and isinstance(e.get("from"), str) and isinstance(e.get("to"), str)
            and e["from"] and e["to"]]


class _Flow:
    """The data flow of one analysis over component ids. A part stands for its block and its own parts (a flow into
    a block reaches its parts; a flow out of a part leaves its block), but a path must follow at least one real
    data-flow edge — two parts of one block are not connected merely by sharing it."""

    def __init__(self, an: dict):
        self.parent = {c["id"]: c.get("parent") for c in _comps(an)}
        self.kids: dict = {}
        for c, p in self.parent.items():
            if p:
                self.kids.setdefault(p, set()).add(c)
        self.adj: dict = {}
        for e in _flows(an):
            self.adj.setdefault(e["from"], set()).add(e["to"])

    def _family(self, x: str) -> set:
        out, up = {x}, self.parent.get(x)
        while up and up not in out:
            out.add(up)
            up = self.parent.get(up)
        todo = [x]
        while todo:
            for k in self.kids.get(todo.pop(), ()):
                if k not in out:
                    out.add(k)
                    todo.append(k)
        return out

    def reaches(self, a: str, b: str) -> bool:
        target = self._family(b)
        seen, todo = set(), deque(self._family(a))
        while todo:
            x = todo.popleft()
            for y in self.adj.get(x, ()):  # a real edge followed: only now may the target count as reached
                if y in target:
                    return True
                if y not in seen:
                    seen.add(y)
                    todo.append(y)
        return False


def compare(draft_path, code_path) -> list[dict]:
    """[{severity, kind, ids, message, paper, code}] — warn: the author must say which is the method; info: worth
    knowing (the code splits a part, the paper's part is not in the code snapshot)."""
    d, c = _load(draft_path), _load(code_path)
    dcomp = {x["id"]: x for x in _comps(d)}
    ccomp = {x["id"]: x for x in _comps(c)}
    dflow, cflow = _Flow(d), _Flow(c)
    out = []
    for cid, x in dcomp.items():
        if cid not in ccomp and x.get("role") in DRAWN_ROLES:
            out.append({"severity": "warn" if x.get("role") == "proposed" else "info", "kind": "paper-only-part",
                        "ids": [cid], "message": f"the paper has '{x.get('name', cid)}' ({x.get('role')}); the code "
                        "analysis found no part for it", "paper": _ev(x), "code": ""})
    for cid, x in ccomp.items():
        if cid not in dcomp:
            out.append({"severity": "info", "kind": "code-only-part", "ids": [cid],
                        "message": f"the code has '{x.get('paper_name') or cid}', which the paper does not name "
                        "(often a split of one of its parts)", "paper": "", "code": _ev(x)})
    for e in _flows(d):
        a, b = e["from"], e["to"]
        if a in ccomp and b in ccomp and not cflow.reaches(a, b):
            out.append({"severity": "warn", "kind": "flow-missing-in-code", "ids": [a, b],
                        "message": f"the paper says {a} → {b}; the code connects no path from {a} to {b}",
                        "paper": _ev(e), "code": ""})
    conditional: dict = {}
    for e in _flows(c):
        a, b = e["from"], e["to"]
        label = str(e.get("label") or "").strip()
        if label.lower().startswith("if ") and ":" in label:  # agents/code-analyst.md: "if <flag>: …" / "if not <flag>: …"
            cond = label.split(":", 1)[0].strip()
            conditional.setdefault(cond, []).append((a, b, e))
        if a in dcomp and b in dcomp and not dflow.reaches(a, b):
            out.append({"severity": "warn", "kind": "flow-only-in-code", "ids": [a, b],
                        "message": f"the code feeds {a} into {b}; the paper states no such flow", "paper": "",
                        "code": _ev(e)})
    flags: dict = {}  # "if x" and "if not x" are one question: which branch is the paper's method?
    for cond, edges in conditional.items():
        flag = cond[3:].strip() if cond.lower().startswith("if ") else cond
        neg = flag.lower().startswith("not ")
        flags.setdefault(flag[4:].strip() if neg else flag, {})[not neg] = edges
    for flag, branch in flags.items():
        parts = [f"with `{flag}` {'set' if on else 'unset'}: " + ", ".join(f"{a} → {b}" for a, b, _ in edges[:4])
                 for on, edges in sorted(branch.items(), reverse=True)]
        first = next(iter(branch.values()))
        out.append({"severity": "warn", "kind": "conditional-in-code", "key": f"conditional-in-code:{flag}",
                    "ids": sorted({x for edges in branch.values() for a, b, _ in edges for x in (a, b) if x}),
                    "message": "the code's flow depends on a flag — " + "; ".join(parts) + ". Which is the paper's "
                    "method (and the run's setting)?", "paper": "", "code": _ev(first[0][2])})
    for u in (c.get("unclear") or []) if isinstance(c.get("unclear"), list) else []:
        out.append({"severity": "info", "kind": "code-unclear", "key": "code-unclear:" + hashlib.sha256(str(u).encode()).hexdigest()[:6],
                    "ids": [], "message": str(u), "paper": "", "code": ""})
    for f in out:
        f["key"] = f.get("key") or f"{f['kind']}:{'>'.join(f['ids'])}"
    return out


BY = ("paper", "code", "user", "auto")


def _code_quote_at(repo, ref: str, quote: str) -> str | None:
    """None when `quote` sits within WINDOW lines of `ref` (file:line inside `repo`), else the problem."""
    from .artifacts import WINDOW, normalise

    fp, _, ln = str(ref).rpartition(":")
    src = (Path(repo) / fp).resolve() if fp else None
    if not (fp and ln.isdigit() and src and src.is_file() and Path(repo).resolve() in src.parents):
        return f"ref '{ref}' must be file:line inside the repo"
    lines = src.read_text(encoding="utf-8", errors="replace").splitlines()
    k = int(ln)
    if not normalise(quote) or normalise(quote) not in normalise("\n".join(lines[max(0, k - 1 - WINDOW): k + WINDOW])):
        return f"quote not found within {WINDOW} lines of {ref}"
    return None


def resolve_problems(run_dir, text_path=None, repo=None) -> list[str]:
    """Every paper-vs-code difference the author must settle has a written resolution in RUN/consistency.resolved.json:
    {"<key>": {"by": "paper|code|user|auto", "decision": "what the figure draws", "quote": "…", "ref": "file:line"}}.
    `paper`: the method text settles it (the quote is checked there). `code`: the code settles it (checked at
    file:line). `user`: the author answered. `auto`: auto mode, nobody to ask — the figure draws the paper's account
    and the report says so. The findings are recomputed here, so a stale or hand-trimmed report cannot pass."""
    from .artifacts import normalise, quote_in, source_text

    d = Path(run_dir)
    found = [f for f in compare(d / "analysis.draft.json", d / "analysis.code.json") if f["severity"] == "warn"]
    rp = d / "consistency.resolved.json"
    if not found:
        return []
    if not rp.is_file():
        return [f"consistency.resolved.json: missing — {len(found)} paper-vs-code difference(s) to settle "
                "(`paperfig consistency RUN` writes consistency.md)"]
    try:
        res = json.loads(rp.read_text(encoding="utf-8"))
    except ValueError as e:
        return [f"consistency.resolved.json: unreadable ({e})"]
    if not isinstance(res, dict):
        return ["consistency.resolved.json: must be an object keyed by the findings' keys"]
    text = normalise(source_text(text_path)) if text_path and Path(text_path).is_file() else None
    try:
        mode = json.loads((d / "run.json").read_text(encoding="utf-8")).get("mode")
    except (OSError, ValueError):
        mode = None
    probs = []
    for f in found:
        r = res.get(f["key"])
        label = f"consistency '{f['key']}'"
        if not isinstance(r, dict):
            probs.append(f"{label}: unresolved — {f['message'][:140]}")
            continue
        by, dec = r.get("by"), str(r.get("decision") or "").strip()
        if by not in BY:
            probs.append(f"{label}: by must be one of {', '.join(BY)}, got {by!r}")
        if not dec:
            probs.append(f"{label}: no decision (what the figure draws)")
        if by == "auto" and mode != "auto":
            probs.append(f"{label}: by auto is for auto mode; in an interactive run ask the author (by user)")
        if by == "paper":
            if text is None:
                probs.append(f"{label}: by paper, but the run has no method text to check the quote in")
            elif not quote_in(str(r.get("quote") or ""), text):
                probs.append(f"{label}: by paper, but the quote is not in the method text: {str(r.get('quote'))[:70]!r}")
        elif by == "code":
            if repo is None:
                probs.append(f"{label}: by code, but the run has no repo")
            else:
                bad = _code_quote_at(repo, r.get("ref", ""), str(r.get("quote") or ""))
                if bad:
                    probs.append(f"{label}: by code, but {bad}")
    stale = sorted(set(res) - {f["key"] for f in found} - {k for k in res if k.startswith("_")})
    if stale:
        probs.append("consistency.resolved.json: no current difference has the key(s) " + ", ".join(stale[:4])
                     + " — the analyses changed; re-run `paperfig consistency RUN`")
    return probs


def write(run_dir) -> dict:
    """RUN/consistency.json and consistency.md from the run's two analyses."""
    d = Path(run_dir)
    found = sorted(compare(d / "analysis.draft.json", d / "analysis.code.json"), key=lambda f: f["severity"] != "warn")
    counts = {s: sum(1 for f in found if f["severity"] == s) for s in ("warn", "info")}
    (d / "consistency.json").write_text(json.dumps({"counts": counts, "findings": found}, indent=1, ensure_ascii=False),
                                        encoding="utf-8")
    lines = ["# Paper vs code", "",
             f"{counts['warn']} difference(s) the author must settle, {counts['info']} note(s). This report never decides "
             "which side is right.", ""]
    for f in found:
        lines.append(f"- **{f['severity']}** `{f['key']}` — {f['message']}")
        if f["paper"]:
            lines.append(f"  - paper: {f['paper']}")
        if f["code"]:
            lines.append(f"  - code: {f['code']}")
    (d / "consistency.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return {"counts": counts, "findings": found}
