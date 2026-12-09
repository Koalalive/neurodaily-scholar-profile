#!/usr/bin/env python3
"""Turn scholar evidence JSON into a portable NeuroDaily profile."""
from __future__ import annotations

import argparse
from collections import Counter
import copy
import json
from pathlib import Path

import catalog
from field_journals import merge as merge_field_journals
import re
import sys

from profile_draft import ScholarDraft, complete_sources, draft_journals, validate_profile_output
from validate import ProfileError, load

GENERIC = {
    "medicine", "biology", "internal medicine", "science", "research",
    "computer science", "chemistry", "physics", "pathology", "surgery",
    "public health", "engineering", "mathematics", "materials science",
    "environmental science", "ecology", "geology", "geography",
    "hydrology", "soil science", "agronomy", "forestry", "economics",
    "psychology", "neuroscience", "psychiatry", "stimulation",
}

PREPRINT_JOURNALS = {
    "osf preprints", "arxiv", "biorxiv", "medrxiv", "research square",
    "ssrn", "preprints.org", "psyarxiv", "techrxiv", "chemrxiv",
}

JOURNAL_CANONICAL = {
    "brain stimulation": "Brain Stimulation",
    "transcranial magnetic stimulation": "Transcranial Magnetic Stimulation",
    "journal of clinical psychiatry": "Journal of Clinical Psychiatry",
    "the journal of clinical psychiatry": "Journal of Clinical Psychiatry",
    "american journal of psychiatry": "American Journal of Psychiatry",
    "the american journal of psychiatry": "American Journal of Psychiatry",
    "biological psychiatry": "Biological Psychiatry",
    "molecular psychiatry": "Molecular Psychiatry",
    "world psychiatry": "World Psychiatry",
    "nature mental health": "Nature Mental Health",
    "translational psychiatry": "Translational Psychiatry",
    "journal of affective disorders": "Journal of Affective Disorders",
    "npj mental health research": "npj Mental Health Research",
}

POLICY_FEED_KINDS = {
    "https://www.science.org/rss/news_current.xml": "news",
    "https://www.fda.gov/about-fda/contact-fda/stay-informed/rss-feeds/press-releases/rss.xml": "funding",
}
JOURNAL_FEED_HOSTS = (
    "nature.com/subjects/", "nature.com/mp.rss", "nature.com/nm.rss",
    "nature.com/npjmentalhealth.rss", "nature.com/natmentalhealth.rss",
    "psychiatryonline.org/action/showFeed", "thelancet.com/rssfeed",
)

_CATALOG = catalog.load()
DOMAINS = _CATALOG["domains"]
FIELD_HINTS = catalog.field_hints(_CATALOG)
DOMAIN_QUERIES = {name: cfg["query"] for name, cfg in DOMAINS.items() if cfg.get("query")}
DOMAIN_POLICY_FEEDS = {name: list(cfg.get("policy_feeds", []))
                       for name, cfg in DOMAINS.items() if cfg.get("policy_feeds")}

JOURNAL_RSS = {
    "Journal of Environmental Management": "https://rss.sciencedirect.com/publication/science/03014797",
    "Applied Soil Ecology": "https://rss.sciencedirect.com/publication/science/09291393",
    "Water Resources Research": "https://agupubs.onlinelibrary.wiley.com/feed/19447973/most-recent",
    "Land Degradation and Development": "https://onlinelibrary.wiley.com/feed/1099145X/most-recent",
    "Ecological Engineering": "https://rss.sciencedirect.com/publication/science/09258574",
    "Water": "https://www.mdpi.com/rss/journal/water",
    "Agronomy": "https://www.mdpi.com/rss/journal/agronomy",
    "Journal of Arid Land": "https://link.springer.com/search.rss?facet-journal-id=40333",
    "CATENA": "https://rss.sciencedirect.com/publication/science/03418162",
}


def _clean(value) -> str:
    return " ".join(str(value or "").split())


