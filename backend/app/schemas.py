"""Strict client input and typed, lossless reaction-quality output."""

import re
from typing import Annotated, Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    JsonValue,
    StrictBool,
    StrictInt,
    field_validator,
    model_validator,
)

Platform = Literal["youtube", "bluesky"]
Category = Literal["india", "world", "business", "sports", "entertainment", "tech"]
EventID = Annotated[str, Field(pattern=r"^evt_[0-9a-f]{24}$")]
NonNegative = Annotated[StrictInt, Field(ge=0)]


class OutputModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class InputModel(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, validate_default=True)


class NewsQuery(BaseModel):
    model_config = ConfigDict(extra="forbid")
    category: Category = "india"
    limit: Annotated[int, Field(ge=1, le=100)] = 5

    @field_validator("limit", mode="before")
    @classmethod
    def count_is_decimal(cls, value):
        if isinstance(value, bool) or (
            isinstance(value, str) and not re.fullmatch(r"(?:[1-9][0-9]?|100)", value)
        ):
            raise ValueError("limit must be a decimal integer between 1 and 100")
        return value


class CollectionLimits(InputModel):
    days: Annotated[int, Field(ge=1, le=30)] = 7
    videos_per_event: Annotated[int, Field(ge=3, le=5)] = 5
    comments_per_video: Annotated[int, Field(ge=1, le=100)] = 100
    posts_per_event: Annotated[int, Field(ge=1, le=100)] = 100


class ReactionRequest(InputModel):
    event_id: EventID
    sources: Annotated[list[Platform], Field(min_length=1, max_length=2)] = Field(
        default_factory=lambda: ["youtube", "bluesky"]
    )
    limits: CollectionLimits = Field(default_factory=CollectionLimits)

    @field_validator("sources")
    @classmethod
    def unique_sources(cls, value):
        if len(set(value)) != len(value):
            raise ValueError("sources must not contain duplicates")
        return value


class Article(OutputModel):
    event_id: EventID
    title: str
    link: str
    profile_status: Literal["reviewed", "required", "unavailable"]
    profile_version: str | None = None


class NewsResponse(OutputModel):
    category: Category
    articles: list[Article]
    count: NonNegative


class CategoryResponse(OutputModel):
    categories: list[Category]


class EventSummary(OutputModel):
    event_id: EventID
    title: str
    link: str
    profile_key: str
    profile_version: str


class EventList(OutputModel):
    events: list[EventSummary]
    count: NonNegative


class Quality(OutputModel):
    rules_version: Literal["event-quality-v2"]
    event_relevance: Literal["event_match", "context_match", "related_entity", "off_topic", "uncertain"]
    content_type: Literal[
        "reaction_candidate",
        "news_relay",
        "mixed_news_and_reaction",
        "creator_feedback",
        "personal_request",
        "promotion",
        "repost",
        "uncertain",
    ]
    eligible_reaction: StrictBool
    needs_review: StrictBool
    event_evidence: dict[str, JsonValue]
    content_evidence: dict[str, JsonValue]
    reasons: list[str]
    classification_method: Literal["deterministic_rules_with_abstention_not_verified_intent"]

    @model_validator(mode="after")
    def eligibility_is_consistent(self):
        if self.eligible_reaction and (
            self.content_type != "reaction_candidate"
            or self.event_relevance not in {"event_match", "context_match"}
        ):
            raise ValueError("Invalid reaction eligibility")
        return self


class ReactionRecord(OutputModel):
    platform: Platform
    reaction_id: str
    headline_id: str
    original_text: str
    created_at: str | None
    likes: NonNegative | None
    source_url: str
    context_url: str
    context_title: str
    channel_name: str
    replies: NonNegative | None
    reposts: NonNegative | None
    quotes: NonNegative | None
    query: str
    collected_at: str
    context_origin: str
    embedded_titles: list[str]
    quoted_text: str
    external_urls: list[str]
    record_kind: str
    declared_languages: list[str]
    language_label: str
    language_evidence: dict[str, JsonValue]
    relevance: dict[str, JsonValue]
    flags: list[str]
    quality: Quality


class TermGroup(OutputModel):
    name: str
    aliases: list[str]


class EventProfileResponse(OutputModel):
    id: EventID
    title: str
    url: str
    entity_groups: list[TermGroup]
    event_groups: list[TermGroup]
    queries: list[str]
    minimum_entities: StrictInt
    excluded_topics: list[str]
    version: str
    context_terms: list[str]
    fingerprint: str


class SourceOutcome(OutputModel):
    platform: Platform
    status: str
    returned_count: NonNegative | None
    metadata: dict[str, JsonValue]


class Counts(OutputModel):
    returned: NonNegative | None
    observed_returned: NonNegative
    unique_nonempty: NonNegative
    eligible_reactions: NonNegative
    content_types: dict[str, NonNegative]
    event_relevance: dict[str, NonNegative]
    removed: dict[str, NonNegative]
    requested_sources_unavailable: NonNegative
    coverage_complete: StrictBool


