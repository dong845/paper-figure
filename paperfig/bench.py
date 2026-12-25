"""Benchmark harness (plan Task 8): prepare blind inputs for each benchmark paper, then report runs
against the original figures. Inputs and original crops live only in the cache; the repo keeps configs
and `baseline.json` (numbers, model, git sha — no images)."""
from __future__ import annotations

import datetime as _dt
import io
import json
import re
import shutil
import zipfile
from pathlib import Path

from .errors import PaperFigError
from .refs import cache_root
from .run import POINTS

REQUIRED = ("paper", "title", "arxiv_id", "venue", "width", "figure", "figure_type", "domain", "code")


def load_config(path) -> dict:
    try:
        c = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        raise PaperFigError(f"benchmark config {path}: {e}") from e
    # a paper without released code is run from its method text alone ("draft_only": true)
    miss = [k for k in REQUIRED if k not in c and not (k == "code" and c.get("draft_only"))]
    if miss:
        raise PaperFigError(f"benchmark config {path}: missing {', '.join(miss)}")
    if c["figure_type"] not in ("overview", "teaser", "module-detail"):
        raise PaperFigError(f"benchmark config {path}: figure_type must be overview, teaser or module-detail")
    code = c.get("code")
    if code is not None and (not isinstance(code, dict) or not code.get("repo") or "/" not in code["repo"]):
        raise PaperFigError(f"benchmark config {path}: code.repo must be 'owner/name'")
    return c


def _http_get(url: str, timeout: float = 120) -> bytes:
    from .refs import _get_retry

    return _get_retry(url, timeout=timeout)


def _fetch_pdf(arxiv_id: str) -> Path:
    from .refs import fetch

    return fetch(arxiv_id)


def safe_unzip(data: bytes, dest: Path) -> list[str]:
    """Extract a GitHub archive (one top-level folder, stripped) refusing members that escape ``dest``."""
    dest = Path(dest).resolve()
    out = []
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        for m in z.infolist():
            parts = Path(m.filename).parts[1:]  # drop "<repo>-<sha>/"
            if not parts or m.is_dir():
                continue
            target = (dest / Path(*parts)).resolve()
            if dest not in target.parents:
                raise PaperFigError(f"archive member {m.filename!r} would land outside {dest}")
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(z.read(m))
            out.append(str(target.relative_to(dest)))
    return out


def _fetch_code(code: dict, dest: Path) -> tuple[str, list[str]]:
    repo, ref = code["repo"], code.get("ref") or "HEAD"
    try:
        sha = json.loads(_http_get(f"https://api.github.com/repos/{repo}/commits/{ref}"))["sha"]
    except (OSError, ValueError, KeyError) as e:
        raise PaperFigError(f"cannot resolve {repo}@{ref}: {e}") from e
    if dest.exists():
        shutil.rmtree(dest)
    dest.mkdir(parents=True)
    files = []
    if code.get("paths"):
        for p in code["paths"]:
            if ".." in Path(p).parts or Path(p).is_absolute():
                raise PaperFigError(f"code path {p!r} must stay inside the repository")
            try:
                data = _http_get(f"https://raw.githubusercontent.com/{repo}/{sha}/{p}")
            except OSError as e:
                raise PaperFigError(f"cannot fetch {repo}/{p}@{sha[:7]}: {e}") from e
            (dest / p).parent.mkdir(parents=True, exist_ok=True)
            (dest / p).write_bytes(data)
            files.append(p)
    else:
        try:
            files = safe_unzip(_http_get(f"https://codeload.github.com/{repo}/zip/{sha}", timeout=600), dest)
        except OSError as e:
            raise PaperFigError(f"cannot download {repo}@{sha[:7]}: {e}") from e
    return sha, files


GUIDANCE = ("SKILL.md", "references", "agents")


