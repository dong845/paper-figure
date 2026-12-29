"""Knowledge base (spec §6): a read-only layer shipped in the repo (``kb/``) plus a user layer that
grows with use (``$PAPERFIG_DATA`` or ``~/.local/share/paper-figure``). Every entry carries its source;
``validate`` rejects anything unsourced. ``query`` assembles the brief a run starts from."""
from __future__ import annotations

import json
import os
import re
import subprocess
from dataclasses import dataclass, field
from pathlib import Path

import jsonschema

from .color import de2000, simulate
from .errors import PaperFigError
from .words import count as word_count

REPO_ROOT = Path(__file__).resolve().parent.parent
REPO_KB = REPO_ROOT / "kb"
# Cards and domain notes sit at the top level, not under kb/: a skill package allows one directory level (root/dir/file).
REPO_CARDS = REPO_ROOT / "cards"
# The release zip (tools/release_zip.py) ships the repo cards as one bz2 file in the kb dir instead of cards/*.json:
# the same cards, byte for byte, in a fifth of the space (a skill host caps the unpacked package at 3 MB).
CARDS_PACK = "cards.json.bz2"
_ABSENT = "\u0000"  # in the pack: this card has no such field
REPO_DOMAINS = REPO_ROOT / "domains"
CARD_SCHEMA = REPO_ROOT / "schemas" / "card.schema.json"
PALETTE_KINDS = {"qualitative", "sequential", "diverging"}
_HEX = re.compile(r"^#[0-9a-fA-F]{6}$")
_ARXIV = re.compile(r"(\d{4}\.\d{4,5}|[a-z][a-z\-]*(?:\.[A-Z]{2})?/\d{7})(?:v\d+)?", re.I)


SAFETY_METHOD = ("computed: paperfig.kb.palette_safety — minimum pairwise CIEDE2000 between the palette's colours "
                 "as seen normally, under Machado et al. 2009 protan/deutan/tritan simulation (severity 1.0), "
                 "and in grayscale (Rec. 709 luminance)")


def palette_safety(colors) -> dict:
    """How far apart the palette's colours stay for each kind of reader (higher = safer)."""
    out = {}
    for kind in ("normal", "protan", "deutan", "tritan", "gray"):
        seen = [c if kind == "normal" else simulate(c, kind) for c in colors]
        out[kind] = round(min((de2000(a, b) for i, a in enumerate(seen) for b in seen[i + 1:]), default=0.0), 2)
    return {"source": SAFETY_METHOD, "min_de": out}


def data_dir() -> Path:
    return Path(os.environ.get("PAPERFIG_DATA") or Path.home() / ".local" / "share" / "paper-figure")


def _norm_title(t: str) -> str:
    return re.sub(r"[^a-z0-9]", "", (t or "").lower())


def paper_key(s: str) -> str:
    """One key per paper whatever form it is given in: arXiv abs/pdf URL, 'arXiv:ID', bare ID, other URL, or title."""
    s = (s or "").strip()
    m = re.match(r"^(?:https?://)?(?:www\.|export\.)?arxiv\.org/(?:abs|pdf)/" + _ARXIV.pattern + r"(?:\.pdf)?/?$", s, re.I)
    if m:
        return "arxiv:" + m.group(1).lower()
    m = re.match(r"^(?:arxiv:)?" + _ARXIV.pattern + "$", s, re.I)
    if m:
        return "arxiv:" + m.group(1).lower()
    if re.match(r"^https?://", s, re.I):
        return "url:" + re.sub(r"^https?://(www\.)?", "", s.lower()).rstrip("/")
    return "title:" + _norm_title(s)


def _card_keys(c: dict) -> set:
    return {paper_key(c.get("paper_url", "")), "title:" + _norm_title(c.get("title", ""))}


@dataclass
class KB:
    root: Path
    data: Path
    formats: dict = field(default_factory=dict)
    palettes: dict = field(default_factory=dict)
    typography: list = field(default_factory=list)
    principles: list = field(default_factory=list)
    styles: dict = field(default_factory=dict)
    domains: dict = field(default_factory=dict)
    cards: dict = field(default_factory=dict)  # id -> card (with "layer": repo|user)
    problems: list = field(default_factory=list)  # found while loading (unreadable files, collisions)


def _read(path: Path, problems: list, label: str):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        problems.append(f"{label}: missing file {path}")
    except (OSError, ValueError) as e:
        problems.append(f"{label}: unreadable JSON ({e})")
    return None


def card_problems(c: dict) -> list[str]:
    if not isinstance(c, dict):
        return ["card: not a JSON object"]
    schema = json.loads(CARD_SCHEMA.read_text())
    probs = []
    for err in sorted(jsonschema.Draft202012Validator(schema).iter_errors(c), key=lambda e: list(e.absolute_path)):
        where = "/".join(str(p) for p in err.absolute_path) or "card"
        probs.append(f"schema at {where}: {err.message}")
    src = c.get("source") if isinstance(c.get("source"), dict) else {}
    if src and isinstance(c.get("paper_url"), str) and isinstance(src.get("paper_url"), str):
        if paper_key(src["paper_url"]) != paper_key(c["paper_url"]):
            probs.append("source.paper_url names a different paper than paper_url")
    if src and isinstance(src.get("figure"), int) and isinstance(c.get("figure"), int) and src["figure"] != c["figure"]:
        probs.append("source.figure differs from figure")
    probs += taxonomy_problems(c.get("taxonomy"))
    f = c.get("fetch")
    if isinstance(f, dict):
        if not f.get("arxiv_id") and not (f.get("pdf_url") and f.get("key")):
            probs.append("fetch: give arxiv_id, or pdf_url with a key")
        if isinstance(f.get("figure"), int) and isinstance(c.get("figure"), int) and f["figure"] != c["figure"]:
            probs.append("fetch.figure differs from figure")
    return probs


TAXONOMY = REPO_KB / "taxonomy.json"


def load_taxonomy(kb_dir=None) -> dict:
    p = (Path(kb_dir) / "taxonomy.json") if kb_dir else TAXONOMY
    return json.loads(p.read_text(encoding="utf-8"))


def taxonomy_problems(t, kb_dir=None) -> list[str]:
    """A card's (or an analysis') `taxonomy` against the controlled vocabulary in kb/taxonomy.json."""
    if t is None:
        return []
    if not isinstance(t, dict):
        return ["taxonomy: not an object"]
    voc = load_taxonomy(kb_dir)
    probs, other = [], False
    if t.get("family") is not None:
        if t["family"] not in voc["family"]:
            probs.append(f"taxonomy.family '{t['family']}' is not in kb/taxonomy.json (use 'other' + note)")
        other |= t["family"] == "other"
    for key in ("architecture", "training", "depicts"):
        for v in t.get(key, []) or []:
            if v not in voc[key]:
                probs.append(f"taxonomy.{key} '{v}' is not in kb/taxonomy.json (use 'other' + note)")
            other |= v == "other"
    for v in t.get("modality", []) or []:
        if v not in voc["modality"]:
            probs.append(f"taxonomy.modality '{v}' is not in kb/taxonomy.json")
    if other and word_count(t.get("note")) < 2:
        probs.append("taxonomy: a value is 'other' — say what it is in note (recurring notes become vocabulary, `kb gaps`)")
    return probs


