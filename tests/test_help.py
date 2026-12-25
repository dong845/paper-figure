"""Every command prints its help: a bare % in a help text breaks argparse only when someone asks for help (2026-12-25)."""
import argparse

import pytest

from paperfig import __main__ as cli


def _parsers(p, name="paperfig"):
    yield name, p
    for a in p._actions:
        if isinstance(a, argparse._SubParsersAction):
            for k, sub in a.choices.items():
                yield from _parsers(sub, f"{name} {k}")


def test_every_command_prints_its_help(monkeypatch):
    seen = {}

    def grab(self, args=None, namespace=None):
        seen["ap"] = self
        raise SystemExit(0)

    monkeypatch.setattr(argparse.ArgumentParser, "parse_args", grab)
    with pytest.raises(SystemExit):
        cli.main([])
    bad = []
    for name, p in _parsers(seen["ap"]):
        try:
            p.format_help()
        except (ValueError, KeyError, TypeError) as e:
            bad.append(f"{name}: {e}")
    assert len(list(_parsers(seen["ap"]))) > 20 and not bad, bad