def guidance_citing(arxiv_id: str, root=None, name: str | None = None, signatures=()) -> list[str]:
    """Lines of the shipped guidance (SKILL.md, references/, agents/) that cite a card of this paper: a blind run on it
    reads lessons drawn from its own figure. Returns 'file:line: text' entries; [] when nothing cites it.
    `signatures` (the config's): strings only this paper has — its counts, sizes, model names. A lesson written after
    seeing its figure can leak them with no name at all (2026-12-16: a drawing-vocabulary example carried one
    evaluation paper's stage counts and parameter count, and its blind redraw followed them)."""
    from .kb import _card_keys, load_kb, paper_key

    root = Path(root) if root else Path(__file__).resolve().parent.parent
    key = paper_key(arxiv_id)
    ids = {cid for cid, c in load_kb().cards.items() if key in _card_keys(c)}
    bare = re.sub(r"v\d+$", "", str(arxiv_id).split("/")[-1])  # guidance written after seeing the original names the id
    pat = re.compile(r"\b(" + "|".join(re.escape(i) for i in sorted(ids | {bare})) + r")\b")
    key_name = re.sub(r"[^a-z0-9]", "", (name or "").lower())  # "rememsplat" finds "ReMemSplat's", "istanet" "ISTA-Net"

    def names(line):  # whole words only: "eado" must not match "instead of" or "readout"
        for w in re.findall(r"[A-Za-z0-9][A-Za-z0-9'’-]*", line):
            nw = re.sub(r"[^a-z0-9]", "", w.lower())
            if nw == key_name or nw == key_name + "s" and w.lower().endswith(("'s", "’s")):
                return True
        return False
    norm = lambda x: re.sub(r"\s*([×→])\s*", r"\1", x)  # noqa: E731  "64 → 32" = "64→32"
    sig = [re.compile(r"(?<![A-Za-z0-9])" + re.escape(norm(s)) + r"(?![A-Za-z0-9])") for s in signatures if s]
    out = []
    for g in GUIDANCE:
        for f in sorted([root / g] if (root / g).is_file() else (root / g).rglob("*.md")):
            for n, line in enumerate(f.read_text(encoding="utf-8").splitlines(), 1):
                if pat.search(line) or (len(key_name) >= 4 and names(line)) or any(r.search(norm(line)) for r in sig):
                    out.append(f"{f.relative_to(root)}:{n}: {line.strip()[:120]}")
    return out


def prepare(config_path) -> dict:
    from .extract import extract_draft, for_agents
    from .refs import crop_figures

    c = load_config(config_path)
    d = cache_root() / "bench" / c["paper"]
    d.mkdir(parents=True, exist_ok=True)
    pdf = d / "paper.pdf"
    if not pdf.is_file():
        shutil.copyfile(_fetch_pdf(c["arxiv_id"]), pdf)
    draft = extract_draft(pdf, blind=bool(c.get("blind", True)))
    method, more, whole = for_agents(draft)
    (d / "method.txt").write_text(method + more, encoding="utf-8")
    (d / "paper.txt").write_text(whole, encoding="utf-8")
    crop = crop_figures(pdf, d / "original", numbers={int(c["figure"])}, dpi=300)[0]  # ours is 300 dpi: same footing
    sha, files = _fetch_code(c["code"], d / "code") if c.get("code") else (None, [])
    rec = {"paper": c["paper"], "pdf": str(pdf), "method": str(d / "method.txt"), "method_words": len(method.split()),
           "warnings": draft.warnings, "chapters": draft.taken, "also": draft.also, "original": str(crop.png), "original_page": crop.page,
           "code_dir": str(d / "code") if c.get("code") else None, "repo": (c.get("code") or {}).get("repo"),
           "commit": sha, "code_files": len(files),
           "prepared": _dt.datetime.now(_dt.timezone.utc).isoformat(timespec="seconds"),
           "guidance_leaks": guidance_citing(c["arxiv_id"], name=c["paper"], signatures=c.get("signatures", ()))}
    (d / "prepared.json").write_text(json.dumps(rec, indent=1), encoding="utf-8")
    return rec


