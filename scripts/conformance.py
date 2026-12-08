#!/usr/bin/env python3
"""Validate profile files against the real NeuroDaily app when it is available.

The skill ships its own validator, but that is a hand-kept mirror of the app's
schema and can drift. When NeuroDaily is importable (installed, via
``NEURODAILY_PATH``, or as a sibling checkout) this runs the authoritative
schema plus import/export and query compiler. When it is not available it skips
with exit 0, so it is safe in CI.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

_SIBLING = Path(__file__).resolve().parents[2] / "neurodaily"


def _candidates() -> list[Path]:
    candidates = []
    if os.environ.get("NEURODAILY_PATH"):
        candidates.append(Path(os.environ["NEURODAILY_PATH"]))
    candidates.append(_SIBLING)
    return candidates


def app_available() -> bool:
    try:
        import neurodaily.schema  # noqa: F401
        return True
    except Exception:
        pass
    for candidate in _candidates():
        if (candidate / "neurodaily" / "schema.py").exists():
            sys.path.insert(0, str(candidate))
            try:
                import neurodaily.schema  # noqa: F401
                return True
            except Exception:
                sys.path.pop(0)
    return False


def check_document(document: dict) -> list[str]:
    from neurodaily.config import DEFAULT_CONFIG
    from neurodaily.profile_exchange import export_profile, import_profile
    from neurodaily.schema import validate as schema_validate
    from neurodaily.search import compile_search

    config = document.get("config", document) if isinstance(document, dict) else document
    errors = schema_validate(config)
    if errors:
        return errors
    try:
        imported, _ = import_profile(document, DEFAULT_CONFIG())
        exported = export_profile(imported)["config"]
        compile_search(exported.get("search") or {})
    except Exception as exc:
        return [f"{type(exc).__name__}: {exc}"]
    return []


def check(path: str) -> list[str]:
    document = json.loads(Path(path).read_text(encoding="utf-8"))
    return check_document(document)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("profiles", nargs="+")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    if not app_available():
        print("SKIP: NeuroDaily not importable; set NEURODAILY_PATH to enable conformance")
        return 0
    results = {}
    failures = 0
    for path in args.profiles:
        try:
            errors = check(path)
        except Exception as exc:
            errors = [f"{type(exc).__name__}: {exc}"]
        results[path] = {"ok": not errors, "errors": errors}
        if errors:
            failures += 1
            for error in errors:
                print(f"error: {path}: {error}", file=sys.stderr)
        else:
            print(f"OK: {path}")
    if args.json:
        print(json.dumps(results, ensure_ascii=False, indent=2))
    return 0 if failures == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
