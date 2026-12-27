import socket

import pytest


@pytest.fixture(autouse=True)
def no_key_and_no_network(monkeypatch):
    """Every API test runs with no key, and can reach only this computer."""
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    connect, look_up = socket.socket.connect, socket.getaddrinfo

    def local_only(self, address):
        if isinstance(address, tuple) and address[0] not in ("127.0.0.1", "::1"):
            raise OSError("network is off in this test")
        return connect(self, address)

    def look_up_local(host, *args, **kwargs):
        if host not in ("127.0.0.1", "::1", "localhost"):
            raise OSError("network is off in this test")
        return look_up(host, *args, **kwargs)

    monkeypatch.setattr(socket.socket, "connect", local_only)
    monkeypatch.setattr(socket, "getaddrinfo", look_up_local)