def _find_run(runs_root: Path, arxiv_id: str):
    from .refs import _strip_version

    best = None
    for rj in sorted(Path(runs_root).glob("*/run.json")) if Path(runs_root).is_dir() else []:
        try:
            rec = json.loads(rj.read_text(encoding="utf-8"))
        except ValueError:
            continue
        if _strip_version(str((rec.get("paper") or {}).get("arxiv_id") or "")) == _strip_version(arxiv_id):
            # the full tier is the one evaluated (a fast-tier run of the same paper is a cost comparison); then latest
            key = (rec.get("tier", "full") == "full", rj.stat().st_mtime)
            if best is None or key > best[2]:
                best = (rj, rec, key)
    return best[:2] if best else None


def report(bench_dir, runs_root, out_dir) -> dict:
    from .contact import compose
    from .kb import REPO_KB, kb_version
    from .run import check

    bench_dir, out_dir = Path(bench_dir), Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    papers, models = {}, set()
    for cp in sorted(bench_dir.glob("*/config.json")):
        c = load_config(cp)
        found = _find_run(Path(runs_root), c["arxiv_id"])
        if not found:
            papers[c["paper"]] = {"status": "no run"}
            continue
        rj, rec = found
        models.add(rec.get("model"))
        rounds = rec.get("rounds", [])
        last = rounds[-1] if rounds else {}
        stats = {}
        if last.get("lint_file") and Path(last["lint_file"]).is_file():
            stats = json.loads(Path(last["lint_file"]).read_text(encoding="utf-8")).get("stats", {})
        probs = check(rj.parent)
        papers[c["paper"]] = {
            "status": "ok" if not probs else "incomplete", "check_problems": len(probs), "rounds": len(rounds),
            "final_lint": {k: v for k, v in (last.get("lint") or {}).items()}, "critic": last.get("critic", {}),
            "critic_issues": last.get("critic_issues", {}), "facts_covered": stats.get("facts_covered"),
            "decisions": sorted({x["point"] for x in rec.get("decisions", [])} & set(POINTS)),
            "figure_type": c["figure_type"], "venue": c["venue"]}
        panels = []
        orig = cache_root() / "bench" / c["paper"] / "original" / f"fig{c['figure']}.png"
        if orig.is_file():
            panels.append((f"Original (Fig. {c['figure']})", orig))
        if rounds:
            first = Path(rounds[0]["lint_file"]).parent / "fig.png"
            final = Path(last["lint_file"]).parent / "fig.png"
            if first.is_file() and len(rounds) > 1:
                panels.append(("Ours, round 1", first))
            if final.is_file():
                panels.append((f"Ours, final (round {len(rounds)})", final))
        if panels:
            compose(panels, out_dir / f"{c['paper']}.png")
    done = [p for p in papers.values() if p.get("critic")]
    dims = sorted({k for p in done for k in p["critic"]})
    summary = {"papers": len(papers), "with_run": sum(1 for p in papers.values() if p["status"] != "no run"),
               "check_ok": sum(1 for p in papers.values() if p["status"] == "ok"),
               "critic_mean": {k: round(sum(p["critic"].get(k, 0) for p in done) / len(done), 2) for k in dims} if done else {},
               "final_lint_errors": sum(p.get("final_lint", {}).get("error", 0) for p in papers.values() if p["status"] != "no run")}
    base = {"created": _dt.datetime.now(_dt.timezone.utc).isoformat(timespec="seconds"), "git_sha": kb_version(REPO_KB),
            "models": sorted(m for m in models if m), "summary": summary, "papers": papers}
    (bench_dir / "baseline.json").write_text(json.dumps(base, indent=1), encoding="utf-8")
    return base


# ---------------------------------------------------------------- blind pair evaluation (render path)
# The fixed evaluation set (bench/eval.json): each paper's delivered figure beside the authors', in an order the judge
# cannot know; readers who are given no criteria (agents/pair-judge.md) each say which they would rather see, half of them with the
# order swapped; a checker (agents/pair-checker.md, with the method text and the code) sorts what each figure lacks or gets wrong; `score`
# unblinds, counts the votes and compares with the last baseline. A change to the skill is kept only if it is not worse here (CLAUDE.md, Acceptance).

