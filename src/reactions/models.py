"""JSON-friendly, versioned contracts. No frontend, web framework or sentiment model."""

from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from typing import Protocol
from urllib.parse import urlsplit

from src.errors import ValidationError

RULES_VERSION = "event-quality-v2"


def now_iso():
    return datetime.now(timezone.utc).isoformat()


@dataclass(frozen=True)
class TermGroup:
    name: str
    aliases: tuple[str, ...]

    def __post_init__(self):
        if (
            not isinstance(self.name, str)
            or not self.name.strip()
            or not isinstance(self.aliases, tuple)
            or not 1 <= len(self.aliases) <= 30
        ):
            raise ValidationError("A term group needs a name and 1–30 aliases.")
        if any(
            not isinstance(term, str)
            or not term.strip()
            or len(term) > 160
            or not any(c.isalnum() for c in term)
            for term in self.aliases
        ):
            raise ValidationError("Aliases must contain meaningful text, at most 160 characters.")


@dataclass(frozen=True)
class EventProfile:
    id: str
    title: str
    url: str
    entity_groups: tuple[TermGroup, ...]
    event_groups: tuple[TermGroup, ...]
    queries: tuple[str, ...]
    minimum_entities: int = 1
    excluded_topics: tuple[str, ...] = ()
    version: str = "1"
    context_terms: tuple[str, ...] = ()

    def __post_init__(self):
        if (
            not isinstance(self.id, str)
            or not self.id.strip()
            or len(self.id) > 100
            or not isinstance(self.title, str)
            or not self.title.strip()
            or len(self.title) > 10000
        ):
            raise ValidationError("An event needs a nonempty ID and headline (at most 10000 characters).")
        if (
            not isinstance(self.entity_groups, tuple)
            or not self.entity_groups
            or len(self.entity_groups) > 10
            or not isinstance(self.event_groups, tuple)
            or not self.event_groups
            or len(self.event_groups) > 10
        ):
            raise ValidationError(
                "Supply reviewed entity and event groups; a headline alone is insufficient for precise event matching."
            )
        for groups in [self.entity_groups, self.event_groups]:
            if any(not isinstance(group, TermGroup) for group in groups) or len(
                {group.name for group in groups}
            ) != len(groups):
                raise ValidationError("Term groups must be typed and have distinct names.")
        if type(self.minimum_entities) is not int or not 1 <= self.minimum_entities <= len(
            self.entity_groups
        ):
            raise ValidationError("minimum_entities must be within the available entity groups.")
        if (
            not isinstance(self.queries, tuple)
            or not 1 <= len(self.queries) <= 3
            or any(not isinstance(q, str) or not q.strip() or len(q) > 200 for q in self.queries)
        ):
            raise ValidationError("Supply 1–3 bounded event-specific queries.")
        if not isinstance(self.excluded_topics, tuple) or any(
            not isinstance(x, str) or not x.strip() for x in self.excluded_topics
        ):
            raise ValidationError("Excluded topics must be a tuple of meaningful phrases.")
        if not isinstance(self.context_terms, tuple) or any(
            not isinstance(term, str) or not term.strip() for term in self.context_terms
        ):
            raise ValidationError("Context terms must be a tuple of meaningful phrases.")
        if not isinstance(self.url, str) or not isinstance(self.version, str) or not self.version.strip():
            raise ValidationError("Event URL and profile version must be strings.")
        if self.url:
            try:
                parts = urlsplit(self.url)
                if (
                    parts.scheme not in {"https", "http"}
                    or not parts.hostname
                    or parts.username
                    or parts.password
                ):
                    raise ValueError
            except (ValueError, TypeError) as error:
                raise ValidationError(
                    "Event URL must be an HTTP(S) article URL without credentials."
                ) from error

    @classmethod
    def from_dict(cls, value):
        try:
            if not isinstance(value, dict) or any(
                not isinstance(value.get(key), list) for key in ["entity_groups", "event_groups", "queries"]
            ):
                raise ValidationError("Event profile groups and queries must be JSON arrays.")
            if any(
                not isinstance(group, dict) or not isinstance(group.get("aliases"), list)
                for key in ["entity_groups", "event_groups"]
                for group in value[key]
            ):
                raise ValidationError("Each term group requires a JSON aliases array.")
            return cls(
                id=value["id"],
                title=value["title"],
                url=value.get("url", ""),
                entity_groups=tuple(
                    TermGroup(g["name"], tuple(g["aliases"])) for g in value["entity_groups"]
                ),
                event_groups=tuple(TermGroup(g["name"], tuple(g["aliases"])) for g in value["event_groups"]),
                queries=tuple(value["queries"]),
                minimum_entities=value.get("minimum_entities", 1),
                excluded_topics=tuple(value.get("excluded_topics", [])),
                version=value.get("version", "1"),
                context_terms=tuple(value.get("context_terms", [])),
            )
        except (KeyError, TypeError, AttributeError) as error:
            raise ValidationError("Invalid event-profile structure.") from error

    def to_dict(self):
        return asdict(self)

    def collector_input(self):
        return {
            "id": self.id,
            "title": self.title,
            "link": self.url,
            "queries": list(self.queries),
            "profile": self,
        }


@dataclass
class SourceRecord:
    platform: str
    reaction_id: str
    headline_id: str
    original_text: str
    created_at: str | None
    likes: int | None
    source_url: str
    context_url: str = ""
    context_title: str = ""
    channel_name: str = ""
    replies: int | None = None
    reposts: int | None = None
    quotes: int | None = None
    query: str = ""
    collected_at: str = field(default_factory=now_iso)
    context_origin: str = "unverified"
    embedded_titles: list[str] = field(default_factory=list)
    quoted_text: str = ""
    external_urls: list[str] = field(default_factory=list)
    record_kind: str = "post"
    declared_languages: list[str] = field(default_factory=list)
    # Kept for compatibility with the independent POC; not sentiment annotations.
    language_label: str = ""
    language_evidence: dict = field(default_factory=dict)
    relevance: dict = field(default_factory=dict)
    flags: list[str] = field(default_factory=list)


@dataclass
class SourceResult:
    platform: str
    status: str
    returned_count: int | None
    metadata: dict = field(default_factory=dict)


@dataclass
class CollectionBatch:
    event: dict
    status: str
    records: list[dict]
    sources: list[SourceResult]
    counts: dict
    requests: list[dict]
    schema_version: str = "2.0"
    rules_version: str = RULES_VERSION
    generated_at: str = field(default_factory=now_iso)

    @property
    def reaction_candidates(self):
        return [row for row in self.records if row["quality"]["eligible_reaction"]]

    def to_dict(self):
        return asdict(self)


class SourceAdapter(Protocol):
    def collect(self, headline: dict) -> tuple[list[SourceRecord], dict]: ...
