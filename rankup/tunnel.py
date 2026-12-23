import logging
import re
import subprocess
from ipaddress import ip_address
from queue import Empty, SimpleQueue
from threading import Event, Thread
from time import monotonic
from urllib.request import ProxyHandler, build_opener


class QuickTunnel:
    address_pattern = re.compile(r"https://[a-z0-9-]+\.trycloudflare\.com\b")
    readiness_timeout = 75
    attempts = 2

    def __init__(self, binary, port):
        self.command = [str(binary), "tunnel", "--no-autoupdate", "--url", f"http://127.0.0.1:{port}"]
        self.stopping = Event()
        self.worker = Thread(target=self.run, name="rankup-tunnel", daemon=True)

    def start(self):
        print("Cloudflare 외부 주소 확인 중. 현장 서버는 바로 사용할 수 있습니다.", flush=True)
        self.worker.start()

    def close(self):
        self.stopping.set()
        self.worker.join(timeout=12)

    def read_address(self, stream, addresses):
        with stream:
            for line in stream:
                match = self.address_pattern.search(line)
                if match:
                    addresses.put(match.group())
                elif " ERR " in line:
                    logging.getLogger("rankup.tunnel").warning("%s", line.strip())

    def wait_for_address(self, process, addresses):
        opener = build_opener(ProxyHandler({}))
        deadline = monotonic() + self.readiness_timeout
        address = None
        while not self.stopping.is_set() and process.poll() is None and monotonic() < deadline:
            if address is None:
                try:
                    address = addresses.get(timeout=1)
                except Empty:
                    continue
            try:
                with opener.open(address + "/api/session", timeout=4) as response:
                    if response.url == address + "/api/session" and response.headers.get("X-RankUp") == "1":
                        return address
            except (OSError, ValueError):
                pass
            self.stopping.wait(2)
        return None

    def run(self):
        for attempt in range(self.attempts):
            if self.stopping.is_set():
                return
            try:
                process = subprocess.Popen(
                    self.command, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                    text=True, encoding="utf-8", errors="replace",
                )
            except OSError as exc:
                logging.getLogger("rankup.tunnel").error("Cloudflare Tunnel 실행 실패: %s", exc)
                break
            try:
                addresses = SimpleQueue()
                Thread(target=self.read_address, args=(process.stdout, addresses), daemon=True).start()
                address = self.wait_for_address(process, addresses)
                if address and not self.stopping.is_set():
                    print(f"Cloudflare 외부 랭킹  {address}/leaderboard", flush=True)
                    while not self.stopping.wait(1) and process.poll() is None:
                        pass
            finally:
                if process.poll() is None:
                    process.terminate()
                    try:
                        process.wait(timeout=5)
                    except subprocess.TimeoutExpired:
                        process.kill()
                        process.wait()
            if not self.stopping.is_set() and attempt + 1 < self.attempts:
                print("Cloudflare 외부 주소가 응답하지 않아 새 주소로 다시 연결합니다.", flush=True)
        if not self.stopping.is_set():
            print("Cloudflare 외부 연결을 확인하지 못했습니다. 현장 서버는 계속 이용할 수 있습니다.", flush=True)


class TunnelScope:
    def __init__(self, app, port):
        self.app = app
        self.port = port

    async def __call__(self, scope, receive, send):
        if scope["type"] in ("http", "websocket") and (scope.get("server") or (None, None))[1] == self.port:
            scope = dict(scope)
            scope["rankup.tunnel"] = True
            scope["scheme"] = "https" if scope["type"] == "http" else "wss"
            try:
                address = ip_address(dict(scope.get("headers", [])).get(b"cf-connecting-ip", b"").decode("ascii"))
                if not address.is_global:
                    raise ValueError("non-public address")
                client = str(address)
            except (ValueError, UnicodeDecodeError):
                client = "tunnel"
            scope["client"] = (client, 0)
        await self.app(scope, receive, send)
        