def _order(paper: str, seed: str) -> str:
    import hashlib
    return "A" if hashlib.sha256(f"{seed}:{paper}".encode()).digest()[0] % 2 == 0 else "B"


def pairs(eval_json, runs_root, out_dir, seed: str = "", print_dpi: int | None = None) -> dict:
    """One blind pair sheet per evaluation paper (ours vs the authors', order hidden), the judges' manifest and the
    key, which only `score` reads."""
    from .blueprint import Figure
    from .contact import compose
    from .pipeline import venue_width
    eval_json, out = Path(eval_json).resolve(), Path(out_dir)
    root = eval_json.parent.parent
    (out / "pairs").mkdir(parents=True, exist_ok=True)
    (out / "prompts").mkdir(exist_ok=True)
    prompts = {}
    for f in (Path(__file__).resolve().parents[1] / "agents" / f"{n}.md" for n in ("pair-judge", "pair-checker", "quiz-writer", "quiz-reader")):
        # out of the repo: an agent that reads a file in it is handed its CLAUDE.md, with what we think of our figures (2026-12-25: 16 reads void)
        prompts[f.stem] = str(shutil.copyfile(f, out / "prompts" / f.name).resolve())
    manifest, key, missing = [], {}, []
    for paper in json.loads(eval_json.read_text(encoding="utf-8"))["papers"]:
        c = load_config(root / "bench" / "validation" / paper / "config.json")
        prep = cache_root() / "bench" / paper
        authors = prep / "original" / f"fig{int(c['figure'])}.png"
        found = _find_run(Path(runs_root), c["arxiv_id"])
        delivered = (found[1].get("delivered") or {}) if found else {}
        ours = Path(delivered.get("dir", "")) / "fig.png" if delivered else None
        if not authors.is_file() or ours is None or not ours.is_file():
            missing.append(f"{paper}: {'no delivered run' if ours is None or not ours.is_file() else 'no authors figure (bench prepare)'}")
            continue
        a_is = "ours" if _order(paper, seed) == "A" else "authors"
        first, second = (ours, authors) if a_is == "ours" else (authors, ours)
        width = 1600
        if print_dpi:  # both at the printed width, so small type is as small as on paper (2026-12-16: judged
            # enlarged, a dense figure's 5 pt labels read fine and its information scored as if a reader could get it)
            width = round(venue_width(Figure(c["figure_type"], c["venue"], c.get("width", "double"))) * print_dpi)
        sheet = compose([("A", first), ("B", second)], out / "pairs" / f"{paper}.png", width=width)
        swapped = compose([("A", second), ("B", first)], out / "pairs" / f"{paper}-swapped.png", width=width)
        single = {}
        for side, f in (("A", first), ("B", second)):  # the quiz's readers see one figure each
            single[side] = str(compose([("", f)], out / "pairs" / f"{paper}-{side}.png", width=width).resolve())
        manifest.append({"paper": paper, "title": c["title"], "pair": str(sheet.resolve()), "swapped": str(swapped.resolve()), "single": single, "prompts": prompts,
                         "method": str(prep / "method.txt"), **({"paper_text": str(prep / "paper.txt")} if (prep / "paper.txt").is_file() else {}),
                         **({"code": str(prep / "code")} if (prep / "code").is_dir() else {}),
                         **({"print_dpi": print_dpi} if print_dpi else {})})
        key[paper] = {"A": a_is, "B": "authors" if a_is == "ours" else "ours", "run": str(found[0].parent),
                      "round": delivered.get("round")}
    (out / "manifest.json").write_text(json.dumps(manifest, indent=1, ensure_ascii=False), encoding="utf-8")
    (out / "key.json").write_text(json.dumps(key, indent=1), encoding="utf-8")
    return {"pairs": len(manifest), "missing": missing}