class ReactionBatch(OutputModel):
    event: EventProfileResponse
    status: Literal["ok", "empty", "insufficient_reactions", "partial", "blocked", "failed"]
    records: list[ReactionRecord]
    sources: list[SourceOutcome]
    counts: Counts
    requests: list[dict[str, JsonValue]]
    schema_version: Literal["2.0"]
    rules_version: Literal["event-quality-v2"]
    generated_at: str

    @model_validator(mode="after")
    def counts_match_records(self):
        if self.counts.unique_nonempty != len(self.records) or self.counts.eligible_reactions != sum(
            record.quality.eligible_reaction for record in self.records
        ):
            raise ValueError("Collection counts do not match records")
        if any(record.headline_id != self.event.id for record in self.records):
            raise ValueError("Record event identity mismatch")
        return self


class ErrorDetail(OutputModel):
    location: list[str | int]
    code: str
    message: str


class ErrorBody(OutputModel):
    code: str
    message: str
    details: list[ErrorDetail]
    request_id: str | None


class ErrorResponse(OutputModel):
    error: ErrorBody


class Health(OutputModel):
    status: Literal["ok", "ready", "not_ready"]
    checks: dict[str, StrictBool] = Field(default_factory=dict)


class ReactionKey(InputModel):
    platform: Platform
    reaction_id: Annotated[str, Field(min_length=1, max_length=512)]


class AnalysisRequest(InputModel):
    collection_id: Annotated[str, Field(pattern=r"^[A-Za-z0-9_-]{32}$")]
    reviewed_reactions: Annotated[list[ReactionKey], Field(max_length=600)] = Field(default_factory=list)
    review_confirmed: StrictBool = False

    @model_validator(mode="after")
    def confirmed_selection(self):
        keys = [(item.platform, item.reaction_id) for item in self.reviewed_reactions]
        if len(set(keys)) != len(keys):
            raise ValueError("Duplicate review selection")
        if keys and not self.review_confirmed:
            raise ValueError("Confirm that the selected reactions and context have been reviewed")
        return self


class AnalysisOutcome(OutputModel):
    platform: Platform
    reaction_id: str
    status: Literal["analyzed", "skipped"]
    sentiment: Literal["Positive", "Negative"] | None
    reason: (
        Literal[
            "not_eligible",
            "not_reviewed",
            "invalid_or_non_english_text",
            "language_not_supported_or_uncertain",
        ]
        | None
    )
    reviewed: StrictBool
    reviewed_at: str | None
    english_validation: Literal["not_checked", "accepted", "rejected"]


class AnalysisCounts(OutputModel):
    total: NonNegative
    eligible: NonNegative
    reviewed: NonNegative
    analyzed: NonNegative
    skipped: NonNegative
    Positive: NonNegative
    Negative: NonNegative


class AnalysisResponse(OutputModel):
    collection_id: str
    status: Literal["ok", "insufficient_data"]
    model_id: Literal["sentiment-v1"]
    policy_version: Literal["reviewed-english-v1"]
    generated_at: str
    batch: ReactionBatch
    outcomes: list[AnalysisOutcome]
    counts: AnalysisCounts

    @model_validator(mode="after")
    def policy_and_counts(self):
        records = {(r.platform, r.reaction_id): r for r in self.batch.records}
        if len(self.outcomes) != len(records) or len(
            {(o.platform, o.reaction_id) for o in self.outcomes}
        ) != len(records):
            raise ValueError("Outcome identities must match collection records")
        for outcome in self.outcomes:
            record = records.get((outcome.platform, outcome.reaction_id))
            if record is None:
                raise ValueError("Outcome does not belong to collection")
            if outcome.status == "analyzed":
                if not (
                    record.quality.eligible_reaction
                    and outcome.reviewed
                    and outcome.reviewed_at
                    and outcome.english_validation == "accepted"
                    and outcome.sentiment is not None
                    and outcome.reason is None
                ):
                    raise ValueError("Prediction violated analysis policy")
            elif outcome.sentiment is not None or outcome.reason is None:
                raise ValueError("Skipped records must remain unlabeled")
        actual = {
            "total": len(records),
            "eligible": sum(r.quality.eligible_reaction for r in records.values()),
            "reviewed": sum(o.reviewed for o in self.outcomes),
            "analyzed": sum(o.status == "analyzed" for o in self.outcomes),
            "skipped": sum(o.status == "skipped" for o in self.outcomes),
            "Positive": sum(o.sentiment == "Positive" for o in self.outcomes),
            "Negative": sum(o.sentiment == "Negative" for o in self.outcomes),
        }
        if self.counts.model_dump() != actual or (self.status == "ok") != bool(actual["analyzed"]):
            raise ValueError("Analysis totals do not match outcomes")
        return self
