"""CLI: python -m paperfig build|rebuild|lint|extract|codemap|refs|kb|samples|validate|run|bench|doctor|contact ..."""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

from .errors import PaperFigError


def _csv(v):
    return [x.strip() for x in v.split(",") if x.strip()] if v else []


def _figure_style(path):
    try:
        return json.loads(open(path, encoding="utf-8").read()).get("figure", {}).get("style")
    except (OSError, ValueError, AttributeError):
        return None  # the build itself will report the unreadable blueprint


def parse_mix(items) -> dict:
    mix = {}
    for it in items or []:
        if "=" not in it:
            raise SystemExit(f"--mix expects section=style, got {it!r}")
        k, v = it.split("=", 1)
        mix[k.strip()] = v.strip()
    return mix


def _years(text):
    if not text:
        return None

    m = re.fullmatch(r"\s*(\d{4})\s*(?:-\s*(\d{4}))?\s*", text)
    if not m:
        raise PaperFigError(f"--years expects YYYY or YYYY-YYYY, got {text!r}")
    return int(m.group(1)), int(m.group(2) or m.group(1))


def _refs(a) -> int:
    from . import refs

    if a.refs_cmd == "sheet":
        from .contact import compose
        data = json.loads(open(a.refs_json, encoding="utf-8").read())
        panels = [(f"{i} · {s['title'][:60]} · {' '.join(str(x) for x in (s.get('venue'), s.get('year')) if x)}"
                   f"{' · ' + s['role'] if s.get('role') in ('paradigm', 'target') else ''}", s["crop"])
                  for i, s in enumerate(data.get("selected", []), 1)]
        if not panels:
            raise PaperFigError("no selected references to show")
        print(compose(panels, a.out))
        return 0
    if a.refs_cmd == "search":
        venues = [v for v in (a.venues or "").split(",") if v.strip()]
        if a.title:
            res = refs.search_title(a.query)
        else:
            res = refs.search(a.query, years=_years(a.years), venues=venues or None, limit=a.limit,
                              exclude_arxiv=a.exclude_arxiv, exclude_titles=a.exclude_title)
        for n in res.notes:
            print(f"note: {n}", file=sys.stderr)
        for c in res:
            print(f"{c.year or '----'}  {(c.venue or '?')[:12]:12}  {str(c.citations if c.citations is not None else '-'):>6}  "
                  f"{c.arxiv_id or '-':12}  {c.title}")
        if a.out:
            Path(a.out).write_text(json.dumps({"query": a.query, "notes": res.notes, "candidates": [c.to_dict() for c in res]},
                                              indent=1, ensure_ascii=False), encoding="utf-8")
        if not res:
            print("no candidates", file=sys.stderr)
        return 0
    if a.refs_cmd == "fetch":
        if a.url:
            print(refs.fetch_url(a.url, a.arxiv_id))
        else:
            print(refs.fetch(a.arxiv_id))
        return 0
    if a.refs_cmd == "crop":
        nums = None
        if a.figures:
            try:
                nums = {int(x) for x in a.figures.split(",") if x.strip()}
            except ValueError:
                raise PaperFigError(f"--figures expects numbers like 1,3, got {a.figures!r}") from None
        crops = refs.crop_figures(a.pdf, a.out, numbers=nums, dpi=a.dpi)
        bad = 0
        for c in crops:
            if c.problem:
                bad += 1
                print(f"fig{c.number}: PROBLEM — {c.problem}")
            else:
                print(f"fig{c.number}: page {c.page}, {c.layout}, {c.span} -> {c.png}")
        return 0 if len(crops) > bad else 1  # some figures cropped: the scout picks among them (PROBLEM lines say which not)
    raise PaperFigError(f"unknown refs command {a.refs_cmd!r}")