RETRIEVAL_FIELDS = ("taxonomy", "structure", "arrangement", "insights", "fetch")


def retrieval_problems(c: dict) -> list[str]:
    """What a NEW card needs before a run can find and use it: `match` skips a card without taxonomy, `forms` one
    without structure, `arrangements` one without arrangement, and a card without a fetch recipe cannot be cropped
    again. Checked by `validate card`, the card writer's self-check, not on load or harvest: a card without them
    still serves its domain's brief, and older cards keep loading."""
    if not isinstance(c, dict):
        return []
    miss = [f for f in RETRIEVAL_FIELDS if not isinstance(c.get(f), dict)]
    return [f"card: missing {', '.join(miss)} — a run cannot retrieve it by method / relation / arrangement "
            "(agents/figure-card-writer.md)"] if miss else []


def fetch_recipe(c: dict) -> tuple:
    """(cache key, pdf url or None, figure) — how to download and crop this figure again."""
    f = c.get("fetch") if isinstance(c.get("fetch"), dict) else {}
    fig = f.get("figure") or c.get("figure")
    if f.get("arxiv_id"):
        return f["arxiv_id"], None, fig
    if f.get("pdf_url"):
        return f.get("key"), f["pdf_url"], fig
    m = re.search(r"(\d{4}\.\d{4,5})", str(c.get("paper_url", "")))
    if m:
        return m.group(1), None, fig
    return None, None, fig


def _index_entry(cid: str, c: dict) -> dict:
    key, url, fig = fetch_recipe(c)
    return {"id": cid, "title": c.get("title"), "paper_url": c.get("paper_url"), "venue": c.get("venue"),
            "year": c.get("year"), "figure": c.get("figure"), "figure_type": c.get("figure_type"),
            "domains": c.get("domains"), "layout_pattern": c.get("layout_pattern"),
            "taxonomy": c.get("taxonomy"), "arrangement": c.get("arrangement"), "insights": c.get("insights"),
            "structure": c.get("structure"),
            "lesson": c.get("lesson"), "fetch": {"key": key, "pdf_url": url, "figure": fig}}


def build_index(kb_dir=None, data=None, layers=("repo",)) -> dict:
    """kb/index.json: one entry per figure card with its facets and its download recipe — generated, never edited."""
    k = load_kb(kb_dir, data)
    figs = [_index_entry(cid, c) for cid, c in sorted(k.cards.items()) if c.get("layer") in layers]
    return {"about": "Generated by `paperfig kb index` from cards/ — do not edit. Facets use kb/taxonomy.json.",
            "count": len(figs), "figures": figs}


