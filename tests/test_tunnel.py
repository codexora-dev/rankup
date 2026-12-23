import json
import socket
from queue import SimpleQueue
from types import SimpleNamespace
import threading
import time
from urllib.error import HTTPError
from urllib.request import Request as URLRequest, urlopen

import pytest
import uvicorn
from fastapi import FastAPI, Request
from rankup.auth import is_local, score_access, verify_origin
from rankup.tunnel import QuickTunnel, TunnelScope

def test_tunnel_keeps_assigned_address_during_dns_delay(monkeypatch, capsys):
    from contextlib import nullcontext

    tunnel = QuickTunnel("cloudflared", 8000)
    tunnel.address_timeout = 1
    tunnel.probe_interval = 0
    seconds = iter((0, 0, 0, 120, 360))
    monkeypatch.setattr("rankup.tunnel.monotonic", lambda: next(seconds))
    requests = []

    def probe(url, timeout):
        if not requests:
            assert f"Cloudflare 링크 발급 (접속 확인 중)  {address}/leaderboard" in capsys.readouterr().out
        requests.append(url)
        if len(requests) < 3:
            raise OSError("DNS record pending")
        return nullcontext(SimpleNamespace(url=url, headers={"X-RankUp": "1"}))

    monkeypatch.setattr("rankup.tunnel.build_opener", lambda _: SimpleNamespace(open=probe))
    addresses = SimpleQueue()
    address = "https://example.trycloudflare.com"
    addresses.put(address)
    assert tunnel.wait_for_address(SimpleNamespace(poll=lambda: None), addresses) == address
    assert requests == [address + "/api/session"] * 3


def test_tunnel_listener():
    app = FastAPI()
    @app.get("/status")
    def status(request: Request):
        return {"local": is_local(request), "scheme": request.url.scheme, "venue": score_access(request)}
    @app.post("/write")
    def write(request: Request):
        verify_origin(request)
        return {"ok": True}
    local = socket.create_server(("127.0.0.1", 0))
    remote = socket.create_server(("127.0.0.1", 0))
    local_port = local.getsockname()[1]
    remote_port = remote.getsockname()[1]
    server = uvicorn.Server(uvicorn.Config(TunnelScope(app, remote_port), log_level="error", proxy_headers=False))
    thread = threading.Thread(target=server.run, kwargs={"sockets": [local, remote]}, daemon=True)
    thread.start()
    try:
        deadline = time.monotonic() + 5
        while not server.started and time.monotonic() < deadline:
            time.sleep(0.05)
        assert server.started
        local_url = f"http://127.0.0.1:{local_port}"
        remote_url = f"http://127.0.0.1:{remote_port}"
        assert json.load(urlopen(local_url + "/status")) == {"local": True, "scheme": "http", "venue": True}
        for ip in ("", "127.0.0.1", "::ffff:127.0.0.1", "8.8.8.8"):
            req = URLRequest(remote_url + "/status", headers={"CF-Connecting-IP": ip, "X-Forwarded-Proto": "http"})
            assert json.load(urlopen(req)) == {"local": False, "scheme": "https", "venue": False}
        headers = {"Host": "example.trycloudflare.com", "Origin": "https://example.trycloudflare.com", "X-Rankup-Request": "1"}
        req = URLRequest(remote_url + "/write", data=b"", headers=headers, method="POST")
        assert json.load(urlopen(req)) == {"ok": True}
        headers["Origin"] = "https://evil.example"
        with pytest.raises(HTTPError) as error:
            urlopen(URLRequest(remote_url + "/write", data=b"", headers=headers, method="POST"))
        assert error.value.code == 403
    finally:
        server.should_exit = True
        thread.join(5)
        assert not thread.is_alive()