def _slug(value: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", _clean(value).casefold()).strip("-")
    return slug[:40] or "scholar"


def _category(concept: str) -> dict:
    low = concept.casefold()
    for needles, values in FIELD_HINTS:
        if any(needle in low for needle in needles):
            return values
    return {}


def _normalize_concept(value: str) -> str:
    name = _clean(value)
    name = re.sub(r"\s+Studies$", "", name, flags=re.I)
    name = re.sub(r"^Treatment of\s+", "", name, flags=re.I)
    return name


def _keywords(evidence: dict, limit: int = 12) -> list[str]:
    words = []
    for item in evidence.get("top_concepts") or []:
        name = _normalize_concept(item.get("name"))
        if (len(name) < 3 or name.casefold() in GENERIC
                or "economic" in name.casefold()
                or "(" in name or ")" in name):
            continue
        words.append(name)
    if not words:
        counter = Counter()
        for work in evidence.get("works") or []:
            for word in re.findall(r"[A-Za-z][A-Za-z0-9-]{3,}", work.get("title", "")):
                if word.casefold() not in {"the", "and", "with", "from", "study", "using"}:
                    counter[word] += 1
        words = [word for word, _ in counter.most_common(limit)]
    unique, seen = [], set()
    for word in words:
        key = word.casefold()
        if key not in seen:
            seen.add(key)
            unique.append(word)
    return unique[:limit]


def _detect_domain(evidence: dict, override: str | None = None,
                   domains: dict | None = None) -> str:
    if override:
        return override
    text = " ".join([_clean(item.get("name")) for item in evidence.get("top_concepts") or []] +
                    [_clean(work.get("title")) for work in evidence.get("works") or []])
    scores = {}
    for name, config in (domains or DOMAINS).items():
        if name == "general":
            continue
        score = 0
        for needle in config["needles"]:
            # Word boundaries prevent "plant" matching "implant" and
            # "neuro" matching "neuromodulation" indiscriminately.
            score += len(re.findall(r"(?<![a-z0-9])" + re.escape(needle) +
                                    r"(?![a-z0-9])", text, re.I))
        scores[name] = score
    best = max(scores, key=lambda name: (scores[name], name == "psychiatry"))
    return best if scores[best] > 0 else "general"


_QUERY_RESERVED = {"AND", "OR", "NOT", "NEAR"}
_QUERY_SPECIAL = set(' \t\r\n"\\()=')


def _quote(term: str) -> str:
    """Render one search term safely for NeuroDaily's Boolean parser.

    The parser treats whitespace, ``"``, ``\\``, ``(``, ``)`` and ``=`` as
    syntax, and the bare words AND/OR/NOT/NEAR as operators. A term carrying
    any of those must become a JSON-escaped phrase; otherwise it is emitted
    verbatim. Returning an empty string lets callers drop blank terms.
    """
    term = _clean(term)
    if not term:
        return ""
    upper = term.upper()
    needs_quote = (
        any(ch in _QUERY_SPECIAL for ch in term)
        or upper in _QUERY_RESERVED
        or upper.startswith("NEAR/")
        or bool(re.fullmatch(r"#\d+", term))
    )
    return json.dumps(term, ensure_ascii=False) if needs_quote else term


def _query(keywords: list[str], exclude: list[str], mode: str, name: str) -> str:
    if mode == "author":
        query = f'AU="{_clean(name).replace(chr(34), "")}"'
    else:
        terms = [word for word in (_quote(term) for term in keywords) if word]
        query = " OR ".join(terms)
    if exclude:
        excluded = [word for word in (_quote(term) for term in exclude) if word]
        if excluded:
            query = f"({query}) AND NOT (" + " OR ".join(excluded) + ")"
    return query


def _disciplines(keywords: list[str]) -> list[dict]:
    rows = []
    for name in keywords[:4]:
        hints = _category(name)
        rows.append({
            "name": name,
            "arxiv_cats": hints.get("arxiv", []),
            "mesh_terms": hints.get("mesh", []),
            "bio_cats": hints.get("bio", []),
            "keywords": [name],
            "enabled": True,
        })
    return rows


def _normalize_journal(value: str) -> str:
    name = _clean(value).rstrip(" .")
    name = re.sub(r"^the\s+", "", name, flags=re.I)
    return JOURNAL_CANONICAL.get(name.casefold(), name)


def _is_preprint(name: str) -> bool:
    low = name.casefold()
    return any(token in low for token in PREPRINT_JOURNALS)


def _journals(evidence: dict, limit: int) -> list[dict]:
    result = []
    seen = set()
    for item in evidence.get("top_journals") or []:
        name = _normalize_journal(item.get("name"))
        key = name.casefold()
        if not name or key in seen or _is_preprint(name):
            continue
        seen.add(key)
        result.append({"name": name, "url": "", "rss": JOURNAL_RSS.get(name, ""),
                       "category": "forestry" if name in JOURNAL_RSS else "general",
                       "impact_factor": None, "jcr": "", "cas": "", "metric_year": None,
                       "year": None, "aliases": [], "issns": []})
        if len(result) >= limit:
            break
    return result


def build(evidence: dict, name: str | None = None, profile_id: str | None = None,
          journals_limit: int = 20, *, mode: str = "interests", domain: str | None = None,
          exclude: list[str] | None = None, query_override: str | None = None,
          include_field_journals: bool = True, scholars: list[str] | None = None,
          author_mode: str = "intersect", catalog_data: dict | None = None,
          interests: list[str] | None = None) -> dict:
    works = evidence.get("works") or []
    if not works:
        raise ValueError("evidence contains no works; refusing to invent a profile")
    scholar = evidence.get("scholar") or {}
    display = _clean(name or scholar.get("name") or profile_id or "Scholar")
    pid = profile_id or _slug(display)
    keywords = list(dict.fromkeys(interests)) if interests is not None else _keywords(evidence)
    if not keywords:
        raise ValueError("could not infer keywords from evidence")
    data = catalog_data or _CATALOG
    domains = data["domains"]
    selected_domain = _detect_domain(evidence, domain, domains)
    if selected_domain not in domains:
        raise ValueError(f"unknown domain {selected_domain!r}; "
                         f"choose from {sorted(domains)}")
    domain_cfg = domains[selected_domain]
    field_source = list(data.get("general_journals", [])) + list(domain_cfg.get("journals", []))
    author_journals = _journals(evidence, journals_limit)
    journals = merge_field_journals(author_journals, selected_domain,
                                    include_field=include_field_journals,
                                    limit=journals_limit, field_source=field_source)
    top_journals = [row["name"] for row in journals[:12]]
    if query_override:
        query = query_override
    elif mode == "interests" and interests is None and domain_cfg.get("query"):
        query = domain_cfg["query"]
    else:
        query = _query(keywords[:6] if interests is None else keywords, exclude or [], mode, display)
    if exclude and "AND NOT (" not in query:
        excluded = [word for word in (_quote(term) for term in exclude) if word]
        if excluded:
            query = f"({query}) AND NOT (" + " OR ".join(excluded) + ")"
    policy_feeds = list(domain_cfg.get("policy_feeds", []))
    sources = {name: dict(opts) for name, opts in domain_cfg["sources"].items()}
    sources.setdefault("conferences", {"enabled": True, "max_results": 50, "lookback_days": 365})
    sources.setdefault("google_news_zh", {
        "enabled": True, "max_results": 100, "lookback_days": 2,
    })
    feed_kinds = {url: "paper" for url in policy_feeds
                  if any(host in url for host in JOURNAL_FEED_HOSTS)}
    feed_kinds.update({url: kind for url, kind in POLICY_FEED_KINDS.items()
                       if url in policy_feeds})
    if feed_kinds:
        sources["policy"] = {**sources.get("policy", {}), "feed_kinds": feed_kinds}
    config = {
        "profile": pid,
        "disciplines": _disciplines(keywords),
        "global_keywords": keywords,
        "search": {
            "query": query,
            "authors": list(dict.fromkeys(scholars or [])),
            "author_mode": "track" if author_mode == "track" else "intersect",
            "sets": {},
            "journal_mode": "prefer" if top_journals else "any",
            "journals": top_journals,
            "sort": "relevance" if mode == "interests" else "latest",
        },
        "sources": sources,
        "windows": {
            "daily_paper_hours": 36,
            "manual_paper_hours": 240,
            "daily_trials_hours": 36,
            "trials_hours": 168,
            "funding_hours": 168,
            "news_hours": 36,
            "other_lookback_days": 7,
        },
        "policy_feeds": policy_feeds,
        "journals": journals,
    }
    return {"format": "neurodaily.profile", "version": 1, "config": config}


def _journal_key(name) -> str:
    return re.sub(r"[^a-z0-9]+", "", _clean(name).casefold())


def merge_profile(new_profile: dict, existing, *, keep_query: bool = True,
                  extra_exclude: list[str] | None = None,
                  journals_limit: int = 20) -> dict:
    """Refresh a profile in place: keep human-curated choices, update inference.

    Preserved from ``existing``: profile id, edited query (unless ``keep_query``
    is false), tracked authors, search sets/rules/journal ordering, per-source
    toggles, windows, and all existing journals (in order). Refreshed from
    ``new_profile``: disciplines, global keywords, and any newly inferred
    sources/journals not already present.
    """
    existing_cfg = (existing.get("config") if isinstance(existing, dict) and "config" in existing
                    else existing)
    if not isinstance(existing_cfg, dict):
        raise ValueError("--merge requires a NeuroDaily profile object")
    merged = copy.deepcopy(new_profile)
    cfg = merged["config"]
    new_cfg = new_profile["config"]
    old_search = existing_cfg.get("search") or {}
    new_search = new_cfg.get("search") or {}

    cfg["profile"] = _clean(existing_cfg.get("profile")) or cfg["profile"]

    old_journals = [dict(row) for row in existing_cfg.get("journals") or []
                    if isinstance(row, dict) and _clean(row.get("name"))]
    seen = {_journal_key(row["name"]) for row in old_journals}
    journals = list(old_journals)
    for row in new_cfg.get("journals") or []:
        key = _journal_key(row.get("name"))
        if key and key not in seen:
            seen.add(key)
            journals.append(row)
    cfg["journals"] = journals[:journals_limit]

    old_sources = {name: dict(opts) for name, opts in (existing_cfg.get("sources") or {}).items()
                   if isinstance(opts, dict)}
    for name, opts in (new_cfg.get("sources") or {}).items():
        old_sources.setdefault(name, dict(opts))
    cfg["sources"] = old_sources

    cfg["windows"] = {**new_cfg.get("windows", {}), **(existing_cfg.get("windows") or {})}

    feeds = []
    for url in [*(existing_cfg.get("policy_feeds") or []), *(new_cfg.get("policy_feeds") or [])]:
        if url and url not in feeds:
            feeds.append(url)
    cfg["policy_feeds"] = feeds

    query = new_search.get("query", "")
    if keep_query and old_search.get("query"):
        query = old_search["query"]
    if extra_exclude:
        missing = [term for term in extra_exclude
                   if term and term.casefold() not in _clean(query).casefold()]
        joined = " OR ".join(word for word in (_quote(term) for term in missing) if word)
        if joined:
            query = f"({query}) AND NOT ({joined})" if query else joined
    authors = list(dict.fromkeys([*(old_search.get("authors") or []),
                                  *(new_search.get("authors") or [])]))
    cfg["search"] = {
        **new_search,
        "query": query,
        "authors": authors,
        "author_mode": old_search.get("author_mode") or new_search.get("author_mode"),
        "sets": old_search.get("sets") or new_search.get("sets") or {},
        "rules": old_search.get("rules") or new_search.get("rules") or {},
        "journal_mode": old_search.get("journal_mode") or new_search.get("journal_mode"),
        "journals": old_search.get("journals") or new_search.get("journals") or [],
        "sort": old_search.get("sort") or new_search.get("sort"),
    }
    return merged


def apply_draft(profile: dict, draft: dict) -> None:
    config = profile["config"]
    search = config["search"]
    if "profile_id" in draft:
        config["profile"] = draft["profile_id"]
    if "disciplines" in draft:
        config["disciplines"] = draft["disciplines"]
    if "scholars" in draft:
        search["authors"] = list(dict.fromkeys(draft["scholars"]))
    for key in ("author_mode", "journal_mode", "sets", "rules"):
        if key in draft:
            search[key] = draft[key]
    if "journals" in draft:
        config["journals"] = draft_journals(draft["journals"])
        search["journals"] = [row["name"] for row in config["journals"]]
        if not search["journals"] and "journal_mode" not in draft:
            search["journal_mode"] = "any"
    if "policy_feeds" in draft:
        config["policy_feeds"] = draft["policy_feeds"]
    config["windows"].update(draft.get("windows", {}))
    sources = config["sources"]
    for name, options in draft.get("sources", {}).items():
        sources[name] = {**sources.get(name, {}), **options}
    if draft:
        config["sources"] = complete_sources(sources)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("evidence", help="JSON from collect_scholar.py")
    parser.add_argument("--name", default=None, help="display name override")
    parser.add_argument("--profile-id", default=None, help="NeuroDaily profile id")
    parser.add_argument("--journals-limit", type=int, default=20)
    parser.add_argument("--mode", choices=("interests", "author"), default="interests")
    parser.add_argument("--domain", default=None,
                        help="domain preset override (see references/domains.json)")
    parser.add_argument("--domains-file", default=None,
                        help="alternate domain catalog JSON (overrides references/domains.json)")
    parser.add_argument("--merge", default=None, metavar="PROFILE",
                        help="refresh this existing profile, preserving curated fields")
    parser.add_argument("--exclude", action="append", default=[],
                        help="term to append as AND NOT (repeatable)")
    parser.add_argument("--query", default=None, help="explicit search query override")
    parser.add_argument("--no-field-journals", action="store_true",
                        help="do not add the curated field-leading journal catalog")
    parser.add_argument("--scholar", action="append", default=[],
                        help="track a named scholar (repeatable)")
    parser.add_argument("--author-mode", choices=("track", "intersect"), default="intersect")
    parser.add_argument("--draft", metavar="JSON", help="reviewed interview choices")
    parser.add_argument("--out", default="neurodaily-profile.json")
    args = parser.parse_args()
    try:
        evidence = load(args.evidence)
        if not isinstance(evidence, dict):
            raise ValueError("evidence must be a JSON object")
        for warning in evidence.get("warnings") or []:
            print(f"warning: {warning}", file=sys.stderr)
        draft = (ScholarDraft.model_validate(load(args.draft)).model_dump(
            exclude_none=True, exclude_unset=True
        ) if args.draft else {})
        catalog_data = catalog.load(args.domains_file)
        domain = draft.get("domain", args.domain)
        mode = draft.get("mode", args.mode)
        query = draft.get("query", args.query)
        exclude = draft.get("exclude", args.exclude)
        profile = build(evidence, draft.get("name", args.name),
                        draft.get("profile_id", args.profile_id), args.journals_limit,
                        mode=mode, domain=domain, exclude=exclude,
                        query_override=query, interests=draft.get("interests"),
                        include_field_journals=not args.no_field_journals,
                        scholars=draft.get("scholars", args.scholar),
                        author_mode=draft.get("author_mode", args.author_mode),
                        catalog_data=catalog_data)
        if args.merge:
            rebuild_search = query is not None or "interests" in draft or "mode" in draft
            profile = merge_profile(profile, load(args.merge), keep_query=not rebuild_search,
                                    extra_exclude=exclude, journals_limit=args.journals_limit)
        apply_draft(profile, draft)
        validate_profile_output(profile)
        Path(args.out).write_text(json.dumps(profile, ensure_ascii=False, indent=2) + "\n",
                                  encoding="utf-8")
    except (ValueError, OSError, ProfileError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    config = profile["config"]
    print(f"{config['profile']}: {len(config['disciplines'])} disciplines, "
          f"{len(config['global_keywords'])} keywords, {len(config['journals'])} journals -> {args.out}")
    print("disciplines:", ", ".join(row["name"] for row in config["disciplines"]))
    print("domain:", _detect_domain(evidence, domain, catalog_data["domains"]),
          "| query:", config["search"]["query"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