def _quiz(out: Path, paper: str, ours: str) -> dict | None:
    """What a reader learns from each figure alone: questions written from the method text (agents/quiz-writer.md),
    answered by fresh readers of one figure each (agents/quiz-reader.md). `right` counts only what a reader with no
    figure did not guess; a wrong answer or a "not shown" counts on every question."""
    qf = out / "quiz" / f"{paper}.json"
    if not qf.is_file():
        return None
    key = {q["id"]: q["answer"] for q in json.loads(qf.read_text(encoding="utf-8"))["questions"]}
    got = {}
    for who in ("none", "A", "B"):
        f = out / "quiz" / f"{paper}.{who}.json"
        if not f.is_file():
            raise PaperFigError(f"the quiz of {paper} is incomplete: {f.name} is missing (one reader per figure, one with none)")
        got[who] = json.loads(f.read_text(encoding="utf-8")).get("answers", {})
        if set(got[who]) != set(key):
            raise PaperFigError(f"{f.name}: answers {', '.join(sorted(set(key) ^ set(got[who])))} do not match the questions")
    unguessed = [q for q in key if got["none"][q] != key[q]]

    def tally(side):
        a = got[side]
        blank = sum(a[q] == "not shown" for q in key)
        return {"right": sum(a[q] == key[q] for q in unguessed), "misled": sum(a[q] != key[q] for q in key) - blank, "not_shown": blank}
    return {"questions": len(key), "unguessed": len(unguessed), "ours": tally(ours), "authors": tally("B" if ours == "A" else "A")}


CLASSES = ("error", "missing", "choice", "authors-only")
CLEAR = 0.6  # of the readers: 3 of 4 is a preference, 2 of 4 is none


def _votes(out: Path, paper: str, ours: str) -> dict | None:
    """`judgments/<paper>.pair-N.json` and `.swapped-N.json`: one free reader each, unblinded; None when nobody has read the pair."""
    reads = {o: sorted((out / "judgments").glob(f"{paper}.{o}-*.json")) for o in ("pair", "swapped")}
    if not any(reads.values()):
        return None
    if len(reads["pair"]) != len(reads["swapped"]):
        raise PaperFigError(f"{paper}: {len(reads['pair'])} reader(s) of the pair and {len(reads['swapped'])} of the swapped sheet — "
                            "as many of each, or the place on the sheet decides")
    got: dict = {"votes": {"ours": 0, "authors": 0, "tie": 0}, "weak_ours": [], "weak_authors": [], "strong_ours": [], "strong_authors": []}
    for order, files in reads.items():
        at = ours if order == "pair" else "AB".replace(ours, "")
        for f in files:
            j = json.loads(f.read_text(encoding="utf-8"))
            pref = j.get("preferred")
            if pref not in ("A", "B", "tie"):
                raise PaperFigError(f"{f.name}: `preferred` is A, B or tie, not {pref!r}")
            got["votes"]["tie" if pref == "tie" else "ours" if pref == at else "authors"] += 1
            for side in "AB":
                for k in ("weak", "strong"):
                    got[f"{k}_{'ours' if side == at else 'authors'}"] += (j.get(side) or {}).get(k) or []
    n = sum(got["votes"].values())
    return {"outcome": next((o for o, w in (("win", "ours"), ("loss", "authors")) if got["votes"][w] / n > CLEAR), "tie"), **got}