def _kb(a) -> int:
    from . import kb

    if a.kb_cmd == "validate":
        probs = kb.validate()
        for p in probs:
            print(f"problem: {p}")
        k = kb.load_kb()
        layers = {L: sum(1 for c in k.cards.values() if c["layer"] == L) for L in ("repo", "user")}
        print(f"{'FAIL' if probs else 'ok'}: {len(k.formats)} venues, {len(k.palettes)} palettes, {len(k.typography)} "
              f"typography rules, {len(k.styles)} styles, {len(k.domains)} domains, {len(k.cards)} cards "
              f"(repo {layers['repo']}, user {layers['user']}); {len(probs)} problems")
        return 1 if probs else 0
    if a.kb_cmd == "query":
        brief = kb.query(a.domain, a.venue, a.exclude_paper, a.cards, run_cards=a.run_cards,
                         facets=kb.facets_of(a.analysis) if a.analysis else None, figure_type=a.type)
        Path(a.out).write_text(json.dumps(brief, indent=1, ensure_ascii=False), encoding="utf-8")
        for n in brief["notes"]:
            print(f"note: {n}", file=sys.stderr)
        print(f"{a.out}: format {'yes' if brief['format'] else 'no'}, {len(brief['palettes'])} palettes, "
              f"{len(brief['typography'])} rules, domain {'yes' if brief['domain'] else 'no'}, {len(brief['cards'])} cards")
        return 0
    if a.kb_cmd == "conventions":
        from .kb import conventions
        c = conventions(a.domain, a.type, exclude_paper=a.exclude_paper)
        if not c["n"]:  # an unknown domain: say so instead of crashing on empty statistics (a blind run, 2026-12-16)
            from .kb import load_kb
            known = sorted({d for card in load_kb().cards.values() for d in (card.get("domains") or [])})
            print(f"paperfig: no published figures carry domain '{a.domain}' — use one of: {', '.join(known)}",
                  file=sys.stderr)
            return 1
        print(f"{c['scope']} (n={c['n']}): inputs as real pictures {c['real_pictures']:.0%}, losses drawn {c['losses_drawn']:.0%}, "
              f"a legend {c['legend']:.0%}; aspect {c['aspect']['p25']}–{c['aspect']['p75']} (median {c['aspect']['p50']}); "
              f"chromatic colours median {c['colours']['p50']}, p75 {c['colours']['p75']}; ink median {c['ink']['p50']}, p75 {c['ink']['p75']}")
        return 0
    if a.kb_cmd == "arrangements":
        hits = []
        for form in a.form or [None]:
            hits += [dict(h, form=form) if form else h for h in kb.arrangements(
                a.partition, a.relation, kb.facets_of(a.analysis) if a.analysis else None, a.type, a.n, a.exclude_paper, form=form)]
        if a.out:
            hits = kb.readable(hits, Path(a.out).parent)
            Path(a.out).write_text(json.dumps({"query": {k: v for k, v in vars(a).items() if k not in ("cmd", "kb_cmd", "out")},
                                               "hits": hits}, indent=1, ensure_ascii=False), encoding="utf-8")
        for k, h in enumerate(hits):
            if h.get("form") and (k == 0 or hits[k - 1]["form"] != h["form"]):
                print(f"{h['form']}:")
            print(f"{h['score']:5.1f}  {h['id']:32s} {h['arrangement'].get('partition', ''):15s} "
                  f"{', '.join(h['why'])}{'  [' + h['flag'] + ']' if h['flag'] else ''}")
        if not hits:
            print("no published arrangement with this partition — derive it (layout.skeleton_from: derived)")
        return 0
    if a.kb_cmd == "coverage":
        cov = kb.coverage()
        for d, e in cov["domains"].items():
            flag = "THIN" if e["thin"] else "ok"
            types = ", ".join(f"{t} {n}" for t, n in sorted(e["types"].items()))
            miss = f"; no {', '.join(e['missing_types'])}" if e["missing_types"] else ""
            stale = f"; STALE volume (cites {e['cited']} of {e['cards']} cards: re-run domain-summarizer)" if e.get("stale") else ""
            print(f"{flag:4s} {d:24s} {e['cards']:3d} cards ({types}){'' if e['volume'] else '; no domain volume'}{miss}{stale}")
        if cov["no_volume"]:
            print(f"{len(cov['no_volume'])} card(s) in no domain with a volume (never in a brief): {', '.join(cov['no_volume'])}")
        return 0
    if a.kb_cmd == "find":
        ids = kb.find_cards(a.paper, a.figure)
        print("\n".join(ids) if ids else "none")
        return 0
    if a.kb_cmd == "copy-card":
        print(kb.copy_card(a.card_id, a.out_dir))
        return 0
    if a.kb_cmd == "harvest":
        res = kb.harvest(a.run)
        print(f"added {len(res['added'])}: {', '.join(res['added']) or '-'}; skipped {len(res['skipped'])}: {', '.join(res['skipped']) or '-'}")
        return 0
    if a.kb_cmd == "add-card":
        try:
            card = json.loads(Path(a.card).read_text(encoding="utf-8"))
        except (OSError, ValueError) as e:
            raise PaperFigError(f"cannot read card {a.card}: {e}") from e
        print(kb.add_card(card))
        return 0
    if a.kb_cmd == "measure":
        from .cardmeasure import measure

        m = measure(a.png)
        if a.into:
            try:
                card = json.loads(Path(a.into).read_text(encoding="utf-8"))
            except (OSError, ValueError) as e:
                raise PaperFigError(f"cannot read card {a.into}: {e}") from e
            card["measured"] = m
            Path(a.into).write_text(json.dumps(card, indent=1, ensure_ascii=False), encoding="utf-8")
        print(json.dumps(m, indent=1))
        return 0
    if a.kb_cmd == "index":
        out = kb.write_index()
        print(f"{out} ({kb.build_index()['count']} figures)")
        return 0
    if a.kb_cmd == "priors":
        print(kb.priors_line(kb.priors(a.domain)))
        return 0
    if a.kb_cmd == "forms":
        hits = kb.forms(a.relation, n=a.n, min_quality=a.min_quality, exclude_paper=a.exclude_paper,
                        facets=kb.facets_of(a.analysis) if a.analysis else None, domain=a.domain)
        if a.out:
            Path(a.out).write_text(json.dumps({"relation": a.relation, "hits": hits}, indent=1, ensure_ascii=False),
                                   encoding="utf-8")
        for h in hits:
            print(f"{h['quality']}  {'core' if h['core'] else '    '}  {h['id']:32s} {h['form']}")
        if not hits:
            print(f"no card records a '{a.relation}' relation yet — the derivation stands on references/derive.md alone")
        return 0
    if a.kb_cmd == "match":
        hits = kb.match(paradigm=a.paradigm, family=a.family, architecture=_csv(a.architecture),
                        training=_csv(a.training), partition=a.partition, modality=_csv(a.modality),
                        exclude_paper=a.exclude_paper, n=a.n)
        if a.out:
            Path(a.out).write_text(json.dumps({"query": {k: v for k, v in vars(a).items() if k not in ("cmd", "kb_cmd", "out")},
                                               "hits": hits}, indent=1, ensure_ascii=False), encoding="utf-8")
        for h in hits:
            print(f"{h['score']:4.1f}  {h['id']:32s} {', '.join(h['why'])}")
        if a.paradigm and not kb.known_paradigm(a.paradigm):  # exact match only: a misspelt name scored nothing
            near = kb.nearest_paradigms(a.paradigm)
            print(f"note: no card has paradigm '{a.paradigm}' — it scored nothing"
                  + (f"; did you mean {', '.join(near)}?" if near else ""), file=sys.stderr)
        if not hits:
            print("no figure shares a method facet — say so in refs.json and rely on the content search")
        return 0
    if a.kb_cmd == "gaps":
        print(json.dumps(kb.gaps(), indent=1, ensure_ascii=False))
        return 0
    if a.kb_cmd == "fetch-crop":
        print(kb.fetch_card_crop(a.card_id, a.out_dir))
        return 0
    if a.kb_cmd == "density":
        import json as _json
        if a.measure:
            d = kb.measure_density()
            print(f"measured {d['n']} figures → {kb.DENSITY_FILE}")
        b = kb.density_budget(a.type, a.width)
        if not b:
            raise PaperFigError(f"no measured budget for {a.type}/{a.width} — run `kb density --measure` (maintainers)")
        print(f"{a.type}/{a.width} (n={b['n']} published figures): labels median {b['labels']['p50']:.0f}, "
              f"aim at or below it (p75 {b['labels']['p75']:.0f}); labels per sq in median {b['per_in2']['p50']}, "
              f"above {b['per_in2']['p75']} (p75) the build refuses the figure")
        return 0
    if a.kb_cmd == "style":
        import json as _json
        from .contact import compose
        out = Path(a.out)
        hits = kb.style_refs(a.domain, a.type, a.venue, a.n, a.exclude_paper)
        cands, notes = [], []
        for h in hits:
            try:
                crop = kb.fetch_card_crop(h["id"], out / "crops" / h["id"])
            except (PaperFigError, OSError) as e:  # offline or a moved PDF: say so, keep the rest
                notes.append(f"{h['id']}: {e}")
                continue
            cands.append(dict(kb.readable([h], out)[0], n=len(cands) + 1, crop=str(crop)))
        out.mkdir(parents=True, exist_ok=True)
        (out / "style.json").write_text(_json.dumps({"candidates": cands, "picked": [], "notes": notes}, indent=1,
                                                    ensure_ascii=False), encoding="utf-8")
        for c in cands:
            print(f"{c['n']:2d}  q{c['quality']}  {c['id']:32s} {str(c.get('venue'))} {c.get('year')}  {', '.join(c['why'])}")
        for n_ in notes:
            print("note: " + n_, file=sys.stderr)
        if cands:
            print(compose([(f"{c['n']} · {str(c['title'])[:60]} · {c.get('venue')} {c.get('year')}", Path(c["crop"]))
                           for c in cands], out / "sheet.png"))
            return 0
        print("no style reference could be fetched — the renders follow the venue's conventions; say so", file=sys.stderr)
        return 1
    raise PaperFigError(f"unknown kb command {a.kb_cmd!r}")


