"""Real pictures anyone may print: search and fetch from Wikimedia Commons (and Openverse, when its search is busy), with the licence and the credit it asks for
(`paperfig picture search | take`).

Why: a paper whose dataset may not be reprinted (most video and face sets) ended with frames from an image model where the reader
expects data, and those must be replaced before submission. A real clip or photograph of the same kind needs no replacing: it is
an example, said to be one in the caption, and its credit is written down when it is fetched. Only the search words leave the machine."""
from __future__ import annotations

import html
import json
import re
import urllib.parse
from pathlib import Path

from .errors import PaperFigError

API = "https://commons.wikimedia.org/w/api.php"
FREE = (("cc0", 0), ("public domain", 0), ("pdm", 0), ("cc by-sa", 2), ("cc by", 1))  # reusable, the fewest conditions first
OPENVERSE = "https://api.openverse.org/v1/images/"  # openly licensed pictures of Flickr, Commons and museums; ten searches a day without a key
CREDITS = "credits.json"
CLIP_MB = 40  # a longer clip is fetched in a smaller version


class Busy(PaperFigError):
    """Commons turns away full-text searches, at times for minutes on end; what goes by a name or a category still answers."""


def _api(**q) -> dict:
    from .refs import _get_retry, _sleep
    url = API + "?" + urllib.parse.urlencode({"action": "query", "format": "json", "formatversion": 2, **q})
    for wait in (4.0, 0):
        d = json.loads(_get_retry(url))
        if "error" not in d:
            return d
        busy = "busy" in d["error"].get("code", "")
        if not busy or not wait:
            break
        _sleep(wait)
    raise (Busy if busy else PaperFigError)(f"Wikimedia Commons: {d['error'].get('info', d['error'])}")


def _plain(s) -> str:
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", str(s or "")))).strip()


def _rank(licence: str) -> int | None:
    low = licence.lower()
    return None if "-nc" in low or "-nd" in low else next((r for name, r in FREE if low.startswith(name)), None)


def search(words: str, video: bool = False, n: int = 12) -> list[dict]:
    """Files whose licence allows reprinting, the freest first; each with what a credit needs."""
    what = {"prop": "imageinfo", "iiprop": "url|size|mime|extmetadata", "iiurlwidth": 480}
    try:
        found = _commons(_api(generator="search", gsrsearch=f"{words} filetype:{'video' if video else 'bitmap'}", gsrnamespace=6, gsrlimit=50, **what), video)
    except Busy:  # a category whose name begins with the words, then the other catalogue (pictures only)
        found = []
        for name in ([f"Videos of {words}"] if video else []) + [words]:
            from .refs import _get_retry
            hit = json.loads(_get_retry(API + "?" + urllib.parse.urlencode({"action": "opensearch", "search": name, "namespace": 14, "limit": 1, "format": "json"})))
            if isinstance(hit, list) and hit[1] and not found:
                found = _commons(_api(generator="categorymembers", gcmtitle=hit[1][0], gcmtype="file", gcmlimit=50, **what), video)
        if not video and len(found) < n:
            theirs = _openverse(words)
            names = [f"File:{urllib.parse.unquote(c['url'].rsplit('/', 1)[1]).replace('_', ' ')}" for c in theirs if c["site"] == "Wikimedia Commons"]
            here = _commons(_api(titles="|".join(names), **what), video) if names else []  # a Commons file is taken from Commons
            found += [c for c in here + [c for c in theirs if c["site"] != "Wikimedia Commons"] if c["title"] not in {f["title"] for f in found}]
        if not found:
            raise PaperFigError("Wikimedia Commons turns searches away at the moment: use words that name one of its categories "
                                f"({'“road traffic”, “diving”' if video else '“Road traffic”, a species’ Latin name'}), or try again in some minutes") from None
    return sorted(found, key=lambda c: c.pop("rank"))[:n]


