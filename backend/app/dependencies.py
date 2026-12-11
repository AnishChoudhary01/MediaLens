"""Application lifetime owns configuration; source HTTP sessions belong to individual jobs."""

from dataclasses import dataclass
from typing import Callable

from fastapi import Request

from backend.app.errors import APIProblem
from backend.app.profiles import ProfileRegistry
from backend.app.settings import APISettings
from src.reactions.settings import SourceSettings
from src.sentiment_analysis import SentimentAnalyzer
from backend.app.collections import CollectionStore


@dataclass
class Runtime:
    settings: APISettings
    registry: ProfileRegistry | None
    source_settings: SourceSettings | None
    news_fetcher: Callable
    reaction_factory: Callable
    collections: CollectionStore
    sentiment: SentimentAnalyzer

    def require_registry(self):
        if self.registry is None:
            raise APIProblem(
                503, "profile_registry_unavailable", "Reviewed event configuration is unavailable."
            )
        return self.registry

    def require_sources(self):
        if self.source_settings is None:
            raise APIProblem(503, "configuration_error", "Reaction source configuration is unavailable.")
        return self.source_settings


def get_runtime(request: Request):
    return request.app.state.runtime
