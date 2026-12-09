# NeuroDaily Scholar Profile v1.6.0

A reusable Agent Skill that turns **one scholar, lab, or research team's**
public publication record into a validated, portable
[NeuroDaily](https://github.com/Koalalive/neurodaily) research profile.

It answers: **what is this researcher or team likely to care about?** It is not a
topic/field-profile builder. Use `neurodaily-topic-profile` for "drug delivery" or
another broad subject without a named team.

It collects evidence from ORCID, OpenAlex and PubMed, infers disciplines,
keywords and journals, writes a single `neurodaily.profile` JSON, and validates it
before a human imports it.

## Install as a skill

Copy this repository into your Agent Skills directory:

```bash
git clone https://github.com/Koalalive/neurodaily-scholar-profile.git \
  ~/.claude/skills/neurodaily-scholar-profile
```

Or install with a skills CLI if your environment supports GitHub skill sources.

The skill is defined by [`SKILL.md`](SKILL.md). It uses Python 3.10+ and Pydantic v2 for editable interview drafts. Start with the [source discovery playbook](references/source-discovery.md)
for ORCID, OpenAlex, Crossref, PubMed, preprints, trials, grants, patents and
data/software sources.

## Use

Install the skill's Python dependency from the checkout:

```bash
python -m pip install -r requirements.txt
```

The agent reviews a draft with you across multiple turns and saves one validated NeuroDaily JSON after your revisions. See the [source coverage guide](references/source-coverage.md) for the full list of editable sources.

Ask the agent:

> Create a NeuroDaily profile for Jane Doe, ORCID 0000-0002-1825-0097.

The skill first collects evidence. After you review the interests and source coverage, it saves your choices to `scholar-draft.json` and runs the builder.

```bash
python scripts/collect_scholar.py \
  --name "Jane Doe" \
  --orcid 0000-0002-1825-0097 \
  --out evidence.json

python scripts/build_profile.py evidence.json \
  --draft scholar-draft.json \
  --out neurodaily-profile.json

python scripts/validate.py neurodaily-profile.json
```

Then import it into NeuroDaily:

```bash
neurodaily profile validate neurodaily-profile.json
neurodaily profile import neurodaily-profile.json --name jane-doe
neurodaily profile doctor jane-doe
```

## Supported domains and options

`--domain` auto-detects or accepts `forestry`, `neuroscience`, `oncology`,
`psychiatry`, or `general`. Forestry profiles use PubMed + forestry journal RSS
and disable arXiv/bioRxiv/trials/policy by default; neuroscience profiles enable
the full stack.

`--mode author` creates an author-tracking query instead of an interest query.
`--exclude` adds an `AND NOT (...)` cleanup clause. `--query` supplies an explicit
query. `--scholar "Nolan Williams"` adds a tracked author; use
`--author-mode track` or `intersect`. `--no-field-journals` disables the field catalog; `--journals-limit`
defaults to 20. Use repeated `--author-id` to merge split OpenAlex records after identity
confirmation.

### Custom domains

Domains and journals are data in [`references/domains.json`](references/domains.json),
so you can add a field without editing Python. Pass `--domains-file PATH` to load
an alternate catalog.

```bash
python scripts/build_profile.py evidence.json --domain materials \
  --domains-file my-domains.json --out materials.json
```

### Refresh an existing profile

`--merge` re-infers disciplines and keywords but keeps what a human curated:
seeded journals, an edited query, per-source toggles, windows, tracked authors,
and policy feeds.

```bash
python scripts/build_profile.py new-evidence.json --merge existing-profile.json --out updated.json
```

## What the profile contains

- `disciplines[]` inferred from repeated concepts (max 4)
- `global_keywords`
- top journals from the scholar's works **plus** a curated field-leading catalog
  (author journals get reserved slots)
- a conservative `search` block with optional `authors[]` / `author_mode`
  (`intersect` or `track`)
- default sources and retrieval windows, including `conferences` and
  `google_news_zh` (the Chinese Google News discovery source)
- domain policy/news RSS feeds when available; psychiatry also enables FDA
  drug/device sources for the industry section
- no SMTP/API keys or local delivery settings

See [`examples/`](examples/) for evidence and generated profile samples.

## Case study

[`examples/nolan-williams/`](examples/nolan-williams/) contains a tested profile for
Nolan Williams (Stanford University), built from ORCID
`0000-0003-4368-3203` and OpenAlex `A5074022923`. It validates and imports into
NeuroDaily; see [`TEST_REPORT.md`](examples/nolan-williams/TEST_REPORT.md) for
commands and the psychiatry/neuromodulation domain fit.

## Why industry / policy / news can be empty

`industry`, `policy` and news are **render buckets**, not standalone sources.
They fill only when the matching source produces items:

- `industry`: `fda_drugs`, `fda_devices`, and `funding` items
- `policy` / news: `policy` RSS feeds, `gdelt`, or `nih_brain`

A profile with `sources.policy.enabled = true` but `policy_feeds = []` will produce
no policy/news section. The same applies when FDA sources are absent. The profile
builder now emits psychiatry feeds and enables FDA sources; verify feeds before
importing.

## Strict validation

```bash
python scripts/validate.py neurodaily-profile.json
```

A file can be valid JSON and still be an invalid NeuroDaily config. The validator
checks the wrapper, disciplines, search enums, source options, URL syntax, feed
kinds, windows, journals, private fields, and JSON syntax (with line/column),
instead of surfacing a generic "config is invalid" error.

To check against the real app (authoritative schema, import/export, and query
compiler) when NeuroDaily is installed or checked out:

```bash
NEURODAILY_PATH=/path/to/neurodaily python scripts/conformance.py neurodaily-profile.json
```

It skips with exit 0 when NeuroDaily is not importable, so it is safe in CI.

## Field-leading journals

The field catalog is editorial, not an official JCR/CAS ranking. It prevents a
profile from being limited to the scholar's own venues while still reserving slots
for those venues. See [`references/top-journals.md`](references/top-journals.md).

## Evidence and disambiguation

- ORCID is the strongest identity anchor. Use `--author-id` only when records are
  confirmed to be the same person.
- Without ORCID, OpenAlex author candidates are recorded; pass an affiliation
  when names are ambiguous.
- PubMed is only a fallback when ORCID/OpenAlex return no works.
- The output is a **draft**. A researcher should review inferred interests and
  journals before relying on it.

## Rules

- No fabricated publications, journals, metrics or MeSH terms.
- No private or sensitive personal data.
- No JCR/CAS metrics unless the user supplies an official source.
- Validation must pass before presenting the profile.

## Development

```bash
python3 -m unittest discover -s tests -v
python3 scripts/validate_profile.py examples/neurodaily-profile.example.json
```

## License

Apache License 2.0. See [LICENSE](LICENSE) and [NOTICE](NOTICE).
