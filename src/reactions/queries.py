"""Queries are reviewed event-profile inputs; do not silently broaden to celebrity-only search."""


def queries_for(headline):
    return list(headline["queries"])
