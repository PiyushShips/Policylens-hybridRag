import socket

import pytest


@pytest.fixture(autouse=True)
def no_key_and_no_network(monkeypatch):
    """Every search test runs with no API key and the network blocked."""
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)

    def blocked(*args, **kwargs):
        raise OSError("network is off in this test")

    monkeypatch.setattr(socket.socket, "connect", blocked)
    monkeypatch.setattr(socket, "create_connection", blocked)
    monkeypatch.setattr(socket, "getaddrinfo", blocked)
