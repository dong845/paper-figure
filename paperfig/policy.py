"""AI-image policies (kb/ai_policy.json): what the venue says about a figure drafted with an image model, before the run
starts, and the disclosure the delivery writes. A rule is only ever quoted from its page; a page nobody read says so."""
from __future__ import annotations

import json

from .errors import PaperFigError
from .pipeline import KB_DIR

STATUS = ("disclose", "forbid", "unstated", "unread")


def of(venue=None, ga=None) -> dict:
    data = json.loads((KB_DIR / "ai_policy.json").read_text(encoding="utf-8"))
    name = data["graphical_abstract"].get(ga) if ga else data["venues"].get(str(venue or "").lower())
    return {"id": name or "unread", **data["policies"][name or "unread"]}


def _quoted(p: dict) -> str:
    return f"{p['edition']}, read {p['read']}: " + " … ".join(f'"{q}"' for q in p["quotes"]) + f" ({p['source']})"


def notice(figure: dict) -> list[str]:
    """What to tell the user before anything is drawn."""
    venue, ga = figure.get("venue"), figure.get("ga")
    p = of(venue, ga)
    who = f"{ga} graphical abstract" if ga else venue or "no venue given"
    if p["figure"] == "unread":
        return [f"AI-image policy ({who}): not known to this skill — read the venue's own page on generative AI before "
                "submitting; the delivery writes a disclosure to adapt"] + ([f"  note: {p['note']}"] if p["id"] != "unread" else [])
    out = {"disclose": f"disclose the figure in {p['where']}", "forbid": "not permitted",
           "unstated": "the page does not settle this case — read the venue's own page again before submitting, and "
                       "disclose"}[p["figure"]]
    if p["pictures"] == "forbid" and p["figure"] != "forbid":
        out += "; no AI-generated picture may stay in the figure (use real samples or drawn shapes)"
    return [f"AI-image policy ({who}): {out}", "  " + _quoted(p)] + ([f"  note: {p['note']}"] if p.get("note") else [])


def require(figure: dict) -> None:
    """Stop a run the publisher's rule forbids, unless the user has the editor's permission."""
    p = of(figure.get("venue"), figure.get("ga"))
    if p["figure"] == "forbid" and not figure.get("ai_permission"):
        raise PaperFigError(
            f"the publisher does not allow this figure to be made with a general AI tool — {_quoted(p)}. "
            + (f"{p['note']}. " if p.get("note") else "")
            + "Tell the user: they can draw it themselves in an illustration tool from the figure's content list. With "
              "the editor's written permission, start with --ai-permission \"<who allowed it, when, on what terms>\"")


def generated_pictures(scene: dict) -> list[str]:
    """Pictures whose pixels come from the image model: a crop of the render, or a file marked illustrative — unless a
    script computed it ("computed"): a venue must not be told that a plotted synthetic signal is AI-generated."""
    return [e["id"] for e in scene.get("elements", []) if e.get("kind") == "picture"
            and (not e.get("src") or e.get("illustrative") not in (None, False, "computed")) and e.get("depicts") != "glyph"]


def picture_problems(scene: dict) -> list[tuple[str, str, str]]:
    p = of(scene.get("venue"), scene.get("ga"))
    got = generated_pictures(scene)
    if p["pictures"] != "forbid" or not got or scene.get("ai_permission"):
        return []
    return [("error", "ai-picture", f"{scene.get('ga') or scene.get('venue')} does not publish AI-generated pictures "
             f"({_quoted(p)}): replace {', '.join(got)} with a real file (`src`) or drawn shapes, or give the editor's "
             "permission in the scene's `ai_permission`")]


def section(rec: dict, scene: dict) -> str:
    """The report's `## AI use`: where the venue wants it, and a statement of what was in fact used."""
    fig = rec.get("figure") or {}
    p, got = of(fig.get("venue"), fig.get("ga")), generated_pictures(scene)
    agent = rec.get("model") or "an AI coding agent"
    if rec.get("path") == "render":
        how = ("The layout of Figure X was drafted with an image-generation model (OpenAI, through Codex) and redrawn as "
               f"editable vector shapes with {agent}.")
    else:
        how = f"Figure X was laid out with {agent}; no image-generation model drafted its layout."
    pics = (f" These pictures in it are AI-generated illustrations, not data: {', '.join(got)}." if got else
            " It contains no AI-generated picture." if rec.get("path") == "render" else "")
    asked = f"The editor's permission: {fig['ai_permission']}\n\n" if fig.get("ai_permission") else ""
    return ("## AI use\n" + "\n".join(notice(fig)) + "\n\n" + asked
            + f"Statement to adapt (add who checked the figure against the method, and how): {how}{pics}\n")
