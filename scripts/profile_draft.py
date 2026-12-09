"""Types for editable interview drafts."""

from __future__ import annotations

from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, ConfigDict, Field

from validate import MAX_AUTHORS, MAX_QUERY_CHARS, validate_document


def nonblank(value: str) -> str:
    if not value.strip():
        raise ValueError("must not be blank")
    return value.strip()


Nonblank = Annotated[str, AfterValidator(nonblank)]
AuthorMode = Literal["intersect", "track"]
Authors = Annotated[list[Nonblank], Field(max_length=MAX_AUTHORS)]
Query = Annotated[Nonblank, Field(max_length=MAX_QUERY_CHARS)]
JournalMode = Literal["any", "only", "prefer"]
WindowValue = Annotated[int | float, Field(ge=1)]


class DraftModel(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid", hide_input_in_errors=True,
                              allow_inf_nan=False)


class JournalDraft(DraftModel):
    # Preserve the app's additional journal metadata.
    model_config = ConfigDict(extra="allow")
    name: Nonblank
    url: str | None = None
    rss: str | None = None
    category: str | None = None
    aliases: list[str] | None = None
    issns: list[str] | None = None


class SourceDraft(DraftModel):
    enabled: bool | None = None
    max_results: int | None = Field(default=None, ge=0, le=1_000_000)
    lookback_days: int | None = Field(default=None, ge=1, le=365)
    type: Literal["rss", "json_api", "json"] | None = None
    url: Nonblank | None = None
    kind: Literal["paper", "drug", "device", "trial", "news", "policy",
                  "conference", "funding"] | None = None
    items_path: str | None = None
    map: dict[str, str] | None = None
    filter_keywords: list[Nonblank] | None = None
    query: str | None = Field(default=None, max_length=MAX_QUERY_CHARS)
    feed_kinds: dict[Nonblank, Literal["paper", "news", "policy", "funding",
                                     "conference"]] | None = None


class ProfilePreferences(DraftModel):
    exclude: list[Nonblank] | None = None
    query: Query | None = None
    scholars: Authors | None = None
    author_mode: AuthorMode | None = None
    sources: dict[Nonblank, SourceDraft] | None = None
    windows: dict[str, WindowValue] | None = None
    journals: Annotated[list[Nonblank | JournalDraft], Field(max_length=100)] | None = None
    journal_mode: JournalMode | None = None
    policy_feeds: list[Nonblank] | None = None
    sets: dict[str, Query] | None = None
    rules: dict[Literal["news", "policy", "trial"], Query] | None = None


class DisciplineDraft(DraftModel):
    name: Nonblank
    enabled: bool | None = None
    keywords: list[Nonblank] | None = None
    mesh_terms: list[Nonblank] | None = None
    arxiv_cats: list[Nonblank] | None = None
    bio_cats: list[Nonblank] | None = None


class ScholarDraft(ProfilePreferences):
    name: Nonblank | None = None
    profile_id: Nonblank | None = None
    domain: Nonblank | None = None
    mode: Literal["interests", "author"] | None = None
    interests: Annotated[list[Nonblank], Field(min_length=1)] | None = None
    disciplines: Annotated[list[DisciplineDraft], Field(min_length=1)] | None = None


# Match the NeuroDaily fetch registry and opt-in defaults. Crossref is handled
# after retrieval and need only be emitted when explicitly configured.
BUILTIN = (
    "journal", "pubmed", "arxiv", "biorxiv", "europe_pmc", "openalex",
    "trials", "conferences", "fda_drugs", "fda_devices",
    "policy", "google_news_zh", "gdelt", "nih_brain",
)
OPT_IN = {"europe_pmc", "openalex", "gdelt", "nih_brain", "crossref"}


def complete_sources(sources: dict) -> dict:
    result = {key: {"enabled": key not in OPT_IN, **sources.get(key, {})}
              for key in BUILTIN}
    for key, options in sources.items():
        if key not in result:
            result[key] = {"enabled": key not in OPT_IN, **options}
    return result


def draft_journals(rows: list) -> list[dict]:
    return [{"name": row} if isinstance(row, str) else row for row in rows]


def validate_profile_output(document: dict) -> None:
    errors, _ = validate_document(document)
    config = document["config"]
    search = config["search"]
    if search.get("journal_mode") in {"prefer", "only"} and not search.get("journals"):
        errors.append("config.search.journals must include a journal for prefer/only mode")
    for name, options in config.get("sources", {}).items():
        if name not in BUILTIN and name != "crossref" and not options.get("type"):
            errors.append(f"config.sources.{name}.type is required for a custom RSS or JSON API source")
    if errors:
        raise ValueError("\n".join(errors))
