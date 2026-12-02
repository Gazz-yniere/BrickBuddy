"""Racine du projet pour les tests : « tests/ » importe le paquet brickbuddy et app.py."""
import ipaddress
import os
import socket
import sys
from pathlib import Path

# Avant tout import de l'application et de son .env : aucun accès réseau en test.
os.environ["EXTERNAL_REQUESTS_ENABLED"] = "false"

import pytest

sys.path.insert(0, str(Path(__file__).parent))


@pytest.fixture(scope="session", autouse=True)
def block_external_connections():
    """Filet de sécurité même pour les tests qui activent des clients bouchonnés."""
    original_connect = socket.socket.connect
    original_connect_ex = socket.socket.connect_ex
    original_getaddrinfo = socket.getaddrinfo

    def check_host(host):
        if isinstance(host, bytes):
            host = host.decode("ascii")
        if host == "localhost":
            return
        try:
            if ipaddress.ip_address(host).is_loopback:
                return
        except ValueError:
            pass
        raise AssertionError(f"Accès réseau externe interdit pendant les tests : {host}")

    def connect(sock, address):
        if sock.family in (socket.AF_INET, socket.AF_INET6):
            check_host(address[0])
        return original_connect(sock, address)

    def connect_ex(sock, address):
        if sock.family in (socket.AF_INET, socket.AF_INET6):
            check_host(address[0])
        return original_connect_ex(sock, address)

    def getaddrinfo(host, *args, **kwargs):
        # None sert à l'écoute locale, sans résolution distante.
        if host is not None:
            check_host(host)
        return original_getaddrinfo(host, *args, **kwargs)

    with pytest.MonkeyPatch.context() as monkeypatch:
        monkeypatch.setattr(socket.socket, "connect", connect)
        monkeypatch.setattr(socket.socket, "connect_ex", connect_ex)
        monkeypatch.setattr(socket, "getaddrinfo", getaddrinfo)
        yield
