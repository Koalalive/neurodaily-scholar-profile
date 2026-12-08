#!/usr/bin/env python3
"""Load the data-driven domain and journal catalog.

The catalog lives in ``references/domains.json`` so a new research domain can be
added without editing Python. Override the path with ``--domains-file`` on the
builder or the ``NEURODAILY_DOMAINS`` environment variable.
"""
from __future__ import annotations

import json
import os
from functools import lru_cache
from pathlib import Path

DEFAULT_PATH = Path(__file__).resolve().parents[1] / "references" / "domains.json"


@lru_cache(maxsize=None)
def _read(path: str) -> dict:
    with open(path, encoding="utf-8") as stream:
        return json.load(stream)


def resolve(path: str | None = None) -> Path:
    return Path(path or os.environ.get("NEURODAILY_DOMAINS") or DEFAULT_PATH).resolve()


def load(path: str | None = None) -> dict:
    return _read(str(resolve(path)))


def field_hints(data: dict) -> list[tuple[tuple[str, ...], dict]]:
    return [(tuple(needles), values) for needles, values in data.get("field_hints", [])]