def _openverse(words: str) -> list[dict]:
    from .refs import _get_retry
    try:
        d = json.loads(_get_retry(OPENVERSE + "?" + urllib.parse.urlencode({"q": words, "license": "cc0,pdm,by,by-sa", "page_size": 20})))
    except (OSError, ValueError):  # refused after its ten searches, or not reached
        return []
    out = []
    for r in d.get("results") or []:
        licence = {"cc0": "CC0", "pdm": "Public domain"}.get(r["license"]) or f"CC {r['license'].upper()} {r.get('license_version') or ''}".strip()
        if r.get("mature") or (r.get("width") or 0) < 640 or not r.get("url"):
            continue
        out.append({"title": r["title"], "page": r.get("foreign_landing_url"), "thumb": r["url"], "url": r["url"], "width": r["width"],
                    "height": r.get("height"), "licence": licence, "author": r.get("creator") or "unknown author", "about": "",
                    "site": {"flickr": "Flickr", "wikimedia": "Wikimedia Commons"}.get(r.get("provider"), r.get("provider") or "Openverse"), "rank": _rank(licence)})
    return out


def _commons(d: dict, video: bool) -> list[dict]:
    out = []
    for p in sorted((d.get("query") or {}).get("pages") or [], key=lambda p: p.get("index", 0)):
        i = (p.get("imageinfo") or [{}])[0]
        m = {k: _plain(v.get("value")) for k, v in (i.get("extmetadata") or {}).items()}
        rank = _rank(m.get("LicenseShortName", ""))
        if rank is None or not i.get("thumburl") or i.get("width", 0) < (480 if video else 640) or not str(i.get("mime")).startswith(
                ("video", "application/ogg") if video else ("image/jpeg", "image/png", "image/tiff", "image/webp")):  # a category holds drawings too
            continue
        out.append({"title": p["title"], "page": i.get("descriptionurl"), "thumb": i["thumburl"], "width": i["width"], "height": i["height"],
                    **({"seconds": round(float(i["duration"]), 1)} if i.get("duration") else {}), "licence": m["LicenseShortName"],
                    "author": "unknown author" if "copyright" in m.get("Artist", "copyright").lower() else m["Artist"], "about": m.get("ImageDescription", "")[:200], "rank": rank})
    return out


def search_all(queries: list[str], video: bool = False, n: int = 12) -> list[dict]:
    """The candidates of several searches in turn, each file once: another name of the same thing (a species' Latin one) often finds what
    the common one does not (1 against 12), and one sheet is looked at once."""
    lists, out = [search(q, video, n) for q in queries], {}
    for k in range(n):
        for found in lists:
            if k < len(found):
                out.setdefault(found[k]["title"], found[k])
    return list(out.values())[:n + 4 * (len(queries) - 1)]


def credit(c: dict) -> str:
    return f"{re.sub(r'^File:|[.](jpe?g|png|tiff?|gif|web[mp]|og[gv])$', '', c['title'], flags=re.I)}, {c['author'][:80]}, {c.get('site', 'Wikimedia Commons')}, {c['licence']}"


def _picture(url: str):
    import io

    from PIL import Image

    from .refs import _get_retry
    return Image.open(io.BytesIO(_get_retry(url))).convert("RGB")


def sheet(found: list[dict], out) -> Path:
    """The candidates, numbered, to choose from by looking; one whose picture does not come leaves the list."""
    from .contact import grid
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    cells, here = [], []
    for c in found:
        try:
            im = _picture(c["thumb"])
        except OSError:
            continue
        here.append(c)
        k = len(here)
        f = out / f".{k}.png"
        im.thumbnail((480, 960))
        im.save(f)
        cells.append((f"{k}  {c['licence']}" + (f"  {c['seconds']:.0f} s" if "seconds" in c else ""), f))
    found[:] = here
    if not found:
        raise PaperFigError("none of the pictures found could be fetched: try again in some minutes")
    grid(cells, out / "candidates.png")
    for _, f in cells:
        f.unlink()
    (out / "candidates.json").write_text(json.dumps(found, indent=1, ensure_ascii=False), encoding="utf-8")
    return out / "candidates.png"


