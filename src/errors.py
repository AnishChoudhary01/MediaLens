"""Presentation-independent errors with stable codes for future API adapters."""


class MediaLensError(Exception):
    code = "medialens_error"


class ValidationError(MediaLensError, ValueError):
    code = "invalid_input"


class ConfigurationError(MediaLensError):
    code = "configuration_error"


class ModelError(MediaLensError):
    code = "model_unavailable"


class CollectionError(MediaLensError):
    code = "upstream_unavailable"


class CredentialError(CollectionError):
    code = "credentials_unavailable"


class RateLimitError(CollectionError):
    code = "upstream_rate_limited"