def main(argv=None) -> int:
    args = sys.argv[1:] if argv is None else list(argv)
    if args[:1] == ["rebuild"]:  # render-led rebuild: detect / build (paperfig/rebuild.py)
        from .rebuild import main as rebuild_main
        rebuild_main(args[1:])
        return 0
    ap = argparse.ArgumentParser(prog="paperfig")
    sub = ap.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("build", help="blueprint -> .drawio + PNG/PDF + lint report")
    b.add_argument("blueprint")
    b.add_argument("--style", default=None, help="style recipe (default: figure.style in the blueprint, else soft-pastel)")
    b.add_argument("--mix", action="append", help="section=style, e.g. effects=depth-cv (repeatable)")
    b.add_argument("--out")
    b.add_argument("--name")
    b.add_argument("--formats", default="png,pdf")
    b.add_argument("--facts", help="facts.json (default: facts.json next to the blueprint)")
    b.add_argument("--plan", help="figure_plan.json (default: figure_plan.json next to the blueprint)")
    bu = sub.add_parser("budget", help="where the figure's width comes from, and the text size it prints at")
    bu.add_argument("blueprint")
    bu.add_argument("--style", default=None)
    bu.add_argument("--mix", action="append", help="section=style (repeatable)")
    l = sub.add_parser("lint", help="lint an existing .drawio against its blueprint")
    l.add_argument("drawio")
    l.add_argument("--blueprint", required=True)
    l.add_argument("--style", default="soft-pastel")
    l.add_argument("--png")
    x = sub.add_parser("extract", help="draft (.tex dir/file, .pdf, .md, .docx) -> plain text")
    x.add_argument("draft")
    x.add_argument("--blind", action="store_true", help="drop figures and captions (benchmark protocol)")
    x.add_argument("--method-only", action="store_true")
    x.add_argument("--out", required=True)
    cm = sub.add_parser("codemap", help="repository -> classes / forward() map (JSON)")
    cm.add_argument("repo")
    cm.add_argument("--out", required=True)
    rf = sub.add_parser("refs", help="reference papers: search / fetch / crop figures")
    rsub = rf.add_subparsers(dest="refs_cmd", required=True)
    rs = rsub.add_parser("search", help="Semantic Scholar (arXiv fallback) -> candidate papers")
    rs.add_argument("query")
    rs.add_argument("--title", action="store_true", help="the query is an exact paper title: resolve that one paper")
    rs.add_argument("--years", help="YYYY or YYYY-YYYY")
    rs.add_argument("--venues", help="comma list, e.g. CVPR,ICCV,ECCV")
    rs.add_argument("--limit", type=int, default=20)
    rs.add_argument("--exclude-arxiv", action="append", default=[])
    rs.add_argument("--exclude-title", action="append", default=[])
    rs.add_argument("--out", help="write candidates JSON here")
    rfe = rsub.add_parser("fetch", help="download an arXiv PDF (or, with --url, an open-access PDF) into the cache")
    rfe.add_argument("arxiv_id", help="an arXiv id; with --url, a short key naming the cached paper")
    rfe.add_argument("--url", help="https URL of an open-access PDF not on arXiv (journal OA, bioRxiv)")
    rc = rsub.add_parser("crop", help="crop figures from a PDF by their captions")
    rc.add_argument("pdf")
    rc.add_argument("--out", required=True)
    rc.add_argument("--figures", help="comma list of figure numbers (default: all)")
    rc.add_argument("--dpi", type=int, default=200)
    rsh = rsub.add_parser("sheet", help="one numbered sheet of the selected figures, for the user to pick from")
    rsh.add_argument("refs_json")
    rsh.add_argument("--out", required=True)
    kp = sub.add_parser("kb", help="knowledge base: validate / query / add-card / measure")
    ksub = kp.add_subparsers(dest="kb_cmd", required=True)
    ksub.add_parser("validate", help="check every KB entry (repo + user layer) has its source and a valid shape")
    kq = ksub.add_parser("query", help="the brief a run starts from (format, palettes, typography, domain, cards)")
    kq.add_argument("--domain", required=True)
    kq.add_argument("--venue")
    kq.add_argument("--exclude-paper", action="append", help="arXiv id, URL or title of the paper being drawn (its own "
                    "cards are left out); repeat it for figures the scout rejected as redraws of that paper")
    kq.add_argument("--cards", type=int, default=8)
    kq.add_argument("--run-cards", help="this run's card directory (RUN/refs/cards): included and ranked first")
    kq.add_argument("--analysis", help="the draft (or code) analysis: its taxonomy ranks the domain's cards by method")
    kq.add_argument("--type", choices=("overview", "teaser", "module-detail"), help="the figure being drawn")
    kco = ksub.add_parser("conventions", help="how published figures of a field and kind are drawn (data pictures, losses, legend, aspect, colours)")
    kco.add_argument("--domain")
    kco.add_argument("--type", choices=["overview", "teaser", "module-detail", "composite"])
    kco.add_argument("--exclude-paper", action="append", help="arXiv id or title of the paper being drawn (blind runs)")
    ka = ksub.add_parser("arrangements", help="published arrangements for layout.skeleton_from, any domain — after "
                         "structure is derived: same partition, then core relation, method, quality")
    ka.add_argument("--partition", choices=("single", "lanes", "stage-panels", "parallel-panels", "lane-grid"))
    from .must_show import FORMS
    ka.add_argument("--form", action="append", choices=tuple(FORMS), help="only figures of this form (repeatable: a group each)")
    ka.add_argument("--relation", help="the plan's structure.core.relation (references/derive.md)")
    ka.add_argument("--analysis", help="the analysis whose taxonomy adds method similarity")
    ka.add_argument("--type", choices=("overview", "teaser", "module-detail"))
    ka.add_argument("--exclude-paper", action="append")
    ka.add_argument("--n", type=int, default=10)
    ka.add_argument("--out", help="write the hits as JSON (e.g. RUN/arrangements.json)")
    kq.add_argument("--out", required=True)
    ksub.add_parser("coverage", help="per domain: cards, figure types, gaps (where the KB is thin)")
    kf = ksub.add_parser("find", help="existing card ids for a paper's figure (reuse instead of writing a new card)")
    kf.add_argument("paper", help="arXiv id, URL or title")
    kf.add_argument("figure", type=int)
    kc = ksub.add_parser("copy-card", help="copy an existing card into a run's card directory (reuse)")
    kc.add_argument("card_id")
    kc.add_argument("out_dir", help="e.g. RUN/refs/cards")
    kh = ksub.add_parser("harvest", help="add a finished run's valid cards to the user layer (dedupes)")
    kh.add_argument("run")
    ka = ksub.add_parser("add-card", help="add a figure card to the user layer")
    ka.add_argument("card")
    ksub.add_parser("index", help="rebuild kb/index.json (every repo card's facets + download recipe) after changing cards")
    kmt = ksub.add_parser("match", help="figures of the same method (paradigm, family, architecture, training) — the "
                          "second retrieval route beside the content search; vocabulary in kb/taxonomy.json")
    kmt.add_argument("--paradigm")
    kmt.add_argument("--family")
    kmt.add_argument("--architecture", help="comma list")
    kmt.add_argument("--training", help="comma list")
    kmt.add_argument("--modality", help="comma list")
    kmt.add_argument("--partition", choices=("single", "lanes", "stage-panels", "parallel-panels", "lane-grid"),
                     help="the plan's layout.partition: streams -> lanes, stages -> stage-panels")
    kmt.add_argument("--exclude-paper", action="append", help="arXiv id / title of the paper being drawn")
    kmt.add_argument("--n", type=int, default=8)
    kmt.add_argument("--out", help="write query + hits as JSON (e.g. RUN/refs/match.json)")
    kfo = ksub.add_parser("forms", help="published figures that draw a relation (references/derive.md), core first, "
                          "best designed first — calibration for a derived structure")
    import json as _json
    _plan_schema = _json.loads((Path(__file__).resolve().parent.parent / "schemas" / "figure_plan.schema.json").read_text())
    kfo.add_argument("--relation", required=True,  # one vocabulary with the plan's structure (test_kb_structure)
                     choices=_plan_schema["properties"]["structure"]["properties"]["core"]["properties"]["relation"]["enum"])
    kfo.add_argument("--min-quality", type=int, default=1)
    kfo.add_argument("--analysis", help="the analysis whose taxonomy ranks the same method first")
    kfo.add_argument("--domain", help="this paper's domain: its figures rank first among equals")
    kfo.add_argument("--exclude-paper", action="append", help="arXiv id / title of the paper being drawn")
    kfo.add_argument("--n", type=int, default=8)
    kfo.add_argument("--out", help="write the hits as JSON")
    kpr = ksub.add_parser("priors", help="how this field's published figures draw their parts: icons, role "
                          "characters, numbered steps, bubbles, data pictures, plots (the plan's vocabulary)")
    kpr.add_argument("--domain", required=True)
    ksub.add_parser("gaps", help="what to add next: untagged cards, cards without a structure, recurring 'other' "
                    "notes, thin families")
    kde = ksub.add_parser("density", help="how many labels published figures of this kind carry (the figure's budget)")
    kde.add_argument("--type", default="overview", choices=["overview", "teaser", "module-detail"])
    kde.add_argument("--width", default="double", choices=["double", "single"])
    kde.add_argument("--measure", action="store_true", help="maintainers: re-measure kb/density.json from the cached PDFs")
    kst = ksub.add_parser("style", help="the best-designed figures of the field to take a LOOK from (render path): "
                          "crops, measured palettes, a numbered sheet")
    kst.add_argument("--domain")
    kst.add_argument("--type", choices=["overview", "teaser", "module-detail"])
    kst.add_argument("--venue")
    kst.add_argument("--n", type=int, default=6)
    kst.add_argument("--exclude-paper", action="append", help="the paper being drawn (repeatable)")
    kst.add_argument("--out", required=True, help="directory: style.json, sheet.png, crops/")
    kfc = ksub.add_parser("fetch-crop", help="download a card's paper and crop its figure again (no local image cache)")
    kfc.add_argument("card_id")
    kfc.add_argument("out_dir")
    km = ksub.add_parser("measure", help="palette / whitespace / aspect of a figure crop")
    km.add_argument("png")
    km.add_argument("--into", help="card JSON to write the 'measured' block into")
    sy = sub.add_parser("style", help="style recipes: derive a run-local one from the references' palettes")
    sysub = sy.add_subparsers(dest="style_cmd", required=True)
    sd = sysub.add_parser("derive", help="tones from the cards' measured palettes, the rest from a base recipe")
    sd.add_argument("--base", default="soft-pastel")
    sd.add_argument("--from-cards", required=True, help="a card directory, e.g. RUN/refs/cards")
    sd.add_argument("--cards", default=None, help="comma list of card ids to use (default: all in the directory)")
    sd.add_argument("--out", required=True, help="e.g. RUN/style.json; use it with --style RUN/style.json")
    sk = sub.add_parser("sketch", help="render 2-3 concept skeletons side by side (choose the composition by looking)")
    sk.add_argument("skeletons", nargs="+", help="skeleton blueprints: top-level units only, provenance optional")
    sk.add_argument("--out", required=True, help="e.g. RUN/concepts")
    sk.add_argument("--style", default="soft-pastel")
    sk.add_argument("--mix", action="append", default=[], help="section=style, as the build will use (e.g. spacing=compact)")
    ic = sub.add_parser("icon", help="Lucide icons: search names by meaning, fetch one into the cache")
    icsub = ic.add_subparsers(dest="icon_cmd", required=True)
    ics = icsub.add_parser("search", help="names whose Lucide name or tags match the words (shipped ones marked)")
    ics.add_argument("query", nargs="+")
    icf = icsub.add_parser("fetch", help="download an icon into the cache (a build fetches on first use too)")
    icf.add_argument("names", nargs="+")
    spl = sub.add_parser("split", help="split an overview with detail panels into an overview + module figure(s)")
    spl.add_argument("blueprint")
    spl.add_argument("--out", required=True, help="writes OUT/overview/ and OUT/module-<panel>/ (blueprint, facts, plan)")
    spl.add_argument("--first-fig", type=int, default=2, help="figure number of the first module figure (default 2)")
    spl.add_argument("--style", default=None, help="the figure's style (module figures pick column or page width by it)")
    spl.add_argument("--panels", default=None, help="comma-separated detail panels (or the modules they zoom into) to move "
                     "out; default: the plan's depth 'own-figure' modules, else every panel")
    il = sub.add_parser("illustrate", help="generate concept illustrations (asset status generated) via the Codex subscription")
    il.add_argument("blueprint")
    il.add_argument("--out", required=True, help="e.g. RUN/assets")
    il.add_argument("--style", default=None)
    il.add_argument("--dry-run", action="store_true", help="write the manifest and show the prompts; generate nothing")
    il.add_argument("--text", help="the method text the grounds quotes are checked against (RUN/inputs/method.txt)")
    il.add_argument("--repo", help="the code the grounds refs (file:line) point into")
    ab = sub.add_parser("absorb", help="write hand edits made in draw.io (moves, label text) back into the blueprint")
    ab.add_argument("blueprint")
    ab.add_argument("edited", help="the .drawio the author edited")
    ab.add_argument("--style", default=None, help="the style the figure was built with (default: the blueprint's)")
    ab.add_argument("--mix", action="append", default=[], help="section=style, as built")
    sp = sub.add_parser("samples", help="build a blueprint in several styles + a labelled selection sheet")
    sp.add_argument("blueprint")
    sp.add_argument("--styles", required=True, help="comma list, e.g. soft-pastel,depth-cv,editorial-minimal")
    sp.add_argument("--mix", action="append", default=[], help="section=style (applied to every sample)")
    sp.add_argument("--out", required=True)
    sp.add_argument("--facts")
    va = sub.add_parser("validate", help="check an agent artifact (schema + quotes against their sources)")
    va.add_argument("kind", choices=["draft-analysis", "code-analysis", "facts", "refs", "card", "blueprint", "figure-plan",
                                     "concepts"])
    va.add_argument("file")
    va.add_argument("--text", help="method text the quotes must come from (draft-analysis, facts)")
    va.add_argument("--repo", help="repository the code excerpts must come from (code-analysis)")
    va.add_argument("--analysis", action="append", help="analysis.draft.json whose component ids facts must use (facts), "
                    "whose equations a plan's mechanism may cite (figure-plan); repeat it to add analysis.code.json, whose "
                    "components a plan's drawn_as may map too")
    va.add_argument("--facts", dest="facts_file", help="facts.json whose ids the plan may omit (figure-plan)")
    va.add_argument("--refs", help="refs.json whose selections a plan concept may adapt (figure-plan); "
                    "RUN/refs/style/style.json whose picks the renders follow (concepts)")
    va.add_argument("--blueprint", dest="bp_file", help="blueprint that must contain the plan's core ids (figure-plan)")
    sv = sub.add_parser("survey", help="survey figures (taxonomy, timeline) laid out from a spec checked against the "
                        "draft and .bib")
    svs = sv.add_subparsers(dest="survey_cmd", required=True)
    for name, hlp in (("check", "check the spec: structure, and every name, year, category and link against the draft"),
                      ("build", "check, lay out and build: draw.io + PNG + PDF + lint")):
        x = svs.add_parser(name, help=hlp)
        x.add_argument("spec")
        x.add_argument("--text", help="the draft's full text (paperfig extract DRAFT --out …)")
        x.add_argument("--bib", help="the draft's .bib: citation keys and years are checked against it")
        if name == "build":
            x.add_argument("--out", required=True)
            x.add_argument("--print-width", type=float, default=7.0, help="inches (7 double column, 3.3 single)")
    rk = sub.add_parser("recheck", help="re-check a figure after editing it in draw.io: what changed since the build, "
                        "and the facts gate, unstated lines, legend, equation forms, type size and contrast on the edited file")
    rk.add_argument("drawio")
    rk.add_argument("--run", help="the run directory: its facts, method text and analysis are used")
    rk.add_argument("--scene", help="the fig.scene.json the figure was built from (default: beside the .drawio)")
    rk.add_argument("--facts")
    rk.add_argument("--text")
    rk.add_argument("--analysis")
    mr = sub.add_parser("mri", help="MR data pictures computed from one real image: k-space, a sampling mask, the "
                        "zero-filled reconstruction, PSF, error maps, coil images (+ data.json: what is simulated)")
    mr.add_argument("image", help="PNG/JPEG/TIFF, .npy (2-D, or 3-D with --slice), NIfTI with nibabel")
    mr.add_argument("--out", required=True)
    mr.add_argument("--pattern", choices=["random", "equispaced", "radial", "variable-density"], default="random")
    mr.add_argument("--accel", type=float, default=4.0)
    mr.add_argument("--acs", type=float, default=0.08, help="fraction of central lines fully sampled (Cartesian)")
    mr.add_argument("--coils", type=int, default=0, help="also simulate N coil sensitivities and coil images")
    mr.add_argument("--seed", type=int, default=0)
    mr.add_argument("--recon", help="a reconstruction of the same image, for its error map on the same scale")
    mr.add_argument("--zoom", help="x,y,w,h: also write ×4 zooms of that region")
    mr.add_argument("--slice", type=int, help="slice along the last axis of a volume")
    mr.add_argument("--source", help='where the image is from, for the caption ("an IXI T1 slice (CC BY-SA 3.0)")')
    gu = sub.add_parser("guide", help="the named sections of a reference (references/NAME.md), without the rest of it; `guide scene`: every field of scene.json")
    gu.add_argument("name", help="design, branches, layout, …")
    gu.add_argument("sections", nargs="*", help="the first words of each heading; none: list the headings")
    pc = sub.add_parser("picture", help="a real photograph or clip anyone may print, from Wikimedia Commons or Openverse, with its credit")
    pcs = pc.add_subparsers(dest="picture_cmd", required=True)
    ps = pcs.add_parser("search", help="candidates with a free licence -> OUT/candidates.png (numbered) + .json; only the words are sent")
    ps.add_argument("words", nargs="+", help='what the picture shows, never the paper or its method; several searches make one sheet '
                    '("cars on a road" "street traffic"; a species also by its Latin name)')
    ps.add_argument("--video", action="store_true", help="clips, to take frames from")
    ps.add_argument("--out", required=True)
    pt = pcs.add_parser("take", help="candidate N -> PNG file(s); the credit goes into OUT/credits.json")
    pt.add_argument("number", type=int)
    pt.add_argument("--out", required=True, help="the folder given to `search`")
    pt.add_argument("--name", required=True)
    pt.add_argument("--frames", type=int, default=1, help="so many frames, evenly spread from --from to --to")
    pt.add_argument("--from", dest="start", type=float, default=0.0, help="seconds")
    pt.add_argument("--to", dest="end", type=float, help="seconds (default: the clip's end)")
    zm = sub.add_parser("zoom", help="the figure in overlapping enlarged tiles: the 100 %% pass for the review and audit")
    zm.add_argument("png")
    zm.add_argument("--out", required=True)
    zm.add_argument("--tiles", type=int, default=3)
    cs = sub.add_parser("consistency", help="paper vs code: write RUN/consistency.md (each difference with both sides' "
                        "evidence); --check: are they all settled in RUN/consistency.resolved.json")
    cs.add_argument("dir")
    cs.add_argument("--check", action="store_true")
    cl = sub.add_parser("claims", help="what the analysis understood / the figure says, as statements for agents/claim-checker.md "
                        "(RUN/critic/<which>.claims.json holds the ones without a verdict); --check: is each settled")
    cl.add_argument("dir")
    cl.add_argument("which", choices=["understanding", "figure"])
    cl.add_argument("--check", action="store_true")
    ms = sub.add_parser("must-show", help="what the figure must teach (RUN/must_show.json, from agents/must-show.md) and where scene.json "
                        "draws each point; exit 1 while one is open")
    ms.add_argument("dir")
    rp = sub.add_parser("run", help="run directory: init / decide / round / check")
    rsb = rp.add_subparsers(dest="run_cmd", required=True)
    ri = rsb.add_parser("init")
    ri.add_argument("dir")
    ri.add_argument("--mode", choices=["interactive", "auto"], required=True)
    ri.add_argument("--type", choices=["overview", "teaser", "module-detail", "graphical-abstract", "taxonomy",
                                       "timeline"], required=True)
    ri.add_argument("--ga", choices=["elsevier", "cell", "jcb"],
                    help="graphical abstract: the publisher whose size, type and font rules apply")
    ri.add_argument("--ai-permission", help="the editor's written permission to use AI tools where the publisher forbids them: who, when, terms")
    ri.add_argument("--venue")
    ri.add_argument("--draft")
    ri.add_argument("--code")
    ri.add_argument("--title")
    ri.add_argument("--arxiv")
    ri.add_argument("--focus")
    ri.add_argument("--model")
    ri.add_argument("--page-share", type=float, help="the fraction of the page height the figure may take (the user's answer)")
    ri.add_argument("--tier", choices=["full", "fast"], default="full",
                    help="fast: knowledge-base references, two renders, no concept critic or independent review")
    ri.add_argument("--path", choices=["render", "engine"], default="render",
                    help="render (default): concept renders rebuilt as draw.io; engine: the blueprint engine")
    rd = rsb.add_parser("decide")
    rd.add_argument("dir")
    from .run import POINTS, POINTS_RENDER
    rd.add_argument("--point", required=True, choices=list(dict.fromkeys(POINTS + POINTS_RENDER)),
                    help="render path: references, concept, delivery; engine path: references, blueprint, assets, style, delivery")
    rd.add_argument("--decision", required=True)
    rd.add_argument("--by", required=True, choices=["user", "auto"])
    rd.add_argument("--why", required=True)
    rr = rsb.add_parser("round")
    rr.add_argument("dir")
    rr.add_argument("--n", type=int, required=True)
    rr.add_argument("--lint", required=True, help="the build's *.lint.json")
    rr.add_argument("--critic", help="the critic's JSON report for this build")
    rr.add_argument("--critic-of", type=int, help="the reviewed round whose issues this fix build applies (no second critic)")
    rr.add_argument("--by-user", action="store_true", help="a revision the user asked for (no critic; --note says what)")
    rr.add_argument("--note", default="")
    rdl = rsb.add_parser("deliver", help="copy the last round's files + report to OUT and record their hashes")
    rdl.add_argument("dir")
    rdl.add_argument("--out", required=True)
    rcd = rsb.add_parser("concept", help="print the plan's concept digest (the design review records the one it judged)")
    rcd.add_argument("dir")
    rco = rsb.add_parser("cost", help="record one agent's cost (--what … --tokens/--seconds), or print the run's totals")
    rco.add_argument("dir")
    rco.add_argument("--what")
    rco.add_argument("--tokens", type=int)
    rco.add_argument("--seconds", type=float)
    rc2 = rsb.add_parser("check")
    rc2.add_argument("dir")
    rc2.add_argument("--final", action="store_true", help="also require the delivery decision and verified delivered files")
    bp_ = sub.add_parser("bench", help="benchmark: prepare inputs / report runs")
    bsb = bp_.add_subparsers(dest="bench_cmd", required=True)
    bpr = bsb.add_parser("prepare", help="fetch PDF + code, blind method text, original crop (cache only)")
    bpr.add_argument("configs", nargs="+")
    bre = bsb.add_parser("report", help="contact sheets + baseline.json from the latest run per paper")
    bre.add_argument("bench_dir")
    bre.add_argument("--runs", required=True, help="directory holding run directories")
    bre.add_argument("--out", required=True)
    bpa = bsb.add_parser("pairs", help="blind pair sheets: each evaluation paper's delivered figure beside the authors'")
    bpa.add_argument("--eval", default=str(Path(__file__).resolve().parent.parent / "bench" / "eval.json"))
    bpa.add_argument("--runs", required=True, help="directory holding run directories")
    bpa.add_argument("--out", required=True)
    bpa.add_argument("--seed", default="", help="changes the hidden order")
    bpa.add_argument("--print-dpi", type=int, help="show both figures at their printed width at this dpi (e.g. 150): "
                     "small type is then as small as on paper")
    bsc = bsb.add_parser("score", help="unblind the pair judgments; compare with a baseline results.json")
    bsc.add_argument("out")
    bsc.add_argument("--baseline")
    sub.add_parser("doctor", help="check Python packages, poppler and draw.io")
    c = sub.add_parser("contact", help="labelled contact sheet")
    c.add_argument("--panel", action="append", required=True, help="Label=path.png (repeatable)")
    c.add_argument("--out", required=True)
    a = ap.parse_args(argv)
    try:
        if a.cmd == "budget":
            from .blueprint import load
            from .budget import budget, describe
            from .pipeline import venue_width, with_font
            from .styles import compose
            bp = load(a.blueprint)
            recipe = with_font(compose(a.style or _figure_style(a.blueprint), parse_mix(a.mix)), bp.figure.font)
            print(describe(budget(bp, recipe, venue_width(bp.figure))))
            return 0
        if a.cmd == "build":
            from . import pipeline

            fmts = tuple(x for x in a.formats.split(",") if x)
            bad = [x for x in fmts if x not in ("png", "pdf", "svg")]
            if bad:
                raise PaperFigError(f"unknown format(s): {', '.join(bad)} (use png, pdf, svg)")
            build = pipeline.build_figures  # = build, plus the module figures the plan's depth gives their own

            res = build(a.blueprint, a.style or _figure_style(a.blueprint), parse_mix(a.mix), a.out, fmts, a.name,
                        facts_path=a.facts, plan_path=a.plan)
            print(res.report.to_summary())
            print(f"\ndrawio: {res.drawio}\npng:    {res.png}\npdf:    {res.pdf}\nlint:   {res.lint_md} (full report)")
            return 0 if res.report.ok else 1
        if a.cmd == "lint":
            from .blueprint import load
            from .lint import check
            from .pipeline import venue_width
            from .styles import compose

            bp = load(a.blueprint)
            rep = check(a.drawio, bp, compose(a.style), a.png, venue_width(bp.figure))
            print(rep.to_markdown())
            return 0 if rep.ok else 1
        if a.cmd == "extract":
            from . import notation
            from .extract import extract_draft, for_agents, method_pages
            from .words import count as word_count

            d = extract_draft(a.draft, blind=a.blind)
            text, more, whole = for_agents(d, a.draft) if a.method_only else (d.text, "", "")
            Path(a.out).write_text(text + more, encoding="utf-8")
            if a.method_only:
                Path(a.out).with_name("paper.txt").write_text(whole, encoding="utf-8")
            for w in d.warnings:
                print(f"warning: {w}", file=sys.stderr)
            print(f"{a.out}: {word_count(text)} words, {len(d.sections)} sections ({d.source_kind}{', blind' if a.blind else ''})")
            if a.method_only and d.taken:
                print("  chapters taken: " + "; ".join(d.taken) + (" | left out: " + "; ".join(d.left[:14]) if d.left else ""))
                print(f"  the whole paper, to look a value up in: {Path(a.out).with_name('paper.txt')}")
            if d.also:
                print(f"  also taken ({word_count(more)} words, under [Outside the method chapter] lines): " + "; ".join(d.also))
            letters = notation.read(a.draft)
            if letters:
                f = Path(a.out).with_name("notation.json")
                f.write_text(json.dumps({"letters": letters}, indent=1, ensure_ascii=False), encoding="utf-8")
                print(f"{f}: the paper's letter styles — {notation.summary(letters) or 'italics only'}")
            if a.method_only and d.source_kind == "pdf" and not a.blind:  # a page shows the paper's own figure
                pages = method_pages(Path(a.draft), text, Path(a.out).with_name("pages"))
                print(f"{Path(a.out).with_name('pages')}: " + ", ".join(p.name for p in pages)
                      + " — read an equation from its page when the text garbles it")
            return 0
        if a.cmd == "codemap":
            from .codemap import code_map

            m = code_map(a.repo)
            Path(a.out).write_text(json.dumps(m, indent=1), encoding="utf-8")
            print(f"{a.out}: {len(m['files'])} python files, {sum(len(f['classes']) for f in m['files'])} classes, {len(m['errors'])} parse errors")
            return 0
        if a.cmd == "refs":
            return _refs(a)
        if a.cmd == "kb":
            return _kb(a)
        if a.cmd == "bench":
            import json as _json

            try:
                from . import bench as B
            except ImportError:
                raise PaperFigError("the evaluation tools are not in the skill package: run this in a clone of the repository") from None

            if a.bench_cmd == "prepare":
                bad = 0
                for cfgp in a.configs:
                    try:
                        r = B.prepare(cfgp)
                        code = f"commit {r['commit'][:7]}, {r['code_files']} code files" if r["commit"] else "no code (draft only)"
                        print(f"{r['paper']}: {r['method_words']} method words, {code}, original p{r['original_page']}")
                        for w in r["warnings"]:
                            print(f"  warning: {w}")
                        for w in r.get("guidance_leaks", []):
                            print(f"  NOT FULLY BLIND — shipped guidance cites this paper's card: {w}")
                    except PaperFigError as e:
                        bad += 1
                        print(f"{cfgp}: FAILED — {e}")
                return 1 if bad else 0
            if a.bench_cmd == "pairs":
                r = B.pairs(a.eval, a.runs, a.out, a.seed, a.print_dpi)
                print(f"{r['pairs']} pair(s) → {a.out}/pairs; judges read {a.out}/manifest.json (never key.json)")
                for m in r["missing"]:
                    print(f"  skipped {m}")
                return 0
            if a.bench_cmd == "score":
                r = B.score(a.out, a.baseline)
                print(_json.dumps(r["summary"], indent=1))
                for p, v in r["papers"].items():
                    print(f"{p:14} {v['outcome']:5} readers {v['votes']['ours']} ours / {v['votes']['authors']} authors / {v['votes']['tie']} tie; "
                          f"ours: {v['differences_ours'] or 'no differences listed'}; authors: {v['differences_authors'] or 'none'}")
                for w in [*r["notes"], *(r.get("vs_baseline") or {}).get("worse", [])]:
                    print(w)
                return 1 if (r.get("vs_baseline") or {}).get("worse") else 0
            base = B.report(a.bench_dir, a.runs, a.out)
            print(_json.dumps(base["summary"], indent=1))
            for k, v in base["papers"].items():
                print(f"{k:14} {v['status']:10} rounds={v.get('rounds', '-')} lint_err={v.get('final_lint', {}).get('error', '-')} "
                      f"facts={v.get('facts_covered', '-')} critic={v.get('critic', {})}")
            return 0
        if a.cmd == "doctor":
            from .doctor import check as doctor_check

            rep = doctor_check()
            for r in rep:
                print(f"{'ok  ' if r['ok'] else 'MISSING'}  {r['name']:10}  {r['detail']}")
            return 0 if all(r["ok"] for r in rep) else 1
        if a.cmd == "run":
            from . import run as R

            if a.run_cmd == "init":
                print(R.init(a.dir, a.mode, a.type, a.venue, a.draft, a.code, a.title, a.arxiv, a.focus, a.model,
                             a.page_share, path=a.path, tier=a.tier, ga=a.ga, ai_permission=a.ai_permission))
                from . import policy
                print("\n".join(policy.notice({"venue": a.venue, "ga": a.ga})))
            elif a.run_cmd == "decide":
                R.decide(a.dir, a.point, a.decision, a.by, a.why)
                print(f"recorded {a.point}: {a.decision}")
            elif a.run_cmd == "round":
                R.record_round(a.dir, a.n, a.lint, a.critic, a.note, critic_of=a.critic_of, by_user=a.by_user)
                print(f"recorded round {a.n}")
            elif a.run_cmd == "deliver":
                for f in R.deliver(a.dir, a.out):
                    print(f"delivered {f}")
                if (Path(a.out) / "figure.tex").is_file():
                    from .page import compile_page
                    page, notes = compile_page(a.out, _json.loads((Path(a.dir) / "run.json").read_text(encoding="utf-8")))
                    if page:
                        print(f"page: {page} — the figure at its printed size beside body text; open it")
                    for n in notes:
                        print(f"page: {n}")
            elif a.run_cmd == "cost":
                if a.what or a.tokens is not None or a.seconds is not None:
                    R.record_cost(a.dir, a.what or "", a.tokens, a.seconds)
                    print(f"recorded {a.what}: " + ", ".join(f"{v:,} {u}" for v, u in ((a.tokens, "tokens"), (a.seconds, "s")) if v is not None))
                else:
                    c = R.cost_summary(a.dir)
                    for k, b in sorted(c["by"].items(), key=lambda kv: -kv[1]["tokens"]):
                        print(f"  {k:24} {b['tokens']:>9,} tokens  {b['seconds'] / 60:6.1f} min  ({b['n']}×)")
                    print(f"subagents {c['subagent_tokens']:,} tokens; wall clock {c['wall_minutes']} min "
                          f"({'to delivery' if c['delivered'] else 'so far'}); tier {c['tier']}, path {c['path']}")
            elif a.run_cmd == "concept":
                import json as _json
                print(R.concept_digest(_json.loads((Path(a.dir) / "figure_plan.json").read_text(encoding="utf-8"))))
            else:
                probs = R.check(a.dir, final=a.final)
                for p in probs:
                    print(f"problem: {p}")
                print(f"{'FAIL' if probs else 'ok'}: run {a.dir} ({len(probs)} problems)")
                return 1 if probs else 0
            return 0
        if a.cmd == "survey":
            from . import survey as SV
            if a.survey_cmd == "check":
                found = SV.evidence(SV.load(a.spec), a.text, a.bib)
            else:
                r = SV.build(a.spec, a.out, a.print_width, a.text, a.bib)
                found = [(f["severity"], f["code"], f["message"]) for f in
                         json.loads((Path(a.out) / "fig.lint.json").read_text(encoding="utf-8"))["findings"]]
                print(f"built {Path(a.out) / 'fig.drawio'} (smallest text {r.get('min_text_pt')} pt)")
            for sev, code, msg in sorted(found, key=lambda f: ("error", "warn", "info").index(f[0])):
                if sev != "info":
                    print(f"{sev}: {code}: {msg}")
            n = sum(1 for f in found if f[0] == "error")
            print(f"{'ok' if not n else 'FAIL'}: {a.spec} ({n} error(s))")
            return 1 if n else 0
        if a.cmd == "recheck":
            from .recheck import recheck
            run = Path(a.run) if a.run else None
            pick = lambda given, rel: given or (str(run / rel) if run and (run / rel).is_file() else None)  # noqa: E731
            scene = a.scene or str(Path(a.drawio).with_name("fig.scene.json"))
            r = recheck(a.drawio, scene, pick(a.facts, "facts.json"), pick(a.text, "inputs/method.txt"),
                        pick(a.analysis, "analysis.draft.json"))
            print(f"{len(r['changes'])} change(s) since the build:")
            for c in r["changes"]:
                print(f"  - {c}")
            for sev, code, msg in sorted(r["findings"], key=lambda f: ("error", "warn", "info").index(f[0])):
                print(f"{sev}: {code}: {msg}")
            n = sum(1 for f in r["findings"] if f[0] == "error")
            print(f"{'ok' if r['ok'] else 'FAIL'}: {a.drawio} ({n} error(s))")
            return 0 if r["ok"] else 1
        if a.cmd == "mri":
            from .mri import make
            zoom = None
            if a.zoom:
                try:
                    zoom = tuple(int(v) for v in a.zoom.split(","))
                    assert len(zoom) == 4
                except (ValueError, AssertionError):
                    raise PaperFigError("--zoom is x,y,w,h in pixels") from None
            r = make(a.image, a.out, a.pattern, a.accel, a.acs, a.coils, a.seed, a.recon, zoom, a.slice, a.source)
            print(f"{len(r['files'])} pictures -> {a.out} (sampled {r['metrics']['sampled_fraction']:.1%}, "
                  f"zero-filled NRMSE {r['metrics']['nrmse_zero_filled']})")
            print(f"caption note: {r['caption_note']}")
            return 0
        if a.cmd == "guide":
            if a.name == "scene":  # every field of scene.json, kept beside the code that reads it
                from . import rebuild
                print(rebuild.__doc__.strip())
                return 0
            f = Path(__file__).resolve().parents[1] / "references" / f"{a.name}.md"
            if not f.is_file():
                raise PaperFigError(f"no reference '{a.name}': one of {', '.join(sorted(p.stem for p in f.parent.glob('*.md')))}")
            parts = [s for s in re.split(r"(?m)^(?=## )", f.read_text(encoding="utf-8")) if s.startswith("## ")]
            heads = [s.split("\n", 1)[0][3:] for s in parts]
            for want in a.sections:
                hit = next((s for h, s in zip(heads, parts) if h.lower().startswith(want.lower())), None)
                if hit is None:
                    raise PaperFigError(f"no section '{want}' in {f.name}: " + " · ".join(heads))
                print(hit.rstrip() + "\n")
            if not a.sections:
                print("\n".join(heads))
            return 0
        if a.cmd == "picture":
            from . import openpics
            if a.picture_cmd == "search":
                found = openpics.search_all(a.words, a.video)
                if not found:
                    print("nothing with a free licence: fewer or more common words")
                    return 1
                print(openpics.sheet(found, a.out))
                for k, c in enumerate(found, 1):
                    print(f"{k}. {openpics.credit(c)}" + (f" — {c['seconds']:.0f} s" if "seconds" in c else ""))
                return 0
            files = openpics.take(a.out, a.number, a.name, a.frames, a.start, a.end)
            print("\n".join(files))
            print("credit, for the caption draft: " + json.loads((Path(a.out) / openpics.CREDITS).read_text(encoding="utf-8"))[Path(files[0]).name]["credit"])
            return 0
        if a.cmd == "zoom":
            from .contact import zoom
            for t in zoom(a.png, a.out, a.tiles):
                print(t)
            return 0
        if a.cmd == "consistency":
            from . import paper_code as C
            from .run import _read

            if a.check:
                rec = _read(Path(a.dir))
                probs = C.resolve_problems(a.dir, Path(a.dir) / "inputs" / "method.txt", (rec.get("inputs") or {}).get("code"))
                for p in probs:
                    print(f"problem: {p}")
                print(f"{'FAIL' if probs else 'ok'}: consistency {a.dir} ({len(probs)} problems)")
                return 1 if probs else 0
            r = C.write(a.dir)
            print(f"{r['counts']['warn']} difference(s) to settle, {r['counts']['info']} note(s) -> "
                  f"{Path(a.dir) / 'consistency.md'}")
            return 0
        if a.cmd == "must-show":
            from . import must_show as M
            f = Path(a.dir) / "scene.json"
            scene = json.loads(f.read_text(encoding="utf-8")) if f.is_file() else None
            probs, (ms_, answers) = M.check(a.dir, scene), M.of_run(a.dir)
            if not answers and scene is None:  # the agent that wrote the list is not the one who answers it
                probs = [p for p in probs if not p.startswith(M.ANSWERS)]
            if ms_ is not None:
                print(f"claim: {ms_.get('claim')}\nforms: " + "; ".join(f"{x.get('form')} ({x.get('why')})" for x in ms_.get("forms") or []))
                print(M.table(ms_, answers))
            for p in probs:
                print(f"problem: {p}")
            print(f"{'FAIL' if probs else 'ok'}: must-show {a.dir} ({len(probs)} open{'' if scene else '; no scene.json yet'}{'' if answers else '; no answers yet'})")
            return 1 if probs else 0
        if a.cmd == "claims":
            from . import claims as K
            if a.check:
                probs = K.check(a.dir, a.which)
                for p in probs:
                    print(f"problem: {p}")
                print(f"{'FAIL' if probs else 'ok'}: {a.which} of {a.dir} ({len(probs)} to settle)")
                return 1 if probs else 0
            n = len(K.write(a.dir, a.which))
            f = Path(a.dir) / "critic" / f"{a.which}.claims.json"
            print(f"{len(json.loads(f.read_text(encoding='utf-8'))['claims'])} of {n} statement(s) to judge -> {f}")
            report, scene = Path(a.dir) / "report.md", Path(a.dir) / "scene.json"
            near = K.guessed(json.loads(scene.read_text(encoding="utf-8"))) if a.which == "figure" and scene.is_file() else []
            if near:
                print("note: named by the words beside them (wrong? give the part `called` in the scene): " + "; ".join(near))
            if a.which == "figure" and report.is_file() and scene.is_file():
                from .blueprint import Figure
                from .pipeline import venue_width
                s = json.loads(scene.read_text(encoding="utf-8"))
                if s.get("print_width_in") or s.get("venue"):
                    w = s.get("print_width_in") or venue_width(Figure(type="overview", venue=s["venue"], width=s.get("width", "double")))
                    note = K.caption_note(report.read_text(encoding="utf-8"), float(w))
                    if note:
                        print(f"note: {note}")
            return 0
        if a.cmd == "validate":
            from .artifacts import validate

            probs = validate(a.kind, a.file, text=a.text, repo=a.repo,
                             analysis=(a.analysis[0] if a.analysis and len(a.analysis) == 1 else a.analysis), facts=a.facts_file,
                             refs=a.refs, blueprint=a.bp_file)
            for p in probs:
                print(f"problem: {p}")
            print(f"{'FAIL' if probs else 'ok'}: {a.kind} {a.file} ({len(probs)} problems)")
            return 1 if probs else 0
        if a.cmd == "style":
            from .styles import derive_style

            out = derive_style(a.base, a.from_cards, a.out, a.cards.split(",") if a.cards else None)
            sk = json.loads(Path(out).read_text(encoding="utf-8")).get("derived_from", {}).get("skipped_photo_palettes")
            if sk:  # say it: the user expects every chosen reference to shape the colours
                print(f"note: {len(sk)} card(s) not used — palette measured with photos in it: {', '.join(sk)}",
                      file=sys.stderr)
            print(f"style: {out}  (use --style {out})")
            return 0
        if a.cmd == "sketch":
            from .sketch import make_sketches

            res = make_sketches(a.skeletons, a.out, a.style, parse_mix(a.mix) or None)
            for r in res["concepts"]:
                print(f"{r['concept']}: w/h {r['aspect']}, smallest text {r['smallest_pt']} pt -> {r['png']}")
            print(f"sheet: {res['sheet']}")
            return 0
        if a.cmd == "icon":
            from . import icons
            if a.icon_cmd == "search":
                for n, shipped in icons.search(" ".join(a.query)):
                    print(f"{n}{'  (shipped)' if shipped else ''}")
                return 0
            for n in a.names:
                print(icons.resolve(n))
            return 0
        if a.cmd == "split":
            from .split import split

            r = split(a.blueprint, a.out, a.first_fig, style=a.style,
                      panels_only=set(_csv(a.panels)) if a.panels else None)
            print(f"overview: {r['overview']}")
            for m in r["modules"]:
                print(f"module figure: {m}")
            if r["dropped_edges"] or r["dropped_facts"]:
                print(f"not carried (crossed between the parts): edges {r['dropped_edges'] or 'none'}; "
                      f"facts {r['dropped_facts'] or 'none'} — check them against the paper")
            return 0
        if a.cmd == "illustrate":
            from .illustrate import run as illustrate

            r = illustrate(a.blueprint, a.style, a.out, dry_run=a.dry_run, text=a.text, repo=a.repo)
            if a.dry_run:
                for it in r.get("items", []):
                    print(f"{it['id']}: {it['prompt']}\n")
            print(f"generated: {', '.join(r['generated']) or 'none'}")
            for nid, why in r.get("failed", []):
                print(f"FAILED {nid}: {why}")
            return 1 if r.get("failed") else 0
        if a.cmd == "absorb":
            from .absorb import absorb

            r = absorb(a.blueprint, a.edited, a.style, parse_mix(a.mix) or None)
            print(f"moved (pinned): {', '.join(r['moved']) or 'none'}")
            print(f"relabelled: {', '.join(r['relabelled']) or 'none'}")
            na = r["not_absorbed"]
            for k, v in na.items():
                if v:
                    print(f"not absorbed — {k.replace('_', ' ')}: {', '.join(v)} (make that change in the blueprint)")
            if r["backup"]:
                print(f"previous blueprint kept as {r['backup']}; rebuild to see the result")
            return 0
        if a.cmd == "samples":
            from .samples import make_samples

            res = make_samples(a.blueprint, a.styles.split(","), parse_mix(a.mix), a.out, a.facts)
            for smp in res.shown:
                print(f"shown {smp.style}: {smp.png} ({smp.warnings} warnings)")
            for st, why in res.skipped:
                print(f"skipped {st}: {why}")
            print(f"sheet: {res.sheet}")
            return 0
        if a.cmd == "contact":
            from .contact import compose as sheet

            panels = []
            for p in a.panel:
                if "=" not in p:
                    raise SystemExit(f"--panel expects Label=path, got {p!r}")
                k, v = p.split("=", 1)
                panels.append((k, Path(v)))
            print(sheet(panels, a.out))
            return 0
    except PaperFigError as e:
        print(f"paperfig: {e}", file=sys.stderr)
        return 2
    except Exception as e:  # never let a crash look like a lint failure (exit 1)
        import traceback

        traceback.print_exc()
        print(f"paperfig: internal error: {type(e).__name__}: {e}", file=sys.stderr)
        return 3
    return 0


if __name__ == "__main__":
    sys.exit(main())