def _clip(c: dict, width: int, f: Path) -> Path | None:
    """The clip itself, once, in the smallest version that is large enough, when ffmpeg is there to cut frames from it. The site's own
    frame service is often busy, and it turns away a program that reads a clip piece by piece."""
    import shutil

    from .refs import _get_retry
    if not shutil.which("ffmpeg"):
        return None
    if not f.is_file():
        v = _api(titles=c["title"], prop="videoinfo", viprop="url|derivatives")["query"]["pages"][0]["videoinfo"][0]
        sizes = sorted((d["width"], d.get("bandwidth") or 0, d["src"]) for d in v.get("derivatives") or [] if d.get("width"))
        light = [s for s in sizes if s[1] * c["seconds"] / 8 < CLIP_MB * 1e6] or sizes[:1]
        src = next((s for w, _, s in light if w >= width), light[-1][2] if light else v["url"])
        f.write_bytes(_get_retry(src, timeout=90))
    return f


def _cut(clip: Path, t: float, width: int, f: Path) -> None:
    import subprocess
    r = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{t:.2f}", "-i", str(clip), "-frames:v", "1", "-vf", f"scale='min({width},iw)':-2", "-y", str(f)],
                       capture_output=True, text=True, timeout=60, stdin=subprocess.DEVNULL)
    if r.returncode or not f.is_file():
        raise PaperFigError(f"ffmpeg took no frame at {t:.1f} s of {clip}: {r.stderr[-300:]}")


def take(out, k: int, name: str, frames: int = 1, start: float = 0, end: float | None = None, width: int = 800) -> list[str]:
    """Candidate `k` as files: a photograph, or `frames` pictures evenly spread over a clip; its credit goes into credits.json."""
    out = Path(out)
    try:
        c = json.loads((out / "candidates.json").read_text(encoding="utf-8"))[k - 1]
        assert k > 0
    except (OSError, IndexError, AssertionError):
        raise PaperFigError(f"no candidate {k} in {out} — run `picture search` with the same --out first") from None
    long = c.get("seconds")
    if frames > 1 and not long:
        raise PaperFigError(f"candidate {k} is a photograph: --frames needs a clip (`picture search --video`)")
    times = [None]
    if long:
        end = min(end if end is not None else long, long - 0.2)  # the very end has no frame
        if not 0 <= start < end:
            raise PaperFigError(f"candidate {k} is {long} s long: --from {start} --to {end} holds no clip")
        times = [start + (end - start) * i / max(1, frames - 1) for i in range(frames)]
    clip = _clip(c, width, out / f".clip-{k}.webm") if long else None
    files = []
    for i, t in enumerate(times):
        f = out / (f"{name}.png" if len(times) == 1 else f"{name}-{i + 1}.png")
        if clip:
            _cut(clip, t, width, f)
        elif c.get("url"):  # not on Commons: the file itself
            im = _picture(c["url"])
            im.thumbnail((width, width * 4))
            im.save(f)
        else:
            q = {"iiurlparam": f"{width}px-seek={t:.1f}"} if t is not None else {}
            d = _api(titles=c["title"], prop="imageinfo", iiprop="url", iiurlwidth=min(width, c["width"]), **q)
            _picture(d["query"]["pages"][0]["imageinfo"][0]["thumburl"]).save(f)
        files.append(str(f))
    log = out / CREDITS
    have = json.loads(log.read_text(encoding="utf-8")) if log.is_file() else {}
    have.update({Path(f).name: {"credit": credit(c), "licence": c["licence"], "page": c["page"]} for f in files})
    log.write_text(json.dumps(have, indent=1, ensure_ascii=False), encoding="utf-8")
    return files


def uncredited(run_dir, scene: dict, report: str) -> list[str]:
    """Pictures the figure shows whose credit the report does not carry: these licences ask for it in print."""
    credits = {}
    for f in (Path(run_dir) / "inputs").rglob(CREDITS):
        credits.update({str((f.parent / n).resolve()): c for n, c in json.loads(f.read_text(encoding="utf-8")).items()})
    used = [str(Path(p).resolve()) for e in scene.get("elements", []) for p in [e.get("src"), *(e.get("frames") or [])] if p]
    flat = lambda s: re.sub(r"\W+", " ", s).lower()  # noqa: E731
    missing = dict.fromkeys(credits[p]["credit"] for p in used if p in credits and flat(credits[p]["credit"]) not in flat(report))
    return [f"report.md: the caption draft lacks the credit of a picture it shows — add “Example picture: {c}.”" for c in missing]
