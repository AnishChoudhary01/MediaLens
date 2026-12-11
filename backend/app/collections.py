"""Bounded worker-local snapshots. Clients may select IDs, never replace collected text/flags."""

import json
import secrets
import time
from collections import OrderedDict
from threading import Lock

from backend.app.errors import APIProblem


class CollectionStore:
    def __init__(self, *, ttl=1800, max_entries=20, max_bytes=20_000_000, clock=time.monotonic):
        self.ttl, self.max_entries, self.max_bytes, self.clock = ttl, max_entries, max_bytes, clock
        self._entries = OrderedDict()
        self._lock = Lock()

    def _prune(self):
        now = self.clock()
        for key, (expiry, _) in list(self._entries.items()):
            if expiry <= now:
                del self._entries[key]

    def put(self, batch):
        payload = json.dumps(batch, ensure_ascii=False).encode("utf-8")
        if len(payload) > self.max_bytes:
            return None
        with self._lock:
            self._prune()
            while self._entries and (
                len(self._entries) >= self.max_entries
                or sum(len(item[1]) for item in self._entries.values()) + len(payload) > self.max_bytes
            ):
                self._entries.popitem(last=False)
            token = secrets.token_urlsafe(24)
            self._entries[token] = (self.clock() + self.ttl, payload)
            return token

    def get(self, token):
        with self._lock:
            self._prune()
            value = self._entries.get(token)
            if value is None:
                raise APIProblem(
                    404,
                    "collection_unavailable",
                    "This collection expired or is unavailable. Collect reactions again before analysis.",
                )
            return json.loads(value[1])
