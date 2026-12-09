---
name: neurodaily-scholar-profile
description: Work with a user over multiple turns to design a NeuroDaily retrieval profile for a scholar, lab or team in any field. Verify identity and publication evidence, refine interests and coverage with the user, and export one validated portable neurodaily.profile JSON.
metadata:
  version: 1.6.0
---

# NeuroDaily Scholar Profile

Create a portable NeuroDaily profile from a scholar's published record and the user's reviewed retrieval preferences.

## Scope: one scholar, lab, or research team

This skill models **a person / lab / team**: "what is this researcher or team likely
to care about?" It is not a topic-discovery skill and must not be used to build a
general field profile such as "drug delivery" or "oncology" without a named team.

- Use this skill for a PI, young investigator, lab, or research group.
- Use `neurodaily-topic-profile` for a **topic/field** profile.
- A team profile may combine multiple people's public records, but the output still
  represents that team's interests, not the whole field.

## When to use

Use this skill when the user asks to:

- create a NeuroDaily profile/config for a researcher or lab PI
- turn someone's publication list into a research-interest profile
- import a scholar into NeuroDaily
- refresh an existing profile after new publications

Do **not** use it to infer sensitive personal facts, private grants, or unpublished work.

## Inputs

Minimum: a scholar name. Prefer one of:

- ORCID iD (best disambiguation)
- affiliation
- OpenAlex author ID (or several IDs when a scholar has split records)
- PubMed author name
- Google Scholar profile URL (fetch manually; this skill does not scrape Scholar)

If the name is ambiguous and no ORCID/affiliation is supplied, ask one short clarifying question before generating a profile.

## Source discovery map

Look beyond one database. Use the identity layer first, then works, then field
context:

| Direction | Examples | Why |
|---|---|---|
| Identity | ORCID, OpenAlex, Crossref, Semantic Scholar author IDs | disambiguation |
| Biomedical papers | PubMed, Europe PMC, publisher pages | DOI/PMID, MeSH, affiliations |
| Preprints | bioRxiv, medRxiv, arXiv, SSRN, Research Square | current work |
| Clinical / regulatory | ClinicalTrials.gov, WHO ICTRP, FDA, EMA | trials and approvals |
| Funding | NIH RePORTER, CORDIS, UKRI, NSFC, institutional pages | grants and lab focus |
| IP / translation | USPTO, EPO/Espacenet, Google Patents | patents and technology transfer |
| Data / software | Zenodo, Figshare, Dryad, GEO, OpenNeuro, GitHub | data/software outputs |
| Human context | institutional profile, lab site, CV, Google Scholar | current role and missed papers |

Full query examples and fallback rules:
[`references/source-discovery.md`](references/source-discovery.md).

Never merge author records on name alone. Anchor with ORCID, DOI/PMID,
affiliation and coauthors; record every source URL and identifier.

## Workflow

Use one focused question per turn. Keep `evidence.json` for attributed public records and `scholar-draft.json` for the user's evolving retrieval choices. Reuse both files when the user revises a choice.

### 1. Collect public evidence

```bash
python scripts/collect_scholar.py \
  --name "Scholar Name" \
  --orcid 0000-0000-0000-0000 \
  --affiliation "University" \
  --author-id A1234567890 \
  --author-id A0987654321 \
  --out evidence.json
```

The script queries ORCID public API, OpenAlex, and falls back to PubMed. If the collector misses field-specific publications,
verify public bibliographies, institutional records or repositories and add
attributed works using [the evidence example](examples/scholar-evidence.example.json).
Repeat
`--author-id` to merge split OpenAlex records **only after confirming they are the
same person**. It writes works, journals, concepts, and source URLs. Never invent a
publication.

Review the evidence:

- top 10 works and journals
- top concepts/keywords
- any `warnings` or ambiguous author candidates

### 2. Review interests and sources with the user

Show the disambiguated identity, several evidence-backed themes and unresolved
gaps. Ask whether to follow the scholar's own publications, work on their
research themes, or both. Ask which inferred interests should count in the
search and which topics or publications are outside scope. Keep confirmed
interests separate from the underlying evidence.

Review [the source coverage guide](references/source-coverage.md), including
interdisciplinary databases, specialized repositories, regional sources and
verified RSS or JSON endpoints. The scholar's discipline can be any field.
Use domain presets as suggestions and let the user select actual sources,
journals, controlled vocabulary and windows.

Install the Pydantic dependency once with `python -m pip install -r requirements.txt`.
Store reviewed choices in `scholar-draft.json`, for example:

