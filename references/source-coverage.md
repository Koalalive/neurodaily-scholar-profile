# Plan retrieval coverage for any field

Group the source recommendations so the user can review them a few at a time.
Ask for each group's relevant languages, geography, time horizon and source
preferences when those decisions change the results. For every built-in below,
record enabled or disabled and the reason. Keep uncertainty and gaps in the
conversation, outside the exported profile.

## NeuroDaily sources

| Area | Source IDs | What to configure or verify |
|---|---|---|
| Journals | `journal` | Verified publisher RSS in `journals[].rss`. Include journals across the field and relevant languages. A journal with only a homepage belongs to the preference list, with no direct RSS retrieval. |
| Literature databases | `pubmed`, `europe_pmc`, `openalex` | PubMed/Europe PMC for relevant life sciences and health coverage. OpenAlex provides interdisciplinary discovery. Verify database syntax when specifying native `sources.europe_pmc.query` or `sources.openalex.query`. |
| Preprints | `arxiv`, `biorxiv` | Set actual arXiv categories where applicable. `biorxiv` covers both bioRxiv and medRxiv, using supported subject categories. Add verified feeds for other field repositories when needed. |
| Trials | `trials` | ClinicalTrials.gov. Review `search.rules.trial` and optionally `sources.trials.query` for the native server query. Review daily and manual trial windows independently. |
| Conferences | `conferences` | A curated calendar. Use its `query` to select a supported calendar grouping. Verify society and conference feeds for coverage beyond the calendar. |
| Regulation | `fda_drugs`, `fda_devices` | US FDA Drugs@FDA and 510(k) coverage. Add public feeds for other regulators or countries. |
| Policy and news | `policy`, `google_news_zh`, `gdelt`, `nih_brain` | Provide verified `policy_feeds` and classify mixed feeds with `sources.policy.feed_kinds`. Use `sources.google_news_zh.query` for the user's own Chinese terms. GDELT accepts a native query and NIH uses keyword filtering. Scope local filtering with `search.rules.news` and `search.rules.policy` where relevant. |
| Metadata | `crossref` | Opt-in DOI enrichment after retrieval, with an optional request budget. It contributes metadata to existing results. |

The catalog covers the app's built-in retrieval adapters and Crossref enrichment.
Some app versions omit adapters from `config describe` or flag Crossref in
`profile doctor`. Use the installed app's format validation to check
compatibility and verify adapter availability separately.

For each enabled retrieval source, review `lookback_days` where the adapter
supports it and `max_results`. A value of `0` leaves the local item cap open.
Adapter pagination, provider limits and the report's `windows` also affect
coverage. Review paper, trial, news, funding and other report windows together
with per-source windows. Choose `journal_mode: "prefer"` or `"any"` for broad
recall. Use `"only"` when the user explicitly wants a journal whitelist.

## Sources specific to the field

Check for institutional repositories, society publications and events, official
agency feeds, trade and policy outlets, working papers, patents, grants,
datasets and software releases. Consider non-English catalogs, local sources
and jurisdiction-specific publications. Add a source only when you can verify a
public RSS or JSON endpoint and its payload. Record a gap when a desired source
offers only a search page, requires credentials, or has no compatible endpoint.

- RSS. Give it a unique key and set `type: "rss"`, `url`, and the applicable
  `kind`. Add `filter_keywords` if the feed is broader than the search.
- JSON API. Give it a unique key and use `type: "json_api"`, `url`, `kind`,
  `items_path` for the result array and `map` from NeuroDaily fields to
  response fields. Verify the title, link, dates and any chosen metadata
  against a real sample.
- Portable kinds are `paper`, `drug`, `device`, `trial`, `news`,
  `policy`, `conference` and `funding`. Label datasets, code or patents
  according to the closest supported report section and explain the mapping.
- Keep API keys and authenticated URLs out of the export. Use `query` for
  the Google News query as a string, because custom `queries` arrays and
  local-only source tuning keys are discarded on profile import.

## Review recall

Confirm topic synonyms, acronym expansions, alternate spellings, multilingual
terms and verified controlled vocabulary. Ask for known relevant examples such
as a paper, venue, feed item or trial and look for coverage gaps across sources.
Use exclusions and author intersections only when the user accepts the resulting
loss of recall. When live retrieval is available, spot-check representative
results and disclose empty or unavailable adapters. Structural validation alone
does not measure retrieval coverage.