def write_index(kb_dir=None, data=None) -> Path:
    root = Path(kb_dir) if kb_dir else REPO_KB
    out = root / "index.json"
    out.write_text(json.dumps(build_index(kb_dir, data), indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    return out


def _paradigms(kb_dir=None, data=None) -> set:
    """Paradigm names the vocabulary lists or a card carries (cards may name founders the list does not)."""
    names = set(load_taxonomy(kb_dir).get("paradigms", []))
    for c in load_kb(kb_dir, data).cards.values():
        t = c.get("taxonomy")
        if isinstance(t, dict) and isinstance(t.get("paradigm"), str):
            names.add(t["paradigm"])
    return names


def known_paradigm(name: str, kb_dir=None, data=None) -> bool:
    return str(name).lower() in {p.lower() for p in _paradigms(kb_dir, data)}


def nearest_paradigms(name: str, n: int = 3, kb_dir=None, data=None) -> list[str]:
    """Closest paradigm names (case and punctuation ignored), for a name `match` could not use."""
    import difflib
    key = lambda s: re.sub(r"[\W_]", "", s.casefold())
    by_key = {key(p): p for p in sorted(_paradigms(kb_dir, data))}
    q = key(str(name))
    hits = [by_key[k] for k in by_key if q and (q in k or k in q)]
    hits += [by_key[k] for k in difflib.get_close_matches(q, list(by_key), n=n, cutoff=0.6) if by_key[k] not in hits]
    return hits[:n]


TYPE_BONUS = {"overview": 1.0, "composite": 1.0, "module-detail": 0.0, "teaser": -1.0}
OVERVIEWISH = ("overview", "composite")  # a composite (overview + inset panels) serves an overview run


def _same_type(card_type, want) -> bool:
    return card_type == want or (want in OVERVIEWISH and card_type in OVERVIEWISH)


def _method_score(t, paradigm=None, family=None, architecture=(), training=(), modality=()) -> tuple[float, list]:
    """How much a card's taxonomy shares with a method: paradigm 4, family 3, each architecture 2, training 1,
    modality 0.5 (modality alone never counts as the same method). (score, why); score 0 = nothing shared."""
    if not isinstance(t, dict):
        return 0.0, []
    why, score = [], 0.0
    if paradigm and str(t.get("paradigm", "")).lower() == str(paradigm).lower():
        score += 4; why.append(f"paradigm {t['paradigm']}")
    if family and family != "other" and t.get("family") == family:  # "other" is no family: it paired unrelated papers (2026-12-25)
        score += 3; why.append(f"family {family}")
    for a in sorted((set(architecture or []) - {"other"}) & set(t.get("architecture", []) or [])):
        score += 2; why.append(f"architecture {a}")
    for a in sorted((set(training or []) - {"other"}) & set(t.get("training", []) or [])):
        score += 1; why.append(f"training {a}")
    if why:
        score += 0.5 * len(set(modality or []) & set(t.get("modality", []) or []))
    return score, why


def facets_of(analysis) -> dict:
    """The method facets `match` / `query` / `arrangements` take, from an analysis file (or its dict)."""
    a = json.loads(Path(analysis).read_text(encoding="utf-8")) if isinstance(analysis, (str, Path)) else analysis
    t = (a or {}).get("taxonomy") if isinstance(a, dict) else None
    if not isinstance(t, dict):
        return {}
    return {k: t.get(k) for k in ("paradigm", "family", "architecture", "training", "modality") if t.get(k)}


def match(paradigm=None, family=None, architecture=(), training=(), partition=None, modality=(),
          exclude_paper=None, n=8, kb_dir=None, data=None) -> list[dict]:
    """Figures of the same method, ranked: paradigm 4 (+1 for the paradigm's own source figure), family 3, each shared
    architecture 2, training 1, modality 0.5, partition 1; an overview / composite +1, a teaser -1. Only figures that
    share at least one method facet are returned."""
    k = load_kb(kb_dir, data)
    ex = {paper_key(x) for x in (exclude_paper or []) if x}
    hits = []
    for cid, c in k.cards.items():
        t = c.get("taxonomy")
        if not isinstance(t, dict) or (ex and ex & _card_keys(c)):
            continue
        score, why = _method_score(t, paradigm, family, architecture, training, modality)
        if not why:
            continue
        arr = c.get("arrangement") if isinstance(c.get("arrangement"), dict) else {}
        if partition and arr.get("partition") == partition:
            score += 1; why.append(f"partition {partition}")
        # a method figure teaches more than a teaser; the paradigm's own source figure carries the field's picture
        score += TYPE_BONUS.get(c.get("figure_type"), 0.0)
        if paradigm and t.get("paradigm_source") and str(t.get("paradigm", "")).lower() == str(paradigm).lower():
            score += 1; why.append("the paradigm's source figure")
        e = _index_entry(cid, c)
        e.update(score=score, why=why)
        hits.append(e)
    hits.sort(key=lambda h: (-h["score"], h["id"]))
    return hits[:max(0, int(n))]


def style_refs(domain: str | None = None, figure_type: str | None = None, venue: str | None = None, n: int = 6,
               exclude_paper=None, min_quality: int = 4, kb_dir=None, data=None) -> list[dict]:
    """Figures to take a LOOK from (render path, SKILL ②): the best designed (structure.quality ≥ min_quality) method
    figures, ranked by quality ×1.5, same domain +4, same figure type +2, same venue +1, recency (2018 = 0, +0.2 a
    year); photo walls (measured photo_share ≥ 0.5) are no style models. One figure per paper. Each hit carries its
    measured palette, so a concept's prompt can name real colours (user, 2026-12-11: a style described in concrete
    words carried over; the same render with the reference image attached barely changed)."""
    k = load_kb(kb_dir, data)
    ex = {paper_key(x) for x in (exclude_paper or []) if x}
    hits, seen = [], set()
    for cid, c in k.cards.items():
        q = int(((c.get("structure") or {}).get("quality") or {}).get("score") or 0)
        m = c.get("measured") if isinstance(c.get("measured"), dict) else {}
        if q < min_quality or (ex and ex & _card_keys(c)) or (m.get("photo_share") or 0) >= 0.5:
            continue
        score, why = 1.5 * q, [f"quality {q}"]
        if domain and domain in (c.get("domains") or []):
            score += 4; why.append(f"domain {domain}")  # +3 let a recent CVPR figure of another field lead
            # once 2025–2026 cards arrived (2026-12-12); the field's own well-made figure comes first
        if figure_type and c.get("figure_type") == figure_type:
            score += 2; why.append(figure_type)
        if venue and str(c.get("venue", "")).lower() == venue.lower():
            score += 1; why.append(str(c.get("venue")))
        if isinstance(c.get("year"), int):
            score += 0.2 * max(0, c["year"] - 2018)
        pal = [x["hex"] for x in (m.get("palette") or []) if isinstance(x, dict) and x.get("hex")]
        hits.append({"id": cid, "title": c.get("title"), "venue": c.get("venue"), "year": c.get("year"),
                     "quality": q, "strengths": ((c.get("structure") or {}).get("quality") or {}).get("strengths"),
                     "palette": pal[:8], "score": round(score, 2), "why": why, "_keys": _card_keys(c)})
    hits.sort(key=lambda h: (-h["score"], h["id"]))
    out = []
    for h in hits:
        if h["_keys"] & seen:
            continue
        seen |= h.pop("_keys")
        out.append(h)
        if len(out) >= n:
            break
    return out


DENSITY_FILE = REPO_KB / "density.json"


def measure_density(out=None, kb_dir=None) -> dict:
    """Maintainers: count the text lines of every carded figure in its PDF (cached refs, the recorded box) and write
    label-count and labels-per-square-inch percentiles per figure type and column width (double >= 5.5 in). Figures
    with fewer than 5 text lines are raster images and are skipped. (User, 2026-12-11: our figure carried 56 labels
    where the authors' had 35 — density needs a measured budget, not a feeling.)"""
    import fitz
    from .refs import cache_root
    k = load_kb(kb_dir)
    rows = []
    for c in k.cards.values():
        fe = c.get("fetch") if isinstance(c.get("fetch"), dict) else {}
        if not (fe.get("bbox_pt") and fe.get("page") and fe.get("arxiv_id")):
            continue
        pdf = cache_root() / "refs" / fe["arxiv_id"] / "paper.pdf"
        if not pdf.is_file():
            continue
        try:
            pg = fitz.open(pdf)[fe["page"] - 1]
        except Exception:  # noqa: BLE001 — a broken cache entry is skipped, the rest still count
            continue
        x0, y0, x1, y1 = fe["bbox_pt"]
        lines = [l for b in pg.get_text("dict", clip=fitz.Rect(x0, y0, x1, y1))["blocks"] for l in b.get("lines", [])
                 if "".join(s_["text"] for s_ in l["spans"]).strip()]
        if len(lines) < 5:
            continue
        w, h = (x1 - x0) / 72, (y1 - y0) / 72
        rows.append((c.get("figure_type"), "double" if w >= 5.5 else "single", len(lines), len(lines) / (w * h)))
    out_d: dict = {"source": "paperfig kb density --measure: text lines inside each card's recorded figure box",
                   "n": len(rows), "budgets": {}}
    def pct(a, p):
        a = sorted(a)
        return round(a[min(len(a) - 1, int(p * len(a)))], 1)
    for t in sorted({r[0] for r in rows if r[0]}):
        for wcls in ("double", "single"):
            sel = [r for r in rows if r[0] == t and r[1] == wcls]
            if len(sel) < 8:
                continue
            out_d["budgets"][f"{t}/{wcls}"] = {"n": len(sel),
                "labels": {f"p{q}": pct([r[2] for r in sel], q / 100) for q in (25, 50, 75, 90)},
                "per_in2": {f"p{q}": pct([r[3] for r in sel], q / 100) for q in (25, 50, 75, 90)}}
    Path(out or DENSITY_FILE).write_text(json.dumps(out_d, indent=1), encoding="utf-8")
    return out_d


def density_budget(figure_type: str = "overview", width: str = "double") -> dict | None:
    """The measured label budget for this kind of figure (kb/density.json), or None."""
    try:
        d = json.loads(DENSITY_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    b = d.get("budgets", {})
    return b.get(f"{figure_type}/{width}") or b.get(f"overview/{width}")


def _named(png: Path, card_id: str) -> Path:
    """A crop is saved under its card's id: two cards' 'fig2.png' in one folder overwrote each other (2026-12-15)."""
    dst = png.with_name(f"{card_id}.png")
    png.replace(dst)
    return dst


def fetch_card_crop(card_id: str, out_dir, kb_dir=None) -> Path:
    """Download a card's paper and crop its figure again (no local image cache) — the crop the card was written from
    when its box is recorded."""
    from . import refs
    k = load_kb(kb_dir)
    c = k.cards.get(card_id)
    if c is None:
        raise PaperFigError(f"no card '{card_id}' in the knowledge base")
    key, url, fig = fetch_recipe(c)
    if not key:
        raise PaperFigError(f"card '{card_id}' has no fetch recipe (arXiv id or pdf_url) — add `fetch` to it")
    pdf = refs.fetch_url(url, key) if url else refs.fetch(key)
    f = c.get("fetch") if isinstance(c.get("fetch"), dict) else {}
    if f.get("page") and f.get("bbox_pt"):
        return _named(Path(refs.crop_bbox(pdf, f["page"], f["bbox_pt"], Path(out_dir) / f"fig{fig}.png")), card_id)
    crops = refs.crop_figures(pdf, Path(out_dir), numbers={fig})
    for cr in crops:
        if cr.problem:
            raise PaperFigError(f"{card_id}: figure {fig} — {cr.problem}")
        return _named(Path(cr.png), card_id)
    raise PaperFigError(f"{card_id}: figure {fig} not found in {pdf}")


# which published figures show a form of paperfig/must_show.py: by how they divide the page, or by what their core relation is
FORM_CARDS = {"one-plane": ("partition", "single"), "lanes": ("partition", "lanes"), "stages": ("partition", "stage-panels"),
              "axis": ("relation", "sequence"), "on-data": ("relation", "on-structure"), "loop": ("relation", "iteration"),
              "compare": ("relation", "alternatives"), "two-level": ("relation", "zoom")}


def arrangements(partition=None, relation=None, facets: dict | None = None, figure_type=None, n: int = 10,
                 exclude_paper=None, kb_dir=None, data=None, form: str | None = None) -> list[dict]:
    """Published arrangements to take a layout skeleton from (plan layout.skeleton_from), any domain — asked for in
    ③ once `structure` is derived, so the derivation comes first. Filtered by the plan's partition; ranked by the
    derived core relation (+3; drawn as a secondary relation +1), shared method facets (`_method_score`), the
    figure type (+1) and design quality (0.5 per point). A key inside the content (`legend_at: inside`) is flagged
    and ranked down (layout.md § 6: a legend never sits between the content)."""
    k = load_kb(kb_dir, data)
    ex = {paper_key(x) for x in (exclude_paper or []) if x}
    f = facets or {}
    by, value = FORM_CARDS[form] if form else (None, None)
    hits = []
    for cid, c in k.cards.items():
        arr = c.get("arrangement")
        if not isinstance(arr, dict) or (ex and ex & _card_keys(c)):
            continue
        if partition and arr.get("partition") != partition:
            continue
        st = c.get("structure") if isinstance(c.get("structure"), dict) else {}
        core = (st.get("core") or {}).get("relation")
        if form and (core if by == "relation" else arr.get("partition")) != value:
            continue
        score, why = _method_score(c.get("taxonomy"), f.get("paradigm"), f.get("family"), f.get("architecture"),
                                   f.get("training"), f.get("modality"))
        if relation and core == relation:
            score += 3; why.insert(0, f"core relation {relation}")
        elif relation and any(isinstance(r, dict) and r.get("type") == relation for r in st.get("relations", []) or []):
            score += 1; why.insert(0, f"draws {relation}")
        if figure_type and _same_type(c.get("figure_type"), figure_type):
            score += 1
        q = int((st.get("quality") or {}).get("score") or 0)
        score += 0.5 * q
        flag = None
        if arr.get("legend_at") == "inside":
            score -= 2; flag = "legend inside the content — not a model for the key (layout.md § 6)"
        hits.append({"id": cid, "title": c.get("title"), "figure_type": c.get("figure_type"),
                     "domains": c.get("domains"), "core_relation": core, "quality": q, "score": round(score, 2),
                     "why": why, "flag": flag, "arrangement": arr, "lesson": c.get("lesson"), "file": c.get("_file")})
    hits.sort(key=lambda h: (-h["score"], h["id"]))
    return hits[:max(0, int(n))]


def forms(relation: str, n: int = 8, min_quality: int = 1, exclude_paper=None, kb_dir=None, data=None,
          cards: dict | None = None, facets: dict | None = None, domain: str | None = None) -> list[dict]:
    """Published figures that draw `relation` (references/derive.md), for calibrating a derived design: figures
    whose core relation it is first, then those that draw it as a secondary relation; within each, the same method
    (`facets`, `_method_score`) and `domain` first, then the better designed (structure.quality.score;
    `min_quality` keeps poor ones out), then by id. Each hit carries the form that figure gives it. (By quality
    alone — 4–5 is most cards' score — a graph paper got rendering and attention-kernel figures first.)"""
    f = facets or {}
    allc = cards if cards is not None else load_kb(kb_dir, data).cards
    ex = {paper_key(x) for x in (exclude_paper or []) if x}
    hits = []
    for cid, c in allc.items():
        st = c.get("structure")
        if not isinstance(st, dict) or (ex and ex & _card_keys(c)):
            continue
        q = int((st.get("quality") or {}).get("score") or 0)
        if q < min_quality:
            continue
        core = (st.get("core") or {}).get("relation") == relation
        form = next((r.get("form") for r in st.get("relations", []) or [] if r.get("type") == relation), None)
        if not core and form is None:
            continue
        ms, _ = _method_score(c.get("taxonomy"), f.get("paradigm"), f.get("family"), f.get("architecture"),
                              f.get("training"), f.get("modality"))
        near = ms + (2.0 if domain and domain in (c.get("domains") or []) else 0.0)
        hits.append({"id": cid, "title": c.get("title"), "venue": c.get("venue"), "year": c.get("year"),
                     "near": near,
                     "core": core, "form": (st.get("core") or {}).get("what") if core and not form else form,
                     "quality": q, "strengths": (st.get("quality") or {}).get("strengths"),
                     "weaknesses": (st.get("quality") or {}).get("weaknesses"), "lesson": c.get("lesson")})
    hits.sort(key=lambda h: (not h["core"], -h["near"], -h["quality"], h["id"]))
    return hits[:max(0, int(n))]


def gaps(kb_dir=None, data=None, thin=3, cards: dict | None = None) -> dict:
    """What to add next: cards without facets or structure, recurring 'other' notes (new vocabulary), thin
    families."""
    k = load_kb(kb_dir, data)
    if cards is not None:
        k.cards = cards
    voc = load_taxonomy(kb_dir)
    untagged = sorted(cid for cid, c in k.cards.items() if not isinstance(c.get("taxonomy"), dict))
    notes: dict = {}
    fam: dict = {f: 0 for f in voc["family"] if f != "other"}
    for c in k.cards.values():
        t = c.get("taxonomy")
        if not isinstance(t, dict):
            continue
        if t.get("family") in fam:
            fam[t["family"]] += 1
        if t.get("note") and ("other" in [t.get("family")] + list(t.get("architecture", [])) + list(t.get("training", []))
                              + list(t.get("depicts", []))):
            key = " ".join(t["note"].lower().split())
            notes[key] = notes.get(key, 0) + 1
    known = {x.lower() for x in voc.get("paradigms", [])}
    new_par: dict = {}
    for c in k.cards.values():
        par = (c.get("taxonomy") or {}).get("paradigm") if isinstance(c.get("taxonomy"), dict) else None
        if par and par.lower() not in known:
            new_par[par] = new_par.get(par, 0) + 1
    no_fetch = sorted(cid for cid, c in k.cards.items() if not fetch_recipe(c)[0])
    no_structure = sorted(cid for cid, c in k.cards.items() if not isinstance(c.get("structure"), dict))
    return {"untagged": untagged, "no_fetch": no_fetch, "no_structure": no_structure, "other_notes": sorted(notes.items(), key=lambda x: (-x[1], x[0])),
            "new_paradigms": sorted(new_par.items(), key=lambda x: (-x[1], x[0])),
            "thin_families": sorted(f for f, n in fam.items() if n < thin), "family_counts": fam}


def write_cards_pack(cards_dir: Path, out: Path) -> int:
    """Pack every cards/*.json into one compressed file (CARDS_PACK) that _load_cards reads like the loose files. bz2: 264 KB less than gzip
    of the 3 MB a skill host allows, 2026-12-30."""
    cards = [json.loads(f.read_text(encoding="utf-8")) for f in sorted(Path(cards_dir).glob("*.json"))]
    if not cards:
        raise PaperFigError(f"no cards to pack in {cards_dir}")
    cards.sort(key=lambda c: (str((c.get("domains") or [""])[0]), str(c.get("figure_type"))))  # alike cards side by side: 24 KB less
    fields = {k: [c.get(k, _ABSENT) for c in cards] for k in dict.fromkeys(k for c in cards for k in c)}  # by field: 30 KB less again
    body = json.dumps({"about": "The repo's cards/*.json in one file (tools/release_zip.py) — do not edit; edit "
                                "cards/<id>.json in the repo.", "count": len(cards), "cards": fields},
                      separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    import bz2
    Path(out).write_bytes(bz2.compress(body, 9))
    return len(cards)


def _unpacked(pack: Path) -> bytes:
    try:
        import bz2
    except ImportError:  # a Python built without it: the program of that name is on every macOS and Linux
        import subprocess
        try:
            return subprocess.run(["bzip2", "-dc", str(pack)], capture_output=True, check=True).stdout
        except (OSError, subprocess.CalledProcessError) as e:
            raise ValueError(f"this Python has no bz2 module and `bzip2` did not read it: {e}") from e
    return bz2.decompress(pack.read_bytes())


def _read_pack(pack: Path) -> list[dict]:
    """A shipped pack that cannot be read is a broken install, not an empty knowledge base: fail loudly."""
    try:
        data = json.loads(_unpacked(pack).decode("utf-8"))
    except (OSError, EOFError, ValueError) as e:
        raise PaperFigError(f"{pack}: unreadable card pack ({e}) — reinstall the skill") from e
    fields = data.get("cards") if isinstance(data, dict) else None
    if not isinstance(fields, dict) or not fields or {len(v) for v in fields.values()} != {data.get("count")}:
        raise PaperFigError(f"{pack}: not a card pack (needs 'cards' and a matching 'count') — reinstall the skill")
    cards = [{k: v[i] for k, v in fields.items() if v[i] != _ABSENT} for i in range(data["count"])]
    return sorted(cards, key=lambda c: f"{c.get('id')}.json")  # the loose files' order


def _load_cards(d: Path, layer: str, k: KB, pack: Path | None = None) -> None:
    packed = set()
    if pack is not None and pack.is_file():
        for c in _read_pack(pack):
            cid = c.get("id") if isinstance(c, dict) else None
            if not isinstance(cid, str) or cid in k.cards:
                k.problems.append(f"{layer}: {pack.name}: a card without an id or with a duplicate id ({cid!r})")
                continue
            # its file name in the repo, so labels and the id = file-name check read as for a loose card
            k.cards[cid] = dict(c, layer=layer, _file=str(d / f"{cid}.json"))
            packed.add(cid)
    if not d.is_dir():
        return
    for f in sorted(d.glob("*.json")):
        c = _read(f, k.problems, f"{layer}: cards/{f.name}")
        if not isinstance(c, dict):
            continue
        cid = c.get("id")
        if cid in packed:  # a card edited or added after install (MODE=repo) replaces its packed copy
            packed.discard(cid)
        elif cid in k.cards:
            k.problems.append(f"{layer}: cards/{f.name}: duplicate card id '{cid}' (already in the {k.cards[cid]['layer']} layer)")
            continue
        c = dict(c, layer=layer, _file=str(f))
        k.cards[cid if isinstance(cid, str) else f.stem] = c


PRIOR_FORMS = {  # how published figures draw their components, measured on the cards (user, 2026-12-02: icons,
    # roles and steps were almost never chosen — 2 icons in 11 corpus figures against 50–70 % in agent/robotics fields)
    "icons": lambda c, t: "icon" in (c.get("elements") or []),
    "roles": lambda c, t: bool(re.search(r"\b(person|human|user|people|annotator|doctor|radiologist|patient|robot|"
                                         r"cartoon|avatar|character|persona)s?\b", t)),
    "steps": lambda c, t: bool(re.search(r"numbered|circled (number|digit)|step [0-9]|①", t)),
    "bubbles": lambda c, t: bool(re.search(r"speech bubble|chat bubble|dialog", t)),
    "data": lambda c, t: bool({"thumbnail", "image-grid"} & set(c.get("elements") or [])),
    "plots": lambda c, t: "plot" in (c.get("elements") or []),
}
PRIOR_MIN_CARDS = 8  # fewer cards in a field: its shares say little, the whole knowledge base speaks instead


def priors(domain: str | None, kb_dir=None, data=None, cards: dict | None = None) -> dict:
    """{"domain", "n", "fallback", form: share} — the share of the field's published figures that draw something as
    an icon, a role character, numbered steps, speech bubbles, data pictures, plots."""
    allc = list((cards if cards is not None else load_kb(kb_dir, data).cards).values())
    mine = [c for c in allc if domain and domain in (c.get("domains") or [])]
    fallback = len(mine) < PRIOR_MIN_CARDS
    use = allc if fallback else mine
    text = lambda c: " ".join(str(c.get(k, "")) for k in ("shapes_depth", "grouping", "layout_note",  # noqa: E731
                                                          "proposed_highlight", "lesson")).lower()
    out = {"domain": domain, "n": len(use), "fallback": fallback}
    for k, f in PRIOR_FORMS.items():
        out[k] = round(sum(1 for c in use if f(c, text(c))) / max(1, len(use)), 2)
    return out


def priors_line(p: dict) -> str:
    where = f"all {p['n']} cards ({p['domain']} has too few)" if p["fallback"] else f"{p['domain']} ({p['n']} cards)"
    return (f"{where}: icons {p['icons']:.0%} · roles as characters {p['roles']:.0%} · numbered steps "
            f"{p['steps']:.0%} · speech bubbles {p['bubbles']:.0%} · data pictures {p['data']:.0%} · plots {p['plots']:.0%}")


def load_kb(kb_dir=None, data=None) -> KB:
    root = Path(kb_dir) if kb_dir else REPO_KB
    k = KB(root, Path(data) if data else data_dir())
    f = _read(root / "formats.json", k.problems, "formats")
    k.formats = (f or {}).get("venues", {}) if isinstance(f, dict) else {}
    p = _read(root / "palettes.json", k.problems, "palettes")
    k.palettes = (p or {}).get("palettes", {}) if isinstance(p, dict) else {}
    t = _read(root / "typography.json", k.problems, "typography")
    k.typography = (t or {}).get("rules", []) if isinstance(t, dict) else []
    pr = _read(root / "principles.json", k.problems, "principles") if (root / "principles.json").is_file() else None
    k.principles = (pr or {}).get("rules", []) if isinstance(pr, dict) else []
    s = _read(root / "styles.json", k.problems, "styles")
    k.styles = (s or {}).get("styles", {}) if isinstance(s, dict) else {}
    ddir = REPO_DOMAINS if root == REPO_KB else root / "domains"  # another kb_dir (tests) keeps both inside it
    for df in sorted(ddir.glob("*.json")) if ddir.is_dir() else []:
        d = _read(df, k.problems, f"domains/{df.name}")
        if isinstance(d, dict):
            k.domains[d.get("id") or df.stem] = dict(d, _file=str(df))
    _load_cards(REPO_CARDS if root == REPO_KB else root / "cards", "repo", k, pack=root / CARDS_PACK)
    _load_cards(k.data / "cards", "user", k)
    return k


def _src_ok(src, need=("url",)) -> bool:
    return isinstance(src, dict) and all(isinstance(src.get(n), str) and src[n].strip() for n in need) \
        and str(src.get("url", "")).startswith(("http://", "https://"))


def validate(kb_dir=None, data=None) -> list[str]:
    k = load_kb(kb_dir, data)
    probs = list(k.problems)
    for key, v in k.formats.items():
        if not isinstance(v, dict) or not str(v.get("source_url", "")).startswith("http") or not v.get("evidence"):
            probs.append(f"formats.{key}: no source (needs source_url + evidence)")
            continue
        for n in ("textwidth_in", "columnwidth_in"):
            if not isinstance(v.get(n), (int, float)) or v[n] <= 0:
                probs.append(f"formats.{key}: {n} must be a positive number")
    for key, v in k.palettes.items():
        if not isinstance(v, dict):
            probs.append(f"palettes.{key}: not an object")
            continue
        if not _src_ok(v.get("source"), ("url", "read")):
            probs.append(f"palettes.{key}: no source (needs source.url + source.read)")
        cols = v.get("colors")
        if not isinstance(cols, list) or len(cols) < 2 or not all(isinstance(c, str) and _HEX.match(c) for c in cols):
            probs.append(f"palettes.{key}: colors must be a list of at least 2 #rrggbb values")
        if v.get("kind") not in PALETTE_KINDS:
            probs.append(f"palettes.{key}: kind must be one of {sorted(PALETTE_KINDS)}")
        if "safety" in v:
            if not str((v["safety"] or {}).get("source", "")).startswith("computed:"):
                probs.append(f"palettes.{key}: safety must carry source 'computed: ...'")
            elif isinstance(cols, list) and all(isinstance(c, str) and _HEX.match(c) for c in cols):
                fresh = palette_safety(cols)["min_de"]
                old = (v["safety"] or {}).get("min_de", {})
                if any(abs(fresh[x] - float(old.get(x, -99))) > 0.05 for x in fresh):
                    probs.append(f"palettes.{key}: safety numbers are stale (recompute with kb.palette_safety)")
    seen_rules = set()
    for i, (sec, r) in enumerate([("typography", r) for r in k.typography] + [("principles", r) for r in k.principles]):
        rid = r.get("id", f"#{i}") if isinstance(r, dict) else f"#{i}"
        if (sec, rid) in seen_rules:
            probs.append(f"{sec}.{rid}: duplicate rule id")
        seen_rules.add((sec, rid))
        if not isinstance(r, dict) or not r.get("text") or not isinstance(r.get("applies_to"), list):
            probs.append(f"{sec}.{rid}: needs text and applies_to")
        if not isinstance(r, dict) or not _src_ok(r.get("source"), ("url", "quote")):
            probs.append(f"{sec}.{rid}: no source (needs source.url + a verbatim source.quote)")
        if isinstance(r, dict) and "lint" in r:
            from .lint import CHECKS

            for name in r["lint"] if isinstance(r["lint"], list) else [r["lint"]]:
                if name not in CHECKS:
                    probs.append(f"typography.{rid}: lint check '{name}' does not exist")
    for sid, s in k.styles.items():
        if not isinstance(s, dict) or not s.get("file") or not (k.root.parent / s["file"]).is_file():
            probs.append(f"styles.{sid}: style file missing ({(s or {}).get('file') if isinstance(s, dict) else s})")
            continue
        for cid in s.get("evidence_cards", []):
            if cid not in k.cards:
                probs.append(f"styles.{sid}: evidence card '{cid}' does not exist")
    for did, d in k.domains.items():
        if Path(d["_file"]).stem != did:
            probs.append(f"domains/{Path(d['_file']).name}: id '{did}' must match the file name")
        convs = d.get("conventions")
        if not d.get("name") or not isinstance(convs, list):
            probs.append(f"domains.{did}: needs name and a conventions list")
            continue
        for j, cv in enumerate(convs):
            ev = cv.get("evidence_cards", []) if isinstance(cv, dict) else []
            if not isinstance(cv, dict) or not cv.get("text"):
                probs.append(f"domains.{did}.conventions[{j}]: needs text")
            if len(set(ev)) < 2:
                probs.append(f"domains.{did}.conventions[{j}]: needs at least 2 evidence cards, has {len(set(ev))}")
            for cid in ev:
                if cid not in k.cards:
                    probs.append(f"domains.{did}.conventions[{j}]: evidence card '{cid}' does not exist")
            cw = cv.get("conflicts_with") if isinstance(cv, dict) else None
            if cw is not None and (not isinstance(cw, str) or word_count(cw) < 3):
                probs.append(f"domains.{did}.conventions[{j}]: conflicts_with must say which skill rule and why")
    by_fig = {}
    for cid, c in k.cards.items():
        label = f"{'user: ' if c['layer'] == 'user' else ''}cards/{Path(c['_file']).name}"
        body = {x: y for x, y in c.items() if x not in ("layer", "_file")}
        probs += [f"{label}: {p}" for p in card_problems(body)]
        if Path(c["_file"]).stem != cid:
            probs.append(f"{label}: id '{cid}' must match the file name")
        fk = (paper_key(c.get("paper_url", "")), c.get("figure"))
        if fk in by_fig:
            probs.append(f"{label}: duplicate of card '{by_fig[fk]}' (same paper and figure)")
        else:
            by_fig[fk] = cid
    idx = k.root / "index.json"
    # the release ships the cards packed and leaves out the index (generated from them, read only by this check)
    released = not idx.is_file() and (k.root / CARDS_PACK).is_file()
    if any(c.get("layer") == "repo" for c in k.cards.values()) and not released:
        want = build_index(kb_dir, data)
        have = _read(idx, [], "index") if idx.is_file() else None
        if have != json.loads(json.dumps(want)):
            probs.append("index.json is missing or stale — run `paperfig kb index` after changing cards")
    return probs


def kb_version(root: Path) -> str | None:
    try:
        r = subprocess.run(["git", "-C", str(root), "rev-parse", "--short", "HEAD"], capture_output=True, text=True, timeout=10)
        return r.stdout.strip() or None if r.returncode == 0 else None
    except (OSError, subprocess.SubprocessError):
        return None


def query(domain: str, venue: str | None = None, exclude_paper=None, n_cards: int = 8,
          kb_dir=None, data=None, run_cards=None, facets: dict | None = None, figure_type=None) -> dict:
    """`exclude_paper`: one or several papers (the paper being drawn, figures the scout rejected as redraws of it).
    `run_cards`: this run's own card directory — the most similar references, ranked first; nothing is filed.
    `facets` (the analysis' taxonomy) and `figure_type` rank the domain's cards: same method first, then the same
    kind of figure, then the better designed; venue only breaks ties (it said nothing about the method, and year
    sorted the field's founding figures last)."""
    k = load_kb(kb_dir, data)
    notes = [f"kb problem: {p}" for p in k.problems]
    if run_cards:
        rd = Path(run_cards)
        for f in sorted(rd.glob("*.json")) if rd.is_dir() else []:
            c = _read(f, notes, f"run card {f.name}")
            probs = card_problems(c) if isinstance(c, dict) else ["not a JSON object"]
            if probs:
                notes.append(f"run card {f.name} skipped: {'; '.join(probs)[:200]}")
                continue
            k.cards[c["id"]] = dict(c, layer="run", _file=str(f))
        if not rd.is_dir():
            notes.append(f"run card directory {rd} does not exist")
    fmt = k.formats.get(venue.lower()) if venue else None
    if venue and fmt is None:
        notes.append(f"venue '{venue}' is not in kb/formats.json (known: {', '.join(sorted(k.formats))}) — "
                     "give figure.width in inches")
    dom = k.domains.get(domain)
    if dom is None:
        notes.append(f"no domain volume for '{domain}' (known: {', '.join(sorted(k.domains)) or 'none yet'})")
    cards = [c for c in k.cards.values() if domain in (c.get("domains") or []) or c.get("layer") == "run"]
    run_figs = {(paper_key(c.get("paper_url", "")), c.get("figure")) for c in cards if c.get("layer") == "run"}
    if run_figs:  # a run's card shadows a repo/user card of the same paper figure (no duplicate in the brief)
        cards = [c for c in cards if c.get("layer") == "run"
                 or (paper_key(c.get("paper_url", "")), c.get("figure")) not in run_figs]
    excluded: set = set()
    for ex in ([exclude_paper] if isinstance(exclude_paper, str) else exclude_paper or []):
        key, before = paper_key(ex), len(cards)
        excluded |= {cid for cid, c in k.cards.items() if key in _card_keys(c)}
        cards = [c for c in cards if key not in _card_keys(c)]
        if before - len(cards):
            notes.append(f"excluded {before - len(cards)} card(s) of {key}")
    if dom is not None and excluded:  # a blind run must not read conventions drawn from the excluded figure
        kept, dropped, trimmed = [], 0, 0
        for cv in dom.get("conventions", []):
            ev = [c for c in cv.get("evidence_cards", []) if c not in excluded]
            if len(set(ev)) < 2:
                dropped += 1
                continue
            trimmed += len(ev) < len(cv.get("evidence_cards", []))
            kept.append(dict(cv, evidence_cards=ev))
        dom = dict(dom, conventions=kept)
        if dropped or trimmed:
            notes.append(f"excluded paper: dropped {dropped} domain convention(s) resting on it, removed its cards from "
                         f"the evidence of {trimmed} other(s)")
    if dom is not None:  # observed habits that contradict the skill's rules are listed apart, never as instructions
        convs = dom.get("conventions", [])
        dom = dict(dom, conventions=[c for c in convs if not c.get("conflicts_with")],
                   conventions_not_followed=[c for c in convs if c.get("conflicts_with")])
        dom["precedence"] = ("Conventions are observed practice in this field. The skill's principles (references/"
                             "derive.md, layout.md, design.md) win where they disagree; conventions_not_followed "
                             "are habits of the field this skill does not copy, with the rule they break.")
    v = (venue or "").lower()
    f = facets or {}

    def rank(c):
        ms, _ = _method_score(c.get("taxonomy"), f.get("paradigm"), f.get("family"), f.get("architecture"),
                              f.get("training"), f.get("modality"))
        st = c.get("structure") if isinstance(c.get("structure"), dict) else {}
        q = int((st.get("quality") or {}).get("score") or 0)
        same = _same_type(c.get("figure_type"), figure_type or "overview")
        return (c.get("layer") != "run", -ms, not same, -q, str(c.get("venue", "")).lower() != v, c["id"])

    cards.sort(key=rank)
    if not cards:
        notes.append(f"no figure cards for domain '{domain}'")
    typo = [r for r in k.typography if isinstance(r, dict) and ("all" in r.get("applies_to", []) or v in
                                                                [a.lower() for a in r.get("applies_to", [])])]
    return {
        "domain": {x: y for x, y in dom.items() if x != "_file"} if dom else None,
        "venue": venue, "format": fmt, "palettes": k.palettes, "typography": typo, "styles": k.styles,
        "principles": k.principles,
        "cards": [{x: y for x, y in c.items() if x != "_file"} for c in cards[:max(0, int(n_cards))]],
        # arrangements are asked for in ③, after the structure is derived: `kb arrangements` (all 441 here were
        # ~250 KB, 3/4 of the brief, unranked, and began past a default read's 2000 lines)
        "notes": notes, "kb_version": kb_version(k.root),
    }


def add_card(card: dict, data=None, kb_dir=None) -> Path:
    """Add a card to the user layer (never the repo); refuses invalid cards and duplicates."""
    probs = card_problems(card)
    if probs:
        raise PaperFigError("card rejected: " + "; ".join(probs))
    k = load_kb(kb_dir, data)
    if card["id"] in k.cards:
        raise PaperFigError(f"card id '{card['id']}' already exists in the {k.cards[card['id']]['layer']} layer")
    fk = (paper_key(card["paper_url"]), card["figure"])
    for c in k.cards.values():
        if (paper_key(c.get("paper_url", "")), c.get("figure")) == fk:
            raise PaperFigError(f"a card for this paper's figure {card['figure']} is already in the {c['layer']} layer "
                                f"as '{c['id']}'")
    out = k.data / "cards" / f"{card['id']}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = out.with_suffix(".part")
    tmp.write_text(json.dumps(card, indent=1, ensure_ascii=False), encoding="utf-8")
    tmp.replace(out)
    return out



def find_cards(paper: str, figure: int, kb_dir=None, data=None) -> list[str]:
    """Ids of existing cards (repo or user layer) for this paper's figure — reuse them instead of writing a new one."""
    key = paper_key(paper)
    return sorted(cid for cid, c in load_kb(kb_dir, data).cards.items()
                  if c.get("figure") == figure and key in _card_keys(c))


def harvest(run_dir, kb_dir=None, data=None) -> dict:
    """Keep a finished run's valid cards: add them to the user layer, skipping invalid ones and duplicates
    (same id, or same paper + figure). Never touches the repo layer."""
    added, skipped = [], []
    for f in sorted((Path(run_dir) / "refs" / "cards").glob("*.json")):
        try:
            c = json.loads(f.read_text(encoding="utf-8"))
            add_card(c, data=data, kb_dir=kb_dir)
            added.append(c["id"])
        except (OSError, ValueError, PaperFigError, KeyError, TypeError):
            skipped.append(f.stem)
    return {"added": added, "skipped": skipped}


def copy_card(card_id: str, out_dir, kb_dir=None, data=None) -> Path:
    """Copy an existing card into a run's card directory, so a reused card serves the run like a new one
    (style derive, --cards, the brief, the critic's MODEL)."""
    k = load_kb(kb_dir, data)
    c = k.cards.get(card_id)
    if c is None:
        raise PaperFigError(f"no card '{card_id}' in the knowledge base")
    out = Path(out_dir) / f"{card_id}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps({x: y for x, y in c.items() if x not in ("layer", "_file")}, indent=1, ensure_ascii=False),
                   encoding="utf-8")
    return out


def readable(hits: list[dict], beside, kb_dir=None) -> list[dict]:
    """Each hit with the `file` its card can be read at. An installed package holds the cards in one packed file, and a run was told
    to read `cards/<id>.json` that is not there (2026-12-29): such a card is written to `kb-cards/` beside the output."""
    k = load_kb(kb_dir)
    out = []
    for h in hits:
        f = Path(k.cards[h["id"]]["_file"])
        out.append(dict(h, file=str(f if f.is_file() else copy_card(h["id"], Path(beside) / "kb-cards", kb_dir).resolve())))
    return out


THIN = 6  # fewer cards than this and a domain's conventions rest on too little evidence
STALE_SHARE = 0.3  # a volume citing fewer of its domain's cards than this share was summarised too early
TYPES = ("overview", "teaser", "module-detail")


def coverage(kb_dir=None, data=None) -> dict:
    """Per domain: card count, figure types and what is missing — the skill's own map of its blind spots."""
    k = load_kb(kb_dir, data)
    doms: dict = {}
    for c in k.cards.values():
        t = "overview" if c.get("figure_type") == "composite" else c.get("figure_type")
        for d in c.get("domains") or []:
            e = doms.setdefault(d, {"cards": 0, "types": {}})
            e["cards"] += 1
            e["types"][t] = e["types"].get(t, 0) + 1
    for d in k.domains:
        doms.setdefault(d, {"cards": 0, "types": {}})
    for d, e in doms.items():
        e["volume"] = d in k.domains
        e["missing_types"] = [t for t in TYPES if not e["types"].get(t)]
        e["thin"] = e["cards"] < THIN or not e["volume"]
        if e["volume"] and e["cards"]:  # a volume summarised from early batches only: re-run domain-summarizer
            cited = {c for cv in k.domains[d].get("conventions", []) for c in cv.get("evidence_cards", [])}
            e["cited"] = len(cited)
            e["stale"] = e["cards"] >= 2 * THIN and len(cited) < STALE_SHARE * e["cards"]
    # a card none of whose domains has a volume never reaches a brief (`kb match` / `kb arrangements` still find it)
    orphans = sorted(cid for cid, c in k.cards.items() if not any(d in k.domains for d in c.get("domains") or []))
    return {"domains": dict(sorted(doms.items())), "cards": len(k.cards), "no_volume": orphans}


def conventions(domain: str | None = None, figure_type: str | None = None, kb_dir=None, data=None,
                exclude_paper: str | None = None) -> dict:
    """How published figures of this field and kind are drawn, measured on the cards: how often inputs are real
    pictures, losses are drawn, a legend is used; aspect, chromatic colours and ink. Guides what to draw (SKILL ③) and
    the build's palette check — a field's practice, not a rule."""
    import statistics as st
    k = load_kb(kb_dir, data)
    cards = [c for c in k.cards.values() if (c.get("structure") or {}).get("quality", {}).get("score", 0) >= 3]
    if exclude_paper:  # one paper or several, like the other queries
        ex = {paper_key(x) for x in ([exclude_paper] if isinstance(exclude_paper, str) else exclude_paper) if x}
        cards = [c for c in cards if not ex & _card_keys(c)]
    sel = [c for c in cards if (not domain or domain in (c.get("domains") or []))
           and (not figure_type or c.get("figure_type") == figure_type)]
    scope = f"{domain or 'all areas'} / {figure_type or 'all types'}"
    if len(sel) < 8 and figure_type:  # too few of this kind in the field: the field across kinds
        sel = [c for c in cards if not domain or domain in (c.get("domains") or [])]
        scope = f"{domain or 'all areas'} / all types (fewer than 8 {figure_type} figures)"
    def q(vals, p):
        vals = sorted(v for v in vals if isinstance(v, (int, float)))
        return round(vals[min(len(vals) - 1, int(p * (len(vals) - 1) + 0.5))], 2) if vals else None
    def share(pred):
        return round(sum(1 for c in sel if pred(c)) / len(sel), 2) if sel else None
    arr = lambda c: c.get("arrangement") or {}  # noqa: E731
    meas = lambda c: c.get("measured") or {}  # noqa: E731
    colours = [sum(1 for p in meas(c).get("palette") or [] if not p.get("neutral") and p.get("share", 0) >= 0.02) for c in sel]
    return {"scope": scope, "n": len(sel),
            "real_pictures": share(lambda c: (meas(c).get("photo_share") or 0) > 0.05
                                   or "real" in str(arr(c).get("inputs_as", "")).lower()),
            "losses_drawn": share(lambda c: arr(c).get("losses_at") and not str(arr(c)["losses_at"]).lower().startswith(("none", "no ", "not"))),
            "legend": share(lambda c: arr(c).get("legend_at") not in (None, "none")),
            "aspect": {"p10": q([meas(c).get("aspect") for c in sel], .1),
                       "p25": q([meas(c).get("aspect") for c in sel], .25), "p50": q([meas(c).get("aspect") for c in sel], .5),
                       "p75": q([meas(c).get("aspect") for c in sel], .75), "p90": q([meas(c).get("aspect") for c in sel], .9)},
            "colours": {"p50": q(colours, .5), "p75": q(colours, .75)},
            "ink": {"p50": q([meas(c).get("ink_ratio") for c in sel], .5), "p75": q([meas(c).get("ink_ratio") for c in sel], .75)},
            "mean": st.mean(colours) if colours else None}
