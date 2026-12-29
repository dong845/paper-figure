"""Re-check a figure after the author edited it in draw.io (2026-12-15).

Editability is the point of the rebuild, yet every check ran on the scene the build drew; once the author moves a
line, renames a part or deletes a block, nothing said whether the figure still matches the paper. This reads the
edited .drawio against the scene it was built from (fig.scene.json, delivered beside it): parts deleted, lines
added, removed or re-attached, text and operator symbols changed. It then runs the scene checks again on what the
file now draws: the facts gate, lines the paper does not state, must-draw parts, the legend, equation forms and
parameter states. It also runs the print checks the file itself carries, type size at the print width and text
contrast.

Cells keep the build's ids, so a cell maps to its scene element (`enc_res`, or `enc_res.state0` for a part of it).
A cell the author added maps to no element: a box drawn by hand stands for no analysed part, and a line through it
is followed like a line through an operator.
"""
from __future__ import annotations

import copy
import html
import json
import re
from pathlib import Path

from .errors import PaperFigError

TEXT_KINDS = ("box", "chip", "text", "port", "panel", "lane")


def _plain(v: str) -> str:
    """A cell's value as text: tags dropped, entities decoded, spacing collapsed."""
    v = re.sub(r"<br\s*/?>", " ", v or "", flags=re.I)
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", "", v))).strip()


def _as_built(text: str) -> str:
    """A scene label as the build writes it into the cell (markup → HTML: `|` becomes ∣, sub/superscripts, …)."""
    from .markup import to_html
    try:
        return to_html(text or "")
    except Exception:  # noqa: BLE001 — an unconvertible label is compared as written
        return text or ""


def _owner(cid: str, els: dict) -> str | None:
    """The scene element a cell belongs to: its own id, or the longest dotted prefix that is one."""
    if cid in els:
        return cid
    parts = cid.split(".")
    for n in range(len(parts) - 1, 0, -1):
        if ".".join(parts[:n]) in els:
            return ".".join(parts[:n])
    return None


