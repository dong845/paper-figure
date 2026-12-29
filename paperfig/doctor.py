"""Environment check run at the start of every job (SKILL.md: `paperfig doctor`)."""
from __future__ import annotations

import json
import re
import shutil
import sys
from pathlib import Path

POPPLER = "install poppler (macOS: brew install poppler; Debian/Ubuntu: apt install poppler-utils)"


def check() -> list[dict]:
    out = [{"name": "python", "ok": sys.version_info >= (3, 10), "detail": sys.version.split()[0] + " (needs >= 3.10)"}]
    from importlib import metadata

    for mod, pip in (("PIL", "Pillow"), ("jsonschema", "jsonschema"), ("pypdf", "pypdf"),
                     ("numpy", "numpy"), ("scipy.ndimage", "scipy")):
        try:
            __import__(mod)
            out.append({"name": pip, "ok": True, "detail": metadata.version(pip)})
        except ModuleNotFoundError:
            out.append({"name": pip, "ok": False, "detail": f"missing — pip install {pip}"})
        except ImportError as e:
            out.append({"name": pip, "ok": False, "detail": f"installed but does not load ({str(e)[:90]}…) — install "
                        f"another version of {pip}, or use a newer Python"})
        except metadata.PackageNotFoundError:
            out.append({"name": pip, "ok": True, "detail": "installed (version unknown)"})
    for tool in ("pdftotext", "pdftoppm", "pdfinfo"):
        p = shutil.which(tool)
        out.append({"name": tool, "ok": bool(p), "detail": p or f"not found — {POPPLER}"})
    from .errors import ExportError
    from .export import find_drawio

    try:
        out.append({"name": "draw.io", "ok": True, "detail": find_drawio()})
    except ExportError as e:
        out.append({"name": "draw.io", "ok": False, "detail": f"{e} — install draw.io desktop from https://www.drawio.com"})
    out.extend(codex_quota())
    out.extend(codex_model())
    return out


def codex_model(home=None) -> list[dict]:
    """The model set in Codex's config, when Codex's own list for this account no longer has it (2026-12-29: every render failed). The image
    script goes on with one the account has, so this is a note, not a stop. Read from Codex's files; nothing is called."""
    home = Path(home) if home else Path.home() / ".codex"
    try:
        named = re.search(r'^model\s*=\s*"([^"]+)"', (home / "config.toml").read_text(encoding="utf-8").split("\n[")[0], re.M)
        slugs = {m["slug"]: m.get("visibility") for m in json.loads((home / "models_cache.json").read_text(encoding="utf-8"))["models"]}
    except (OSError, ValueError, KeyError, TypeError):
        return []
    if not named or not slugs or named[1] in slugs:
        return []
    return [{"name": "codex model", "ok": True, "detail": f"~/.codex/config.toml names '{named[1]}', which Codex does not list for this account: renders use "
             f"another it lists ({', '.join(s for s, v in slugs.items() if v == 'list')}); tell the user to change `model` there"}]


_IMAGE = r'"(?:type|kind)"\s*:\s*"(?:image_generation_call|image_gen\.generation)"[^\n]{0,20000}?"result"\s*:\s*"[A-Za-z0-9+/=]{100}'


def codex_quota(sessions=None, now=None) -> list[dict]:
    """A Codex usage limit still in force, from the session logs (`~/.codex/sessions`). `codex login status`
    says "logged in" while the quota is exhausted: one blind run found out only after 15 minutes and 220k tokens
    (2026-12-16). The newest log that says anything about it decides: a limit, or an image made since (another plan
    ends a limit before its date). Nothing is sent anywhere; no Codex call is made."""
    import datetime as dt

    root = Path(sessions) if sessions else Path.home() / ".codex" / "sessions"
    if not root.is_dir():
        return []
    now = now or dt.datetime.now()
    logs = sorted(root.rglob("rollout-*.jsonl"), key=lambda f: f.stat().st_mtime, reverse=True)
    if sessions is None:  # a limit lasts a month at the most
        logs = [f for f in logs if now.timestamp() - f.stat().st_mtime < 35 * 86400]
    for f in logs:
        try:
            txt = f.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        limit = txt.rfind("usage_limit_exceeded")
        image = max((m.start() for m in re.finditer(_IMAGE, txt)), default=-1)
        if image > limit:
            made = dt.datetime.fromtimestamp(f.stat().st_mtime)
            return [{"name": "codex quota", "ok": True, "detail": f"last image made {made:%Y-%m-%d %H:%M}, no usage limit since"}]
        if limit < 0:
            continue
        m = re.findall(r"try again at ([A-Z][a-z]{2} \d{1,2})(?:st|nd|rd|th)?, (\d{4}) (\d{1,2}:\d{2} [AP]M)", txt)
        if not m:
            return [{"name": "codex quota", "ok": False, "detail": f"a recent session hit the usage limit ({f.name}) "
                     "— check before rendering"}]
        day, year, clock = m[-1]
        try:
            until = dt.datetime.strptime(f"{day} {year} {clock}", "%b %d %Y %I:%M %p")
        except ValueError:
            continue
        if until > now:
            return [{"name": "codex quota", "ok": False, "detail": f"usage limit hit; Codex renders resume {until:%Y-%m-%d %H:%M} "
                     "— wait, sign in with another plan, or draw on the engine path"}]
        return [{"name": "codex quota", "ok": True, "detail": f"the last usage limit lapsed {until:%Y-%m-%d %H:%M}"}]
    return []