```json
{
  "domain": "general",
  "mode": "interests",
  "interests": ["housing affordability", "urban planning"],
  "journal_mode": "prefer",
  "sources": {
    "openalex": {"enabled": true, "max_results": 0, "lookback_days": 14},
    "pubmed": {"enabled": false},
    "arxiv": {"enabled": false},
    "biorxiv": {"enabled": false},
    "google_news_zh": {"enabled": true, "query": "住房可负担性 OR 城市规划"}
  },
  "windows": {"daily_paper_hours": 72, "manual_paper_hours": 336}
}
```

Record the outcome for each source, even though the example shows a subset.
Use `scholars` and `author_mode` to add author coverage to an interest search
or restrict it to those authors. Other editable fields include `name`,
`profile_id`, `exclude`, `query`, `sets`, `rules` (news/policy/trial),
`journals`, `policy_feeds` and `disciplines`. A `disciplines` override is
a complete list and can carry verified MeSH terms, arXiv categories and
bioRxiv/medRxiv categories. Include `keywords` where applicable.

### 3. Build a preview and iterate

Run the builder with `--draft`; it validates the conversation choices with
Pydantic. Show the search, enabled and disabled sources, journal handling,
windows and gaps. Update the draft and regenerate until the user is ready
to export.

```bash
python scripts/build_profile.py evidence.json --draft scholar-draft.json --out preview.json
```

The existing command-line options also work for scripted builds:


```bash
python scripts/build_profile.py evidence.json \
  --name "Scholar Name" \
  --domain psychiatry \
  --mode interests \
  --exclude pediatric --exclude anticancer \
  --scholar "Nolan Williams" --author-mode track \
  --out neurodaily-profile.json
```

- `--mode interests` (default) builds a topic query from inferred interests.
- `--mode author` builds an author-tracking query (`AU="Name"`).
- `--domain` overrides auto-detection. Built-in presets: `forestry`,
  `neuroscience`, `oncology`, `psychiatry`, `general`; any domain defined in the
  catalog is accepted.
- `--domains-file PATH` loads an alternate catalog instead of
  [`references/domains.json`](references/domains.json).
- `--merge PROFILE` refreshes an existing profile in place: disciplines and
  keywords are re-inferred, while curated journals, edited query, per-source
  toggles, windows, tracked authors, and policy feeds are preserved.
- `--exclude` adds an `AND NOT (...)` cleanup clause.
- `--query` supplies an explicit query and overrides generated queries.
- `--no-field-journals` disables the curated field-leading catalog (author-only view).
- `--journals-limit` defaults to 20.
- `--scholar "Name"` adds an author to `search.authors` (repeatable).
- `--author-mode track` tracks all new works by the author; `intersect` keeps only
  works matching the topic query.

This emits the NeuroDaily single-JSON format:

```json
{"format": "neurodaily.profile", "version": 1, "config": { ... }}
```

The profile includes:

- `disciplines[]` inferred from repeated concepts
- `global_keywords`
- top journals from **both** the scholar's record and a curated field-leading
  catalog (with RSS for known environment/forestry journals); at least 25% of
  slots are reserved for the scholar's own journals
- a domain-aware `search` block, including optional `authors` and `author_mode`
- source presets: forestry disables arXiv/bioRxiv/trials/policy; neuroscience
  enables the full stack. Psychiatry enables FDA drug/device sources for the
  industry bucket.
- `policy_feeds` for psychiatry/neuroscience; enabling policy without feeds
  produces no policy/news section
- default windows

## Supported domains

| Domain | Source preset | Query style |
|---|---|---|
| `forestry` | journal + PubMed; arXiv/bioRxiv/trials/policy off | Loess / soil erosion / vegetation restoration / afforestation / forest hydrology |
| `neuroscience` | journal + PubMed + arXiv + bioRxiv + trials + policy | inferred concepts |
| `oncology` | journal + PubMed + bioRxiv + trials + policy | inferred concepts |
| `psychiatry` | journal + PubMed + bioRxiv + trials + policy + FDA drug/device | depression / PTSD / TMS / neuromodulation |
| `general` | journal + PubMed + arXiv + bioRxiv | inferred concepts |

Domain detection scores word-boundary concept hits (so `plant` does not match
`implant`, and `neuro` does not match `neuromodulation`) and falls back to
`general`; verify the chosen domain before import. The field catalog is an editorial starting point, **not** an official
JCR/CAS ranking. See [`references/top-journals.md`](references/top-journals.md).

