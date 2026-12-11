import requests
import pytest


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    def blocked(*args, **kwargs):
        raise AssertionError("Unit/integration tests must not access the network")

    monkeypatch.setattr(requests.sessions.Session, "request", blocked)