def recheck(drawio, scene_path, facts=None, text=None, analysis=None) -> dict:
    """{"changes": [...], "findings": [(severity, code, message)], "ok": bool} for the edited file."""
    from .drawio import parse_cells
    from .rebuild import FLOOR_PT, GOAL_PT, check_scene

    try:
        cells = parse_cells(Path(drawio).read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise PaperFigError(f"no file at {drawio}") from None
    except Exception as e:  # noqa: BLE001 — XML errors and the compressed-file message alike
        raise PaperFigError(f"cannot read {drawio}: {e}") from e
    try:
        built = json.loads(Path(scene_path).read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        raise PaperFigError(f"cannot read the scene the figure was built from ({scene_path}): {e}") from e
    els = {e["id"]: e for e in built.get("elements", []) if isinstance(e, dict) and "id" in e}
    if not els:
        raise PaperFigError(f"{scene_path} has no elements — is it the fig.scene.json delivered with the figure?")
    owned: dict = {}
    added = []
    by_id = {e.get("id", f"e{i}"): e for i, e in enumerate(built.get("edges", []))}
    label_changes = []
    for cid, c in cells.items():
        if cid in ("0", "1") or not (c.vertex or c.edge):
            continue
        if cid.endswith("-label") and cid[:-6] in by_id:  # a line's label: part of the line
            was = by_id[cid[:-6]].get("label", "")
            if _plain(c.value) != _plain(_as_built(was)):
                label_changes.append(f"label of line {cid[:-6]}: “{_plain(_as_built(was))[:40]}” → “{_plain(c.value)[:40]}”")
            continue
        o = _owner(cid, els)
        if o is not None:
            owned.setdefault(o, []).append(c)
        elif c.vertex:
            added.append(c)
    if not owned:
        raise PaperFigError(f"{drawio} shares no cell ids with {scene_path} — recheck the file the build delivered "
                            "(draw.io keeps ids when you edit; a figure redrawn from scratch cannot be matched)")
    scene = copy.deepcopy(built)
    scene.pop("built", None)
    changes = []
    keep = []
    for e in scene.get("elements", []):
        mine = owned.get(e["id"])
        if not mine:
            changes.append(f"deleted '{e['id']}'" + (f" ({_plain(e.get('text', ''))[:40]})" if e.get("text") else ""))
            continue
        main = next((c for c in mine if c.id == e["id"]), None)
        if main is not None and e.get("kind") in TEXT_KINDS and "text" in e:
            now = main.value
            if _plain(now) != _plain(_as_built(e.get("text", ""))):  # compare what the build wrote, not the source
                changes.append(f"text of '{e['id']}': “{_plain(e['text'])[:40]}” → “{_plain(now)[:40]}”")
                e["text"] = now
        parts = ((built.get("built") or {}).get("parts") or {}).get(e["id"]) or {}
        if parts:  # a mask with other cells filled, a graph with a link less: another statement
            now = {c.id[len(e["id"]) + 1:]: c for c in mine if c.id != e["id"]}
            lost = [p for p in parts if p not in now]
            tint = {p: str(now[p].style.get("fillColor") if str(now[p].style.get("fillColor", "")).startswith("#") else now[p].style.get("strokeColor", ""))
                    for p in parts if p in now}
            other = [p for p, was in parts.items() if was and p in tint and tint[p].lower() != was.lower()]
            what = [f"{len(ps)} part(s) {verb} ({', '.join(ps[:6])}{', …' if len(ps) > 6 else ''})" for ps, verb in
                    ((lost, "deleted"), (other, "recoloured"), ([p for p in now if p not in parts], "added")) if ps]
            if what:
                changes.append(f"inside '{e['id']}': " + "; ".join(what) + (" — its pattern is a statement: say in the scene what it shows now" if e.get("kind") in ("cells", "graph") else ""))
        if main is not None and e.get("kind") == "op":
            sym = _plain(main.value)
            if sym and sym != e.get("symbol", "+"):
                changes.append(f"operator '{e['id']}': {e.get('symbol', '+')} → {sym}")
                e["symbol"] = sym
        keep.append(e)
    gone = {e["id"] for e in scene.get("elements", [])} - {e["id"] for e in keep}
    scene["elements"] = keep
    for c in added:  # a hand-drawn box: no analysed part, but lines may pass through it
        scene["elements"].append({"id": c.id, "kind": "box", "box": [0, 0, 1, 1], "text": c.value})
        changes.append(f"added '{_plain(c.value)[:40] or c.id}'")
    # lines: what the file draws now. A build line keeps its id (e0, e1, …, or its scene id) and its logical ends
    # (`of`) where an end sits on a junction; a line drawn or re-attached by hand is taken from its cell.
    changes.extend(label_changes)
    ids_now = {e["id"] for e in scene["elements"]}
    edges, seen = [], set()
    for cid, c in cells.items():
        if not c.edge or _owner(cid, els) is not None and cid not in by_id:
            continue  # legend samples and other lines inside an element are part of it
        cid = cid if cid in by_id or not by_id.get(cid.rsplit(".", 1)[0], {}).get("each") else cid.rsplit(".", 1)[0]
        if cid in seen:  # one of the lines `each` drew: the scene has them as one
            continue
        old = by_id.get(cid)
        a = _owner(c.source, els) if c.source else None
        b = _owner(c.target, els) if c.target else None
        a = a or (c.source if c.source in ids_now else None)
        b = b or (c.target if c.target in ids_now else None)
        if old is not None:
            of = old.get("of") or [None, None]
            oa = old["from"] if isinstance(old.get("from"), str) else of[0]
            ob = old["to"] if isinstance(old.get("to"), str) else of[1]
            a, b = a or oa, b or ob
            if (a, b) != (oa, ob):
                changes.append(f"line {cid}: {oa} → {ob} is now {a} → {b}")
            e = dict(old, **{"from": a, "to": b})
            e.pop("of", None)
        else:
            if a is None or b is None:
                changes.append(f"line {cid}: not attached at both ends — attach it to the boxes it joins so it can be "
                               "checked")
                continue
            e = {"id": cid, "from": a, "to": b}
            changes.append(f"added line {a} → {b}")
        seen.add(cid)
        if a in ids_now and b in ids_now:
            edges.append(e)
    for eid, old in by_id.items():
        if eid not in seen:
            of = old.get("of") or [None, None]
            changes.append(f"deleted line {old['from'] if isinstance(old.get('from'), str) else of[0]} → "
                           f"{old['to'] if isinstance(old.get('to'), str) else of[1]}")
    scene["edges"] = edges
    decl = scene.get("facts") or {}
    if decl.get("drawn_as"):  # copies that were deleted no longer draw their component
        for m in decl["drawn_as"]:
            into = m.get("into") if isinstance(m.get("into"), list) else [m.get("into")]
            m["into"] = [x for x in into if x not in gone]
    found = [f for f in check_scene(scene, facts, text, analysis) if f[0] in ("error", "warn")]
    # print checks the file carries: type at the print width (the build recorded pt per px) and text contrast
    k = (built.get("built") or {}).get("pt_per_px")
    from .ga import profile
    gp = profile(built.get("ga"))  # a graphical abstract keeps its publisher's floor
    goal = max(GOAL_PT, (gp or {}).get("min_pt") or 0)
    floor = (gp or {}).get("min_pt") or FLOOR_PT
    if k:
        small = []
        for cid, c in cells.items():
            if c.vertex and _plain(c.value) and "fontSize" in c.style:
                try:
                    pt = float(c.style["fontSize"]) * k
                except ValueError:
                    continue
                if pt < goal - 0.05:
                    small.append((pt, cid))
        for pt, cid in sorted(small)[:6]:
            sev = "error" if pt < floor else "warn"
            found.append((sev, "min-font", f"'{cid}' prints at {pt:.1f} pt (goal {goal:g} pt)"))
    else:
        found.append(("info", "min-font", "the scene does not record its print scale (built before 2026-12-15): type "
                      "size not checked"))
    from . import color
    for cid, c in cells.items():
        fg, bg = c.style.get("fontColor"), c.style.get("fillColor")
        if c.vertex and _plain(c.value) and fg and bg and str(fg).startswith("#") and str(bg).startswith("#"):
            try:
                cr = color.contrast(fg, bg)
            except (ValueError, TypeError):
                continue
            if cr < 3.0:
                found.append(("error", "text-contrast", f"'{cid}': text {fg} on {bg} has contrast {cr:.1f} < 3"))
    errors = sum(1 for f in found if f[0] == "error")
    return {"changes": changes, "findings": found, "ok": errors == 0}