## Custom domains

Domains, source presets, domain queries, policy feeds, field hints, and the
journal catalog are data, not code. To support another field, add a domain block
to [`references/domains.json`](references/domains.json) (or point
`--domains-file` at your own copy):

```json
"materials": {
  "needles": ["polymer", "catalysis", "crystal"],
  "sources": {"journal": {"enabled": true}, "pubmed": {"enabled": true}},
  "journals": [{"name": "Advanced Materials", "url": "", "rss": "", "category": "materials"}]
}
```

`query` and `policy_feeds` are optional per domain. General journals are shared
by every domain.

## Case study

[`examples/nolan-williams/`](examples/nolan-williams/) is a real public-metadata
case study: Nolan Williams (Stanford University, ORCID `0000-0003-4368-3203`).
The generated psychiatry/neuromodulation profile validates in NeuroDaily.

## Profile data structure

The output is a wrapper:

```json
{"format": "neurodaily.profile", "version": 1, "config": { ... }}
```

`config` contains `profile`, `disciplines`, `global_keywords`, `search`,
`sources`, `windows`, `policy_feeds`, and `journals`. See
[`references/profile-contract.md`](references/profile-contract.md) for every
field. No SMTP/API keys or recipient addresses are included.

Do not hand-edit in invented journals or metrics. If the evidence is thin, say so and keep fewer disciplines.

### 4. Validate and export

Rebuild to the final path and run the profile validator.

```bash
python scripts/build_profile.py evidence.json --draft scholar-draft.json --out neurodaily-profile.json
python scripts/validate.py neurodaily-profile.json
```

It reports exact JSON syntax errors and schema/type/enum/URL problems such as
`sources.policy.feed_kinds[...]` or `journals[2].url` instead of a generic
"invalid config". The current profile contract also adds `search.authors` and
`search.author_mode` (`intersect` / `track`), plus built-in `conferences` and
`google_news_zh` source presets. The older `validate_profile.py` remains available for
compatibility.

If NeuroDaily is installed, also run:

```bash
neurodaily profile validate neurodaily-profile.json
neurodaily profile import neurodaily-profile.json --name scholar-slug --dry-run
```

Fix every error before presenting the profile.

### 5. Deliver the reviewed file

Show:

- scholar identity and source URLs
- 3–6 inferred research interests
- top journals and why they were chosen
- uncertainty/warnings
- the output path
- import command:

```bash
neurodaily profile import neurodaily-profile.json --name scholar-slug
```

Never claim the profile is "the scholar's official interests". It is an **evidence-derived draft** that the researcher must review.

## Rules

- Use only public metadata.
- Cite the source of every inferred interest in the evidence summary.
- Do not fabricate publications, journal names, metrics, or MeSH terms.
- Keep the output free of API keys, email passwords, SMTP settings, and private notes.
- Prefer fewer, stronger interests over a long noisy list.
- If ORCID/OpenAlex disagree, keep both and flag the conflict.
- Merge multiple OpenAlex IDs only after an explicit identity check.
- Run NeuroDaily `profile validate` when available. Import only if the user requests it.
- A profile with no evidence must fail validation rather than silently producing generic keywords.
- Do not present the field-journal catalog as a formal JCR/CAS ranking.
- Always keep the scholar's own journals in the profile when slots allow.

## Files

- `scripts/collect_scholar.py` — ORCID/OpenAlex/PubMed evidence collector
- `scripts/profile_draft.py` — Pydantic model for the conversation draft
- `scripts/build_profile.py` — evidence → NeuroDaily profile (`--merge` refresh)
- `scripts/catalog.py` — loads `references/domains.json`
- `scripts/field_journals.py` — field-journal catalog (built from the JSON)
- `scripts/validate.py` — strict JSON/schema/config validation with field paths
- `scripts/validate_profile.py` — legacy structural validation
- `scripts/conformance.py` — validate against the real NeuroDaily app when importable
- `references/domains.json` — data-driven domains, sources, queries, feeds, journals
- `references/profile-contract.md` — NeuroDaily profile format and mapping rules
- `references/interest-inference.md` — how to infer disciplines/keywords
- `references/top-journals.md` — field-journal catalog and its limits
- `references/source-discovery.md` — broader public source discovery playbook
- `examples/` — sample evidence and output

## Suggested supporting skills

- `academic-search` for extra paper/citation lookup
- `orcid` / `pubmed` MCP tools when available
- `verification-before-completion` before declaring a profile ready