def score(out_dir, baseline=None) -> dict:
    """Unblind the judgments: per paper, whose figure the readers would rather see, and what the checker found wrong, missing, or only
    different in each; with `baseline` (an earlier results.json), what got worse."""
    import subprocess
    out = Path(out_dir)
    key = json.loads((out / "key.json").read_text(encoding="utf-8"))
    papers, missing = {}, []
    for paper, k in key.items():
        ours = "A" if k["A"] == "ours" else "B"
        theirs = "B" if ours == "A" else "A"
        votes = _votes(out, paper, ours)
        if votes is None:
            missing.append(paper)
            continue
        papers[paper] = votes
        ff = out / "judgments" / f"{paper}.facts.json"  # the checker's pass (agents/pair-checker.md), when it ran
        f = json.loads(ff.read_text(encoding="utf-8")) if ff.is_file() else {}
        for who, side in (("ours", ours), ("authors", theirs)):
            kinds = [x.get("class") for x in f.get("differences") or [] if x.get("in") == side]
            if not set(kinds) <= set(CLASSES):
                raise PaperFigError(f"{ff.name}: a difference's class is one of {', '.join(CLASSES)}")
            papers[paper] |= {f"scores_{who}": f.get("scores", {}).get(side, {}), f"errors_{who}": kinds.count("error"),
                              f"differences_{who}": {c: kinds.count(c) for c in CLASSES if c in kinds}}
        quiz = _quiz(out, paper, ours)
        if quiz:
            papers[paper]["quiz"] = quiz
    n = len(papers)
    def mean(field, who):
        vals = [v for p in papers.values() for v in [p[f"scores_{who}"].get(field)] if isinstance(v, (int, float))]
        return round(sum(vals) / len(vals), 2) if vals else None
    summary = {"papers": n, "wins": sum(p["outcome"] == "win" for p in papers.values()),
               "ties": sum(p["outcome"] == "tie" for p in papers.values()),
               "losses": sum(p["outcome"] == "loss" for p in papers.values()),
               "errors_ours": sum(p["errors_ours"] for p in papers.values()),
               "errors_authors": sum(p["errors_authors"] for p in papers.values()),
               **{f"votes_{w}": sum(p["votes"][w] for p in papers.values()) for w in ("ours", "authors", "tie")},
               **{f"missing_{w}": sum(p[f"differences_{w}"].get("missing", 0) for p in papers.values()) for w in ("ours", "authors")},
               **{f"{f}_{w}": mean(f, w) for f in ("faithfulness", "information") for w in ("ours", "authors")}}
    quizzes = {p: v["quiz"] for p, v in papers.items() if "quiz" in v}
    for f, of in (("right", "unguessed"), ("misled", "questions"), ("not_shown", "questions")) if quizzes else ():
        n_of = sum(q[of] for q in quizzes.values())
        for w in ("ours", "authors"):
            summary[f"quiz_{f}_{w}"] = round(sum(q[w][f] for q in quizzes.values()) / n_of, 2) if n_of else None
    notes = [f"quiz of {p}: {q['unguessed']} of {q['questions']} questions need a figure, the others were guessed without one — have "
             "agents/quiz-writer.md replace those before it says what a reader learns" for p, q in quizzes.items() if 2 * q["unguessed"] < q["questions"]]
    try:
        sha = subprocess.run(["git", "rev-parse", "--short", "HEAD"], capture_output=True, text=True,
                             cwd=Path(__file__).resolve().parent).stdout.strip()
    except OSError:
        sha = ""
    res = {"version": sha, "date": _dt.date.today().isoformat(), "papers": papers, "summary": summary, "missing": missing, "notes": notes}
    if baseline:
        b = json.loads(Path(baseline).read_text(encoding="utf-8"))
        rank = {"loss": 0, "tie": 1, "win": 2}
        voted = {p for p in papers if "votes" in b.get("papers", {}).get(p, {})}  # before 2026-12-25 one judge with a rubric decided
        notes += [f"{p}: the baseline's preference came from another judge — not compared" for p in papers if p in b.get("papers", {}) and p not in voted]
        worse = [f"WORSE {p}: {b['papers'][p]['outcome']} → {v['outcome']}" for p, v in papers.items()
                 if p in voted and rank[v["outcome"]] < rank[b["papers"][p]["outcome"]]]
        worse += [f"WORSE {p}: faithfulness errors {b['papers'][p]['errors_ours']} → {v['errors_ours']}"
                  for p, v in papers.items() if p in b.get("papers", {}) and v["errors_ours"] > b["papers"][p]["errors_ours"]]
        misled = lambda p: p["quiz"]["ours"]["misled"]  # noqa: E731
        worse += [f"WORSE {p}: readers misled {misled(b['papers'][p])} → {misled(v)}" for p, v in papers.items()
                  if "quiz" in v and "quiz" in b.get("papers", {}).get(p, {}) and misled(v) > misled(b["papers"][p])]
        res["vs_baseline"] = {"baseline": b.get("version"), "worse": worse}
    (out / "results.json").write_text(json.dumps(res, indent=1, ensure_ascii=False), encoding="utf-8")
    return res
