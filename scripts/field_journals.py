#!/usr/bin/env python3
"""Curated field-leading journals loaded from references/domains.json.

This is an editorial starting point, not an official JCR/CAS ranking. Add or
edit domains and journals in references/domains.json rather than in this module.
"""
from __future__ import annotations

import argparse
import json
import re

import catalog


def _key(name: str) -> str:
    normalized = re.sub(r"^the\s+", "", (name or "").strip(), flags=re.I)
    return re.sub(r"[^a-z0-9]+", "", normalized.casefold())


def _domain_journals(data: dict) -> dict[str, list[dict]]:
    general = [dict(row) for row in data.get("general_journals", [])]
    mapping = {"general": general}
    for name, entry in data.get("domains", {}).items():
        if name == "general":
            continue
        mapping[name] = general + [dict(row) for row in entry.get("journals", [])]
    return mapping


_CATALOG = catalog.load()
DOMAIN_JOURNALS = _domain_journals(_CATALOG)


def for_domain(domain: str) -> list[dict]:
    return [dict(row) for row in DOMAIN_JOURNALS.get(domain, DOMAIN_JOURNALS["general"])]


def merge(author_rows: list[dict], domain: str, *, include_field: bool = True,
          limit: int = 20, field_source: list[dict] | None = None) -> list[dict]:
    """Field leaders first, but reserve slots for journals the scholar published in."""
    source = field_source if field_source is not None else for_domain(domain)
    field_rows = []
    if include_field:
        for row in source:
            field_rows.append({**row, "impact_factor": None, "jcr": "", "cas": "",
                               "metric_year": None, "year": None, "aliases": [], "issns": []})
    field_keys = {_key(row["name"]) for row in field_rows}
    author_unique = [row for row in author_rows
                     if row.get("name") and _key(row["name"]) not in field_keys]
    reserve = min(len(author_unique), max(4, limit // 4)) if include_field else 0
    field_take = max(0, limit - reserve) if include_field else 0
    ordered = field_rows[:field_take] + author_rows + field_rows[field_take:]
    rows, seen = [], set()
    for row in ordered:
        key = _key(row.get("name"))
        if not key or key in seen:
            continue
        seen.add(key)
        rows.append(row)
        if len(rows) >= limit:
            break
    return rows


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("domain", nargs="?", default="forestry",
                        choices=tuple(DOMAIN_JOURNALS))
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    rows = for_domain(args.domain)
    if args.json:
        print(json.dumps(rows, ensure_ascii=False, indent=2))
    else:
        for index, row in enumerate(rows, 1):
            print(f"{index:>2}. {row['name']} [{row['category']}]")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
